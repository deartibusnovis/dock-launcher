#!/usr/bin/env python
# File: winapi.py
#
# Chiamate Win32 usate dal dock, isolate qui per tenere pulito il resto.
#
#   enable_blur(hwnd, tint)   sfondo sfocato dietro la finestra (Acrylic su Win10/11)
#                             tramite SetWindowCompositionAttribute; tint e' ARGB
#   disable_blur(hwnd)        toglie lo sfondo sfocato (sfondo solo tinta o trasparente)
#   round_corners(hwnd)       angoli arrotondati nativi di Windows 11 (DWM)
#   shell_open(...)           apertura di app, file e URL via ShellExecuteW
#   icon_count(path)          numero di icone contenute in un .exe/.dll/.icl
#   extract_icon_bgra(...)    icona n-esima a una dimensione qualsiasi (fino a 256),
#                             come buffer BGRA premoltiplicato size*size*4
#   dpapi_protect/unprotect   cifratura legata all'utente Windows (DPAPI), usata
#                             per salvare su disco le voci dei password manager
#   autostart_get/set         avvio con Windows tramite la chiave Run dell'utente
#                             (HKCU, nessun privilegio amministrativo)
#
# Le funzioni non sollevano eccezioni se l'API manca (Windows vecchi):
# restituiscono False e il dock resta semplicemente senza effetto.

import ctypes
import logging
import os
import sys
from ctypes import wintypes

log = logging.getLogger("dock.winapi")

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi
shell32 = ctypes.windll.shell32

# ---- SetWindowCompositionAttribute (non documentata, stabile da Win10 1803) ----

# v0.19.0: funzioni che linuxapi.py non ha
HAS_BLUR = True
CAN_ELEVATE = True
HAS_HOTKEYS = True

ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
WCA_ACCENT_POLICY = 19


class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint),
        ("AnimationId", ctypes.c_int),
    ]


class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.c_void_p),
        ("SizeOfData", ctypes.c_size_t),
    ]


def disable_blur(hwnd: int) -> bool:
    # Toglie l'effetto: la finestra torna a mostrare solo cio' che dipinge Qt
    accent = ACCENT_POLICY()
    accent.AccentState = 0
    data = WINDOWCOMPOSITIONATTRIBDATA()
    data.Attribute = WCA_ACCENT_POLICY
    data.Data = ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p)
    data.SizeOfData = ctypes.sizeof(accent)
    try:
        return bool(user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data)))
    except (AttributeError, OSError):
        return False


def enable_blur(hwnd: int, tint: int = 0x40202020, acrylic: bool = True) -> bool:
    # tint in formato ARGB (0xAARRGGBB); l'API lo vuole ABGR, quindi scambio R e B
    a = (tint >> 24) & 0xFF
    r = (tint >> 16) & 0xFF
    g = (tint >> 8) & 0xFF
    b = tint & 0xFF
    abgr = (a << 24) | (b << 16) | (g << 8) | r
    accent = ACCENT_POLICY()
    accent.AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND if acrylic else ACCENT_ENABLE_BLURBEHIND
    accent.AccentFlags = 2  # applica il colore di tinta
    accent.GradientColor = abgr
    data = WINDOWCOMPOSITIONATTRIBDATA()
    data.Attribute = WCA_ACCENT_POLICY
    data.Data = ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p)
    data.SizeOfData = ctypes.sizeof(accent)
    try:
        fn = user32.SetWindowCompositionAttribute
        fn.argtypes = [wintypes.HWND, ctypes.POINTER(WINDOWCOMPOSITIONATTRIBDATA)]
        fn.restype = wintypes.BOOL
        ok = bool(fn(hwnd, ctypes.byref(data)))
    except (AttributeError, OSError) as e:
        log.warning("SetWindowCompositionAttribute non disponibile: %s", e)
        return False
    log.info("blur %s (acrylic=%s)", "attivo" if ok else "fallito", acrylic)
    return ok


# ---- DWM: angoli arrotondati (Windows 11) ----

DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1
DWMWCP_ROUND = 2


def round_corners(hwnd: int, on: bool = True) -> bool:
    # on=False: angoli squadrati (la forma la decide la maschera della finestra)
    pref = ctypes.c_int(DWMWCP_ROUND if on else DWMWCP_DONOTROUND)
    try:
        hr = dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), ctypes.sizeof(pref)
        )
    except OSError:
        return False
    return hr == 0


# v0.18.1: materiale di sistema di Windows 11 (Mica) tramite DWM
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMSBT_NONE = 1
DWMSBT_MAINWINDOW = 2       # Mica
DWMSBT_TRANSIENTWINDOW = 3  # Acrylic di sistema


class MARGINS(ctypes.Structure):
    _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]


def set_backdrop(hwnd: int, kind: int) -> bool:
    # Richiede Windows 11 22H2 o successivo; su versioni precedenti DWM rifiuta l'attributo
    val = ctypes.c_int(kind)
    try:
        if kind != DWMSBT_NONE:
            m = MARGINS(-1, -1, -1, -1)
            dwmapi.DwmExtendFrameIntoClientArea(wintypes.HWND(hwnd), ctypes.byref(m))
        hr = dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(val), ctypes.sizeof(val)
        )
    except OSError:
        return False
    if hr != 0:
        log.info("backdrop DWM %d non disponibile (hr=0x%08x)", kind, hr & 0xFFFFFFFF)
    return hr == 0


