#!/usr/bin/env python
# File: plugins/startup_linux.py
#
# v0.19.0: plugin "Avvio automatico" per Linux (su Windows: startup.py).
#
# Origini, secondo le regole freedesktop:
#   Utente     ~/.config/autostart/*.desktop
#   Sistema    /etc/xdg/autostart/*.desktop; un file con lo stesso nome nella
#              cartella dell'utente ha la precedenza
# I componenti del desktop (NoDisplay o con una fase di GNOME) non compaiono:
# disattivarli puo' rompere la sessione.
#
# Attivo/disattivo: chiave Hidden, l'unica che systemd rispetta sempre quando avvia
# la sessione; X-GNOME-Autostart-enabled resta allineata per gli altri programmi.
# Per una voce di sistema si crea una copia nella cartella dell'utente, segnata con
# X-DockLauncher-Override: riattivandola la copia sparisce. Nulla richiede sudo.
#
# Tasto destro: Apri cartella, Copia comando, Rimuovi (solo voci dell'utente, nel
# Cestino). Pulsanti: "Aggiungi...", "Aggiorna".

import os
import re

from PySide6.QtCore import QFile, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMenu, QMessageBox

from list_panel import ListPanel
from plugin_api import DockPlugin
from sysapi import winapi

USER_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart")
SYSTEM_DIRS = [os.path.join(d, "autostart") for d in (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":") if d]
OVERRIDE = "X-DockLauncher-Override"


def _system_files() -> dict:
    out = {}
    for d in SYSTEM_DIRS:
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.endswith(".desktop"):
                out.setdefault(fn, os.path.join(d, fn))
    return out


def startup_entries() -> list:
    system = _system_files()
    user = {fn: os.path.join(USER_DIR, fn) for fn in (os.listdir(USER_DIR) if os.path.isdir(USER_DIR) else [])
            if fn.endswith(".desktop")}
    out = []
    for fn in sorted(set(system) | set(user)):
        # Nome, comando e filtri vengono dal file di sistema, se c'e'
        path = user.get(fn) or system[fn]
        base = winapi.desktop_entry(system.get(fn) or path)
        entry = winapi.desktop_entry(path)
        if fn in system and (winapi.is_true(base, "NoDisplay") or "X-GNOME-Autostart-Phase" in base):
            continue
        if not entry or not winapi.shown_here(base):
            continue
        off = winapi.is_true(entry, "Hidden") or entry.get("X-GNOME-Autostart-enabled", "").strip().lower() == "false"
        out.append({"file": fn, "path": path, "name": winapi.app_name(system.get(fn) or path),
                    "command": entry.get("Exec") or base.get("Exec", ""), "system": system.get(fn), "on": not off})
    return out


def write_keys(source: str, dest: str, keys: dict):
    # Copia un .desktop cambiando alcune chiavi di [Desktop Entry]; il resto non si tocca
    with open(source, encoding="utf-8", errors="surrogateescape") as fh:
        lines = fh.read().splitlines()
    out, inside, done = [], False, False
    for line in lines:
        if line.startswith("["):
            inside = line.strip() == "[Desktop Entry]"
            out.append(line)
            if inside and not done:
                out += [f"{k}={v}" for k, v in keys.items() if v is not None]
                done = True
            continue
        if inside and line.split("=", 1)[0].strip() in keys:
            continue
        out.append(line)
    if not done:
        raise OSError("il file non contiene [Desktop Entry]")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".tmp"
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as fh:
        fh.write("\n".join(out) + "\n")
    os.replace(tmp, dest)


def set_enabled(e: dict, on: bool):
    dest = os.path.join(USER_DIR, e["file"])
    current = winapi.desktop_entry(dest) if os.path.exists(dest) else {}
    if (on and e["system"] and winapi.is_true(current, OVERRIDE)
            and not winapi.is_true(winapi.desktop_entry(e["system"]), "Hidden")):
        os.remove(dest)
        return
    keys = {"Hidden": None if on else "true", "X-GNOME-Autostart-enabled": "true" if on else "false"}
    if not os.path.exists(dest):
        keys[OVERRIDE] = "true"
    write_keys(e["path"], dest, keys)


def free_name(name: str) -> str:
    # Nome di file libero in USER_DIR, e diverso da quelli di sistema
    stem = re.sub(r"[^\w.-]+", "-", name).strip("-.") or "programma"
    taken = set(_system_files()) | set(os.listdir(USER_DIR) if os.path.isdir(USER_DIR) else [])
    fn, n = stem + ".desktop", 2
    while fn in taken:
        fn, n = f"{stem}-{n}.desktop", n + 1
    return fn


