#!/usr/bin/env python
# File: linuxcatcher.py
#
# v0.19.0, solo Linux: finestre invisibili che sentono il mouse al posto del dock.
#
#   ClickCatcher   chiude menu e pannelli con un clic fuori
#   EdgeStrip      fa riapparire la barra nascosta quando il mouse tocca il bordo
#                  e la tiene visibile finche' il mouse e' li' vicino
#   EdgeLog        scrive in dock.log le comparse della barra durate poco
#
# Su Wayland il dock non viene avvisato dei clic sulle finestre delle altre
# applicazioni ne' sul desktop. Mentre un menu o un pannello e' aperto, una
# finestra invisibile copre gli schermi e raccoglie quel clic, che quindi non
# arriva alla finestra sottostante. Le finestre del dock restano scoperte:
# sono tolte dalla zona che riceve il mouse.
#
# Per lo stesso motivo la posizione del mouse (QCursor.pos) resta ferma all'ultimo
# punto toccato su una finestra del dock. Con la barra nascosta non ce n'e' nessuna
# sullo schermo: ne serve una sottile sul bordo.

import logging
import time
from collections import deque

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QCursor, QGuiApplication, QRegion
from PySide6.QtWidgets import QApplication, QMenu, QWidget

import linuxapi
import linuxkeys

log = logging.getLogger("dock.autohide")

FLAGS = (Qt.FramelessWindowHint | Qt.Tool | Qt.X11BypassWindowManagerHint
         | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
MARGIN = 8         # fascia attorno alla barra in cui il mouse conta come vicino, px
REDRAWS = 4        # ridisegni dopo un cambio della zona del mouse (vedi _Catcher)
LOG_FIRST = 10     # comparse della barra sempre registrate dopo l'avvio (vedi EdgeLog)
LOG_SHORT_S = 4    # poi solo quelle durate meno di cosi'
LOG_MAX = 60       # e non piu' di tante per ogni avvio
SETTLE_S = 0.15    # ingressi da ignorare appena la striscia compare (vedi EdgeStrip)


class _Catcher(QWidget):
    # Base delle finestre invisibili. Mutter applica una nuova zona del mouse solo
    # quando la finestra viene ridisegnata: dopo ogni cambio la ridisegno per alcuni
    # giri del timer, altrimenti resta attiva la zona precedente.
    def __init__(self, dock):
        super().__init__(None, FLAGS)
        self.dock = dock
        self.region = None
        self.scale = 0.0   # scala dello schermo con cui e' stata applicata la zona
        self.redraws = 0
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

    def apply_region(self, region) -> bool:
        k = self.devicePixelRatioF()
        if region != self.region or k != self.scale:
            if not linuxapi.set_input_rects(self, list(region)):
                return False
            self.region = region
            self.scale = k
            self.redraws = REDRAWS
        if self.redraws:
            self.redraws -= 1
            self.update()
        return True


class ClickCatcher(_Catcher):
    def __init__(self, dock):
        super().__init__(dock)
        self.setWindowTitle("Dock clic esterni")

    def sync(self):
        # Chiamata dal timer del dock: mostra, aggiorna o nasconde la finestra
        app = QApplication.instance()
        menus = [w for w in app.topLevelWidgets() if isinstance(w, QMenu) and w.isVisible()]
        panels = self.dock._open_panels()
        # Un dialogo aperto deve restare utilizzabile
        if not (menus or panels) or app.activeModalWidget() is not None:
            if self.isVisible():
                self.hide()
            self.region = None
            return
        if not self.isVisible() and QGuiApplication.mouseButtons() != Qt.NoButton:
            return   # il rilascio del clic che apre il menu deve arrivare al menu
        # Un pixel in meno a destra: GNOME tratta come app a schermo intero una finestra
        # di questo tipo grande esattamente quanto lo schermo, e nasconde barra
        # superiore e Dash to Dock
        area = QGuiApplication.primaryScreen().virtualGeometry().adjusted(0, 0, -1, 0)
        region = QRegion(area)
        bar = self.dock.input_rect
        if bar is not None:
            region -= QRegion(bar.translated(self.dock.mapToGlobal(bar.topLeft()) - bar.topLeft()))
        for w in menus + panels:
            region -= QRegion(w.frameGeometry())
        region.translate(-area.topLeft())
        if self.geometry() != area:
            self.setGeometry(QRect(area))
        if not self.isVisible():
            self.region = None
            self.show()
        if not self.apply_region(region):
            self.hide()   # senza la zona ritagliata coprirebbe anche il dock

    def mousePressEvent(self, ev):
        # Un menu aperto lo chiude gia' Qt
        self.dock._close_panels()
        self.sync()


class EdgeLog:
    # Diagnosi della barra che sparisce mentre il mouse e' sopra: a ogni scomparsa
    # una riga con gli ultimi eventi e la posizione vera del mouse, chiesta
    # all'estensione (senza estensione manca).
    def __init__(self, dock):
        self.dock = dock
        self.events = deque(maxlen=16)
        self.shown_at = None
        self.count = 0
        self.lines = 0
        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda s: self.screen("aggiunto", s))
        app.screenRemoved.connect(lambda s: self.screen("tolto", s))
        for s in app.screens():
            self.watch(s)

    def watch(self, s):
        s.availableGeometryChanged.connect(lambda _: self.screen("cambiato", s))

    def screen(self, what: str, s):
        log.info("schermo %s %s: %s, disponibile %s", s.name(), what, s.geometry().getRect(),
                 s.availableGeometry().getRect())
        self.note("schermo-" + what)
        if what == "aggiunto":
            self.watch(s)

    def note(self, text: str, pos=None):
        self.events.append((time.monotonic(), text + (f"({pos.x()},{pos.y()})" if pos is not None else "")))

    def slide(self, hide: bool):
        now = time.monotonic()
        if not hide:
            self.note("appare")
            self.shown_at = now
            return
        self.note("si nasconde")
        if self.shown_at is None:
            return   # prima scomparsa dopo l'avvio
        lasted, self.shown_at = now - self.shown_at, None
        self.count += 1
        if self.lines >= LOG_MAX or (self.count > LOG_FIRST and lasted >= LOG_SHORT_S):
            return
        self.lines += 1
        trail = " ".join(f"{t - now:+.2f}:{e}" for t, e in self.events)
        d = self.dock
        bar = d.input_rect.translated(d.pos()).getRect() if d.input_rect is not None else None
        real = (d.pos().toTuple(), linuxapi.real_pos(d), linuxapi.real_pos(d.strip), d.devicePixelRatioF())
        linuxkeys.ask_pointer(lambda p, n=self.count: log.info(
            "comparsa %d durata %.1f s, mouse=%s barra=%s bordo=%s schermo=%s finestre=%s, eventi: %s", n, lasted,
            p.toTuple() if p is not None else "?", bar, d.strip.geometry().getRect(),
            d.strip.screen().availableGeometry().getRect(), real, trail))


