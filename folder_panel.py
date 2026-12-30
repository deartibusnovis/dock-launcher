#!/usr/bin/env python
# File: folder_panel.py
#
# Pannello delle cartelle del dock (passo 4), basato su PopupPanel.
#
# In alto il percorso ("Lavoro > Progetti > Documenti"): ogni tratto e' cliccabile e porta
# a quel livello; la freccia a sinistra torna su di un livello. Sotto, una
# griglia di icone con il nome: clic su app/file/URL li apre e chiude il
# pannello, clic su una sottocartella ci entra (un solo pannello, niente
# finestre sovrapposte). Esc o Backspace tornano su di un livello e, dalla
# cartella di partenza, Esc chiude.
#
# Tasto destro su un'icona: Cambia icona, Icona predefinita, Proprieta',
# Sposta nella cartella superiore, Rimuovi. Tasto destro sullo spazio vuoto:
# Aggiungi (applicazione, file, URL, sottocartella) nella cartella corrente.
# File, collegamenti e URL trascinati sul pannello vengono aggiunti alla
# cartella corrente. Ogni modifica passa dal dock (salvataggio e ridisegno
# delle miniature 2x2).
#
# Passo 9: cartelle dinamiche (nodi file con live). Il contenuto si legge dal
# disco a ogni apertura: sottocartelle prima, poi i file, in ordine alfabetico,
# al massimo LIVE_MAX elementi; .lnk ed .exe diventano applicazioni (con il
# nome senza estensione). Le sottocartelle si aprono nello stesso pannello.
# Dentro una cartella dinamica non si modifica niente: il menu offre solo
# FILES_LABEL.
#
# v0.12.0: le icone del pannello si trascinano sulla barra del dock (nella
# posizione indicata dalla linea di inserimento) o su un'altra cartella del
# dock. Il trascinamento usa lo stesso formato interno della barra
# (MIME_NODE) e lo spostamento lo applica il dock a trascinamento concluso.
# Non vale nelle cartelle dinamiche, che restano in sola lettura.
#
# v0.14.0: anteprima di immagini, video e audio (preview.py) sulle icone di
# file del pannello, anche nelle cartelle dinamiche: sosta del mouse, barra
# spaziatrice sull'icona sotto il mouse o voce "Anteprima" del menu destro.

import os

from PySide6.QtCore import QMimeData, QPoint, QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QDrag, QIcon, QPainter
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy,
    QToolButton, QWidget,
)

import config
import dnd
import icons
import preview
from sysapi import WINDOWS, winapi
from editor import PropertiesDialog
from icon_picker import IconPicker
from popup import PopupPanel


# v0.18.0: sottomenu "Ordina" condiviso fra barra del dock e pannelli
SORT_CHOICES = (
    ("Nome (A-Z)", "name|asc"),
    ("Nome (Z-A)", "name|desc"),
    None,
    ("Aggiunte di recente", "added|desc"),
    ("Aggiunte da piu' tempo", "added|asc"),
    None,
    ("Piu' usate", "uses|desc"),
    ("Usate di recente", "recent|desc"),
)


def fill_sort_menu(menu, folder, done):
    """Riempie il sottomenu Ordina per una cartella; done() salva e ridisegna."""
    current = folder.sort or "name|asc"

    def apply(sort):
        folder.sort = sort
        config.sort_folder(folder, sort)
        done()

    def toggle(attr):
        setattr(folder, attr, not getattr(folder, attr))
        if folder.keep_sorted or attr == "folders_first":
            config.sort_folder(folder)
        done()

    for c in SORT_CHOICES:
        if c is None:
            menu.addSeparator()
            continue
        a = menu.addAction(c[0], lambda s=c[1]: apply(s))
        a.setCheckable(True)
        a.setChecked(folder.keep_sorted and current == c[1])
        a.setEnabled(len(folder.items) > 1 or folder.keep_sorted)
    menu.addSeparator()
    ff = menu.addAction("Cartelle prima", lambda: toggle("folders_first"))
    ff.setCheckable(True)
    ff.setChecked(folder.folders_first)
    ks = menu.addAction("Mantieni ordinata", lambda: toggle("keep_sorted"))
    ks.setCheckable(True)
    ks.setChecked(folder.keep_sorted)

