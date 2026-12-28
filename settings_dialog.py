#!/usr/bin/env python
# File: settings_dialog.py
#
# Dialogo "Impostazioni" del dock: raccoglie in un'unica finestra le opzioni
# del menu del tasto destro. Ogni modifica si vede subito sul dock (anteprima
# dal vivo); OK salva in dock.json, Annulla ripristina i valori di partenza.
#
# Sezioni:
#   Icone       dimensione, ingrandimento attivo, fattore di ingrandimento
#   Aspetto     v0.18.1: stile (Vetro, Flat, Gradiente, Minimal, Mica, Ripiano 3D,
#               Immagine), opacita', raggio, bordo, ombra, immagine a 9 fette;
#               materiale del Vetro (Acrylic, sfocato, solo tinta, trasparente), tema, tinta,
#               tema di icone (passo 8), colore dello sfondo con il dock attivo
#               e inattivo (passo 9c, con trasparenza; "Automatico" = da tema e tinta)
#   Posizione   blocca posizione, sempre in primo piano, distanza dal bordo
#               quando il dock e' agganciato, posizione predefinita
# Le opzioni dei passi successivi (nascondi automaticamente, avvio con
# Windows) verranno aggiunte qui.
#   Comportamento (passo 7): nascondi automaticamente e ritardo, puntino e
#               attivazione delle app aperte, tutti i desktop virtuali, icona
#               nella tray, avvio con Windows (scritto subito nel registro,
#               ripristinato se si preme Annulla)
#               Passo 9d: apertura delle cartelle al passaggio del mouse e ritardo

import copy
import os

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QHBoxLayout, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QLabel, QPushButton, QSpinBox, QVBoxLayout,
)

import themes
import updater
from sysapi import WINDOWS, winapi

STYLES = [("Vetro", "glass"), ("Flat", "flat"), ("Gradiente", "gradient"), ("Minimal", "minimal"),
          ("Mica (Windows 11)", "mica"), ("Ripiano 3D (dock in basso)", "shelf"), ("Immagine", "image")]
BACKGROUNDS = [("Acrylic", "acrylic"), ("Sfocato", "blur"), ("Solo tinta", "tint"), ("Trasparente", "transparent")]
THEMES = [("Scuro", "dark"), ("Chiaro", "light"), ("Segui il tema del sistema", "system")]
TINTS = [("Leggera", "low"), ("Media", "medium"), ("Intensa", "high")]


if not winapi.HAS_BLUR:
    STYLES = [s for s in STYLES if s[1] != "mica"]
    BACKGROUNDS = [b for b in BACKGROUNDS if b[1] not in ("acrylic", "blur")]


