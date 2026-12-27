#!/usr/bin/env python
# File: plugins/clipboard.py
#
# Plugin Clipboard: cronologia degli appunti nel dock.
#
# Cattura (evento dataChanged di Qt, niente polling) di testo, immagini e
# liste di file copiati da Esplora file. Scarta:
#   - le copie marcate dai password manager come da non registrare
#     (formati ExcludeClipboardContentFromMonitorProcessing, Clipboard Viewer
#     Ignore, CanIncludeInClipboardHistory = 0: KeePass, 1Password, Bitwarden...)
#   - gli elementi piu' grandi di max_size_kb
#   - le copie fatte dal plugin stesso quando rimette una voce negli appunti
# Passo 5b: con save_secrets attivo (predefinito) le copie dei password manager
# NON vengono scartate: entrano come voci "riservate" (lucchetto), con il testo
# mascherato nel pannello se mask_secrets e' attivo, escluse dalla ricerca e,
# su disco, cifrate con DPAPI (leggibili solo dal tuo utente Windows su quel PC).
# Un duplicato non si raddoppia: la voce esistente sale in cima.
# Le voci fissate (pinned) non escono mai per limite di numero.
#
# Opzioni (config del nodo):
#   max_items      elementi memorizzati (5..500)
#   visible_rows   righe visibili nel pannello prima dello scorrimento
#   max_size_kb    dimensione massima di un elemento
#   persist        salva la cronologia su disco (%APPDATA%\dock\clipboard\<id>)
#                  predefinito: spento
#   paste_on_click oltre a copiare, incolla nella finestra che era attiva
#   hotkey         scorciatoia globale per aprire il pannello vicino al mouse
#   hotkey_enabled scorciatoia attiva/disattiva (anche dal menu destro dell'icona)
#   save_secrets   registra anche le copie dei password manager
#   mask_secrets   nel pannello mostra le voci riservate come puntini
#
# Pannello: ricerca, elenco con anteprima, clic = copia (e incolla se attivo),
# Invio = come il clic, Canc = elimina; tasto destro: copia, incolla,
# fissa/sblocca, elimina, svuota (tranne fissate), svuota tutto.
#
# v0.13.0: anteprima ingrandita delle immagini. Sosta di PREVIEW_MS sulla riga
# di un'immagine (oppure Spazio sulla riga selezionata, o "Mostra ingrandita"
# dal menu) apre accanto al pannello una finestra con l'immagine ridotta al
# massimo al PREVIEW_SCREEN dello schermo e le dimensioni in pixel. La finestra
# non prende focus ne' clic; si chiude uscendo dalla riga, su una voce che non
# e' un'immagine o alla chiusura del pannello. Le righe immagine non hanno
# tooltip di testo.
# v0.14.0: l'anteprima usa preview.MediaPreview, la stessa dei pannelli delle
# cartelle: oltre alle immagini, anche le voci "file" con un'immagine, un
# video o un audio come primo file. Voce di menu "Anteprima".

import base64
import hashlib
import json
import logging
import os
import time

from PySide6.QtCore import QBuffer, QFileInfo, QIODevice, QMimeData, QPoint, QRect, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileIconProvider, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QSpinBox, QWidget,
)

import preview
from sysapi import winapi
from config import APP_DIR
from plugin_api import DockPlugin
from popup import PopupPanel

log = logging.getLogger("dock.plugin.clipboard")

EXCLUDE_FORMATS = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")
HISTORY_FORMAT = "CanIncludeInClipboardHistory"
ROW_H = 44
PREVIEW_MS = preview.DELAY_MS   # v0.13.0: sosta prima dell'anteprima ingrandita
THUMB = 36


