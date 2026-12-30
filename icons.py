#!/usr/bin/env python
# File: icons.py
#
# Icone dei nodi del dock, con cache su disco.
#
# Strategia:
#   - campo "icon" del nodo valorizzato: .ico/.png/.svg caricati direttamente,
#     .exe/.dll/.lnk passati all'estrattore di sistema
#   - app/file: QFileIconProvider, che su Windows usa la shell (SHGetImageList)
#     e restituisce anche le icone "jumbo" 256 px di .exe, .lnk e cartelle
#   - url: icona del browser predefinito, ottenuta chiedendo l'icona di un
#     file .html di appoggio nella cartella cache
#   - folder: composizione 2x2 delle icone dei primi quattro figli su un
#     riquadro arrotondato semitrasparente, come gli Stack di macOS
#
# Icone personalizzate (campo "icon"):
#   - immagini (.ico/.png/.svg/.jpg) caricate direttamente
#   - .exe/.dll/.icl: icona numero "icon_index" estratta a 256 px (winapi)
#   - .lnk con indice 0: icona del collegamento come la mostra la shell
#   Ogni icona personalizzata viene anche salvata in icons\custom: se il file
#   sorgente sparisce, il dock usa quella copia invece dell'icona generica.
#
# La cache e' in %APPDATA%\dock\icons: un PNG per sorgente, con chiave
# md5(percorso + mtime + dimensione), cosi' un aggiornamento dell'app rigenera
# l'icona. Le cartelle non vanno in cache (dipendono dai figli, costano poco).
#
# v0.12.5: le foto (.jpg/.jpeg/.png) si decodificano direttamente alla
# dimensione dell'icona con QImageReader (molto piu' rapido sui JPG grandi),
# rispettando la rotazione EXIF. Prima del salvataggio in cache il profilo
# colore viene tolto: con profili ICC malformati il PNG risultava illeggibile
# e la miniatura si ricalcolava a ogni apertura (cartella Download lenta).
# Un file di cache che non si rilegge viene cancellato.
#
# Passo 8: con un tema di icone attivo (themes.py, settings["icon_theme"]) le
# app, gli URL (icona del browser predefinito), le cartelle di Windows e le
# cartelle vuote del dock usano gli SVG del tema; se il tema non ha l'icona
# resta quella di sistema. L'icona personalizzata ha sempre la precedenza.
#
# Passo 9c: i collegamenti .lnk non usano piu' l'icona della shell (con la
# freccia di Windows grande): l'icona viene presa dalla IconLocation del
# collegamento o dal suo bersaglio e la freccia la disegno io, grande la meta'
# di quella di sistema (ARROW_RATIO del lato). Se il collegamento non si legge
# (app dello Store, bersaglio mancante) resta l'icona della shell.
#
# Richiede una QApplication gia' creata.

import hashlib
import logging
import os

from PySide6.QtCore import QFileInfo, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QColorSpace, QIcon, QImage, QImageReader, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QFileIconProvider

import themes
from config import APP_DIR, Node
from sysapi import WINDOWS, tasks, winapi

log = logging.getLogger("dock.icons")

CACHE_DIR = os.path.join(APP_DIR, "icons")
CUSTOM_DIR = os.path.join(CACHE_DIR, "custom")
IMAGE_EXT = (".ico", ".png", ".svg", ".jpg", ".jpeg")
RESOURCE_EXT = (".exe", ".dll", ".icl", ".cpl", ".scr")
RENDER_SIZE = 128  # le icone si generano grandi per l'ingrandimento futuro
ARROW_RATIO = 0.17  # lato della freccia dei collegamenti rispetto all'icona (Windows ~0.34)

_provider = None
_memory = {}


def _prov() -> QFileIconProvider:
    global _provider
    if _provider is None:
        _provider = QFileIconProvider()
    return _provider


