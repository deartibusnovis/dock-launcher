#!/usr/bin/env python
# File: linuxapi.py
#
# v0.19.0: versione Linux di winapi.py, con le stesse funzioni.
#
# Provato su GNOME/Wayland con la barra che passa da XWayland (vedi prepare):
# e' l'unico modo per decidere da soli la posizione di una finestra, perche'
# GNOME non offre il protocollo layer-shell.
#
#   prepare() / after_app()   scelta di XWayland, da chiamare prima e dopo QApplication
#   shell_open(...)           app .desktop, eseguibili e comandi; il resto con xdg-open
#   open_file(path)           apre con l'app predefinita, senza mai eseguire
#   desktop_entry(path)       campi di un file .desktop
#   set_input_rects(...)      zona della finestra che riceve il mouse
#   autostart_get/set         ~/.config/autostart/dock-launcher.desktop
#
# Non disponibili, restituiscono False o None: sfocatura, scorciatoie globali,
# incolla automatico, cifratura legata all'utente, icone dentro .exe e .dll.

import configparser
import ctypes
import ctypes.util
import functools
import locale
import logging
import math
import os
import shlex
import shutil
import subprocess
import sys
import time
import uuid

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QIcon

import config

log = logging.getLogger("dock.linuxapi")

HAS_BLUR = False
CAN_ELEVATE = False
HAS_HOTKEYS = True
WM_HOTKEY = -1
DWMSBT_NONE = 1
DWMSBT_MAINWINDOW = 2

APPS_DIR = "/usr/share/applications"

# ---- avvio dell'applicazione Qt ----

_env_platform = None


def prepare():
    global _env_platform
    _env_platform = os.environ.get("QT_QPA_PLATFORM")
    if not _env_platform or _env_platform.startswith("wayland"):
        os.environ["QT_QPA_PLATFORM"] = "xcb"
    if os.environ["QT_QPA_PLATFORM"] == "xcb" and "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", ""):
        _wait_scale()


def _x_resources(x11) -> bytes:
    # Connessione nuova ogni volta: Xlib legge le risorse solo all'apertura
    dpy = x11.XOpenDisplay(None)
    if not dpy:
        return b""
    try:
        return x11.XResourceManagerString(dpy) or b""
    finally:
        x11.XCloseDisplay(dpy)


def _wait_scale(timeout: float = 10.0):
    # GNOME comunica la scala alle app X11 con Xft.dpi, poco dopo l'accesso. Qt la
    # legge solo alla partenza: un dock avviato prima resterebbe a scala 1, cioe'
    # a meta' grandezza, fino alla chiusura.
    try:
        x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        x11.XResourceManagerString.argtypes = [ctypes.c_void_p]
        x11.XResourceManagerString.restype = ctypes.c_char_p
    except (OSError, AttributeError) as e:
        log.warning("scala dello schermo non verificata: %s", e)
        return
    start = time.monotonic()
    while True:
        for line in _x_resources(x11).splitlines():
            if line.startswith(b"Xft.dpi:"):
                log.info("scala di GNOME: Xft.dpi %s dopo %.1f s",
                         line.split(b":", 1)[1].strip().decode("ascii", "replace"), time.monotonic() - start)
                return
        if time.monotonic() - start >= timeout:
            log.warning("scala di GNOME non comunicata entro %.0f s", timeout)
            return
        time.sleep(0.1)


def after_app():
    # Le app lanciate dal dock non devono ereditare la scelta di XWayland
    if _env_platform is None:
        os.environ.pop("QT_QPA_PLATFORM", None)
    else:
        os.environ["QT_QPA_PLATFORM"] = _env_platform
    # Tema di icone non indicato o non installato: Adwaita, quello di GNOME
    name = QIcon.themeName()
    if name in ("", "hicolor") or not any(
            os.path.exists(os.path.join(d, name, "index.theme")) for d in QIcon.themeSearchPaths()):
        QIcon.setThemeName("Adwaita")
    QIcon.setFallbackSearchPaths(QIcon.fallbackSearchPaths() + ["/usr/share/pixmaps"])


