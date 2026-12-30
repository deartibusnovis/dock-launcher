#!/usr/bin/env python
# File: config.py
#
# Modello ad albero della configurazione del dock.
#
# Il dock e' una lista di nodi. Ogni nodo ha un "type":
#   - "app"    : eseguibile o collegamento (.exe, .lnk), campi path, args, cwd
#   - "file"   : file o cartella del filesystem aperto con l'associazione di Windows;
#                con "live": true su una cartella (passo 9, "cartella dinamica")
#                il clic apre il pannello con il contenuto attuale della cartella
#   - "url"    : indirizzo web aperto col browser predefinito
#   - "folder" : cartella del dock, contiene "items" (altri nodi, anche folder)
#   - "separator": separatore visivo, solo al primo livello
#   - "plugin" : elemento gestito da un plugin (passo 5): campo "plugin" con il
#                nome del plugin (es. "clipboard") e "config" con le sue opzioni
# Campo "source" (opzionale): chi ha creato il nodo, es. "tlb" per l'importazione
# da True Launch Bar (tlb_import.py lo usa per rifare l'importazione).
# Campi comuni: id (univoco, generato se manca), name, icon (opzionale, percorso
# di un .ico/.png/.exe da usare al posto dell'icona automatica).
# icon_index: indice dell'icona dentro un .exe/.dll/.icl indicato in "icon"
# (0 = prima icona); ignorato per le immagini.
#
# Le cartelle possono essere annidate senza limite di profondita'.
# I percorsi accettano variabili d'ambiente (%APPDATA%, %LOCALAPPDATA%, ...),
# espanse solo al momento dell'uso: nel JSON restano come scritte.
#
# Il file di configurazione vive in %APPDATA%\dock\dock.json, uno per PC.
# Al primo avvio viene creato copiando dock.example.json.
#
# Uso da riga di comando (per validare lo schema):
#   python config.py check [percorso_json]

import json
import logging
import os
import time
import shutil
import sys
import uuid
from dataclasses import dataclass, field
from typing import Iterator, Optional

TYPES = ("app", "file", "url", "folder", "separator", "plugin")
SCHEMA_VERSION = 1

log = logging.getLogger("dock.config")

WINDOWS = sys.platform == "win32"


def _config_base() -> str:
    # %APPDATA% su Windows, ~/.config (o XDG_CONFIG_HOME) su Linux
    if WINDOWS:
        return os.environ.get("APPDATA", os.path.expanduser("~"))
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


# v0.15.0: DOCK_HOME sostituisce %APPDATA%\dock (prove del pacchetto senza
# toccare la configurazione reale). FROZEN: dock impacchettato con PyInstaller;
# RES_DIR e' la cartella delle risorse incluse (esempio, plugin, temi).
APP_DIR = os.environ.get("DOCK_HOME") or os.path.join(_config_base(), "dock")
FROZEN = bool(getattr(sys, "frozen", False))
RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
# v0.19.0: dock installato dal pacchetto RPM (packaging/dock-launcher.spec)
PACKAGED = not WINDOWS and os.path.exists(os.path.join(RES_DIR, "installed-rpm"))
CONFIG_PATH = os.path.join(APP_DIR, "dock.json")
EXAMPLE_PATH = os.path.join(RES_DIR, "dock.example.json" if WINDOWS else "dock.example.linux.json")


class ConfigError(Exception):
    pass


