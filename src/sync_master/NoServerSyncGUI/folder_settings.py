"""A folder's settings: which files and subfolders are left out of comparing and syncing."""
import os

from gi.repository import Adw, Gio, GLib, Gtk
from noserversync.synclib import IGNORED, IGNORED_FILE_ENDINGS, NOT_IGNORED, ONLY_FILE_ENDINGS, get_main_device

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
        self.direction = None
        main = get_main_device(window.get_config())
        if main and device and device != main:
            self.direction = DirectionSwitch(main, device, backend.folder_direction(window.get_config(), device, folder_name),
                                             on_changed=lambda way: self._set_direction(device, way))
            group = self.direction_group = Adw.PreferencesGroup(title="Sync direction", margin_top=12)
            self._compare_direction(device)
            self.direction.set_margin_top(6)
            group.add(self.direction)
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
        self._changed(backend.set_folder_direction(self.window.get_config(), device, self.folder_name, direction))
        self._compare_direction(device)

    def _compare_direction(self, device):
        config = self.window.get_config()
        same = backend.folder_direction(config, device, self.folder_name) == backend.device_direction(config, device)
        self.direction_group.set_description(
            f"The same as {device}: if its direction changes, this one does too." if same else
            f"Its own, different from that of {device}.")

    def _save(self, key, values):
        self._changed(backend.set_folder_setting(self.window.get_config(), self.folder_name, key, values))
        self.lists[key].show_values(self.settings()[key])       # without what was there written in another way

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
