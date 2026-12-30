"""The files that syncs replaced or deleted, to look at and put back."""
import itertools
import logging
import os
from pathlib import Path

from gi.repository import Gio, GLib, GObject, Gtk, Pango
from noserversync.synclib import DEVICES_DEFAULT_PATH, TRASH_FOLDER_NAME, restore_from_trash, trash_files

from . import backend, background
from .file_types import icon_for
from .widgets import natural_key

log = logging.getLogger(__name__)


class Row(GObject.Object):
    """A file in the trash, or a folder to open."""

    def __init__(self, name, kept=None):
        super().__init__()
        self.name, self.kept, self.children = name, kept, []

    def files(self):
        if self.kept:
            yield self.kept
        for child in self.children:
            yield from child.files()


OPEN_UP_TO = 100        # files: with more, the folders start closed
BY_FOLDER, BY_SYNC = "folder", "sync"


def build_rows(files, by):
    """The rows at the top, with the rest inside. BY_FOLDER: device, folder, subfolders. BY_SYNC: what each did."""
    root = Row("")
    inside = {(): root}
    for kept in files:
        *folders, name = kept.path.split("/")
        parts = [kept.device, kept.folder, *folders] if by == BY_FOLDER else [
            f"{kept.date} · {kept.folder} on {kept.device}", *folders]
        for depth in range(1, len(parts) + 1):
            key = tuple(parts[:depth])
            if key not in inside:
                inside[key] = Row(parts[depth - 1])
                inside[key[:-1]].children.append(inside[key])
        inside[tuple(parts)].children.append(Row(name, kept))

    def order(row):         # versions of a file stay with the last one first, and so do syncs
        if by == BY_FOLDER or row is not root:
            row.children.sort(key=lambda child: (child.kept is not None, natural_key(child.name)))
        for child in row.children:
            order(child)
    order(root)
    return root.children


def path_in_trash(kept):
    return Path(DEVICES_DEFAULT_PATH, TRASH_FOLDER_NAME, kept.device, kept.folder, kept.date, kept.path)


def restore(files):
    """Put these back. Returns (those restored, [(file, why it could not be)])."""
    config, restored, failed = backend.load_config(), [], []
    for kept in files:
        try:
            restore_from_trash(config, kept)
            restored.append(kept)
        except Exception as error:      # one file never stops the others
            log.warning("%s in %s on %s could not be restored: %s", kept.path, kept.folder, kept.device, error)
            failed.append((kept, getattr(error, "strerror", None) or str(error) or type(error).__name__))
    return restored, failed


