#!/usr/bin/env python
# File: linuxkeys.py
#
# v0.19.0: scorciatoie globali su Linux.
#
# Su Wayland un'applicazione riceve i tasti solo quando ha il focus: la
# combinazione la riserva l'estensione in gnome-extension/, che avvisa il dock via
# D-Bus. GNOME spegne le estensioni a schermo bloccato: quando l'estensione
# ricompare sul bus, le scorciatoie vengono chieste di nuovo.
#
#   grab(id, tasti, testo)   tasti nella forma di GNOME, "<Control><Shift>v"
#   ungrab(id)
#   handler                  funzione chiamata con l'id quando si premono i tasti
#   ask_pointer(fn)          chiede dov'e' il mouse: fn(QPoint, o None se non si sa)
#   pressed_pos()            dove era il mouse, solo mentre gira handler

import logging

from PySide6.QtCore import SLOT, QObject, QPoint, Slot
from PySide6.QtDBus import QDBusConnection, QDBusMessage, QDBusPendingCallWatcher, QDBusServiceWatcher
from PySide6.QtGui import QGuiApplication

from linuxtasks import BUS_NAME, BUS_PATH, _call

log = logging.getLogger("dock.hotkeys")

handler = None
_wanted = {}      # id -> (tasti, testo)
_receiver = None
_asked = set()
_pos = None


def _point(x: float, y: float) -> QPoint:
    g = QGuiApplication.primaryScreen().virtualGeometry()
    return QPoint(g.x() + int(x * g.width()), g.y() + int(y * g.height()))


class _Receiver(QObject):
    def __init__(self):
        super().__init__()
        bus = QDBusConnection.sessionBus()
        bus.connect(BUS_NAME, BUS_PATH, BUS_NAME, "Pressed", self, SLOT("pressed(QString,double,double)"))
        self.watcher = QDBusServiceWatcher(BUS_NAME, bus, QDBusServiceWatcher.WatchForRegistration, self)
        self.watcher.serviceRegistered.connect(self.again)

    @Slot(str, float, float)
    def pressed(self, keys, x, y):
        global _pos
        _pos = _point(x, y)
        try:
            for hid in [i for i, (k, _) in _wanted.items() if k == keys]:
                if handler is not None:
                    handler(hid)
        finally:
            _pos = None

    @Slot(str)
    def again(self, _name):
        for keys, text in set(_wanted.values()):
            self.ask(keys, text)

    def ask(self, keys, text):
        w = QDBusPendingCallWatcher(_call("Grab", keys), self)
        w.finished.connect(lambda w: self.answered(w, text))

    def answered(self, w, text):
        reply = w.reply()
        if reply.type() != QDBusMessage.MessageType.ReplyMessage:
            log.info("scorciatoia %s non disponibile: estensione di GNOME assente o da aggiornare (%s)",
                     text, reply.errorName())
        elif reply.arguments() and reply.arguments()[0]:
            log.info("scorciatoia %s registrata", text)
        else:
            log.warning("scorciatoia %s rifiutata da GNOME: forse e' gia' in uso", text)
        w.deleteLater()


def grab(hid: int, keys: str, text: str):
    global _receiver
    if _receiver is None:
        _receiver = _Receiver()
    _wanted[hid] = (keys, text)
    _receiver.ask(keys, text)


def ungrab(hid: int):
    keys, _ = _wanted.pop(hid, ("", ""))
    if keys and all(k != keys for k, _ in _wanted.values()):
        _call("Ungrab", keys)


def ask_pointer(fn):
    w = QDBusPendingCallWatcher(_call("Pointer"))
    _asked.add(w)   # resta vivo fino alla risposta

    def done(w):
        a = w.reply().arguments() if w.reply().type() == QDBusMessage.MessageType.ReplyMessage else []
        _asked.discard(w)
        fn(_point(*a) if len(a) == 2 else None)
    w.finished.connect(done)


def pressed_pos():
    return _pos
