import os
import shlex

from gi.repository import Adw, Gio, GLib, Gtk
from noserversync.synclib import (
    COMPUTER, CONFIG_DEVICES_KEY_NAME, DEVICE_DIRECTIONS, DEVICE_TYPES, device_name_is_valid,
)

from . import background, drives

OK = "ok"


# Folder choosers waiting for an answer: held here until GTK calls back, so
# Python never frees one that is still on screen.
_PENDING = set()
_jobs = background.Jobs()


def choose_folder(parent, on_chosen, initial_folder=None, title="Select Folder"):
    """Ask for a folder; `on_chosen(path)` runs only if the user picks one.

    Gtk.FileDialog replaces Gtk.FileChooserNative, which crashed the app: kept
    only in a local variable, the chooser was freed while still on screen.
    """
    dialog = Gtk.FileDialog(title=title, accept_label="Select", modal=True)
    there = []
    if initial_folder:      # on a device that does not answer in time, it opens somewhere else
        _jobs.run(("initial", initial_folder), lambda: os.path.isdir(initial_folder), lambda *a: there.append(a[0]))
    if there and there[0]:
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


def is_inside(base, path):
    base = os.path.realpath(base)
    return os.path.commonpath([base, os.path.realpath(path)]) == base


def is_on_device(base, path, device_type):
    """Whether a folder of this device can be at `path`. On a computer it may be a link to another place of it, as
    the user made it; on another device such a link could lead a sync to the computer's own files."""
    if is_inside(base, path):
        return True
    base, path = os.path.abspath(base), os.path.abspath(path)
    return device_type == COMPUTER and os.path.commonpath([base, path]) == base


class _Problem(Gtk.Label):
    """Why the dialog cannot be accepted yet."""

    def __init__(self):
        super().__init__(xalign=0, wrap=True, css_classes=["dim-label"], margin_top=6)
        self._asked = 0

    def show_for(self, dialog, problem):
        self._asked += 1            # an answer still to come is about what was written before
        self.set_text(problem)
        dialog.set_response_enabled(OK, not problem)

    def show_when_known(self, dialog, paths, find):
        """Show what `find()` says about these paths. It looks at the disk, which may not answer."""
        self.show_for(dialog, "Looking at the folder…")
        asked = self._asked

        def found(problem, error):
            if asked == self._asked:
                self.show_for(dialog, f"The folder cannot be used: {error}" if error else problem)
        _jobs.run(("problem", *paths), find, found)


def _form(*parts):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for part in parts:
        box.append(part)
    return box


