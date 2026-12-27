#!/usr/bin/env python
# File: themes.py
#
# Passo 8: temi di icone (per ora WhiteSur, stile macOS Big Sur, GPL-3,
# https://github.com/vinceliuice/WhiteSur-icon-theme).
#
# Installazione (una volta, dall'archivio zip del progetto):
#   .venv\Scripts\python.exe themes.py install C:\tmp\ws\whitesur.zip
# copia in %APPDATA%\dock\themes\WhiteSur\{apps,places} solo le icone SVG
# "scalable" e scrive index.json, che risolve anche i collegamenti simbolici
# del progetto (nello zip sono file di testo con il nome del file di arrivo).
#
# Uso dal dock:
#   current()                 tema attivo (None = icone di sistema)
#   set_current(nome)         impostato dal dock in base a settings["icon_theme"]
#   icon_for_exe(percorso)    SVG del tema per un eseguibile (tabella EXE_MAP,
#                             poi il nome del file, poi niente)
#   icon_named(nome, tipo)    SVG per nome icona ("folder", "web-browser"...)
#   search(testo)             (nome, percorso) per la scheda "Tema" del
#                             selettore di icone
#   default_browser_exe()     eseguibile associato ai .html (per gli URL)
#
# Passo 8b: Fluent Emoji 3D di Microsoft (MIT, github.com/microsoft/fluentui-emoji)
#   themes.py install-fluent
# scarica il set base (una icona per emoji, carnagione standard: circa 1.600
# PNG 256 px, 52 MB) in %APPDATA%\dock\themes\Fluent3D. E' un tema solo per
# il selettore di icone ("picker_only" nell'indice): non ha icone di app, quindi
# non compare tra i temi del dock.
#
# CLI: themes.py list | install ZIP [NOME] | install-fluent | find TESTO
#      | install-papirus [CARTELLA] | install-twemoji [CARTELLA]
#
# v0.17.0: altri due set.
#   Papirus (GPL-3, github.com/PapirusDevelopmentTeam/papirus-icon-theme):
#     tema completo per il dock, icone SVG 64x64 di apps e places. I
#     collegamenti simbolici del progetto, scaricati con git su Windows, sono
#     file di testo con il nome del file di arrivo (come nello zip di WhiteSur).
#   Twemoji (grafica CC-BY 4.0, github.com/jdecked/twemoji): solo per il
#     selettore, come Fluent3D. Una icona SVG per emoji, carnagione standard;
#     i nomi vengono da unicodedata (i file sono nominati per codepoint).
#   Senza CARTELLA entrambi scaricano con "git clone" sparse in C:\tmp.
#
# v0.15.0: oltre a %APPDATA%\dock\themes i temi si cercano anche tra le
# risorse del pacchetto di installazione (BUNDLED_DIR, cartella "themes"
# accanto ai moduli). A parita' di nome vince quello in %APPDATA%.
#
# v0.17.4: nel pacchetto ogni tema e' un unico zip (BUNDLED_DIR\<tema>.zip,
# con lo SHA256 in themes.json): l'installer scrive 4 file invece di ~11.000.
# All'avvio il dock estrae in EXTRACTED_DIR (%LOCALAPPDATA%\DockLauncher\themes)
# solo i temi il cui SHA256 e' diverso da quello salvato in <tema>\.sha256
# (pending_bundled / extract_bundled, in un thread). Ordine di ricerca dei
# temi: %APPDATA%\dock\themes, EXTRACTED_DIR, BUNDLED_DIR (vecchie cartelle).
# remap(percorso) porta le icone scelte quando i temi stavano in _internal\themes
# alla nuova posizione.

import ctypes
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
import logging
import hashlib
import os
import shutil
import subprocess
import sys
import time
import unicodedata
import zipfile
from ctypes import wintypes

from config import APP_DIR, RES_DIR, WINDOWS

log = logging.getLogger("dock.themes")

THEMES_DIR = os.path.join(APP_DIR, "themes")
BUNDLED_DIR = os.path.join(RES_DIR, "themes")
EXTRACTED_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or APP_DIR, "DockLauncher", "themes")
MANIFEST = os.path.join(BUNDLED_DIR, "themes.json")
SEARCH_DIRS = (THEMES_DIR, EXTRACTED_DIR, BUNDLED_DIR)
KINDS = ("apps", "places")
# Cartella di appoggio per i repository scaricati da install-papirus e install-twemoji
CLONE_DIR = r"C:\tmp" if WINDOWS else os.path.expanduser("~/.cache/dock-launcher")
FLUENT = "Fluent3D"
FLUENT_REPO = "microsoft/fluentui-emoji"
PAPIRUS = "Papirus"
PAPIRUS_REPO = "https://github.com/PapirusDevelopmentTeam/papirus-icon-theme.git"
TWEMOJI = "Twemoji"
TWEMOJI_REPO = "https://github.com/jdecked/twemoji.git"
SKIN_TONES = {"1f3fb", "1f3fc", "1f3fd", "1f3fe", "1f3ff"}

