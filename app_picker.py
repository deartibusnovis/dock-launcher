#!/usr/bin/env python
# File: app_picker.py
#
# v0.19.0, solo Linux: scelta di un programma installato (menu Aggiungi >
# Applicazione, pannello Avvio automatico). Le app stanno in piu' cartelle
# (sistema, utente, Flatpak) con nomi di file poco leggibili: qui si vedono in
# un elenco unico, con icona, nome e ricerca. "Altro file..." apre la finestra
# dei file per i programmi fuori dall'elenco.

import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QStyle,
    QVBoxLayout,
)

from sysapi import winapi


class AppPicker(QDialog):
    def __init__(self, title: str, current: str = "", parent=None):
        super().__init__(parent)
        self.path = ""
        self.setWindowTitle(title)
        self.resize(460, 560)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cerca...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._choose)
        self.list = QListWidget()
        self.list.setIconSize(QSize(32, 32))
        self.list.itemActivated.connect(lambda _: self._choose())
        self.list.currentItemChanged.connect(lambda *_: self._sync())
        self.empty = QLabel("Nessun programma trovato. Con \"Altro file...\" lo scegli a mano.")
        self.empty.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = buttons.button(QDialogButtonBox.Ok)
        self.ok.setText("Scegli")
        buttons.button(QDialogButtonBox.Cancel).setText("Annulla")
        other = buttons.addButton("Altro file...", QDialogButtonBox.ActionRole)
        # Invio nella ricerca sceglie il programma, non il pulsante predefinito
        for b in buttons.buttons():
            b.setAutoDefault(False)
        other.clicked.connect(self._other)
        buttons.accepted.connect(self._choose)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        for w in (self.search, self.list, self.empty, buttons):
            lay.addWidget(w)

        generic = self.style().standardIcon(QStyle.SP_FileIcon)
        for p in sorted(winapi.installed_programs(), key=lambda p: p["name"].lower()):
            icon = winapi.app_icon(p["path"])
            it = QListWidgetItem(generic if icon.isNull() else icon, p["name"])
            it.setData(Qt.UserRole, p["path"])
            # La ricerca guarda anche il nome del file (es. org.gnome.Nautilus)
            it.setData(Qt.UserRole + 1, f"{p['name']} {os.path.basename(p['path'])}".lower())
            it.setToolTip(p["path"] + ("\nFlatpak" if p["flatpak"] else ""))
            self.list.addItem(it)
            if p["path"] == current:
                self.list.setCurrentItem(it)
        self._filter()

    def _filter(self):
        words = self.search.text().lower().split()
        first = None
        for i in range(self.list.count()):
            it = self.list.item(i)
            hidden = not all(w in it.data(Qt.UserRole + 1) for w in words)
            it.setHidden(hidden)
            if not hidden and first is None:
                first = it
        cur = self.list.currentItem()
        if words and first is not None and (cur is None or cur.isHidden()):
            self.list.setCurrentItem(first)
        self.empty.setVisible(first is None)
        self._sync()

    def _selected(self):
        it = self.list.currentItem()
        return it if it is not None and not it.isHidden() else None

    def _sync(self):
        self.ok.setEnabled(self._selected() is not None)

    def _choose(self):
        it = self._selected()
        if it is not None:
            self.path = it.data(Qt.UserRole)
            self.accept()

    def _other(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.windowTitle(), winapi.APPS_DIR, "Applicazioni (*.desktop);;Tutti i file (*)",
            options=QFileDialog.Option.DontResolveSymlinks)
        if path:
            self.path = os.path.normpath(path)
            self.accept()


def pick_app(parent, title: str, current: str = "") -> str:
    """Percorso del programma scelto, stringa vuota se l'utente annulla."""
    dlg = AppPicker(title, current, parent)
    return dlg.path if dlg.exec() else ""