def new_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class Node:
    type: str
    name: str = ""
    id: str = field(default_factory=new_id)
    path: str = ""
    args: str = ""
    cwd: str = ""
    url: str = ""
    icon: str = ""
    icon_index: int = 0
    plugin: str = ""
    config: dict = field(default_factory=dict)
    live: bool = False
    new_window: bool = False   # v0.17.5: il clic apre sempre una nuova istanza
    run_as_admin: bool = False # v0.18.0: avvia sempre come amministratore (verbo runas)
    added: float = 0.0         # v0.18.0: quando la voce e' entrata nel dock (epoch, 0 = non noto)
    uses: int = 0              # v0.18.0: numero di avvii dal dock
    last_used: float = 0.0     # v0.18.0: ultimo avvio dal dock (epoch)
    sort: str = ""             # v0.18.0, cartelle: "name|asc", "added|desc", "uses|desc", "recent|desc"
    keep_sorted: bool = False  # v0.18.0, cartelle: riapplica l'ordinamento a ogni modifica
    folders_first: bool = False  # v0.18.0, cartelle: sottocartelle in cima
    source: str = ""
    items: list = field(default_factory=list)

    @property
    def is_folder(self) -> bool:
        return self.type == "folder"

    @property
    def is_live(self) -> bool:
        # Cartella dinamica: nodo file con live su una cartella esistente
        return self.type == "file" and self.live and os.path.isdir(self.expanded("path"))

    def expanded(self, attr: str) -> str:
        # Valore di un campo con le variabili d'ambiente espanse
        return os.path.expandvars(getattr(self, attr) or "")

    def to_dict(self) -> dict:
        d = {"id": self.id, "type": self.type}
        if self.name:
            d["name"] = self.name
        for k in ("path", "args", "cwd", "url", "icon"):
            v = getattr(self, k)
            if v:
                d[k] = v
        if self.icon and self.icon_index:
            d["icon_index"] = self.icon_index
        if self.live:
            d["live"] = True
        if self.new_window:
            d["new_window"] = True
        if self.run_as_admin:
            d["run_as_admin"] = True
        if self.added:
            d["added"] = round(self.added, 1)
        if self.uses:
            d["uses"] = self.uses
        if self.last_used:
            d["last_used"] = round(self.last_used, 1)
        if self.is_folder:
            if self.sort:
                d["sort"] = self.sort
            if self.keep_sorted:
                d["keep_sorted"] = True
            if self.folders_first:
                d["folders_first"] = True
        if self.source:
            d["source"] = self.source
        if self.type == "plugin":
            d["plugin"] = self.plugin
            d["config"] = self.config
        if self.is_folder:
            d["items"] = [c.to_dict() for c in self.items]
        return d

    @classmethod
    def from_dict(cls, d: dict, where: str = "root") -> "Node":
        if not isinstance(d, dict):
            raise ConfigError(f"{where}: atteso un oggetto, trovato {type(d).__name__}")
        t = d.get("type")
        if t not in TYPES:
            raise ConfigError(f"{where}: type non valido {t!r} (ammessi: {', '.join(TYPES)})")
        node = cls(
            type=t,
            name=str(d.get("name", "")),
            id=str(d.get("id") or new_id()),
            path=str(d.get("path", "")),
            args=str(d.get("args", "")),
            cwd=str(d.get("cwd", "")),
            url=str(d.get("url", "")),
            icon=str(d.get("icon", "")),
            live=bool(d.get("live", False)),
            new_window=bool(d.get("new_window", False)),
            run_as_admin=bool(d.get("run_as_admin", False)),
            sort=str(d.get("sort", "")),
            keep_sorted=bool(d.get("keep_sorted", False)),
            folders_first=bool(d.get("folders_first", False)),
            source=str(d.get("source", "")),
        )
        try:
            node.added = float(d.get("added", 0) or 0)
            node.uses = int(d.get("uses", 0) or 0)
            node.last_used = float(d.get("last_used", 0) or 0)
        except (TypeError, ValueError):
            node.added, node.uses, node.last_used = 0.0, 0, 0.0
        try:
            node.icon_index = int(d.get("icon_index", 0))
        except (TypeError, ValueError):
            raise ConfigError(f"{where}/{node.name or node.id}: icon_index deve essere un intero")
        label = node.name or node.id
        if t in ("app", "file") and not node.path:
            raise ConfigError(f"{where}/{label}: il tipo {t} richiede path")
        if t == "plugin":
            node.plugin = str(d.get("plugin", ""))
            cfg = d.get("config", {})
            if not node.plugin:
                raise ConfigError(f"{where}/{label}: il tipo plugin richiede plugin")
            if not isinstance(cfg, dict):
                raise ConfigError(f"{where}/{label}: config deve essere un oggetto")
            node.config = cfg
        if t == "url" and not node.url:
            raise ConfigError(f"{where}/{label}: il tipo url richiede url")
        if t == "folder":
            items = d.get("items", [])
            if not isinstance(items, list):
                raise ConfigError(f"{where}/{label}: items deve essere una lista")
            node.items = [cls.from_dict(c, f"{where}/{label}") for c in items]
            if any(c.type == "separator" for c in node.items):
                raise ConfigError(f"{where}/{label}: separatori ammessi solo al primo livello")
        elif "items" in d:
            raise ConfigError(f"{where}/{label}: items ammesso solo nei folder")
        return node


