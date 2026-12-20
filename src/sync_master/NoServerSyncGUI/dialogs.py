import os

from gi.repository import Adw, Gio, GLib, Gtk
from noserversync.synclib import CONFIG_DEVICES_KEY_NAME, DEVICE_TYPES, DEVICE_DIRECTIONS

OK = "ok"


# Folder choosers waiting for an answer: held here until GTK calls back, so
# Python never frees one that is still on screen.
_PENDING = set()


def choose_folder(parent, on_chosen, initial_folder=None, title="Select Folder"):
    """Ask for a folder; `on_chosen(path)` runs only if the user picks one.

    Gtk.FileDialog replaces Gtk.FileChooserNative, which crashed the app: kept
    only in a local variable, the chooser was freed while still on screen.
    """
    dialog = Gtk.FileDialog(title=title, accept_label="Select", modal=True)
    if initial_folder and os.path.isdir(initial_folder):
        dialog.set_initial_folder(Gio.File.new_for_path(initial_folder))

    def done(dlg, result):
        _PENDING.discard(dlg)
        try:
            folder = dlg.select_folder_finish(result)
        except GLib.Error:  # cancelled or dismissed
            return
        if folder is not None and folder.get_path():
            on_chosen(folder.get_path())

    _PENDING.add(dialog)
    dialog.select_folder(parent, None, done)


class AddDeviceDialog(Adw.MessageDialog):
    """Maps to synclib.add_device()."""

    def __init__(self, parent, existing):
        super().__init__(transient_for=parent, modal=True,
                         heading="Add Device", body="Register a device for synchronization.")
        self.add_response("cancel", "Cancel")
        self.add_response("ok", "Add")
        self.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        self.connect("response", self._on_response)

        form = Adw.PreferencesGroup()

        self.name_entry = Adw.EntryRow(title="Device name (ex: 'usb')")
        self.path_entry = Adw.EntryRow(title="Mount path (ex: /media/user/usb)")
        self.path_chooser = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER)
        self.path_chooser.connect("clicked", self._browse)
        self.path_entry.add_suffix(self.path_chooser)

        self.type_drop = Gtk.DropDown.new_from_strings(list(DEVICE_TYPES))
        self.type_drop.set_selected(DEVICE_TYPES.index("COMPUTER"))
        type_row = Adw.ActionRow(title="Device type")
        type_row.add_suffix(self.type_drop)

        self.dir_drop = Gtk.DropDown.new_from_strings(list(DEVICE_DIRECTIONS))
        self.dir_drop.set_selected(DEVICE_DIRECTIONS.index("bidirectional"))
        dir_row = Adw.ActionRow(title="Sync direction")
        dir_row.add_suffix(self.dir_drop)

        # NEW: Main device checkbox
        self.main_checkbox = Adw.ActionRow(title="Set as main device")
        self.main_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.main_switch.set_active(False)  # Default: not main
        self.main_checkbox.add_suffix(self.main_switch)

        for w in (self.name_entry, self.path_entry, type_row, dir_row, self.main_checkbox):
            form.add(w)
        self.set_extra_child(form)

        self._valid = False
        self.existing = existing

        # Wire live validation
        self.name_entry.connect("changed", lambda *_: self._validate())
        self.path_entry.connect("changed", lambda *_: self._validate())
        self._validate()

    def _on_response(self, dlg, response):
        if response == OK:
            self._valid = True

    def _validate(self):
        name = self.name_entry.get_text().strip()
        path = self.path_entry.get_text().strip()
        ok = name and path not in ("", "/") and os.path.exists(path) and name not in self.existing
        self.set_response_enabled(OK, ok)

    def get_values(self):
        return {
            "device_name": self.name_entry.get_text().strip(),
            "mount_path": self.path_entry.get_text().strip(),
            "device_type": DEVICE_TYPES[self.type_drop.get_selected()],
            "device_direction": DEVICE_DIRECTIONS[self.dir_drop.get_selected()],
            "set_as_main": self.main_switch.get_active(),  # NEW: Return checkbox state
        }

    def _browse(self, *_):
        current = self.path_entry.get_text().strip()
        choose_folder(self, self.path_entry.set_text, initial_folder=current or os.path.expanduser("~"))


