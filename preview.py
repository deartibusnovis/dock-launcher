#!/usr/bin/env python
# File: preview.py
#
# Anteprima di immagini, video e audio (v0.14.0), usata dai pannelli delle
# cartelle (anche dinamiche, es. Download) e dal plugin Clipboard.
#
# Finestra senza bordi accanto al pannello di origine (a destra se c'e'
# spazio, altrimenti a sinistra), trasparente agli input e senza focus, cosi'
# non disturba clic, ricerca e chiusura automatica del pannello.
#
#   immagine  ridotta al massimo a SCREEN_FRAC dello schermo, con le
#             dimensioni in pixel
#   video     riquadro VIDEO_W px, con audio (v0.14.2) a volume AUDIO_VOLUME,
#             dal 10% della durata, in loop;
#             sotto nome, durata e risoluzione
#   audio     copertina (se presente), titolo, artista, barra di avanzamento;
#             l'audio si sente a volume AUDIO_VOLUME
#
# Video e audio usano Qt Multimedia (backend FFmpeg incluso in PySide6),
# niente programmi esterni. Il modulo multimediale si importa solo alla prima
# anteprima: se manca, video e audio restano senza anteprima.

import logging
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QGuiApplication, QImage, QPixmap
from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget

log = logging.getLogger("dock.preview")

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".avi", ".wmv", ".webm", ".m4v", ".mpg", ".mpeg"}
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".wma", ".opus"}
SCREEN_FRAC = 0.6
VIDEO_W = 480
COVER = 160
AUDIO_VOLUME = 0.4
DELAY_MS = 450   # sosta del mouse prima dell'anteprima (pannelli e Clipboard)


def kind_of(path: str):
    # "image", "video", "audio" oppure None
    if not path or not os.path.isfile(path):
        return None
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    return None


