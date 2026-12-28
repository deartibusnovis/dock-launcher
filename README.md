# Dock Launcher

Launcher a dock per Windows 10/11, in stile macOS: icone che si ingrandiscono al passaggio del mouse, cartelle a comparsa, plugin. Scritto in Python con PySide6.

*English summary below.*

Per usarlo basta l'installer, che si scarica da [dock-launcher-releases](https://github.com/deartibusnovis/dock-launcher-releases/releases/latest): non servono Python ne' permessi di amministratore. Questo repository contiene i sorgenti.

## Avvio dai sorgenti

```powershell
git clone https://github.com/deartibusnovis/dock-launcher.git
cd dock-launcher
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe dock_window.py
```

La configurazione sta in `%APPDATA%\dock\dock.json`; al primo avvio viene creata da `dock.example.json`. La variabile `DOCK_HOME` indica un'altra cartella, utile per le prove.

I temi di icone non sono nel repository: `themes.py` spiega come installarli.

### Linux (in lavorazione)

Provato su Fedora 45 con GNOME su Wayland; la barra usa XWayland.

Pacchetto RPM (usa Python e PySide6 di Fedora):

```bash
sudo dnf install ./dock-launcher-<versione>.noarch.rpm
python3 /usr/share/dock-launcher/gnome-extension/install.py
```

Il secondo comando attiva l'estensione di GNOME Shell: poi bisogna uscire dalla sessione e rientrare. Il dock installato cosi' controlla gli aggiornamenti e li installa chiedendo la password. Il pacchetto si costruisce con `python3 build_rpm.py`.

Dai sorgenti:

```bash
sudo dnf install git xcb-util-cursor
git clone https://github.com/deartibusnovis/dock-launcher.git
cd dock-launcher
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python dock_window.py
```

La configurazione sta in `~/.config/dock/dock.json`. I temi di icone si scaricano con `.venv/bin/python themes.py install-papirus` (oppure `install-fluent`, `install-twemoji`).

Per vedere le app aperte e usare le scorciatoie globali serve l'estensione di GNOME Shell inclusa; dopo il comando bisogna uscire dalla sessione e rientrare:

```bash
python3 gnome-extension/install.py
```

Per toglierla: `python3 gnome-extension/install.py --remove`.

## Pacchetto di installazione

Servono PyInstaller nel venv e Inno Setup 6. Il pacchetto include i temi installati in `%APPDATA%\dock\themes`.

```powershell
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\python.exe build.py
```

## Plugin

I plugin inclusi sono in `plugins/`; quelli personali vanno in `%APPDATA%\dock\plugins`. L'interfaccia e' descritta in `plugin_api.py`.

## English

Dock Launcher is a macOS-style dock for Windows 10/11, written in Python with PySide6. The user interface is in Italian. Download the installer from [dock-launcher-releases](https://github.com/deartibusnovis/dock-launcher-releases/releases/latest), or run it from source with the commands above.

## Licenza

Codice con licenza MIT, vedi [LICENSE](LICENSE). I testi delle licenze di terze parti sono in `licenses/`.

Creato da Roberto Agria.