class EdgeStrip(_Catcher):
    # Presente finche' l'autohide e' attivo. Con la barra nascosta riceve il mouse
    # solo la striscia sul bordo; con la barra visibile anche lo spazio tra bordo e
    # barra (edge_gap) e MARGIN px attorno, tolte le altre finestre del dock.
    def __init__(self, dock, height: int):
        super().__init__(dock)
        self.zone = height
        self.inside = False
        self.shown_at = 0.0
        self.left_at = 0.0       # quando e dove il mouse e' uscito da striscia o barra
        self.left_pos = None
        self.log = EdgeLog(dock)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setWindowTitle("Dock bordo")

    def sync(self, on: bool, hidden: bool):
        # on: autohide attivo; hidden: barra fuori dallo schermo
        if not on:
            if self.isVisible():
                self.hide()
            self.inside = False
            self.region = None
            return
        dock = self.dock
        scr = QGuiApplication.screenAt(dock.center.toPoint()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        top = dock.edge == "top"
        w = int(dock.base_width()) + 2 * MARGIN
        h = int(dock.bar_h()) + dock.gap() + MARGIN
        area = QRect(int(dock.center.x() - w / 2), g.y() if top else g.y() + g.height() - h, w, h)
        if hidden:
            y = area.y() if top else area.y() + h - self.zone
            region = QRegion(area.x() + MARGIN, y, w - 2 * MARGIN, self.zone)
        else:
            region = QRegion(area)
            if dock.input_rect is not None:
                region -= QRegion(dock.input_rect.translated(dock.pos()))
            for p in QApplication.topLevelWidgets():
                if p.isVisible() and (isinstance(p, QMenu) or p.isModal()):
                    region -= QRegion(p.frameGeometry())
            for p in dock._open_panels():
                region -= QRegion(p.frameGeometry())
        region.translate(-area.topLeft())
        if self.geometry() != area:
            self.setGeometry(area)
            self.region = None
        if not self.isVisible():
            self.inside = False
            self.shown_at = time.monotonic()
            self.show()
        if not self.apply_region(region):
            self.hide()   # senza la zona ritagliata coprirebbe la barra

    def mousePressEvent(self, ev):
        # Vale come clic fuori: lo riceve questa finestra e non ClickCatcher
        self.dock._close_panels()

    def note_leave(self, who="barra"):
        self.log.note("esce-" + who, QCursor.pos())
        self.left_at = time.monotonic()
        self.left_pos = QCursor.pos()

    def stale_enter(self, pos) -> bool:
        # Per XWayland il mouse resta nell'ultimo punto toccato: la barra che si
        # nasconde ci passa sopra e riceve un ingresso falso, che la richiamerebbe
        return (self.dock.hide_anim.endValue() == 1.0 and pos == self.left_pos
                and time.monotonic() - self.left_at > SETTLE_S)

    def enterEvent(self, ev):
        # Appena la striscia compare arriva un ingresso falso, se l'ultima posizione
        # nota del mouse era qui; un movimento invece e' sempre vero
        pos = ev.globalPosition().toPoint()
        ok = time.monotonic() - self.shown_at > SETTLE_S and not self.stale_enter(pos)
        self.log.note("entra-bordo" if ok else "ignorato-bordo", pos)
        if ok:
            self.inside = True

    def mouseMoveEvent(self, ev):
        if not self.inside:
            self.log.note("muove-bordo", ev.globalPosition().toPoint())
        self.inside = True

    def leaveEvent(self, ev):
        self.inside = False
        self.note_leave("bordo")

    def dragEnterEvent(self, ev):
        # File trascinato verso la barra nascosta: la richiamo, il rilascio avviene li'
        self.inside = True
        ev.accept()

    def dragLeaveEvent(self, ev):
        self.inside = False

    def dropEvent(self, ev):
        self.inside = False
        ev.ignore()
