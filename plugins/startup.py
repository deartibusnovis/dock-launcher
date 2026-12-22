#!/usr/bin/env python
# File: plugins/startup.py
#
# Passo 10: plugin "Avvio automatico", l'equivalente di "Startup Manager" di
# True Launch Bar.
#
# Origini elencate:
#   Run utente       HKCU\...\CurrentVersion\Run                    modificabile
#   Cartella utente  %APPDATA%\...\Start Menu\Programs\Startup      modificabile
#   Run computer     HKLM\...\Run (64 e 32 bit)                     sola lettura*
#   Cartella comune  %ProgramData%\...\Start Menu\Programs\StartUp  sola lettura*
#   (* servono i diritti di amministratore: le caselle sono disattivate)
#
# Attivo/disattivo come Gestione attivita' di Windows, quindi le due viste
# restano coerenti: chiavi Explorer\StartupApproved\Run, Run32 e StartupFolder,
# valore binario di 12 byte, primo byte 02 = attivo, 03 = disattivo (+ data).
# Una voce senza valore in StartupApproved e' attiva.
#
# Tasto destro: Apri percorso, Copia comando, Rimuovi (solo origini utente, con
# conferma; per la cartella il collegamento va nel Cestino).
# Pulsanti: "Aggiungi..." (sceglie un programma e lo mette in Run utente),
# "Gestione attivita'", "Aggiorna".

import ctypes
import os
import struct
import time
import winreg
from ctypes import wintypes

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMenu, QMessageBox

import icons
import winapi
from list_panel import ListPanel
from plugin_api import DockPlugin

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
USER_DIR = os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup")
COMMON_DIR = os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs\StartUp")

# (etichetta, tipo, hive, percorso/cartella, vista registro, chiave approvazione, modificabile)
SOURCES = [
    ("Run utente", "reg", winreg.HKEY_CURRENT_USER, RUN, 0, (winreg.HKEY_CURRENT_USER, "Run"), True),
    ("Cartella utente", "dir", None, USER_DIR, 0, (winreg.HKEY_CURRENT_USER, "StartupFolder"), True),
    ("Run computer", "reg", winreg.HKEY_LOCAL_MACHINE, RUN, winreg.KEY_WOW64_64KEY, (winreg.HKEY_LOCAL_MACHINE, "Run"), False),
    ("Run computer (32 bit)", "reg", winreg.HKEY_LOCAL_MACHINE, RUN, winreg.KEY_WOW64_32KEY, (winreg.HKEY_LOCAL_MACHINE, "Run32"), False),
    ("Cartella comune", "dir", None, COMMON_DIR, 0, (winreg.HKEY_LOCAL_MACHINE, "StartupFolder"), False),
]


def _approved(hive, sub, name):
    try:
        with winreg.OpenKey(hive, APPROVED + "\\" + sub) as k:
            data = winreg.QueryValueEx(k, name)[0]
    except OSError:
        return True
    return not (isinstance(data, bytes) and data and data[0] & 1)


def set_approved(hive, sub, name, on: bool):
    # 02 = attivo, 03 = disattivo con data FILETIME della disattivazione
    if on:
        data = bytes([2]) + bytes(11)
    else:
        ft = int((time.time() + 11644473600) * 10_000_000)
        data = bytes([3, 0, 0, 0]) + struct.pack("<Q", ft)
    with winreg.CreateKeyEx(hive, APPROVED + "\\" + sub, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, data)


def startup_entries() -> list:
    out = []
    for label, kind, hive, path, view, (ahive, asub), editable in SOURCES:
        if kind == "reg":
            try:
                k = winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view)
            except OSError:
                continue
            with k:
                i = 0
                while True:
                    try:
                        name, cmd, _ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    if not name:
                        continue
                    out.append({"name": name, "command": str(cmd), "source": label, "kind": kind,
                                "hive": hive, "path": path, "view": view, "ahive": ahive, "asub": asub,
                                "editable": editable, "on": _approved(ahive, asub, name)})
        else:
            if not os.path.isdir(path):
                continue
            for fn in sorted(os.listdir(path)):
                if fn.lower() == "desktop.ini":
                    continue
                full = os.path.join(path, fn)
                out.append({"name": os.path.splitext(fn)[0], "file": fn, "command": full, "source": label,
                            "kind": kind, "path": path, "ahive": ahive, "asub": asub,
                            "editable": editable, "on": _approved(ahive, asub, fn)})
    return out


def command_exe(cmd: str) -> str:
    cmd = os.path.expandvars(cmd.strip())
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        return cmd[1:end] if end > 0 else cmd[1:]
    low = cmd.lower()
    for ext in (".exe", ".lnk", ".bat", ".cmd", ".com"):
        i = low.find(ext)
        if i > 0:
            return cmd[:i + len(ext)]
    return cmd.split(" ", 1)[0]