# ---- v0.18.0: ordinamento delle cartelle ----
#
# sort = "<chiave>|<asc|desc>": name (nome, senza maiuscole), added (data di
# aggiunta; per le voci vecchie senza data uso la data di creazione del file
# a cui puntano), uses (numero di avvii), recent (ultimo avvio).

SORT_KEYS = ("name", "added", "uses", "recent")


def _added_of(n: "Node") -> float:
    if n.added:
        return n.added
    p = n.expanded("path")
    try:
        return os.path.getctime(p) if p else 0.0
    except OSError:
        return 0.0


def sort_folder(folder: "Node", sort: str = "") -> None:
    key, _, order = (sort or folder.sort or "name|asc").partition("|")
    desc = order == "desc"
    if key == "added":
        k = _added_of
    elif key == "uses":
        k = lambda n: n.uses
    elif key == "recent":
        k = lambda n: n.last_used
    else:
        k = lambda n: (n.name or "").casefold()
    items = sorted(folder.items, key=k, reverse=desc)
    if key != "name":
        # A parita' (es. mai usate) resta l'ordine per nome
        items = sorted(items, key=lambda n: (-k(n) if desc else k(n), (n.name or "").casefold()))
    if folder.folders_first:
        items = [n for n in items if n.is_folder] + [n for n in items if not n.is_folder]
    folder.items[:] = items


