#!/usr/bin/env python
# File: build.py
#
# Pacchetto di installazione del dock (v0.15.0).
#
#   .venv\Scripts\python.exe build.py            build completa
#   .venv\Scripts\python.exe build.py --no-setup solo la cartella impacchettata
#
# Passi:
#   1. icona dell'eseguibile (build\dock.ico), disegnata con Qt
#   2. PyInstaller in modalita' cartella (onedir, finestra senza console):
#      build\dist\DockLauncher\DockLauncher.exe con le risorse in _internal
#      (dock.example.json, plugins\). I moduli usati dai plugin si caricano a
#      runtime, quindi vanno dichiarati come hidden import: li ricavo dagli
#      import dei file in plugins\. Escluse le parti di Qt non usate
#      (WebEngine, PDF, QML/Quick, 3D...), che peserebbero centinaia di MB.
#   3. temi WhiteSur e Fluent3D copiati da %APPDATA%\dock\themes in
#      _internal\themes, piu' THIRD-PARTY.txt con licenze e fonti
#      (v0.17.4: un zip per tema + themes.json con gli SHA256, vedi themes.py)
#   4. Inno Setup (installer\dock.iss) -> build\DockLauncher-Setup-x.y.z.exe
#
# v0.17.0: inclusi anche i temi Papirus (GPL-3) e Twemoji (CC-BY 4.0).
# v0.15.1: LICENSE (MIT, il codice del dock) e licenses\ (testi completi delle
# licenze di terze parti, GPL-3 di WhiteSur compresa) nella cartella del
# programma; l'installer mostra la licenza MIT.
#   build.py --publish   dopo la build pubblica l'installer come Release anche
#                        nel repository pubblico PUBLIC_REPO (solo le Release),
#                        con le note del CHANGELOG.
#
# Requisiti solo su chi costruisce: pyinstaller nel venv, Inno Setup 6 (ISCC).

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
DIST = os.path.join(BUILD, "dist")
APP = os.path.join(DIST, "DockLauncher")
RES = os.path.join(APP, "_internal")
THEMES_SRC = os.path.join(os.environ.get("APPDATA", ""), "dock", "themes")
THEMES = ("WhiteSur", "Fluent3D", "Papirus", "Twemoji")
PUBLIC_REPO = "deartibusnovis/dock-launcher-releases"

EXCLUDE = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel",
    "PySide6.QtWebSockets", "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.QtQuickWidgets", "PySide6.QtQuick3D", "PySide6.QtQuickControls2", "PySide6.Qt3DCore",
    "PySide6.Qt3DRender", "PySide6.Qt3DExtras", "PySide6.Qt3DInput", "PySide6.Qt3DLogic", "PySide6.Qt3DAnimation",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtDesigner",
    "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtLocation",
    "PySide6.QtPositioning", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtSerialBus",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtStateMachine", "PySide6.QtTextToSpeech",
    "PySide6.QtHelp", "PySide6.QtUiTools", "PySide6.QtSpatialAudio", "PySide6.QtHttpServer",
    "tkinter", "unittest", "pydoc",
]

THIRD_PARTY = """Dock Launcher - componenti di terze parti
(testi completi delle licenze nella cartella "licenses")

WhiteSur icon theme
  Autore: Vince Liuice
  Licenza: GNU General Public License v3.0
  Sorgenti: https://github.com/vinceliuice/WhiteSur-icon-theme
  Incluse solo le icone SVG scalable delle categorie apps e places.

Fluent Emoji (stile 3D)
  Autore: Microsoft
  Licenza: MIT
  Sorgenti: https://github.com/microsoft/fluentui-emoji

Papirus icon theme
  Autori: Papirus Development Team
  Licenza: GNU General Public License v3.0
  Sorgenti: https://github.com/PapirusDevelopmentTeam/papirus-icon-theme
  Incluse solo le icone SVG 64x64 delle categorie apps e places.

Twemoji
  Autori: Twitter, Inc e altri contributori (manutenzione jdecked)
  Licenza grafica: CC-BY 4.0 (https://creativecommons.org/licenses/by/4.0/)
  Sorgenti: https://github.com/jdecked/twemoji
  Incluse le icone SVG con carnagione standard, file non modificati.

Qt for Python (PySide6) e Qt 6
  Licenza: GNU LGPL v3
  https://www.qt.io/qt-for-python

FFmpeg (backend multimediale di Qt)
  Licenza: GNU LGPL v2.1 o successiva
  https://ffmpeg.org

pywin32
  Licenza: PSF
  https://github.com/mhammond/pywin32
"""


def version() -> str:
    ns = {}
    with open(os.path.join(HERE, "version.py"), encoding="utf-8") as fh:
        exec(fh.read(), ns)
    return ns["__version__"]


