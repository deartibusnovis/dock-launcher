#!/usr/bin/env python
# File: updater.py
#
# v0.17.2: controllo degli aggiornamenti.
#
# Il dock chiede all'API pubblica di GitHub l'ultima release del repository
# delle Release (RELEASES_API, nessun token) e confronta il tag vX.Y.Z con
# __version__. Il controllo gira in un thread: una rete lenta non blocca la barra.
#
#   Updater(dock)            oggetto Qt con il segnale result(info, manual)
#   Updater.check(manual)    avvia il controllo; info = None se non c'e' nulla
#                            di nuovo, altrimenti un dict con version, notes,
#                            url (pagina della release), asset, size, digest
#   Updater.ask(info)        dialogo con le note: Aggiorna, Piu' tardi,
#                            Salta questa versione (settings["update_skip"])
#   Updater.install(info)    solo per il dock installato (config.FROZEN): scarica
#                            l'installer in %TEMP%, controlla lo SHA256 con il
#                            "digest" dell'API, lo avvia in modalita' silenziosa
#                            con /RELAUNCH (l'installer riapre il dock) ed esce.
#                            Dai sorgenti (venv) apre solo la pagina della release.
#
# v0.19.0, Linux: solo per il dock installato dal pacchetto RPM (config.PACKAGED).
# Scarica l'RPM della release, controlla lo SHA256 e lo installa con dnf tramite
# pkexec, che chiede la password; poi il dock si riavvia. Da "Software" di GNOME
# non si puo': su Fedora 45 non apre i pacchetti RPM locali.
#
# Impostazioni: update_check (default True), update_skip, update_last
# (ultimo controllo automatico, epoch). Il dock controlla UPDATE_FIRST_S secondi
# dopo l'avvio e poi ogni UPDATE_EVERY_H ore.

import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

import config
from sysapi import WINDOWS, winapi
from version import __version__, display_version

log = logging.getLogger("dock.update")

RELEASES_API = "https://api.github.com/repos/deartibusnovis/dock-launcher-releases/releases/latest"
ASSET_EXT = ".rpm" if config.PACKAGED else ".exe"
SUPPORTED = WINDOWS or config.PACKAGED            # su Linux dai sorgenti si usa git
INSTALLABLE = config.FROZEN or config.PACKAGED    # aggiornamento diretto dal dock
UPDATE_FIRST_S = 60
UPDATE_EVERY_H = 24
TIMEOUT_S = 20


def parse_version(text: str):
    # "v0.17.2" -> (0, 17, 2); None se il formato non e' riconosciuto
    parts = text.strip().lstrip("vV").split(".")
    try:
        return tuple(int(p) for p in parts[:3])
    except ValueError:
        return None


def _fetch_latest() -> dict:
    req = urllib.request.Request(RELEASES_API, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"DockLauncher/{__version__}",
    })
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        rel = json.load(r)
    asset = next((a for a in rel.get("assets", []) if a.get("name", "").lower().endswith(ASSET_EXT)), None)
    return {
        "version": rel.get("tag_name", "").lstrip("vV"),
        "notes": rel.get("body") or "",
        "url": rel.get("html_url") or "",
        "asset": asset.get("browser_download_url") if asset else "",
        "asset_name": asset.get("name") if asset else "",
        "size": asset.get("size", 0) if asset else 0,
        "digest": (asset.get("digest") or "") if asset else "",
    }


