#!/usr/bin/env python
# File: version.py
#
# Versione del dock, schema MAJOR.MINOR.PATCH:
#   MINOR  ogni passo con funzioni nuove
#   PATCH  solo correzioni
# A ogni rilascio: aggiornare __version__ e CHANGELOG.md, poi tag "vX.Y.Z" e
# Release su GitHub (gh release create vX.Y.Z --notes-file ...).

__version__ = "0.18.2"