def add_entry(path: str, name: str):
    os.makedirs(USER_DIR, exist_ok=True)
    if path.lower().endswith(".desktop"):
        write_keys(path, os.path.join(USER_DIR, os.path.basename(path)),
                   {"Hidden": None, "NoDisplay": None, "X-GNOME-Autostart-enabled": "true"})
        return
    clean = " ".join(name.split()).replace("\\", "\\\\")
    with open(os.path.join(USER_DIR, free_name(name)), "x", encoding="utf-8", newline="\n") as fh:
        fh.write("[Desktop Entry]\nType=Application\n"
                 f"Name={clean}\nExec={winapi.exec_quote(path)}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


class StartupPlugin(DockPlugin):
    id = "startup"
    title = "Avvio automatico"
    description = "Programmi avviati all'accesso, da attivare o disattivare"
    DEFAULTS = {}

    def __init__(self, dock, node):
        super().__init__(dock, node)
        self.panel = None

    def icon(self, size: int) -> QPixmap:
        # Stesso disegno di startup.py
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        s = size / 64.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(46, 125, 80))
        p.drawRoundedRect(QRectF(6 * s, 6 * s, 52 * s, 52 * s), 12 * s, 12 * s)
        pen = QPen(QColor(255, 255, 255), 5 * s)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(18 * s, 19 * s, 28 * s, 28 * s), 120 * 16, 300 * 16)
        p.drawLine(int(32 * s), int(14 * s), int(32 * s), int(31 * s))
        p.end()
        return pm

    def on_click(self, anchor: QRect, up: bool):
        if self.panel is not None:
            self.panel.close()
        panel = self.panel = StartupPanel(self, anchor, up)

        def gone(*_):
            if self.panel is panel:
                self.panel = None
        panel.destroyed.connect(gone)
        panel.popup()

    def context_actions(self, menu: QMenu):
        menu.addAction("Apri elenco", lambda: self.dock.launch(self.node))
        menu.addAction("Apri cartella di avvio automatico", self.open_folder)

    def open_folder(self):
        os.makedirs(USER_DIR, exist_ok=True)
        winapi.open_file(USER_DIR)


class StartupPanel(ListPanel):
    COLUMNS = ["Nome", "Comando", "Origine"]
    WIDTHS = [240, 400, 90]
    TITLE = "Avvio automatico"
    WIDTH = 800
    HEIGHT = 460

    def load(self) -> list:
        return [{
            "cols": [e["name"], e["command"], "Sistema" if e["system"] else "Utente"],
            "check": e["on"],
            "tip": f"{e['command']}\n{e['path']}",
            "data": e,
        } for e in startup_entries()]

    def icon_for(self, row):
        e = row["data"]
        return winapi.app_icon(e["system"] or e["path"])

    def on_check(self, row: dict, state: bool) -> bool:
        e = row["data"]
        try:
            set_enabled(e, state)
        except OSError as ex:
            QMessageBox.warning(self, "Avvio automatico", f"Non riesco a cambiare {e['name']}:\n{ex}")
            return False
        dest = os.path.join(USER_DIR, e["file"])
        e["path"] = dest if os.path.exists(dest) else e["system"]
        return True

    def row_menu(self, menu: QMenu, row: dict):
        e = row["data"]
        menu.addAction("Apri cartella", lambda: winapi.open_file(os.path.dirname(e["path"])))
        menu.addAction("Copia comando", lambda: QGuiApplication.clipboard().setText(e["command"]))
        menu.addSeparator()
        r = menu.addAction("Rimuovi...", lambda: self.remove(e))
        r.setEnabled(not e["system"])

    def remove(self, e: dict):
        self.hold()
        ok = QMessageBox.question(self, "Rimuovi", f"Rimuovere {e['name']} dall'avvio automatico?\n"
                                  "(il file va nel Cestino)") == QMessageBox.Yes
        if ok and not QFile.moveToTrash(e["path"]):
            QMessageBox.warning(self, "Rimuovi", f"Non riesco a spostare nel Cestino {e['path']}")
        self.release()
        if ok:
            self.reload()

    def add(self):
        self.hold()
        try:
            path, _ = QFileDialog.getOpenFileName(self, "Programma da avviare all'accesso", winapi.APPS_DIR,
                                                  "Applicazioni (*.desktop);;Tutti i file (*)")
            if not path:
                return
            name = ""
            if not path.lower().endswith(".desktop"):
                if not winapi.is_app(path):
                    QMessageBox.warning(self, "Avvio automatico", "Il file scelto non e' un programma eseguibile.")
                    return
                name, ok = QInputDialog.getText(self, "Avvio automatico", "Nome della voce:",
                                                text=os.path.splitext(os.path.basename(path))[0])
                if not ok or not name.strip():
                    return
            add_entry(path, name.strip())
        except OSError as ex:
            QMessageBox.warning(self, "Avvio automatico", f"Non riesco ad aggiungere la voce:\n{ex}")
        finally:
            self.release()
        self.reload()

    def buttons(self) -> list:
        return [("Aggiungi...", self.add), ("Aggiorna", self.reload)]


PLUGIN = StartupPlugin