class SettingsDialog(QDialog):
    def __init__(self, dock):
        super().__init__(dock)
        self.dock = dock
        self.original = copy.deepcopy(dock.cfg.settings)
        st = dock.cfg.settings
        self.setWindowTitle("Impostazioni del dock")
        self.setMinimumWidth(420)

        # Icone
        g_icons = QGroupBox("Icone")
        f = QFormLayout(g_icons)
        self.size = QSpinBox()
        self.size.setRange(24, 128)
        self.size.setSingleStep(4)
        self.size.setSuffix(" px")
        self.size.setValue(int(st.get("icon_size", 48)))
        self.size.valueChanged.connect(lambda v: self._live("icon_size", int(v)))
        f.addRow("Dimensione", self.size)
        self.mag_on = QCheckBox("Ingrandisci al passaggio del mouse")
        self.mag_on.setChecked(bool(st.get("magnify_enabled", True)))
        self.mag_on.toggled.connect(lambda v: self._live("magnify_enabled", bool(v)))
        f.addRow(self.mag_on)
        self.mag = QDoubleSpinBox()
        self.mag.setRange(1.1, 3.0)
        self.mag.setSingleStep(0.1)
        self.mag.setDecimals(1)
        self.mag.setPrefix("x ")
        self.mag.setValue(float(st.get("magnify", 1.8)))
        self.mag.valueChanged.connect(lambda v: self._live("magnify", round(float(v), 1)))
        f.addRow("Fattore", self.mag)

        # Aspetto
        g_look = QGroupBox("Aspetto")
        f = QFormLayout(g_look)
        # v0.18.1: stile della barra, anteprima dal vivo sul dock
        self.style = self._combo(STYLES, st.get("style", "glass"), "style")
        f.addRow("Stile", self.style)
        self.bg = self._combo(BACKGROUNDS, st.get("background", "acrylic"), "background")
        f.addRow("Materiale", self.bg)
        # Il materiale vale solo per Vetro e Ripiano 3D
        self._material_enable()
        self.style.currentIndexChanged.connect(lambda _: self._material_enable())
        self.opacity = self._spin(0, 100, 5, " %", "style_opacity", 100)
        f.addRow("Opacita'", self.opacity)
        self.radius = self._spin(0, 40, 1, " px", "style_radius", 8)
        f.addRow("Raggio angoli", self.radius)
        border = self._color_row("style_border_color", "Colore del bordo")
        self.border_w = self._spin(0, 6, 1, " px", "style_border_width", 1)
        border.insertWidget(2, self.border_w)
        f.addRow("Bordo", border)
        self.shadow = self._check("Ombra (non con Vetro sfocato e Mica)", "style_shadow", False)
        f.addRow("", self.shadow)
        f.addRow("Immagine", self._image_row())
        self.theme = self._combo(THEMES, st.get("theme", "dark"), "theme")
        f.addRow("Tema", self.theme)
        self.tint = self._combo(TINTS, st.get("tint", "medium"), "tint")
        f.addRow("Tinta", self.tint)
        f.addRow("Colore attivo", self._color_row("color_active"))
        f.addRow("Colore inattivo", self._color_row("color_inactive"))
        self.icon_theme = self._combo([("Icone di sistema", "")] + [(t, t) for t in themes.available(True)],
                                      st.get("icon_theme", ""), "icon_theme")
        f.addRow("Tema icone", self.icon_theme)

        # Posizione
        g_pos = QGroupBox("Posizione")
        f = QFormLayout(g_pos)
        self.locked = QCheckBox("Blocca posizione")
        self.locked.setChecked(bool(st.get("locked", False)))
        self.locked.toggled.connect(lambda v: self._live("locked", bool(v)))
        f.addRow(self.locked)
        self.top = QCheckBox("Sempre in primo piano")
        self.top.setChecked(bool(st.get("topmost", True)))
        self.top.toggled.connect(lambda v: self._live("topmost", bool(v)))
        f.addRow(self.top)
        self.gap = QSpinBox()
        self.gap.setRange(0, 64)
        self.gap.setSuffix(" px")
        self.gap.setValue(int(st.get("edge_gap", 0)))
        self.gap.valueChanged.connect(lambda v: self._live("edge_gap", int(v)))
        f.addRow("Distanza dal bordo", self.gap)
        reset = QPushButton("Riporta in posizione predefinita")
        reset.clicked.connect(dock.reset_position)
        f.addRow(reset)

        # Comportamento
        g_beh = QGroupBox("Comportamento")
        f = QFormLayout(g_beh)
        self.ah = self._check("Nascondi automaticamente (dock agganciato a un bordo)", "autohide", False)
        f.addRow(self.ah)
        self.ah_delay = QSpinBox()
        self.ah_delay.setRange(100, 10000)
        self.ah_delay.setSingleStep(100)
        self.ah_delay.setSuffix(" ms")
        self.ah_delay.setValue(int(st.get("autohide_delay", 800)))
        self.ah_delay.valueChanged.connect(lambda v: self._live("autohide_delay", int(v)))
        self.ah_delay.setEnabled(self.ah.isChecked())
        self.ah.toggled.connect(self.ah_delay.setEnabled)
        f.addRow("Nascondi dopo", self.ah_delay)
        f.addRow(self._check("Puntino sotto le app aperte", "show_running", True))
        f.addRow(self._check("Clic su un'app aperta: portala in primo piano", "activate_running", True))
        f.addRow(self._check("Considera tutti i desktop virtuali", "running_all_desktops", True))
        f.addRow(self._check("Icona nella tray", "tray", True))
        f.addRow(self._check("Consenti piu' istanze", "allow_multiple", False))
        if updater.SUPPORTED:
            f.addRow(self._check("Controlla aggiornamenti", "update_check", True))
        # v0.18.2: collegamenti trascinati sul dock (Maiusc = sposta, Ctrl = copia)
        self.drop_links = self._combo([("Copia", "copy"), ("Sposta", "move"), ("Chiedi ogni volta", "ask")],
                                      st.get("drop_links", "copy"), "drop_links")
        self.drop_links.setToolTip("Al rilascio: Maiusc sposta, Ctrl copia, qualunque sia la scelta")
        f.addRow("Collegamenti trascinati", self.drop_links)
        self.autostart0 = winapi.autostart_get()
        self.hover = self._check("Apri le cartelle al passaggio del mouse", "hover_open", False)
        f.addRow(self.hover)
        self.hover_delay = QSpinBox()
        self.hover_delay.setRange(50, 3000)
        self.hover_delay.setSingleStep(50)
        self.hover_delay.setSuffix(" ms")
        self.hover_delay.setValue(int(st.get("hover_open_delay", 400)))
        self.hover_delay.valueChanged.connect(lambda v: self._live("hover_open_delay", int(v)))
        self.hover_delay.setEnabled(self.hover.isChecked())
        self.hover.toggled.connect(self.hover_delay.setEnabled)
        f.addRow("Apri dopo", self.hover_delay)
        # Passo 11: chiusura dei pannelli quando il mouse esce
        self.leave = self._check("Chiudi i pannelli quando il mouse esce", "leave_close", False)
        f.addRow(self.leave)
        self.leave_delay = QSpinBox()
        self.leave_delay.setRange(100, 5000)
        self.leave_delay.setSingleStep(100)
        self.leave_delay.setSuffix(" ms")
        self.leave_delay.setValue(int(st.get("leave_close_delay", 600)))
        self.leave_delay.valueChanged.connect(lambda v: self._live("leave_close_delay", int(v)))
        self.leave_delay.setEnabled(self.leave.isChecked())
        self.leave.toggled.connect(self.leave_delay.setEnabled)
        f.addRow("Chiudi dopo", self.leave_delay)
        self.autostart = QCheckBox("Avvio con Windows" if WINDOWS else "Avvio all'accesso")
        self.autostart.setChecked(self.autostart0)
        self.autostart.toggled.connect(lambda v: winapi.autostart_set(bool(v), self._script()))
        f.addRow(self.autostart)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        for g in (g_icons, g_look, g_pos, g_beh):
            lay.addWidget(g)
        lay.addWidget(buttons)

    def _combo(self, options, current, key) -> QComboBox:
        c = QComboBox()
        for label, value in options:
            c.addItem(label, value)
        i = c.findData(current)
        c.setCurrentIndex(max(0, i))
        c.currentIndexChanged.connect(lambda _: self._live(key, c.currentData()))
        return c

    def _material_enable(self):
        self.bg.setEnabled(self.style.currentData() in ("glass", "shelf"))

    def _spin(self, lo, hi, step, suffix, key, default) -> QSpinBox:
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setSingleStep(step)
        sp.setSuffix(suffix)
        try:
            sp.setValue(int(self.dock.cfg.settings.get(key, default)))
        except (TypeError, ValueError):
            sp.setValue(default)
        sp.valueChanged.connect(lambda v: self._live(key, int(v)))
        return sp

    def _image_row(self):
        # v0.18.1: immagine dello stile Immagine + margine fisso delle 9 fette
        name = QLabel()
        btn = QPushButton("Scegli...")
        clear = QPushButton("Nessuna")
        sl = self._spin(0, 128, 2, " px", "style_slice", 16)
        sl.setToolTip("Margine fisso: angoli e bordi dell'immagine non vengono stirati")

        def show():
            val = self.dock.cfg.settings.get("style_image", "")
            name.setText(os.path.basename(val) if val else "(nessuna)")
            name.setToolTip(val)

        def pick():
            val = self.dock.cfg.settings.get("style_image", "")
            path, _ = QFileDialog.getOpenFileName(self, "Immagine per lo sfondo del dock", os.path.dirname(val),
                                                  "Immagini (*.png *.jpg *.jpeg *.bmp *.webp)")
            if path:
                self._live("style_image", os.path.normpath(path))
                if self.style.currentData() != "image":
                    self.style.setCurrentIndex(self.style.findData("image"))
                show()

        def reset():
            self._live("style_image", "")
            show()

        btn.clicked.connect(pick)
        clear.clicked.connect(reset)
        show()
        row = QHBoxLayout()
        row.addWidget(name, 1)
        row.addWidget(btn)
        row.addWidget(clear)
        row.addWidget(sl)
        return row

    def _color_row(self, key, title="Colore dello sfondo (canale Alfa = opacita')"):
        # Campione del colore + "Scegli..." + "Automatico"
        btn = QPushButton()
        btn.setFixedWidth(90)
        auto = QPushButton("Automatico")

        def show():
            val = self.dock.cfg.settings.get(key, "")
            c = QColor(val) if val else QColor()
            if c.isValid():
                btn.setText(f"{c.alpha() * 100 // 255}%")
                fg = "#000" if c.lightness() > 140 else "#fff"
                btn.setStyleSheet(f"background: {c.name()}; color: {fg};")
            else:
                btn.setText("auto")
                btn.setStyleSheet("")

        def pick():
            val = self.dock.cfg.settings.get(key, "")
            start = QColor(val) if val else QColor(32, 32, 40, 0x58)
            # Il dialogo nativo di Windows non ha la trasparenza: uso quello di Qt
            opts = QColorDialog.ColorDialogOption.ShowAlphaChannel | QColorDialog.ColorDialogOption.DontUseNativeDialog
            c = QColorDialog.getColor(start, self, title, opts)
            if c.isValid():
                self._live(key, c.name(QColor.HexArgb))
                show()

        def reset():
            self._live(key, "")
            show()

        btn.clicked.connect(pick)
        auto.clicked.connect(reset)
        show()
        row = QHBoxLayout()
        row.addWidget(btn)
        row.addWidget(auto)
        row.addStretch()
        return row

    def _check(self, label, key, default) -> QCheckBox:
        c = QCheckBox(label)
        c.setChecked(bool(self.dock.cfg.settings.get(key, default)))
        c.toggled.connect(lambda v: self._live(key, bool(v)))
        return c

    @staticmethod
    def _script() -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "dock_window.py")

    def _live(self, key, value):
        self.dock.set_setting(key, value, save=False)

    def accept(self):
        self.dock.cfg.save()
        super().accept()

    def reject(self):
        # La posizione puo' essere cambiata nel frattempo dal pulsante: la tengo
        pos = self.dock.cfg.settings.get("pos")
        self.dock.cfg.settings.clear()
        self.dock.cfg.settings.update(self.original)
        self.dock.cfg.settings["pos"] = pos
        if self.autostart.isChecked() != self.autostart0:
            winapi.autostart_set(self.autostart0, self._script())
        self.dock.apply_settings()
        self.dock.cfg.save()
        super().reject()