def _fmt_time(ms: int) -> str:
    s = max(0, int(ms) // 1000)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class MediaPreview(QWidget):
    def __init__(self, dark: bool):
        flags = (Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint
                 | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("preview")
        bg, fg, bd = ("#202028", "#f2f2f2", "#5a5a66") if dark else ("#f4f4f8", "#1a1a1a", "#b0b0bc")
        self.setStyleSheet(
            f"QWidget#preview {{ background: {bg}; border: 1px solid {bd}; }}"
            f"QLabel {{ color: {fg}; background: transparent; }}"
            f"QProgressBar {{ background: {bd}; border: none; height: 4px; }}"
            f"QProgressBar::chunk {{ background: #3d8bfd; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 6)
        lay.setSpacing(4)
        self.img = QLabel()
        self.img.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.img)
        self.video = None        # QVideoWidget, creato alla prima anteprima video
        self.title = QLabel()
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        lay.addWidget(self.bar)
        self.info = QLabel()
        self.info.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.info)
        self.player = None
        self.audio = None
        self.kind = None
        self.key = None          # cosa e' mostrato ora (percorso o oggetto della voce)
        self.anchor = None
        self.name = ""

    # ---- multimedia ----

    def _media(self) -> bool:
        if self.player is not None:
            return True
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget
        except ImportError as e:
            log.warning("Qt Multimedia non disponibile: %s", e)
            return False
        self.video = QVideoWidget()
        self.video.setFixedSize(VIDEO_W, VIDEO_W * 9 // 16)
        self.layout().insertWidget(1, self.video)
        self.audio = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        self.player.mediaStatusChanged.connect(self._status)
        self.player.durationChanged.connect(self._duration)
        self.player.positionChanged.connect(lambda p: self.bar.setValue(int(p)))
        self.player.errorOccurred.connect(self._error)
        return True

    def stop(self):
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())

    def _status(self, st):
        from PySide6.QtMultimedia import QMediaMetaData, QMediaPlayer
        if st != QMediaPlayer.MediaStatus.LoadedMedia:
            return
        md = self.player.metaData()
        dur = self.player.duration()
        if self.kind == "video":
            res = md.value(QMediaMetaData.Resolution)
            parts = [_fmt_time(dur)] if dur > 0 else []
            if res is not None and not res.isEmpty():
                parts.append(f"{res.width()} \u00d7 {res.height()}")
            self.title.setText(self.name)
            self.info.setText("  \u00b7  ".join(parts))
            if dur > 0:
                self.player.setPosition(dur // 10)
        else:
            title = md.stringValue(QMediaMetaData.Title) or self.name
            artist = md.stringValue(QMediaMetaData.ContributingArtist) or md.stringValue(QMediaMetaData.AlbumArtist)
            self.title.setText(f"<b>{title}</b>" + (f"<br>{artist}" if artist else ""))
            self.info.setText(_fmt_time(dur) if dur > 0 else "")
            cover = md.value(QMediaMetaData.CoverArtImage) or md.value(QMediaMetaData.ThumbnailImage)
            if isinstance(cover, QImage) and not cover.isNull():
                self.img.setPixmap(QPixmap.fromImage(cover).scaled(
                    COVER, COVER, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                self.img.show()
        self.player.play()
        self._place()

    def _error(self, *_):
        # v0.14.1: file non leggibile (es. registrazione dello Strumento di
        # cattura interrotta, pochi byte): lo dico nell'anteprima e nel log
        log.warning("anteprima non riuscita per %s: %s", self.key, self.player.errorString())
        self.title.setText(self.name)
        self.info.setText("File non riproducibile")
        self.bar.hide()
        self._place()

    def _duration(self, d):
        self.bar.setRange(0, max(1, int(d)))

    # ---- visualizzazione ----

    def _reset(self, kind):
        self.stop()
        self.kind = kind
        self.img.clear()
        self.img.setVisible(kind == "image")
        if self.video is not None:
            self.video.setVisible(kind == "video")
        self.title.clear()
        self.title.setVisible(kind in ("video", "audio"))
        self.bar.setVisible(kind == "audio")
        self.bar.setValue(0)
        self.info.clear()

    def show_image(self, img: QImage, anchor, key=None, name=""):
        if img.isNull():
            self.hide()
            return
        self._reset("image")
        self.key, self.anchor = key, anchor
        g = self._screen(anchor)
        pm = QPixmap.fromImage(img)
        maxw, maxh = int(g.width() * SCREEN_FRAC), int(g.height() * SCREEN_FRAC)
        if pm.width() > maxw or pm.height() > maxh:
            pm = pm.scaled(maxw, maxh, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.img.setPixmap(pm)
        self.info.setText((name + "  \u00b7  " if name else "") + f"{img.width()} \u00d7 {img.height()}")
        self._place()

    def show_file(self, path: str, anchor, key=None) -> bool:
        kind = kind_of(path)
        name = os.path.basename(path)
        if kind == "image":
            from PySide6.QtGui import QImageReader
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            self.show_image(reader.read(), anchor, key or path, name)
            return True
        if kind not in ("video", "audio") or not self._media():
            return False
        self._reset(kind)
        self.key, self.anchor, self.name = key or path, anchor, name
        self.title.setText(name)
        self.info.setText("caricamento...")
        self.audio.setMuted(False)  # v0.14.2: audio anche nei video
        self.audio.setVolume(AUDIO_VOLUME)
        self.player.setSource(QUrl.fromLocalFile(path))
        self._place()
        return True

    def _screen(self, anchor):
        scr = QGuiApplication.screenAt(anchor.geometry().center()) or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def _place(self):
        if self.anchor is None:
            return
        self.adjustSize()
        g = self._screen(self.anchor)
        w, h = self.width(), self.height()
        pg = self.anchor.frameGeometry()
        x = pg.right() + 8 if pg.right() + 8 + w <= g.right() else pg.left() - 8 - w
        x = max(g.left() + 4, min(x, g.right() - w - 4))
        y = max(g.top() + 4, min(pg.top(), g.bottom() - h - 4))
        self.move(x, y)
        self.show()
        self.raise_()

    def dismiss(self):
        self.stop()
        self.key = None
        self.hide()

    def hideEvent(self, ev):
        self.stop()
        super().hideEvent(ev)
