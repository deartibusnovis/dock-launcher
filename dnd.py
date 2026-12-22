#!/usr/bin/env python
# File: dnd.py
#
# v0.17.2: trascinamenti che arrivano da fuori (Explorer, desktop, browser).
#
# Il bug: barra e pannelli accettavano i drop esterni con acceptProposedAction().
# Explorer propone lo SPOSTAMENTO, il dock lo accettava ed Explorer considerava
# lo spostamento concluso: il file d'origine finiva nel Cestino. Cosi' sono
# spariti dei collegamenti dal desktop, e la voce del dock restava rotta.
#
#   accept_external(ev)  accetta il drop come Collegamento o Copia, mai come
#                        Spostamento (ev: QDragEnterEvent, QDragMoveEvent o
#                        QDropEvent). I drag interni (MIME_NODE) non passano da qui.
#   keep_link(path)      per i .lnk e i .url: copia il collegamento in
#                        %APPDATA%\dock\links\trascinati e restituisce il percorso
#                        della copia, cosi' la voce non dipende piu' dal file
#                        d'origine (che si puo' cancellare dal desktop).
#
# v0.18.2: i collegamenti trascinati si possono anche SPOSTARE nel dock.
# Lo spostamento lo fa il dock (keep_link con move=True), non Explorer: a
# Explorer il drop risulta sempre una copia, cosi' l'originale non finisce mai
# nel Cestino. Unica eccezione: Maiusc+trascina, dove Explorer offre solo lo
# spostamento; il drop si accetta come spostamento solo DOPO che il dock ha
# spostato il file, e si rifiuta se lo spostamento non riesce.
#
#   link_mode(settings)  "copy" | "move" | "ask" secondo i tasti premuti al
#                        rilascio (Maiusc = sposta, Ctrl = copia) o l'impostazione
#                        drop_links
#   has_links(urls)      True se tra gli URL c'e' almeno un .lnk o .url locale
#   only_move(ev)        True se la sorgente offre solo lo spostamento

import logging
import os
import shutil

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

import config

log = logging.getLogger("dock.dnd")

LINKS_DIR = os.path.join(config.APP_DIR, "links")
DROP_DIR = os.path.join(LINKS_DIR, "trascinati")
LINK_EXT = (".lnk", ".url")


def link_mode(settings: dict) -> str:
    mods = QGuiApplication.keyboardModifiers()
    if mods & Qt.ShiftModifier:
        return "move"
    if mods & Qt.ControlModifier:
        return "copy"
    mode = settings.get("drop_links", "copy")
    return mode if mode in ("copy", "move", "ask") else "copy"


def _is_link(url) -> bool:
    return url.isLocalFile() and url.toLocalFile().lower().endswith(LINK_EXT)


def has_links(urls) -> bool:
    return any(_is_link(u) for u in urls)


def only_move(ev) -> bool:
    a = ev.possibleActions()
    return bool(a & Qt.MoveAction) and not (a & (Qt.LinkAction | Qt.CopyAction))


def accept_external(ev, allow_move: bool = False) -> bool:
    actions = ev.possibleActions()
    for action in (Qt.LinkAction, Qt.CopyAction):
        if actions & action:
            ev.setDropAction(action)
            ev.accept()
            return True
    # v0.18.2: Maiusc+trascina di collegamenti, durante il passaggio sopra il dock
    if allow_move and actions & Qt.MoveAction and ev.mimeData().hasUrls() and has_links(ev.mimeData().urls()):
        ev.setDropAction(Qt.MoveAction)
        ev.accept()
        return True
    # La sorgente offre solo lo spostamento (es. Maiusc+trascina): rifiuto,
    # altrimenti l'originale verrebbe cancellato
    ev.ignore()
    return False


def _inside(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([os.path.normcase(os.path.abspath(path)),
                                   os.path.normcase(os.path.abspath(folder))]) == os.path.normcase(os.path.abspath(folder))
    except ValueError:  # unita' diverse
        return False


def keep_link(path: str, move: bool = False, errors: list = None) -> str:
    # v0.18.2: move=True sposta il collegamento; se non riesce lo copia e
    # aggiunge (percorso, messaggio) a errors per l'avviso a schermo
    if not path.lower().endswith(LINK_EXT) or not os.path.isfile(path) or _inside(path, LINKS_DIR):
        return path
    try:
        os.makedirs(DROP_DIR, exist_ok=True)
        stem, ext = os.path.splitext(os.path.basename(path))
        dest = os.path.join(DROP_DIR, stem + ext)
        n = 2
        while os.path.exists(dest):
            dest = os.path.join(DROP_DIR, f"{stem} ({n}){ext}")
            n += 1
        if move:
            try:
                shutil.move(path, dest)
                log.info("collegamento spostato: %s -> %s", path, dest)
                return dest
            except OSError as e:
                log.warning("spostamento del collegamento non riuscito (%s): faccio una copia", e)
                if errors is not None:
                    errors.append((path, e.strerror or str(e)))
                if os.path.exists(dest) and not os.path.exists(path):
                    return dest   # spostato a meta': il file c'e' gia' nel dock
        shutil.copy2(path, dest)
        log.info("collegamento copiato: %s -> %s", path, dest)
        return dest
    except OSError as e:
        log.warning("copia del collegamento non riuscita (%s): uso l'originale", e)
        return path
