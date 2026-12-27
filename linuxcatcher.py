#!/usr/bin/env python
# File: linuxcatcher.py
#
# v0.19.0, solo Linux: chiusura di menu e pannelli con un clic fuori.
#
# Su Wayland il dock non viene avvisato dei clic sulle finestre delle altre
# applicazioni ne' sul desktop. Mentre un menu o un pannello e' aperto, una
# finestra invisibile copre gli schermi e raccoglie quel clic, che quindi non
# arriva alla finestra sottostante. Le finestre del dock restano scoperte:
# sono tolte dalla zona che riceve il mouse.

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QGuiApplication, QRegion
from PySide6.QtWidgets import QApplication, QMenu, QWidget

import linuxapi


class ClickCatcher(QWidget):
    def __init__(self, dock):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.X11BypassWindowManagerHint
                         | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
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
