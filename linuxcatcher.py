#!/usr/bin/env python
# File: linuxcatcher.py
#
# v0.19.0, solo Linux: finestre invisibili che sentono il mouse al posto del dock.
#
#   ClickCatcher   chiude menu e pannelli con un clic fuori
#   EdgeStrip      fa riapparire la barra nascosta quando il mouse tocca il bordo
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

import time

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QGuiApplication, QRegion
from PySide6.QtWidgets import QApplication, QMenu, QWidget

import linuxapi


FLAGS = (Qt.FramelessWindowHint | Qt.Tool | Qt.X11BypassWindowManagerHint
         | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
SETTLE_S = 0.15    # ingressi da ignorare appena la striscia compare (vedi EdgeStrip)


class ClickCatcher(QWidget):
    def __init__(self, dock):
        super().__init__(None, FLAGS)
        self.dock = dock
        self.region = None
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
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
        area = QGuiApplication.primaryScreen().virtualGeometry()
        region = QRegion(area)
        bar = self.dock.input_rect
        if bar is not None:
            region -= QRegion(bar.translated(self.dock.mapToGlobal(bar.topLeft()) - bar.topLeft()))
        for w in menus + panels:
            region -= QRegion(w.frameGeometry())
        region.translate(-area.topLeft())
        if region == self.region and self.isVisible():
            return
        self.setGeometry(QRect(area))
        if not self.isVisible():
            self.show()
        if linuxapi.set_input_rects(self, list(region)):
            self.region = region
        else:
            self.hide()   # senza la zona ritagliata coprirebbe anche il dock

    def mousePressEvent(self, ev):
        # Un menu aperto lo chiude gia' Qt
        self.dock._close_panels()
        self.sync()


class EdgeStrip(QWidget):
    # Compare quando la barra e' nascosta e resta finche' il mouse non entra nella
    # barra. Toglierla prima farebbe credere al dock che il mouse sia ancora li'.
    def __init__(self, dock, height: int):
        super().__init__(None, FLAGS)
        self.dock = dock
        self.zone = height
        self.inside = False
        self.shown_at = 0.0
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setWindowTitle("Dock bordo")

    def sync(self, on: bool, hidden: bool):
        # on: autohide attivo; hidden: barra fuori dallo schermo
        if not on or self.dock.inside:
            if self.isVisible():
                self.hide()
            self.inside = False
        elif hidden and not self.isVisible():
            c = self.dock.center
            scr = QGuiApplication.screenAt(c.toPoint()) or QGuiApplication.primaryScreen()
            g = scr.availableGeometry()
            w = int(self.dock.base_width())
            y = g.y() if self.dock.edge == "top" else g.y() + g.height() - self.zone
            self.setGeometry(int(c.x() - w / 2), y, w, self.zone)
            self.inside = False
            self.shown_at = time.monotonic()
            self.show()

    def enterEvent(self, ev):
        # Appena la striscia compare arriva un ingresso falso, se l'ultima posizione
        # nota del mouse era qui; un movimento invece e' sempre vero
        if time.monotonic() - self.shown_at > SETTLE_S:
            self.inside = True

    def mouseMoveEvent(self, ev):
        self.inside = True

    def leaveEvent(self, ev):
        self.inside = False

    def dragEnterEvent(self, ev):
        # File trascinato verso la barra nascosta: la richiamo, il rilascio avviene li'
        self.inside = True
        ev.accept()

    def dragLeaveEvent(self, ev):
        self.inside = False

    def dropEvent(self, ev):
        self.inside = False
        ev.ignore()
