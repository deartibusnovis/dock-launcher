#!/usr/bin/env python
# File: editor.py
#
# Dialogo "Proprieta'" di un elemento del dock, usato sia per modificare un
# elemento esistente sia per crearne uno nuovo (menu Aggiungi).
#
# Campi mostrati in base al tipo:
#   app    : nome, percorso (.exe/.lnk/.bat/...), argomenti, cartella di lavoro
#   file   : nome, percorso (file o cartella); per le cartelle la casella
#            "Cartella dinamica" (passo 9) mostra il contenuto nel pannello
#   url    : nome, indirizzo (https:// aggiunto se manca lo schema)
#   folder : nome
# Per tutti: anteprima dell'icona, "Cambia icona..." e "Icona predefinita".
#
# Il nodo viene modificato solo se l'utente conferma con OK.

import dataclasses
import os
from urllib.parse import urlparse

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

import icons
from config import Node
from icon_picker import IconPicker
from sysapi import WINDOWS, winapi

TYPE_LABEL = {"app": "Applicazione", "file": "File o cartella", "url": "Indirizzo web", "folder": "Cartella del dock"}


class PropertiesDialog(QDialog):
    def __init__(self, node: Node, parent=None, new: bool = False):
        super().__init__(parent)
        self.node = node
        self.new = new
        self.live_path = ""   # percorso per cui "Cartella dinamica" e' gia' stata proposta
        self.icon = node.icon
        self.icon_index = node.icon_index
        verb = "Nuovo elemento" if new else "Proprieta'"
        self.setWindowTitle(f"{verb}: {TYPE_LABEL.get(node.type, node.type)}")
        self.setMinimumWidth(520)

        form = QFormLayout()
        self.name = QLineEdit(node.name)
        form.addRow("Nome", self.name)
        self.path = self.args = self.cwd = self.url = None
        self.live = self.new_window = self.run_as_admin = None

        if node.type == "app":
            self.path = QLineEdit(node.path)
            form.addRow("Percorso", self._with_buttons(self.path, [("Sfoglia...", self._browse_app)]))
            self.args = QLineEdit(node.args)
            form.addRow("Argomenti", self.args)
            self.cwd = QLineEdit(node.cwd)
            form.addRow("Cartella di lavoro", self._with_buttons(self.cwd, [("Sfoglia...", self._browse_cwd)]))
            # v0.17.5: per terminali e simili, il clic non riporta la finestra gia' aperta
            self.new_window = QCheckBox("Apri sempre una nuova finestra (anche se l'app e' gia' aperta)")
            self.new_window.setChecked(node.new_window)
            form.addRow("", self.new_window)
            # v0.18.0: avvio elevato a ogni clic (Windows mostra sempre la richiesta UAC)
            if winapi.CAN_ELEVATE:
                self.run_as_admin = QCheckBox("Avvia sempre come amministratore")
                self.run_as_admin.setChecked(node.run_as_admin)
                form.addRow("", self.run_as_admin)
        elif node.type == "file":
            self.path = QLineEdit(node.path)
            form.addRow("Percorso", self._with_buttons(
                self.path, [("File...", self._browse_file), ("Cartella...", self._browse_dir)]))
            self.live = QCheckBox("Cartella dinamica: il clic mostra il contenuto nel pannello")
            self.live.setChecked(node.live)
            form.addRow("", self.live)
        elif node.type == "url":
            self.url = QLineEdit(node.url)
            self.url.setPlaceholderText("https://...")
            form.addRow("Indirizzo", self.url)

        if self.path is not None:
            self.path.editingFinished.connect(self._path_changed)
        if self.url is not None:
            self.url.editingFinished.connect(self._url_changed)

        # Riga icona
        self.preview = QLabel()
        self.preview.setFixedSize(64, 64)
        self.preview.setAlignment(Qt.AlignCenter)
        change = QPushButton("Cambia icona...")
        change.clicked.connect(self._pick_icon)
        self.reset_btn = QPushButton("Icona predefinita")
        self.reset_btn.clicked.connect(self._reset_icon)
        icon_row = QHBoxLayout()
        icon_row.addWidget(self.preview)
        icon_row.addWidget(change)
        icon_row.addWidget(self.reset_btn)
        icon_row.addStretch()
        form.addRow("Icona", icon_row)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(buttons)
        self._refresh_preview()

    # ---- helper UI ----

    def _with_buttons(self, edit: QLineEdit, buttons) -> QWidget:
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(edit, 1)
        for label, slot in buttons:
            b = QPushButton(label)
            b.clicked.connect(slot)
            row.addWidget(b)
        return w

    def _start_dir(self) -> str:
        cur = os.path.expandvars(self.path.text().strip()) if self.path else ""
        return os.path.dirname(cur) if cur else os.path.expanduser("~")

    def _browse_app(self):
        if not WINDOWS:
            # v0.19.0: elenco dei programmi installati, Flatpak compresi
            from app_picker import pick_app
            path = pick_app(self, "Scegli un programma", os.path.expandvars(self.path.text().strip()))
            if path:
                self.path.setText(path)
                self._path_changed()
            return
        # DontResolveSymlinks: un .lnk scelto resta .lnk invece di diventare il suo bersaglio
        path, _ = QFileDialog.getOpenFileName(
            self, "Scegli un programma", self._start_dir(),
            "Programmi e collegamenti (*.exe *.lnk *.bat *.cmd *.ps1 *.msc);;Tutti i file (*)",
            options=QFileDialog.Option.DontResolveSymlinks,
        )
        if path:
            self.path.setText(os.path.normpath(path))
            self._path_changed()

    def _browse_cwd(self):
        path = QFileDialog.getExistingDirectory(self, "Cartella di lavoro", self._start_dir())
        if path:
            self.cwd.setText(os.path.normpath(path))

    def _browse_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Scegli un file", self._start_dir(), "Tutti i file (*)",
            options=QFileDialog.Option.DontResolveSymlinks,
        )
        if path:
            self.path.setText(os.path.normpath(path))
            self._path_changed()

    def _browse_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Scegli una cartella", self._start_dir())
        if path:
            self.path.setText(os.path.normpath(path))
            self._path_changed()

    def _path_changed(self):
        # Nome proposto dal file, solo se l'utente non l'ha gia' scritto
        p = self.path.text().strip()
        # v0.19.0: una cartella del disco appena aggiunta e' dinamica; la spunta si puo' togliere
        if self.new and self.live is not None and p != self.live_path:
            self.live_path = p
            self.live.setChecked(os.path.isdir(os.path.expandvars(p)))
        if p and not self.name.text().strip():
            if not WINDOWS and self.node.type == "app":
                self.name.setText(winapi.app_name(os.path.expandvars(p)))
                self._refresh_preview()
                return
            base = os.path.basename(p.rstrip("\\/")) or p
            self.name.setText(os.path.splitext(base)[0] if self.node.type == "app" else base)
        self._refresh_preview()

    def _url_changed(self):
        u = self._normalized_url()
        if u and not self.name.text().strip():
            self.name.setText(urlparse(u).hostname or u)
        self._refresh_preview()

    def _normalized_url(self) -> str:
        u = self.url.text().strip() if self.url else ""
        if u and "://" not in u:
            u = "https://" + u
        return u

    # ---- icona ----

    def _draft(self) -> Node:
        # Copia del nodo con i valori attuali del form, per l'anteprima
        return dataclasses.replace(
            self.node,
            name=self.name.text().strip(),
            path=self.path.text().strip() if self.path else self.node.path,
            url=self._normalized_url() if self.url else self.node.url,
            icon=self.icon,
            icon_index=self.icon_index,
        )

    def _refresh_preview(self):
        self.preview.setPixmap(icons.icon_for(self._draft(), 64))
        self.reset_btn.setEnabled(bool(self.icon))

    def _pick_icon(self):
        dlg = IconPicker(self._draft(), self)
        if dlg.exec() and dlg.result_icon:
            self.icon, self.icon_index = dlg.result_icon
            self._refresh_preview()

    def _reset_icon(self):
        self.icon, self.icon_index = "", 0
        self._refresh_preview()

    # ---- conferma ----

    def accept(self):
        name = self.name.text().strip()
        if self.path is not None:
            p = self.path.text().strip()
            if not p:
                QMessageBox.warning(self, "Dato mancante", "Il percorso e' obbligatorio.")
                return
            if not os.path.exists(os.path.expandvars(p)):
                ans = QMessageBox.question(self, "Percorso non trovato",
                                           f"{p}\nnon esiste su questo PC. Salvare comunque?")
                if ans != QMessageBox.StandardButton.Yes:
                    return
        if self.url is not None and not self._normalized_url():
            QMessageBox.warning(self, "Dato mancante", "L'indirizzo e' obbligatorio.")
            return
        if self.node.type == "folder" and not name:
            QMessageBox.warning(self, "Dato mancante", "Dai un nome alla cartella.")
            return
        n = self.node
        n.name = name
        if self.path is not None:
            n.path = self.path.text().strip()
        if self.args is not None:
            n.args = self.args.text().strip()
        if self.cwd is not None:
            n.cwd = self.cwd.text().strip()
        if self.url is not None:
            n.url = self._normalized_url()
        if self.live is not None:
            n.live = self.live.isChecked() and os.path.isdir(os.path.expandvars(n.path))
        if self.new_window is not None:
            n.new_window = self.new_window.isChecked()
        if self.run_as_admin is not None:
            n.run_as_admin = self.run_as_admin.isChecked()
        n.icon, n.icon_index = self.icon, self.icon_index
        super().accept()