class Updater(QObject):
    result = Signal(object, bool)       # info (o None), controllo manuale
    downloaded = Signal(str, str)       # percorso dell'installer, errore
    installed = Signal(int, str)        # RPM: codice di uscita, messaggi di dnf

    def __init__(self, dock):
        super().__init__(dock)
        self.dock = dock
        self.busy = False
        self.available = None           # ultima versione nuova trovata
        self.progress = None
        self.result.connect(self._on_result)
        self.downloaded.connect(self._on_downloaded)
        self.installed.connect(self._on_installed)

    # ---- controllo ----

    def due(self) -> bool:
        st = self.dock.st
        if not st.get("update_check", True):
            return False
        return time.time() - float(st.get("update_last", 0) or 0) >= UPDATE_EVERY_H * 3600

    def check(self, manual: bool = False):
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self._worker, args=(manual,), daemon=True).start()

    def _worker(self, manual):
        try:
            info = _fetch_latest()
            new, cur = parse_version(info["version"]), parse_version(__version__)
            info = info if new and cur and new > cur else None
            if info and config.PACKAGED and not info["asset"]:
                info = None   # release solo per Windows
            err = ""
        except Exception as e:  # rete assente, limite dell'API, JSON inatteso
            info, err = None, str(e)
        log.info("controllo aggiornamenti: %s", err or (f"disponibile v{info['version']}" if info else "nessuna novita'"))
        if err and manual:
            info = {"error": err}
        self.result.emit(info, manual)

    def _on_result(self, info, manual):
        self.busy = False
        if not manual:
            # Solo salvataggio: set_setting rigenererebbe tutta la barra
            self.dock.st["update_last"] = int(time.time())
            try:
                self.dock.cfg.save()
            except OSError as e:
                log.warning("salvataggio di update_last non riuscito: %s", e)
        if info and info.get("error"):
            QMessageBox.warning(self.dock, "Aggiornamenti", f"Controllo non riuscito:\n{info['error']}")
            return
        if info is None:
            self.available = None
            if manual:
                QMessageBox.information(self.dock, "Aggiornamenti", f"Il dock e' aggiornato (v{display_version()}).")
            return
        self.available = info
        if not manual and self.dock.st.get("update_skip") == info["version"]:
            return
        tray = getattr(self.dock, "tray", None)
        if manual or tray is None or not tray.isVisible():
            self.ask(info)
        else:
            tray.showMessage("Dock Launcher", f"Disponibile la versione {info['version']}. Clic qui per aggiornare.")

    # ---- dialogo ----

    def ask(self, info=None):
        info = info or self.available
        if not info:
            return
        box = QMessageBox(self.dock)
        box.setWindowTitle("Aggiornamento disponibile")
        box.setIcon(QMessageBox.Information)
        box.setText(f"Disponibile la versione {info['version']} (installata: {display_version()}).")
        if info.get("notes"):
            box.setDetailedText(info["notes"])
        if INSTALLABLE and info.get("asset"):
            upd = box.addButton("Aggiorna", QMessageBox.AcceptRole)
        else:
            upd = box.addButton("Apri la pagina della release", QMessageBox.AcceptRole)
        box.addButton("Piu' tardi", QMessageBox.RejectRole)
        skip = box.addButton("Salta questa versione", QMessageBox.DestructiveRole)
        box.exec()
        if box.clickedButton() is upd:
            if INSTALLABLE and info.get("asset"):
                self.install(info)
            else:
                winapi.shell_open(info["url"])
        elif box.clickedButton() is skip:
            self.dock.st["update_skip"] = info["version"]
            self.dock.cfg.save()

    # ---- installazione ----

    def install(self, info):
        self.progress = QProgressDialog("Download dell'aggiornamento...", None, 0, 0, self.dock)
        self.progress.setWindowTitle("Aggiornamento")
        self.progress.setWindowModality(Qt.ApplicationModal)
        self.progress.setMinimumDuration(0)
        self.progress.show()
        threading.Thread(target=self._download, args=(info,), daemon=True).start()

    def _download(self, info):
        folder = ""
        try:
            # RPM: cartella nuova e privata, perche' poi il file lo legge root
            folder = tempfile.mkdtemp(prefix="dock-launcher-") if config.PACKAGED else tempfile.gettempdir()
            dest = os.path.join(folder, os.path.basename(info["asset_name"]) or "DockLauncher-Setup.exe")
            req = urllib.request.Request(info["asset"], headers={"User-Agent": f"DockLauncher/{__version__}"})
            sha = hashlib.sha256()
            with urllib.request.urlopen(req, timeout=60) as r, open(dest + ".part", "wb") as fh:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    sha.update(chunk)
                    fh.write(chunk)
            want = info.get("digest", "")
            if config.PACKAGED and not want.startswith("sha256:"):
                # dnf non controlla la firma dei pacchetti locali: senza SHA256 non installo
                raise ValueError("SHA256 non pubblicato, file scartato")
            if want.startswith("sha256:") and want[7:].lower() != sha.hexdigest():
                os.remove(dest + ".part")
                raise ValueError("SHA256 diverso da quello pubblicato, file scartato")
            os.replace(dest + ".part", dest)
            self.downloaded.emit(dest, "")
        except Exception as e:
            if config.PACKAGED and folder:
                shutil.rmtree(folder, ignore_errors=True)
            self.downloaded.emit("", str(e))

    def _on_downloaded(self, path, err):
        if self.progress is not None:
            self.progress.close()
            self.progress = None
        if err:
            log.warning("download dell'aggiornamento non riuscito: %s", err)
            QMessageBox.warning(self.dock, "Aggiornamento", f"Download non riuscito:\n{err}")
            return
        if config.PACKAGED:
            self._install_rpm(path)
            return
        log.info("avvio dell'installer %s", path)
        try:
            # /RELAUNCH: l'installer riapre il dock a fine installazione (dock.iss)
            subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH"],
                             close_fds=True)
        except OSError as e:
            QMessageBox.warning(self.dock, "Aggiornamento", f"Avvio dell'installer non riuscito:\n{e}")
            return
        QApplication.quit()

    # ---- pacchetto RPM ----

    def _install_rpm(self, path):
        log.info("installazione di %s", path)
        self.progress = QProgressDialog("Installazione dell'aggiornamento...", None, 0, 0, self.dock)
        self.progress.setWindowTitle("Aggiornamento")
        self.progress.setMinimumDuration(0)
        self.progress.show()   # non modale: la richiesta della password e' di GNOME

        def work():
            try:
                r = subprocess.run(["pkexec", "/usr/bin/dnf", "install", "-y", path],
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True)
                code, out = r.returncode, (r.stdout + r.stderr).strip()
            except OSError as e:
                code, out = -1, str(e)
            shutil.rmtree(os.path.dirname(path), ignore_errors=True)
            self.installed.emit(code, out)
        threading.Thread(target=work, daemon=True).start()

    def _on_installed(self, code, out):
        if self.progress is not None:
            self.progress.close()
            self.progress = None
        if code == 126:
            log.info("aggiornamento annullato alla richiesta della password")
            return
        if code != 0:
            log.warning("installazione non riuscita (%d): %s", code, out)
            box = QMessageBox(QMessageBox.Warning, "Aggiornamento", "Installazione non riuscita.",
                              QMessageBox.Ok, self.dock)
            box.setDetailedText(out)
            box.exec()
            return
        log.info("aggiornamento installato, riavvio del dock")
        self.dock.restart()
