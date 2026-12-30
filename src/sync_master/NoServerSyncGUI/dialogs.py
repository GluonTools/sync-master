import os

from gi.repository import Adw, Gio, GLib, GObject, Gtk
from noserversync.synclib import (
    BIDIRECTIONAL, COMPUTER, CONFIG_DEVICES_KEY_NAME, DEVICE_TYPES, DRIVE, IGNORED, IGNORED_FILE_ENDINGS, IPAD,
    NOT_IGNORED, ONLY_FILE_ENDINGS, PHONE, USB, device_name_is_valid,
)

from . import background, drives
from .backend import device_direction
from .settings_window import open_path
from .widgets import Badges, DirectionSwitch, device_name as name_label

OK = "ok"
TYPES = {COMPUTER: ("computer-symbolic", "Computer"), USB: ("media-removable-symbolic", "USB stick"),
         DRIVE: ("drive-harddisk-symbolic", "Drive"), PHONE: ("phone-symbolic", "Phone"),
         IPAD: ("phone-symbolic", "iPad")}       # {type: (icon, name)}
APPEND = "append"         # the list of endings to join; not one of the folder's settings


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

    def show_when_known(self, dialog, paths, find, then=lambda: None):
        """Show what `find()` says about these paths, and call `then()`. It looks at the disk, which may not answer."""
        self.show_for(dialog, "Looking at the folder…")
        asked = self._asked

        def found(problem, error):
            if asked == self._asked:
                self.show_for(dialog, f"The folder cannot be used: {error}" if error else problem)
                then()
        _jobs.run(("problem", *paths), find, found)


class FormWindow(Adw.Window):
    """Something to fill in, with Cancel and a button to accept it. Emits `response` with "ok" or "cancel"."""
    __gsignals__ = {"response": (GObject.SignalFlags.RUN_LAST, None, (str,))}

    def __init__(self, parent, title, accept):
        super().__init__(transient_for=parent, modal=True, title=title, default_width=700)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.response("cancel"))
        self.add_button = Gtk.Button(label=accept, css_classes=["suggested-action"])
        self.add_button.connect("clicked", lambda *_: self.response(OK))
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        header.pack_start(cancel)
        header.pack_end(self.add_button)
        self.set_default_widget(self.add_button)
        self.form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                            margin_top=12, margin_bottom=18, margin_start=18, margin_end=18)
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(
            child=self.form, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
            max_content_height=640))
        view.add_top_bar(header)
        self.set_content(view)
        escape = Gtk.ShortcutController()
        escape.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("Escape"),
                                             Gtk.CallbackAction.new(lambda *_: self.response("cancel") or True)))
        self.add_controller(escape)
        self.connect("close-request", lambda *_: self.response("cancel") or True)

    def response(self, response):
        self.emit("response", response)

    def set_response_enabled(self, response, enabled):
        self.add_button.set_sensitive(enabled)

    def get_response_enabled(self, response):
        return self.add_button.get_sensitive()

    def fit_height(self):
        """A window keeps its height when its content grows, unless asked again."""
        def fit():
            width, height = self.get_width(), self.get_content().get_height()
            # not without need: resized while it appears, a window is drawn a second later
            if height and self.get_content().measure(Gtk.Orientation.VERTICAL, width)[1] != height:
                self.set_default_size(width, -1)
        GLib.idle_add(fit)


class PathRow(Gtk.Box):
    """A path, to write, choose, copy or open."""

    def __init__(self, path="", placeholder="", on_browse=None):
        super().__init__(spacing=6)
        self.entry = Gtk.Entry(text=path, hexpand=True, placeholder_text=placeholder, activates_default=True)
        self.entry.connect("changed", lambda *_: self._changed())
        self.browse_button = Gtk.Button(label="Choose…", tooltip_text="Choose the folder")
        self.browse_button.connect("clicked", on_browse)
        self.copy_button = Gtk.Button(icon_name="edit-copy-symbolic", tooltip_text="Copy the path")
        self.copy_button.connect("clicked", lambda *_: self.get_clipboard().set(self.path))
        self.show_button = Gtk.Button(label="Open", tooltip_text="Open it in the file manager")
        self.show_button.connect("clicked", lambda *_: self._show())
        for part in (self.entry, self.browse_button, self.copy_button, self.show_button):
            self.append(part)
        self._changed()

    @property
    def path(self):
        return self.entry.get_text().strip()

    def _changed(self):
        self.entry.set_tooltip_text(self.path or None)      # a long one does not fit
        for button in (self.copy_button, self.show_button):
            button.set_sensitive(bool(self.path))

    def _show(self):
        path = self.path
        _jobs.run(("show", path), lambda: os.path.isdir(path),
                  lambda there, error: there and open_path(self.get_root(), path, folder=True))