# ---- finestre ----

def setup_window(w):
    # Finestra di tipo "dock": GNOME la tiene davanti e su ogni area di lavoro
    w.setAttribute(Qt.WA_X11NetWmWindowTypeDock)
    w.setAttribute(Qt.WA_ShowWithoutActivating)


class _XRectangle(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]


_x = None   # (libX11, libXext, display), oppure False se non disponibili


def _xlib():
    global _x
    if _x is None:
        _x = False
        try:
            x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
            xext = ctypes.CDLL(ctypes.util.find_library("Xext") or "libXext.so.6")
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XFlush.argtypes = [ctypes.c_void_p]
            xext.XShapeCombineRectangles.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.POINTER(_XRectangle), ctypes.c_int, ctypes.c_int, ctypes.c_int]
            dpy = x11.XOpenDisplay(None)
            if dpy:
                _x = (x11, xext, dpy)
        except (OSError, AttributeError) as e:
            log.warning("libX11/libXext non disponibili: %s", e)
    return _x


def set_input_rects(w, rects) -> bool:
    # Su Windows i pixel trasparenti lasciano passare i clic; su X11 li riceve
    # tutto il rettangolo della finestra, quindi va indicata la zona attiva.
    if os.environ.get("DISPLAY") is None or not w.testAttribute(Qt.WA_WState_Created):
        return False
    from PySide6.QtGui import QGuiApplication
    if QGuiApplication.platformName() != "xcb":
        return False
    x = _xlib()
    if not x:
        return False
    k = w.devicePixelRatioF()
    arr = (_XRectangle * max(1, len(rects)))()
    for i, r in enumerate(rects):
        x0, y0 = int(r.x() * k), int(r.y() * k)
        arr[i] = _XRectangle(x0, y0, math.ceil((r.x() + r.width()) * k) - x0, math.ceil((r.y() + r.height()) * k) - y0)
    # ShapeInput = 2, ShapeSet = 0
    x[1].XShapeCombineRectangles(x[2], int(w.winId()), 2, 0, 0, arr, len(rects), 0, 0)
    x[0].XFlush(x[2])
    return True


def real_pos(w):
    # Posizione della finestra secondo il server X, in pixel di X: GNOME puo' averla
    # spostata (schermo spento e riacceso) senza che Qt se ne accorga
    x = _xlib()
    if not x:
        return None
    rx, ry, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
    fn = x[0].XTranslateCoordinates
    fn.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                   ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong)]
    root = x[0].XDefaultRootWindow
    root.argtypes, root.restype = [ctypes.c_void_p], ctypes.c_ulong
    if not fn(x[2], int(w.winId()), root(x[2]), 0, 0, ctypes.byref(rx), ctypes.byref(ry), ctypes.byref(child)):
        return None
    return rx.value, ry.value


def enable_blur(hwnd, tint=0, acrylic=True) -> bool:
    return False


def disable_blur(hwnd) -> bool:
    return False


def set_backdrop(hwnd, kind) -> bool:
    return False


def round_corners(hwnd, on=True) -> bool:
    return False


def set_noactivate(hwnd):
    pass


def set_topmost(hwnd) -> bool:
    return False


def force_foreground(hwnd) -> bool:
    return False


def foreground_window():
    return None


def focus_window(hwnd) -> bool:
    return False


def send_ctrl_v():
    pass


# ---- file .desktop ----

_entries = {}   # percorso -> (mtime, campi)


def desktop_entry(path: str) -> dict:
    # Campi della sezione [Desktop Entry]; vuoto se il file non si legge
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    hit = _entries.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    cp = configparser.RawConfigParser(delimiters=("=",), comment_prefixes=("#",), strict=False)
    cp.optionxform = str
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            cp.read_file(fh)
        entry = dict(cp["Desktop Entry"])
    except (OSError, configparser.Error, KeyError):
        entry = {}
    _entries[path] = (mtime, entry)
    return entry


