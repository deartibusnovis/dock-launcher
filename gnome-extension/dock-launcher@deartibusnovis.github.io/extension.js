// Dock Launcher: finestre aperte e scorciatoie globali per il dock.
//
// Su Wayland un'applicazione non vede le finestre delle altre e riceve i tasti solo
// quando ha il focus. Questa estensione offre al dock, sul bus di sessione
// dell'utente:
//   ListWindows()   JSON con le finestre, dalla piu' recente: id, app (file
//                   .desktop), pid, desktop attuale. I titoli non sono compresi.
//   Activate(ids)   porta davanti la piu' recente tra quelle indicate; se e'
//                   gia' in primo piano la riduce a icona.
//   Grab(tasti)     riserva una combinazione, es. "<Control><Shift>v": deve
//                   contenere Ctrl, Alt o Super (o essere un tasto funzione), cosi'
//                   non serve a leggere cio' che si scrive. False se e' gia' in uso.
//   Ungrab(tasti)   la libera; succede da solo quando il programma si chiude.
//   Pointer()       posizione del mouse (0..1 sull'insieme degli schermi), solo per
//                   chi ha riservato dei tasti; serve al log dell'autohide.
//   Pressed         segnale inviato solo a chi ha riservato i tasti, con la
//                   posizione del mouse (0..1 sull'insieme degli schermi).

import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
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
    <method name="Grab">
      <arg type="s" direction="in" name="keys"/>
      <arg type="b" direction="out" name="done"/>
    </method>
    <method name="Ungrab">
      <arg type="s" direction="in" name="keys"/>
      <arg type="b" direction="out" name="done"/>
    </method>
    <method name="Pointer">
      <arg type="d" direction="out" name="x"/>
      <arg type="d" direction="out" name="y"/>
    </method>
    <signal name="Pressed">
      <arg type="s" name="keys"/>
      <arg type="d" name="x"/>
      <arg type="d" name="y"/>
    </signal>
  </interface>
</node>`;

export default class DockLauncherExtension extends Extension {
    enable() {
        this._grabs = new Map();      // azione di Mutter -> {keys, sender}
        this._watches = new Map();    // programma -> controllo che sia ancora vivo
        this._activated = global.display.connect('accelerator-activated',
            (_display, action) => this._onPressed(action));
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, BUS_PATH);
        this._owner = Gio.bus_own_name_on_connection(
            Gio.DBus.session, BUS_NAME, Gio.BusNameOwnerFlags.NONE, null, null);
    }

    disable() {
        global.display.disconnect(this._activated);
        for (const sender of [...this._watches.keys()])
            this._forget(sender);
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

    // ---- scorciatoie ----

    GrabAsync([keys], invocation) {
        const sender = invocation.get_sender();
        invocation.return_value(new GLib.Variant('(b)', [this._grab(keys, sender)]));
    }

    UngrabAsync([keys], invocation) {
        const sender = invocation.get_sender();
        let done = false;
        for (const [action, g] of [...this._grabs]) {
            if (g.sender === sender && g.keys === keys) {
                this._release(action);
                done = true;
            }
        }
        invocation.return_value(new GLib.Variant('(b)', [done]));
    }

    PointerAsync(_args, invocation) {
        if (!this._watches.has(invocation.get_sender())) {
            invocation.return_dbus_error(`${BUS_NAME}.Error`, 'nessuna scorciatoia riservata');
            return;
        }
        const [x, y] = global.get_pointer();
        invocation.return_value(new GLib.Variant('(dd)', [x / global.stage.width, y / global.stage.height]));
    }

    _grab(keys, sender) {
        if (!/<(Control|Alt|Super)>/.test(keys) && !/^(<Shift>)?F\d{1,2}$/.test(keys))
            return false;
        for (const g of this._grabs.values()) {
            if (g.sender === sender && g.keys === keys)
                return true;
        }
        const action = global.display.grab_accelerator(keys, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT);
        if (action === Meta.KeyBindingAction.NONE)
            return false;
        Main.wm.allowKeybinding(Meta.external_binding_name_for_action(action), Shell.ActionMode.NORMAL);
        this._grabs.set(action, {keys, sender});
        if (!this._watches.has(sender)) {
            this._watches.set(sender, Gio.bus_watch_name(Gio.BusType.SESSION, sender,
                Gio.BusNameWatcherFlags.NONE, null, () => this._forget(sender)));
        }
        return true;
    }

    _release(action) {
        const name = Meta.external_binding_name_for_action(action);
        if (global.display.ungrab_accelerator(action))
            Main.wm.allowKeybinding(name, Shell.ActionMode.NONE);
        this._grabs.delete(action);
    }

    _forget(sender) {
        for (const [action, g] of [...this._grabs]) {
            if (g.sender === sender)
                this._release(action);
        }
        Gio.bus_unwatch_name(this._watches.get(sender));
        this._watches.delete(sender);
    }

    _onPressed(action) {
        const g = this._grabs.get(action);
        if (!g)
            return;
        const [x, y] = global.get_pointer();
        Gio.DBus.session.emit_signal(g.sender, BUS_PATH, BUS_NAME, 'Pressed',
            new GLib.Variant('(sdd)', [g.keys, x / global.stage.width, y / global.stage.height]));
    }
}
