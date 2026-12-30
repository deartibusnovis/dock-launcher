#!/usr/bin/env python
# File: version.py
#
# Versione del dock, schema MAJOR.MINOR.PATCH:
#   MINOR  ogni passo con funzioni nuove
#   PATCH  solo correzioni
# A ogni rilascio: aggiornare __version__ e CHANGELOG.md, poi tag "vX.Y.Z" e
# Release su GitHub (gh release create vX.Y.Z --notes-file ...).

import os
import re

__version__ = "0.19.0"


def display_version() -> str:
    # Versione da mostrare: un pacchetto di prova (installed-rpm "0.19.0~wip25-1")
    # diventa "0.19.0 wip25"; altrimenti __version__
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "installed-rpm")
    try:
        with open(path, encoding="utf-8") as fh:
            wip = re.search(r"~(wip\d+)", fh.read())
    except OSError:
        wip = None
    return f"{__version__} {wip[1]}" if wip else __version__
