#!/usr/bin/env python
# File: plugins/programs.py
#
# Passo 10: plugin "Programmi installati", l'equivalente di "Add Or Remove
# Programs" di True Launch Bar.
#
# Elenco letto dal registro, nelle chiavi Uninstall:
#   HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall        (64 bit)
#   HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\...   (32 bit)
#   HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall        (utente)
# Si saltano componenti di sistema (SystemComponent=1), aggiornamenti
# (ParentKeyName / ReleaseType) e voci senza nome; i doppioni con stesso nome
# e versione restano uno solo.
#
# Pannello: nome, versione, editore, dimensione (ordinabile), ricerca.
# Tasto destro: Disinstalla (con conferma; lancia UninstallString tramite la
# shell, cosi' Windows chiede l'elevazione se serve; per MsiExec /I diventa
# /X), Apri cartella di installazione, Copia nome.
# Pulsanti: "App di Windows" (ms-settings:appsfeatures), "Aggiorna".
# Le app dello Store non sono in queste chiavi: per quelle c'e' il pulsante
# "App di Windows".

import os
import re
import winreg

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QMessageBox

import icons
import winapi
from list_panel import ListPanel
from plugin_api import DockPlugin

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
SOURCES = [
    (winreg.HKEY_LOCAL_MACHINE, UNINSTALL, winreg.KEY_WOW64_64KEY),
    (winreg.HKEY_LOCAL_MACHINE, UNINSTALL, winreg.KEY_WOW64_32KEY),
    (winreg.HKEY_CURRENT_USER, UNINSTALL, 0),
]


def _val(k, name, default=None):
    try:
        return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default


def installed_programs() -> list:
    out, seen = [], set()
    for hive, path, view in SOURCES:
        try:
            root = winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(root, sub) as k:
                        name = (_val(k, "DisplayName") or "").strip()
                        if not name or _val(k, "SystemComponent", 0) == 1:
                            continue
                        if _val(k, "ParentKeyName") or _val(k, "ReleaseType") in ("Update", "Hotfix", "Security Update"):
                            continue
                        ver = str(_val(k, "DisplayVersion") or "")
                        if (name.lower(), ver) in seen:
                            continue
                        seen.add((name.lower(), ver))
                        size = _val(k, "EstimatedSize")
                        out.append({
                            "name": name,
                            "version": ver,
                            "publisher": str(_val(k, "Publisher") or ""),
                            "size_kb": size if isinstance(size, int) else None,
                            "location": str(_val(k, "InstallLocation") or ""),
                            "icon": str(_val(k, "DisplayIcon") or ""),
                            "uninstall": str(_val(k, "UninstallString") or ""),
                            "scope": "utente" if hive == winreg.HKEY_CURRENT_USER else "computer",
                        })
                except OSError:
                    continue
    return out


def split_command(cmd: str):
    # (eseguibile, argomenti) da una riga di comando di Windows
    cmd = os.path.expandvars(cmd.strip())
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        if end > 0:
            return cmd[1:end], cmd[end + 1:].strip()
    m = re.match(r"(.+?\.(exe|com|bat|cmd))(\s+.*)?$", cmd, re.IGNORECASE)
    if m:
        return m.group(1), (m.group(3) or "").strip()
    parts = cmd.split(" ", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def human_size(kb):
    if not kb:
        return ""
    mb = kb / 1024
    return f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb:.0f} MB" if mb >= 1 else f"{kb} KB"


class ProgramsPlugin(DockPlugin):
    id = "programs"
    title = "Programmi installati"
    description = "Elenco dei programmi installati, con disinstallazione (come Add Or Remove Programs)"
    DEFAULTS = {}

    def __init__(self, dock, node):
        super().__init__(dock, node)
        self.panel = None

    def icon(self, size: int) -> QPixmap:
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        s = size / 64.0
        # Scatola con quattro riquadri colorati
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
        self.panel = ProgramsPanel(self, anchor, up)
        self.panel.destroyed.connect(lambda *_: setattr(self, "panel", None))
        self.panel.popup()

    def context_actions(self, menu: QMenu):
        menu.addAction("Apri elenco programmi", lambda: self.dock.launch(self.node))
        menu.addAction("App di Windows...", lambda: winapi.shell_open("ms-settings:appsfeatures"))


class ProgramsPanel(ListPanel):
    COLUMNS = ["Nome", "Versione", "Editore", "Dimensione"]
    WIDTHS = [300, 120, 200, 90]
    TITLE = "Programmi installati"
    WIDTH = 800

    def load(self) -> list:
        rows = []
        for p in installed_programs():
            rows.append({
                "cols": [p["name"], p["version"], p["publisher"], human_size(p["size_kb"])],
                "sort": {3: p["size_kb"] or 0},
                "tip": f"{p['name']}\n{p['location'] or ''}\nInstallato per: {p['scope']}",
                "data": p,
            })
        return rows

    def icon_for(self, row):
        loc = row["data"]["icon"].strip().strip('"')
        if not loc:
            return None
        path, _, idx = loc.rpartition(",")
        if not path or not idx.strip().lstrip("-").isdigit():
            path, idx = loc, "0"
        path = os.path.expandvars(path.strip().strip('"'))
        if not os.path.exists(path):
            return None
        if path.lower().endswith(".ico"):
            return QIcon(path)
        pm = icons.resource_pixmap(path, int(idx), 32)
        return QIcon(pm) if not pm.isNull() else None

    def row_menu(self, menu: QMenu, row: dict):
        p = row["data"]
        a = menu.addAction("Disinstalla...", lambda: self.uninstall(p))
        a.setEnabled(bool(p["uninstall"]))
        b = menu.addAction("Apri cartella di installazione",
                           lambda: winapi.shell_open(os.path.expandvars(p["location"])))
        b.setEnabled(bool(p["location"]) and os.path.isdir(os.path.expandvars(p["location"])))
        menu.addAction("Copia nome", lambda: QGuiApplication.clipboard().setText(p["name"]))

    def uninstall(self, p: dict):
        self.hold()
        ok = QMessageBox.question(
            self, "Disinstalla",
            f"Disinstallare {p['name']} {p['version']}?\n\nSi apre il programma di disinstallazione; "
            "Windows puo' chiedere la conferma di amministratore.") == QMessageBox.Yes
        self.release()
        if not ok:
            return
        exe, args = split_command(p["uninstall"])
        if os.path.basename(exe).lower() in ("msiexec", "msiexec.exe"):
            args = re.sub(r"(?i)/I(\s*\{)", r"/X\1", args)
        winapi.shell_open(exe, args)
        self.close()

    def buttons(self) -> list:
        return [("App di Windows", lambda: winapi.shell_open("ms-settings:appsfeatures")), ("Aggiorna", self.reload)]


PLUGIN = ProgramsPlugin