# Eseguibile (senza .exe, minuscolo) -> nomi icona candidati, in ordine
EXE_MAP = {
    "explorer": ["system-file-manager", "org.gnome.Nautilus", "file-manager"],
    "wt": ["utilities-terminal", "org.gnome.Terminal"],
    "windowsterminal": ["utilities-terminal", "org.gnome.Terminal"],
    "cmd": ["utilities-terminal", "org.gnome.Terminal"],
    "powershell": ["utilities-terminal", "org.gnome.Terminal"],
    "pwsh": ["utilities-terminal", "org.gnome.Terminal"],
    "notepad": ["accessories-text-editor", "text-editor", "org.gnome.TextEditor"],
    "notepad++": ["notepadqq", "accessories-text-editor", "text-editor"],
    "chrome": ["google-chrome", "chrome"],
    "msedge": ["microsoft-edge", "com.microsoft.Edge"],
    "firefox": ["firefox"],
    "brave": ["brave-browser", "brave"],
    "code": ["visual-studio-code", "code", "vscode"],
    "spotify": ["spotify", "Spotify"],
    "ms-teams": ["teams-for-linux", "microsoft-teams", "teams"],
    "teams": ["teams-for-linux", "microsoft-teams", "teams"],
    "thunderbird": ["thunderbird"],
    "signal": ["signal-desktop"],
    "olk": ["ms-outlook", "outlook", "mail-client", "internet-mail"],
    "outlook": ["ms-outlook", "outlook", "mail-client", "internet-mail"],
    "mstsc": ["preferences-desktop-remote-desktop", "remmina", "org.remmina.Remmina"],
    "xshell": ["utilities-terminal"],
    "calc": ["accessories-calculator", "org.gnome.Calculator"],
    "calculatorapp": ["accessories-calculator", "org.gnome.Calculator"],
    "taskmgr": ["utilities-system-monitor", "org.gnome.SystemMonitor"],
    "control": ["preferences-system", "systemsettings"],
    "systemsettings": ["preferences-system", "systemsettings"],
    "regedit": ["dconf-editor", "preferences-system"],
    "mspaint": ["kolourpaint", "org.kde.kolourpaint", "applications-graphics"],
    "steam": ["steam"],
    "vlc": ["vlc"],
    "obs64": ["com.obsproject.Studio", "obs"],
    "gimp": ["gimp"],
    "blender": ["blender"],
    "keepassxc": ["keepassxc", "org.keepassxc.KeePassXC"],
    "winscp": ["filezilla"],
    "putty": ["putty", "utilities-terminal"],
    "virtualbox": ["virtualbox"],
    "vmware": ["vmware-workstation", "vmware"],
    "whatsapp": ["whatsapp", "whatsapp-desktop"],
    "telegram": ["telegram", "org.telegram.desktop"],
    "discord": ["discord"],
    "zoom": ["zoom", "Zoom"],
    "winword": ["ms-word", "libreoffice-writer"],
    "excel": ["ms-excel", "libreoffice-calc"],
    "powerpnt": ["ms-powerpoint", "libreoffice-impress"],
    "onenote": ["ms-onenote", "libreoffice-draw"],
    "acrord32": ["acroread", "adobe-reader", "org.gnome.Evince"],
}

_current = None
_cache = {}   # nome tema -> indice caricato


def _root(name: str) -> str:
    # Cartella che contiene il tema: prima %APPDATA%, poi i temi estratti, poi il pacchetto
    for d in SEARCH_DIRS:
        if os.path.exists(os.path.join(d, name, "index.json")):
            return d
    return THEMES_DIR


def _index_path(name: str) -> str:
    return os.path.join(_root(name), name, "index.json")


def available(dock_only: bool = False) -> list:
    # dock_only: solo i temi con icone di app (esclude quelli per il selettore)
    names = set()
    for d in SEARCH_DIRS:
        if os.path.isdir(d):
            names.update(n for n in os.listdir(d) if os.path.exists(os.path.join(d, n, "index.json")))
    out = sorted(names)
    if dock_only:
        out = [d for d in out if not (_load(d) or {}).get("picker_only")]
    return out


