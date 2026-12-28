#!/usr/bin/env python
# File: plugins/programs_linux.py
#
# v0.19.0: plugin "Programmi installati" per Linux (su Windows: programs.py).
#
# Elenco: i file .desktop delle applicazioni, dalle cartelle dell'utente, del
# sistema e di Flatpak. Si saltano quelli nascosti (NoDisplay, Hidden) o destinati
# ad altri desktop; a parita' di nome del file vale il primo trovato.
# Versione e dimensione arrivano da rpm e flatpak, in un thread: il pannello si
# apre subito e si completa quando rispondono.
#
# Tasto destro: Apri, Disinstalla (apre la scheda dell'app in Software, che chiede
# conferma e autorizzazione), Apri cartella del file .desktop, Copia nome.
# Pulsanti: "Software", "Aggiorna".

import os
import re
import shutil
import subprocess
import threading

from PySide6.QtCore import QObject, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import QMenu

from list_panel import ListPanel
from plugin_api import DockPlugin
from sysapi import winapi

UNITS = {"bytes": 1 / 1024, "B": 1 / 1024, "kB": 1000 / 1024, "MB": 1000 ** 2 / 1024, "GB": 1000 ** 3 / 1024}


def installed_programs() -> list:
    out, seen = [], set()
    for base in winapi.data_dirs():
        root = os.path.join(base, "applications")
        for folder, _, files in sorted(os.walk(root)):
            for fn in sorted(files):
                if not fn.endswith(".desktop"):
                    continue
                path = os.path.join(folder, fn)
                # Identificativo secondo le regole freedesktop: sottocartelle unite con "-"
                app_id = os.path.relpath(path, root).replace("/", "-")
                if app_id in seen:
                    continue
                seen.add(app_id)
                e = winapi.desktop_entry(path)
                if (e.get("Type", "Application") != "Application" or winapi.is_true(e, "NoDisplay")
                        or winapi.is_true(e, "Hidden") or not winapi.shown_here(e)):
                    continue
                out.append({"name": winapi.app_name(path), "path": path, "flatpak": e.get("X-Flatpak", "")})
    return out


def _run(cmd: list) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                              env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _rpm_row(line: str):
    f = line.split("\t")
    if len(f) != 3:
        return None   # "file ... is not owned by any package"
    return {"package": f[0], "version": f[1], "size_kb": int(f[2]) // 1024 if f[2].isdigit() else None,
            "source": "RPM"}


def rpm_details(paths: list) -> dict:
    # file .desktop -> pacchetto; una riga per file, nello stesso ordine
    if not paths or not shutil.which("rpm"):
        return {}
    cmd = ["rpm", "-qf", "--queryformat", "%{NAME}\\t%{VERSION}\\t%{LONGSIZE}\\n"]
    lines = _run(cmd + paths).splitlines()
    if len(lines) != len(paths):
        # Un file di piu' pacchetti da' piu' righe: chiedo un file alla volta
        lines = [(_run(cmd + [p]).splitlines() or [""])[0] for p in paths]
    return {p: r for p, r in zip(paths, map(_rpm_row, lines)) if r}


def parse_size(text: str):
    m = re.match(r"([\d.,]+)\s*(\w+)", text)
    if not m or m.group(2) not in UNITS:
        return None
    return int(float(m.group(1).replace(",", ".")) * UNITS[m.group(2)])


def flatpak_details() -> dict:
    if not shutil.which("flatpak"):
        return {}
    out = {}
    for line in _run(["flatpak", "list", "--app", "--columns=application,version,size"]).splitlines():
        f = line.split("\t")
        if len(f) == 3:
            out[f[0]] = {"package": f[0], "version": f[1], "size_kb": parse_size(f[2]), "source": "Flatpak"}
    return out


class Details(QObject):
    # Versione, dimensione e origine di ogni app, lette in un thread
    ready = Signal()

    def __init__(self):
        super().__init__()
        self.rows = {}        # percorso del .desktop -> dati
        self.busy = False

    def refresh(self, programs: list):
        if not self.busy:
            self.busy = True
            threading.Thread(target=self._work, args=(programs,), daemon=True).start()

    def _work(self, programs):
        rows = {}
        try:
            flat = flatpak_details() if any(p["flatpak"] for p in programs) else {}
            rows = rpm_details([p["path"] for p in programs if not p["flatpak"]])
            for p in programs:
                if p["flatpak"]:
                    rows[p["path"]] = flat.get(p["flatpak"], {"package": p["flatpak"], "source": "Flatpak"})
        finally:
            self.rows = rows
            self.busy = False
            self.ready.emit()