# ---- apertura di app, file, URL ----

SW_SHOWNORMAL = 1


def shell_open(target: str, args: str = "", cwd: str = "", admin: bool = False) -> bool:
    # ShellExecuteW restituisce un valore > 32 in caso di successo.
    # v0.18.0: admin=True usa il verbo "runas" (richiesta UAC di Windows)
    target = os.path.expandvars(target)
    args = os.path.expandvars(args) if args else None
    cwd = os.path.expandvars(cwd) if cwd else None
    rc = shell32.ShellExecuteW(None, "runas" if admin else "open", target, args, cwd, SW_SHOWNORMAL)
    ok = rc > 32
    if ok:
        log.info("aperto%s %s %s", " come amministratore" if admin else "", target, args or "")
    else:
        log.error("apertura fallita (%s) per %s", rc, target)
    return ok


def open_file(target: str) -> bool:
    return shell_open(target)


# ---- estrazione icone da .exe/.dll/.icl ----
#
# PrivateExtractIconsW permette di chiedere la dimensione esatta (256 px per le
# icone moderne), ExtractIconExW con indice -1 restituisce il numero di icone.
# L'HICON viene disegnato con DrawIconEx in una DIB a 32 bit; per le icone
# vecchie senza canale alfa la trasparenza si ricava dalla maschera.

gdi32 = ctypes.windll.gdi32

_vp = ctypes.c_void_p
user32.PrivateExtractIconsW.argtypes = [
    wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.POINTER(_vp), ctypes.POINTER(wintypes.UINT), wintypes.UINT, wintypes.UINT,
]
user32.PrivateExtractIconsW.restype = wintypes.UINT
user32.DrawIconEx.argtypes = [_vp, ctypes.c_int, ctypes.c_int, _vp, ctypes.c_int, ctypes.c_int, wintypes.UINT, _vp, wintypes.UINT]
user32.DrawIconEx.restype = wintypes.BOOL
user32.DestroyIcon.argtypes = [_vp]
shell32.ExtractIconExW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, _vp, _vp, wintypes.UINT]
shell32.ExtractIconExW.restype = wintypes.UINT
gdi32.CreateCompatibleDC.argtypes = [_vp]
gdi32.CreateCompatibleDC.restype = _vp
gdi32.CreateDIBSection.argtypes = [_vp, _vp, wintypes.UINT, ctypes.POINTER(_vp), _vp, wintypes.DWORD]
gdi32.CreateDIBSection.restype = _vp
gdi32.SelectObject.argtypes = [_vp, _vp]
gdi32.SelectObject.restype = _vp
gdi32.DeleteObject.argtypes = [_vp]
gdi32.DeleteDC.argtypes = [_vp]

DI_MASK = 0x1
DI_NORMAL = 0x3


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
    ]


def icon_count(path: str) -> int:
    n = shell32.ExtractIconExW(os.path.expandvars(path), -1, None, None, 0)
    return 0 if n in (0, 0xFFFFFFFF) else int(n)


def _render_hicon(hicon, size: int, flags: int) -> bytes:
    hdc = gdi32.CreateCompatibleDC(None)
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = size
    bmi.biHeight = -size  # dall'alto in basso
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bits = _vp()
    hbmp = gdi32.CreateDIBSection(hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    old = gdi32.SelectObject(hdc, hbmp)
    try:
        user32.DrawIconEx(hdc, 0, 0, hicon, size, size, 0, None, flags)
        return ctypes.string_at(bits, size * size * 4)
    finally:
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc)


def extract_icon_bgra(path: str, index: int, size: int):
    hicon = _vp()
    iid = wintypes.UINT()
    n = user32.PrivateExtractIconsW(os.path.expandvars(path), index, size, size,
                                    ctypes.byref(hicon), ctypes.byref(iid), 1, 0)
    if n in (0, 0xFFFFFFFF) or not hicon.value:
        return None
    try:
        buf = bytearray(_render_hicon(hicon, size, DI_NORMAL))
        if not any(buf[3::4]):
            # Icona senza alfa: opaco dove la maschera e' nera, trasparente dove e' bianca
            mask = _render_hicon(hicon, size, DI_MASK)
            for i in range(0, len(buf), 4):
                if mask[i]:
                    buf[i:i + 4] = b"\x00\x00\x00\x00"
                else:
                    buf[i + 3] = 255
        return bytes(buf)
    finally:
        user32.DestroyIcon(hicon)


# ---- focus e tastiera (plugin clipboard) ----
#
#   set_noactivate(hwnd)       la finestra non ruba il focus quando la si clicca
#                              (il dock lascia attiva l'applicazione in uso)
#   foreground_window()        finestra attiva in questo momento
#   focus_window(hwnd)         riporta in primo piano una finestra
#   send_ctrl_v()              simula Ctrl+V nella finestra attiva
#   register_hotkey(...)       scorciatoia globale (RegisterHotKey), WM_HOTKEY = 0x0312

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
VK_CONTROL = 0x11
KEYEVENTF_KEYUP = 0x2

