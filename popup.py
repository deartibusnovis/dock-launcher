#!/usr/bin/env python
# File: popup.py
#
# Pannello a comparsa comune del dock: finestra senza bordi che si apre sopra
# (o sotto, se il dock sta in alto) un'icona, con lo stesso sfondo del dock
# (Acrylic, sfocato o tinta; con sfondo "trasparente" usa la tinta, altrimenti
# il testo sarebbe illeggibile).
#
# Lo usano le cartelle del dock (folder_panel.py) e, dal passo 5, i plugin.
#
# Comportamento:
#   - si posiziona centrato sull'icona di origine, dentro l'area di lavoro
#   - si chiude quando perde il focus (clic altrove), con Esc, o con close()
#   - durante un dialogo aperto dal pannello (proprieta', cambia icona) resta
#     aperto: le sottoclassi racchiudono il dialogo tra hold() e release()
#
# Le sottoclassi mettono il contenuto in self.body (QVBoxLayout).

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QVBoxLayout, QWidget

from sysapi import winapi

RADIUS = 12
MARGIN = 10      # distanza tra pannello e icona di origine
TINT_RGB = {"dark": (32, 32, 40), "light": (238, 238, 244)}
TINT_ALPHA = {"low": 0x50, "medium": 0x80, "high": 0xC0}


class PopupPanel(QWidget):
    def __init__(self, dock, anchor: QRect, up: bool):
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.dock = dock
        self.anchor = anchor
        self.up = up
        self.busy = 0
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 12, 14, 14)
        self.body.setSpacing(8)

    # ---- aspetto ----

    def dark(self) -> bool:
        from dock_window import theme_is_dark
        return theme_is_dark(self.dock.st)

    def text_color(self) -> str:
        return "#f2f2f2" if self.dark() else "#1a1a1a"

    def _tint(self) -> int:
        r, g, b = TINT_RGB["dark" if self.dark() else "light"]
        a = TINT_ALPHA.get(self.dock.st.get("tint", "medium"), 0x80)
        return (a << 24) | (r << 16) | (g << 8) | b

    def showEvent(self, ev):
        super().showEvent(ev)
        hwnd = int(self.winId())
        mode = self.dock.st.get("background", "acrylic")
        if mode in ("acrylic", "blur"):
            winapi.enable_blur(hwnd, self._tint(), acrylic=(mode == "acrylic"))
        else:
            winapi.disable_blur(hwnd)
        winapi.round_corners(hwnd)
        self.activateWindow()
        self.raise_()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        mode = self.dock.st.get("background", "acrylic")
        if mode in ("tint", "transparent"):
            r, g, b = TINT_RGB["dark" if self.dark() else "light"]
            p.fillPath(path, QColor(r, g, b, 235))
        p.setPen(QPen(QColor(255, 255, 255, 70) if self.dark() else QColor(0, 0, 0, 50), 1))
        p.drawPath(path)

    # ---- posizione ----

    def place(self):
        # Centrato sull'icona, sopra o sotto, sempre dentro l'area di lavoro
        self.adjustSize()
        scr = QGuiApplication.screenAt(self.anchor.center()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        w, h = self.width(), self.height()
        x = self.anchor.center().x() - w // 2
        y = self.anchor.top() - MARGIN - h if self.up else self.anchor.bottom() + MARGIN
        x = max(g.left() + 4, min(x, g.right() - w - 4))
        y = max(g.top() + 4, min(y, g.bottom() - h - 4))
        self.move(QPoint(x, y))

    def popup(self):
        self.place()
        self.show()
        # Passo 9b: il pannello prende subito il focus (tastiera, chiusura al clic fuori)
        QTimer.singleShot(0, self.grab_focus)

    def grab_focus(self):
        if not self.isVisible():
            return
        winapi.force_foreground(int(self.winId()))
        self.raise_()
        self.activateWindow()
        w = self.focusWidget() or self.nextInFocusChain()
        if w is not None:
            w.setFocus()

    # ---- chiusura ----

    def hold(self):
        self.busy += 1

    def release(self):
        self.busy = max(0, self.busy - 1)
        self.activateWindow()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == ev.Type.ActivationChange and not self.isActiveWindow():
            # Rimando il controllo: un dialogo figlio puo' prendere il focus subito dopo
            QTimer.singleShot(120, self._maybe_close)

    def _maybe_close(self):
        if self.busy or self.isActiveWindow():
            return
        active = QGuiApplication.focusWindow()
        if active is not None and active.transientParent() is self.windowHandle():
            return
        self.close()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(ev)
