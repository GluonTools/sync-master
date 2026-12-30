"""A folder's settings: its name, its sync direction, and which files and subfolders are left out of comparing and syncing."""
import os

from gi.repository import Adw, Gio, GLib, Gtk
from noserversync.synclib import (
    CONFIG_FOLDERS_KEY_NAME, IGNORED, IGNORED_FILE_ENDINGS, NOT_IGNORED, ONLY_FILE_ENDINGS, PARTIAL, folder_name_is_valid,
    get_main_device,
)

from . import backend
from .widgets import Badges, DirectionSwitch

# (setting, title, description, what its entries are, entry placeholder)
SECTIONS = (
    (IGNORED_FILE_ENDINGS, "Ignored file endings",
     "Files ending like this are never compared or synced.", "ending", ".gz"),
    (IGNORED, "Ignored files and subfolders",
     "Paths inside the folder; a subfolder is left out with everything in it.", "path", "logseq/bak"),
    (NOT_IGNORED, "Always synced",
     "Files or subfolders synced even when an ignored rule above matches them.", "path", "logseq/bak/keep.md"),
    (ONLY_FILE_ENDINGS, "Only these file endings",
     "When this list is not empty, only these files are synced and the lists above are not used.",
     "ending", ".pdf"),
)

_PENDING = set()  # file dialogs waiting for an answer, kept alive until GTK calls back


