#!/usr/bin/env python
# File: plugin_api.py
#
# Sistema di plugin del dock (passo 5), in stile True Launch Bar.
#
# Un plugin e' un modulo Python che definisce PLUGIN = <sottoclasse di DockPlugin>.
# Cartelle cercate, in quest'ordine (a parita' di id vince la seconda):
#   plugins\                      plugin inclusi nel progetto
#   %APPDATA%\dock\plugins        plugin personali dell'utente
#
# Nel dock un plugin e' un nodo {"type": "plugin", "plugin": <id>, "config": {...}}:
# si aggiunge da Aggiungi > Plugin, si sposta e si rimuove come le icone.
# Per ogni nodo il dock crea un'istanza della classe (lo stesso plugin puo'
# comparire piu' volte con configurazioni diverse).
#
# Ciclo di vita e agganci (tutti opzionali tranne id e title):
#   start() / stop()                avvio e arresto insieme al dock o alla rimozione
#   icon(size) -> QPixmap           icona disegnata dal plugin
#   badge() -> str | None           testo del badge sull'icona (es. un contatore)
#   on_click(anchor, up)            clic sinistro; anchor = QRect globale dell'icona
#   context_actions(menu)           voci aggiuntive nel menu del tasto destro
#   settings_widget(parent)         QWidget con le opzioni; deve avere apply()
#   DEFAULTS                        valori predefiniti della sezione config
#   update()                        chiede al dock di ridisegnare icona e badge

import importlib.util
import logging
import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QVBoxLayout

from config import APP_DIR, RES_DIR, WINDOWS

log = logging.getLogger("dock.plugins")

# v0.19.0: plugin inclusi che leggono il registro di Windows
WINDOWS_ONLY = ("programs.py", "startup.py")
# Versioni per Linux degli stessi due plugin (stesso id)
LINUX_ONLY = ("programs_linux.py", "startup_linux.py")
# v0.15.0: RES_DIR = cartella del codice, o delle risorse nel pacchetto PyInstaller
PLUGIN_DIRS = [
    os.path.join(RES_DIR, "plugins"),
    os.path.join(APP_DIR, "plugins"),
]


class DockPlugin:
    id = ""
    title = ""
    description = ""
    DEFAULTS = {}

    def __init__(self, dock, node):
        self.dock = dock
        self.node = node
        # Valori mancanti presi dai predefiniti, senza perdere quelli salvati
        for k, v in self.DEFAULTS.items():
            node.config.setdefault(k, v)

    @property
    def config(self) -> dict:
        return self.node.config

    def start(self):
        pass

    def stop(self):
        pass

    def icon(self, size: int) -> QPixmap:
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(90, 110, 160))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(size * 0.08, size * 0.08, size * 0.84, size * 0.84), size * 0.2, size * 0.2)
        p.setPen(QColor(255, 255, 255))
        f = p.font()
        f.setPixelSize(int(size * 0.45))
        p.setFont(f)
        p.drawText(pm.rect(), Qt.AlignCenter, (self.title or "?")[:1])
        p.end()
        return pm

    def badge(self):
        return None

    def on_click(self, anchor, up: bool):
        pass

    def context_actions(self, menu):
        pass

    def settings_widget(self, parent):
        return None

    def update(self):
        self.dock.refresh_plugin(self.node.id)

    def save(self):
        self.dock.cfg.save()


def discover() -> dict:
    # id -> classe; un modulo rotto non blocca gli altri
    found = {}
    for d in PLUGIN_DIRS:
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".py") or fn.startswith("_"):
                continue
            if fn in (LINUX_ONLY if WINDOWS else WINDOWS_ONLY) and d == PLUGIN_DIRS[0]:
                continue
            path = os.path.join(d, fn)
            try:
                spec = importlib.util.spec_from_file_location(f"dockplugin_{fn[:-3]}", path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                cls = getattr(mod, "PLUGIN", None)
                if cls and issubclass(cls, DockPlugin) and cls.id:
                    found[cls.id] = cls
            except Exception:
                log.exception("plugin non caricato: %s", path)
    log.info("plugin disponibili: %s", ", ".join(sorted(found)) or "nessuno")
    return found


class PluginSettingsDialog(QDialog):
    # Nome dell'elemento piu' il pannello di opzioni fornito dal plugin
    def __init__(self, plugin: DockPlugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.setWindowTitle(f"Impostazioni: {plugin.title}")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(plugin.node.name or plugin.title)
        form.addRow("Nome", self.name)
        lay.addLayout(form)
        self.inner = plugin.settings_widget(self)
        if self.inner is not None:
            lay.addWidget(self.inner)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def accept(self):
        self.plugin.node.name = self.name.text().strip() or self.plugin.title
        if self.inner is not None and hasattr(self.inner, "apply"):
            self.inner.apply()
        super().accept()