def _cache_key(src: str, size: int, extra: str = "") -> str:
    try:
        mtime = str(os.path.getmtime(src))
    except OSError:
        mtime = "0"
    return hashlib.md5(f"{src.lower()}{extra}|{mtime}|{size}".encode()).hexdigest()


def _best_pixmap(icon: QIcon, size: int) -> QPixmap:
    # Prende la variante piu' grande disponibile e la scala alla dimensione voluta
    sizes = icon.availableSizes()
    base = max(sizes, key=lambda s: s.width()) if sizes else QSize(size, size)
    pm = icon.pixmap(max(base.width(), size))
    if pm.width() != size:
        pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pm


def _lnk_source(src: str):
    # (percorso icona, indice) letti dal collegamento, oppure None
    try:
        import win32com.client
        sc = win32com.client.Dispatch("WScript.Shell").CreateShortcut(src)
        loc, target = sc.IconLocation or "", sc.TargetPath or ""
    except Exception:
        return None
    path, _, idx = loc.rpartition(",")
    path = os.path.expandvars(path.strip())
    if path and os.path.exists(path):
        try:
            return path, int(idx)
        except ValueError:
            return path, 0
    target = os.path.expandvars(target)
    if target and os.path.exists(target):
        return target, 0
    return None


def _draw_arrow(pm: QPixmap, size: int) -> QPixmap:
    # Freccia dei collegamenti, in basso a sinistra, ridotta
    s = max(6.0, size * ARROW_RATIO)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    box = QRectF(size * 0.02, size - s - size * 0.02, s, s)
    path = QPainterPath()
    path.addRoundedRect(box, s * 0.18, s * 0.18)
    p.fillPath(path, QColor(255, 255, 255, 235))
    p.setPen(QColor(0, 0, 0, 90))
    p.drawPath(path)
    # Freccia curva verso l'alto a destra
    pen = p.pen()
    pen.setColor(QColor(20, 100, 210))
    pen.setWidthF(max(1.2, s * 0.13))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    x, y = box.x(), box.y()
    arc = QPainterPath()
    arc.moveTo(x + s * 0.25, y + s * 0.78)
    arc.quadTo(x + s * 0.25, y + s * 0.32, x + s * 0.72, y + s * 0.32)
    p.drawPath(arc)
    head = QPainterPath()
    head.moveTo(x + s * 0.55, y + s * 0.17)
    head.lineTo(x + s * 0.74, y + s * 0.32)
    head.lineTo(x + s * 0.55, y + s * 0.47)
    p.drawPath(head)
    p.end()
    return pm