def recycle(path: str) -> bool:
    # Sposta un file nel Cestino (SHFileOperation, FO_DELETE + FOF_ALLOWUNDO)
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    op = SHFILEOPSTRUCTW(None, 3, path + "\0", None, 0x40 | 0x10 | 0x400, False, None, None)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0


class StartupPlugin(DockPlugin):
    id = "startup"
    title = "Avvio automatico"
    description = "Programmi avviati all'accesso, da attivare o disattivare (come Startup Manager)"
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
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(46, 125, 80))
        p.drawRoundedRect(QRectF(6 * s, 6 * s, 52 * s, 52 * s), 12 * s, 12 * s)
        # Simbolo di accensione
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
        self.panel = StartupPanel(self, anchor, up)
        self.panel.destroyed.connect(lambda *_: setattr(self, "panel", None))
        self.panel.popup()

    def context_actions(self, menu: QMenu):
        menu.addAction("Apri elenco", lambda: self.dock.launch(self.node))
        menu.addAction("Apri cartella Esecuzione automatica", lambda: winapi.shell_open(USER_DIR))


class StartupPanel(ListPanel):
    COLUMNS = ["Nome", "Comando", "Origine"]
    WIDTHS = [220, 380, 130]
    TITLE = "Avvio automatico"
    WIDTH = 800
    HEIGHT = 460

    def load(self) -> list:
        rows = []
        for e in startup_entries():
            rows.append({
                "cols": [e["name"], e["command"], e["source"]],
                "check": e["on"],
                "enabled": e["editable"],
                "tip": e["command"] + ("" if e["editable"] else "\n(sola lettura: servono i diritti di amministratore)"),
                "data": e,
            })
        return rows

    def icon_for(self, row):
        exe = command_exe(row["data"]["command"])
        if not os.path.exists(exe):
            return None
        if exe.lower().endswith(".exe"):
            pm = icons.resource_pixmap(exe, 0, 32)
            return QIcon(pm) if not pm.isNull() else None
        from PySide6.QtCore import QFileInfo
        from PySide6.QtWidgets import QFileIconProvider
        return QFileIconProvider().icon(QFileInfo(exe))

    def on_check(self, row: dict, state: bool) -> bool:
        e = row["data"]
        key = e.get("file", e["name"])
        try:
            set_approved(e["ahive"], e["asub"], key, state)
            return True
        except OSError as ex:
            QMessageBox.warning(self, "Avvio automatico", f"Non riesco a cambiare {e['name']}:\n{ex}")
            return False

    def row_menu(self, menu: QMenu, row: dict):
        e = row["data"]
        exe = command_exe(e["command"])
        a = menu.addAction("Apri percorso", lambda: winapi.shell_open(os.path.dirname(exe)))
        a.setEnabled(os.path.exists(exe))
        menu.addAction("Copia comando", lambda: QGuiApplication.clipboard().setText(e["command"]))
        menu.addSeparator()
        r = menu.addAction("Rimuovi...", lambda: self.remove(e))
        r.setEnabled(e["editable"])

    def remove(self, e: dict):
        self.hold()
        where = "il collegamento va nel Cestino" if e["kind"] == "dir" else "il valore viene tolto dalla chiave Run dell'utente"
        ok = QMessageBox.question(self, "Rimuovi", f"Rimuovere {e['name']} dall'avvio automatico?\n({where})") == QMessageBox.Yes
        self.release()
        if not ok:
            return
        try:
            if e["kind"] == "dir":
                if not recycle(os.path.join(e["path"], e["file"])):
                    raise OSError("spostamento nel Cestino non riuscito")
            else:
                with winreg.OpenKey(e["hive"], e["path"], 0, winreg.KEY_SET_VALUE | e["view"]) as k:
                    winreg.DeleteValue(k, e["name"])
        except OSError as ex:
            QMessageBox.warning(self, "Rimuovi", f"Non riesco a rimuovere {e['name']}:\n{ex}")
        self.reload()

    def add(self):
        self.hold()
        path, _ = QFileDialog.getOpenFileName(self, "Programma da avviare all'accesso", "C:\\Program Files",
                                              "Programmi (*.exe *.bat *.cmd *.lnk);;Tutti i file (*)")
        name = ""
        if path:
            name, ok = QInputDialog.getText(self, "Avvio automatico", "Nome della voce:",
                                            text=os.path.splitext(os.path.basename(path))[0])
            if not ok:
                path = ""
        self.release()
        if not path or not name.strip():
            return
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, name.strip(), 0, winreg.REG_SZ, f'"{os.path.normpath(path)}"')
        self.reload()

    def buttons(self) -> list:
        return [("Aggiungi...", self.add), ("Gestione attivita'", lambda: winapi.shell_open("taskmgr.exe", "/0 /startup")),
                ("Aggiorna", self.reload)]


PLUGIN = StartupPlugin
