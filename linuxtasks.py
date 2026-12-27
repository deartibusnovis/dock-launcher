#!/usr/bin/env python
# File: linuxtasks.py
#
# v0.19.0: versione Linux di tasks.py (app in esecuzione).
#
# Su Wayland un'applicazione non puo' elencare le finestre delle altre: per GNOME
# servira' un'estensione della Shell. Per ora nessuna app risulta aperta, quindi
# il dock non mostra i puntini e ogni clic avvia l'app.

import os


def norm(path: str) -> str:
    return os.path.normpath(path) if path else ""


def running_windows(all_desktops: bool = True) -> dict:
    return {}


def target_exe(path: str):
    return None


def activate(hwnds) -> bool:
    return False