class ClipItem:
    __slots__ = ("kind", "text", "files", "png", "ts", "pinned", "key", "secret")

    def __init__(self, kind, text="", files=None, png=b"", ts=None, pinned=False, secret=False):
        self.kind = kind          # text | image | files
        self.text = text
        self.files = files or []
        self.png = png            # immagine come PNG
        self.ts = ts or time.time()
        self.pinned = pinned
        self.secret = secret      # copiata da un password manager
        raw = text.encode("utf-8") if kind == "text" else ("\n".join(self.files).encode() if kind == "files" else png)
        self.key = kind + ":" + hashlib.sha1(raw).hexdigest()

    def size(self) -> int:
        if self.kind == "image":
            return len(self.png)
        return len(self.text.encode("utf-8")) + sum(len(f) for f in self.files)

    def preview(self) -> str:
        if self.kind == "text":
            one = " ".join(self.text.split())
            return one[:140] + ("..." if len(one) > 140 else "")
        if self.kind == "files":
            names = [os.path.basename(f.rstrip("\\/")) or f for f in self.files]
            return f"{len(names)} file: " + ", ".join(names[:4]) + ("..." if len(names) > 4 else "")
        img = QImage.fromData(self.png)
        return f"Immagine {img.width()}x{img.height()}"

    def to_dict(self) -> dict:
        d = {"kind": self.kind, "ts": self.ts, "pinned": self.pinned}
        if self.secret:
            # Contenuto cifrato con DPAPI; se la cifratura fallisce la voce non si salva
            payload = json.dumps({"text": self.text, "files": self.files,
                                  "png": base64.b64encode(self.png).decode()}).encode("utf-8")
            enc = winapi.dpapi_protect(payload)
            if enc is None:
                return None
            d["secret"] = True
            d["blob"] = base64.b64encode(enc).decode()
            return d
        if self.kind == "text":
            d["text"] = self.text
        elif self.kind == "files":
            d["files"] = self.files
        else:
            d["png"] = base64.b64encode(self.png).decode()
        return d

    @classmethod
    def from_dict(cls, d):
        if d.get("secret"):
            raw = winapi.dpapi_unprotect(base64.b64decode(d.get("blob", "")))
            if raw is None:
                return None
            c = json.loads(raw.decode("utf-8"))
            return cls(d["kind"], c.get("text", ""), c.get("files"), base64.b64decode(c.get("png", "")),
                       d.get("ts"), d.get("pinned", False), secret=True)
        return cls(d["kind"], d.get("text", ""), d.get("files"), base64.b64decode(d.get("png", "")),
                   d.get("ts"), d.get("pinned", False))


