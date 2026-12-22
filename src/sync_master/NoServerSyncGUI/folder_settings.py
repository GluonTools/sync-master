"""A folder's settings: the file endings, files and subfolders to leave out of (or keep in) the sync."""
import os

from gi.repository import Adw, Gtk
from noserversync.synclib import IGNORED, IGNORED_FILE_ENDINGS, NOT_IGNORED, ONLY_FILE_ENDINGS

from . import backend
from .dialogs import choose_folder

ENDINGS = (ONLY_FILE_ENDINGS, IGNORED_FILE_ENDINGS)

# (setting, title, description, title of its entry)
GROUPS = [
    (IGNORED_FILE_ENDINGS, "Ignored file endings", "Files with these endings are left out.",
     "Add endings (ex: .gz .aux)"),
    (IGNORED, "Ignored files and subfolders", "Left out, with everything inside them.",
     "Add a path inside the folder (ex: logseq/bak)"),
    (NOT_IGNORED, "Never ignored", "Kept in the sync even if a list above leaves them out.",
     "Add a path inside the folder"),
    (ONLY_FILE_ENDINGS, "Only file endings", "If there are any, files with other endings are left out.",
     "Add endings (ex: md txt)"),
]


class FolderSettingsDialog(Adw.Dialog):
    """Each change is saved at once; `on_changed()` runs after it.

    `root` is the folder on the main device (None if unknown): where the
    chooser starts, and what chosen subfolders must be inside of.
    """

    def __init__(self, window, folder_name, root, on_changed):
        super().__init__(title=f"Settings of {folder_name}", content_width=560, content_height=640)
        self.window = window
        self.folder_name = folder_name
        self.root = root
        self.on_changed = on_changed
        self.groups: dict[str, Adw.PreferencesGroup] = {}
        self.rows: dict[str, list[Adw.ActionRow]] = {}

        page = Adw.PreferencesPage()
        for key, title, description, entry_title in GROUPS:
            group = Adw.PreferencesGroup(title=title, description=description)
            group.entry = Adw.EntryRow(title=entry_title, show_apply_button=True)
            group.entry.connect("apply", self._on_apply, key)
            if key not in ENDINGS:
                browse = Gtk.Button(icon_name="folder-open-symbolic", valign=Gtk.Align.CENTER,
                                    css_classes=["flat"], tooltip_text="Choose a subfolder",
                                    sensitive=bool(root and os.path.isdir(root)))
                browse.connect("clicked", self._on_browse, key)
                group.entry.add_suffix(browse)
            group.add(group.entry)
            self.groups[key] = group
            self.rows[key] = []
            page.add(group)
            self._fill(key)

        self.toasts = Adw.ToastOverlay(child=page)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)

    def _values(self, key) -> list:
        return backend.folder_settings(self.window.get_config(), self.folder_name)[key]

    def _fill(self, key):
        group = self.groups[key]
        for row in self.rows[key]:
            group.remove(row)
        self.rows[key] = []
        for value in self._values(key):
            row = Adw.ActionRow(use_markup=False, title=str(value))
            row.remove_button = Gtk.Button(icon_name="list-remove-symbolic", valign=Gtk.Align.CENTER,
                                           css_classes=["flat"], tooltip_text="Remove from this list")
            row.remove_button.connect("clicked", lambda _, v=value: self._save(
                key, [other for other in self._values(key) if other != v]))
            row.add_suffix(row.remove_button)
            group.add(row)
            self.rows[key].append(row)

    def _save(self, key, values):
        config = backend.set_folder_setting(self.window.get_config(), self.folder_name, key, values)
        self.window.get_application().update_config(config)
        self._fill(key)
        self.on_changed()

    def _on_apply(self, entry, key):
        text = entry.get_text().strip()
        # endings are separated by spaces; a path is one entry, as it may contain them
        new = text.split() if key in ENDINGS else [text] if text else []
        entry.set_text("")
        if new:
            self._save(key, self._values(key) + new)

    def _on_browse(self, _button, key):
        choose_folder(self.window, lambda path: self.use_chosen(key, path), initial_folder=self.root,
                      title=f"A subfolder of {self.folder_name}")

    def use_chosen(self, key, path):
        """Add the chosen subfolder, as a path relative to the synced folder."""
        relative = os.path.relpath(os.path.realpath(path), os.path.realpath(self.root)) if self.root else ".."
        if relative == "." or relative.split(os.sep)[0] == "..":
            self.toasts.add_toast(Adw.Toast(use_markup=False, title=f"Choose a folder inside {self.folder_name}"))
            return
        self._save(key, self._values(key) + [relative.replace(os.sep, "/")])