class DeviceDialog(FormWindow):
    """What a device is: its name, where it is and its type. Adds one or, given `device`, changes that one."""

    def __init__(self, parent, existing, places=(), device=None, path="", device_type=None, is_main=False,
                 main=None, direction=BIDIRECTIONAL, folders=None):
        """`existing`: the names of the devices. `places`: what is plugged in and could be it, from drives.mounted().
        `main`: the main device's name. `folders`: {folder of this device: its sync direction}."""
        super().__init__(parent, "Device Settings" if device else "Add Device", "Save" if device else "Add")
        self.device, self.existing = device, [name for name in existing if name != device]
        self.old_path = path
        self._offered_name = ""     # the name written by the last place chosen, not by the user

        self.places_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_bottom=6)
        self.places_group.append(Gtk.Label(
            label="Connected now: choose one if it is there" if device else "Connected now", xalign=0,
            css_classes=["heading"]))
        self.places_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.places_group.append(self.places_list)
        self.place_rows = []
        self.form.append(self.places_group)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card", "place"])
        self.badge = name_label("", is_main)            # as it will be in the rest of the app
        card.append(self.badge)
        self.name_entry = Gtk.Entry(text=device or "", placeholder_text="A name for it, such as: usb", hexpand=True,
                                    activates_default=True)
        self.path_row = PathRow(path, "Where it is, such as: /media/user/usb", self._browse)
        self.path_entry, self.path_chooser = self.path_row.entry, self.path_row.browse_button
        self.type_buttons = {}
        types = Gtk.Box(css_classes=["linked"], homogeneous=True)
        for kind in DEVICE_TYPES:
            icon, label = TYPES[kind]
            content = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
            content.append(Gtk.Image(icon_name=icon))
            content.append(Gtk.Label(label=label))
            button = Gtk.ToggleButton(child=content, hexpand=True)
            if self.type_buttons:
                button.set_group(self.type_buttons[DEVICE_TYPES[0]])
            self.type_buttons[kind] = button
            types.append(button)
        self.set_type(device_type or (USB if existing else COMPUTER))
        for title, widget in (("Name", self.name_entry), ("Path", self.path_row), ("Type", types)):
            card.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"], margin_top=4))
            card.append(widget)
        self.form.append(card)

        self.main_switch = Gtk.Switch(valign=Gtk.Align.CENTER, active=is_main if device else not existing)
        if not device:              # the first one is usually this computer
            row = Gtk.Box(spacing=12, css_classes=["card", "place"])
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
            text.append(Gtk.Label(label="Main device", xalign=0, css_classes=["heading"]))
            text.append(Gtk.Label(label="Usually this computer: each other device is synced with it.", xalign=0,
                                  wrap=True, css_classes=["dim-label", "caption"]))
            row.append(text)
            row.append(self.main_switch)
            self.form.append(row)
        self.direction = None
        if main and not is_main:
            self.old_direction, self.folders = direction, folders or {}
            self.direction_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card", "place"])
            self.direction_card.append(Gtk.Label(label="Sync direction of its folders", xalign=0, css_classes=["heading"]))
            self.direction = DirectionSwitch(main, device or "", direction, on_changed=lambda _: self._say_who_follows())
            self.direction_card.append(self.direction)
            self.follow = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
            self.direction_card.append(self.follow)
            self.form.append(self.direction_card)
            self._say_who_follows()
        self.moved = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], visible=False, label=(
            "No file is moved: the folders of this device are looked for at the same place inside the new path."))
        self.form.append(self.moved)
        self.problem = _Problem()
        self.form.append(self.problem)

        self.show_places(places)
        self.name_entry.connect("changed", lambda *_: self._validate())
        self.path_entry.connect("changed", lambda *_: self._validate())
        self.main_switch.connect("notify::active", lambda *_: self._show_badge())
        self._show_badge()
        self._validate()

    @property
    def type(self):
        return next(kind for kind, button in self.type_buttons.items() if button.get_active())

    def set_type(self, kind):
        self.type_buttons[kind if kind in self.type_buttons else COMPUTER].set_active(True)

    def _say_who_follows(self):
        new = self.direction.direction
        follow = [name for name, its_own in sorted(self.folders.items()) if its_own == self.old_direction != new]
        keep = [name for name, its_own in sorted(self.folders.items()) if its_own != self.old_direction]
        self.follow.set_text(" ".join(
            ([f"These change too: {', '.join(follow)}."] if follow else [])
            + ([f"With their own direction, which they keep: {', '.join(keep)}."] if keep else [])
            or ["New folders start with it, and each one can have its own."]))
        self.fit_height()

    def _show_badge(self):
        name = self.name_entry.get_text().strip() or "New device"
        self.badge.set_text(name)
        if self.direction:
            self.direction.set_device(name)
            self.direction_card.set_visible(not self.main_switch.get_active())
            self.fit_height()
        for style, on in (("device-main", self.main_switch.get_active()),
                          ("device-other", not self.main_switch.get_active())):
            (self.badge.add_css_class if on else self.badge.remove_css_class)(style)

    def show_places(self, places):
        """Offer these places; what is already written stays."""
        for row in self.place_rows:
            self.places_list.remove(row)
        self.place_rows = []
        for place in places:
            row = Adw.ActionRow(title=place["name"], subtitle=place["path"], use_markup=False, activatable=True)
            row.add_css_class("padded")
            row.add_prefix(Gtk.Image(icon_name=TYPES[place["type"]][0], margin_end=10))
            row.connect("activated", lambda _, p=place: self.use_place(p))
            self.places_list.append(row)
            self.place_rows.append(row)
        self.places_group.set_visible(bool(self.place_rows))
        self.fit_height()

    def use_place(self, place):
        if self.name_entry.get_text().strip() in ("", self._offered_name):
            self._offered_name = drives.free_name(place["name"], self.existing)
            self.name_entry.set_text(self._offered_name)
        self.path_entry.set_text(place["path"])
        if not self.device:
            self.set_type(place["type"])
            self.main_switch.set_active(False)      # what is plugged in is hardly ever the main one

    def _validate(self):
        self._show_badge()
        name, path = self.name_entry.get_text().strip(), self.path_row.path
        moved = bool(self.device) and path != self.old_path
        self.moved.set_visible(moved)
        self.fit_height()
        if not name:
            problem = "Give the device a name."
        elif name in self.existing:
            problem = f"There is already a device called {name}."
        elif not device_name_is_valid(name):
            problem = "That name cannot be used: write a plain name, like 'usb', not a path."
        elif not path:
            problem = "Choose where the device is mounted."
        elif self.device and not moved:         # it may be unplugged
            problem = ""
        else:
            self.problem.show_when_known(self, [path], lambda: "" if path != "/" and os.path.isdir(path) else (
                "The path must be an existing folder, and not the whole system (/)."))
            return
        self.problem.show_for(self, problem)

    def get_values(self):
        return {
            "device_name": self.name_entry.get_text().strip(),
            "mount_path": self.path_row.path,
            "device_type": self.type,
            "set_as_main": self.main_switch.get_active(),
            "direction": self.direction.direction if self.direction else BIDIRECTIONAL,
        }

    def _browse(self, *_):
        choose_folder(self, self.path_entry.set_text, initial_folder=self.path_row.path or os.path.expanduser("~"))


