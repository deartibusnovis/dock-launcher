#!/usr/bin/env python
# File: dock_window.py
#
# Finestra del dock: barra orizzontale senza bordi, sempre in primo piano,
# centrata sul bordo basso dello schermo principale, con sfondo sfocato.
#
# Passo 2 del progetto: icone dal JSON e lancio al clic. Mancano ancora
# (passi successivi) l'ingrandimento al passaggio del mouse, il pannello delle
# cartelle, l'indicatore delle app aperte, il tray e il trascinamento.
#
# Passo 2b: tutto configurabile dalla UI, senza toccare dock.json.
#   Tasto destro su un'icona: Cambia icona, Icona predefinita, Proprieta',
#   Rimuovi dal dock. Su un separatore: Rimuovi.
#   Tasto destro su uno spazio vuoto: Aggiungi (app, file, URL, cartella,
#   separatore), Ricarica configurazione, Apri dock.json, Esci.
#   Trascinamento: .exe/.lnk/file/cartelle da Esplora file e URL dal browser
#   vengono aggiunti nel punto di rilascio; le icone del dock si riordinano
#   trascinandole lungo la barra (una linea indica il punto di inserimento).
#   Ogni modifica viene salvata subito in dock.json.
#
# Passo 3: ingrandimento stile macOS, spostamento e menu impostazioni.
#   Struttura a due finestre:
#     DockBackground  la sola barra, con lo sfondo (Acrylic, sfocato, tinta o
#                     trasparente); segue la larghezza della barra che cresce
#                     durante l'ingrandimento
#     DockWindow      finestra trasparente piu' alta della barra, di proprieta'
#                     dello sfondo (quindi sempre sopra di esso), che disegna
#                     icone, etichette e indicatori; lo spazio sopra la barra
#                     e' trasparente ai clic finche' il mouse non entra nel dock
#   Ingrandimento: ogni icona cresce con una curva gaussiana in base alla
#   distanza dal mouse; l'entrata e l'uscita del mouse sono animate; il nome
#   dell'icona sotto il mouse compare in un'etichetta sopra di essa; l'icona
#   cliccata rimbalza. Se la barra sta nella meta' alta dello schermo le icone
#   crescono verso il basso.
#   Sinistro su uno spazio vuoto e trascina: sposta il dock (calamita ai bordi
#   e al centro orizzontale, posizione salvata in proporzione allo schermo).
#   Doppio clic su uno spazio vuoto: torna alla posizione predefinita.
#   Destro su uno spazio vuoto: menu impostazioni (dimensione, ingrandimento,
#   sfondo, tema, tinta, blocco posizione, primo piano, dialogo Impostazioni).
#
# Passo 3b: menu e spostamento raggiungibili ovunque, aggancio a filo dei bordi.
#   Destro su un'icona: menu dell'icona con in fondo il sottomenu "Dock" che
#   contiene tutte le impostazioni; destro su un separatore: menu impostazioni.
#   Alt + sinistro e trascina in qualunque punto (icone comprese) sposta il dock;
#   sui separatori e sui bordi della barra basta il sinistro.
#   Il dock agganciato al bordo basso (o alto) resta a filo di quel bordo
#   dell'area di lavoro qualunque sia la dimensione delle icone, alla distanza
#   "edge_gap" (0 predefinito); in quel caso gli angoli verso il bordo sono
#   squadrati e solo quelli opposti arrotondati.
#
# Passo 4: cartelle. Il clic su una cartella apre FolderPanel (folder_panel.py)
#   sopra l'icona. Trascinando un'icona del dock, un file o un URL al centro di
#   una cartella del dock (che si evidenzia) l'elemento finisce dentro la
#   cartella invece che accanto.
#
# Passo 5: plugin (plugin_api.py, cartella plugins). I nodi "plugin" hanno
#   un'istanza viva per tutta la durata del dock: icona e badge disegnati dal
#   plugin, clic gestito dal plugin, voci proprie nel menu destro e una pagina
#   di impostazioni. Aggiungi > Plugin elenca i plugin trovati. Il dock non
#   ruba il focus (WS_EX_NOACTIVATE), cosi' un plugin sa qual era la finestra
#   attiva; le scorciatoie globali dei plugin passano da RegisterHotKey.
#
# Passo 5b: ogni scorciatoia di plugin ha il flag hotkey_enabled nel config del
#   nodo; set_hotkeys_enabled la accende o spegne al volo (menu destro
#   dell'icona o impostazioni del plugin) senza riavviare il plugin.
#
# Passo 6: app aperte, tray e avvio con Windows.
#   Ogni 1,5 s tasks.running_windows() elenca le finestre principali per
#   eseguibile; le app del dock (.exe o .lnk verso un .exe) che ne hanno una
#   mostrano un puntino verso il bordo dello schermo. Clic su un'app aperta:
#   la porta in primo piano (o la riduce se e' gia' davanti); Maiusc+clic o
#   clic centrale: nuova istanza. Icona nella tray: clic = mostra/nascondi il
#   dock, tasto destro = menu completo. (v0.17.5: anche nei pannelli delle
#   cartelle; voce "Nuova finestra" nel menu delle app aperte; opzione per
#   icona "Apri sempre una nuova finestra", campo new_window del nodo.)
#   "Avvio con Windows" scrive la chiave
#   Run dell'utente (winapi.autostart_set).
#
# Passo 7: nascondi automaticamente (solo con il dock agganciato a un bordo).
#   Un timer da 100 ms guarda la posizione del mouse: se resta lontano dal dock
#   per autohide_delay ms la barra scivola fuori dallo schermo oltre il bordo;
#   avvicinando il mouse al bordo (fascia di 3 px piu' l'eventuale barra delle
#   applicazioni) nella zona orizzontale del dock, la barra rientra. Non si
#   nasconde con menu, pannelli, dialoghi aperti o durante un trascinamento.
#
# Passo 8: tema di icone (themes.py). build() imposta il tema da
#   settings["icon_theme"] prima di generare le icone; si sceglie dal
#   menu "Tema icone" o dal dialogo Impostazioni.
#
# Passo 9b: con il pannello di una cartella aperto, passando il mouse su
#   un'altra cartella del dock (anche dinamica) per SWITCH_MS il pannello si
#   chiude e si apre quello della nuova cartella, come i menu di una barra.
#
# Passo 9c: colore dello sfondo diverso tra dock attivo (mouse sopra, menu o
#   pannello aperti) e inattivo: settings color_active / color_inactive in
#   formato #AARRGGBB, vuoti = colore da tema e tinta. Lo stato si controlla
#   nel timer dell'autohide (100 ms) e lo sfondo si ricolora solo al cambio.
#
# Passo 9d: apertura delle cartelle al passaggio del mouse (opzione
#   hover_open, sosta hover_open_delay ms), voce "Informazioni sul dock".
#
# Passo 11: chiusura dei pannelli (cartelle e plugin) quando il mouse resta
#   fuori dal pannello e dalla barra per leave_close_delay ms (opzione
#   leave_close). Il controllo gira nel timer dell'autohide; non chiude con
#   menu o dialoghi aperti, tasti del mouse premuti, pannello in hold() o
#   testo scritto nel campo di ricerca del pannello.
#
# Passo 16 (v0.16.0): trascinando un'icona sulla fascia centrale di un'altra
#   icona della barra (app, file, link) si crea una cartella con le due
#   (_merge_target, _apply_merge) e si chiede subito il nome.
#
# v0.17.1: istanza unica. All'avvio il dock cerca una copia gia' attiva
#   (QLocalServer con nome per utente): se c'e' le chiede di farsi vedere
#   (summon: annulla l'autohide per SUMMON_HOLD s e porta in primo piano) e
#   si chiude. Opzione allow_multiple ("Consenti piu' istanze") per tornare
#   al comportamento precedente. Diagnosi dell'autohide: se il mouse resta
#   sulla fascia del bordo per EDGE_DIAG_S con la barra nascosta, una riga
#   di log (al massimo una al minuto) con posizione, schermo e stato.
#
# v0.17.2: i drop da Explorer sono accettati come collegamento o copia, mai come
#   spostamento (dnd.py): prima Explorer cestinava il file d'origine. I .lnk e
#   .url trascinati vengono copiati in %APPDATA%\dock\links\trascinati.
#   Controllo degli aggiornamenti (updater.py): voci "Controlla aggiornamenti",
#   "Controlla aggiornamenti ora" e, se c'e' una versione nuova, "Aggiorna a ...".
#
# Tasto destro sulla barra: Ricarica configurazione, Apri dock.json, Esci.
# La finestra e' di tipo Tool, quindi non compare nella barra delle applicazioni.
#
# Avvio di prova:  .venv\Scripts\python.exe dock_window.py

import ctypes
import logging
import math
import os
import sys
import threading
import time
from urllib.parse import urlparse

from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QEasingCurve, QEvent, QObject, QMimeData, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QActionGroup, QColor, QCursor, QDrag, QFont, QFontMetrics, QGuiApplication, QIcon, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap, QRegion,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QMenu, QMessageBox, QSystemTrayIcon, QWidget

import config
import dnd
import icons
import themes
import updater
from sysapi import WINDOWS, tasks, winapi
from version import display_version
from editor import PropertiesDialog
from folder_panel import FolderPanel, fill_sort_menu
from icon_picker import IconPicker
from plugin_api import PluginSettingsDialog, discover

log = logging.getLogger("dock.window")

PADDING = 8        # margine interno della barra
SPACING = 6        # spazio tra le icone
BOTTOM_GAP = 8     # distanza dal bordo dello schermo
TINT = 0x50202028  # colore della tinta Acrylic, ARGB
MIME_NODE = "application/x-dock-node"  # trascinamento interno: contiene l'id del nodo
APP_EXT = (".exe", ".lnk", ".bat", ".cmd", ".ps1", ".msc", ".url")

SNAP = 20          # distanza di aggancio ai bordi e al centro durante lo spostamento
SCREEN_SETTLE_MS = 500   # attesa dopo un cambio di schermi prima di ricalcolare la posizione
RADIUS = 8         # raggio degli angoli della barra
SEP_W = 9          # larghezza di un separatore
LABEL_H = 30       # spazio riservato all'etichetta sopra l'icona ingrandita
BOUNCE_S = 0.9     # durata del rimbalzo al lancio, secondi
CONFIG_WATCH_MS = 1000  # ogni quanto controllare se dock.json e' cambiato da fuori
HOVER_MS = 160     # durata dell'animazione di entrata/uscita del mouse
HIDE_MS = 220      # durata dello scivolamento dell'autohide
EDGE_ZONE = 3      # px dal bordo che fanno ricomparire il dock nascosto
SUMMON_HOLD = 3    # s in cui il dock richiamato da un secondo avvio resta visibile
EDGE_DIAG_S = 2    # s col mouse sul bordo e barra nascosta prima della riga di log
INSTANCE_NAME = "DockLauncher-" + (os.environ.get("USERNAME") or os.environ.get("USER") or "user")
SWITCH_MS = 180    # sosta del mouse su un'altra cartella prima di cambiare pannello

TINT_RGB = {"dark": (32, 32, 40), "light": (238, 238, 244)}
TINT_ALPHA = {"low": 0x30, "medium": 0x58, "high": 0xA0}


def theme_is_dark(settings: dict) -> bool:
    t = settings.get("theme", "dark")
    if t == "system":
        return QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light
    return t != "light"


class HotkeyFilter(QAbstractNativeEventFilter):
    # Riceve WM_HOTKEY e chiama la funzione registrata dal plugin
    def __init__(self, dock):
        super().__init__()
        self.dock = dock

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == winapi.WM_HOTKEY:
                entry = self.dock.hotkeys.get(int(msg.wParam))
                if entry is not None:
                    QTimer.singleShot(0, entry[1])
                    return True, 0
        return False, 0


def window_flags(settings: dict):
    f = Qt.FramelessWindowHint | Qt.Tool
    if settings.get("topmost", True):
        f |= Qt.WindowStaysOnTopHint
    if not WINDOWS:
        f |= Qt.WindowDoesNotAcceptFocus   # su Windows ci pensa winapi.set_noactivate
    return f


# v0.18.0/v0.18.1: stili dello sfondo (impostazione "style")
#   glass     Vetro: il materiale dell'impostazione "background" (acrylic, blur, tint, transparent)
#   flat      tinta unita
#   gradient  sfumatura verticale
#   minimal   quasi trasparente, solo una linea sottile
#   mica      materiale di sistema di Windows 11 (ripiego su acrylic)
#   shelf     ripiano 3D in prospettiva con riflesso (solo dock in basso)
#   image     immagine dell'utente a 9 fette
STYLES = ("glass", "flat", "gradient", "minimal", "mica", "shelf", "image")
BLUR_STYLES = ("glass", "mica")   # stili che sfocano l'intera finestra: niente ombra
MATERIAL_STYLES = ("glass", "shelf")  # stili a cui si applica il materiale ("background")
SHADOW_M = 14                     # margine attorno alla barra per l'ombra
DROP_LINK_CHOICES = [("Copia", "copy"), ("Sposta", "move"), ("Chiedi ogni volta", "ask")]
STYLE_CHOICES = [("Vetro", "glass"), ("Flat", "flat"), ("Gradiente", "gradient"), ("Minimal", "minimal"),
                 ("Mica (Windows 11)", "mica"), ("Ripiano 3D", "shelf"), ("Immagine", "image")]
MATERIAL_CHOICES = [("Acrylic", "acrylic"), ("Sfocato", "blur"), ("Solo tinta", "tint"), ("Trasparente", "transparent")]
if not winapi.HAS_BLUR:
    STYLE_CHOICES = [s for s in STYLE_CHOICES if s[1] != "mica"]
    MATERIAL_CHOICES = [m for m in MATERIAL_CHOICES if m[1] not in ("acrylic", "blur")]