def make_icon(path: str):
    # Barra arrotondata con tre icone, nei colori del dock
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath
    app = QGuiApplication.instance() or QGuiApplication([])
    img = QImage(256, 256, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    bar = QPainterPath()
    bar.addRoundedRect(QRectF(12, 150, 232, 82), 30, 30)
    g = QLinearGradient(0, 150, 0, 232)
    g.setColorAt(0, QColor(70, 70, 92, 235))
    g.setColorAt(1, QColor(30, 30, 44, 235))
    p.fillPath(bar, g)
    for i, col in enumerate(("#3d8bfd", "#ffb020", "#34c759")):
        tile = QPainterPath()
        x = 34 + i * 66
        h = 92 if i == 1 else 70
        tile.addRoundedRect(QRectF(x, 190 - h, 58, h), 16, 16)
        p.fillPath(tile, QColor(col))
    p.end()
    img.save(path, "ICO")
    del app


def plugin_imports() -> list:
    # Moduli importati dai plugin (caricati a runtime, invisibili a PyInstaller)
    mods = set()
    pdir = os.path.join(HERE, "plugins")
    for fn in os.listdir(pdir):
        if not fn.endswith(".py"):
            continue
        with open(os.path.join(pdir, fn), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                mods.add(n.module)
    return sorted(mods)


def pyinstaller(ico: str):
    sep = os.pathsep
    args = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
        "--name", "DockLauncher", "--icon", ico,
        "--distpath", DIST, "--workpath", os.path.join(BUILD, "work"), "--specpath", BUILD,
        "--add-data", f"{os.path.join(HERE, 'dock.example.json')}{sep}.",
        "--add-data", f"{os.path.join(HERE, 'plugins')}{sep}plugins",
        "--hidden-import", "PySide6.QtMultimedia", "--hidden-import", "PySide6.QtMultimediaWidgets",
        "--hidden-import", "win32com.client",
    ]
    for m in plugin_imports():
        args += ["--hidden-import", m]
    for m in EXCLUDE:
        args += ["--exclude-module", m]
    args.append(os.path.join(HERE, "dock_window.py"))
    subprocess.run(args, check=True, cwd=HERE)


def themes_sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_resources():
    pyc = os.path.join(RES, "plugins", "__pycache__")
    shutil.rmtree(pyc, ignore_errors=True)
    dst = os.path.join(RES, "themes")
    shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst, exist_ok=True)
    manifest = {}
    for t in THEMES:
        src = os.path.join(THEMES_SRC, t)
        if not os.path.exists(os.path.join(src, "index.json")):
            print(f"ATTENZIONE: tema {t} non trovato in {THEMES_SRC}, non incluso")
            continue
        # v0.17.4: un unico zip per tema (non compresso: ci pensa Inno Setup) e
        # SHA256 in themes.json; il dock lo estrae solo se e' cambiato
        zpath = os.path.join(dst, t + ".zip")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
            for root, _dirs, files in os.walk(src):
                for f in sorted(files):
                    full = os.path.join(root, f)
                    z.write(full, os.path.relpath(full, src))
        manifest[t] = themes_sha(zpath)
    with open(os.path.join(dst, "themes.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=1)
    with open(os.path.join(APP, "THIRD-PARTY.txt"), "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write(THIRD_PARTY)
    shutil.copyfile(os.path.join(HERE, "LICENSE"), os.path.join(APP, "LICENSE.txt"))
    shutil.copytree(os.path.join(HERE, "licenses"), os.path.join(APP, "licenses"), dirs_exist_ok=True)


def iscc() -> str:
    for base in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"),
                 os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
        p = os.path.join(base, "Inno Setup 6", "ISCC.exe")
        if os.path.exists(p):
            return p
    raise SystemExit("ISCC.exe non trovato: installare Inno Setup 6")


def setup(ver: str) -> str:
    subprocess.run([iscc(), "/Q", f"/DAppVersion={ver}", f"/DSourceDir={APP}", f"/DOutputDir={BUILD}",
                    f"/DIconFile={os.path.join(BUILD, 'dock.ico')}", os.path.join(HERE, "installer", "dock.iss")],
                   check=True)
    return os.path.join(BUILD, f"DockLauncher-Setup-{ver}.exe")


def notes(ver: str) -> str:
    # Sezione del CHANGELOG per la versione, senza il titolo
    with open(os.path.join(HERE, "CHANGELOG.md"), encoding="utf-8") as fh:
        text = fh.read()
    head = f"## v{ver}"
    a = text.find(head)
    if a < 0:
        return f"Dock Launcher {ver}"
    b = text.find("\n## v", a + len(head))
    return text[a:b if b > 0 else None].split("\n", 1)[1].strip()


def publish(ver: str, setup_exe: str):
    path = os.path.join(BUILD, "notes.md")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(notes(ver) + "\n\nInstallazione: scaricare DockLauncher-Setup-" + ver
                 + ".exe e avviarlo (Windows 10/11 64 bit, nessun permesso di amministratore).\n")
    subprocess.run(["gh", "release", "create", f"v{ver}", "--repo", PUBLIC_REPO, "--title", f"Dock Launcher {ver}",
                    "--notes-file", path, setup_exe], check=True)
    os.remove(path)


def size_mb(path: str) -> float:
    if os.path.isfile(path):
        return os.path.getsize(path) / 2**20
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs) / 2**20


def main() -> int:
    ver = version()
    os.makedirs(BUILD, exist_ok=True)
    ico = os.path.join(BUILD, "dock.ico")
    make_icon(ico)
    pyinstaller(ico)
    copy_resources()
    print(f"cartella: {APP} ({size_mb(APP):.0f} MB)")
    if "--no-setup" not in sys.argv:
        out = setup(ver)
        print(f"installer: {out} ({size_mb(out):.0f} MB)")
        if "--publish" in sys.argv:
            publish(ver, out)
            print(f"pubblicato su https://github.com/{PUBLIC_REPO}/releases/tag/v{ver}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
