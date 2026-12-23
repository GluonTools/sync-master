"""The files that syncs replaced or deleted, to put back."""
import itertools
import logging

from gi.repository import Gio, GLib, GObject, Gtk, Pango
from noserversync.synclib import restore_from_trash, trash_files

from . import backend, background

log = logging.getLogger(__name__)


class Item(GObject.Object):
    def __init__(self, kept):
        super().__init__()
        self.kept = kept
        self.text = f"{kept.path} {kept.device} {kept.folder} {kept.date}".lower()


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
        super().__init__(title="Restore Files", transient_for=parent, modal=True, default_width=900, default_height=600)
        self.on_restored = on_restored
        self.restoring = False
        self._jobs, self._numbers = background.Jobs(), itertools.count()
        self.connect("close-request", lambda *_: self.restoring)        # until it is said how it went
        header = Gtk.HeaderBar()
        self.search = Gtk.SearchEntry(placeholder_text="Search", width_chars=30)
        self.search.connect("search-changed", lambda *_: self.filter.changed(Gtk.FilterChange.DIFFERENT))
        header.set_title_widget(self.search)
        self.set_titlebar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
        self.set_child(box)
        box.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], label=(
            "Each file goes back where it was, on its device. What is there now is kept in the trash. The next check "
            "shows it as new or changed, to copy it to the other side.")))
        self.store = Gio.ListStore(item_type=Item)
        self.filter = Gtk.CustomFilter.new(
            lambda item: all(word in item.text for word in self.search.get_text().lower().split()))
        self.selection = Gtk.MultiSelection(model=Gtk.FilterListModel(model=self.store, filter=self.filter))
        self.selection.connect("selection-changed", lambda *_: self._update())
        self.selection.connect("items-changed", lambda *_: self._update())
        view = Gtk.ColumnView(model=self.selection, vexpand=True)
        for title, text, expand in (("File", lambda k: k.path, True), ("Folder", lambda k: k.folder, False),
                                    ("Device", lambda k: k.device, False), ("Synced", lambda k: k.date[:16], False),
                                    ("Size", lambda k: GLib.format_size(k.size), False)):
            view.append_column(self._column(title, text, expand))
        box.append(Gtk.ScrolledWindow(child=view, vexpand=True))
        footer = Gtk.Box(spacing=12)
        self.status = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=["dim-label"])
        footer.append(self.status)
        self.restore_button = Gtk.Button(label="Restore", css_classes=["suggested-action"], valign=Gtk.Align.CENTER)
        self.restore_button.connect("clicked", lambda *_: self.restore_selected())
        footer.append(self.restore_button)
        box.append(footer)
        self.load()

    @staticmethod
    def _column(title, text, expand):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _, cell: cell.set_child(
            Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE if expand else Pango.EllipsizeMode.NONE)))

        def bind(_, cell):
            shown = text(cell.get_item().kept)
            cell.get_child().set_text(shown)
            cell.get_child().set_tooltip_text(shown if expand else None)
        factory.connect("bind", bind)
        return Gtk.ColumnViewColumn(title=title, factory=factory, expand=expand, resizable=True)

    def load(self, said=""):
        """Read the trash again; `said` stays in the status line."""
        self.status.set_text(said or "Reading the trash…")

        def show(files, error):
            self.store.splice(0, self.store.get_n_items(), [Item(kept) for kept in files or ()])
            if error:
                self.status.set_text(f"The trash could not be read: {error}")
            elif not said:
                self.status.set_text("" if files else "The trash is empty.")
            self._update()
        self._jobs.run("load", trash_files, show)

    def selected(self):
        chosen = self.selection.get_selection()
        return [self.selection.get_item(chosen.get_nth(i)).kept for i in range(chosen.get_size())]

    def _update(self):
        files = self.selected()
        places = {(kept.device, kept.folder, kept.path) for kept in files}
        self.restore_button.set_sensitive(bool(files) and len(places) == len(files) and not self.restoring)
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