def shelf_lift(settings: dict) -> int:
    # Ripiano 3D: le icone salgono di meta' profondita', cosi' poggiano a meta' ripiano
    if settings.get("style", "glass") != "shelf":
        return 0
    return int(max(8, int(settings.get("icon_size", 48)) * 0.28))


class DockBackground(QWidget):
    # Sfondo della barra: finestra separata, cosi' la sfocatura copre solo la barra
    def __init__(self, settings: dict, flags):
        super().__init__(None, flags)
        self.settings = settings
        self.edge = None  # "bottom" / "top" quando la barra e' a filo di un bordo
        self.up = True    # v0.18.1: barra nella meta' bassa dello schermo (icone che crescono verso l'alto)
        self.active = False  # passo 9c: dock attivo (mouse sopra, menu o pannelli aperti)
        self._img = (None, None)  # v0.18.1: (percorso, QPixmap) dello stile Immagine
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        if not WINDOWS:
            winapi.setup_window(self)
            self.setWindowFlag(Qt.WindowTransparentForInput, True)
        self.setWindowTitle("Dock sfondo")

    # ---- stile ----

    def style(self) -> str:
        st = self.settings.get("style", "glass")
        if st not in STYLES:
            return "glass"
        if st == "shelf" and not self.up:
            return "flat"   # il ripiano ha senso solo con il dock in basso
        return st

    def material(self) -> str:
        # Materiale effettivo: vale per Vetro e (v0.18.1) per il Ripiano 3D
        if self.style() not in MATERIAL_STYLES:
            return "tint"
        return self.settings.get("background", "acrylic")

    def blurs(self) -> bool:
        st = self.style()
        return st == "mica" or (st in MATERIAL_STYLES and self.material() in ("acrylic", "blur"))

    def margin(self) -> int:
        # Spazio attorno alla barra per l'ombra (solo stili dipinti, la sfocatura riempirebbe il margine)
        if self.settings.get("style_shadow") and not self.blurs() and self.style() != "mica":
            return SHADOW_M
        return 0

    def shelf_geom(self, rect: QRectF):
        # Ripiano 3D: piano in prospettiva (trapezio) e faccia frontale, in coordinate della finestra
        lift = shelf_lift(self.settings)
        front = rect.bottom() - PADDING
        back = front - 2 * lift
        inset = max(10.0, rect.width() * 0.045)
        trap = QPainterPath()
        trap.moveTo(rect.left() + inset, back)
        trap.lineTo(rect.right() - inset, back)
        trap.lineTo(rect.right(), front)
        trap.lineTo(rect.left(), front)
        trap.closeSubpath()
        face = QRectF(rect.left(), front, rect.width(), max(4.0, PADDING - 3))
        return trap, face, back, front, inset

    def radius(self) -> float:
        try:
            return max(0.0, float(self.settings.get("style_radius", RADIUS)))
        except (TypeError, ValueError):
            return float(RADIUS)

    def opacity(self) -> float:
        try:
            return min(1.0, max(0.0, float(self.settings.get("style_opacity", 100)) / 100.0))
        except (TypeError, ValueError):
            return 1.0

    def shape(self, rect: QRectF) -> QPainterPath:
        # Rettangolo arrotondato; a filo di un bordo restano squadrati gli angoli verso il bordo
        rad = self.radius()
        path = QPainterPath()
        path.addRoundedRect(rect, rad, rad)
        if self.edge == "bottom":
            sq = QPainterPath()
            sq.addRect(QRectF(rect.left(), rect.center().y(), rect.width(), rect.height() / 2))
            path = path.united(sq)
        elif self.edge == "top":
            sq = QPainterPath()
            sq.addRect(QRectF(rect.left(), rect.top(), rect.width(), rect.height() / 2))
            path = path.united(sq)
        return path

    def inner(self) -> QRectF:
        m = self.margin()
        return QRectF(self.rect()).adjusted(m, m, -m, -m)

    def set_edge(self, edge, up=None):
        if up is not None:
            self.up = up
        if edge != self.edge:
            self.edge = edge
            if self.isVisible():
                winapi.round_corners(int(self.winId()), on=self._dwm_round())
        self._update_mask()

    def _dwm_round(self) -> bool:
        return self.edge is None and self.blurs() and self.style() != "shelf"

    def _update_mask(self):
        # Con gli angoli DWM spenti la forma la da' la maschera (SetWindowRgn).
        # Serve solo agli stili che sfocano: gli altri dipingono la forma da se'.
        if self.style() == "shelf" and self.blurs():
            # v0.18.1: sfocatura ritagliata sul ripiano (piano + faccia), sopra resta trasparente
            trap, face, _, _, _ = self.shelf_geom(QRectF(self.rect()))
            fp = QPainterPath()
            fp.addRect(face)
            poly = trap.united(fp).toFillPolygon().toPolygon()
            self.setMask(QRegion(poly))
        elif self.edge is None or not self.blurs():
            self.clearMask()
        else:
            poly = self.shape(QRectF(self.rect())).toFillPolygon().toPolygon()
            self.setMask(QRegion(poly))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.edge is not None or self.style() == "shelf":
            self._update_mask()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.apply_style()

    def tint_rgba(self):
        # Colore dello sfondo per lo stato attuale: personalizzato o da tema e tinta
        key = "color_active" if self.active else "color_inactive"
        val = self.settings.get(key) or self.settings.get("color_active") or ""
        c = QColor(val) if val else QColor()
        if c.isValid():
            return c.red(), c.green(), c.blue(), c.alpha()
        dark = theme_is_dark(self.settings)
        r, g, b = TINT_RGB["dark" if dark else "light"]
        return r, g, b, TINT_ALPHA.get(self.settings.get("tint", "medium"), 0x58)

    def _custom(self) -> bool:
        return bool(self.settings.get("color_active") or self.settings.get("color_inactive"))

    def set_active(self, on: bool):
        if on != self.active:
            self.active = on
            if self._custom():
                self.apply_style()

    def apply_style(self):
        hwnd = int(self.winId())
        st = self.style()
        mode = self.settings.get("background", "acrylic")
        r, g, b, a = self.tint_rgba()
        a = int(a * self.opacity())
        if st == "mica":
            winapi.disable_blur(hwnd)
            if not winapi.set_backdrop(hwnd, winapi.DWMSBT_MAINWINDOW):
                # Windows senza Mica: acrylic con tinta piena come ripiego
                winapi.enable_blur(hwnd, (min(255, a + 0x40) << 24) | (r << 16) | (g << 8) | b, acrylic=True)
        elif st in MATERIAL_STYLES and mode in ("acrylic", "blur"):
            winapi.set_backdrop(hwnd, winapi.DWMSBT_NONE)
            winapi.enable_blur(hwnd, (a << 24) | (r << 16) | (g << 8) | b, acrylic=(mode == "acrylic"))
        else:
            winapi.set_backdrop(hwnd, winapi.DWMSBT_NONE)
            winapi.disable_blur(hwnd)
        winapi.round_corners(hwnd, on=self._dwm_round())
        self._update_mask()
        self.update()

    # ---- disegno ----

    def _border(self, p, path):
        w = self.settings.get("style_border_width", 1)
        try:
            w = float(w)
        except (TypeError, ValueError):
            w = 1.0
        if w <= 0:
            return
        val = self.settings.get("style_border_color", "")
        c = QColor(val) if val else QColor()
        if not c.isValid():
            c = QColor(255, 255, 255, 60) if theme_is_dark(self.settings) else QColor(0, 0, 0, 45)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(c, w))
        p.drawPath(path)

    def _shadow(self, p, rect):
        # Ombra morbida: anelli concentrici sempre piu' trasparenti attorno alla forma
        m = self.margin()
        if not m:
            return
        p.setPen(Qt.NoPen)
        for i in range(m, 0, -2):
            k = 1.0 - i / m
            path = self.shape(rect.adjusted(-i, -i + 3, i, i + 3))
            p.fillPath(path, QColor(0, 0, 0, int(10 * k * k + 2)))

    def paintEvent(self, ev):
        st = self.style()
        rect = self.inner().adjusted(0.5, 0.5, -0.5, -0.5)
        path = self.shape(rect)
        mode = self.settings.get("background", "acrylic")
        op = self.opacity()
        r, g, b, a = self.tint_rgba()
        dark = theme_is_dark(self.settings)
        if st == "glass" and mode == "transparent":
            # v0.10.1: in trasparente si usa il colore personalizzato dello stato
            # attuale, se c'e' (es. trasparente da inattivo, velato da attivo)
            key = "color_active" if self.active else "color_inactive"
            val = self.settings.get(key) or (self.settings.get("color_active") if not self.active else "")
            c = QColor(val) if val else QColor()
            if not c.isValid() or c.alpha() == 0:
                return
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            c.setAlpha(int(c.alpha() * op))
            p.fillPath(path, c)
            self._border(p, path)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if st == "glass":
            if mode == "tint":
                p.fillPath(path, QColor(r, g, b, int((a if self._custom() else min(255, a + 0x30)) * op)))
            # Bordo sottile per staccare la barra da sfondi chiari
            self._border(p, path)
        elif st == "mica":
            self._border(p, path)
        elif st == "flat":
            self._shadow(p, rect)
            p.fillPath(path, QColor(r, g, b, int((a if self._custom() else 0xE6) * op)))
            self._border(p, path)
        elif st == "gradient":
            self._shadow(p, rect)
            base = QColor(r, g, b)
            top = base.lighter(150 if dark else 104)
            bot = base.darker(140 if dark else 112)
            al = int((a if self._custom() else 0xEE) * op)
            top.setAlpha(al)
            bot.setAlpha(al)
            grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            grad.setColorAt(0.0, top)
            grad.setColorAt(1.0, bot)
            p.fillPath(path, grad)
            # Riflesso di luce sulla meta' alta
            hl = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.center().y()))
            hl.setColorAt(0.0, QColor(255, 255, 255, int(46 * op)))
            hl.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillPath(path, hl)
            self._border(p, path)
        elif st == "minimal":
            self._shadow(p, rect)
            p.fillPath(path, QColor(r, g, b, int(0x22 * op)))
            c = QColor(255, 255, 255, int(110 * op)) if dark else QColor(0, 0, 0, int(90 * op))
            p.setPen(QPen(c, 1))
            # Solo una linea verso l'interno dello schermo; libera: linea sotto le icone
            y = rect.top() if self.up else rect.bottom()
            inset = self.radius()
            p.drawLine(QPointF(rect.left() + inset, y), QPointF(rect.right() - inset, y))
        elif st == "shelf":
            self._paint_shelf(p, rect, (r, g, b, a), op, dark)
        elif st == "image":
            self._shadow(p, rect)
            if not self._paint_image(p, rect, path, op):
                p.fillPath(path, QColor(r, g, b, int(0xE6 * op)))
            self._border(p, path)

    def _paint_shelf(self, p, rect, rgba, op, dark):
        # Ripiano 3D: piano in prospettiva (bordo posteriore piu' stretto), frontale
        # luminoso e spessore. Le icone poggiano a meta' profondita' (vedi shelf_lift).
        r, g, b, a = rgba
        trap, face_r, back, front, inset = self.shelf_geom(rect)
        mat = self.material()
        base = QColor(r, g, b)
        if mat == "transparent":
            # Solo i contorni: spigolo anteriore, linea di fondo e faccia frontale
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, int(200 * op)), 1.2))
            p.drawLine(QPointF(rect.left() + 1, front), QPointF(rect.right() - 1, front))
            p.setPen(QPen(QColor(255, 255, 255, int(90 * op)), 1))
            p.drawLine(QPointF(rect.left() + inset, back), QPointF(rect.right() - inset, back))
            p.drawLine(QPointF(rect.left() + inset, back), QPointF(rect.left(), front))
            p.drawLine(QPointF(rect.right() - inset, back), QPointF(rect.right(), front))
            p.drawRoundedRect(face_r.adjusted(0.5, 0.5, -0.5, -0.5), 2, 2)
            return
        if mat in ("acrylic", "blur"):
            # Vetro: la sfocatura (maschera della finestra) da' il colore, qui solo luce e spigoli
            hl = QLinearGradient(QPointF(0, back), QPointF(0, front))
            hl.setColorAt(0.0, QColor(255, 255, 255, int(70 * op)))
            hl.setColorAt(1.0, QColor(255, 255, 255, int(12 * op)))
            p.fillPath(trap, hl)
            fc = QColor(0, 0, 0, int(60 * op))
            p.fillRect(face_r, fc)
            p.setPen(QPen(QColor(255, 255, 255, int(210 * op)), 1.2))
            p.drawLine(QPointF(rect.left() + 1, front), QPointF(rect.right() - 1, front))
            p.setPen(QPen(QColor(255, 255, 255, int(70 * op)), 1))
            p.drawLine(QPointF(rect.left() + inset, back), QPointF(rect.right() - inset, back))
            return
        top = base.lighter(170 if dark else 102)
        bot = base.lighter(120 if dark else 96)
        al = int((a if self._custom() else 0xD8) * op)
        top.setAlpha(al)
        bot.setAlpha(al)
        # Ombra sotto il ripiano
        if self.settings.get("style_shadow"):
            sh = QPainterPath()
            sh.addRoundedRect(QRectF(rect.left() + 6, front + 3, rect.width() - 12, PADDING - 2), 4, 4)
            p.fillPath(sh, QColor(0, 0, 0, int(70 * op)))
        grad = QLinearGradient(QPointF(0, back), QPointF(0, front))
        grad.setColorAt(0.0, top)
        grad.setColorAt(1.0, bot)
        p.fillPath(trap, grad)
        # Spessore frontale
        face = QPainterPath()
        face.addRoundedRect(face_r, 2, 2)
        fc = base.darker(160 if dark else 125)
        fc.setAlpha(min(255, al + 20))
        p.fillPath(face, fc)
        # Spigolo anteriore luminoso
        p.setPen(QPen(QColor(255, 255, 255, int(200 * op)), 1.2))
        p.drawLine(QPointF(rect.left() + 1, front), QPointF(rect.right() - 1, front))
        p.setPen(QPen(QColor(255, 255, 255, int(60 * op)), 1))
        p.drawLine(QPointF(rect.left() + inset, back), QPointF(rect.right() - inset, back))

    def _paint_image(self, p, rect, path, op) -> bool:
        # Immagine dell'utente a 9 fette: angoli fissi, lati e centro stirati
        src = self.settings.get("style_image", "")
        if not src:
            return False
        if self._img[0] != src:
            pm = QPixmap(os.path.expandvars(src))
            self._img = (src, pm if not pm.isNull() else None)
        pm = self._img[1]
        if pm is None:
            return False
        try:
            s = int(self.settings.get("style_slice", 16))
        except (TypeError, ValueError):
            s = 16
        s = max(0, min(s, pm.width() // 2 - 1, pm.height() // 2 - 1, int(rect.width() // 2), int(rect.height() // 2)))
        p.save()
        p.setClipPath(path)
        p.setOpacity(op)
        W, H = pm.width(), pm.height()
        xs = [0, s, W - s, W]
        ys = [0, s, H - s, H]
        dx = [rect.left(), rect.left() + s, rect.right() - s, rect.right()]
        dy = [rect.top(), rect.top() + s, rect.bottom() - s, rect.bottom()]
        for i in range(3):
            for j in range(3):
                sr = QRectF(xs[j], ys[i], xs[j + 1] - xs[j], ys[i + 1] - ys[i])
                dr = QRectF(dx[j], dy[i], dx[j + 1] - dx[j], dy[i + 1] - dy[i])
                if sr.width() > 0 and sr.height() > 0 and dr.width() > 0 and dr.height() > 0:
                    p.drawPixmap(dr, pm, sr)
        p.restore()
        return True


class MoveErrorDialog(QDialog):
    # v0.18.2: collegamenti trascinati che non si sono potuti spostare
    WIDTH = 460

    def __init__(self, errors, parent=None):
        import html
        from PySide6.QtWidgets import QDialogButtonBox, QHBoxLayout, QLabel, QStyle, QVBoxLayout
        super().__init__(parent)
        one = len(errors) == 1
        self.setWindowTitle("Spostamento non riuscito")
        icon = QLabel()
        icon.setPixmap(self.style().standardIcon(QStyle.SP_MessageBoxWarning).pixmap(40, 40))
        icon.setAlignment(Qt.AlignTop)
        title = QLabel("Non sono riuscito a spostare " + ("il collegamento." if one else "questi collegamenti."))
        f = title.font()
        f.setBold(True)
        f.setPointSizeF(f.pointSizeF() * 1.1)
        title.setFont(f)

        def para(text):
            lab = QLabel(text)
            lab.setTextFormat(Qt.RichText)
            lab.setWordWrap(True)
            lab.setFixedWidth(self.WIDTH)
            return lab

        rows = "".join(
            f"<tr><td style='padding:1px 16px 1px 0'><b>{html.escape(os.path.basename(p))}</b></td>"
            f"<td style='padding:1px 0'>{html.escape(msg)}</td></tr>" for p, msg in errors)
        first = para("<div align='justify'>" + (
            "L'ho copiato nel dock, quindi la voce funziona lo stesso; l'originale e' rimasto dove era."
            if one else
            "Li ho copiati nel dock, quindi le voci funzionano lo stesso; gli originali sono rimasti dove erano.")
            + "</div>")
        table = para(f"<table>{rows}</table>")
        why = para("<div align='justify'>Succede di solito con i collegamenti del desktop comune a tutti "
                   "gli utenti, che Windows lascia spostare solo con i permessi di amministratore:</div>"
                   "<div style='white-space:pre'>C:\\Users\\Public\\Desktop</div>")
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        text = QVBoxLayout()
        text.setSpacing(10)
        for w in (title, first, table, why):
            text.addWidget(w)
        top = QHBoxLayout()
        top.setSpacing(16)
        top.addWidget(icon)
        top.addLayout(text)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 14)
        lay.setSpacing(14)
        lay.addLayout(top)
        lay.addWidget(buttons)
        self.setFixedSize(self.sizeHint())


class DockWindow(QWidget):
    def __init__(self, cfg: config.DockConfig):
        flags = window_flags(cfg.settings)
        bg = DockBackground(cfg.settings, flags)
        # Lo sfondo e' il proprietario: Windows tiene questa finestra sempre sopra di esso
        super().__init__(bg, flags)
        self.bg = bg
        self.cfg = cfg
        self.setAttribute(Qt.WA_TranslucentBackground)
        if not WINDOWS:
            winapi.setup_window(self)
        self.input_rect = None    # v0.19.0, Linux: zona della finestra che riceve il mouse
        self.input_scale = 0.0    # scala dello schermo con cui e' stata applicata
        self.catcher = None       # v0.19.0, Linux: finestra che raccoglie i clic fuori da menu e pannelli
        self.strip = None         # v0.19.0, Linux: striscia dell'autohide
        if not WINDOWS:
            from linuxcatcher import ClickCatcher, EdgeStrip
            self.catcher = ClickCatcher(self)
            self.strip = EdgeStrip(self, EDGE_ZONE)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setWindowTitle("Dock")

        self.pix = {}             # id nodo -> pixmap 128 px
        self.h = 0.0              # fattore di hover 0..1 (animato)
        self.mouse_x = None       # x del mouse in coordinate locali
        self.inside = False
        self.bounces = {}         # id nodo -> istante del lancio
        self.drop_x = None        # x della linea di inserimento durante un trascinamento
        self.pending_move = None  # (id, indice, cartella) da applicare a fine trascinamento interno
        self.pending_merge = None  # v0.16.0: (id trascinato, id destinazione) per creare una cartella
        self.drop_folder = None   # id della cartella del dock evidenziata come destinazione
        self.drop_merge = None    # v0.16.0: id dell'icona su cui il rilascio crea una cartella
        self.panel = None         # pannello della cartella aperto
        self.plugin_classes = discover()
        self.plugins = {}         # id nodo -> istanza del plugin
        self.hotkeys = {}         # id scorciatoia -> (plugin, funzione)
        self.hotkey_wanted = {}   # plugin -> [(testo, funzione)] anche se disattivate
        self._hk_next = 1
        self.hk_filter = HotkeyFilter(self)
        if WINDOWS:
            QApplication.instance().installNativeEventFilter(self.hk_filter)
        else:
            winapi.set_hotkey_handler(self._on_hotkey)
        QApplication.instance().aboutToQuit.connect(self.stop_plugins)
        self.press_node = None
        self.press_pos = None
        self.win_drag = None      # offset tra mouse e centro barra durante lo spostamento
        self.center = QPointF()   # centro della barra, coordinate globali
        self.up = True            # le icone crescono verso l'alto
        self.edge = None          # bordo a cui la barra e' agganciata: bottom, top o None

        self.anim = QVariantAnimation(self)
        self.anim.setDuration(HOVER_MS)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._on_hover_value)
        self.ticker = QTimer(self)
        self.ticker.setInterval(16)
        self.ticker.timeout.connect(self._tick)

        self.running = {}         # id nodo -> finestre aperte di quell'app (passo 6)
        self.exe_of = {}          # percorso dell'elemento -> eseguibile reale
        self.run_timer = QTimer(self)
        self.run_timer.setInterval(1500)
        self.run_timer.timeout.connect(self._poll_running)
        self.tray = None
        self.switch_to = None     # id della cartella su cui passare (passo 9b)
        self.switch_timer = QTimer(self)
        self.switch_timer.setSingleShot(True)
        self.switch_timer.setInterval(SWITCH_MS)
        self.switch_timer.timeout.connect(self._switch_folder)

        # Passo 7: autohide
        self.hide_k = 0.0         # 0 = visibile, 1 = fuori dallo schermo
        self.ah_last = time.monotonic()
        self.edge_since = None
        self.edge_logged = 0.0
        self.hide_anim = QVariantAnimation(self)
        self.hide_anim.setDuration(HIDE_MS)
        self.hide_anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.hide_anim.valueChanged.connect(self._on_hide_value)
        self.ah_timer = QTimer(self)
        self.ah_timer.setInterval(100)
        self.ah_timer.timeout.connect(self._autohide_tick)
        self.leave_since = None   # passo 11: istante di uscita del mouse dai pannelli

        self.label_font = QFont(self.font())
        self.label_font.setPointSizeF(max(8.0, self.label_font.pointSizeF()))

        self.build()
        self.restore_position()
        self.setup_tray()
        # v0.17.2: controllo degli aggiornamenti (updater.py), primo giro dopo
        # UPDATE_FIRST_S secondi, poi un'occhiata ogni ora a "e' ora di controllare?"
        self.updater = updater.Updater(self)
        self.restarting = False
        if self.tray is not None:
            self.tray.messageClicked.connect(lambda: self.updater.ask())
        self.upd_timer = QTimer(self)
        self.upd_timer.setInterval(3600 * 1000)
        self.upd_timer.timeout.connect(self._update_tick)
        QTimer.singleShot(updater.UPDATE_FIRST_S * 1000, self._update_tick)
        self.upd_timer.start()
        # v0.19.0: dock.json modificato da fuori, riletto da solo
        self.bad_stamp = ()
        self.cfg_timer = QTimer(self)
        self.cfg_timer.setInterval(CONFIG_WATCH_MS)
        self.cfg_timer.timeout.connect(self._watch_config)
        self.cfg_timer.start()
        self._poll_running()
        self.run_timer.start()
        self.ah_timer.start()
        # v0.19.0: gli schermi possono sparire e tornare (sospensione, monitor spento),
        # anche con un altro nome: vanno seguiti pure quelli collegati dopo l'avvio.
        # Il ricalcolo si ripete a schermo assestato, perche' misure e scala arrivano
        # in piu' passaggi.
        self.screen_timer = QTimer(self)
        self.screen_timer.setSingleShot(True)
        self.screen_timer.setInterval(SCREEN_SETTLE_MS)
        self.screen_timer.timeout.connect(self._screens_settled)
        app = QGuiApplication.instance()
        app.screenAdded.connect(self._watch_screen)
        app.screenRemoved.connect(lambda _: self.screen_timer.start())
        app.primaryScreenChanged.connect(lambda _: self.screen_timer.start())
        for screen in QGuiApplication.screens():
            self._watch_screen(screen, False)

    # ---- schermi ----

    def _watch_screen(self, screen, added: bool = True):
        screen.availableGeometryChanged.connect(self._screen_changed)
        if added:
            self.screen_timer.start()

    def _screen_changed(self, _=None):
        self.restore_position()
        self.screen_timer.start()

    def _screens_settled(self):
        if QGuiApplication.primaryScreen() is None:
            return   # nessuno schermo collegato: ci pensa il prossimo screenAdded
        self.restore_position()
        scr = QGuiApplication.screenAt(self.center.toPoint()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        log.info("schermi cambiati: dock su %s (%d, %d, %d, %d), centro (%d, %d)", scr.name(),
                 g.x(), g.y(), g.width(), g.height(), self.center.x(), self.center.y())

    # ---- impostazioni ----

    @property
    def st(self) -> dict:
        return self.cfg.settings

    def isize(self) -> int:
        return int(self.st.get("icon_size", 48))

    def mag(self) -> float:
        if not self.st.get("magnify_enabled", True):
            return 1.0
        return max(1.0, float(self.st.get("magnify", 1.8)))

    def bar_h(self) -> int:
        # v0.18.1: il Ripiano 3D alza le icone per farle poggiare a meta' ripiano
        return self.isize() + 2 * PADDING + shelf_lift(self.st)

    def set_setting(self, key, value, save: bool = True):
        self.st[key] = value
        self.apply_settings()
        if save:
            self.cfg.save()

    def apply_settings(self):
        # Primo piano: cambiare i flag richiede di rimostrare le finestre
        top = bool(self.st.get("topmost", True))
        if bool(self.windowFlags() & Qt.WindowStaysOnTopHint) != top:
            for w in (self.bg, self):
                w.setWindowFlag(Qt.WindowStaysOnTopHint, top)
            self.show_all()
        self.bg.settings = self.st
        self.bg.apply_style()
        if self.tray is not None:
            self.tray.setVisible(bool(self.st.get("tray", True)))
        self.build()

    def show_all(self):
        self.bg.show()
        self.show()
        self.raise_()
        self.place()

    def summon(self):
        # v0.17.1: richiesta da un secondo avvio, il dock si fa vedere
        log.info("richiamato da un secondo avvio")
        self.show_all()
        self.ah_last = time.monotonic() + SUMMON_HOLD
        self._slide(0.0)

    # ---- contenuto ----

    def build(self):
        themes.set_current(self.st.get("icon_theme") or None)
        self.sync_plugins()
        self.pix = {n.id: self.node_pixmap(n) for n in self.cfg.items if n.type != "separator"}
        self.place()

    # ---- plugin ----

    def node_pixmap(self, n):
        if n.type == "plugin" and not n.icon and n.id in self.plugins:
            return self.plugins[n.id].icon(icons.RENDER_SIZE)
        return icons.icon_for(n)

    def sync_plugins(self):
        # Avvia i plugin dei nodi nuovi e ferma quelli dei nodi rimossi
        live = {n.id: n for n, _, _ in self.cfg.walk() if n.type == "plugin"}
        for nid in [k for k in self.plugins if k not in live]:
            self._stop_plugin(nid)
        for nid, n in live.items():
            cur = self.plugins.get(nid)
            if cur is not None and cur.node is n:
                continue
            if cur is not None:
                self._stop_plugin(nid)
            cls = self.plugin_classes.get(n.plugin)
            if cls is None:
                log.warning("plugin %s non trovato per %s", n.plugin, n.name)
                continue
            try:
                inst = cls(self, n)
                inst.start()
                self.plugins[nid] = inst
                log.info("plugin avviato: %s (%s)", n.plugin, n.name)
            except Exception:
                log.exception("avvio plugin %s fallito", n.plugin)

    def _stop_plugin(self, nid):
        inst = self.plugins.pop(nid, None)
        if inst is not None:
            try:
                inst.stop()
            except Exception:
                log.exception("arresto plugin %s fallito", inst.id)

    def stop_plugins(self):
        for nid in list(self.plugins):
            self._stop_plugin(nid)

    def refresh_plugin(self, node_id):
        n = next((x for x in self.cfg.items if x.id == node_id), None)
        if n is not None:
            self.pix[n.id] = self.node_pixmap(n)
        self.refresh()

    def register_hotkey(self, plugin, text: str, callback):
        # Passo 5b: la scorciatoia resta in elenco anche se disattivata, cosi'
        # set_hotkeys_enabled la puo' riaccendere senza riavviare il plugin
        if not text:
            return
        self.hotkey_wanted.setdefault(plugin, []).append((text, callback))
        if not plugin.config.get("hotkey_enabled", True):
            log.info("scorciatoia %s disattivata per %s", text, plugin.id)
            return
        self._grab_hotkey(plugin, text, callback)

    def _grab_hotkey(self, plugin, text: str, callback):
        hid = self._hk_next
        self._hk_next += 1
        if winapi.register_hotkey(int(self.winId()), hid, text):
            self.hotkeys[hid] = (plugin, callback)
            if WINDOWS:   # su Linux l'esito arriva dopo (linuxkeys)
                log.info("scorciatoia %s registrata per %s", text, plugin.id)

    def _on_hotkey(self, hid: int):
        entry = self.hotkeys.get(hid)
        if entry is not None:
            entry[1]()

    def unregister_hotkey(self, plugin):
        self.hotkey_wanted.pop(plugin, None)
        self._release_hotkeys(plugin)

    def _release_hotkeys(self, plugin):
        for hid in [k for k, v in self.hotkeys.items() if v[0] is plugin]:
            winapi.unregister_hotkey(int(self.winId()), hid)
            del self.hotkeys[hid]

    def set_hotkeys_enabled(self, plugin, on: bool):
        plugin.config["hotkey_enabled"] = bool(on)
        self._release_hotkeys(plugin)
        if on:
            for text, cb in self.hotkey_wanted.get(plugin, []):
                self._grab_hotkey(plugin, text, cb)
        log.info("scorciatoie di %s %s", plugin.id, "attive" if on else "disattivate")
        self.cfg.save()

    def add_plugin(self, pid: str, index=None):
        cls = self.plugin_classes[pid]
        node = config.Node(type="plugin", name=cls.title, plugin=pid)
        self.cfg.add(node, None, index)
        log.info("aggiunto plugin %s", pid)
        self.commit()

    def plugin_settings(self, node):
        inst = self.plugins.get(node.id)
        if inst is None:
            return
        if PluginSettingsDialog(inst, self).exec():
            self.commit()

    def base_width(self) -> float:
        s = self.isize()
        n = self.cfg.items
        w = sum(SEP_W if x.type == "separator" else s for x in n) + SPACING * max(0, len(n) - 1) + 2 * PADDING
        return max(w, s + 2 * PADDING)

    def layout(self):
        # Restituisce la barra e la lista (nodo, rettangolo) in coordinate locali
        s = self.isize()
        m = self.mag()
        nodes = self.cfg.items
        widths0 = [SEP_W if n.type == "separator" else s for n in nodes]
        w0 = self.base_width()
        cx = self.width() / 2
        x = cx - w0 / 2 + PADDING
        centers = []
        for w in widths0:
            centers.append(x + w / 2)
            x += w + SPACING
        sigma = s * 1.3
        scales = []
        for n, c in zip(nodes, centers):
            if n.type == "separator" or self.mouse_x is None or self.h <= 0 or m <= 1.0:
                scales.append(1.0)
                continue
            d = self.mouse_x - c
            scales.append(1.0 + (m - 1.0) * self.h * math.exp(-(d * d) / (2 * sigma * sigma)))
        widths = [w if n.type == "separator" else s * k for n, w, k in zip(nodes, widths0, scales)]
        bw = sum(widths) + SPACING * max(0, len(nodes) - 1) + 2 * PADDING
        bw = max(bw, s + 2 * PADDING)
        bh = self.bar_h()
        top = self.height() - bh if self.up else 0
        bar = QRectF(cx - bw / 2, top, bw, bh)
        out = []
        x = bar.left() + PADDING
        for n, w, k in zip(nodes, widths, scales):
            if n.type == "separator":
                r = QRectF(x, top + PADDING, w, s)
            else:
                sz = s * k
                off = self._bounce_offset(n.id)
                if self.up:
                    r = QRectF(x, bar.bottom() - PADDING - shelf_lift(self.st) - sz - off, sz, sz)
                else:
                    r = QRectF(x, top + PADDING + off, sz, sz)
            out.append((n, r))
            x += w + SPACING
        return bar, out

    def _bounce_offset(self, node_id) -> float:
        t0 = self.bounces.get(node_id)
        if t0 is None:
            return 0.0
        t = (time.monotonic() - t0) / BOUNCE_S
        if t >= 1.0:
            self.bounces.pop(node_id, None)
            return 0.0
        return self.isize() * 0.35 * abs(math.sin(t * 3 * math.pi)) * (1 - t)

    # ---- posizione ----

    def _screen_geo(self, point: QPointF) -> QRect:
        scr = QGuiApplication.screenAt(point.toPoint()) or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def gap(self) -> int:
        return int(self.st.get("edge_gap", 0))

    def _edge_y(self, g: QRect, edge: str) -> float:
        # Centro verticale della barra a filo del bordo indicato (area di lavoro, bordi esclusivi)
        hh = self.bar_h() / 2
        if edge == "top":
            return g.y() + self.gap() + hh
        return g.y() + g.height() - self.gap() - hh

    def default_center(self) -> QPointF:
        g = QGuiApplication.primaryScreen().availableGeometry()
        self.edge = "bottom"
        return QPointF(g.x() + g.width() / 2, self._edge_y(g, "bottom"))

    def restore_position(self):
        pos = self.st.get("pos")
        c = None
        if isinstance(pos, dict):
            # v0.19.0: il nome di uno schermo puo' cambiare da un accesso all'altro
            # (es. DP-6 e DP-8): se quello salvato non c'e', vale lo schermo principale
            scr = next((s for s in QGuiApplication.screens() if s.name() == pos.get("screen")),
                       QGuiApplication.primaryScreen())
            if scr is not None:
                g = scr.availableGeometry()
                self.edge = pos.get("edge")
                if self.edge in ("top", "bottom"):
                    y = self._edge_y(g, self.edge)
                else:
                    self.edge = None
                    y = g.y() + float(pos.get("fy", 0.95)) * g.height()
                    # Posizioni salvate a filo del bordo ma senza aggancio (vecchio
                    # difetto di _snap): le riaggancio
                    # (tolleranza SNAP: la posizione puo' essere stata salvata con
                    # un'altra dimensione delle icone)
                    for e in ("top", "bottom"):
                        if abs(y - self._edge_y(g, e)) < SNAP:
                            self.edge = e
                            y = self._edge_y(g, e)
                c = QPointF(g.x() + float(pos.get("fx", 0.5)) * g.width(), y)
        self.center = self._clamp(c) if c is not None else self.default_center()
        self.place()

    def save_position(self):
        scr = QGuiApplication.screenAt(self.center.toPoint()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        self.st["pos"] = {
            "screen": scr.name(),
            "fx": round((self.center.x() - g.x()) / g.width(), 5),
            "fy": round((self.center.y() - g.y()) / g.height(), 5),
            "edge": self.edge,
        }
        self.cfg.save()
        log.info("posizione salvata: %s", self.st["pos"])

    def reset_position(self):
        self.st["pos"] = None
        self.cfg.save()
        self.center = self.default_center()
        self.place()

    def _clamp(self, c: QPointF) -> QPointF:
        g = self._screen_geo(c)
        hw, hh = self.base_width() / 2, self.bar_h() / 2
        x = min(max(c.x(), g.x() + hw), g.x() + g.width() - hw)
        y = min(max(c.y(), g.y() + hh), g.y() + g.height() - hh)
        return QPointF(x, y)

    def _snap(self, c: QPointF) -> QPointF:
        # Calamita a filo dei bordi (alla distanza edge_gap) e al centro orizzontale;
        # aggiorna self.edge in base al bordo verticale agganciato
        g = self._screen_geo(c)
        gap = self.gap()
        hw, hh = self.base_width() / 2, self.bar_h() / 2
        left, right = g.x(), g.x() + g.width()
        x, y = c.x(), c.y()
        if abs((x - hw) - (left + gap)) < SNAP:
            x = left + gap + hw
        elif abs((x + hw) - (right - gap)) < SNAP:
            x = right - gap - hw
        elif abs(x - (left + g.width() / 2)) < SNAP:
            x = left + g.width() / 2
        self.edge = None
        # Fix: oltre il bordo (trascinando un po' troppo in basso o in alto) conta
        # come agganciato; prima la barra veniva solo bloccata dal clamp e
        # restava "libera", e cambiando dimensione icone si staccava dal bordo
        if y < self._edge_y(g, "top") + SNAP:
            self.edge = "top"
            y = self._edge_y(g, "top")
        elif y > self._edge_y(g, "bottom") - SNAP:
            self.edge = "bottom"
            y = self._edge_y(g, "bottom")
        return self._clamp(QPointF(x, y))

    def place(self):
        s = self.isize()
        m = self.mag()
        if self.center.isNull():
            self.center = self.default_center()
        g = self._screen_geo(self.center)
        # Agganciato a un bordo: la barra resta a filo anche se cambia la dimensione delle icone
        if self.edge in ("top", "bottom"):
            self.center = QPointF(self.center.x(), self._edge_y(g, self.edge))
            self.up = self.edge == "bottom"
        else:
            self.up = self.center.y() > g.y() + g.height() / 2
        self.bg.set_edge(self.edge, self.up)
        extra = int(3.6 * s * (m - 1.0))
        w = int(self.base_width() + extra + 280)
        h = int(self.bar_h() + s * (m - 1.0) + s * 0.4 + LABEL_H + 6)
        x = int(round(self.center.x() - w / 2))
        # Autohide: spostamento oltre il bordo agganciato
        shift = int(round(self.hide_k * (self.bar_h() + self.gap() + 2))) if self.edge else 0
        if self.up:
            y = int(round(self.center.y() + self.bar_h() / 2)) - h + shift
        else:
            y = int(round(self.center.y() - self.bar_h() / 2)) - shift
        self.setGeometry(x, y, w, h)
        self.refresh()

    def refresh(self):
        # Allinea lo sfondo alla barra corrente e ridisegna
        bar, _ = self.layout()
        tl = self.geometry().topLeft()
        m = self.bg.margin()   # v0.18.1: spazio per l'ombra attorno alla barra
        self.bg.setGeometry(QRect(int(tl.x() + bar.left()) - m, int(tl.y() + bar.top()) - m,
                                  int(round(bar.width())) + 2 * m, int(bar.height()) + 2 * m))
        if not WINDOWS:
            self._update_input(bar)
        self.update()

    def _catches_all(self) -> bool:
        # Dock attivo: anche lo spazio attorno alla barra riceve il mouse
        return (self.h > 0 or self.drop_x is not None or self.drop_folder is not None
                or self.drop_merge is not None or self.win_drag is not None)

    def _update_input(self, bar):
        r = self.rect() if self._catches_all() else bar.toAlignedRect()
        # La zona si passa a X11 in pixel fisici: al cambio di scala va riapplicata anche
        # se per Qt e' la stessa. All'accesso GNOME comunica prima scala 1, poi quella vera
        k = self.devicePixelRatioF()
        if (r != self.input_rect or k != self.input_scale) and winapi.set_input_rects(self, [r]):
            self.input_rect = r
            self.input_scale = k

    def showEvent(self, ev):
        super().showEvent(ev)
        # Il dock non prende il focus: resta attiva l'applicazione in uso
        winapi.set_noactivate(int(self.winId()))
        self.refresh()

    # ---- disegno ----

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        bar, items = self.layout()
        # Alfa 1: invisibile ma intercetta il mouse. Fuori dalla barra solo con il dock attivo,
        # altrimenti lo spazio sopra la barra resta trasparente ai clic.
        catch = QColor(0, 0, 0, 1)
        if self._catches_all():
            p.fillRect(self.rect(), catch)
        else:
            p.fillRect(bar, catch)
        dark = theme_is_dark(self.st)
        hovered = self._hovered(items)
        shelf = self.bg.style() == "shelf"
        for n, r in items:
            if n.type == "separator":
                p.setPen(QPen(QColor(255, 255, 255, 90) if dark else QColor(0, 0, 0, 80), 1))
                x = r.center().x()
                p.drawLine(QPointF(x, r.top() + r.height() * 0.2), QPointF(x, r.bottom() - r.height() * 0.2))
                continue
            pm = self.pix.get(n.id)
            if pm is not None:
                p.drawPixmap(r.adjusted(2, 2, -2, -2), pm, QRectF(pm.rect()))
                if shelf:
                    self._draw_reflection(p, r, pm, bar)
            inst = self.plugins.get(n.id)
            if inst is not None:
                self._draw_badge(p, r, inst.badge())
            if self.is_running(n) and self.st.get("show_running", True):
                self._draw_running(p, r, bar, dark)
        if hovered is not None and self.h > 0.5:
            self._draw_label(p, hovered[0], hovered[1], dark)
        hl_id = self.drop_folder or self.drop_merge   # v0.16.0: anche l'icona che diventera' cartella
        if hl_id is not None:
            for n, r in items:
                if n.id == hl_id:
                    hl = QPainterPath()
                    hl.addRoundedRect(r.adjusted(-3, -3, 3, 3), 10, 10)
                    p.fillPath(hl, QColor(255, 255, 255, 60))
                    p.setPen(QPen(QColor(255, 255, 255, 200), 2))
                    p.drawPath(hl)
        if self.drop_x is not None:
            p.setPen(QPen(QColor(255, 255, 255, 220), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(self.drop_x, bar.top() + PADDING), QPointF(self.drop_x, bar.bottom() - PADDING))

    def _draw_reflection(self, p, r, pm, bar):
        # v0.18.1, Ripiano 3D: riflesso capovolto e sfumato dell'icona sul piano
        front = bar.bottom() - PADDING
        top = r.bottom() - 2
        if front - top < 2:
            return
        p.save()
        p.setClipRect(QRectF(r.left() - 2, top, r.width() + 4, front - top))
        p.setOpacity(0.22)
        dst = r.adjusted(2, 2, -2, -2)
        p.translate(0, 2 * top)
        p.scale(1, -1)
        p.drawPixmap(dst, pm, QRectF(pm.rect()))
        p.restore()

    def _draw_running(self, p, r, bar, dark):
        # Puntino nel margine della barra verso il bordo dello schermo
        d = max(4.0, self.isize() / 12)
        y = bar.bottom() - PADDING / 2 if self.up else bar.top() + PADDING / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 230) if dark else QColor(30, 30, 30, 220))
        p.drawEllipse(QPointF(r.center().x(), y), d / 2, d / 2)

    def _draw_badge(self, p, r, text):
        if not text:
            return
        f = QFont(self.label_font)
        f.setBold(True)
        f.setPixelSize(max(9, int(r.height() * 0.24)))
        fm = QFontMetrics(f)
        h = fm.height() + 2
        w = max(h, fm.horizontalAdvance(text) + 8)
        box = QRectF(r.right() - w + 2, r.top() - 2, w, h)
        path = QPainterPath()
        path.addRoundedRect(box, h / 2, h / 2)
        p.fillPath(path, QColor(225, 50, 50))
        p.setPen(QColor(255, 255, 255))
        p.setFont(f)
        p.drawText(box, Qt.AlignCenter, text)

    def _draw_label(self, p, node, r, dark):
        text = node.name or node.path or node.url
        if not text:
            return
        fm = QFontMetrics(self.label_font)
        tw = fm.horizontalAdvance(text) + 18
        th = fm.height() + 8
        x = r.center().x() - tw / 2
        y = r.top() - th - 6 if self.up else r.bottom() + 6
        box = QRectF(x, y, tw, th)
        path = QPainterPath()
        path.addRoundedRect(box, th / 2, th / 2)
        p.fillPath(path, QColor(30, 30, 36, 220) if dark else QColor(250, 250, 252, 235))
        p.setPen(QColor(255, 255, 255) if dark else QColor(20, 20, 20))
        p.setFont(self.label_font)
        p.drawText(box, Qt.AlignCenter, text)

    def _hovered(self, items):
        if self.mouse_x is None or not self.inside:
            return None
        for n, r in items:
            if n.type != "separator" and r.left() - SPACING / 2 <= self.mouse_x <= r.right() + SPACING / 2:
                return n, r
        return None

    # ---- animazioni ----

    def _on_hover_value(self, v):
        self.h = float(v)
        self.refresh()

    def _animate_hover(self, target: float):
        self.anim.stop()
        self.anim.setStartValue(self.h)
        self.anim.setEndValue(target)
        self.anim.start()

    def _tick(self):
        if self.bounces:
            self.refresh()
        else:
            self.ticker.stop()

    # ---- mouse ----

    def node_at(self, pos: QPointF):
        bar, items = self.layout()
        for n, r in items:
            hit = QRectF(r.left() - SPACING / 2, min(r.top(), bar.top()), r.width() + SPACING,
                         max(r.bottom(), bar.bottom()) - min(r.top(), bar.top()))
            if hit.contains(pos):
                return n
        return None

    def index_at(self, x: float) -> int:
        # Posizione di inserimento: numero di elementi il cui centro sta a sinistra di x
        _, items = self.layout()
        return sum(1 for _, r in items if r.center().x() < x)

    def _indicator_x(self, index: int) -> float:
        bar, items = self.layout()
        if not items:
            return bar.center().x()
        if index < len(items):
            return items[index][1].left() - SPACING / 2
        return items[-1][1].right() + SPACING / 2

    def enterEvent(self, ev):
        if self.strip is not None:
            pos = ev.globalPosition().toPoint()
            stale = self.strip.stale_enter(pos)
            self.strip.log.note("ignorato-barra" if stale else "entra-barra", pos)
            if stale:
                return
        self.inside = True
        self.mouse_x = ev.position().x()
        self._animate_hover(1.0)

    def leaveEvent(self, ev):
        self.inside = False
        if self.strip is not None:
            self.strip.note_leave()
        self.switch_timer.stop()
        if self.win_drag is None:
            self._animate_hover(0.0)

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        pos = ev.position()
        node = self.node_at(pos)
        alt = bool(ev.modifiers() & Qt.AltModifier)
        # Alt sposta il dock da qualunque punto; i separatori valgono come spazio vuoto
        if node is not None and node.type != "separator" and not alt:
            self.press_node = node
            self.press_pos = pos.toPoint()
            # v0.10.2: clic su una cartella gia' aperta (anche da passaggio del mouse) = chiudi
            self.press_toggle = (node.is_folder or node.is_live) and self._folder_open_at_press(node)
            # v0.10.3: lo stesso per i plugin con pannello (Clipboard, Programmi, Avvio automatico)
            inst = self.plugins.get(node.id) if node.type == "plugin" else None
            if inst is not None and getattr(inst, "panel", None) is not None:
                self.press_toggle = True
            self.switch_timer.stop()
        elif not self.st.get("locked", False):
            # Spostamento del dock: offset tra mouse e centro della barra
            self.win_drag = ev.globalPosition() - self.center
            self._animate_hover(0.0)

    def mouseMoveEvent(self, ev):
        pos = ev.position()
        if self.win_drag is not None:
            self.center = self._snap(ev.globalPosition() - self.win_drag)
            self.place()
            return
        # Oltre la soglia di trascinamento parte il riordino invece del clic
        if self.press_node is not None and (ev.buttons() & Qt.LeftButton):
            if (pos.toPoint() - self.press_pos).manhattanLength() >= QApplication.startDragDistance():
                self._start_item_drag(self.press_node)
                return
        self.inside = True
        self.mouse_x = pos.x()
        self._check_folder_switch(pos)
        if self.h < 1.0 and self.anim.state() != QVariantAnimation.Running:
            self._animate_hover(1.0)
        self.refresh()

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MiddleButton:
            node = self.node_at(ev.position())
            if node is not None and node.type == "app":
                self.launch(node, new=True)
            return
        if ev.button() != Qt.LeftButton:
            return
        if self.win_drag is not None:
            self.win_drag = None
            self.save_position()
            self.refresh()
            return
        node = self.press_node
        self.press_node = None
        if node is not None and node.type != "separator" and node is self.node_at(ev.position()):
            if getattr(self, "press_toggle", False):
                self.press_toggle = False
                inst = self.plugins.get(node.id) if node.type == "plugin" else None
                if inst is not None:
                    if getattr(inst, "panel", None) is not None:
                        inst.panel.close()
                elif self.panel is not None:
                    self.panel.close()
                self.last_closed = (node.id, time.monotonic())
                return
            mods = ev.modifiers()
            # Maiusc = nuova istanza; v0.18.0: Ctrl+Maiusc = come amministratore
            self.launch(node, new=bool(mods & Qt.ShiftModifier),
                        admin=bool(mods & Qt.ShiftModifier) and bool(mods & Qt.ControlModifier))

    def mouseDoubleClickEvent(self, ev):
        node = self.node_at(ev.position())
        if ev.button() == Qt.LeftButton and (node is None or node.type == "separator") and not self.st.get("locked"):
            self.reset_position()

    def _start_item_drag(self, node):
        self.press_node = None
        mime = QMimeData()
        mime.setData(MIME_NODE, node.id.encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        pm = self.pix.get(node.id)
        if pm is not None:
            s = self.isize()
            drag.setPixmap(pm.scaled(s, s, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            drag.setHotSpot(QPoint(s // 2, s // 2))
        drag.exec(Qt.MoveAction)
        # Lo spostamento si applica solo a trascinamento concluso, fuori dal ciclo di drag
        self.apply_pending_move()

    def apply_pending_move(self):
        # v0.18.4: applica il rilascio registrato da dropEvent (riordino, spostamento
        # in una cartella o icona su icona); lo chiama anche il pannello delle cartelle
        move, merge = self.pending_move, self.pending_merge
        self.pending_move = self.pending_merge = None
        try:
            if merge is not None:
                # Il nome si chiede a trascinamento del tutto concluso
                QTimer.singleShot(0, lambda: self._merge_nodes(*merge))
            elif move is not None:
                self._move_node(*move)
        except config.ConfigError as e:
            log.error("spostamento fallito: %s", e)
            QMessageBox.warning(self, "Spostamento non riuscito", str(e))

    def _move_node(self, node_id, index, folder_id):
        node = self.cfg.find(node_id)
        if node is None:
            return
        if folder_id is not None:
            self.cfg.move(node_id, folder_id)
        else:
            old = next((i for i, n in enumerate(self.cfg.items) if n.id == node_id), None)
            if old is not None and old < index:
                index -= 1   # togliendo l'icona, quelle alla sua destra scalano di un posto
            if index == old:
                return
            self.cfg.move(node_id, None, index)
        log.info("spostato %s", node.name or node.type)
        self.commit()

    def _merge_nodes(self, node_id, target_id):
        # v0.16.0: icona su icona, cartella con entrambe al posto di quella di destinazione
        # v0.18.4: prima il nome, poi la cartella: con Annulla non cambia niente
        folder = config.Node(type="folder", name="Nuova cartella")
        if not PropertiesDialog(folder, self, new=True).exec():
            return
        target = self.cfg.find(target_id)
        if target is None or target not in self.cfg.items or self.cfg.find(node_id) is None:
            return
        self.cfg.add(folder, None, self.cfg.items.index(target))
        self.cfg.move(target_id, folder.id)
        self.cfg.move(node_id, folder.id)
        log.info("creata cartella con %s", ", ".join(n.name for n in folder.items))
        self.commit()
        if isinstance(self.panel, FolderPanel):
            self.panel._after_move()   # icona arrivata da un pannello rimasto aperto

    def launch(self, n, new: bool = False, admin: bool = False):
        if n.type == "app":
            # v0.18.0: "come amministratore" apre sempre un'istanza nuova
            admin = (admin or n.run_as_admin) and winapi.CAN_ELEVATE
            if not new and not admin and not n.new_window and self.st.get("activate_running", True) and self.running.get(n.id):
                tasks.activate(self.running[n.id])
                return
            ok = winapi.shell_open(n.path, n.args, n.cwd, admin=admin)
        elif n.type == "file" and n.is_live:
            self.open_folder(n)
            return
        elif n.type == "file":
            ok = winapi.open_file(n.path)
        elif n.type == "url":
            ok = winapi.shell_open(n.url)
        elif n.type == "plugin":
            inst = self.plugins.get(n.id)
            if inst is not None:
                inst.on_click(self._anchor_of(n), self.up)
            return
        else:
            self.open_folder(n)
            return
        if ok:
            self.bounces[n.id] = time.monotonic()
            self.ticker.start()
            # v0.19.0: prima rileggo un dock.json cambiato da fuori, o il
            # salvataggio dei contatori cancellerebbe quelle modifiche
            if self._reload_external():
                n = self.cfg.find(n.id)
                if n is None:
                    return
            # v0.18.0: contatori per l'ordinamento "per uso"
            resorted = self.cfg.record_use(n)
            self._save_quiet(rebuild=resorted)

    def _anchor_of(self, node) -> QRect:
        # Rettangolo globale dell'icona nel dock; per elementi dentro una cartella, il mouse
        _, items = self.layout()
        r = next((r for n, r in items if n.id == node.id), None)
        if r is None:
            from PySide6.QtGui import QCursor
            c = QCursor.pos()
            return QRect(c.x(), c.y(), 1, 1)
        tl = self.mapToGlobal(QPoint(0, 0))
        return self._with_label(QRect(int(tl.x() + r.left()), int(tl.y() + r.top()), int(r.width()), int(r.height())))

    def _with_label(self, anchor: QRect) -> QRect:
        # v0.12.4: il pannello si apre oltre l'etichetta col nome dell'icona
        # (disegnata sopra l'icona, o sotto con il dock in alto), che altrimenti
        # restava coperta dal pannello
        pad = QFontMetrics(self.label_font).height() + 8 + 6
        if self.up:
            anchor.setTop(anchor.top() - pad)
        else:
            anchor.setBottom(anchor.bottom() + pad)
        return anchor

    def open_folder(self, node):
        if self.panel is not None:
            self.panel.close()
        _, items = self.layout()
        r = next((r for n, r in items if n.id == node.id), None)
        if r is None:
            return
        tl = self.mapToGlobal(QPoint(0, 0))
        anchor = self._with_label(QRect(int(tl.x() + r.left()), int(tl.y() + r.top()), int(r.width()), int(r.height())))
        self.panel = FolderPanel(self, node, anchor, self.up)
        pan = self.panel
        self.panel.destroyed.connect(lambda *_, nid=node.id, pn=pan: self._panel_closed(nid, pn))
        self.panel.popup()

    def _panel_closed(self, nid, pn=None):
        # v0.10.2: ricordo quale cartella si e' chiusa e quando, per il clic di chiusura;
        # se nel frattempo si e' aperto un altro pannello non lo dimentico
        if pn is None or self.panel is pn:
            self.panel = None
        self.last_closed = (nid, time.monotonic())

    def _folder_open_at_press(self, node) -> bool:
        # Il pannello di questa cartella era aperto al momento del clic (o si e'
        # appena chiuso perche' ha perso il focus per lo stesso clic)
        if isinstance(self.panel, FolderPanel) and self.panel.root.id == node.id:
            return True
        nid, t = getattr(self, "last_closed", (None, 0.0))
        return nid == node.id and time.monotonic() - t < 0.35

    def _check_folder_switch(self, pos: QPointF):
        # Pannello aperto (cartella o plugin) e mouse su un'altra icona con pannello:
        # cambio dopo una breve sosta. Passo 9d: senza pannelli aperti e con
        # hover_open, apertura dopo hover_open_delay.
        # v0.10.4: valgono anche i plugin con pannello (Clipboard, Programmi, Avvio).
        # v0.11.1: con un pannello aperto, la sosta su un'icona senza pannello
        # (app, file, link) chiude il pannello.
        current = self._open_panel_id()
        if current is not None:
            self.switch_timer.setInterval(SWITCH_MS)
        elif self.st.get("hover_open", False) and self._hover_free():
            self.switch_timer.setInterval(max(50, int(self.st.get("hover_open_delay", 400))))
        else:
            self.switch_timer.stop()
            return
        node = self.node_at(pos)
        closes = current is not None and node is not None and node.type != "separator"
        if node is not None and node.id != current and (self._has_panel(node) or closes):
            if self.switch_to != node.id or not self.switch_timer.isActive():
                self.switch_to = node.id
                self.switch_timer.start()
        else:
            self.switch_timer.stop()

    def _has_panel(self, node) -> bool:
        # Icona che apre un pannello: cartelle, cartelle dinamiche, plugin con pannello
        if node.is_folder or node.is_live:
            return True
        return node.type == "plugin" and hasattr(self.plugins.get(node.id), "panel")

    def _open_panel_id(self):
        # Id dell'icona il cui pannello e' aperto, oppure None
        if isinstance(self.panel, FolderPanel):
            return self.panel.root.id
        for nid, inst in self.plugins.items():
            if getattr(inst, "panel", None) is not None:
                return nid
        return None

    def _close_panels(self):
        if self.panel is not None:
            self.panel.close()
        for inst in self.plugins.values():
            if getattr(inst, "panel", None) is not None:
                inst.panel.close()

    def _hover_free(self) -> bool:
        # Niente trascinamenti, menu o pannelli di plugin in corso
        app = QApplication.instance()
        if self.press_node is not None or self.win_drag is not None or self.drop_x is not None:
            return False
        if app.activePopupWidget() is not None or app.activeModalWidget() is not None:
            return False
        return not any(getattr(i, "panel", None) is not None for i in self.plugins.values())

    def _switch_folder(self):
        node = self.cfg.find(self.switch_to) if self.switch_to else None
        if node is None or not self.inside:
            return
        current = self._open_panel_id()
        if current is not None:
            if node.id == current:
                return
            if not self._has_panel(node):
                # v0.11.1: icona senza pannello, chiudo soltanto
                if self.node_at(QPointF(self.mouse_x or 0, self.height() - self.bar_h() / 2 if self.up else self.bar_h() / 2)) is node:
                    self._close_panels()
                return
        elif not self.st.get("hover_open", False) or not self._hover_free():
            return
        if self.node_at(QPointF(self.mouse_x or 0, self.height() - self.bar_h() / 2 if self.up else self.bar_h() / 2)) is not node:
            return
        self._close_panels()
        if node.is_folder or node.is_live:
            self.open_folder(node)
        else:
            self.launch(node)

    def _merge_target(self, pos: QPointF):
        # v0.16.0: icona (app, file, link) sotto il mouse, nella fascia centrale:
        # rilasciando li' si crea una cartella con le due icone
        _, items = self.layout()
        for n, r in items:
            if n.type in ("app", "file", "url") and not n.is_live and abs(pos.x() - r.center().x()) < r.width() * 0.3:
                return n
        return None

    def _folder_target(self, pos: QPointF):
        # Cartella del dock sotto il mouse, solo nella fascia centrale dell'icona
        _, items = self.layout()
        for n, r in items:
            if n.type == "folder" and abs(pos.x() - r.center().x()) < r.width() * 0.3:
                return n
        return None

    # ---- menu ----

    def contextMenuEvent(self, ev):
        node = self.node_at(QPointF(ev.pos()))
        menu = QMenu(self)
        if node is None:
            self.fill_settings_menu(menu, ev.pos().x())
        elif node.type == "separator":
            # Separatore: menu impostazioni completo, piu' la rimozione
            menu.addAction("Rimuovi separatore", lambda: self.remove_node(node, confirm=False))
            menu.addSeparator()
            self.fill_settings_menu(menu, ev.pos().x())
        elif node.type == "plugin":
            inst = self.plugins.get(node.id)
            if inst is not None:
                inst.context_actions(menu)
                menu.addSeparator()
                menu.addAction("Impostazioni plugin...", lambda: self.plugin_settings(node))
            menu.addAction("Cambia icona...", lambda: self.change_icon(node))
            reset = menu.addAction("Icona predefinita", lambda: self.reset_icon(node))
            reset.setEnabled(bool(node.icon))
            menu.addSeparator()
            menu.addAction("Rimuovi dal dock", lambda: self.remove_node(node))
            menu.addSeparator()
            self.fill_settings_menu(menu.addMenu("Dock"), ev.pos().x())
        else:
            if node.type == "app" and self.running.get(node.id):
                # v0.17.5: istanza nuova anche se l'app e' gia' aperta
                menu.addAction("Nuova finestra", lambda: self.launch(node, new=True))
            if node.type == "app":
                # v0.18.0: avvio elevato (richiesta UAC), sempre nuova istanza
                if winapi.CAN_ELEVATE:
                    menu.addAction("Esegui come amministratore", lambda: self.launch(node, admin=True))
                menu.addSeparator()
            menu.addAction("Cambia icona...", lambda: self.change_icon(node))
            reset = menu.addAction("Icona predefinita", lambda: self.reset_icon(node))
            reset.setEnabled(bool(node.icon))
            menu.addAction("Proprieta'...", lambda: self.edit_node(node))
            if node.is_folder and not node.is_live:
                # v0.18.0: menu Ordina (nome, data di aggiunta, uso)
                fill_sort_menu(menu.addMenu("Ordina"), node, self.commit)
            menu.addSeparator()
            menu.addAction("Rimuovi dal dock", lambda: self.remove_node(node))
            menu.addSeparator()
            # Le impostazioni del dock restano raggiungibili anche cliccando su un'icona
            self.fill_settings_menu(menu.addMenu("Dock"), ev.pos().x())
        menu.exec(ev.globalPos())

    def _choice_menu(self, parent: QMenu, title: str, key: str, options):
        sub = parent.addMenu(title)
        group = QActionGroup(sub)
        for label, value in options:
            a = sub.addAction(label)
            a.setCheckable(True)
            a.setChecked(self.st.get(key) == value)
            a.triggered.connect(lambda _=False, v=value: self.set_setting(key, v))
            group.addAction(a)
        return sub

    def _toggle(self, menu: QMenu, label: str, key: str, default: bool):
        a = menu.addAction(label)
        a.setCheckable(True)
        a.setChecked(bool(self.st.get(key, default)))
        a.triggered.connect(lambda checked: self.set_setting(key, bool(checked)))
        return a

    def settings_menu(self, gpos, local_x):
        menu = QMenu(self)
        self.fill_settings_menu(menu, local_x)
        menu.exec(gpos)

    def fill_settings_menu(self, menu: QMenu, local_x):
        add = menu.addMenu("Aggiungi")
        add.addAction("Applicazione...", lambda: self.add_new("app"))
        add.addAction("File o cartella...", lambda: self.add_new("file"))
        add.addAction("Indirizzo web...", lambda: self.add_new("url"))
        add.addAction("Cartella del dock...", lambda: self.add_new("folder"))
        add.addAction("Separatore", lambda: self.add_new("separator", self.index_at(local_x)))
        plug = add.addMenu("Plugin")
        if not self.plugin_classes:
            plug.addAction("Nessun plugin trovato").setEnabled(False)
        for pid, cls in sorted(self.plugin_classes.items(), key=lambda kv: kv[1].title):
            a = plug.addAction(cls.title, lambda _=False, p=pid: self.add_plugin(p, self.index_at(local_x)))
            a.setToolTip(cls.description)
        menu.addSeparator()
        self._choice_menu(menu, "Dimensione icone", "icon_size", [(f"{v} px", v) for v in (32, 40, 48, 56, 64, 72)])
        mag = self._choice_menu(menu, "Ingrandimento", "magnify", [(f"x {v}", v) for v in (1.4, 1.6, 1.8, 2.0, 2.4)])
        mag.addSeparator()
        self._toggle(mag, "Attivo", "magnify_enabled", True)
        # v0.18.1: stile della barra; "Sfondo" resta il materiale dello stile Vetro
        self._choice_menu(menu, "Stile", "style", STYLE_CHOICES)
        look = self._choice_menu(menu, "Materiale", "background", MATERIAL_CHOICES)
        # v0.18.1: il materiale vale solo per Vetro e Ripiano 3D; tema e tinta restano attivi
        if self.st.get("style", "glass") not in MATERIAL_STYLES:
            for a in look.actions()[:len(MATERIAL_CHOICES)]:
                a.setEnabled(False)
        look.addSeparator()
        for label, value in (("Tema scuro", "dark"), ("Tema chiaro", "light"), ("Segui il tema del sistema", "system")):
            a = look.addAction(label)
            a.setCheckable(True)
            a.setChecked(self.st.get("theme") == value)
            a.triggered.connect(lambda _=False, v=value: self.set_setting("theme", v))
        look.addSeparator()
        for label, value in (("Tinta leggera", "low"), ("Tinta media", "medium"), ("Tinta intensa", "high")):
            a = look.addAction(label)
            a.setCheckable(True)
            a.setChecked(self.st.get("tint") == value)
            a.triggered.connect(lambda _=False, v=value: self.set_setting("tint", v))
        self._choice_menu(menu, "Tema icone", "icon_theme",
                          [("Icone di sistema", "")] + [(t, t) for t in themes.available(True)])
        menu.addSeparator()
        self._toggle(menu, "Blocca posizione", "locked", False)
        self._toggle(menu, "Sempre in primo piano", "topmost", True)
        hide = menu.addMenu("Nascondi automaticamente")
        self._toggle(hide, "Attivo", "autohide", False)
        hide.addSeparator()
        for ms in (300, 800, 1500, 3000):
            a = hide.addAction(f"Dopo {ms / 1000:g} s")
            a.setCheckable(True)
            a.setChecked(int(self.st.get("autohide_delay", 800)) == ms)
            a.triggered.connect(lambda _=False, v=ms: self.set_setting("autohide_delay", v))
        if self.edge is None:
            hide.addSeparator()
            hide.addAction("Funziona solo con il dock agganciato a un bordo").setEnabled(False)
        fold = menu.addMenu("Cartelle")
        self._toggle(fold, "Apri al passaggio del mouse", "hover_open", False)
        fold.addSeparator()
        for ms in (200, 400, 700, 1000):
            a = fold.addAction(f"Dopo {ms / 1000:g} s")
            a.setCheckable(True)
            a.setChecked(int(self.st.get("hover_open_delay", 400)) == ms)
            a.triggered.connect(lambda _=False, v=ms: self.set_setting("hover_open_delay", v))
        pan = menu.addMenu("Pannelli")
        self._toggle(pan, "Chiudi quando il mouse esce", "leave_close", False)
        pan.addSeparator()
        for ms in (300, 600, 1000, 2000):
            a = pan.addAction(f"Dopo {ms / 1000:g} s")
            a.setCheckable(True)
            a.setChecked(int(self.st.get("leave_close_delay", 600)) == ms)
            a.triggered.connect(lambda _=False, v=ms: self.set_setting("leave_close_delay", v))
        apps = menu.addMenu("App aperte")
        self._toggle(apps, "Mostra il puntino sotto le app aperte", "show_running", True)
        self._toggle(apps, "Clic su un'app aperta: portala in primo piano", "activate_running", True)
        self._toggle(apps, "Considera tutti i desktop virtuali", "running_all_desktops", True)
        self._toggle(menu, "Icona nella tray", "tray", True)
        self._toggle(menu, "Consenti piu' istanze", "allow_multiple", False)
        # v0.18.2: collegamenti trascinati sul dock (Maiusc = sposta, Ctrl = copia)
        self._choice_menu(menu, "Collegamenti trascinati", "drop_links", DROP_LINK_CHOICES)
        auto = menu.addAction("Avvio con Windows" if WINDOWS else "Avvio all'accesso")
        auto.setCheckable(True)
        auto.setChecked(winapi.autostart_get())
        auto.triggered.connect(lambda on: winapi.autostart_set(bool(on), os.path.abspath(__file__)))
        menu.addAction("Riporta in posizione predefinita", self.reset_position)
        menu.addAction("Impostazioni...", self.open_settings)
        menu.addSeparator()
        menu.addAction("Ricarica configurazione", self.reload)
        menu.addAction("Apri dock.json", lambda: winapi.shell_open(self.cfg.path))
        menu.addSeparator()
        upd = getattr(self, "updater", None)
        if upd is not None and updater.SUPPORTED:
            if upd.available:
                menu.addAction(f"Aggiorna a v{upd.available['version']}...", lambda: upd.ask())
            self._toggle(menu, "Controlla aggiornamenti", "update_check", True)
            menu.addAction("Controlla aggiornamenti ora", lambda: upd.check(manual=True))
        menu.addAction("Informazioni sul dock...", self.show_about)
        menu.addAction("Esci", QApplication.quit)

    # ---- passo 7: nascondi automaticamente ----

    def _busy(self) -> bool:
        # Situazioni in cui il dock deve restare visibile
        app = QApplication.instance()
        if self.inside or self.win_drag is not None or self.drop_x is not None or self.drop_folder is not None or self.drop_merge is not None:
            return True
        if self.panel is not None or app.activePopupWidget() is not None or app.activeModalWidget() is not None:
            return True
        return any(getattr(i, "panel", None) is not None for i in self.plugins.values())

    def _near(self) -> bool:
        # Mouse sulla barra o nella fascia del bordo, all'altezza del dock
        if not WINDOWS:
            return self.inside or self.strip.inside   # la posizione del mouse non e' affidabile
        c = QCursor.pos()
        scr = QGuiApplication.screenAt(self.center.toPoint()) or QGuiApplication.primaryScreen()
        full, g = scr.geometry(), scr.availableGeometry()
        hw = self.base_width() / 2 + 40
        if abs(c.x() - self.center.x()) > hw or not full.contains(c):
            return False
        bar_top = self.center.y() - self.bar_h() / 2
        bar_bottom = self.center.y() + self.bar_h() / 2
        if self.hide_k < 0.5 and bar_top - 8 <= c.y() <= bar_bottom + 8:
            return True
        if self.edge == "bottom":
            return c.y() >= g.y() + g.height() - EDGE_ZONE
        return c.y() <= g.y() + EDGE_ZONE - 1

    def _edge_diag(self, on: bool, now: float):
        # v0.17.1: mouse sulla fascia del bordo ma barra ancora nascosta
        c = QCursor.pos()
        scr = QGuiApplication.screenAt(c) or QGuiApplication.primaryScreen()
        full, g = scr.geometry(), scr.availableGeometry()
        if self.edge == "bottom":
            at_edge = c.y() >= full.y() + full.height() - EDGE_ZONE
        else:
            at_edge = c.y() <= full.y() + EDGE_ZONE - 1
        at_edge = at_edge and abs(c.x() - self.center.x()) <= self.base_width() / 2
        if not (on and self.hide_k > 0.5 and at_edge):
            self.edge_since = None
            return
        if self.edge_since is None:
            self.edge_since = now
        elif now - self.edge_since >= EDGE_DIAG_S and now - self.edge_logged >= 60:
            self.edge_logged = now
            log.warning("autohide: mouse sul bordo ma dock nascosto, cursore=(%d,%d) schermo=%s disponibile=%s "
                        "centro=(%.0f,%.0f) larghezza=%d hide_k=%.2f anim=%s near=%s busy=%s visibile=%s",
                        c.x(), c.y(), full.getRect(), g.getRect(), self.center.x(), self.center.y(),
                        self.base_width(), self.hide_k, self.hide_anim.state(), self._near(), self._busy(),
                        self.isVisible())

    def _autohide_tick(self):
        if self.catcher is not None:
            self.catcher.sync()
        self._leave_tick()
        # Passo 9c: stato attivo/inattivo per il colore dello sfondo
        self.bg.set_active(self.isVisible() and (self._busy() or (self.hide_k < 0.5 and self._near())))
        on = bool(self.st.get("autohide", False)) and self.edge in ("top", "bottom") and self.isVisible()
        now = time.monotonic()
        if WINDOWS:
            self._edge_diag(on, now)
        else:
            if self.devicePixelRatioF() != self.input_scale:
                self.refresh()
            self.strip.sync(on, self.hide_k > 0.5)
        if not on or self._busy() or self._near():
            self.ah_last = max(self.ah_last, now)
            self._slide(0.0)
            return
        if now - self.ah_last >= int(self.st.get("autohide_delay", 800)) / 1000:
            self._slide(1.0)

    # ---- passo 11: chiusura dei pannelli quando il mouse esce ----

    def _open_panels(self) -> list:
        out = [self.panel] if self.panel is not None else []
        out += [i.panel for i in self.plugins.values() if getattr(i, "panel", None) is not None]
        return [p for p in out if p.isVisible()]

    def _leave_hold(self, panels) -> bool:
        # Situazioni in cui il pannello resta aperto anche col mouse fuori
        app = QApplication.instance()
        if app.activePopupWidget() is not None or app.activeModalWidget() is not None:
            return True
        if QGuiApplication.mouseButtons() != Qt.NoButton:
            return True
        if self.win_drag is not None or self.drop_x is not None or self.drop_folder is not None or self.drop_merge is not None:
            return True
        for p in panels:
            if getattr(p, "busy", 0):
                return True
            w = p.focusWidget()
            if isinstance(w, QLineEdit) and w.text():
                return True
        return False

    def _leave_tick(self):
        panels = self._open_panels() if self.st.get("leave_close", False) else []
        if not panels or self._leave_hold(panels):
            self.leave_since = None
            return
        c = QCursor.pos()
        if self.frameGeometry().contains(c) or any(p.frameGeometry().adjusted(-6, -6, 6, 6).contains(c) for p in panels):
            self.leave_since = None
            return
        now = time.monotonic()
        if self.leave_since is None:
            self.leave_since = now
        elif now - self.leave_since >= int(self.st.get("leave_close_delay", 600)) / 1000:
            self.leave_since = None
            self._close_panels()

    def _slide(self, target: float):
        if abs(self.hide_k - target) < 1e-3:
            return
        if self.hide_anim.state() == QVariantAnimation.Running and self.hide_anim.endValue() == target:
            return
        if self.strip is not None:
            self.strip.log.slide(target > 0.5)
        self.hide_anim.stop()
        self.hide_anim.setStartValue(self.hide_k)
        self.hide_anim.setEndValue(target)
        self.hide_anim.start()

    def _on_hide_value(self, v):
        self.hide_k = float(v)
        self.place()

    # ---- passo 6: app aperte e tray ----

    def _poll_running(self):
        if not self.st.get("show_running", True) and not self.st.get("activate_running", True):
            if self.running:
                self.running = {}
                self._running_changed()
            return
        wins = tasks.running_windows(bool(self.st.get("running_all_desktops", True)))
        # Ripiego sul solo nome del file: stesse app installate in cartelle con versione
        by_name = {}
        for exe, hw in wins.items():
            by_name.setdefault(os.path.basename(exe), []).extend(hw)
        found = {}
        # v0.19.0: anche le app dentro le cartelle
        for n, _, _ in self.cfg.walk():
            if n.type != "app":
                continue
            if n.path not in self.exe_of:
                self.exe_of[n.path] = tasks.target_exe(n.path)
            exe = self.exe_of[n.path]
            if exe and exe in wins:
                found[n.id] = wins[exe]
            elif exe and os.path.basename(exe) in by_name:
                found[n.id] = by_name[os.path.basename(exe)]
        changed = set(found) != set(self.running)
        self.running = found
        if changed:
            self._running_changed()

    def _running_changed(self):
        self.update()
        if isinstance(self.panel, FolderPanel):
            self.panel.sync_running()

    def is_running(self, n) -> bool:
        # App aperta, o cartella che ne contiene almeno una (anche in una sottocartella)
        if n.is_folder:
            return any(c.id in self.running for c, _, _ in self.cfg.walk(n.items))
        return n.id in self.running

    def _tray_icon(self) -> QIcon:
        # Icona disegnata: barretta del dock con tre icone
        pm = QPixmap(64, 64)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(40, 44, 52, 235))
        p.drawRoundedRect(QRectF(2, 30, 60, 26), 9, 9)
        for i, c in enumerate((QColor(90, 160, 255), QColor(255, 190, 70), QColor(110, 210, 120))):
            p.setBrush(c)
            p.drawRoundedRect(QRectF(8 + i * 17, 14 + (0 if i == 1 else 8), 14, 14 + (8 if i == 1 else 0)), 4, 4)
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QPointF(32, 50), 2.5, 2.5)
        p.end()
        return QIcon(pm)

    def setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            log.info("area di notifica non disponibile")
            return
        self.tray = QSystemTrayIcon(self._tray_icon(), self)
        self.tray.setToolTip("Dock")
        self.tray_menu = QMenu()
        self.tray_menu.aboutToShow.connect(self._fill_tray_menu)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray)
        self.tray.setVisible(bool(self.st.get("tray", True)))

    def _fill_tray_menu(self):
        m = self.tray_menu
        m.clear()
        m.addAction("Nascondi il dock" if self.isVisible() else "Mostra il dock", self.toggle_visible)
        m.addSeparator()
        self.fill_settings_menu(m, self.width() / 2)

    def _on_tray(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.toggle_visible()

    def toggle_visible(self):
        if self.isVisible():
            if self.panel is not None:
                self.panel.close()
            self.hide()
            self.bg.hide()
            log.info("dock nascosto")
        else:
            self.show_all()
            log.info("dock mostrato")

    def _update_tick(self):
        if updater.SUPPORTED and self.updater.due():
            self.updater.check(manual=False)

    def restart(self):
        # v0.19.0: dopo un aggiornamento RPM; main() rilancia il programma nuovo
        self.restarting = True
        QApplication.quit()

    def show_about(self):
        here = os.path.dirname(os.path.abspath(__file__))
        ver = ""
        try:
            with open(os.path.join(here, ".git", "HEAD"), encoding="utf-8") as fh:
                ref = fh.read().strip()
            if ref.startswith("ref: "):
                with open(os.path.join(here, ".git", *ref[5:].split("/")), encoding="utf-8") as fh:
                    ref = fh.read().strip()
            ver = ref[:7]
        except OSError:
            pass
        QMessageBox.about(
            self, "Informazioni sul dock",
            "<h3>Dock</h3>"
            "<p>Launcher in stile macOS, Python + PySide6.</p>"
            "<p><b>Created, designed and built by Roberto Agria, with some outside help</b></p>"
            + f"<p>Versione {display_version()}" + (f" (commit {ver})" if ver else "") + "</p>"
            + "<p><a href='https://github.com/deartibusnovis/dock-launcher'>github.com/deartibusnovis/dock-launcher</a></p>")

    def open_settings(self):
        from settings_dialog import SettingsDialog
        SettingsDialog(self).exec()

    # ---- modifiche dalla UI ----

    def sort_folder(self, folder):
        """Ordina alfabeticamente (senza distinzione di maiuscole) le icone di una cartella."""
        if not folder.items:
            return
        config.sort_folder(folder, "name|asc")
        self.commit()

    def _save_quiet(self, rebuild: bool = False):
        # v0.18.0: salva i contatori d'uso senza disturbare (niente finestre di errore)
        try:
            self.cfg.save()
        except OSError as e:
            log.warning("salvataggio contatori fallito: %s", e)
            return
        if rebuild:
            QTimer.singleShot(0, self.build)

    def commit(self):
        try:
            self.cfg.save()
        except OSError as e:
            QMessageBox.critical(self, "Salvataggio fallito", str(e))
            return
        self.build()

    def change_icon(self, node):
        dlg = IconPicker(node, self)
        if dlg.exec() and dlg.result_icon:
            node.icon, node.icon_index = dlg.result_icon
            log.info("icona di %s: %s [%d]", node.name, node.icon, node.icon_index)
            self.commit()

    def reset_icon(self, node):
        node.icon, node.icon_index = "", 0
        self.commit()

    def edit_node(self, node):
        if PropertiesDialog(node, self).exec():
            self.commit()

    def add_new(self, kind: str, index=None):
        node = config.Node(type=kind)
        if kind != "separator" and not PropertiesDialog(node, self, new=True).exec():
            return
        self.cfg.add(node, None, index)
        log.info("aggiunto %s %s", kind, node.name)
        self.commit()

    def remove_node(self, node, confirm: bool = True):
        if confirm:
            extra = f"\nLa cartella contiene {len(node.items)} elementi." if node.is_folder and node.items else ""
            ans = QMessageBox.question(self, "Rimuovi dal dock", f"Rimuovere \"{node.name}\" dal dock?{extra}")
            if ans != QMessageBox.StandardButton.Yes:
                return
        self.cfg.remove(node.id)
        log.info("rimosso %s", node.name or node.type)
        self.commit()

    def _reload_external(self) -> bool:
        # Rilegge dock.json se un altro programma l'ha cambiato (una volta per modifica)
        if not self.cfg.changed_on_disk():
            return False
        try:
            cfg = config.load(self.cfg.path)
        except (config.ConfigError, OSError, ValueError) as e:
            now = config._stamp(self.cfg.path)
            if now != self.bad_stamp:
                self.bad_stamp = now
                log.warning("dock.json cambiato da un altro programma ma non valido, lo ignoro: %s", e)
            return False
        for nid, inst in self.plugins.items():
            # I plugin con le stesse impostazioni restano in funzione: riavviarli
            # svuoterebbe la cronologia della Clipboard non salvata su disco
            new = cfg.find(nid)
            if new is not None and new.plugin == inst.node.plugin:
                merged = {**inst.DEFAULTS, **new.config}
                if merged == inst.node.config:
                    new.config = merged
                    inst.node = new
        self.cfg = cfg
        self.apply_settings()
        self.restore_position()
        log.info("configurazione ricaricata: dock.json cambiato da un altro programma")
        return True

    def _watch_config(self):
        # Mai sotto le mani dell'utente: pannelli, menu, dialoghi e trascinamenti
        # usano i nodi della configurazione attuale
        if self._open_panel_id() is None and self._hover_free():
            self._reload_external()

    def reload(self):
        try:
            self.cfg = config.load(self.cfg.path)
        except config.ConfigError as e:
            log.error("ricarica fallita: %s", e)
            QMessageBox.warning(self, "Configurazione non valida", str(e))
            return
        self.apply_settings()
        self.restore_position()
        log.info("configurazione ricaricata")

    # ---- trascinamento ----

    def _accepts(self, mime) -> bool:
        return mime.hasFormat(MIME_NODE) or mime.hasUrls() or mime.hasText()

    def dragEnterEvent(self, ev):
        if not self._accepts(ev.mimeData()):
            return
        if ev.mimeData().hasFormat(MIME_NODE):
            ev.acceptProposedAction()
        else:
            # v0.17.2: da fuori mai come spostamento (Explorer cestinerebbe l'originale)
            # v0.18.2: salvo Maiusc+trascina di collegamenti, che sposta il dock stesso
            dnd.accept_external(ev, allow_move=True)

    def dragMoveEvent(self, ev):
        if not self._accepts(ev.mimeData()):
            return
        target = self._folder_target(ev.position())
        if target is not None and ev.mimeData().hasFormat(MIME_NODE) \
                and bytes(ev.mimeData().data(MIME_NODE)).decode() == target.id:
            target = None  # una cartella non va dentro se stessa
        dragged = None
        if ev.mimeData().hasFormat(MIME_NODE):
            dragged = self.cfg.find(bytes(ev.mimeData().data(MIME_NODE)).decode())
        # v0.18.4: plugin e separatori stanno solo sulla barra, li' si riordinano soltanto
        bar_only = dragged is not None and dragged.type in ("plugin", "separator")
        if bar_only:
            target = None
        merge = None
        if target is None and not bar_only and ev.mimeData().hasFormat(MIME_NODE):
            merge = self._merge_target(ev.position())
            if merge is not None and bytes(ev.mimeData().data(MIME_NODE)).decode() == merge.id:
                merge = None  # l'icona trascinata sopra se stessa
        self.drop_merge = merge.id if merge is not None else None
        if target is not None:
            self.drop_folder, self.drop_x = target.id, None
        elif merge is not None:
            self.drop_folder, self.drop_x = None, None
        else:
            self.drop_folder = None
            self.drop_x = self._indicator_x(self.index_at(ev.position().x()))
        self.update()
        if ev.mimeData().hasFormat(MIME_NODE):
            ev.acceptProposedAction()
        else:
            dnd.accept_external(ev, allow_move=True)

    def dragLeaveEvent(self, ev):
        self.drop_x = None
        self.drop_folder = None
        self.drop_merge = None
        self.update()

    def dropEvent(self, ev):
        folder = self.drop_folder
        merge = self.drop_merge
        self.drop_x = None
        self.drop_folder = None
        self.drop_merge = None
        self.update()
        mime = ev.mimeData()
        index = self.index_at(ev.position().x())
        if mime.hasFormat(MIME_NODE) and merge is not None:
            # v0.16.0: icona su icona, cartella creata a fine trascinamento
            self.pending_merge = (bytes(mime.data(MIME_NODE)).decode(), merge)
            ev.acceptProposedAction()
            return
        if mime.hasFormat(MIME_NODE):
            # Riordino interno: applicato quando drag.exec() ritorna
            self.pending_move = (bytes(mime.data(MIME_NODE)).decode(), index, folder)
            ev.acceptProposedAction()
            return
        def add(nodes):
            for offset, n in enumerate(nodes):
                if folder is not None:
                    self.cfg.add(n, folder)
                else:
                    self.cfg.add(n, None, index + offset)
                log.info("aggiunto da trascinamento: %s %s", n.type, n.path or n.url)
            if folder is not None:
                self.sort_after_drop(self.cfg.find(folder))
            self.commit()

        self.external_drop(ev, add, ev.position().toPoint())

    # ---- v0.18.2: drop da fuori, collegamenti copiati o spostati ----

    def external_drop(self, ev, add, pos):
        """Gestisce un drop esterno (barra o pannello); add(nodes) inserisce le voci."""
        mime = ev.mimeData()
        if mime.hasUrls():
            urls = list(mime.urls())
            links = dnd.has_links(urls)
            mode = dnd.link_mode(self.st) if links else "copy"
            if dnd.only_move(ev):
                # Maiusc+trascina: Explorer offre solo lo spostamento. Il dock sposta
                # prima, e accetta come spostamento solo se e' andato tutto bene
                if not links:
                    ev.ignore()
                    return
                errors = []
                nodes = self._nodes_from_urls(urls, True, errors)
                if errors:
                    ev.ignore()   # l'originale resta dove era
                else:
                    ev.setDropAction(Qt.MoveAction)
                    ev.accept()
                if nodes:
                    add(nodes)
                self._move_errors(errors)
                return
            if not dnd.accept_external(ev):
                return
            if mode == "ask":
                # Il menu si apre a drop concluso: Explorer non resta in attesa
                gpos = self.sender_global(pos)
                QTimer.singleShot(0, lambda: self._ask_drop(urls, add, gpos))
                return
            errors = []
            nodes = self._nodes_from_urls(urls, mode == "move", errors)
            if nodes:
                add(nodes)
            self._move_errors(errors)
            return
        if not dnd.accept_external(ev):
            return
        if mime.hasText():
            n = self._node_from_text(mime.text().strip())
            if n:
                add([n])

    def sort_after_drop(self, folder):
        # v0.18.2: dopo un drop da fuori in una cartella la riordino per nome,
        # salvo che abbia gia' "Mantieni ordinata" (cfg.add ha applicato il suo criterio)
        if folder is not None and folder.is_folder and not folder.is_live and not folder.keep_sorted:
            config.sort_folder(folder, "name|asc")

    def sender_global(self, pos):
        return QCursor.pos()

    def _ask_drop(self, urls, add, gpos):
        menu = QMenu(self)
        copy = menu.addAction("Copia qui il collegamento")
        move = menu.addAction("Sposta qui il collegamento")
        menu.addSeparator()
        menu.addAction("Annulla")
        chosen = menu.exec(gpos)
        if chosen not in (copy, move):
            return
        errors = []
        nodes = self._nodes_from_urls(urls, chosen is move, errors)
        if nodes:
            add(nodes)
        self._move_errors(errors)

    def _nodes_from_urls(self, urls, move, errors):
        return [n for n in (self._node_from_url(u, move, errors) for u in urls) if n]

    def _move_errors(self, errors):
        # Avviso a schermo, a drop concluso: il collegamento e' stato copiato.
        # Finestra propria e non QMessageBox: larghezza fissa, testo giustificato
        # senza buchi e il percorso su una riga sola
        if not errors:
            return
        QTimer.singleShot(0, lambda: MoveErrorDialog(errors, self).exec())

    def _node_from_url(self, url, move=False, errors=None):
        if url.isLocalFile():
            # v0.17.2: .lnk e .url copiati in links\trascinati (dnd.keep_link)
            # v0.18.2: oppure spostati (move=True), con gli errori raccolti in errors
            path = dnd.keep_link(os.path.normpath(url.toLocalFile()), move, errors)
            base = os.path.basename(path.rstrip("\\/")) or path
            stem, ext = os.path.splitext(base)
            if not WINDOWS and winapi.is_app(path):
                return config.Node(type="app", name=winapi.app_name(path), path=path)
            if os.path.isfile(path) and ext.lower() in APP_EXT:
                return config.Node(type="app", name=stem, path=path)
            # v0.19.0: le cartelle del disco nascono dinamiche
            return config.Node(type="file", name=base, path=path, live=os.path.isdir(path))
        return self._node_from_text(url.toString())

    def _node_from_text(self, text: str):
        u = urlparse(text)
        if u.scheme in ("http", "https") and u.hostname:
            return config.Node(type="url", name=u.hostname, url=text)
        return None


class _ThemeExtractor(QObject):
    # v0.17.4: riporta nel thread principale la fine dell'estrazione dei temi
    done = Signal(list)


def setup_logging():
    os.makedirs(config.APP_DIR, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(os.path.join(config.APP_DIR, "dock.log"), encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


class DialogOnTop(QObject):
    # v0.12.1: dock e pannelli sono "sempre in primo piano", quindi un dialogo
    # normale (conferma di rimozione, proprieta', icone) poteva aprirsi sotto di
    # loro e il dock sembrava bloccato in attesa di una risposta invisibile.
    # Ogni dialogo che compare viene portato sopra e in primo piano.
    # v0.12.2: anche i menu (barra, pannelli, tray). Il dock non diventa mai la
    # finestra attiva (NOACTIVATE), quindi un clic su un'altra applicazione non
    # disattivava il dock e il menu restava aperto. Con il menu in primo piano
    # il clic esterno disattiva l'applicazione e Qt chiude il menu.
    # v0.14.1: i sottomenu restano fuori. Portare in primo piano un sottomenu
    # disattivava il menu padre e il clic sulle sue voci (Aggiungi > ...,
    # Nascondi automaticamente > Attivo) andava perso.
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, (QDialog, QMenu)) and obj.isWindow():
            if isinstance(obj, QDialog) or not isinstance(obj.parentWidget(), QMenu):
                QTimer.singleShot(0, lambda w=obj: self._raise(w))
        return False

    @staticmethod
    def _raise(w):
        try:
            if not w.isVisible():
                return
            hwnd = int(w.winId())
        except RuntimeError:
            return  # dialogo gia' distrutto
        # v0.14.2: i dialoghi si aprono al centro dello schermo (una volta sola,
        # poi restano dove l'utente li sposta), non a ridosso del dock
        if isinstance(w, QDialog) and not w.property("dock_centered"):
            w.setProperty("dock_centered", True)
            scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            fg = w.frameGeometry()
            fg.moveCenter(scr.availableGeometry().center())
            w.move(fg.topLeft())
        winapi.set_topmost(hwnd)
        winapi.force_foreground(hwnd)


def main() -> int:
    setup_logging()
    if not WINDOWS:
        winapi.prepare()
    app = QApplication(sys.argv)
    if not WINDOWS:
        winapi.after_app()
    app.setQuitOnLastWindowClosed(False)
    # v0.12.3: i tooltip sopra i pannelli trasparenti uscivano come un riquadro
    # nero con il testo illeggibile; colori espliciti e sfondo pieno
    app.setStyleSheet("QToolTip { color: #f2f2f2; background-color: #202028; "
                      "border: 1px solid #5a5a66; border-radius: 4px; padding: 3px 6px; }")
    on_top = DialogOnTop(app)
    app.installEventFilter(on_top)
    try:
        cfg = config.load()
    except config.ConfigError as e:
        log.error("configurazione non valida: %s", e)
        return 1
    # v0.17.1: istanza unica, se ce n'e' gia' una le chiedo di farsi vedere
    if not cfg.settings.get("allow_multiple", False):
        sock = QLocalSocket()
        sock.connectToServer(INSTANCE_NAME)
        if sock.waitForConnected(500):
            sock.write(b"show")
            sock.flush()
            sock.waitForBytesWritten(500)
            sock.disconnectFromServer()
            log.info("dock gia' attivo: richiamato, questa copia si chiude")
            return 0
    log.info("dock %s", display_version())
    win = DockWindow(cfg)
    # v0.17.4: estrazione in sottofondo dei temi del pacchetto cambiati
    pending = themes.pending_bundled()
    if pending:
        ext = _ThemeExtractor(app)
        ext.done.connect(lambda names: names and win.build())
        threading.Thread(target=lambda: ext.done.emit(themes.extract_bundled(pending)), daemon=True).start()
    server = QLocalServer(app)
    if not server.listen(INSTANCE_NAME):
        QLocalServer.removeServer(INSTANCE_NAME)
        if not server.listen(INSTANCE_NAME):
            log.warning("istanza unica non disponibile: %s", server.errorString())

    def on_conn():
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.readyRead.connect(lambda c=conn: (c.readAll(), win.summon()))
            conn.disconnected.connect(conn.deleteLater)
    server.newConnection.connect(on_conn)
    win.show_all()
    # Riposiziona dopo il primo giro di eventi, quando le dimensioni sono definitive
    QTimer.singleShot(0, win.restore_position)
    if config.PACKAGED:
        winapi.autostart_refresh(os.path.abspath(__file__))
    code = app.exec()
    if win.restarting:
        server.close()
        logging.shutdown()
        os.execv(winapi.PACKAGE_CMD, [winapi.PACKAGE_CMD])
    return code


if __name__ == "__main__":
    sys.exit(main())
