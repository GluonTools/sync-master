"""A folder's settings: which files and subfolders are left out of comparing and syncing."""
import os

from gi.repository import Adw, Gio, GLib, Gtk
from noserversync.synclib import IGNORED, IGNORED_FILE_ENDINGS, NOT_IGNORED, ONLY_FILE_ENDINGS

from . import backend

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
    def __init__(self, window, folder_name, root, on_changed=None):
        """`window`: the main window (parent of file choosers); `root`: the folder on the main device."""
        super().__init__(title=f"{folder_name} settings", search_enabled=False)
        self.window, self.folder_name, self.root, self.on_changed = window, folder_name, root, on_changed
        self.page = Adw.PreferencesPage()
        self.add(self.page)
        self.groups = {}
        self.rows = {}
        for key, title, description, kind, example in SECTIONS:
            self.groups[key] = self._build_group(key, title, description, kind, example)
        self.refresh()

    def _build_group(self, key, title, description, kind, example):
        group = Adw.PreferencesGroup(title=title, description=description)
        if kind == "path" and self.root and os.path.isdir(self.root):
            choose = Gtk.Box(spacing=6)
            for label, folders in (("Folder…", True), ("File…", False)):
                button = Gtk.Button(label=label, css_classes=["flat"],
                                    tooltip_text=f"Pick a {'subfolder' if folders else 'file'} of {self.folder_name}")
                button.connect("clicked", lambda _, k=key, f=folders: self._choose(k, f))
                choose.append(button)
            group.set_header_suffix(choose)
        add = Adw.EntryRow(title=f"Add, e.g. {example}", show_apply_button=True)
        add.connect("apply", lambda row, k=key: self._add_typed(k, row))
        group.add(add)
        group.entry = add
        self.page.add(group)
        return group

    def settings(self):
        return backend.folder_settings(self.window.get_config(), self.folder_name)

    def refresh(self):
        values = self.settings()
        for key, group in self.groups.items():
            for row in self.rows.pop(key, []):
                group.remove(row)
            rows = []
            for value in values[key]:
                row = Adw.ActionRow(title=GLib.markup_escape_text(value))
                remove = Gtk.Button(icon_name="list-remove-symbolic", css_classes=["flat"],
                                    valign=Gtk.Align.CENTER, tooltip_text="Remove")
                remove.connect("clicked", lambda _, k=key, v=value: self.remove_value(k, v))
                row.add_suffix(remove)
                row.remove_button = remove
                group.add(row)
                rows.append(row)
            self.rows[key] = rows

    def _save(self, key, values):
        config = backend.set_folder_setting(self.window.get_config(), self.folder_name, key, values)
        self.window.get_application().update_config(config)
        self.refresh()
        if self.on_changed:
            self.on_changed()

    def add_values(self, key, *values):
        self._save(key, self.settings()[key] + [v for v in values if v.strip()])

    def remove_value(self, key, value):
        self._save(key, [v for v in self.settings()[key] if v != value])

    def _add_typed(self, key, row):
        text = row.get_text()
        endings = key in (IGNORED_FILE_ENDINGS, ONLY_FILE_ENDINGS)
        self.add_values(key, *(text.split() if endings else [text]))  # endings: several at once; paths may hold spaces
        row.set_text("")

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
        self.add_values(key, os.path.relpath(path, root))