def human_size(kb):
    if not kb:
        return ""
    mb = kb / 1024
    return f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb:.0f} MB" if mb >= 1 else f"{kb} KB"


class ProgramsPlugin(DockPlugin):
    id = "programs"
    title = "Programmi installati"
    description = "Elenco delle applicazioni installate, con disinstallazione tramite Software"
    DEFAULTS = {}

    def __init__(self, dock, node):
        super().__init__(dock, node)
        self.panel = None
        self.details = Details()

    def icon(self, size: int) -> QPixmap:
        # Stesso disegno di programs.py
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        s = size / 64.0
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(60, 66, 80))
        p.drawRoundedRect(QRectF(6 * s, 6 * s, 52 * s, 52 * s), 12 * s, 12 * s)
        colors = [QColor(90, 160, 255), QColor(255, 190, 70), QColor(110, 210, 120), QColor(240, 100, 100)]
        for i, c in enumerate(colors):
            x, y = 14 * s + (i % 2) * 19 * s, 14 * s + (i // 2) * 19 * s
            p.setBrush(c)
            p.drawRoundedRect(QRectF(x, y, 16 * s, 16 * s), 4 * s, 4 * s)
        p.end()
        return pm

    def on_click(self, anchor: QRect, up: bool):
        if self.panel is not None:
            self.panel.close()
        panel = self.panel = ProgramsPanel(self, anchor, up)

        def gone(*_):
            if self.panel is panel:
                self.panel = None
        panel.destroyed.connect(gone)
        panel.popup()

    def context_actions(self, menu: QMenu):
        menu.addAction("Apri elenco programmi", lambda: self.dock.launch(self.node))
        if has_software():
            menu.addAction("Software...", open_software)


def has_software() -> bool:
    return shutil.which("gnome-software") is not None


def open_software():
    winapi.shell_open("gnome-software")


class ProgramsPanel(ListPanel):
    COLUMNS = ["Nome", "Versione", "Origine", "Dimensione"]
    WIDTHS = [340, 160, 110, 90]
    TITLE = "Programmi installati"
    WIDTH = 800

    def __init__(self, plugin, anchor, up):
        self.details = plugin.details
        super().__init__(plugin, anchor, up)
        self.details.ready.connect(self.show_details)

    def load(self) -> list:
        programs = installed_programs()
        self.details.refresh(programs)
        return self.rows_for(programs)

    def rows_for(self, programs) -> list:
        rows = []
        for p in programs:
            d = self.details.rows.get(p["path"], {})
            # Senza pacchetto: aggiunta a mano dall'utente o da un'app (es. app web del browser)
            source = d.get("source") or ("Flatpak" if p["flatpak"] else "" if self.details.busy else "Altro")
            size = d.get("size_kb")
            rows.append({
                "cols": [p["name"], d.get("version", ""), source, human_size(size)],
                "sort": {3: size or 0},
                "tip": f"{p['name']}\n{p['path']}" + (f"\nPacchetto: {d['package']}" if d.get("package") else ""),
                "data": {**p, **d},
            })
        return rows

    def show_details(self):
        # Completa le righe gia' mostrate, senza perdere selezione e scorrimento
        rows = {r["data"]["path"]: r for r in self.rows_for([r["data"] for r in self._rows])}
        self._loading = True
        self.tree.setSortingEnabled(False)
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            row = self.row_of(it)
            new = rows[row["data"]["path"]]
            row.update(new)
            for col, text in enumerate(new["cols"]):
                it.setText(col, text)
                it.setToolTip(col, new["tip"])
            it.setData(3, Qt.UserRole + 1, new["sort"][3])
        self.tree.setSortingEnabled(True)
        self._loading = False
        self._filter()

    def icon_for(self, row):
        return winapi.app_icon(row["data"]["path"])

    def row_menu(self, menu: QMenu, row: dict):
        p = row["data"]
        menu.addAction("Apri", lambda: (winapi.shell_open(p["path"]), self.close()))
        a = menu.addAction("Disinstalla con Software...", lambda: self.uninstall(p))
        a.setEnabled(bool(p.get("package")) and has_software())
        menu.addAction("Apri cartella", lambda: winapi.open_file(os.path.dirname(p["path"])))
        menu.addAction("Copia nome", lambda: QGuiApplication.clipboard().setText(p["name"]))

    def uninstall(self, p: dict):
        option = "--details=" if p.get("source") == "Flatpak" else "--details-pkg="
        winapi.shell_open("gnome-software", option + p["package"])
        self.close()

    def buttons(self) -> list:
        out = [("Software", open_software)] if has_software() else []
        return out + [("Aggiorna", self.reload)]


PLUGIN = ProgramsPlugin
