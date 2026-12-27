// Dock Launcher: finestre aperte per il dock.
//
// Su Wayland un'applicazione non vede le finestre delle altre. Questa estensione
// offre al dock, sul bus di sessione dell'utente, due soli metodi:
//   ListWindows()   JSON con le finestre, dalla piu' recente: id, app (file
//                   .desktop), pid, desktop attuale. I titoli non sono compresi.
//   Activate(ids)   porta davanti la piu' recente tra quelle indicate; se e'
//                   gia' in primo piano la riduce a icona.

import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const BUS_NAME = 'io.github.deartibusnovis.DockLauncher';
const BUS_PATH = '/io/github/deartibusnovis/DockLauncher';
const IFACE = `
<node>
  <interface name="${BUS_NAME}">
    <method name="ListWindows">
      <arg type="s" direction="out" name="windows"/>
    </method>
    <method name="Activate">
      <arg type="s" direction="in" name="ids"/>
      <arg type="b" direction="out" name="done"/>
    </method>
  </interface>
</node>`;

export default class DockLauncherExtension extends Extension {
    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, BUS_PATH);
        this._owner = Gio.bus_own_name_on_connection(
            Gio.DBus.session, BUS_NAME, Gio.BusNameOwnerFlags.NONE, null, null);
    }

    disable() {
        if (this._owner)
            Gio.bus_unown_name(this._owner);
        this._owner = 0;
        this._dbus?.unexport();
        this._dbus = null;
    }

    // Finestre delle applicazioni, dalla piu' recente
    _windows() {
        return global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null)
            .filter(w => !w.is_skip_taskbar());
    }

    ListWindows() {
        const tracker = Shell.WindowTracker.get_default();
        const current = global.workspace_manager.get_active_workspace();
        return JSON.stringify(this._windows().map(w => ({
            id: w.get_id(),
            app: tracker.get_window_app(w)?.get_id() ?? '',
            pid: w.get_pid(),
            current: w.located_on_workspace(current),
        })));
    }

    // ids: elenco JSON di id restituiti da ListWindows
    Activate(ids) {
        const wanted = new Set(JSON.parse(ids));
        const win = this._windows().find(w => wanted.has(w.get_id()));
        if (!win)
            return false;
        if (win.has_focus() && !win.minimized)
            win.minimize();
        else
            Main.activateWindow(win);
        return true;
    }
}