def is_app(path: str) -> bool:
    # File che ha senso aggiungere come applicazione: .desktop o programma eseguibile.
    # Il solo permesso di esecuzione non basta: su certi dischi ce l'hanno tutti i file
    if not os.path.isfile(path):
        return False
    if path.lower().endswith(".desktop"):
        return True
    if not os.access(path, os.X_OK):
        return False
    try:
        with open(path, "rb") as fh:
            head = fh.read(4)
    except OSError:
        return False
    return head == b"\x7fELF" or head[:2] == b"#!"


def app_name(path: str) -> str:
    # Nome da mostrare, nella lingua del sistema per i .desktop
    entry = desktop_entry(path) if path.lower().endswith(".desktop") else {}
    lang = (locale.getlocale()[0] or os.environ.get("LANG", "")).split(".")[0]
    return (entry.get(f"Name[{lang}]") or entry.get(f"Name[{lang.split('_')[0]}]") or entry.get("Name")
            or os.path.splitext(os.path.basename(path))[0])


def icon_names(path: str) -> list:
    # Nomi con cui cercare l'icona di un'app nei temi del dock
    if not path.lower().endswith(".desktop"):
        return [os.path.basename(path)]
    entry = desktop_entry(path)
    out = []
    icon = entry.get("Icon", "")
    if icon and not os.path.isabs(icon):
        out.append(icon)
    out.append(os.path.splitext(os.path.basename(path))[0])
    try:
        cmd = shlex.split(entry.get("Exec", ""))
    except ValueError:
        cmd = []
    if cmd:
        out.append(os.path.basename(cmd[0]))
    return out


ICONS_REREAD_S = 3     # intervallo minimo fra due riletture delle icone di sistema
_icons_read = [float("-inf")]


def _reread_icons() -> bool:
    # Qt legge l'elenco delle icone una volta sola: quelle delle app installate a
    # dock aperto mancherebbero. Reimpostare le cartelle lo fa rileggere
    if time.monotonic() - _icons_read[0] < ICONS_REREAD_S:
        return False
    _icons_read[0] = time.monotonic()
    paths = QIcon.themeSearchPaths()
    new = [os.path.join(d, "icons") for d in data_dirs()]
    QIcon.setThemeSearchPaths(paths + [p for p in new if p not in paths and os.path.isdir(p)])
    return True


def app_icon(path: str) -> QIcon:
    # Icona di sistema di un .desktop, vuota se non si trova
    name = desktop_entry(path).get("Icon", "")
    if os.path.isabs(name):
        return QIcon(name)
    icon = QIcon.fromTheme(name) if name else QIcon()
    if name and icon.isNull() and _reread_icons():
        icon = QIcon.fromTheme(name)
    return icon


def data_dirs() -> list:
    # Cartelle dei dati, dalla piu' importante; comprese quelle di Flatpak, che
    # mancano dall'ambiente se la sessione e' partita prima di installarlo
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    out = [home, os.path.join(home, "flatpak/exports/share")]
    out += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    out += ["/var/lib/flatpak/exports/share", "/usr/local/share", "/usr/share"]
    return list(dict.fromkeys(os.path.normpath(d) for d in out if d))


def is_true(entry: dict, key: str) -> bool:
    return entry.get(key, "").strip().lower() in ("true", "1")


def shown_here(entry: dict) -> bool:
    # Vero se la voce e' destinata al desktop in uso (OnlyShowIn, NotShowIn, TryExec)
    desk = {d for d in os.environ.get("XDG_CURRENT_DESKTOP", "GNOME").split(":") if d}
    only = {d for d in entry.get("OnlyShowIn", "").split(";") if d}
    never = {d for d in entry.get("NotShowIn", "").split(";") if d}
    if (only and not only & desk) or never & desk:
        return False
    probe = entry.get("TryExec", "").strip()
    return not probe or shutil.which(probe) is not None


