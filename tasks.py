#!/usr/bin/env python
# File: tasks.py
#
# Passo 6: app in esecuzione.
#
#   running_windows()     finestre principali visibili, raggruppate per percorso
#                         dell'eseguibile (minuscolo e normalizzato). Valgono le
#                         stesse regole della barra delle applicazioni: finestra
#                         visibile, con titolo, senza proprietario, non di tipo
#                         tool e non "cloaked" (le app UWP nascoste, i desktop
#                         virtuali non attivi).
#                         Correzione: con all_desktops=True (predefinito nel dock)
#                         valgono anche le finestre degli altri desktop virtuali;
#                         si scartano solo quelle nascoste dall'app stessa.
#   target_exe(path)      eseguibile reale di un elemento del dock: per un .exe
#                         il percorso stesso, per un .lnk la destinazione del
#                         collegamento; None se non e' un eseguibile (bat, url...)
#   activate(hwnds)       porta in primo piano la finestra piu' recente; se e'
#                         gia' in primo piano la riduce a icona, come fa la
#                         barra delle applicazioni.
#
# Limite noto: le app UWP/Store girano dentro ApplicationFrameHost.exe e non
# corrispondono al loro collegamento, quindi restano senza indicatore.

import ctypes
import logging
import os
from ctypes import wintypes

from PySide6.QtCore import QFileInfo

log = logging.getLogger("dock.tasks")

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi

_vp = ctypes.c_void_p
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, _vp, _vp)
user32.EnumWindows.argtypes = [EnumWindowsProc, _vp]
user32.IsWindowVisible.argtypes = [_vp]
user32.IsIconic.argtypes = [_vp]
user32.GetWindow.argtypes = [_vp, wintypes.UINT]
user32.GetWindow.restype = _vp
user32.GetWindowTextLengthW.argtypes = [_vp]
user32.GetWindowThreadProcessId.argtypes = [_vp, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowLongPtrW.argtypes = [_vp, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.ShowWindow.argtypes = [_vp, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [_vp]
user32.GetForegroundWindow.restype = _vp
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.BringWindowToTop.argtypes = [_vp]
kernel32.OpenProcess.restype = _vp
kernel32.QueryFullProcessImageNameW.argtypes = [_vp, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [_vp]
dwmapi.DwmGetWindowAttribute.argtypes = [_vp, wintypes.DWORD, _vp, wintypes.DWORD]

GW_OWNER = 4
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
DWMWA_CLOAKED = 14
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW_RESTORE = 9
SW_MINIMIZE = 6

_exe_cache = {}   # pid -> percorso eseguibile (minuscolo)
# Alias -> nome del processo reale (il confronto poi ripiega sul solo nome file)
EXE_ALIASES = {"wt.exe": "windowsterminal.exe"}


def norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path)) if path else ""


def _exe_of_pid(pid: int) -> str:
    if pid in _exe_cache:
        return _exe_cache[pid]
    exe = ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if h:
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                exe = norm(buf.value)
        finally:
            kernel32.CloseHandle(h)
    if len(_exe_cache) > 2000:
        _exe_cache.clear()
    _exe_cache[pid] = exe
    return exe


DWM_CLOAKED_APP = 0x1      # nascosta dall'app (frame UWP sospesi)
DWM_CLOAKED_SHELL = 0x2    # nascosta dalla shell (altro desktop virtuale)


def _cloaked(hwnd, all_desktops: bool = False) -> bool:
    val = wintypes.DWORD(0)
    ok = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val)) == 0
    if not ok or val.value == 0:
        return False
    if all_desktops:
        return bool(val.value & DWM_CLOAKED_APP)
    return True


def running_windows(all_desktops: bool = True) -> dict:
    # Ordine di EnumWindows = ordine Z: la prima finestra di ogni exe e' la piu' recente
    found = {}

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        if user32.GetWindow(hwnd, GW_OWNER) and not ex & WS_EX_APPWINDOW:
            return True
        if ex & WS_EX_TOOLWINDOW or _cloaked(hwnd, all_desktops):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = _exe_of_pid(pid.value)
        if exe:
            found.setdefault(exe, []).append(hwnd)
        return True

    try:
        user32.EnumWindows(EnumWindowsProc(cb), None)
    except OSError:
        log.exception("EnumWindows fallita")
    return found


def target_exe(path: str):
    if not path:
        return None
    p = os.path.expandvars(path)   # i percorsi del dock possono contenere %windir% e simili
    if p.lower().endswith(".lnk"):
        # Qt su Windows tratta i .lnk come collegamenti simbolici
        p = QFileInfo(p).symLinkTarget()
    if not (p and p.lower().endswith(".exe")):
        return None
    exe = norm(p)
    # Alias di esecuzione delle app Store: il processo vero ha un altro nome
    real = EXE_ALIASES.get(os.path.basename(exe))
    return os.path.join(os.path.dirname(exe), real) if real else exe


def activate(hwnds) -> bool:
    if not hwnds:
        return False
    hwnd = hwnds[0]
    if user32.GetForegroundWindow() == hwnd and not user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        return True
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Il clic sul dock conta come ultimo input, di solito basta; altrimenti
    # aggancio la coda di input della finestra in primo piano e riprovo
    if user32.SetForegroundWindow(hwnd):
        return True
    fg = user32.GetForegroundWindow()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    me = kernel32.GetCurrentThreadId()
    if fg_tid and fg_tid != me:
        user32.AttachThreadInput(me, fg_tid, True)
        try:
            user32.BringWindowToTop(hwnd)
            return bool(user32.SetForegroundWindow(hwnd))
        finally:
            user32.AttachThreadInput(me, fg_tid, False)
    return False