class ClipboardPlugin(DockPlugin):
    id = "clipboard"
    title = "Clipboard"
    description = "Cronologia degli appunti: testo, immagini e file"
    DEFAULTS = {
        "max_items": 25,
        "visible_rows": 10,
        "max_size_kb": 1024,
        "persist": False,
        "paste_on_click": False,
        "hotkey": "Ctrl+Shift+V",
        "hotkey_enabled": True,
        "save_secrets": True,
        "mask_secrets": True,
    }

    def __init__(self, dock, node):
        super().__init__(dock, node)
        self.items = []
        self.ignore_next = False
        self.panel = None
        self.prev_hwnd = None
        self.save_timer = QTimer()
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(1500)
        self.save_timer.timeout.connect(self._save_history)

    # ---- ciclo di vita ----

    def start(self):
        if self.config.get("persist"):
            self._load_history()
        QGuiApplication.clipboard().dataChanged.connect(self._on_clipboard)
        self.dock.register_hotkey(self, self.config.get("hotkey", ""), self.open_at_cursor)

    def stop(self):
        try:
            QGuiApplication.clipboard().dataChanged.disconnect(self._on_clipboard)
        except (RuntimeError, TypeError):
            pass
        self.dock.unregister_hotkey(self)
        if self.save_timer.isActive():
            self.save_timer.stop()
            self._save_history()
        if self.panel is not None:
            self.panel.close()

    # ---- persistenza ----

    def _store_path(self) -> str:
        return os.path.join(APP_DIR, "clipboard", f"{self.node.id}.json")

    def _load_history(self):
        path = self._store_path()
        try:
            with open(path, encoding="utf-8") as fh:
                loaded = [ClipItem.from_dict(d) for d in json.load(fh)]
                self.items = [i for i in loaded if i is not None]
            log.info("cronologia caricata: %d voci", len(self.items))
        except FileNotFoundError:
            pass
        except Exception:
            log.exception("cronologia illeggibile: %s", path)

    def _save_history(self):
        path = self._store_path()
        if not self.config.get("persist"):
            # Persistenza spenta: niente su disco, e tolgo un eventuale file vecchio
            if os.path.exists(path):
                os.remove(path)
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            rows = [i.to_dict() for i in self.items]
            json.dump([r for r in rows if r is not None], fh, ensure_ascii=False)
        os.replace(tmp, path)

    def _changed(self):
        self.save_timer.start()
        self.update()
        if self.panel is not None:
            self.panel.reload()

    # ---- cattura ----

    def _is_secret(self, mime) -> bool:
        # Vero se chi ha copiato ha chiesto di non registrare (password manager)
        fmts = mime.formats()
        for f in fmts:
            if any(x in f for x in EXCLUDE_FORMATS):
                return True
            if HISTORY_FORMAT in f:
                data = bytes(mime.data(f))
                if data[:4] == b"\x00\x00\x00\x00":
                    return True
        return False

    def _on_clipboard(self):
        if self.ignore_next:
            self.ignore_next = False
            return
        mime = QGuiApplication.clipboard().mimeData()
        if mime is None:
            return
        secret = self._is_secret(mime)
        if secret and not self.config.get("save_secrets", True):
            return
        item = None
        if mime.hasUrls() and all(u.isLocalFile() for u in mime.urls()):
            item = ClipItem("files", files=[os.path.normpath(u.toLocalFile()) for u in mime.urls()])
        elif mime.hasImage():
            img = mime.imageData()
            if isinstance(img, QImage) and not img.isNull():
                buf = QBuffer()
                buf.open(QIODevice.WriteOnly)
                img.save(buf, "PNG")
                item = ClipItem("image", png=bytes(buf.data()))
        elif mime.hasText() and mime.text().strip():
            item = ClipItem("text", text=mime.text())
        if item is None:
            return
        item.secret = secret
        if item.size() > int(self.config.get("max_size_kb", 1024)) * 1024:
            log.info("voce scartata: %d byte oltre il limite", item.size())
            return
        self._push(item)

    def _push(self, item: ClipItem):
        old = next((i for i in self.items if i.key == item.key), None)
        if old is not None:
            self.items.remove(old)
            item.pinned = old.pinned
            item.secret = item.secret or old.secret
        self.items.insert(0, item)
        self._trim()
        self._changed()

    def _trim(self):
        limit = int(self.config.get("max_items", 25))
        while len(self.items) > limit:
            victim = next((i for i in reversed(self.items) if not i.pinned), None)
            if victim is None:
                break
            self.items.remove(victim)

    # ---- azioni sulle voci ----

    def copy_item(self, item: ClipItem):
        mime = QMimeData()
        if item.kind == "text":
            mime.setText(item.text)
        elif item.kind == "files":
            mime.setUrls([QUrl.fromLocalFile(f) for f in item.files])
        else:
            mime.setImageData(QImage.fromData(item.png))
        self.ignore_next = True
        QGuiApplication.clipboard().setMimeData(mime)
        # La voce usata torna in cima
        if item in self.items:
            self.items.remove(item)
            self.items.insert(0, item)
            self._changed()

    def paste_item(self, item: ClipItem):
        self.copy_item(item)
        target = self.prev_hwnd
        if self.panel is not None:
            self.panel.close()

        def do_paste():
            winapi.focus_window(target)
            QTimer.singleShot(60, winapi.send_ctrl_v)
        QTimer.singleShot(120, do_paste)

    def use_item(self, item: ClipItem):
        if self.config.get("paste_on_click"):
            self.paste_item(item)
        else:
            self.copy_item(item)
            if self.panel is not None:
                self.panel.close()

    def toggle_pin(self, item):
        item.pinned = not item.pinned
        self._changed()

    def delete_item(self, item):
        if item in self.items:
            self.items.remove(item)
            self._changed()

    def clear(self, keep_pinned=True):
        self.items = [i for i in self.items if keep_pinned and i.pinned]
        self._changed()

    # ---- dock ----

    def icon(self, size: int) -> QPixmap:
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        s = size / 64.0
        # Tavoletta
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(176, 122, 72))
        p.drawRoundedRect(QRectF(10 * s, 8 * s, 44 * s, 52 * s), 7 * s, 7 * s)
        # Foglio
        p.setBrush(QColor(250, 250, 246))
        p.drawRoundedRect(QRectF(16 * s, 16 * s, 32 * s, 38 * s), 3 * s, 3 * s)
        p.setPen(QPen(QColor(150, 150, 160), 2.2 * s))
        for y in (26, 33, 40, 47):
            p.drawLine(QPoint(int(21 * s), int(y * s)), QPoint(int((43 if y != 47 else 34) * s), int(y * s)))
        # Molla
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(120, 126, 138))
        p.drawRoundedRect(QRectF(23 * s, 4 * s, 18 * s, 10 * s), 3 * s, 3 * s)
        p.end()
        return pm

    def badge(self):
        return str(len(self.items)) if self.items else None

    def on_click(self, anchor: QRect, up: bool):
        self.prev_hwnd = winapi.foreground_window()
        self._open(anchor, up)

    def open_at_cursor(self):
        self.prev_hwnd = winapi.foreground_window()
        pos = winapi.cursor_pos()
        self._open(QRect(pos.x(), pos.y(), 1, 1), True)

    def _open(self, anchor, up):
        if self.panel is not None:
            self.panel.close()
        panel = self.panel = ClipboardPanel(self, anchor, up)

        def gone(*_):
            # Riaprendo il pannello, il precedente sparisce quando c'e' gia' il nuovo
            if self.panel is panel:
                self.panel = None
        panel.destroyed.connect(gone)
        panel.popup()

    def context_actions(self, menu: QMenu):
        menu.addAction("Apri cronologia", lambda: self.dock.launch(self.node))
        hk = self.config.get("hotkey", "")
        if hk:
            a = menu.addAction(f"Scorciatoia {hk} attiva")
            a.setCheckable(True)
            a.setChecked(bool(self.config.get("hotkey_enabled", True)))
            a.toggled.connect(lambda on: self.dock.set_hotkeys_enabled(self, on))
        menu.addAction("Svuota (tranne le fissate)", lambda: self.clear(True))
        menu.addAction("Svuota tutto", lambda: self.clear(False))

    def settings_widget(self, parent):
        return ClipboardSettings(self, parent)


