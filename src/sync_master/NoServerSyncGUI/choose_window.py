"""Choose which files and subfolders of the main device's folder another device has: the direction "Chosen files"."""
import os

from gi.repository import Gdk, Gio, GLib, GObject, Gtk, Pango
from noserversync.synclib import Choice, get_choice

from . import backend, background
from .widgets import icon_for, natural_key

OPEN_UP_TO = 100        # files: with more, only the first folder starts open


class Item(GObject.Object):
    """A file or a folder of the main device."""
    __gtype_name__ = "SyncMasterChoiceItem"
    changed = GObject.Property(type=int, default=0)

    def __init__(self, name, path, size=None, there=False):
        super().__init__()
        self.name, self.path, self.parent, self.children = name, path, None, []
        self.is_file, self.size, self.there = size is not None, size or 0, there
        self.shown = True       # in the search
        self.state = False      # chosen: True, False, or None for a part of it
        self.chosen = self.to_copy = self.to_take_off = 0       # bytes

    def update(self, choice, inherited=False):
        """Find out what `choice` says of it and what is inside."""
        own = self.path in choice.chosen or (inherited and self.path not in choice.left_out)
        if self.is_file:
            now = (own, self.size if own else 0, self.size if own and not self.there else 0,
                   self.size if self.there and not own else 0)
        else:
            for child in self.children:
                child.update(choice, own)
            states = {child.state for child in self.children}
            now = (states.pop() if len(states) == 1 else own if not states else None,
                   *(sum(getattr(child, name) for child in self.children)
                     for name in ("chosen", "to_copy", "to_take_off")))
        if now != (self.state, self.chosen, self.to_copy, self.to_take_off):
            self.state, self.chosen, self.to_copy, self.to_take_off = now
            self.changed += 1

    def search(self, words, inside=False):
        """Whether it is shown: its path has all the words, or something inside does."""
        found = inside or all(word in self.path.lower() for word in words)
        within = [child.search(words, found) for child in self.children]
        self.shown = found or any(within)
        return self.shown


def build(name, files, there):
    """The tree of `files`, {path: size}. `there`: those the device has."""
    root = Item(name, ".")
    folders = {"": root}

    def folder(path):
        if path not in folders:
            item = folders[path] = Item(os.path.basename(path), path)
            item.parent = folder(os.path.dirname(path))
            item.parent.children.append(item)
        return folders[path]

    for path, size in files.items():
        item = Item(os.path.basename(path), path, size, path in there)
        item.parent = folder(os.path.dirname(path))
        item.parent.children.append(item)
    for item in folders.values():
        item.children.sort(key=lambda child: (child.is_file, natural_key(child.name)))
        item.size = 0
    for path in sorted(folders, key=lambda p: (p != "", p.count("/")), reverse=True):      # the inner ones first
        folders[path].size = sum(child.size for child in folders[path].children)
    return root


