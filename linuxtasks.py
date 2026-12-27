#!/usr/bin/env python
# File: linuxtasks.py
#
# v0.19.0: versione Linux di tasks.py (app in esecuzione).
#
# Su Wayland un'applicazione non puo' elencare le finestre delle altre: su GNOME
# lo fa l'estensione in gnome-extension/, interrogata via D-Bus. Senza
# l'estensione nessuna app risulta aperta e ogni clic avvia l'app.
#
#   running_windows()   {file .desktop o eseguibile: [id finestre]}, la piu'
#                       recente per prima. Le richieste sono asincrone per non
#                       bloccare il dock: vale la risposta alla precedente.
#   target_exe(path)    chiave con cui cercare un elemento del dock tra le aperte
#   activate(ids)       porta davanti la finestra, o la riduce a icona se lo e' gia'

import json
import logging
import os
import shutil

from PySide6.QtDBus import QDBusConnection, QDBusMessage, QDBusPendingCallWatcher

log = logging.getLogger("dock.tasks")

BUS_NAME = "io.github.deartibusnovis.DockLauncher"
BUS_PATH = "/io/github/deartibusnovis/DockLauncher"

_windows = []       # ultima risposta dell'estensione
_pending = None     # richiesta in corso
_available = None   # None finche' non arriva la prima risposta


def norm(path: str) -> str:
    return os.path.normpath(path) if path else ""


def _call(method: str, *args):
    msg = QDBusMessage.createMethodCall(BUS_NAME, BUS_PATH, BUS_NAME, method)
    msg.setArguments(list(args))
    return QDBusConnection.sessionBus().asyncCall(msg, 3000)


def _on_reply(watcher):
    global _windows, _pending, _available
    _pending = None
    reply = watcher.reply()
    ok = reply.type() == QDBusMessage.MessageType.ReplyMessage
    if ok:
        try:
            _windows = json.loads(reply.arguments()[0])
        except (ValueError, IndexError, TypeError):
            log.warning("risposta non valida dall'estensione di GNOME")
            _windows = []
    else:
        _windows = []
    if ok != _available:
        _available = ok
        if ok:
            log.info("estensione di GNOME attiva: app aperte disponibili")
        else:
            log.info("estensione di GNOME non attiva: app aperte non disponibili (%s)", reply.errorName())
    watcher.deleteLater()


def _refresh():
    global _pending
    if _pending is None:
        _pending = QDBusPendingCallWatcher(_call("ListWindows"))
        _pending.finished.connect(_on_reply)


def _exe_of_pid(pid: int) -> str:
    try:
        return os.readlink(f"/proc/{int(pid)}/exe")
    except (OSError, ValueError):
        return ""


def running_windows(all_desktops: bool = True) -> dict:
    _refresh()
    found = {}
    for w in _windows:
        if not all_desktops and not w.get("current"):
            continue
        for key in {w.get("app", ""), _exe_of_pid(w.get("pid", 0))} - {""}:
            found.setdefault(key, []).append(w["id"])
    return found


def target_exe(path: str):
    if not path:
        return None
    p = os.path.expanduser(os.path.expandvars(path))
    if p.lower().endswith(".desktop"):
        return os.path.basename(p)
    if "/" not in p:
        p = shutil.which(p) or ""
    return os.path.realpath(p) if p else None


def activate(ids) -> bool:
    if not ids:
        return False
    _call("Activate", json.dumps(list(ids)))
    return True