class AddFolderDialog(Adw.MessageDialog):
    """Maps to cmd_frontend.add_folder / synclib.add_tracking_to_folder."""

    def __init__(self, parent, device_name, config):
        try:
            device_config = config[CONFIG_DEVICES_KEY_NAME][device_name]
            base_path = device_config["path"]
        except Exception as e:
            base_path = "/"

        super().__init__(transient_for=parent, modal=True,
                         heading=f"Add Folder to '{device_name}'",
                         body="Select a folder within this device's mount path.")
        self.add_response("cancel", "Cancel")
        self.add_response("ok", "Add")
        self.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        self.device_name = device_name
        self.base_path = base_path
        main = (config.get("sync") or {}).get("main_device")
        self.main_name = main if main and main != device_name and main in config[CONFIG_DEVICES_KEY_NAME] else None
        self.main_base = config[CONFIG_DEVICES_KEY_NAME][self.main_name]["path"] if self.main_name else None
        self._main_auto = ""          # what was filled in for the main device, until the user changes it

        form = Adw.PreferencesGroup()

        self.path_entry = Adw.EntryRow(
            title="Absolute path to folder",
            text=base_path
        )

        browse = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER)
        browse.connect("clicked", self._browse)
        self.path_entry.add_suffix(browse)

        self.dir_drop = Gtk.DropDown.new_from_strings(list(DEVICE_DIRECTIONS))
        self.dir_drop.set_selected(DEVICE_DIRECTIONS.index("bidirectional"))
        dir_row = Adw.ActionRow(title="Sync direction")
        dir_row.add_suffix(self.dir_drop)

        self.append_entry = Adw.EntryRow(title="Append strategy file endings (space-separated, ex: 'txt md')")
        self.only_entry = Adw.EntryRow(title="Only file endings (optional, space-separated)")
        self.ignfe_entry = Adw.EntryRow(title="Ignored file endings (space-separated)")
        self.ignored_entry = Adw.EntryRow(title="Ignored paths (space-separated, ex: '.git logseq/bak')")

        rows = [self.path_entry]
        self.main_entry = None
        if self.main_name:
            # NoServerSync syncs a folder only once the main device tracks a folder of the same name
            self.main_entry = Adw.EntryRow(title=f"Same folder on {self.main_name} (main device)")
            main_browse = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER)
            main_browse.connect("clicked", self._browse_main)
            self.main_entry.add_suffix(main_browse)
            self.main_entry.connect("changed", lambda *_: self._validate())
            rows.append(self.main_entry)
            self.path_entry.connect("changed", lambda *_: self._find_on_main())

        # REMOVED: Icon dropdown
        for w in (*rows, dir_row, self.append_entry,
                  self.only_entry, self.ignfe_entry, self.ignored_entry):
            form.add(w)
        self.set_extra_child(form)

        self.path_entry.connect("changed", lambda *_: self._validate())
        self._validate()

    def _browse(self, *_):
        choose_folder(self, self._folder_chosen, initial_folder=self.base_path)

    def _folder_chosen(self, selected_path):
        base = os.path.realpath(self.base_path)
        if os.path.commonpath([base, os.path.realpath(selected_path)]) != base:
            err_dlg = Adw.MessageDialog(
                transient_for=self,
                heading="Invalid Path",
                body=f"This folder must be within the device's mount path:\n\n{self.base_path}\n\nSelected: {selected_path}"
            )
            err_dlg.add_response("ok", "OK")
            err_dlg.present()
            return
        self.path_entry.set_text(selected_path)

    def _browse_main(self, *_):
        current = self.main_entry.get_text().strip()
        choose_folder(self, self.main_entry.set_text, initial_folder=current or self.main_base,
                      title=f"The folder on {self.main_name}")

    def _find_on_main(self):
        """Fill in the main device's folder of the same name, unless the user typed one."""
        from .backend import find_counterpart
        current = self.main_entry.get_text().strip()
        if current and current != self._main_auto:
            return
        path = self.path_entry.get_text().strip()
        name = os.path.basename(os.path.normpath(path)) if path else ""
        found = find_counterpart(self.main_base, name) if name and os.path.isdir(self.main_base) else None
        self._main_auto = found or ""
        self.main_entry.set_text(self._main_auto)

    def _main_ok(self, path):
        if self.main_entry is None:
            return True
        main_path = self.main_entry.get_text().strip()
        if not main_path or not os.path.isdir(main_path):
            return False
        base, real = os.path.realpath(self.main_base), os.path.realpath(main_path)
        inside = real == base or real.startswith(base + os.sep)
        same_name = os.path.basename(os.path.normpath(main_path)) == os.path.basename(os.path.normpath(path))
        return inside and same_name

    def _split(self, entry):
        return [t for t in entry.get_text().strip().split(" ") if t]

    def _validate(self):
        path = self.path_entry.get_text().strip()

        if not path:
            self.set_response_enabled("ok", False)
            return

        if not os.path.exists(path):
            self.set_response_enabled("ok", False)
            return

        if not os.path.isdir(path):
            self.set_response_enabled("ok", False)
            return

        try:
            real_base = os.path.realpath(self.base_path)
            real_path = os.path.realpath(path)

            if not real_path.startswith(real_base + os.sep) and real_path != real_base:
                self.set_response_enabled("ok", False)
                return
        except Exception as e:
            self.set_response_enabled("ok", False)
            return

        self.set_response_enabled("ok", self._main_ok(path))

    def get_values(self):
        return {
            "device_name": self.device_name,
            "path": self.path_entry.get_text().strip(),
            "direction": DEVICE_DIRECTIONS[self.dir_drop.get_selected()],
            "main_path": self.main_entry.get_text().strip() if self.main_entry else None,
            "append_strategy_to_file_endings": self._split(self.append_entry),
            "folder_settings": {
                "only_file_endings": self._split(self.only_entry),
                "ignored_file_endings": self._split(self.ignfe_entry),
                "ignored": self._split(self.ignored_entry),
                "not_ignored": [],
            },
        }
