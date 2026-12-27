#!/usr/bin/env python
# File: icon_picker.py
#
# Dialogo "Cambia icona": sceglie la sorgente dell'icona di un elemento del dock.
#
#   Scheda "Da file":              immagine .ico/.png/.svg/.jpg con anteprima
#   Scheda "Da eseguibile o DLL":  griglia di tutte le icone contenute in un
#                                  .exe/.dll/.icl (shell32.dll, imageres.dll e
#                                  l'eseguibile dell'elemento sono gia' in elenco)
#   Scheda "Tema" (passo 8):       icone SVG del tema installato (WhiteSur), con
#                                  ricerca per nome; il risultato e' il file SVG
#                                  Passo 8b: menu per scegliere il tema (WhiteSur,
#                                  Fluent3D con le emoji 3D di Microsoft)
#
# Risultato in self.result_icon = (percorso, indice). Il percorso resta come
# scritto (anche con %SystemRoot%), l'espansione avviene al momento dell'uso.

import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
    QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QPushButton,
    QTabWidget, QVBoxLayout, QWidget,
)

import icons
import themes
from sysapi import WINDOWS, winapi
from config import Node

GRID_ICON = 48
MAX_ICONS = 2000

LIBRARIES = [
    r"%SystemRoot%\System32\imageres.dll",
    r"%SystemRoot%\System32\shell32.dll",
    r"%SystemRoot%\System32\ddores.dll",
    r"%SystemRoot%\System32\moricons.dll",
    r"%SystemRoot%\System32\pifmgr.dll",
]