class FolderPlace(Gtk.Box):
    """Where a folder is on one device."""

    def __init__(self, device, is_main, path="", on_browse=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card", "place"])
        self.append(name_label(device, is_main))
        self.row = PathRow(path, f"Folder on {device}", on_browse)
        self.append(self.row)
        self.entry, self.browse_button = self.row.entry, self.row.browse_button
        self.copy_button, self.show_button = self.row.copy_button, self.row.show_button

    @property
    def path(self):
        return self.row.path


class AddFolderDialog(FormWindow):
    """Maps to cmd_frontend.add_folder / synclib.add_tracking_to_folder."""

    def __init__(self, parent, device_name, config):
        devices = config[CONFIG_DEVICES_KEY_NAME]
        super().__init__(parent, "Add Folder", "Add")
        self.config, self.device_name = config, device_name
        self.base_path = (devices.get(device_name) or {}).get("path") or "/"
        self.types = {name: device.get("type") for name, device in devices.items()}
        main = (config.get("sync") or {}).get("main_device")
        self.main_name = main if main and main != device_name and main in devices else None
        self.main_base = devices[self.main_name]["path"] if self.main_name else None
        self._main_auto = ""          # what was filled in for the main device, until the user changes it

        form = self.form
        self.place = FolderPlace(device_name, device_name == main, self.base_path, self._browse)
        self.path_entry = self.place.entry
        form.append(self.place)
        self.main_place = self.main_entry = self.direction = None
        if self.main_name:
            # a folder is synced only once the main device tracks it too
            self.direction = DirectionSwitch(self.main_name, device_name, device_direction(config, device_name),
                                             partial=True)
            form.append(self.direction)
            self.main_place = FolderPlace(self.main_name, True, on_browse=self._browse_main)
            self.main_entry = self.main_place.entry
            self.main_entry.connect("changed", lambda *_: self._validate())
            form.append(self.main_place)
            self.listed_as = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], visible=False)
            form.append(self.listed_as)
            self.path_entry.connect("changed", lambda *_: self._find_on_main())
        self.problem = _Problem()
        form.append(self.problem)

        self.lists = {}
        options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6)
        for key, title, example, endings in (
                (IGNORED, "Files and subfolders to leave out", "logseq/bak", False),
                (IGNORED_FILE_ENDINGS, "File endings to leave out", ".tmp", True),
                (ONLY_FILE_ENDINGS, "Only these file endings (the two lists above are then not used)", ".jpg", True),
                (APPEND, "When both devices changed a file with these endings, join both texts", ".md", True)):
            options.append(Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["heading"], margin_top=6))
            self.lists[key] = Badges(example, endings=endings)
            options.append(self.lists[key])
        self.options = Gtk.Expander(label="What to leave out, and other options", child=options)
        self.options.connect("notify::expanded", lambda *_: self.fit_height())
        form.append(self.options)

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

        names = []

        def find():
            from .backend import name_to_track
            problem = self._place_problem(path, self.base_path, self.device_name, self.types.get(self.device_name))
            if not problem and main_path is not None:
                problem = self._place_problem(main_path, self.main_base, self.main_name, self.types.get(self.main_name))
                if not problem:
                    name, problem = name_to_track(self.config, self.device_name, path, main_path)
                    problem = problem and f"{problem}."
                    if not problem and name != os.path.basename(os.path.normpath(path)):
                        names.append(name)
            return problem

        def say_name():
            self.listed_as.set_visible(bool(names))
            self.listed_as.set_text(f"The names are not the same: it will be in the list as “{names[0]}”. Check that "
                                    "these are the two folders to sync." if names else "")
        if main_path is not None:
            self.listed_as.set_visible(False)
        self.problem.show_when_known(self, [path, main_path], find, say_name if main_path is not None else lambda: None)

    def get_values(self):
        for badges in self.lists.values():
            badges.add_written()        # written, but Enter was not pressed
        values = {key: badges.values for key, badges in self.lists.items()}
        return {
            "device_name": self.device_name,
            "path": self.place.path,
            "direction": self.direction.direction if self.direction else BIDIRECTIONAL,
            "main_path": self.main_place.path if self.main_place else None,
            "append_strategy_to_file_endings": values.pop(APPEND),
            "folder_settings": {**values, NOT_IGNORED: []},
        }
