#!/usr/bin/env python
# File: tlb_import.py
#
# Passo 9: importazione delle cartelle di True Launch Bar nel dock.
#
# True Launch Bar tiene la barra come cartelle vere su disco:
#   toolbars\<Barra>\              un elemento per file o sottocartella
#   toolbars\<Barra>\tlbdata.xml   ordine degli elementi (<layout>), separatori
#                                  (item name="**") e <rest hidden="1"/> quando
#                                  gli elementi non elencati sono nascosti
#   <cartella>\setup.ini           [icon] icon=percorso,indice
#   <cartella>\namespace.fld       la cartella mostra un'altra cartella del disco
#                                  (collegamento shell: ne estraggo il percorso)
#
# Cosa importa: solo le cartelle visibili al primo livello della barra, con il
# loro ordine, la loro icona e tutto il contenuto (ricorsivo). Le cartelle con
# namespace.fld diventano cartelle dinamiche del dock (nodo file con live).
# .lnk ed .exe diventano applicazioni, il resto (.url compresi) file.
# I plugin e i collegamenti speciali al primo livello non si importano.
#
# Passo 9b: True Launch Bar verra' rimosso, quindi i file .lnk/.url/.exe delle
# cartelle importate vengono COPIATI in %APPDATA%\dock\links\<cartella>\...
# e i nodi puntano alle copie (scritte come %APPDATA%\dock\links\..., cosi' il
# dock.json resta valido anche su un altro profilo). Una nuova importazione
# svuota e ricrea links\ prima di copiare.
#
# Dove: le cartelle vanno in fondo al dock, dopo un separatore, prima degli
# eventuali plugin finali (come nella barra di True Launch Bar). Ogni nodo di
# primo livello creato ha source="tlb": rieseguendo lo script le cartelle
# importate prima vengono tolte e ricreate, il resto del dock non si tocca.
# Prima di scrivere salva una copia di dock.json (dock.json.bak-AAAAMMGG-HHMMSS).
# Il dock va chiuso prima: altrimenti al primo salvataggio riscriverebbe il file.
#
# Uso:
#   .venv\Scripts\python.exe tlb_import.py [cartella_barra] [--dry-run]
# senza cartella usa la barra "Default Toolbar" di TLB portatile trovata dal
# processo tlbHost.exe in esecuzione, oppure quella in %APPDATA%\Tordex.

import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import config

SKIP = {"desktop.ini", "setup.ini", "tlbdata.xml", "namespace.fld", "thumbs.db"}
LINKS_DIR = os.path.join(config.APP_DIR, "links")
LINKS_VAR = r"%APPDATA%\dock\links"
_bar_root = [""]   # cartella della barra, per i percorsi relativi delle copie


def copy_link(src: str) -> str:
    # Copia il collegamento sotto links\ e restituisce il percorso da salvare
    rel = os.path.relpath(src, _bar_root[0])
    dest = os.path.join(LINKS_DIR, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy2(src, dest)
    return os.path.join(LINKS_VAR, rel)


def find_toolbar() -> str:
    # Cartella di tlbHost.exe in esecuzione (versione portatile)
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "(Get-Process tlbHost -ErrorAction SilentlyContinue).Path"],
            capture_output=True, text=True, timeout=20).stdout.strip().splitlines()
    except (OSError, subprocess.SubprocessError):
        out = []
    candidates = [os.path.join(os.path.dirname(p), "toolbars", "Default Toolbar") for p in out if p]
    candidates.append(os.path.join(os.environ.get("APPDATA", ""), "Tordex", "True Launch Bar", "toolbars", "Default Toolbar"))
    for c in candidates:
        if os.path.isdir(c):
            return c
    raise SystemExit("barra di True Launch Bar non trovata: passa la cartella come argomento")


def layout(folder: str):
    # (nomi in ordine, separatori come "**", resto nascosto?)
    path = os.path.join(folder, "tlbdata.xml")
    if not os.path.exists(path):
        return [], False
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return [], False
    lay = root.find("./folder/layout")
    if lay is None:
        return [], False
    names = [i.get("name", "") for i in lay.findall("item")]
    rest = lay.find("rest")
    return names, rest is not None and rest.get("hidden") == "1"