user32.GetWindowLongPtrW.argtypes = [_vp, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [_vp, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetForegroundWindow.restype = _vp
user32.SetForegroundWindow.argtypes = [_vp]
user32.GetWindowThreadProcessId.argtypes = [_vp, ctypes.POINTER(wintypes.DWORD)]
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.BringWindowToTop.argtypes = [_vp]
user32.SetFocus.argtypes = [_vp]
user32.RegisterHotKey.argtypes = [_vp, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [_vp, ctypes.c_int]
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]


def set_noactivate(hwnd: int):
    style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)


def foreground_window():
    return user32.GetForegroundWindow()


def focus_window(hwnd) -> bool:
    return bool(hwnd) and bool(user32.SetForegroundWindow(hwnd))


user32.SetWindowPos.argtypes = [_vp, _vp, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL


def set_topmost(hwnd) -> bool:
    # v0.12.1: porta una finestra (dialoghi del dock) sopra le finestre "sempre in
    # primo piano", cioe' sopra dock e pannelli, senza spostarla ne' ridimensionarla
    if not hwnd:
        return False
    HWND_TOPMOST, SWP_NOSIZE, SWP_NOMOVE, SWP_SHOWWINDOW = -1, 0x1, 0x2, 0x40
    return bool(user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW))


def force_foreground(hwnd) -> bool:
    # Passo 9b: il dock non e' mai attivo (NOACTIVATE), quindi Windows puo'
    # rifiutare SetForegroundWindow ai suoi pannelli. Se succede aggancio la
    # coda di input della finestra in primo piano e riprovo.
    if not hwnd:
        return False
    if user32.SetForegroundWindow(hwnd) and user32.GetForegroundWindow() == hwnd:
        return True
    fg = user32.GetForegroundWindow()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    me = ctypes.windll.kernel32.GetCurrentThreadId()
    if not fg_tid or fg_tid == me:
        return bool(user32.SetForegroundWindow(hwnd))
    user32.AttachThreadInput(me, fg_tid, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        user32.AttachThreadInput(me, fg_tid, False)
    return user32.GetForegroundWindow() == hwnd


def send_ctrl_v():
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(0x56, 0, 0, 0)
    user32.keybd_event(0x56, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def parse_hotkey(text: str):
    # "Ctrl+Shift+V" -> (modificatori, virtual key); None se non valida
    mods, vk = 0, None
    for part in [p.strip().lower() for p in text.split("+") if p.strip()]:
        if part in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part == "alt":
            mods |= MOD_ALT
        elif part in ("win", "super"):
            mods |= MOD_WIN
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            vk = 0x6F + int(part[1:])
        else:
            return None
    return (mods | MOD_NOREPEAT, vk) if vk is not None and mods else None


def register_hotkey(hwnd, hotkey_id: int, text: str) -> bool:
    parsed = parse_hotkey(text)
    if parsed is None:
        log.warning("scorciatoia non valida: %s", text)
        return False
    ok = bool(user32.RegisterHotKey(hwnd, hotkey_id, parsed[0], parsed[1]))
    if not ok:
        log.warning("scorciatoia %s gia' usata da un'altra applicazione", text)
    return ok


def unregister_hotkey(hwnd, hotkey_id: int):
    user32.UnregisterHotKey(hwnd, hotkey_id)


def cursor_pos():
    from PySide6.QtGui import QCursor
    return QCursor.pos()


# ---- DPAPI: cifratura legata all'account Windows corrente ----
# Solo lo stesso utente sullo stesso PC puo' decifrare: copiare il file della
# cronologia su un'altra macchina o leggerlo con un altro account non basta.

class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob_in(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _blob_out(blob) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def dpapi_protect(data: bytes):
    src, _keep = _blob_in(data)
    out = _Blob()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x1
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), "dock-clipboard", None, None, None, 0x1, ctypes.byref(out)):
        log.warning("CryptProtectData fallita: %d", ctypes.GetLastError())
        return None
    return _blob_out(out)


def dpapi_unprotect(data: bytes):
    src, _keep = _blob_in(data)
    out = _Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):
        log.warning("CryptUnprotectData fallita: %d", ctypes.GetLastError())
        return None
    return _blob_out(out)


# ---- avvio automatico all'accesso (HKCU\...\Run) ----

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "DockLauncher"


def autostart_command(script: str) -> str:
    # v0.15.0: dock impacchettato, basta l'eseguibile
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    # Sempre pythonw.exe, cosi' all'accesso non si apre una console
    exe = sys.executable
    if os.path.basename(exe).lower() == "python.exe":
        alt = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(alt):
            exe = alt
    return f'"{exe}" "{os.path.abspath(script)}"'


def autostart_get() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def autostart_set(on: bool, script: str) -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, autostart_command(script))
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError:
                    pass
        log.info("avvio con Windows %s", "attivato" if on else "disattivato")
        return True
    except OSError:
        log.exception("chiave Run non scrivibile")
        return False