class IconPicker(QDialog):
    def __init__(self, node: Node, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Cambia icona: {node.name}")
        self.resize(640, 520)
        self.result_icon = None
        self.node = node

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_file_tab(), "Da file")
        self.tabs.addTab(self._build_res_tab(), "Da eseguibile o DLL")
        self.tabs.setTabVisible(1, WINDOWS)
        self.tabs.addTab(self._build_theme_tab(), "Tema")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addWidget(self.tabs)
        lay.addWidget(buttons)

        # Apre sulla scheda coerente con l'icona attuale
        cur = node.icon
        if cur and os.path.splitext(cur)[1].lower() in icons.RESOURCE_EXT:
            self.tabs.setCurrentIndex(1)
            self._set_library(cur, node.icon_index)
        elif cur:
            self.file_edit.setText(cur)
            self._preview_file()
        elif WINDOWS:
            self._load_library(self.lib_combo.currentText())

    # ---- scheda immagine ----

    def _build_file_tab(self) -> QWidget:
        w = QWidget()
        self.file_edit = QLineEdit()
        self.file_edit.editingFinished.connect(self._preview_file)
        browse = QPushButton("Sfoglia...")
        browse.clicked.connect(self._browse_file)
        row = QHBoxLayout()
        row.addWidget(self.file_edit)
        row.addWidget(browse)
        self.file_preview = QLabel()
        self.file_preview.setFixedSize(128, 128)
        self.file_preview.setAlignment(Qt.AlignCenter)
        lay = QVBoxLayout(w)
        lay.addLayout(row)
        lay.addWidget(self.file_preview, 0, Qt.AlignHCenter)
        lay.addStretch()
        return w

    def _browse_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Scegli un'immagine", os.path.expanduser("~"),
            "Immagini (*.ico *.png *.svg *.jpg *.jpeg);;Tutti i file (*)",
        )
        if path:
            self.file_edit.setText(os.path.normpath(path))
            self._preview_file()

    def _preview_file(self):
        path = os.path.expandvars(self.file_edit.text().strip())
        pm = QPixmap()
        if os.path.isfile(path):
            pm = QIcon(path).pixmap(128)
        self.file_preview.setPixmap(pm)
        self.file_preview.setText("" if not pm.isNull() else "nessuna anteprima")

    # ---- scheda risorse ----

    def _build_res_tab(self) -> QWidget:
        w = QWidget()
        self.lib_combo = QComboBox()
        self.lib_combo.setEditable(True)
        own = self.node.path if os.path.splitext(self.node.path)[1].lower() in icons.RESOURCE_EXT else ""
        for p in ([own] if own else []) + LIBRARIES:
            self.lib_combo.addItem(p)
        self.lib_combo.activated.connect(lambda _: self._load_library(self.lib_combo.currentText()))
        self.lib_combo.lineEdit().editingFinished.connect(lambda: self._load_library(self.lib_combo.currentText()))
        browse = QPushButton("Sfoglia...")
        browse.clicked.connect(self._browse_lib)
        row = QHBoxLayout()
        row.addWidget(self.lib_combo, 1)
        row.addWidget(browse)
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setIconSize(QSize(GRID_ICON, GRID_ICON))
        self.grid.setGridSize(QSize(GRID_ICON + 20, GRID_ICON + 24))
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.itemDoubleClicked.connect(lambda _: self.accept())
        self.status = QLabel()
        lay = QVBoxLayout(w)
        lay.addLayout(row)
        lay.addWidget(self.grid, 1)
        lay.addWidget(self.status)
        self._loaded = None
        return w

    def _browse_lib(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Scegli un eseguibile o una libreria", os.path.expandvars(r"%SystemRoot%\System32"),
            "Eseguibili e librerie (*.exe *.dll *.icl *.cpl *.scr);;Tutti i file (*)",
        )
        if path:
            self._set_library(os.path.normpath(path), 0)

    def _set_library(self, path: str, index: int):
        if self.lib_combo.findText(path) < 0:
            self.lib_combo.insertItem(0, path)
        self.lib_combo.setCurrentText(path)
        self._load_library(path, index)

    def _load_library(self, path: str, select: int = 0):
        path = path.strip()
        if path == self._loaded:
            return
        self._loaded = path
        self.grid.clear()
        n = min(winapi.icon_count(path), MAX_ICONS)
        if n == 0:
            self.status.setText("Nessuna icona trovata in questo file")
            return
        self.status.setText(f"Caricamento di {n} icone...")
        for i in range(n):
            pm = icons.resource_pixmap(path, i, GRID_ICON)
            item = QListWidgetItem(QIcon(pm), str(i))
            item.setData(Qt.UserRole, i)
            self.grid.addItem(item)
            if i % 40 == 0:
                QApplication.processEvents()
        self.status.setText(f"{n} icone in {os.path.basename(os.path.expandvars(path))}")
        if 0 <= select < self.grid.count():
            self.grid.setCurrentRow(select)
            self.grid.scrollToItem(self.grid.currentItem())

    # ---- scheda tema ----

    def _build_theme_tab(self) -> QWidget:
        w = QWidget()
        self.theme_search = QLineEdit()
        self.theme_search.setPlaceholderText("Cerca per nome (es. terminal, chrome, folder)")
        self.theme_search.textChanged.connect(lambda _: self._fill_theme())
        self.theme_combo = QComboBox()
        for t in themes.available():
            self.theme_combo.addItem(t)
        cur = themes.current()
        if cur and self.theme_combo.findText(cur) >= 0:
            self.theme_combo.setCurrentText(cur)
        self.theme_combo.currentIndexChanged.connect(lambda _: self._fill_theme())
        top = QHBoxLayout()
        top.addWidget(self.theme_combo)
        top.addWidget(self.theme_search, 1)
        self.theme_grid = QListWidget()
        self.theme_grid.setViewMode(QListView.IconMode)
        self.theme_grid.setIconSize(QSize(GRID_ICON, GRID_ICON))
        self.theme_grid.setGridSize(QSize(GRID_ICON + 44, GRID_ICON + 30))
        self.theme_grid.setResizeMode(QListView.Adjust)
        self.theme_grid.setMovement(QListView.Static)
        self.theme_grid.setWordWrap(True)
        self.theme_grid.itemDoubleClicked.connect(lambda _: self.accept())
        self.theme_status = QLabel()
        lay = QVBoxLayout(w)
        lay.addLayout(top)
        lay.addWidget(self.theme_grid, 1)
        lay.addWidget(self.theme_status)
        self.tabs.currentChanged.connect(lambda i: self._fill_theme() if i == 2 and not self.theme_grid.count() else None)
        return w

    def _fill_theme(self):
        self.theme_grid.clear()
        if not themes.available():
            self.theme_status.setText("Nessun tema installato (themes.py install)")
            return
        found = themes.search(self.theme_search.text(), limit=300, theme=self.theme_combo.currentText() or None)
        for i, (name, path) in enumerate(found):
            item = QListWidgetItem(QIcon(path), name)
            item.setData(Qt.UserRole, path)
            item.setToolTip(name)
            self.theme_grid.addItem(item)
            if i % 40 == 0:
                QApplication.processEvents()
        more = " (prime 300: affina la ricerca)" if len(found) >= 300 else ""
        self.theme_status.setText(f"{len(found)} icone{more}")

    # ---- esito ----

    def accept(self):
        if self.tabs.currentIndex() == 0:
            path = self.file_edit.text().strip()
            if not path or not os.path.isfile(os.path.expandvars(path)):
                self.file_preview.setText("file non valido")
                return
            self.result_icon = (path, 0)
        elif self.tabs.currentIndex() == 2:
            item = self.theme_grid.currentItem()
            if item is None:
                self.theme_status.setText("Seleziona un'icona")
                return
            self.result_icon = (item.data(Qt.UserRole), 0)
        else:
            item = self.grid.currentItem()
            if item is None:
                self.status.setText("Seleziona un'icona")
                return
            self.result_icon = (self.lib_combo.currentText().strip(), int(item.data(Qt.UserRole)))
        super().accept()