MAX_COLS = 6
MAX_ROWS = 4     # oltre si scorre
TILE_W = 96
LIVE_MAX = 400
FILES_LABEL = "Apri in Esplora file" if WINDOWS else "Apri in File"
MIME_NODE = "application/x-dock-node"  # come in dock_window.py: id del nodo trascinato
HOVER_MOVE = 8         # px che il mouse deve fare, dopo un cambio di cartella, per aprirne un'altra
FOCUS_BACK_MS = 150   # attesa del ritorno del focus dopo la chiusura del pannello
SKIP = {"desktop.ini", "thumbs.db", "setup.ini", "tlbdata.xml", "namespace.fld"}


class Tile(QToolButton):
    # Icona del pannello, con il puntino se l'app e' aperta (o, per una
    # sottocartella, se contiene un'app aperta)
    def __init__(self):
        super().__init__()
        self.dot = None   # colore del puntino, None = nessun puntino

    def set_dot(self, color):
        if color != self.dot:
            self.dot = color
            self.update()

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self.dot is None:
            return
        d = max(4.0, self.iconSize().width() / 12)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.dot))
        p.drawEllipse(QPointF(self.width() / 2, self.height() - d / 2 - 1), d / 2, d / 2)


class DragTile(Tile):
    # Icona del pannello: clic per aprire, trascinamento oltre la soglia per spostarla
    def __init__(self, panel, node):
        super().__init__()
        self.panel = panel
        self.node = node
        self.press_pos = None

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.press_pos = ev.position().toPoint()
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self.press_pos is not None and ev.buttons() & Qt.LeftButton and \
                (ev.position().toPoint() - self.press_pos).manhattanLength() >= QApplication.startDragDistance():
            self.press_pos = None
            self.setDown(False)
            self.panel.start_drag(self.node, self)
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        self.press_pos = None
        super().mouseReleaseEvent(ev)


def live_children(node: config.Node) -> list:
    # Nodi temporanei (non salvati) per il contenuto di una cartella dinamica
    base = node.expanded("path")
    try:
        entries = list(os.scandir(base))
    except OSError:
        return []
    dirs, files = [], []
    for e in entries:
        if not WINDOWS and e.name.startswith("."):
            continue
        if e.name.lower() in SKIP or e.name.startswith("~$"):
            continue
        try:
            hidden = bool(e.stat().st_file_attributes & 2)
        except (OSError, AttributeError):
            hidden = False
        if hidden:
            continue
        (dirs if e.is_dir() else files).append(e)
    out = []
    for e in sorted(dirs, key=lambda x: x.name.lower()):
        out.append(config.Node(type="file", name=e.name, path=e.path, live=True))
    for e in sorted(files, key=lambda x: x.name.lower()):
        stem, ext = os.path.splitext(e.name)
        if not WINDOWS and ext.lower() == ".desktop":
            out.append(config.Node(type="app", name=winapi.app_name(e.path), path=e.path))
        elif ext.lower() in (".lnk", ".exe"):
            out.append(config.Node(type="app", name=stem, path=e.path))
        else:
            out.append(config.Node(type="file", name=stem if ext.lower() == ".url" else e.name, path=e.path))
    return out[:LIVE_MAX]