class AddDeviceDialog(Adw.MessageDialog):
    """Maps to synclib.add_device()."""

    def __init__(self, parent, existing, places=()):
        """`places`: what is plugged in and could be added, from drives.mounted()."""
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
        self.type_drop.set_selected(DEVICE_TYPES.index("USB" if existing else "COMPUTER"))
        type_row = Adw.ActionRow(title="Device type")
        type_row.add_suffix(self.type_drop)

        self.main_checkbox = Adw.ActionRow(title="Set as main device")
        self.main_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.main_switch.set_active(not existing)      # the first one is usually this computer
        self.main_checkbox.add_suffix(self.main_switch)

        for w in (self.name_entry, self.path_entry, type_row, self.main_checkbox):
            form.add(w)
        self.problem = _Problem()
        self.places_group = Adw.PreferencesGroup(title="Connected Now", margin_bottom=12)
        self.place_rows = []
        self.set_extra_child(_form(self.places_group, form, self.problem))

        self._valid = False
        self.existing = existing
        self._offered_name = ""     # the name written by the last place chosen, not by the user
        self.show_places(places)

        # Wire live validation
        self.name_entry.connect("changed", lambda *_: self._validate())
        self.path_entry.connect("changed", lambda *_: self._validate())
        self._validate()

    def show_places(self, places):
        """Offer these places; what is already written stays."""
        for row in self.place_rows:
            self.places_group.remove(row)
        self.place_rows = []
        for place in places:
            row = Adw.ActionRow(title=place["name"], subtitle=place["path"], use_markup=False, activatable=True)
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", lambda _, p=place: self.use_place(p))
            self.places_group.add(row)
            self.place_rows.append(row)
        self.places_group.set_visible(bool(self.place_rows))

    def use_place(self, place):
        if self.name_entry.get_text().strip() in ("", self._offered_name):
            self._offered_name = drives.free_name(place["name"], self.existing)
            self.name_entry.set_text(self._offered_name)
        self.path_entry.set_text(place["path"])
        self.type_drop.set_selected(DEVICE_TYPES.index(place["type"]))
        self.main_switch.set_active(False)      # what is plugged in is hardly ever the main one

    def _on_response(self, dlg, response):
        if response == OK:
            self._valid = True

    def _validate(self):
        name = self.name_entry.get_text().strip()
        path = self.path_entry.get_text().strip()
        if not name:
            problem = "Give the device a name."
        elif name in self.existing:
            problem = f"There is already a device called {name}."
        elif not device_name_is_valid(name):
            problem = "That name cannot be used: write a plain name, like 'usb', not a path."
        elif not path:
            problem = "Choose where the device is mounted."
        else:
            self.problem.show_when_known(self, [path], lambda: "" if path != "/" and os.path.isdir(path) else (
                "The mount path must be an existing folder, and not the whole system (/)."))
            return
        self.problem.show_for(self, problem)

    def get_values(self):
        return {
            "device_name": self.name_entry.get_text().strip(),
            "mount_path": self.path_entry.get_text().strip(),
            "device_type": DEVICE_TYPES[self.type_drop.get_selected()],
            "set_as_main": self.main_switch.get_active(),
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
        except Exception:
            base_path = "/"

        super().__init__(transient_for=parent, modal=True,
                         heading=f"Add Folder to '{device_name}'",
                         body="Select a folder within this device's mount path.")
        self.add_response("cancel", "Cancel")
        self.add_response("ok", "Add")
        self.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)

        self.device_name = device_name
        self.base_path = base_path
        self.types = {name: device.get("type") for name, device in config[CONFIG_DEVICES_KEY_NAME].items()}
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
        self.ignored_entry = Adw.EntryRow(title="Ignored paths (space-separated, ex: .git \"my folder\")")

        rows = [self.path_entry]
        self.main_entry = None
        if self.main_name:
            # NoServerSync syncs a folder only once the main device tracks a folder of the same name
            self.main_entry = Adw.EntryRow(title=GLib.markup_escape_text(f"Same folder on {self.main_name} (main device)"))
            main_browse = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER)
            main_browse.connect("clicked", self._browse_main)
            self.main_entry.add_suffix(main_browse)
            self.main_entry.connect("changed", lambda *_: self._validate())
            rows.append(self.main_entry)
            self.path_entry.connect("changed", lambda *_: self._find_on_main())

        for w in (*rows, dir_row, self.append_entry,
                  self.only_entry, self.ignfe_entry, self.ignored_entry):
            form.add(w)
        self.problem = _Problem()
        self.set_extra_child(_form(form, self.problem))

        self.path_entry.connect("changed", lambda *_: self._validate())
        self._validate()

    def _browse(self, *_):
        choose_folder(self, self._folder_chosen, initial_folder=self.base_path)

    def _folder_chosen(self, selected_path):
        inside = []         # when it does not answer in time, the line above Add says what is wrong with it
        _jobs.run(("inside", self.base_path, selected_path),
                  lambda: is_on_device(self.base_path, selected_path, self.types.get(self.device_name)),
                  lambda *a: inside.append(a[0]))
        if inside and not inside[0]:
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

        def fill(found, error=None):
            if self.path_entry.get_text().strip() == path and self.main_entry.get_text().strip() == current:
                self._main_auto = found or ""
                self.main_entry.set_text(self._main_auto)
        if name:
            _jobs.run(("find", self.main_base, name), lambda: find_counterpart(self.main_base, name), fill)
        else:
            fill(None)

    def _split(self, entry):
        """Words separated by spaces; quotes keep a path with spaces together."""
        text = entry.get_text().strip()
        try:
            return shlex.split(text)
        except ValueError:          # a quote not closed, or an apostrophe
            return text.split()

    @staticmethod
    def _place_problem(path, base, device, device_type=None):
        if "://" in path:
            return f"Use the folder button to choose it on {device}: an address like {path.split('://')[0]}:// is not a path."
        if not path or not os.path.isdir(path):
            return f"Choose an existing folder on {device}."
        if is_inside(path, base):       # the device itself, or a link to a folder that has it
            return f"Choose a folder inside {device}, not the whole device."
        if not is_on_device(base, path, device_type):
            return f"The folder on {device} must be inside {os.path.realpath(base)}."
        return ""

    def _validate(self):
        path = self.path_entry.get_text().strip()
        main_path = self.main_entry.get_text().strip() if self.main_entry is not None else None

        def find():
            problem = self._place_problem(path, self.base_path, self.device_name, self.types.get(self.device_name))
            if not problem and main_path is not None:
                problem = self._place_problem(main_path, self.main_base, self.main_name, self.types.get(self.main_name))
                name = os.path.basename(os.path.normpath(path))
                if not problem and os.path.basename(os.path.normpath(main_path)) != name:
                    problem = f"Both folders must have the same name: {name}."
            return problem
        self.problem.show_when_known(self, [path, main_path], find)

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