def folder_icon(folder: str):
    ini = os.path.join(folder, "setup.ini")
    try:
        with open(ini, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.lower().startswith("icon="):
                    val = line.split("=", 1)[1].strip()
                    path, _, idx = val.rpartition(",")
                    if path and idx.strip().lstrip("-").isdigit():
                        return path, int(idx)
                    return val, 0
    except OSError:
        pass
    return "", 0


def namespace_target(folder: str):
    # Il .fld e' un collegamento shell: il percorso compare in chiaro (ANSI o UTF-16)
    fld = os.path.join(folder, "namespace.fld")
    if not os.path.exists(fld):
        return None
    data = open(fld, "rb").read()
    for text in (data.decode("latin-1"), data.decode("utf-16-le", errors="ignore")):
        for m in re.finditer(r"[A-Za-z]:\\[^\x00-\x1f\"<>|*?]+", text):
            p = m.group(0).rstrip("\\")
            if os.path.isdir(p):
                return p
    return None


def ordered_entries(folder: str):
    names, rest_hidden = layout(folder)
    present = {e.name: e for e in os.scandir(folder) if e.name.lower() not in SKIP}
    out = [present[n] for n in names if n in present]
    if not rest_hidden:
        listed = set(names)
        others = [e for e in present.values() if e.name not in listed]
        others.sort(key=lambda e: (not e.is_dir(), e.name.lower()))
        out += others
    return out


def node_for(entry) -> config.Node:
    if entry.is_dir():
        return folder_node(entry.path, entry.name)
    stem, ext = os.path.splitext(entry.name)
    ext = ext.lower()
    path = copy_link(entry.path)
    if ext in (".lnk", ".exe"):
        return config.Node(type="app", name=stem, path=path)
    if ext == ".url":
        return config.Node(type="file", name=stem, path=path)
    return config.Node(type="file", name=entry.name, path=path)


def folder_node(path: str, name: str) -> config.Node:
    icon, idx = folder_icon(path)
    target = namespace_target(path)
    if target:
        n = config.Node(type="file", name=name, path=target, live=True)
    else:
        n = config.Node(type="folder", name=name)
        for e in ordered_entries(path):
            if e.name.lower().endswith(".tlbplugin"):
                continue
            n.items.append(node_for(e))
    n.icon, n.icon_index = icon, idx
    return n


def count(nodes) -> tuple:
    folders = items = 0
    for n in nodes:
        if n.type == "folder":
            folders += 1
            f, i = count(n.items)
            folders += f
            items += i
        else:
            items += 1
    return folders, items


def main(argv) -> int:
    global LINKS_DIR
    dry = "--dry-run" in argv
    args = [a for a in argv if a != "--dry-run"]
    bar = args[0] if args else find_toolbar()
    print("barra:", bar)
    _bar_root[0] = bar
    if not dry:
        # Copie fresche: via quelle di una importazione precedente
        if os.path.isdir(LINKS_DIR):
            shutil.rmtree(LINKS_DIR)
    else:
        # In prova non si scrive niente: le copie vanno in una cartella temporanea
        import tempfile
        LINKS_DIR = tempfile.mkdtemp()

    names, _ = layout(bar)
    imported = []
    for name in names:
        p = os.path.join(bar, name)
        if name == "**" or not os.path.isdir(p):
            continue
        n = folder_node(p, name)
        n.source = "tlb"
        imported.append(n)
        kind = f"dinamica -> {n.path}" if n.live else "%d cartelle, %d elementi" % count(n.items)
        print(f"  {name}: {kind}  icona {n.icon},{n.icon_index}")

    cfg = config.load()
    old = [n for n in cfg.items if n.source == "tlb"]
    keep = [n for n in cfg.items if n.source != "tlb"]
    # Inserimento prima dei plugin finali; separatore solo se manca
    pos = len(keep)
    while pos > 0 and keep[pos - 1].type == "plugin":
        pos -= 1
    new = list(imported)
    if pos > 0 and keep[pos - 1].type != "separator":
        sep = config.Node(type="separator")
        sep.source = "tlb"
        new.insert(0, sep)
    cfg.items = keep[:pos] + new + keep[pos:]
    f, i = count(imported)
    print(f"totale: {len(imported)} cartelle di primo livello, {f} cartelle, {i} elementi; sostituiti {len(old)} nodi di una importazione precedente")
    if dry:
        print("prova: dock.json non modificato")
        return 0
    backup = cfg.path + time.strftime(".bak-%Y%m%d-%H%M%S")
    shutil.copy2(cfg.path, backup)
    cfg.save()
    print("salvato", cfg.path, "| copia:", backup)
    n_links = sum(len(f) for _, _, f in os.walk(LINKS_DIR))
    print(f"collegamenti copiati in {LINKS_DIR}: {n_links}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