def installed_programs() -> list:
    # App installate da mostrare in un elenco: di sistema, dell'utente e Flatpak
    out, seen = [], set()
    for base in data_dirs():
        root = os.path.join(base, "applications")
        for folder, _, files in sorted(os.walk(root)):
            for fn in sorted(files):
                if not fn.endswith(".desktop"):
                    continue
                path = os.path.join(folder, fn)
                # Identificativo secondo le regole freedesktop: sottocartelle unite con "-"
                app_id = os.path.relpath(path, root).replace("/", "-")
                if app_id in seen:
                    continue
                seen.add(app_id)
                e = desktop_entry(path)
                if (e.get("Type", "Application") != "Application" or is_true(e, "NoDisplay")
                        or is_true(e, "Hidden") or not shown_here(e)):
                    continue
                out.append({"name": app_name(path), "path": path, "flatpak": e.get("X-Flatpak", "")})
    return out


def default_browser():
    # Percorso del .desktop del browser predefinito
    try:
        name = subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    if not name:
        return None
    for d in data_dirs():
        p = os.path.join(d, "applications", name)
        if os.path.exists(p):
            return p
    return None


# ---- apertura di app, file, URL ----

SCOPE_ARGS = ("--user", "--scope", "--collect", "--quiet", "--slice=app.slice", "--expand-environment=no")