class FolderPanel(PopupPanel):
    def __init__(self, dock, folder: config.Node, anchor, up: bool):
        super().__init__(dock, anchor, up)
        self.root = folder
        self.path = [folder]          # catena di cartelle aperte, dalla radice del pannello
        self.setAcceptDrops(True)
        # v0.14.0: anteprima multimediale
        self.preview = None
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(preview.DELAY_MS)
        self.preview_timer.timeout.connect(self._preview_hovered)
        self.hover_node = None
        self.tile_nodes = {}
        # v0.19.0: "Apri al passaggio del mouse" vale anche per le sottocartelle
        # e per il percorso in alto (per tornare indietro)
        self.hover_acts = {}          # widget -> azione dopo la sosta del mouse
        self.hover_widget = None
        self.hover_from = QCursor.pos()
        self.hover_timer = QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self._hover_fire)

        self.header = QHBoxLayout()
        self.header.setSpacing(2)
        self.body.addLayout(self.header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.body.addWidget(self.scroll)
        self.render()

    @property
    def current(self) -> config.Node:
        return self.path[-1]

    # ---- costruzione ----

    def render(self):
        col = self.text_color()
        self.tile_nodes = {}
        self.hover_acts = {}
        self._hover_stop()
        self.hover_from = QCursor.pos()
        self.hover_node = None
        self.preview_timer.stop()
        self.hide_preview()
        # Percorso
        while self.header.count():
            w = self.header.takeAt(0).widget()
            if w:
                w.deleteLater()
        if len(self.path) > 1:
            back = self._flat_button("\u2039", lambda: self.go_up(), col, bold=True)
            back.setToolTip("Cartella superiore (Backspace)")
            self.header.addWidget(back)
            self._hover_on(back, self.go_up)
        for i, f in enumerate(self.path):
            if i:
                sep = QLabel("\u203a")
                sep.setStyleSheet(f"color: {col}; padding: 0 2px;")
                self.header.addWidget(sep)
            last = i == len(self.path) - 1
            b = self._flat_button(f.name or "Cartella", lambda _=False, k=i: self.go_to(k), col, bold=last)
            self.header.addWidget(b)
            if not last:
                self._hover_on(b, lambda k=i: self.go_to(k))
        self.header.addStretch()

        # Griglia
        grid_host = QWidget()
        grid_host.setStyleSheet("background: transparent;")
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        cur = self.current
        items = live_children(cur) if cur.is_live else [n for n in cur.items if n.type != "separator"]
        size = int(self.dock.st.get("icon_size", 48))
        if not items:
            msg = "Cartella vuota" if cur.is_live else "Cartella vuota\ntasto destro o trascina qui per aggiungere"
            empty = QLabel(msg)
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(f"color: {col}; padding: 18px;")
            grid.addWidget(empty, 0, 0)
        cols = max(1, min(MAX_COLS, len(items)))
        for i, n in enumerate(items):
            grid.addWidget(self._tile(n, size, col), i // cols, i % cols)
        self.scroll.setWidget(grid_host)
        rows = max(1, (len(items) + cols - 1) // cols)
        tile_h = size + 44
        w = cols * (TILE_W + 6) + 8
        h = min(rows, MAX_ROWS) * (tile_h + 6) + 4
        if not items:
            # Fix: la cartella vuota usava la larghezza di una sola icona e il
            # messaggio veniva tagliato; ora la finestra si adatta al testo
            hint = empty.sizeHint()
            w, h = max(w, hint.width() + 8), max(h, hint.height() + 4)
        self.scroll.setFixedSize(w, h)
        self.place()

    def _flat_button(self, text, slot, col, bold=False) -> QPushButton:
        b = QPushButton(text)
        b.setFlat(True)
        b.setCursor(Qt.PointingHandCursor)
        weight = "bold" if bold else "normal"
        b.setStyleSheet(
            f"QPushButton {{ color: {col}; font-weight: {weight}; border: none; padding: 2px 6px; border-radius: 6px; }}"
            "QPushButton:hover { background: rgba(255,255,255,40); }")
        b.clicked.connect(slot)
        return b

    def _tile(self, node, size, col) -> QToolButton:
        t = Tile() if self.current.is_live else DragTile(self, node)
        t.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        t.setIcon(QIcon(self.dock.node_pixmap(node)))
        t.setIconSize(QSize(size, size))
        name = node.name or node.path or node.url
        t.setText(self._elide(name))
        # v0.12.3: tooltip solo se il nome e' troncato
        if self._elide(name) != name:
            t.setToolTip(name)
        t.setFixedWidth(TILE_W)
        t.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        t.setAutoRaise(True)
        t.setCursor(Qt.PointingHandCursor)
        t.setStyleSheet(
            f"QToolButton {{ color: {col}; border: none; border-radius: 8px; padding: 6px 2px; }}"
            "QToolButton:hover { background: rgba(255,255,255,45); }")
        t.set_dot(self._dot(node))
        t.clicked.connect(lambda _=False, n=node: self.activate(n))
        self.tile_nodes[t] = node
        t.installEventFilter(self)
        if node.is_folder or node.is_live:
            self._hover_on(t, lambda n=node: self.activate(n))
        t.setContextMenuPolicy(Qt.CustomContextMenu)
        t.customContextMenuRequested.connect(lambda pos, n=node, w=t: self.item_menu(n, w.mapToGlobal(pos)))
        return t

    def _dot(self, node):
        shown = self.dock.st.get("show_running", True) and self.dock.is_running(node)
        return self.text_color() if shown else None

    def sync_running(self):
        for t, n in self.tile_nodes.items():
            t.set_dot(self._dot(n))

    def _elide(self, text: str) -> str:
        fm = self.fontMetrics()
        return fm.elidedText(text, Qt.ElideRight, TILE_W - 8)

    # ---- navigazione ----

    def activate(self, node, new: bool = False, admin: bool = False):
        if node.type == "folder" or node.is_live:
            self.path.append(node)
            self.render()
            return
        self.close()
        # v0.17.5: Maiusc+clic (o clic centrale, vedi eventFilter) = nuova istanza
        mods = QApplication.keyboardModifiers()
        new = new or bool(mods & Qt.ShiftModifier)
        # v0.18.0: Ctrl+Maiusc+clic = come amministratore
        admin = admin or (bool(mods & Qt.ShiftModifier) and bool(mods & Qt.ControlModifier))
        dock = self.dock
        if dock.running.get(node.id) and not new and not admin:
            # v0.19.0: il pannello ha preso il focus; aspetto che torni alla finestra di
            # prima, altrimenti l'app gia' davanti non si riduce a icona
            QTimer.singleShot(FOCUS_BACK_MS, dock, lambda: dock.launch(node))
            return
        dock.launch(node, new=new, admin=admin)

    def go_up(self):
        if len(self.path) > 1:
            self.path.pop()
            self.render()

    def go_to(self, index: int):
        if index < len(self.path) - 1:
            del self.path[index + 1:]
            self.render()

    # ---- v0.19.0: sottocartelle al passaggio del mouse ----

    def _hover_on(self, w, action):
        self.hover_acts[w] = action
        w.setMouseTracking(True)
        w.installEventFilter(self)

    def _hover_stop(self):
        self.hover_timer.stop()
        self.hover_widget = None

    def _hover_event(self, w, ev):
        t = ev.type()
        if t in (ev.Type.Leave, ev.Type.MouseButtonPress):
            if w is self.hover_widget:
                self._hover_stop()
            if t == ev.Type.MouseButtonPress:
                self.hover_from = QCursor.pos()   # dopo un clic il mouse deve muoversi di nuovo
        elif t in (ev.Type.Enter, ev.Type.MouseMove) and w is not self.hover_widget:
            # Dopo un cambio di cartella le icone nuove nascono sotto il mouse fermo:
            # senza un movimento vero si scenderebbe da soli di livello in livello
            if not self.dock.st.get("hover_open", False) or QApplication.mouseButtons() != Qt.NoButton:
                return
            if (QCursor.pos() - self.hover_from).manhattanLength() < HOVER_MOVE:
                return
            self.hover_widget = w
            self.hover_timer.start(max(50, int(self.dock.st.get("hover_open_delay", 400))))

    def _hover_fire(self):
        w = self.hover_widget
        self.hover_widget = None
        action = self.hover_acts.get(w)
        # Niente con menu, dialoghi o trascinamenti in corso
        if action is None or self.busy or not self.isVisible() or not w.underMouse() \
                or QApplication.mouseButtons() != Qt.NoButton or QApplication.activePopupWidget() is not None:
            return
        action()

    # ---- v0.14.0: anteprima multimediale ----

    def _media_path(self, node):
        if node is None or node.type not in ("file", "app") or node.is_live:
            return None
        path = node.expanded("path")
        return path if preview.kind_of(path) else None

    def eventFilter(self, obj, ev):
        if obj in self.hover_acts:
            self._hover_event(obj, ev)
        node = self.tile_nodes.get(obj)
        if node is not None:
            t = ev.type()
            if t == ev.Type.Enter:
                if self._media_path(node):
                    if not (self.preview is not None and self.preview.isVisible() and self.preview.key is node):
                        self.hide_preview()
                        self.hover_node = node
                        self.preview_timer.start()
                else:
                    self.hover_node = None
                    self.preview_timer.stop()
                    self.hide_preview()
            elif t in (ev.Type.Leave, ev.Type.MouseButtonPress):
                self.hover_node = None
                self.preview_timer.stop()
                self.hide_preview()
            if t == ev.Type.MouseButtonRelease and ev.button() == Qt.MiddleButton and node.type == "app":
                self.activate(node, new=True)
                return True
        return super().eventFilter(obj, ev)

    def _preview_hovered(self):
        if self.hover_node is not None and self.isVisible():
            self.show_preview(self.hover_node)

    def show_preview(self, node):
        path = self._media_path(node)
        if not path:
            return
        if self.preview is None:
            self.preview = preview.MediaPreview(self.dark())
        self.preview.show_file(path, self, key=node)

    def hide_preview(self):
        if self.preview is not None:
            self.preview.dismiss()

    def closeEvent(self, ev):
        self._hover_stop()
        self.preview_timer.stop()
        if self.preview is not None:
            self.preview.close()
            self.preview.deleteLater()
            self.preview = None
        super().closeEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Space:
            # v0.14.0: anteprima dell'icona sotto il mouse
            if self.preview is not None and self.preview.isVisible():
                self.hide_preview()
            else:
                w = QApplication.widgetAt(QCursor.pos())
                node = self.tile_nodes.get(w) or self.hover_node
                if node is not None:
                    self.show_preview(node)
            return
        if ev.key() in (Qt.Key_Escape, Qt.Key_Backspace) and len(self.path) > 1:
            self.go_up()
        else:
            super().keyPressEvent(ev)

    # ---- menu ----

    def item_menu(self, node, gpos):
        menu = QMenu(self)
        if self._media_path(node):
            menu.addAction("Anteprima", lambda: self.show_preview(node))
            menu.addSeparator()
        if self.current.is_live:
            # Elemento di una cartella dinamica: niente modifiche
            folder = node.expanded("path") if node.is_live else os.path.dirname(node.expanded("path"))
            menu.addAction(FILES_LABEL, lambda: winapi.shell_open(folder))
            self.hold()
            menu.exec(gpos)
            self.release()
            return
        if node.type == "app":
            # v0.17.5: istanza nuova anche se l'app e' gia' aperta
            menu.addAction("Nuova finestra", lambda: self.activate(node, new=True))
            # v0.18.0: avvio elevato (richiesta UAC)
            if winapi.CAN_ELEVATE:
                menu.addAction("Esegui come amministratore", lambda: self.activate(node, admin=True))
            menu.addSeparator()
        menu.addAction("Cambia icona...", lambda: self._dialog(lambda: self._change_icon(node)))
        reset = menu.addAction("Icona predefinita", lambda: self._reset_icon(node))
        reset.setEnabled(bool(node.icon))
        menu.addAction("Proprieta'...", lambda: self._dialog(lambda: PropertiesDialog(node, self).exec() and self._changed()))
        if node.is_folder and not node.is_live:
            # Sottocartella: v0.18.0 menu Ordina (nome, data, uso)
            fill_sort_menu(menu.addMenu("Ordina"), node, self._changed)
        menu.addSeparator()
        parent_id = self.path[-2].id if len(self.path) > 1 else None
        up_label = f"Sposta in \"{self.path[-2].name}\"" if parent_id else "Sposta nel dock"
        menu.addAction(up_label, lambda: self._move_up(node, parent_id))
        menu.addAction("Rimuovi", lambda: self._remove(node))
        self.hold()
        menu.exec(gpos)
        self.release()

    def contextMenuEvent(self, ev):
        menu = QMenu(self)
        if self.current.is_live:
            menu.addAction(FILES_LABEL, lambda: winapi.shell_open(self.current.expanded("path")))
            self.hold()
            menu.exec(ev.globalPos())
            self.release()
            return
        add = menu.addMenu(f"Aggiungi in \"{self.current.name}\"")
        add.addAction("Applicazione...", lambda: self._add("app"))
        add.addAction("File o cartella...", lambda: self._add("file"))
        add.addAction("Indirizzo web...", lambda: self._add("url"))
        add.addAction("Sottocartella...", lambda: self._add("folder"))
        # v0.18.0: ordina le icone della cartella aperta (nome, data, uso)
        fill_sort_menu(menu.addMenu("Ordina"), self.current, self._changed)
        self.hold()
        menu.exec(ev.globalPos())
        self.release()

    # ---- modifiche ----

    def _dialog(self, fn):
        self.hold()
        try:
            fn()
        finally:
            self.release()

    def _sort(self, folder):
        if not folder.items:
            return
        config.sort_folder(folder, "name|asc")
        self._changed()

    def _changed(self):
        self.dock.commit()
        self._rebind()
        self.render()

    def _rebind(self):
        # Dopo una ricarica i nodi sono gli stessi oggetti; se la cartella e' sparita chiudo
        if self.dock.cfg.find(self.root.id) is None:
            self.close()

    def _change_icon(self, node):
        dlg = IconPicker(node, self)
        if dlg.exec() and dlg.result_icon:
            node.icon, node.icon_index = dlg.result_icon
            self._changed()

    def _reset_icon(self, node):
        node.icon, node.icon_index = "", 0
        self._changed()

    def _add(self, kind):
        node = config.Node(type=kind)
        ok = []
        self._dialog(lambda: ok.append(PropertiesDialog(node, self, new=True).exec()))
        if ok and ok[0]:
            self.dock.cfg.add(node, self.current.id)
            self._changed()

    def _move_up(self, node, parent_id):
        try:
            self.dock.cfg.move(node.id, parent_id)
        except config.ConfigError as e:
            QMessageBox.warning(self, "Spostamento non riuscito", str(e))
            return
        self._changed()

    def _remove(self, node):
        if node.is_folder and node.items:
            self.hold()
            ans = QMessageBox.question(self, "Rimuovi", f"Rimuovere \"{node.name}\" e i suoi {len(node.items)} elementi?")
            self.release()
            if ans != QMessageBox.StandardButton.Yes:
                return
        self.dock.cfg.remove(node.id)
        self._changed()

    # ---- v0.12.0: trascinamento dal pannello verso il dock ----

    def start_drag(self, node, tile):
        mime = QMimeData()
        mime.setData(MIME_NODE, node.id.encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        s = self.dock.isize()
        drag.setPixmap(tile.icon().pixmap(s, s))
        drag.setHotSpot(QPoint(s // 2, s // 2))
        self.hold()
        try:
            drag.exec(Qt.MoveAction)
        finally:
            self.release()
        if self.dock.pending_move or self.dock.pending_merge:  # v0.16.0: anche icona su icona
            self.dock.apply_pending_move()
            QTimer.singleShot(0, self._after_move)

    def _after_move(self):
        self._rebind()
        if self.isVisible():
            self.render()

    # ---- trascinamento verso il pannello ----

    def dragEnterEvent(self, ev):
        if self.current.is_live:
            return
        if ev.mimeData().hasUrls() or ev.mimeData().hasText():
            # v0.17.2: mai come spostamento (Explorer cestinerebbe l'originale)
            # v0.18.2: salvo Maiusc+trascina di collegamenti, spostati dal dock
            dnd.accept_external(ev, allow_move=True)

    def dragMoveEvent(self, ev):
        if not self.current.is_live and (ev.mimeData().hasUrls() or ev.mimeData().hasText()):
            dnd.accept_external(ev, allow_move=True)

    def dropEvent(self, ev):
        if self.current.is_live:
            return
        folder = self.current

        def add(nodes):
            for n in nodes:
                self.dock.cfg.add(n, folder.id)
            self.dock.sort_after_drop(folder)   # v0.18.2: ordine per nome dopo il drop
            self._changed()

        # v0.18.2: copia o spostamento dei collegamenti come sulla barra
        self.hold()
        try:
            self.dock.external_drop(ev, add, ev.position().toPoint())
        finally:
            QTimer.singleShot(400, self.release)
