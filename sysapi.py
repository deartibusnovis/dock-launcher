#!/usr/bin/env python
# File: sysapi.py
#
# v0.19.0: scelta delle funzioni di sistema per la piattaforma in uso.
#
#   Windows  winapi.py      tasks.py
#   Linux    linuxapi.py    linuxtasks.py
#
# Le due coppie offrono le stesse funzioni. Il resto del codice importa sempre
# da qui e continua a chiamarle "winapi" e "tasks":
#   from sysapi import tasks, winapi

from config import WINDOWS

if WINDOWS:
    import tasks
    import winapi
else:
    import linuxapi as winapi
    import linuxtasks as tasks

__all__ = ["WINDOWS", "tasks", "winapi"]