@functools.lru_cache(maxsize=1)
def _has_scopes() -> bool:
    # Vero se il systemd dell'utente sa creare unita' (prova una volta sola)
    if not shutil.which("systemd-run"):
        return False
    try:
        r = subprocess.run(["systemd-run", *SCOPE_ARGS, "--", "true"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("systemd-run non utilizzabile: %s", e)
        return False
    if r.returncode:
        log.warning("systemd-run non utilizzabile: %s", r.stderr.strip())
    return r.returncode == 0


def _own_scope(cmd: list) -> list:
    # Ogni app in un'unita' systemd propria: se restasse in quella del dock,
    # systemd la chiuderebbe insieme al dock (riavvio, aggiornamento)
    if not _has_scopes():
        return cmd
    unit = "app-dock\\x2dlauncher-" + uuid.uuid4().hex[:12]
    return ["systemd-run", *SCOPE_ARGS, "--unit=" + unit, "--", *cmd]


def _start(cmd: list, cwd: str = "") -> bool:
    run = _own_scope(cmd)
    ok = QProcess.startDetached(run[0], run[1:], cwd or os.path.expanduser("~"))
    ok = bool(ok[0] if isinstance(ok, tuple) else ok)
    if ok:
        log.info("aperto %s", shlex.join(cmd))
    else:
        log.error("apertura fallita per %s", shlex.join(cmd))
    return ok


def _expand(text: str) -> str:
    return os.path.expanduser(os.path.expandvars(text)) if text else ""


def open_file(target: str) -> bool:
    for tool in (["xdg-open"], ["gio", "open"]):
        if shutil.which(tool[0]):
            return _start(tool + [_expand(target)])
    log.error("xdg-open e gio non trovati: impossibile aprire %s", target)
    return False


def shell_open(target: str, args: str = "", cwd: str = "", admin: bool = False) -> bool:
    target, cwd = _expand(target), _expand(cwd)
    try:
        extra = shlex.split(os.path.expandvars(args)) if args else []
    except ValueError as e:
        log.error("argomenti non validi per %s: %s", target, e)
        return False
    if target.lower().endswith(".desktop") and os.path.isfile(target):
        if not shutil.which("gio"):
            log.error("gio non trovato: impossibile avviare %s", target)
            return False
        return _start(["gio", "launch", target] + extra, cwd)
    if is_app(target):
        return _start([target] + extra, cwd)
    if target and "/" not in target and shutil.which(target):
        return _start([target] + extra, cwd)
    return open_file(target)


# ---- icone dentro .exe e .dll: solo Windows ----

def icon_count(path: str) -> int:
    return 0


def extract_icon_bgra(path: str, index: int, size: int):
    return None


# ---- scorciatoie globali: tramite l'estensione di GNOME (linuxkeys.py) ----

def parse_hotkey(text: str):
    # Stessa sintassi di winapi.parse_hotkey: "Ctrl+Shift+V"
    mods, key = [], None
    for part in [p.strip().lower() for p in text.split("+") if p.strip()]:
        if part in ("ctrl", "control", "shift", "alt", "win", "super"):
            mods.append(part)
        elif len(part) == 1 and part.isalnum():
            key = part
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            key = part
        else:
            return None
    return (mods, key) if mods and key else None


def _gnome_keys(text: str) -> str:
    # "Ctrl+Shift+V" -> "<Control><Shift>v", la forma usata da GNOME
    parsed = parse_hotkey(text)
    if parsed is None:
        return ""
    names = {"ctrl": "Control", "control": "Control", "shift": "Shift", "alt": "Alt",
             "win": "Super", "super": "Super"}
    mods = {names[m] for m in parsed[0]}
    key = parsed[1] if len(parsed[1]) == 1 else parsed[1].upper()
    return "".join(f"<{m}>" for m in ("Control", "Alt", "Shift", "Super") if m in mods) + key


def register_hotkey(hwnd, hotkey_id: int, text: str) -> bool:
    # L'esito arriva dopo, dall'estensione di GNOME: lo scrive nel log linuxkeys
    keys = _gnome_keys(text)
    if not keys:
        log.warning("scorciatoia non valida: %s", text)
        return False
    import linuxkeys
    linuxkeys.grab(hotkey_id, keys, text)
    return True


def unregister_hotkey(hwnd, hotkey_id: int):
    import linuxkeys
    linuxkeys.ungrab(hotkey_id)


def set_hotkey_handler(func):
    import linuxkeys
    linuxkeys.handler = func


def cursor_pos():
    # QCursor.pos() resta fermo fuori dalle finestre del dock: con una scorciatoia
    # la posizione la comunica l'estensione di GNOME
    import linuxkeys
    from PySide6.QtGui import QCursor
    return linuxkeys.pressed_pos() or QCursor.pos()


# ---- cifratura legata all'utente: senza, le voci segrete non vanno su disco ----

def dpapi_protect(data: bytes):
    return None


def dpapi_unprotect(data: bytes):
    return None


# ---- avvio automatico all'accesso ----

PACKAGE_CMD = "/usr/bin/dock-launcher"   # comando del pacchetto RPM


def _autostart_path() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "autostart", "dock-launcher.desktop")


def exec_quote(arg: str) -> str:
    # Regole di quotatura della chiave Exec
    for ch in ("\\", '"', "`", "$"):
        arg = arg.replace(ch, "\\" + ch)
    return '"' + arg.replace("\\", "\\\\").replace("%", "%%") + '"'


def autostart_command(script: str) -> str:
    if config.PACKAGED:
        return PACKAGE_CMD
    if getattr(sys, "frozen", False):
        return exec_quote(sys.executable)
    return exec_quote(sys.executable) + " " + exec_quote(os.path.abspath(script))


def autostart_get() -> bool:
    # Hidden=true: voce presente ma disattivata (plugin Avvio automatico)
    return os.path.exists(_autostart_path()) and not is_true(desktop_entry(_autostart_path()), "Hidden")


def autostart_refresh(script: str):
    # Dock installato dal pacchetto: una voce gia' attiva creata dai sorgenti deve
    # avviare il pacchetto, non la copia di prima
    if autostart_get() and desktop_entry(_autostart_path()).get("Exec") != autostart_command(script):
        autostart_set(True, script)


def autostart_set(on: bool, script: str) -> bool:
    path = _autostart_path()
    try:
        if on:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("[Desktop Entry]\nType=Application\nName=Dock Launcher\n"
                         f"Exec={autostart_command(script)}\nTerminal=false\n")
        elif os.path.exists(path):
            os.remove(path)
        log.info("avvio all'accesso %s", "attivato" if on else "disattivato")
        return True
    except OSError:
        log.exception("%s non scrivibile", path)
        return False
