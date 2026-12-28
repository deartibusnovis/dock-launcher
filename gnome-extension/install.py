#!/usr/bin/env python3
# File: gnome-extension/install.py
#
# Installa (o toglie) l'estensione di GNOME Shell che dice al dock quali app
# sono aperte e registra le scorciatoie globali. Solo per l'utente corrente, senza sudo.
#
#   python3 gnome-extension/install.py            installa e attiva
#   python3 gnome-extension/install.py --remove   disattiva e cancella
#
# Con il pacchetto RPM l'estensione e' gia' in /usr/share: qui si attiva soltanto,
# togliendo l'eventuale copia dell'utente, che avrebbe la precedenza.
#
# Su Wayland GNOME carica un'estensione nuova o aggiornata solo al prossimo
# accesso: dopo il comando bisogna uscire dalla sessione e rientrare.

import ast
import os
import shutil
import subprocess
import sys

UUID = "dock-launcher@deartibusnovis.github.io"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
DEST = os.path.join(DATA, "gnome-shell", "extensions", UUID)
SCHEMA, KEY = "org.gnome.shell", "enabled-extensions"


def enabled() -> list:
    out = subprocess.run(["gsettings", "get", SCHEMA, KEY], check=True, capture_output=True, text=True).stdout.strip()
    # Un elenco vuoto si presenta come "@as []"
    return ast.literal_eval(out.removeprefix("@as").strip())


def set_enabled(on: bool):
    # Le altre estensioni attive restano come sono
    cur = enabled()
    new = [u for u in cur if u != UUID] + ([UUID] if on else [])
    if new != cur:
        subprocess.run(["gsettings", "set", SCHEMA, KEY, str(new)], check=True)


def main(argv) -> int:
    if argv not in ([], ["--remove"]):
        print("uso: install.py [--remove]")
        return 1
    remove = bool(argv)
    packaged = not os.path.isdir(os.path.join(HERE, UUID))
    try:
        if os.path.isdir(DEST):
            shutil.rmtree(DEST)
        if not remove and not packaged:
            shutil.copytree(os.path.join(HERE, UUID), DEST)
        set_enabled(not remove)
    except (OSError, subprocess.CalledProcessError, ValueError, SyntaxError) as e:
        print("operazione non riuscita:", e)
        return 2
    print("estensione disattivata" if remove and packaged else "estensione rimossa" if remove
          else "estensione del pacchetto attivata" if packaged else "estensione installata in " + DEST)
    print("Esci dalla sessione e rientra per completare.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