class TrashWindow(Gtk.Window):
    def __init__(self, parent, on_restored):
        """`on_restored(folders)`: called with the names of the folders that have files back."""
        super().__init__(title="Trash", transient_for=parent, modal=True, default_width=900, default_height=600)
        self.on_restored = on_restored
        self.restoring = False
        self._jobs, self._numbers = background.Jobs(), itertools.count()
        self.connect("close-request", lambda *_: self.restoring)        # until it is said how it went
        header = Gtk.HeaderBar()
        self.search = Gtk.SearchEntry(placeholder_text="Search", width_chars=30)
        self.search.connect("search-changed", lambda *_: self._show_rows())
        header.set_title_widget(self.search)
        self.by_buttons = {}
        switch = Gtk.Box(css_classes=["linked"])
        for by, label, tooltip in ((BY_FOLDER, "Folders", "As they are on each device"),
                                   (BY_SYNC, "Syncs", "What each sync replaced or deleted, the last one first")):
            button = Gtk.ToggleButton(label=label, tooltip_text=tooltip, active=by == BY_FOLDER)
            if self.by_buttons:
                button.set_group(self.by_buttons[BY_FOLDER])
            self.by_buttons[by] = button
            switch.append(button)
        self.by_buttons[BY_SYNC].connect("toggled", lambda *_: self._show_rows())
        header.pack_start(switch)
        self.set_titlebar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
        self.set_child(box)
        box.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], label=(
            "Double-click a file to look at it. A restored one goes back where it was, on its device, and what is there "
            "now is kept in the trash. The next check shows it as new or changed, to copy it to the other side.")))
        self.files = []             # all there is
        self.store = Gio.ListStore(item_type=Row)
        self.tree = Gtk.TreeListModel.new(self.store, False, False, self._children_of)
        self.selection = Gtk.MultiSelection(model=self.tree)
        self.selection.connect("selection-changed", lambda *_: self._update())
        self.selection.connect("items-changed", lambda *_: self._update())
        self.view = Gtk.ColumnView(model=self.selection, vexpand=True)
        self.view.connect("activate", lambda _, position: self._activated(position))
        self.view.append_column(self._name_column())
        self.view.append_column(self._column("Synced", lambda row: row.kept.date[:16] if row.kept else ""))
        self.view.append_column(self._column("Size", self._size_of))
        box.append(Gtk.ScrolledWindow(child=self.view, vexpand=True))
        footer = Gtk.Box(spacing=12)
        self.status = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=["dim-label"])
        footer.append(self.status)
        self.open_button = Gtk.Button(label="Open", valign=Gtk.Align.CENTER, tooltip_text="Look at this version")
        self.open_button.connect("clicked", lambda *_: self.open_file(self.selected()[0]))
        self.show_button = Gtk.Button(label="Show in Folder", valign=Gtk.Align.CENTER,
                                      tooltip_text="Where the trash keeps it, in the file manager")
        self.show_button.connect("clicked", lambda *_: self.open_file(self.selected()[0], containing=True))
        footer.append(self.open_button)
        footer.append(self.show_button)
        self.restore_button = Gtk.Button(label="Restore", css_classes=["suggested-action"], valign=Gtk.Align.CENTER)
        self.restore_button.connect("clicked", lambda *_: self.restore_selected())
        footer.append(self.restore_button)
        box.append(footer)
        self.load()

    @staticmethod
    def _children_of(row):
        if row.kept:
            return None
        store = Gio.ListStore(item_type=Row)
        store.splice(0, 0, row.children)
        return store

    @staticmethod
    def _name_column():
        factory = Gtk.SignalListItemFactory()

        def setup(_, cell):
            line = Gtk.Box(spacing=6)
            line.icon, line.label = Gtk.Image(), Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
            line.append(line.icon)
            line.append(line.label)
            cell.set_child(Gtk.TreeExpander(child=line))

        def bind(_, cell):
            row = cell.get_item().get_item()
            cell.get_child().set_list_row(cell.get_item())
            line = cell.get_child().get_child()
            line.icon.set_from_icon_name(icon_for(row.name) if row.kept else "folder-symbolic")
            line.label.set_text(row.name)
            line.label.set_tooltip_text(
                f"{row.kept.path}\nin {row.kept.folder}, on {row.kept.device}" if row.kept else row.name)
        factory.connect("setup", setup)
        factory.connect("bind", bind)
        return Gtk.ColumnViewColumn(title="File", factory=factory, expand=True, resizable=True)

    @staticmethod
    def _column(title, text):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _, cell: cell.set_child(Gtk.Label(xalign=0, css_classes=["numeric"])))
        factory.connect("bind", lambda _, cell: cell.get_child().set_text(text(cell.get_item().get_item())))
        return Gtk.ColumnViewColumn(title=title, factory=factory, resizable=True)

    @staticmethod
    def _size_of(row):
        files = list(row.files())
        size = GLib.format_size(sum(kept.size for kept in files))
        return size if row.kept else f"{size}, {len(files)} file{'s' if len(files) != 1 else ''}"

    def _show_rows(self):
        words = self.search.get_text().lower().split()
        files = [kept for kept in self.files if all(
            word in f"{kept.path} {kept.device} {kept.folder} {kept.date}".lower() for word in words)]
        self.tree.set_autoexpand(bool(words) or len(files) <= OPEN_UP_TO)
        self.store.splice(0, self.store.get_n_items(),
                          build_rows(files, BY_SYNC if self.by_buttons[BY_SYNC].get_active() else BY_FOLDER))
        self._update()

    def _activated(self, position):
        line = self.tree.get_item(position)
        if line.get_item().kept:
            self.open_file(line.get_item().kept)
        else:
            line.set_expanded(not line.get_expanded())

    def open_file(self, kept, containing=False):
        """In its own app, or in the file manager."""
        from .settings_window import open_path
        path = path_in_trash(kept)
        if os.path.isfile(path):
            open_path(self, path, containing=containing)
        else:
            self.status.set_text(f"{kept.path} is not in the trash any more.")

    def load(self, said=""):
        """Read the trash again; `said` stays in the status line."""
        self.status.set_text(said or "Reading the trash…")

        def show(files, error):
            self.files = files or []
            self._show_rows()
            if error:
                self.status.set_text(f"The trash could not be read: {error}")
            elif not said:
                self.status.set_text("" if files else "The trash is empty.")
        self._jobs.run("load", trash_files, show)

    def selected(self):
        chosen = self.selection.get_selection()
        rows = [self.tree.get_item(chosen.get_nth(i)).get_item() for i in range(chosen.get_size())]
        return list(dict.fromkeys(kept for row in rows for kept in row.files()))    # a folder: all in it

    def _update(self):
        files = self.selected()
        places = {(kept.device, kept.folder, kept.path) for kept in files}
        self.restore_button.set_sensitive(bool(files) and len(places) == len(files) and not self.restoring)
        for button in (self.open_button, self.show_button):
            button.set_sensitive(len(files) == 1)
        self.restore_button.set_label(f"Restore {len(files)}" if len(files) > 1 else "Restore")
        self.restore_button.set_tooltip_text(
            "Choose one version of each file" if len(places) < len(files) else "Put the selected files back")

    def restore_selected(self):
        files = self.selected()
        self.restoring = True
        self._update()
        self.status.set_text("Restoring…")

        def done(result, error):
            self.restoring = False
            restored, failed = result or ([], [])
            said = f"{len(restored)} file{'s' if len(restored) != 1 else ''} restored."
            if error:
                said = f"Nothing was restored: {error}"
            elif failed:
                said += f" {len(failed)} could not be: " + "; ".join(
                    f"{kept.path}: {why}" for kept, why in failed[:5]) + ("…" if len(failed) > 5 else "")
            if restored:
                self.on_restored({kept.folder for kept in restored})
            self.load(said)
        self._jobs.run(("restore", next(self._numbers)), lambda: restore(files), done)