class FolderSettingsDialog(Adw.PreferencesDialog):
    def __init__(self, window, folder_name, root, device=None, on_changed=None):
        """`window`: the main window (parent of file choosers); `root`: the folder on the main device; `device`: the
        one whose sync direction is shown."""
        super().__init__(title=f"{folder_name} settings", search_enabled=False, content_width=620)
        self.window, self.folder_name, self.root, self.on_changed = window, folder_name, root, on_changed
        self.page = Adw.PreferencesPage()
        self.add(self.page)
        self._build_name()
        self.direction = None
        main = get_main_device(window.get_config())
        if main and device and device != main:
            self.direction = DirectionSwitch(main, device, backend.folder_direction(window.get_config(), device, folder_name),
                                             on_changed=lambda way: self._set_direction(device, way), partial=True)
            group = self.direction_group = Adw.PreferencesGroup(title="Sync direction", margin_top=12)
            self._compare_direction(device)
            self.direction.set_margin_top(6)
            group.add(self.direction)
            self.choose_button = Gtk.Button(label="Choose Files…", halign=Gtk.Align.START, margin_top=6,
                                            visible=self.direction.direction == PARTIAL)
            self.choose_button.connect("clicked", lambda *_: self.window.on_choose_files(self.folder_name))
            group.add(self.choose_button)
            self.page.add(group)
        group = Adw.PreferencesGroup(title="Speed", margin_top=18)
        self.by_size = Adw.SwitchRow(
            title="Compare pictures and videos by size", active=backend.media_by_size(window.get_config(), folder_name),
            subtitle="The first time, the same name and size is enough: reading them all from a phone can take hours. "
                     "Those edited later are still read. Turning this off is for files not compared yet.")
        self.by_size.connect("notify::active", lambda row, _: self._changed(
            backend.set_media_by_size(self.window.get_config(), self.folder_name, row.get_active())))
        self.by_size.add_css_class("padded")
        self.by_size.set_margin_top(6)
        group.add(self.by_size)
        self.page.add(group)
        self.lists = {}
        for key, title, description, kind, example in SECTIONS:
            self._build_group(key, title, description, kind, example)
        group = Adw.PreferencesGroup(title="Also text files", margin_top=18, description=(
            "Files whose ending does not say so. Their two versions are compared line by line in the sync window. "
            "*.zim is every file that ends like that."))
        self.text_files = Badges("*.zim", backend.text_files(window.get_config(), folder_name), on_changed=self._save_texts)
        self.text_files.set_margin_top(6)
        group.add(self.text_files)
        self.page.add(group)

    def _build_name(self):
        group = Adw.PreferencesGroup(title="Name", margin_top=12, description=(
            "How Sync Master calls it. The folders on the devices keep their own names."))
        row = Gtk.Box(spacing=6, margin_top=6)
        self.name_entry = Gtk.Entry(text=self.folder_name, hexpand=True)
        self.rename_button = Gtk.Button(label="Rename", sensitive=False)
        self.name_entry.connect("changed", lambda *_: self._name_written())
        self.name_entry.connect("activate", lambda *_: self.rename())
        self.rename_button.connect("clicked", lambda *_: self.rename())
        row.append(self.name_entry)
        row.append(self.rename_button)
        group.add(row)
        self.name_problem = Gtk.Label(xalign=0, wrap=True, css_classes=["warning"], visible=False)
        group.add(self.name_problem)
        self.page.add(group)

    def _name_written(self, failed=""):
        name = self.name_entry.get_text().strip()
        if failed or name == self.folder_name:
            problem = failed
        elif name in self.window.get_config()[CONFIG_FOLDERS_KEY_NAME]:
            problem = f"There is already a folder called {name}."
        elif not folder_name_is_valid(name):
            problem = "That name cannot be used: write a plain name, not a path."
        else:
            problem = ""
        self.name_problem.set_text(problem)
        self.name_problem.set_visible(bool(problem))
        self.rename_button.set_sensitive(not problem and name != self.folder_name)

    def rename(self):
        if not self.rename_button.get_sensitive():
            return
        new = self.name_entry.get_text().strip()
        self.set_sensitive(False)           # what is changed meanwhile would be under the earlier name

        def done(problem):
            self.set_sensitive(True)
            if not problem:
                self.folder_name = new
                self.set_title(f"{new} settings")
            self._name_written(f"It was not renamed: {problem}." if problem else "")
        self.window.rename_folder(self.folder_name, new, done)

    def _build_group(self, key, title, description, kind, example):
        group = Adw.PreferencesGroup(title=title, description=description, margin_top=18)
        if kind == "path" and self.root and os.path.isdir(self.root):
            choose = Gtk.Box(spacing=6)
            for label, folders in (("Folder…", True), ("File…", False)):
                button = Gtk.Button(label=label, css_classes=["flat"],
                                    tooltip_text=f"Pick a {'subfolder' if folders else 'file'} of {self.folder_name}")
                button.connect("clicked", lambda _, k=key, f=folders: self._choose(k, f))
                choose.append(button)
            group.set_header_suffix(choose)
        self.lists[key] = Badges(example, self.settings()[key], endings=kind == "ending",
                                 on_changed=lambda values, k=key: self._save(k, values))
        self.lists[key].set_margin_top(6)
        group.add(self.lists[key])
        self.page.add(group)

    def settings(self):
        return backend.folder_settings(self.window.get_config(), self.folder_name)

    def _changed(self, config):
        self.window.get_application().update_config(config)
        if self.on_changed:
            self.on_changed()

    def _set_direction(self, device, direction):
        if direction == PARTIAL:
            self._start_choosing(device)
            return
        self._changed(backend.set_folder_direction(self.window.get_config(), device, self.folder_name, direction))
        self._compare_direction(device)
        self.choose_button.set_visible(False)

    def _start_choosing(self, device):
        """The choice starts with what the device has now, which takes a while to read."""
        self.set_sensitive(False)

        def done(config, error):
            self.set_sensitive(True)
            if error:
                self.direction.show_direction(backend.folder_direction(self.window.get_config(), device, self.folder_name))
                self.window._tell(f"What {device} has now could not be read, and the choice starts with it: {error}")
                return
            self._changed(config)
            self._compare_direction(device)
            self.choose_button.set_visible(True)
        self.window._jobs.run("choice", lambda: backend.start_choosing(device, self.folder_name), done)

    def _compare_direction(self, device):
        config = self.window.get_config()
        same = backend.folder_direction(config, device, self.folder_name) == backend.device_direction(config, device)
        self.direction_group.set_description(
            f"The same as {device}: if its direction changes, this one does too." if same else
            f"Its own, different from that of {device}.")

    def _save(self, key, values):
        self._changed(backend.set_folder_setting(self.window.get_config(), self.folder_name, key, values))
        self.lists[key].show_values(self.settings()[key])       # without what was there written in another way

    def _save_texts(self, marks):
        config = backend.set_text_files(self.window.get_config(), self.folder_name, marks)
        self.window.get_application().update_config(config)     # nothing to check again: it is how they are shown
        self.text_files.show_values(backend.text_files(config, self.folder_name))

    def _choose(self, key, folders):
        dialog = Gtk.FileDialog(title=f"Choose in {self.folder_name}", modal=True)
        dialog.set_initial_folder(Gio.File.new_for_path(self.root))

        def done(dlg, result):
            _PENDING.discard(dlg)
            try:
                chosen = (dlg.select_folder_finish if folders else dlg.open_finish)(result)
            except GLib.Error:  # cancelled
                return
            self.use_chosen(key, chosen.get_path() if chosen else None)

        _PENDING.add(dialog)
        (dialog.select_folder if folders else dialog.open)(self.window, None, done)

    def use_chosen(self, key, path):
        if not path:
            return
        root = os.path.realpath(self.root)
        path = os.path.realpath(path)
        if path == root or os.path.commonpath([path, root]) != root:
            self.window._tell(f"Choose something inside {self.folder_name} ({self.root}).")
            return
        self.lists[key].add_values(os.path.relpath(path, root))