# ---- v0.17.4: temi del pacchetto in zip ----

def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pending_bundled() -> list:
    # (nome, zip, sha256) dei temi del pacchetto da estrarre o aggiornare
    try:
        with open(MANIFEST, encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, ValueError):
        return []
    out = []
    for name, sha in sorted(manifest.items()):
        zpath = os.path.join(BUNDLED_DIR, name + ".zip")
        if not os.path.exists(zpath):
            continue
        try:
            with open(os.path.join(EXTRACTED_DIR, name, ".sha256"), encoding="ascii") as fh:
                if fh.read().strip() == sha:
                    continue
        except OSError:
            pass
        out.append((name, zpath, sha))
    return out


def _replace(src: str, dst: str, tries: int = 20):
    # Subito dopo l'estrazione di migliaia di file l'antivirus o l'indicizzazione
    # tengono aperti degli handle: os.replace fallisce con "Accesso negato".
    # Riprovo per qualche secondo prima di arrendermi.
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.5)


def extract_bundled(items) -> list:
    # Estrae in una cartella temporanea e poi la sostituisce a quella vecchia
    done = []
    for name, zpath, sha in items:
        dest = os.path.join(EXTRACTED_DIR, name)
        tmp, old = dest + ".tmp", dest + ".old"
        try:
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.rmtree(old, ignore_errors=True)
            with zipfile.ZipFile(zpath) as z:
                z.extractall(tmp)
            with open(os.path.join(tmp, ".sha256"), "w", encoding="ascii") as fh:
                fh.write(sha)
            if os.path.exists(dest):
                _replace(dest, old)
            _replace(tmp, dest)
            shutil.rmtree(old, ignore_errors=True)
            _cache.pop(name, None)
            done.append(name)
            log.info("tema %s estratto in %s", name, dest)
        except (OSError, zipfile.BadZipFile) as e:
            log.warning("estrazione del tema %s non riuscita: %s", name, e)
    return done


def remap(path: str) -> str:
    # Icona di un tema che prima stava in <programma>\_internal\themes
    if not path or os.path.exists(path):
        return path
    low = path.replace("/", "\\").lower()
    key = "\\_internal\\themes\\"
    i = low.find(key)
    if i < 0:
        return path
    cand = os.path.join(EXTRACTED_DIR, path.replace("/", "\\")[i + len(key):])
    return cand if os.path.exists(cand) else path


def _load(name: str):
    if name not in _cache:
        try:
            with open(_index_path(name), encoding="utf-8") as fh:
                _cache[name] = json.load(fh)
        except (OSError, ValueError):
            log.warning("tema %s non installato o illeggibile", name)
            _cache[name] = None
    return _cache[name]


def set_current(name):
    global _current
    _current = name if name and _load(name) else None


def current():
    return _current


def icon_named(name: str, kind: str = "apps", theme=None):
    idx = _load(theme or _current) if (theme or _current) else None
    if not idx:
        return None
    rel = idx.get(kind, {}).get(name)
    if rel is None:
        # Molti nomi esistono con maiuscole diverse
        low = name.lower()
        rel = next((v for k, v in idx.get(kind, {}).items() if k.lower() == low), None)
    if rel is None:
        return None
    t = theme or _current
    path = os.path.join(_root(t), t, kind, rel)
    return path if os.path.exists(path) else None


def icon_for_exe(exe: str):
    if not _current or not exe:
        return None
    stem = os.path.splitext(os.path.basename(exe))[0].lower()
    for name in EXE_MAP.get(stem, []) + [stem]:
        p = icon_named(name)
        if p:
            return p
    return None


def search(text: str, limit: int = 400, theme=None) -> list:
    t = theme or _current or (available()[0] if available() else None)
    idx = _load(t) if t else None
    if not idx:
        return []
    q = text.strip().lower()
    out = []
    for kind in [k for k, v in idx.items() if isinstance(v, dict)]:
        seen = set()
        for name, rel in sorted(idx.get(kind, {}).items()):
            if rel in seen or (q and q not in name.lower()):
                continue
            seen.add(rel)
            out.append((name, os.path.join(_root(t), t, kind, rel)))
            if len(out) >= limit:
                return out
    return out


# ---- browser predefinito (per l'icona degli URL) ----

def default_browser_exe():
    if not WINDOWS:
        import linuxapi
        return linuxapi.default_browser()
    try:
        shlwapi = ctypes.windll.shlwapi
    except AttributeError:
        return None
    size = wintypes.DWORD(1024)
    buf = ctypes.create_unicode_buffer(1024)
    # ASSOCF_NONE = 0, ASSOCSTR_EXECUTABLE = 2
    hr = shlwapi.AssocQueryStringW(0, 2, ".html", "open", buf, ctypes.byref(size))
    return buf.value if hr == 0 and buf.value else None