@dataclass
class DockConfig:
    items: list = field(default_factory=list)
    settings: dict = field(default_factory=dict)
    path: str = CONFIG_PATH
    stamp: tuple = ()     # v0.19.0: stato del file all'ultima lettura o scrittura

    # ---- navigazione ----

    def walk(self, nodes: Optional[list] = None, depth: int = 0) -> Iterator[tuple]:
        # Visita in profondita': restituisce (nodo, profondita', lista_padre)
        for n in self.items if nodes is None else nodes:
            yield n, depth, (self.items if nodes is None else nodes)
            if n.is_folder:
                yield from self.walk(n.items, depth + 1)

    def find(self, node_id: str) -> Optional[Node]:
        for n, _, _ in self.walk():
            if n.id == node_id:
                return n
        return None

    def parent_list(self, node_id: str) -> Optional[list]:
        for n, _, parent in self.walk():
            if n.id == node_id:
                return parent
        return None

    def breadcrumb(self, node_id: str) -> list:
        # Catena di folder dalla radice fino al nodo incluso
        def rec(nodes, trail):
            for n in nodes:
                if n.id == node_id:
                    return trail + [n]
                if n.is_folder:
                    r = rec(n.items, trail + [n])
                    if r:
                        return r
            return None
        return rec(self.items, []) or []

    # ---- modifiche ----

    def add(self, node: Node, folder_id: Optional[str] = None, index: Optional[int] = None) -> None:
        target = self._container(folder_id)
        if node.type == "separator" and folder_id is not None:
            raise ConfigError("separatori ammessi solo al primo livello")
        if not node.added:
            node.added = time.time()
        target.insert(len(target) if index is None else index, node)
        folder = self.find(folder_id) if folder_id else None
        if folder is not None and folder.keep_sorted:
            sort_folder(folder)

    def record_use(self, node: Node) -> bool:
        # v0.18.0: contatore d'uso; le cartelle "Mantieni ordinata" per uso si riordinano
        node.uses += 1
        node.last_used = time.time()
        trail = self.breadcrumb(node.id)
        parent = trail[-2] if len(trail) >= 2 else None
        if parent is not None and parent.keep_sorted and parent.sort.split("|")[0] in ("uses", "recent"):
            sort_folder(parent)
            return True
        return False

    def remove(self, node_id: str) -> Node:
        parent = self.parent_list(node_id)
        if parent is None:
            raise ConfigError(f"nodo {node_id} non trovato")
        node = next(n for n in parent if n.id == node_id)
        parent.remove(node)
        return node

    def move(self, node_id: str, folder_id: Optional[str] = None, index: Optional[int] = None) -> None:
        node = self.find(node_id)
        if node is None:
            raise ConfigError(f"nodo {node_id} non trovato")
        # Impedisce di spostare una cartella dentro se stessa o un suo discendente
        if folder_id is not None and node.is_folder:
            if any(n.id == node_id for n in self.breadcrumb(folder_id)):
                raise ConfigError("impossibile spostare una cartella dentro se stessa")
        self.remove(node_id)
        self.add(node, folder_id, index)

    def _container(self, folder_id: Optional[str]) -> list:
        if folder_id is None:
            return self.items
        f = self.find(folder_id)
        if f is None or not f.is_folder:
            raise ConfigError(f"cartella {folder_id} non trovata")
        return f.items

    # ---- persistenza ----

    def to_dict(self) -> dict:
        return {
            "version": SCHEMA_VERSION,
            "settings": self.settings,
            "items": [n.to_dict() for n in self.items],
        }

    def changed_on_disk(self) -> bool:
        # v0.19.0: vero se un altro programma ha riscritto dock.json dopo l'ultima
        # lettura o scrittura fatta da qui
        now = _stamp(self.path)
        return bool(self.stamp and now and now != self.stamp)

    def save(self, path: Optional[str] = None) -> None:
        # Scrittura atomica: file temporaneo poi rename, cosi' un crash non tronca il JSON
        path = path or self.path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if path == self.path and self.changed_on_disk():
            # Modifica da fuori non ancora riletta: non va persa senza traccia
            shutil.copy2(path, path + ".esterno.bak")
            log.warning("dock.json cambiato da un altro programma: copia in %s.esterno.bak", path)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(self.to_dict(), fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
        if path == self.path:
            self.stamp = _stamp(path)


# Impostazioni del dock (sezione "settings" di dock.json):
#   icon_size        lato delle icone a riposo, px
#   magnify          fattore di ingrandimento massimo al passaggio del mouse
#   magnify_enabled  ingrandimento stile macOS attivo
#   background       acrylic | blur | tint | transparent (materiale dello stile Vetro)
#   style            v0.18.1: glass (Vetro) | flat | gradient | minimal | mica | shelf
#                    (Ripiano 3D, solo dock in basso) | image (immagine a 9 fette)
#   style_opacity    opacita' del riempimento 0..100
#   style_radius     raggio degli angoli della barra, px
#   style_border_color / style_border_width   bordo ("" = automatico, 0 = nessuno)
#   style_shadow     ombra attorno alla barra
#   style_image / style_slice   immagine e margine fisso per lo stile Immagine
#   theme            dark | light | system (colore della tinta e delle etichette)
#   tint             low | medium | high (intensita' della tinta)
#   locked           posizione bloccata, niente trascinamento
#   topmost          sempre in primo piano
#   pos              posizione salvata: {"screen": nome, "fx": 0..1, "fy": 0..1,
#                    "edge": "bottom" | "top" | null} (centro della barra relativo
#                    all'area di lavoro; con edge la barra resta a filo di quel
#                    bordo qualunque sia la dimensione delle icone e fy e' ignorato);
#                    null = in basso al centro dello schermo principale
#   edge_gap         distanza dal bordo quando il dock e' agganciato, px
DEFAULT_SETTINGS = {
    "position": "bottom",
    "icon_size": 48,
    "magnify": 1.8,
    "autohide": False,
    "autohide_delay": 800,      # passo 7: ms senza mouse prima di nascondere
    "icon_theme": "",           # passo 8: tema di icone ("" = icone di sistema)
    "color_active": "",         # passo 9c: colore #AARRGGBB dello sfondo con il dock attivo ("" = da tema e tinta)
    "color_inactive": "",       # passo 9c: colore con il dock inattivo ("" = come quello attivo)
    "hover_open": False,        # passo 9d: apre le cartelle al passaggio del mouse
    "hover_open_delay": 400,    # passo 9d: ms di sosta prima dell'apertura
    "leave_close": False,       # passo 11: chiude i pannelli quando il mouse esce
    "leave_close_delay": 600,   # passo 11: ms fuori dal pannello prima della chiusura
    "magnify_enabled": True,
    "background": "acrylic",
    "style": "glass",           # v0.18.1: stile della barra (vedi sopra)
    "style_opacity": 100,       # v0.18.1: opacita' del riempimento, %
    "style_radius": 8,          # v0.18.1: raggio degli angoli, px
    "style_border_color": "",   # v0.18.1: "" = automatico dal tema
    "style_border_width": 1,    # v0.18.1: 0 = senza bordo
    "style_shadow": False,      # v0.18.1: ombra (non con Vetro sfocato e Mica)
    "style_image": "",          # v0.18.1: immagine dello stile Immagine
    "style_slice": 16,          # v0.18.1: margine fisso delle 9 fette, px
    "theme": "dark",
    "tint": "medium",
    "locked": False,
    "topmost": True,
    "pos": None,
    "edge_gap": 0,
    "show_running": True,       # passo 6: puntino sotto le app aperte
    "activate_running": True,   # passo 6: clic su app aperta = porta in primo piano
    "tray": True,               # passo 6: icona nell'area di notifica
    "running_all_desktops": True,  # passo 6: conta anche le finestre degli altri desktop virtuali
    "allow_multiple": False,    # v0.17.1: consente di avviare piu' copie del dock
    "update_check": True,       # v0.17.2: controlla le nuove versioni su GitHub
    "drop_links": "copy",       # v0.18.2: collegamenti trascinati: copy | move | ask
    "update_skip": "",          # v0.17.2: versione da non proporre piu'
    "update_last": 0,           # v0.17.2: ultimo controllo automatico (epoch)
}


def _stamp(path: str) -> tuple:
    try:
        st = os.stat(path)
    except OSError:
        return ()
    return st.st_mtime_ns, st.st_size, st.st_ino


def load(path: Optional[str] = None) -> DockConfig:
    path = path or CONFIG_PATH
    if not os.path.exists(path):
        if path != CONFIG_PATH or not os.path.exists(EXAMPLE_PATH):
            raise ConfigError(f"file non trovato: {path}")
        os.makedirs(APP_DIR, exist_ok=True)
        shutil.copyfile(EXAMPLE_PATH, path)
    stamp = _stamp(path)
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path}: JSON non valido alla riga {e.lineno}: {e.msg}") from e
    items = raw.get("items", [])
    if not isinstance(items, list):
        raise ConfigError("items di primo livello deve essere una lista")
    cfg = DockConfig(
        items=[Node.from_dict(d) for d in items],
        settings={**DEFAULT_SETTINGS, **raw.get("settings", {})},
        path=path,
        stamp=stamp,
    )
    if not WINDOWS:
        # v0.19.0: materiali di Windows non disponibili, uso quelli dipinti dal dock
        if cfg.settings["background"] in ("acrylic", "blur"):
            cfg.settings["background"] = "tint"
        if cfg.settings["style"] == "mica":
            cfg.settings["style"] = "flat"
    seen = set()
    for n, _, _ in cfg.walk():
        if n.id in seen:
            raise ConfigError(f"id duplicato: {n.id}")
        seen.add(n.id)
    return cfg


def _print_tree(cfg: DockConfig) -> None:
    marks = {"app": "[app]", "file": "[file]", "url": "[url]", "folder": "[dir]", "separator": "-----", "plugin": "[plug]"}
    for n, depth, _ in cfg.walk():
        target = n.path or n.url or n.plugin
        miss = ""
        if n.type == "app" and not os.path.exists(n.expanded("path")):
            miss = "  (percorso non trovato)"
        print(f"{'    ' * depth}{marks[n.type]} {n.name} {target}{miss}".rstrip())


def main(argv: list) -> int:
    if len(argv) < 2 or argv[1] != "check":
        print("uso: config.py check [percorso_json]")
        return 2
    path = argv[2] if len(argv) > 2 else None
    try:
        cfg = load(path)
    except ConfigError as e:
        print(f"ERRORE: {e}")
        return 1
    print(f"OK {cfg.path}")
    print(f"settings: {cfg.settings}")
    _print_tree(cfg)
    folders = sum(1 for n, _, _ in cfg.walk() if n.is_folder)
    depth = max((d for _, d, _ in cfg.walk()), default=0)
    print(f"nodi: {sum(1 for _ in cfg.walk())}, cartelle: {folders}, profondita' massima: {depth}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