class ClipboardSettings(QWidget):
    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        c = plugin.config
        f = QFormLayout(self)
        f.setContentsMargins(0, 0, 0, 0)
        self.max_items = self._spin(5, 500, c["max_items"])
        f.addRow("Elementi memorizzati", self.max_items)
        self.rows = self._spin(3, 30, c["visible_rows"])
        f.addRow("Righe visibili", self.rows)
        self.size = self._spin(16, 20480, c["max_size_kb"], " KB")
        f.addRow("Dimensione massima", self.size)
        self.persist = QCheckBox("Salva la cronologia su disco")
        self.persist.setChecked(bool(c["persist"]))
        f.addRow(self.persist)
        self.paste = QCheckBox("Clic su una voce: incolla anche nella finestra attiva")
        self.paste.setChecked(bool(c["paste_on_click"]))
        f.addRow(self.paste)
        self.hotkey = QLineEdit(c["hotkey"])
        self.hotkey.setPlaceholderText("es. Ctrl+Shift+V, vuoto = nessuna")
        self.hk_on = QCheckBox("Attiva")
        self.hk_on.setChecked(bool(c.get("hotkey_enabled", True)))
        self.hk_on.toggled.connect(self.hotkey.setEnabled)
        self.hotkey.setEnabled(self.hk_on.isChecked())
        row = QHBoxLayout()
        row.addWidget(self.hk_on)
        row.addWidget(self.hotkey, 1)
        f.addRow("Scorciatoia globale", row)
        self.secrets = QCheckBox("Registra anche le copie dei password manager")
        self.secrets.setChecked(bool(c.get("save_secrets", True)))
        f.addRow(self.secrets)
        self.mask = QCheckBox("Nascondi il contenuto delle voci riservate (puntini)")
        self.mask.setChecked(bool(c.get("mask_secrets", True)))
        self.secrets.toggled.connect(self.mask.setEnabled)
        self.mask.setEnabled(self.secrets.isChecked())
        f.addRow(self.mask)
        note = QLabel("Le voci dei password manager sono salvate su disco cifrate (DPAPI), "
                      "leggibili solo dal tuo utente Windows su questo PC.")
        note.setWordWrap(True)
        f.addRow(note)

    def _spin(self, lo, hi, val, suffix=""):
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setValue(int(val))
        if suffix:
            s.setSuffix(suffix)
        return s

    def apply(self):
        p = self.plugin
        c = p.config
        c["max_items"] = self.max_items.value()
        c["visible_rows"] = self.rows.value()
        c["max_size_kb"] = self.size.value()
        c["persist"] = self.persist.isChecked()
        c["paste_on_click"] = self.paste.isChecked()
        c["save_secrets"] = self.secrets.isChecked()
        c["mask_secrets"] = self.mask.isChecked()
        if not c["save_secrets"]:
            # Spegnendo l'opzione tolgo anche le voci riservate gia' registrate
            p.items = [i for i in p.items if not i.secret]
        hk = self.hotkey.text().strip()
        if hk and winapi.parse_hotkey(hk) is None:
            hk = c["hotkey"]
        on = self.hk_on.isChecked()
        if hk != c["hotkey"] or on != bool(c.get("hotkey_enabled", True)):
            c["hotkey"] = hk
            c["hotkey_enabled"] = on
            p.dock.unregister_hotkey(p)
            p.dock.register_hotkey(p, hk, p.open_at_cursor)
        p._trim()
        p._save_history()
        p._changed()