class ChooseWindow(Gtk.Window):
    def __init__(self, parent, config, device, folder, main, on_saved):
        """`on_saved()`: called when the choice was changed."""
        super().__init__(title=f"Files of {folder} for {device}", transient_for=parent, modal=True,
                         default_width=860, default_height=700)
        self.device, self.folder, self.main, self.on_saved = device, folder, main, on_saved
        self.root = None
        self.free = None
        self._jobs = background.Jobs()
        self._painting = False
        self._build_ui()
        self._jobs.run("read", lambda: self._read(config), self._show)

    def _build_ui(self):
        header = Gtk.HeaderBar()
        title = Gtk.Box(halign=Gtk.Align.CENTER)
        title.append(Gtk.Label(label=f"{self.folder}: files for  ", css_classes=["title"]))
        title.append(Gtk.Label(label=self.device, css_classes=["title", "device-other"]))
        header.set_title_widget(title)
        self.set_titlebar(header)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
        self.set_child(box)
        box.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], label=(
            f"Tick what {self.device} should have. The rest is taken off {self.device} at the next sync, after you "
            f"accept it, and stays on {self.main}. What is added later to a ticked folder goes too.")))
        self.search = Gtk.SearchEntry(placeholder_text="Search")
        self.search.connect("search-changed", lambda *_: self._show_rows())
        box.append(self.search)
        self.missing = Gtk.Label(xalign=0, wrap=True, css_classes=["warning"], visible=False)
        box.append(self.missing)
        self.renamed = Gtk.Label(xalign=0, wrap=True, visible=False)
        box.append(self.renamed)

        self.store = Gio.ListStore(item_type=Item)
        self.tree = Gtk.TreeListModel.new(self.store, False, False, self._children_of)
        self.selection = Gtk.SingleSelection(model=self.tree)
        self.view = Gtk.ColumnView(model=self.selection, vexpand=True)
        self.view.connect("activate", lambda _, position: self._activated(position))
        self.view.append_column(self._name_column())
        self.view.append_column(self._column("Size", lambda item: GLib.format_size(item.size)))
        self.view.append_column(self._column("Next sync", self._says))
        keys = Gtk.ShortcutController(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.KeyvalTrigger.new(Gdk.KEY_space, 0), action=Gtk.CallbackAction.new(
            lambda *_: self.toggle(self.selection.get_selected_item().get_item()) or True
            if self.selection.get_selected_item() else False)))
        self.view.add_controller(keys)
        box.append(Gtk.ScrolledWindow(child=self.view, vexpand=True))

        footer = Gtk.Box(spacing=12)
        self.status = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=["numeric"],
                                label=f"Reading the folder on {self.main}…")
        footer.append(self.status)
        self.cancel_button = Gtk.Button(label="Cancel", valign=Gtk.Align.CENTER)
        self.cancel_button.connect("clicked", lambda *_: self.close())
        footer.append(self.cancel_button)
        self.save_button = Gtk.Button(label="Save", css_classes=["suggested-action"], valign=Gtk.Align.CENTER,
                                      sensitive=False)
        self.save_button.connect("clicked", lambda *_: self.save())
        footer.append(self.save_button)
        box.append(footer)

    # ----- the rows -----

    @staticmethod
    def _children_of(item):
        if item.is_file:
            return None
        store = Gio.ListStore(item_type=Item)
        store.splice(0, 0, [child for child in item.children if child.shown])
        return store

    def _name_column(self):
        factory = Gtk.SignalListItemFactory()

        def setup(_, cell):
            line = Gtk.Box(spacing=6)
            line.check, line.icon = Gtk.CheckButton(focusable=False), Gtk.Image()
            line.label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
            for part in (line.check, line.icon, line.label):
                line.append(part)
            line.check.connect("toggled", lambda *_: self._painting or self.toggle(cell.get_item().get_item()))
            cell.set_child(Gtk.TreeExpander(child=line))

        def bind(_, cell):
            item = cell.get_item().get_item()
            cell.get_child().set_list_row(cell.get_item())
            line = cell.get_child().get_child()
            line.icon.set_from_icon_name(icon_for(item.name) if item.is_file else "folder-symbolic")
            line.label.set_text(item.name)
            line.label.set_tooltip_text(item.path if item.path != "." else self.folder)

            def paint(*_):
                self._painting = True
                line.check.set_active(item.state is True)
                line.check.set_inconsistent(item.state is None)
                self._painting = False
            self._follow(cell, item, paint)
        factory.connect("setup", setup)
        factory.connect("bind", bind)
        factory.connect("unbind", self._unfollow)
        return Gtk.ColumnViewColumn(title=f"On {self.main}", factory=factory, expand=True, resizable=True)

    def _column(self, title, text):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _, cell: cell.set_child(Gtk.Label(xalign=0, css_classes=["numeric"])))

        def bind(_, cell):
            item = cell.get_item().get_item()
            self._follow(cell, item, lambda *_: cell.get_child().set_text(text(item)))
        factory.connect("bind", bind)
        factory.connect("unbind", self._unfollow)
        return Gtk.ColumnViewColumn(title=title, factory=factory, resizable=True)

    @staticmethod
    def _follow(cell, item, paint):
        paint()
        cell.followed = item, item.connect("notify::changed", paint)

    @staticmethod
    def _unfollow(_, cell):
        item, handler = cell.followed
        item.disconnect(handler)

    @staticmethod
    def _says(item):
        return ", ".join(f"{what} {GLib.format_size(size)}" for what, size in
                         (("copy", item.to_copy), ("take off", item.to_take_off)) if size)

    def _activated(self, position):
        line = self.tree.get_item(position)
        if line.get_item().is_file:
            self.toggle(line.get_item())
        else:
            line.set_expanded(not line.get_expanded())

    # ----- what is chosen -----

    def _read(self, config):
        files, there, free, choice, renamed, on_main = backend.files_to_choose(config, self.device, self.folder)
        return (build(f"All of {self.folder}", files, there), free, choice, renamed,
                get_choice(config, self.device, self.folder), on_main)

    def _show(self, result, error):
        if error:
            self.status.set_text(f"The files could not be read: {error}")
            return
        self.root, self.free, self.choice, renamed, before, self.on_main = result
        self.start = before.chosen, before.left_out
        self.renamed.set_text(f"{renamed} file{'s' if renamed != 1 else ''} renamed on {self.main} "
                              f"{'are' if renamed != 1 else 'is'} still ticked: the next sync renames "
                              f"{'them' if renamed != 1 else 'it'} on {self.device} too.")
        self.renamed.set_visible(renamed > 0)
        self._drop_missing()
        self.root.update(self.choice)
        self._show_rows()
        self._update()
        self.save_button.set_sensitive(True)

    def _drop_missing(self):
        """What was chosen and is not on the main device any more: renamed, perhaps."""
        known = set()

        def add(item):
            known.add(item.path)
            for child in item.children:
                add(child)
        add(self.root)
        gone = sorted(self.choice.chosen - known)
        self.choice.chosen &= known
        self.choice.left_out &= known
        if gone:
            self.missing.set_text(f"Chosen, but not on {self.main} any more: {', '.join(gone[:5])}"
                                  f"{f' and {len(gone) - 5} more' if len(gone) > 5 else ''}. "
                                  "If it has another name now, tick that one.")
            self.missing.set_visible(True)

    def _show_rows(self):
        if self.root is None:
            return
        words = self.search.get_text().lower().split()
        self.root.search(words)
        self.root.shown = True
        count = 0

        def shown(item):
            nonlocal count
            count += item.is_file
            for child in item.children if count <= OPEN_UP_TO else ():
                if child.shown:
                    shown(child)
        shown(self.root)
        self.tree.set_autoexpand(count <= OPEN_UP_TO)
        self.store.splice(0, self.store.get_n_items(), [self.root])
        self.tree.get_item(0).set_expanded(True)

    def toggle(self, item):
        """Tick it, or untick it if all of it is ticked."""
        self.choice.set(item.path, item.state is not True, is_file=item.is_file)
        self.root.update(self.choice)
        parent = item.parent
        while parent is not None:           # a folder says the same as all it has: it shows it like that
            if parent.state is not None and self.choice.has(parent.path) != parent.state:
                self.choice.set(parent.path, parent.state)
            parent = parent.parent
        self._update()
        item.changed += 1                   # its check button was changed by the click, whatever it ends as

    def _update(self):
        root = self.root
        parts = [f"{GLib.format_size(root.chosen)} chosen of {GLib.format_size(root.size)}"]
        parts += [f"{GLib.format_size(size)} to {what}" for what, size in
                  (("copy", root.to_copy), ("take off", root.to_take_off)) if size]
        fits = self.free is None or root.to_copy <= self.free + root.to_take_off
        if self.free is not None:
            parts.append(f"{GLib.format_size(self.free)} free on {self.device}")
        self.status.set_text(" · ".join(parts) + ("" if fits else ": it does not fit"))
        (self.status.remove_css_class if fits else self.status.add_css_class)("warning")

    def save(self):
        if (self.choice.chosen, self.choice.left_out) != self.start:
            backend.save_choice(self.device, self.folder, Choice(self.choice.chosen, self.choice.left_out))
            self.save_button.set_sensitive(False)

            def remembered(*_):
                self.on_saved()
                self.close()
            self._jobs.run("remember", lambda: backend.remember_choice(self.device, self.folder, self.on_main), remembered)
        else:
            self.close()
