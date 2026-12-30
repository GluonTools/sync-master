"""The files of a folder on one device: look, rename, move and delete them and, for the direction "Chosen files", tick which
ones the other device has."""
import os
from types import SimpleNamespace

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Graphene, Gtk, Pango
from noserversync.synclib import FROM_MAIN, PARTIAL, TO_MAIN, Choice, delete_files, get_choice, path_on, synced_files_path

from . import backend, background
from .file_types import icon_for
from .move_window import MoveWindow
from .rename_window import problem_of
from .settings_window import open_path
from .widgets import natural_key

OPEN_UP_TO = 100        # files: with more, only the first folder starts open


class Item(GObject.Object):
    """A file or a folder of a device."""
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

    def count(self):
        return 1 if self.is_file else sum(child.count() for child in self.children)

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


class FilesWindow(Gtk.Window):
    def __init__(self, parent, config, device, folder, main, on_changed):
        """`device`: the one it is synced with; `on_changed()`: called when files, or the choice, were changed."""
        super().__init__(title=f"Files of {folder}", transient_for=parent, modal=True,
                         default_width=900, default_height=720)
        self.device, self.folder, self.main, self.on_changed = device, folder, main, on_changed
        self.direction = backend.folder_direction(config, device, folder)
        self.where = main               # the device whose files are shown
        self.root = self.free = self.choice = self.start = None
        self.touched = False            # whether something was ticked or unticked, and not saved
        self.working = False            # while files are renamed, moved or deleted
        self.deleted = set()            # here: their ticks are not missed
        self._jobs = background.Jobs()
        self._painting = False
        self._build_ui()
        self.connect("close-request", lambda *_: self.working)      # until it is said how it went
        self.load()

    @property
    def ticking(self):
        """Whether what the other device has is chosen here."""
        return self.direction == PARTIAL and self.where == self.main

    def _build_ui(self):
        header = Gtk.HeaderBar()
        self.device_buttons = {}
        switch = Gtk.Box(css_classes=["linked"], halign=Gtk.Align.CENTER)
        for name in (self.main, self.device):
            button = Gtk.ToggleButton(active=name == self.main, sensitive=name == self.main, child=Gtk.Label(
                label=name, css_classes=["device-main" if name == self.main else "device-other"]))
            if self.device_buttons:
                button.set_group(self.device_buttons[self.main])
            button.connect("toggled", lambda b, n=name: b.get_active() and self.show_device(n))
            self.device_buttons[name] = button
            switch.append(button)
        header.pack_start(switch)
        self.set_titlebar(header)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
        self.set_child(box)
        self.about = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        box.append(self.about)

        self.actions = Gio.SimpleActionGroup()
        self.insert_action_group("files", self.actions)
        bar = Gtk.Box(spacing=6)
        self.search = Gtk.SearchEntry(placeholder_text="Search", hexpand=True)
        self.search.connect("search-changed", lambda *_: self._show_rows())
        bar.append(self.search)
        self.buttons, menu = {}, Gio.Menu()
        for name, label, tooltip, do in (
                ("open", "Open", "In its own app (double click)", self.open_selected),
                ("rename", "Rename…", "F2", self.ask_name),
                ("move", "Move…", "To another subfolder", self.ask_where),
                ("delete", "Delete…", "To the trash of Sync Master (Delete)", self.ask_delete)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_, do=do: do())
            self.actions.add_action(action)
            self.buttons[name] = Gtk.Button(label=label, tooltip_text=tooltip, action_name=f"files.{name}")
            bar.append(self.buttons[name])
            menu.append(label, f"files.{name}")
        box.append(bar)
        self.missing = Gtk.Label(xalign=0, wrap=True, css_classes=["warning"], visible=False)
        box.append(self.missing)
        self.renamed = Gtk.Label(xalign=0, wrap=True, visible=False)
        box.append(self.renamed)

        self.store = Gio.ListStore(item_type=Item)
        self.tree = Gtk.TreeListModel.new(self.store, False, False, self._children_of)
        self.selection = Gtk.MultiSelection(model=self.tree)
        self.selection.connect("selection-changed", lambda *_: self._update_actions())
        self.selection.connect("items-changed", lambda *_: self._update_actions())
        self.view = Gtk.ColumnView(model=self.selection, vexpand=True)
        self.view.connect("activate", lambda _, position: self._activated(position))
        self.name_column = self._name_column()
        self.view.append_column(self.name_column)
        self.view.append_column(self._column("Size", lambda item: GLib.format_size(item.size)))
        self.next_column = self._column("Next sync", self._says)
        self.view.append_column(self.next_column)
        keys = Gtk.ShortcutController(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        for key, do in ((Gdk.KEY_space, self._toggle_selected), (Gdk.KEY_F2, lambda: self._activate("rename")),
                        (Gdk.KEY_Delete, lambda: self._activate("delete"))):
            keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.KeyvalTrigger.new(key, 0), action=Gtk.CallbackAction.new(
                lambda *_, do=do: do() or True)))
        self.view.add_controller(keys)
        self.scrolled = Gtk.ScrolledWindow(child=self.view, vexpand=True)
        box.append(self.scrolled)
        self.menu = Gtk.PopoverMenu(menu_model=menu, has_arrow=False, halign=Gtk.Align.START)
        self.menu.set_parent(self.scrolled)
        self.connect("destroy", lambda *_: self.menu.unparent())

        footer = Gtk.Box(spacing=12)
        self.status = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=["numeric"])
        footer.append(self.status)
        self.cancel_button = Gtk.Button(label="Cancel" if self.direction == PARTIAL else "Close", valign=Gtk.Align.CENTER)
        self.cancel_button.connect("clicked", lambda *_: self.close())
        footer.append(self.cancel_button)
        self.save_button = Gtk.Button(label="Save", css_classes=["suggested-action"], valign=Gtk.Align.CENTER,
                                      sensitive=False, visible=self.direction == PARTIAL,
                                      tooltip_text="Keep what is ticked. What was renamed, moved or deleted is done already")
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
            right_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
            right_click.connect("pressed", lambda _, count, x, y: self._pressed(cell, x, y, cell.get_child()))
            cell.get_child().add_controller(right_click)

        def bind(_, cell):
            item = cell.get_item().get_item()
            cell.get_child().set_list_row(cell.get_item())
            line = cell.get_child().get_child()
            line.icon.set_from_icon_name(icon_for(item.name) if item.is_file else "folder-symbolic")
            line.check.set_visible(self.ticking)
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
        return Gtk.ColumnViewColumn(factory=factory, expand=True, resizable=True)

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
            self.selection.select_item(position, True)
            self._activate("open")
        else:
            line.set_expanded(not line.get_expanded())

    # ----- the files -----

    def show_device(self, name):
        if name != self.where:
            self.where = name
            self.search.set_text("")
            self.load()

    def _says_about(self):
        """What the other side does with what is changed here."""
        here, there = self.where, self.device if self.where == self.main else self.main
        if self.ticking:
            return (f"Tick what {self.device} should have. The rest is taken off {self.device} at the next sync, after you "
                    f"accept it, and stays on {self.main}. What is added later to a ticked folder goes too.")
        if self.direction == (TO_MAIN if here == self.main else FROM_MAIN):
            return (f"What is renamed, moved or deleted here is changed only on {here}: this folder is synced only from "
                    f"{there} to {here}.")
        if self.direction == PARTIAL:
            return (f"What is renamed or moved here is done on {there} too at the next sync, once you accept it. What is "
                    f"deleted here stays on {there}, and is not ticked any more.")
        if self.direction == TO_MAIN:
            return (f"This folder is synced only from {here} to {there}, and nothing is deleted there: what is deleted here "
                    f"stays on {there}, and what is renamed or moved is copied with its new name.")
        return f"What is renamed, moved or deleted here is done on {there} too at the next sync, once you accept it."

    def load(self, select=(), expanded=None, said=""):
        """Read the files again. `select`: paths to show selected; `expanded`: the folders to open."""
        where = self.where
        self.root = None
        self.store.remove_all()
        self._update_actions()
        self.save_button.set_sensitive(False)
        self.about.set_text(self._says_about())
        self.name_column.set_title(f"On {where}")
        self.next_column.set_visible(self.ticking)
        self.missing.set_visible(False)
        self.renamed.set_visible(False)
        self.status.remove_css_class("warning")
        self.status.set_text(f"Reading the folder on {where}…")
        self._jobs.run("read", lambda: self._read(where), lambda result, error: self._show(result, error, select, expanded, said))

    def _read(self, where):
        config = backend.load_config()
        found = SimpleNamespace(away=backend.why_not_reachable(config, self.device, self.folder), choice=None, error=None,
                                first=not os.path.exists(synced_files_path(self.device, self.folder)))
        try:
            if where == self.main and self.direction == PARTIAL:
                files, there, found.free, found.choice, found.renamed, found.on_main = backend.files_to_choose(
                    config, self.device, self.folder)
                found.said = get_choice(config, self.device, self.folder)
            else:
                files, found.free = backend.folder_files(config, where, self.folder)
                there = ()
            found.root = build(f"All of {self.folder}", files, there)
        except Exception as error:      # the other device may still be looked at
            found.error = error
        return found

    def _show(self, found, error, select, expanded, said):
        error = error or found.error
        if found:
            self.device_buttons[self.device].set_sensitive(not found.away or self.where == self.device)
            self.device_buttons[self.device].set_tooltip_text(found.away or f"The files on {self.device}")
        if error:
            self.status.set_text(f"{said} The files could not be read: {error}".strip())
            self.status.add_css_class("warning")
            return
        self.root, self.free = found.root, found.free
        if found.first:
            self.about.set_text(f"{self._says_about()} This folder was not checked with {self.device} yet: check it before "
                                "renaming or deleting, or what has another name now is taken for a new file.")
        if self.ticking:
            self._show_choice(found)
        self._show_rows(expanded)
        self._select(select)
        self._update()
        if said:
            self.status.set_text(said)
            self.status.add_css_class("warning")
        self.save_button.set_sensitive(self.choice is not None)

    def _show_choice(self, found):
        if not self.touched:                    # else what was ticked and not saved stays
            self.choice = found.choice
        self.on_main = found.on_main
        self.start = found.said.chosen, found.said.left_out
        renamed = found.renamed
        self.renamed.set_text(f"{renamed} file{'s' if renamed != 1 else ''} renamed on {self.main} "
                              f"{'are' if renamed != 1 else 'is'} still ticked: the next sync renames "
                              f"{'them' if renamed != 1 else 'it'} on {self.device} too.")
        self.renamed.set_visible(renamed > 0)
        self._drop_missing()
        self.root.update(self.choice)

    # ----- what is selected -----

    def selected(self):
        """The items selected, without those inside others of them."""
        chosen = self.selection.get_selection()
        items = [self.tree.get_item(chosen.get_nth(i)).get_item() for i in range(chosen.get_size())]
        paths = {item.path for item in items}

        def inside(item):
            while item.parent is not None:
                item = item.parent
                if item.path in paths:
                    return True
            return False
        return [item for item in items if not inside(item)]

    def _update_actions(self):
        items = self.selected() if self.root is not None and not self.working else []
        files = bool(items) and self.root not in items
        for name, enabled in (("open", len(items) == 1), ("rename", files and len(items) == 1), ("move", files),
                              ("delete", files)):
            self.actions.lookup_action(name).set_enabled(enabled)

    def _activate(self, name):
        if self.actions.get_action_enabled(name):
            self.actions.activate_action(name, None)

    def _expanded(self):
        lines = [self.tree.get_item(i) for i in range(self.tree.get_n_items())]
        return {line.get_item().path for line in lines if line.get_expanded()}

    def _select(self, paths):
        """Select these, opening the folders they are in."""
        paths = set(paths)
        if not paths:
            return
        outer = {folder for path in paths for folder in self._folders(path)}
        first, i = None, 0
        self.selection.unselect_all()
        while i < self.tree.get_n_items():      # more appear as folders open
            line = self.tree.get_item(i)
            if line.get_item().path in outer:
                line.set_expanded(True)
            if line.get_item().path in paths:
                self.selection.select_item(i, False)
                first = i if first is None else first
            i += 1
        if first is not None:
            self.view.scroll_to(first, None, Gtk.ListScrollFlags.FOCUS, None)

    @staticmethod
    def _folders(path):
        while os.path.dirname(path):
            path = os.path.dirname(path)
            yield path

    def _pressed(self, cell, x, y, line):
        """Right click: the menu, for what is selected or, if it is not, for this one."""
        position = cell.get_position()
        if not self.selection.is_selected(position):
            self.selection.select_item(position, True)
        _, point = line.compute_point(self.scrolled, Graphene.Point().init(x, y))
        spot = Gdk.Rectangle()
        spot.x, spot.y, spot.width, spot.height = int(point.x), int(point.y), 1, 1
        self.menu.set_pointing_to(spot)
        self.menu.popup()

    # ----- what is done with them -----

    def _path_of(self, item):
        return os.path.realpath(path_on(str(backend.folder_link(self.where, self.folder)), item.path))

    def open_selected(self):
        item = self.selected()[0]

        def found(there, error):
            if there:
                open_path(self, there, folder=not item.is_file)
            else:
                self.status.set_text(f"{item.path} is not there any more.")

        def find():
            path = self._path_of(item)
            return path if os.path.exists(path) else None
        self._jobs.run("open", find, found)

    def _work(self, doing, work, renamed=True):
        """`work()` returns ({old path: new one}, [(path, why not)])."""
        where, expanded = self.where, self._expanded()
        self.working = True
        self._update_actions()
        self.status.remove_css_class("warning")
        self.status.set_text(doing)
        parts = (self.scrolled, self.search, self.save_button, self.cancel_button, *self.device_buttons.values())
        before = [part.get_sensitive() for part in parts]
        for part in parts:
            part.set_sensitive(False)

        def done(result, error):
            self.working = False
            for part, sensitive in zip(parts, before):
                part.set_sensitive(sensitive)
            moved, failed = result or ({}, [])
            if renamed and where == self.main and self.touched:
                for old, new in moved.items():
                    self.choice.move(old, new)
            for old, new in moved.items() if renamed else ():
                expanded.update([new + path[len(old):] for path in expanded if f"{path}/".startswith(f"{old}/")])
            if moved:
                self.on_changed()
            said = f"Nothing was done: {error}." if error else ""
            if failed:
                said = f"Not done for {failed[0][0]}: {failed[0][1]}" + (
                    f". And {len(failed) - 1} more." if len(failed) > 1 else ".")
            self.load(moved.values() if renamed else (), expanded, said)
        self._jobs.run("work", work, done)

    def ask_name(self):
        item = self.selected()[0]
        dialog = Adw.MessageDialog(transient_for=self, modal=True, heading=f"Rename {item.name}")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        entry = Gtk.Entry(text=item.name, activates_default=True, width_chars=40)
        note = Gtk.Label(xalign=0, wrap=True, css_classes=["warning"], visible=False)
        box.append(entry)
        box.append(note)
        dialog.set_extra_child(box)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("rename", "Rename")
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("rename")

        def written(*_):
            name = entry.get_text()
            refused = not name.strip() or "/" in name or name in (".", "..")
            problem = problem_of(name) if name != item.name else ""
            note.set_text(problem if refused else f"Some phones and sticks do not accept it: {problem}" if problem else "")
            note.set_visible(bool(note.get_text()))
            dialog.set_response_enabled("rename", not refused and name != item.name)
        entry.connect("changed", written)
        written()
        dialog.connect("response", lambda _, response: response == "rename" and self.rename(item, entry.get_text()))
        self.dialog, dialog.entry, dialog.note = dialog, entry, note
        dialog.present()
        entry.grab_focus()
        stem = os.path.splitext(item.name)[0] if item.is_file else item.name
        entry.select_region(0, len(stem))

    def rename(self, item, name):
        where = self.where
        self._work("Renaming…", lambda: backend.rename_file(where, self.folder, item.path, name))

    def ask_where(self):
        items = self.selected()
        self.move_window = MoveWindow(self, self.folder, items, self.root, lambda into: self.move(items, into))
        self.move_window.present()

    def move(self, items, into):
        where, paths = self.where, [item.path for item in items]
        self._work("Moving…", lambda: backend.move_files(where, self.folder, paths, into))

    def ask_delete(self):
        items = self.selected()
        count = sum(item.count() for item in items)
        what = items[0].name if len(items) == 1 else f"{len(items)} files and folders"
        there = self.device if self.where == self.main else self.main
        both = self.direction not in (FROM_MAIN, TO_MAIN, PARTIAL) or (self.where == self.main and self.direction != TO_MAIN)
        body = [f"{count} file{'s' if count != 1 else ''}, {GLib.format_size(sum(item.size for item in items))}, "
                f"go from {self.where} to the trash of Sync Master, on this computer, where they can be restored."]
        if any(not item.is_file for item in items):
            body.append("What a folder has that is not synced goes too.")
        body.append(f"The next sync will offer to delete them on {there} too, and on the other devices synced with this folder."
                    if both and self.where == self.main else f"The next sync will offer to delete them on {there} too."
                    if both else f"They stay on {there}, if they are there.")
        dialog = Adw.MessageDialog(transient_for=self, modal=True, heading=f"Delete {what}?", body="\n\n".join(body))
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _, response: response == "delete" and self.delete(items))
        self.dialog = dialog
        dialog.present()

    def delete(self, items):
        where, paths = self.where, [item.path for item in items]

        def work():
            done, failed = delete_files(backend.load_config(), where, self.folder, paths)
            if where == self.main:
                self.deleted.update(done)
            return dict.fromkeys(done), failed
        self._work("Deleting…", work, renamed=False)

    # ----- what is chosen -----

    def _drop_missing(self):
        """What was chosen and is not on the main device any more: renamed, perhaps."""
        known = set()

        def add(item):
            known.add(item.path)
            for child in item.children:
                add(child)
        add(self.root)
        gone = sorted(path for path in self.choice.chosen - known
                      if not any(f"{path}/".startswith(f"{deleted}/") for deleted in self.deleted))
        self.choice.chosen &= known
        self.choice.left_out &= known
        if gone:
            self.missing.set_text(f"Chosen, but not on {self.main} any more: {', '.join(gone[:5])}"
                                  f"{f' and {len(gone) - 5} more' if len(gone) > 5 else ''}. "
                                  "If it has another name now, tick that one.")
            self.missing.set_visible(True)

    def _show_rows(self, expanded=None):
        """`expanded`: the folders to open, instead of all when they are few."""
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
        self.tree.set_autoexpand(expanded is None and count <= OPEN_UP_TO)
        self.store.splice(0, self.store.get_n_items(), [self.root])
        self.tree.get_item(0).set_expanded(True)
        i = 1
        while expanded and i < self.tree.get_n_items():         # more appear as they open
            if self.tree.get_item(i).get_item().path in expanded:
                self.tree.get_item(i).set_expanded(True)
            i += 1

    def _toggle_selected(self):
        items = self.selected() if self.ticking and self.root is not None else []
        chosen = not all(item.state is True for item in items)
        for item in items:
            self.toggle(item, chosen)

    def toggle(self, item, chosen=None):
        """Tick it, or untick it if all of it is ticked."""
        self.touched = True
        self.choice.set(item.path, item.state is not True if chosen is None else chosen, is_file=item.is_file)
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
        if not self.ticking:
            count = root.count()
            free = f" · {GLib.format_size(self.free)} free on {self.where}" if self.free is not None else ""
            self.status.set_text(f"{count} file{'s' if count != 1 else ''}, {GLib.format_size(root.size)}{free}")
            return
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
                self.on_changed()
                self.close()
            self._jobs.run("remember", lambda: backend.remember_choice(self.device, self.folder, self.on_main), remembered)
        else:
            self.close()