# ---- installazione dall'archivio del progetto ----

def install(zip_path: str, name: str = "WhiteSur") -> dict:
    dest = os.path.join(THEMES_DIR, name)
    counts = {}
    index = {}
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        root = names[0].split("/")[0]
        for kind in KINDS:
            kdir = os.path.join(dest, kind)
            os.makedirs(kdir, exist_ok=True)
            real = {}
            src_prefix = f"{root}/src/{kind}/scalable/"
            for n in names:
                if n.startswith(src_prefix) and n.endswith(".svg") and "/" not in n[len(src_prefix):]:
                    fname = n[len(src_prefix):]
                    with z.open(n) as fh, open(os.path.join(kdir, fname), "wb") as out:
                        out.write(fh.read())
                    real[fname[:-4]] = fname
            # Collegamenti: il contenuto e' il nome del file di destinazione
            links = {}
            link_prefix = f"{root}/links/{kind}/scalable/"
            for n in names:
                if n.startswith(link_prefix) and n.endswith(".svg") and "/" not in n[len(link_prefix):]:
                    info = z.getinfo(n)
                    if info.file_size > 300:
                        continue
                    target = z.read(n).decode("utf-8", "replace").strip()
                    links[n[len(link_prefix):][:-4]] = os.path.basename(target)
            mapping = dict(real)
            for alias, target in links.items():
                # Segue catene di collegamenti fino a un file reale
                seen = set()
                while target and target[:-4] not in real and target[:-4] in links and target not in seen:
                    seen.add(target)
                    target = links[target[:-4]]
                if target and target[:-4] in real:
                    mapping.setdefault(alias, real[target[:-4]])
            index[kind] = mapping
            counts[kind] = (len(real), len(mapping))
    with open(os.path.join(dest, "index.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(index, fh, ensure_ascii=False)
    _cache.pop(name, None)
    return counts


def install_fluent(workers: int = 8) -> int:
    # Elenco dei file dal ramo main, poi download in parallelo dei PNG 3D base
    api = f"https://api.github.com/repos/{FLUENT_REPO}/git/trees/main?recursive=1"
    with urllib.request.urlopen(api, timeout=60) as r:
        tree = json.load(r)["tree"]
    wanted = {}
    for t in tree:
        p = t["path"]
        if t["type"] != "blob" or not p.endswith(".png"):
            continue
        parts = p.split("/")
        # assets/<Nome>/3D/x.png  oppure  assets/<Nome>/Default/3D/x.png
        if len(parts) == 4 and parts[2] == "3D" or len(parts) == 5 and parts[2] == "Default" and parts[3] == "3D":
            wanted[parts[1]] = p
    dest = os.path.join(THEMES_DIR, FLUENT, "emoji")
    os.makedirs(dest, exist_ok=True)

    def fetch(item):
        name, path = item
        fname = name.replace(" ", "_").replace("/", "_") + ".png"
        out = os.path.join(dest, fname)
        if not os.path.exists(out):
            url = f"https://raw.githubusercontent.com/{FLUENT_REPO}/main/" + urllib.parse.quote(path)
            with urllib.request.urlopen(url, timeout=60) as r, open(out + ".tmp", "wb") as fh:
                fh.write(r.read())
            os.replace(out + ".tmp", out)
        return name, fname

    index = {}
    errors = 0
    with ThreadPoolExecutor(workers) as pool:
        for fut in [pool.submit(fetch, it) for it in sorted(wanted.items())]:
            try:
                name, fname = fut.result()
                index[name] = fname
            except Exception as e:  # una icona mancante non blocca le altre
                errors += 1
                log.warning("download fallito: %s", e)
    with open(os.path.join(THEMES_DIR, FLUENT, "index.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"picker_only": True, "emoji": index}, fh, ensure_ascii=False)
    _cache.pop(FLUENT, None)
    print(f"{FLUENT}: {len(index)} icone, {errors} errori")
    return 0 if not errors else 2


def _sparse_clone(repo: str, paths: list, dest: str) -> str:
    # Copia parziale del repository (solo le cartelle che servono)
    if os.path.isdir(os.path.join(dest, ".git")):
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    subprocess.run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", repo, dest], check=True)
    subprocess.run(["git", "-C", dest, "sparse-checkout", "set", *paths], check=True)
    return dest


def _link_target(path: str):
    # Collegamento simbolico: vero link oppure file di testo con il nome di arrivo
    if os.path.islink(path):
        return os.path.basename(os.readlink(path))
    if os.path.getsize(path) <= 300:
        with open(path, "rb") as fh:
            data = fh.read().strip()
        if data and not data.startswith(b"<"):
            return os.path.basename(data.decode("utf-8", "replace"))
    return None


def install_papirus(src: str = None, name: str = PAPIRUS) -> dict:
    src = src or _sparse_clone(PAPIRUS_REPO, ["Papirus/64x64/apps", "Papirus/64x64/places"],
                               os.path.join(CLONE_DIR, "papirus"))
    base = os.path.join(src, "Papirus", "64x64")
    dest = os.path.join(THEMES_DIR, name)
    index, counts = {}, {}
    for kind in KINDS:
        kdir = os.path.join(dest, kind)
        os.makedirs(kdir, exist_ok=True)
        real, links = {}, {}
        sdir = os.path.join(base, kind)
        for fname in sorted(os.listdir(sdir)):
            if not fname.endswith(".svg"):
                continue
            path = os.path.join(sdir, fname)
            target = _link_target(path)
            if target:
                links[fname[:-4]] = target
            else:
                shutil.copyfile(path, os.path.join(kdir, fname))
                real[fname[:-4]] = fname
        mapping = dict(real)
        for alias, target in links.items():
            seen = set()
            while target and target[:-4] not in real and target[:-4] in links and target not in seen:
                seen.add(target)
                target = links[target[:-4]]
            if target and target[:-4] in real:
                mapping.setdefault(alias, real[target[:-4]])
        index[kind] = mapping
        counts[kind] = (len(real), len(mapping))
    with open(os.path.join(dest, "index.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(index, fh, ensure_ascii=False)
    _cache.pop(name, None)
    return counts


def _emoji_name(stem: str) -> str:
    # "1f469-200d-1f4bb" -> "Woman Personal Computer"
    words = []
    for cp in stem.split("-"):
        if cp in ("200d", "fe0f", "20e3"):
            continue
        try:
            words.append(unicodedata.name(chr(int(cp, 16))))
        except (ValueError, TypeError):
            words.append(cp.upper())
    text = " ".join(words).replace("REGIONAL INDICATOR SYMBOL LETTER ", "")
    return text.capitalize() if text else stem


def install_twemoji(src: str = None) -> int:
    src = src or _sparse_clone(TWEMOJI_REPO, ["assets/svg"], os.path.join(CLONE_DIR, "twemoji"))
    sdir = os.path.join(src, "assets", "svg")
    dest = os.path.join(THEMES_DIR, TWEMOJI, "emoji")
    os.makedirs(dest, exist_ok=True)
    index = {}
    for fname in sorted(os.listdir(sdir)):
        stem = fname[:-4]
        if not fname.endswith(".svg") or SKIN_TONES & set(stem.split("-")):
            continue
        shutil.copyfile(os.path.join(sdir, fname), os.path.join(dest, fname))
        name = _emoji_name(stem)
        # Nomi doppi (es. varianti): aggiungo il codice
        index[name if name not in index else f"{name} ({stem})"] = fname
    with open(os.path.join(THEMES_DIR, TWEMOJI, "index.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"picker_only": True, "emoji": index}, fh, ensure_ascii=False)
    _cache.pop(TWEMOJI, None)
    print(f"{TWEMOJI}: {len(index)} icone")
    return 0


def main(argv) -> int:
    if len(argv) >= 2 and argv[0] == "install":
        name = argv[2] if len(argv) > 2 else "WhiteSur"
        for kind, (files, names) in install(argv[1], name).items():
            print(f"{name}/{kind}: {files} file SVG, {names} nomi")
        return 0
    if argv and argv[0] == "install-fluent":
        return install_fluent()
    if argv and argv[0] == "install-papirus":
        for kind, (files, names) in install_papirus(argv[1] if len(argv) > 1 else None).items():
            print(f"{PAPIRUS}/{kind}: {files} file SVG, {names} nomi")
        return 0
    if argv and argv[0] == "install-twemoji":
        return install_twemoji(argv[1] if len(argv) > 1 else None)
    if argv and argv[0] == "list":
        print("\n".join(available()) or "nessun tema installato")
        return 0
    if len(argv) >= 2 and argv[0] == "find":
        for n, p in search(argv[1], 50):
            print(n, "->", p)
        return 0
    print("uso: themes.py list | install ZIP [NOME] | install-fluent | install-papirus [CARTELLA]"
          " | install-twemoji [CARTELLA] | find TESTO")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