class ClipboardPanel(PopupPanel):
    def __init__(self, plugin: ClipboardPlugin, anchor, up):
        super().__init__(plugin.dock, anchor, up)
        self.plugin = plugin
        col = self.text_color()
        title = QLabel(f"<b>{plugin.node.name or plugin.title}</b>")
        title.setStyleSheet(f"color: {col};")
        self.body.addWidget(title)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cerca...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.reload)
        self.body.addWidget(self.search)
        self.list = QListWidget()
        self.list.setIconSize(QSize(THUMB, THUMB))
        self.list.setUniformItemSizes(True)
        self.list.setTextElideMode(Qt.ElideRight)
        hover = "rgba(255,255,255,45)" if self.dark() else "rgba(0,0,0,30)"
        self.list.setStyleSheet(
            f"QListWidget {{ background: transparent; border: none; color: {col}; }}"
            f"QListWidget::item {{ height: {ROW_H}px; border-radius: 6px; padding: 0 4px; }}"
            f"QListWidget::item:hover, QListWidget::item:selected {{ background: {hover}; color: {col}; }}")
        self.list.itemActivated.connect(lambda it: self._use(it))
        self.list.itemClicked.connect(lambda it: self._use(it))
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        # v0.13.0: anteprima ingrandita delle immagini
        self.preview = None
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(PREVIEW_MS)
        self.preview_timer.timeout.connect(self._preview_hovered)
        self.hover_item = None
        self.list.setMouseTracking(True)
        self.list.itemEntered.connect(self._entered)
        self.list.viewport().installEventFilter(self)
        self.body.addWidget(self.list)
        self.empty = QLabel("Nessuna voce negli appunti")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setStyleSheet(f"color: {col}; padding: 12px;")
        self.body.addWidget(self.empty)
        self.setFixedWidth(440)
        self.reload()
        self.search.setFocus()

    def reload(self):
        q = self.search.text().strip().lower()
        self.list.clear()
        provider = QFileIconProvider()
        mask = bool(self.plugin.config.get("mask_secrets", True))
        for it in self.plugin.items:
            hidden = it.secret and mask
            label = ("\u2022" * 10 + "  (password manager)") if hidden else it.preview()
            # Le voci mascherate non rispondono alla ricerca sul contenuto
            if q and q not in label.lower() and (hidden or q not in it.text.lower()):
                continue
            mark = ("\u2605 " if it.pinned else "") + ("\U0001F512 " if it.secret else "")
            w = QListWidgetItem(mark + label)
            w.setData(Qt.UserRole, it)
            if hidden:
                w.setToolTip("Voce riservata: contenuto nascosto")
            elif it.kind == "image":
                pass  # v0.13.0: niente tooltip, c'e' l'anteprima ingrandita
            elif self._previewable(it):
                w.setToolTip("")  # v0.14.0: anteprima multimediale al posto del tooltip
            else:
                w.setToolTip(it.text[:1500] if it.kind == "text" else "\n".join(it.files) or label)
            if it.kind == "image":
                w.setIcon(QIcon(QPixmap.fromImage(QImage.fromData(it.png))))
            elif it.kind == "files":
                w.setIcon(provider.icon(QFileInfo(it.files[0])) if it.files else provider.icon(QFileIconProvider.File))
            self.list.addItem(w)
        n = self.list.count()
        rows = max(1, min(n, int(self.plugin.config.get("visible_rows", 10))))
        self.list.setFixedHeight(rows * (ROW_H + 2) + 4)
        self.list.setVisible(n > 0)
        self.empty.setVisible(n == 0)
        if n:
            self.list.setCurrentRow(0)
        self.place()

    def _item(self, w):
        return w.data(Qt.UserRole) if w is not None else None

    def _use(self, w):
        it = self._item(w)
        if it is not None:
            self.plugin.use_item(it)

    def _menu(self, pos):
        it = self._item(self.list.itemAt(pos))
        menu = QMenu(self)
        if it is not None:
            if self._previewable(it):
                menu.addAction("Anteprima", lambda: self.show_preview(it))
            menu.addAction("Copia", lambda: (self.plugin.copy_item(it), self.close()))
            menu.addAction("Incolla", lambda: self.plugin.paste_item(it))
            menu.addAction("Sblocca" if it.pinned else "Fissa", lambda: self.plugin.toggle_pin(it))
            menu.addAction("Elimina", lambda: self.plugin.delete_item(it))
            menu.addSeparator()
        menu.addAction("Svuota (tranne le fissate)", lambda: self.plugin.clear(True))
        menu.addAction("Svuota tutto", lambda: self.plugin.clear(False))
        self.hold()
        menu.exec(self.list.mapToGlobal(pos))
        self.release()

    # ---- v0.13.0: anteprima ingrandita ----

    def _previewable(self, it) -> bool:
        if it is None or (it.secret and bool(self.plugin.config.get("mask_secrets", True))):
            return False
        return it.kind == "image" or (it.kind == "files" and bool(it.files) and preview.kind_of(it.files[0]) is not None)

    def _entered(self, w):
        it = self._item(w)
        if self._previewable(it):
            if self.preview is not None and self.preview.isVisible() and self.preview.key is it:
                return
            self.hide_preview()
            self.hover_item = it
            self.preview_timer.start()
        else:
            self.hover_item = None
            self.preview_timer.stop()
            self.hide_preview()

    def _preview_hovered(self):
        if self.hover_item is not None and self.isVisible():
            self.show_preview(self.hover_item)

    def show_preview(self, it):
        if self.preview is None:
            self.preview = preview.MediaPreview(self.dark())
        if it.kind == "image":
            self.preview.show_image(QImage.fromData(it.png), self, key=it)
        elif it.kind == "files" and it.files:
            self.preview.show_file(it.files[0], self, key=it)

    def hide_preview(self):
        if self.preview is not None:
            self.preview.dismiss()

    def eventFilter(self, obj, ev):
        if obj is self.list.viewport() and ev.type() == ev.Type.Leave:
            self.hover_item = None
            self.preview_timer.stop()
            self.hide_preview()
        return super().eventFilter(obj, ev)

    def closeEvent(self, ev):
        self.preview_timer.stop()
        if self.preview is not None:
            self.preview.close()
            self.preview.deleteLater()
            self.preview = None
        super().closeEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Space and not self.search.hasFocus():
            it = self._item(self.list.currentItem())
            if self.preview is not None and self.preview.isVisible():
                self.hide_preview()
            elif self._previewable(it):
                self.show_preview(it)
            return
        if ev.key() == Qt.Key_Delete and self.list.currentItem() is not None and not self.search.hasFocus():
            self.plugin.delete_item(self._item(self.list.currentItem()))
            return
        if ev.key() in (Qt.Key_Down, Qt.Key_Up) and self.search.hasFocus():
            self.list.setFocus()
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self.list.currentItem() is not None:
            self._use(self.list.currentItem())
            return
        super().keyPressEvent(ev)


PLUGIN = ClipboardPlugin
