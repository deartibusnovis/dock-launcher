#!/usr/bin/env python
# File: list_panel.py
#
# Passo 10: pannello a elenco comune per i plugin "di sistema" (Programmi
# installati, Avvio automatico). E' un PopupPanel con:
#   titolo + contatore, campo di ricerca, tabella (QTreeWidget) con colonne,
#   riga di pulsanti in fondo, menu del tasto destro sulle righe.
#
# Le sottoclassi definiscono:
#   COLUMNS                 intestazioni delle colonne
#   WIDTHS                  larghezze iniziali delle colonne (px)
#   load() -> list[dict]    righe; ogni dict ha "cols" (testi), opzionali
#                           "icon" (QIcon), "tip", "check" (True/False/None)
#                           e "enabled" per la casella
#   row_menu(menu, row)     voci del tasto destro per la riga
#   on_check(row, state)    casella cambiata; ritorna False per annullare
#   buttons()               [(etichetta, funzione)] per la riga in fondo
# Le icone si caricano dopo, a blocchi, con icon_for(row) -> QIcon, cosi' il
# pannello si apre subito anche con centinaia di righe.

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPushButton, QTreeWidget, QTreeWidgetItem,
)

from popup import PopupPanel

ICON_BATCH = 25


class SortItem(QTreeWidgetItem):
    # Ordina per il valore in UserRole+1 se c'e' (es. dimensione in byte), poi per testo
    def __lt__(self, other):
        col = self.treeWidget().sortColumn() if self.treeWidget() else 0
        a, b = self.data(col, Qt.UserRole + 1), other.data(col, Qt.UserRole + 1)
        if a is not None and b is not None:
            return a < b
        return self.text(col).lower() < other.text(col).lower()


class ListPanel(PopupPanel):
    COLUMNS = ["Nome"]
    WIDTHS = [300]
    TITLE = ""
    WIDTH = 760
    HEIGHT = 520

    def __init__(self, plugin, anchor, up):
        super().__init__(plugin.dock, anchor, up)
        self.plugin = plugin
        col = self.text_color()
        self.col = col
        self.title = QLabel()
        self.title.setStyleSheet(f"color: {col};")
        self.body.addWidget(self.title)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cerca...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.body.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(self.COLUMNS)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSortingEnabled(True)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemChanged.connect(self._changed)
        hover = "rgba(255,255,255,45)" if self.dark() else "rgba(0,0,0,30)"
        head = "rgba(255,255,255,25)" if self.dark() else "rgba(0,0,0,18)"
        self.tree.setStyleSheet(
            f"QTreeWidget {{ background: transparent; border: none; color: {col}; }}"
            f"QTreeWidget::item {{ height: 26px; }}"
            f"QTreeWidget::item:hover, QTreeWidget::item:selected {{ background: {hover}; color: {col}; }}"
            f"QHeaderView {{ background: transparent; }}"
            f"QHeaderView::section {{ background: {head}; color: {col}; border: none; padding: 4px; }}")
        hdr = self.tree.header()
        hdr.setStretchLastSection(True)
        for i, w in enumerate(self.WIDTHS):
            self.tree.setColumnWidth(i, w)
            hdr.setSectionResizeMode(i, QHeaderView.Interactive)
        self.body.addWidget(self.tree, 1)
        bar = QHBoxLayout()
        self.status = QLabel()
        self.status.setStyleSheet(f"color: {col};")
        bar.addWidget(self.status, 1)
        for label, fn in self.buttons():
            b = QPushButton(label)
            b.clicked.connect(fn)
            bar.addWidget(b)
        self.body.addLayout(bar)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self._pending = []
        self._rows = []
        self._icon_timer = QTimer(self)
        self._icon_timer.setInterval(0)
        self._icon_timer.timeout.connect(self._load_icons)
        self._loading = False
        self.reload()
        self.search.setFocus()

    # ---- da ridefinire ----

    def load(self) -> list:
        return []

    def icon_for(self, row):
        return None

    def row_menu(self, menu: QMenu, row: dict):
        pass

    def on_check(self, row: dict, state: bool) -> bool:
        return True

    def buttons(self) -> list:
        return [("Aggiorna", self.reload)]

    # ---- meccanica ----

    def reload(self):
        self._loading = True
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        self._pending = []
        rows = self.load()
        # Le righe restano in Python: nel QTreeWidgetItem solo l'indice (i dict
        # possono contenere valori non convertibili in QVariant, es. HKEY)
        self._rows = rows
        for idx, r in enumerate(rows):
            it = SortItem([str(c) for c in r["cols"]])
            it.setData(0, Qt.UserRole, idx)
            if r.get("tip"):
                for i in range(len(self.COLUMNS)):
                    it.setToolTip(i, r["tip"])
            if r.get("check") is not None:
                flags = it.flags() | Qt.ItemIsUserCheckable
                if r.get("enabled", True) is False:
                    flags &= ~Qt.ItemIsEnabled
                it.setFlags(flags)
                it.setCheckState(0, Qt.Checked if r["check"] else Qt.Unchecked)
            if "sort" in r:
                for i, v in r["sort"].items():
                    it.setData(i, Qt.UserRole + 1, v)
            self.tree.addTopLevelItem(it)
            self._pending.append(it)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.AscendingOrder)
        self._loading = False
        self.title.setText(f"<b>{self.TITLE}</b>  ({len(rows)})")
        self._filter()
        self._icon_timer.start()

    def row_of(self, it) -> dict:
        return self._rows[it.data(0, Qt.UserRole)]

    def _load_icons(self):
        batch, self._pending = self._pending[:ICON_BATCH], self._pending[ICON_BATCH:]
        for it in batch:
            try:
                ic = self.icon_for(self.row_of(it))
            except RuntimeError:
                ic = None
            if ic is not None and not ic.isNull():
                it.setIcon(0, ic)
        if not self._pending:
            self._icon_timer.stop()

    def _filter(self):
        q = self.search.text().strip().lower()
        shown = 0
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            r = self.row_of(it)
            hit = not q or any(q in str(c).lower() for c in r["cols"])
            it.setHidden(not hit)
            shown += hit
        self.status.setText(f"{shown} di {self.tree.topLevelItemCount()}" if q else "")

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if it is None:
            return
        menu = QMenu(self)
        self.row_menu(menu, self.row_of(it))
        if menu.isEmpty():
            return
        self.hold()
        menu.exec(self.tree.viewport().mapToGlobal(pos))
        self.release()

    def _changed(self, it, column):
        if self._loading or column != 0:
            return
        r = self.row_of(it)
        if r.get("check") is None:
            return
        state = it.checkState(0) == Qt.Checked
        if state == r["check"]:
            return
        self.hold()
        ok = self.on_check(r, state)
        self.release()
        self._loading = True
        if ok:
            r["check"] = state
        else:
            it.setCheckState(0, Qt.Checked if r["check"] else Qt.Unchecked)
        self._loading = False