def _url_icon(src: str, size: int):
    # v0.17.5: collegamenti Internet (.url, es. giochi Steam steam://rungameid/...):
    # l'icona e' nel campo IconFile (un .exe o un .ico), IconIndex facoltativo.
    # Senza questo Windows restituisce l'icona generica (spesso vuota).
    path, idx = "", 0
    try:
        with open(src, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                key, _, val = line.partition("=")
                key = key.strip().lower()
                if key == "iconfile":
                    path = os.path.expandvars(val.strip())
                elif key == "iconindex":
                    try:
                        idx = int(val.strip())
                    except ValueError:
                        idx = 0
    except OSError:
        return None
    if not path or not os.path.exists(path):
        return None
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXT:
        pm = _best_pixmap(QIcon(path), size)
    else:
        pm = resource_pixmap(path, idx, 256)
        if not pm.isNull():
            pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if pm.isNull():
        return None
    return _draw_arrow(pm, size)


def _lnk_icon(src: str, size: int):
    loc = _lnk_source(src)
    if loc is None:
        return None
    path, idx = loc
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXT:
        pm = _best_pixmap(QIcon(path), size)
    else:
        pm = resource_pixmap(path, idx, 256)
        if pm.isNull() and ext not in RESOURCE_EXT:
            return None
        if not pm.isNull():
            pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if pm.isNull():
        return None
    return _draw_arrow(pm, size)


PHOTO_EXT = (".jpg", ".jpeg", ".png")


def _photo(src: str, size: int) -> QPixmap:
    # v0.12.5: miniatura di una foto letta gia' ridotta
    reader = QImageReader(src)
    reader.setAutoTransform(True)
    full = reader.size()
    if full.isValid() and (full.width() > size or full.height() > size):
        reader.setScaledSize(full.scaled(size, size, Qt.KeepAspectRatio))
    img = reader.read()
    if img.isNull():
        return QPixmap()
    img.setColorSpace(QColorSpace())
    return QPixmap.fromImage(img)


def _save_cache(pm: QPixmap, path: str) -> None:
    # v0.12.5: salvataggio senza profilo colore, con verifica di rilettura
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        img = pm.toImage()
        img.setColorSpace(QColorSpace())
        if img.save(path, "PNG") and not QImage(path).isNull():
            return
        log.warning("cache icona non valida, rimossa: %s", path)
        if os.path.exists(path):
            os.remove(path)
    except OSError as e:
        log.warning("cache icona non salvata %s: %s", path, e)


def _from_file(src: str, size: int) -> QPixmap:
    is_lnk = src.lower().endswith(".lnk")
    is_url = src.lower().endswith(".url")
    is_desktop = not WINDOWS and src.lower().endswith(".desktop")
    # L'icona di un .desktop dipende dal tema di sistema, non solo dal file
    extra = "|arrow-v2" if is_lnk else "|url-v1" if is_url else ""
    if is_desktop:
        # v0.19.0: con la data del file. Le chiavi di prima (senza "v2") non si usano
        # piu': alcune contenevano l'icona generica di app appena installate
        key = _cache_key(src, size, f"|desktop-v2|{QIcon.themeName()}")
    else:
        key = _cache_key(src + extra, size)
    if key in _memory:
        return _memory[key]
    cached = os.path.join(CACHE_DIR, key + ".png")
    pm = QPixmap()
    if os.path.exists(cached) and pm.load(cached):
        _memory[key] = pm
        return pm
    ext = os.path.splitext(src)[1].lower()
    if is_lnk:
        lnk = _lnk_icon(src, size)
        if lnk is not None:
            _save_cache(lnk, cached)
            _memory[key] = lnk
            return lnk
    if is_url:
        url = _url_icon(src, size)
        if url is not None:
            _save_cache(url, cached)
            _memory[key] = url
            return url
    pm = _photo(src, size) if ext in PHOTO_EXT else QPixmap()
    if pm.isNull():
        if ext in IMAGE_EXT:
            icon = QIcon(src)
        elif is_desktop:
            icon = winapi.app_icon(src)
        else:
            icon = _prov().icon(QFileInfo(src))
        if icon.isNull():
            icon = _prov().icon(QFileIconProvider.File)
            if is_desktop:
                # Generica: non va in cache, l'icona vera puo' arrivare piu' tardi
                return _best_pixmap(icon, size)
        pm = _best_pixmap(icon, size)
    if not pm.isNull():
        _save_cache(pm, cached)
    _memory[key] = pm
    return pm


def resource_pixmap(src: str, index: int, size: int) -> QPixmap:
    # Icona n-esima di un .exe/.dll, gia' alla dimensione richiesta
    buf = winapi.extract_icon_bgra(src, index, size)
    if buf is None:
        return QPixmap()
    img = QImage(buf, size, size, size * 4, QImage.Format_ARGB32_Premultiplied).copy()
    return QPixmap.fromImage(img)


def _custom_path(src: str, index: int) -> str:
    key = hashlib.md5(f"{src.lower()}|{index}".encode()).hexdigest()
    return os.path.join(CUSTOM_DIR, key + ".png")


def _custom_icon(node: Node, size: int) -> QPixmap:
    # v0.17.4: le icone dei temi del pacchetto ora stanno in themes.EXTRACTED_DIR
    src = themes.remap(node.expanded("icon"))
    backup = _custom_path(src, node.icon_index)
    pm = QPixmap()
    if os.path.exists(src):
        ext = os.path.splitext(src)[1].lower()
        mkey = f"custom|{src.lower()}|{node.icon_index}|{size}"
        if mkey in _memory:
            return _memory[mkey]
        if ext in RESOURCE_EXT:
            pm = resource_pixmap(src, node.icon_index, 256)
            if not pm.isNull():
                pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        else:
            pm = _from_file(src, size)
        if not pm.isNull():
            _memory[mkey] = pm
            if not os.path.exists(backup):
                os.makedirs(CUSTOM_DIR, exist_ok=True)
                pm.save(backup, "PNG")
            return pm
    if os.path.exists(backup) and pm.load(backup):
        log.warning("icona %s non trovata, uso la copia di riserva", src)
        return pm
    return QPixmap()


def _browser_icon(size: int) -> QPixmap:
    if not WINDOWS:
        if not _browser_exe:
            _browser_exe.append(themes.default_browser_exe())
        if _browser_exe[0]:
            return _from_file(_browser_exe[0], size)
    probe = os.path.join(CACHE_DIR, "probe.html")
    if not os.path.exists(probe):
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(probe, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("<html></html>\n")
    return _from_file(probe, size)


def _generic(kind, size: int) -> QPixmap:
    return _best_pixmap(_prov().icon(kind), size)


def _folder_icon(node: Node, size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    rect = QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92)
    path = QPainterPath()
    path.addRoundedRect(rect, size * 0.22, size * 0.22)
    p.fillPath(path, QColor(255, 255, 255, 70))
    p.setPen(QColor(255, 255, 255, 110))
    p.drawPath(path)
    children = [c for c in node.items if c.type != "separator"][:4]
    if not children and themes.current():
        svg = themes.icon_named("folder", "places")
        if svg:
            p.end()
            return _from_file(svg, size)
    if children:
        cell = rect.width() / 2
        pad = cell * 0.12
        for i, child in enumerate(children):
            sub = icon_for(child, RENDER_SIZE)
            x = rect.x() + (i % 2) * cell + pad
            y = rect.y() + (i // 2) * cell + pad
            p.drawPixmap(QRectF(x, y, cell - 2 * pad, cell - 2 * pad), sub, QRectF(sub.rect()))
    p.end()
    return pm


_browser_exe = []


def _app_theme_icon(path):
    if WINDOWS or not path:
        return themes.icon_for_exe(path)
    for name in winapi.icon_names(path):
        found = themes.icon_named(name) or themes.icon_for_exe(name)
        if found:
            return found
    return None


def _theme_icon(node: Node):
    # SVG del tema attivo per il nodo, oppure None
    if not themes.current():
        return None
    if node.type == "url":
        if not _browser_exe:
            _browser_exe.append(themes.default_browser_exe())
        return _app_theme_icon(_browser_exe[0]) or themes.icon_named("web-browser")
    src = node.expanded("path")
    if node.type == "file" and os.path.isdir(src):
        return themes.icon_named("folder", "places")
    if node.type == "app":
        return _app_theme_icon((tasks.target_exe(node.path) if WINDOWS else None) or src)
    return None


def icon_for(node: Node, size: int = RENDER_SIZE) -> QPixmap:
    try:
        if node.icon:
            pm = _custom_icon(node, size)
            if not pm.isNull():
                return pm
        if node.type == "folder":
            return _folder_icon(node, size)
        svg = _theme_icon(node)
        if svg:
            return _from_file(svg, size)
        if node.type == "url":
            return _browser_icon(size)
        if node.type in ("app", "file"):
            src = node.expanded("path")
            if os.path.exists(src):
                return _from_file(src, size)
            log.warning("percorso non trovato per %s: %s", node.name, src)
    except Exception as e:  # un'icona rotta non deve far cadere il dock
        log.exception("errore icona per %s: %s", node.name, e)
    return _generic(QFileIconProvider.File, size)
