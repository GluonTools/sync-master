"""Review the differences of one folder between the main device and another, and sync them.

Files are shown as a tree: what happened (new, changed, deleted, changed on
both sides), then the folders they are in, relative to the synced folder. Rows
can be selected like files in a file manager (click, Ctrl+click, Shift+click,
Ctrl+A, Shift+arrows) and a decision applies to every file selected, including
all the files inside a selected folder or group. The pane on the right shows
the selected file on both devices, and what changed in a text file.
"""
import logging
import os
import threading
from datetime import datetime

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango
from noserversync.synclib import (
    BIDIRECTIONAL, CHANGED, CONFIG_DEVICES_KEY_NAME, CONFIG_FOLDERS_KEY_NAME, CONFLICT, DELETE, MOVED, NEW, PARTIAL, REMOVED, SOLVED, TAKE_OFF, get_folder_root, load_config,
    mass_deletions, path_on, save_config, sync_files, update_sync_time,
)

from . import background, solve_window, texts
from .backend import folder_direction, keep_choices, set_text_files, text_files
from .runnable import can_run
from .settings_window import open_path
from .file_types import icon_for
from .widgets import WrapLayout, natural_key

DO, SKIP, RESTORE, USE_MAIN, USE_DEVICE = "do", "skip", "restore", "use_main", "use_device"
BY_HAND = "by_hand"         # a conflict, with the text made in the solve window
UNDECIDED = None

# What an action does, for its badge's color, and which way it goes, for the devices' colors
ADD, UPDATE, REMOVE, SKIPPED, PENDING, MIXED = "add", "update", "delete", "skip", "undecided", "mixed"
TO_SOLVE = "conflict"
FROM_MAIN, FROM_DEVICE = "from_main", "from_device"     # main device → other device, or the reverse
NO_WAY = ""
TREAT = "Treat as Text"
SKIP_ACTION = ("Skip", SKIPPED, NO_WAY)
MAIN_COLOR, OTHER_COLOR = "#813d9c", "#c01c75"     # as .device-main and .device-other in style.css


log = logging.getLogger(__name__)


class Category:
    """One kind of difference, with what each decision does for it."""

    def __init__(self, key, title, actions):
        self.key = key
        self.title = title
        self.actions = actions          # decision -> (what it does, its kind, which way it goes)

    def badge(self, decision):
        """(what happens, its kind, which way) shown for a decision."""
        if decision is UNDECIDED:
            return ("Conflict", TO_SOLVE, NO_WAY) if self.key == CONFLICT else ("Undecided", PENDING, NO_WAY)
        return self.actions.get(decision, SKIP_ACTION)


def ends(way, main, device):
    """The devices a change goes from and to."""
    return (main, device) if way == FROM_MAIN else (device, main)


def categories(main, device):
    return [
        Category((NEW, main), f"New on {main}", {DO: ("Add", ADD, FROM_MAIN), SKIP: SKIP_ACTION}),
        Category((NEW, device), f"New on {device}", {DO: ("Add", ADD, FROM_DEVICE), SKIP: SKIP_ACTION}),
        Category((MOVED, main), f"Renamed or moved on {main}", {DO: ("Rename", UPDATE, FROM_MAIN), SKIP: SKIP_ACTION}),
        Category((MOVED, device), f"Renamed or moved on {device}", {DO: ("Rename", UPDATE, FROM_DEVICE), SKIP: SKIP_ACTION}),
        Category((CHANGED, main), f"Changed on {main}", {DO: ("Update", UPDATE, FROM_MAIN), SKIP: SKIP_ACTION}),
        Category((CHANGED, device), f"Changed on {device}",
                 {DO: ("Update", UPDATE, FROM_DEVICE), SKIP: SKIP_ACTION}),
        Category((DELETE, main), f"Deleted on {main}",
                 {DO: ("Delete", REMOVE, FROM_MAIN), RESTORE: ("Restore", ADD, FROM_DEVICE), SKIP: SKIP_ACTION}),
        Category((DELETE, device), f"Deleted on {device}",
                 {DO: ("Delete", REMOVE, FROM_DEVICE), RESTORE: ("Restore", ADD, FROM_MAIN), SKIP: SKIP_ACTION}),
        Category((TAKE_OFF, device), f"Not chosen for {device}, kept on {main}",
                 {DO: (f"Take off {device}", REMOVE, NO_WAY), SKIP: SKIP_ACTION}),
        Category((REMOVED, device), f"Deleted on {device}, kept on {main}",
                 {DO: ("Not chosen any more", UPDATE, NO_WAY), RESTORE: ("Copy again", ADD, FROM_MAIN), SKIP: SKIP_ACTION}),
        Category(CONFLICT, f"Changed on both {main} and {device}",
                 {DO: ("Keep both", ADD, FROM_DEVICE),        # the device's version is added on main as a copy
                  USE_MAIN: ("Update", UPDATE, FROM_MAIN),
                  USE_DEVICE: ("Update", UPDATE, FROM_DEVICE),
                  BY_HAND: ("Solved by hand", ADD, NO_WAY), SKIP: SKIP_ACTION}),
    ]


def plan(classified, decisions, main, device):
    """What do_sync should do for these decisions: {category key: files}."""
    todo = {}

    def add(key, rpath):
        todo.setdefault(key, set()).add(rpath)

    for (key, rpath), decision in decisions.items():
        if decision in (UNDECIDED, SKIP):
            continue
        if key == CONFLICT:
            if decision == DO:
                add(CONFLICT, rpath)
            elif decision == USE_MAIN:
                add((CHANGED, main), rpath)
            elif decision == USE_DEVICE:
                add((CHANGED, device), rpath)
            elif decision == BY_HAND:
                add(SOLVED, rpath)
        elif decision == RESTORE and key[0] in (DELETE, REMOVED):
            other = device if key[1] == main else main      # copy it back from where it still is
            add((NEW, other), rpath)
        elif decision == DO:
            add(key, rpath)
    return todo


def count_files(count):
    return f"{count} file{'s' if count != 1 else ''}"


def shorten(texts, count, separator=", "):
    return separator.join(texts[:count]) + (f"{separator}and {len(texts) - count} more" if len(texts) > count else "")


def summary(todo, seen, main, device):
    """What a plan does, a line for each kind of change."""
    lines = []
    files = todo.get((TAKE_OFF, device)) or ()
    if files:
        size = sum(seen[f][1][0] for f in files if seen.get(f) and seen[f][1])
        lines.append(f"Take {count_files(len(files))} ({GLib.format_size(size)}) off {device}: on {main} they stay")
    files = todo.get((REMOVED, device)) or ()
    if files:
        lines.append(f"Stop choosing {count_files(len(files))} deleted on {device}: on {main} they stay")
    for source, target, side in ((main, device, 0), (device, main, 1)):
        for kind in (NEW, CHANGED):
            files = todo.get((kind, source)) or ()
            if files:
                size = sum(seen[f][side][0] for f in files if seen.get(f) and seen[f][side])
                what = f"{count_files(len(files))} ({GLib.format_size(size)})"
                lines.append(f"Copy {what} from {source} to {target}" if kind == NEW
                             else f"Replace {what} on {target} with the version on {source}")
        files = todo.get((MOVED, source)) or ()
        if files:
            lines.append(f"Rename {count_files(len(files))} on {target}, as on {source}")
        files = todo.get((DELETE, source)) or ()
        if files:
            lines.append(f"Delete {count_files(len(files))} on {target}")
    if todo.get(CONFLICT):
        lines.append(f"Keep both versions of {count_files(len(todo[CONFLICT]))} changed on both")
    if todo.get(SOLVED):
        lines.append(f"Write your version of {count_files(len(todo[SOLVED]))} on both {main} and {device}")
    return lines


class Node(GObject.Object):
    """A row: a category, a folder in it, or a file."""
    __gtype_name__ = "SyncMasterNode"
    decision_text = GObject.Property(type=str, default="")
    decision_kind = GObject.Property(type=str, default=PENDING)
    decision_way = GObject.Property(type=str, default=NO_WAY)

    def __init__(self, name, category, rpath=None, place=""):
        super().__init__()
        self.name = name
        self.category = category
        self.rpath = rpath                 # files only: the path inside the synced folder
        self.place = place                 # where it is inside the synced folder ("" for a group)
        self.children = []

    @property
    def is_file(self):
        return self.rpath is not None

    def files(self):
        if self.is_file:
            yield self
        for child in self.children:
            yield from child.files()


def build_tree(category, files):
    root = Node(category.title, category)
    folders = {(): root}
    for rpath in files:
        parts = [p for p in rpath.split("/") if p not in (".", "")]
        for depth in range(1, len(parts)):
            key = tuple(parts[:depth])
            if key not in folders:
                folder = Node(parts[depth - 1], category, place="/".join(key))
                folders[key[:-1]].children.append(folder)
                folders[key] = folder
        folders[tuple(parts[:-1])].children.append(Node(parts[-1], category, rpath, "/".join(parts)))

    def order(node):
        node.children.sort(key=lambda n: (n.is_file, natural_key(n.name)))
        for child in node.children:
            order(child)
    order(root)
    return root


def describe(path):
    try:
        found = os.stat(path)
    except OSError:
        return None
    return found.st_size, found.st_mtime


def format_size(size):
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024


class SyncWindow(Gtk.Window):
    def __init__(self, parent, config, device, folder, classified, main, on_synced_callback=None):
        super().__init__(title=f"Sync {folder}", transient_for=parent, modal=True,
                         default_width=1100, default_height=700)
        self.config = config
        self.device = device
        self.folder = folder
        self.classified = classified
        self.main = main
        self.on_synced_callback = on_synced_callback
        self.suspicious = mass_deletions(classified)    # so many that the device may be the wrong one
        self.failed = []              # (file, why) of the last sync
        self.syncing = False
        self.stop = False
        self._jobs = background.Jobs()
        self._details_asked = 0
        self.connect("close-request", self._on_close_request)
        self.decisions = {}           # (category key, file) -> decision
        self.solved = {}              # file -> what to write, for those solved by hand
        self.roots = []
        for category in categories(main, device):
            files = sorted(classified.get(category.key) or [], key=natural_key)
            if files:
                self.roots.append(build_tree(category, files))
                for rpath in files:
                    self.decisions[(category.key, rpath)] = UNDECIDED
        self._build_ui()
        self._refresh()

    # ----- layout -----

    def _build_ui(self):
        header = Gtk.HeaderBar()
        title = Gtk.Box(halign=Gtk.Align.CENTER)
        for text, style in ((f"{self.folder}:  ", None), (self.main, "device-main"), ("  ↔  ", None),
                            (self.device, "device-other")):
            title.append(Gtk.Label(label=text, css_classes=["title"] + ([style] if style else [])))
        header.set_title_widget(title)
        self.set_titlebar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
        self.set_child(box)

        actions = Gtk.Box(spacing=6)
        actions.append(Gtk.Label(label="Selected:", css_classes=["dim-label"]))
        self.buttons = {}
        for decision, label, tooltip in (
                (DO, "Accept", "Do what the list proposes (A)"),
                (SKIP, "Skip", "Leave these files as they are for now (S)"),
                (RESTORE, "Restore", "Copy a deleted file back instead of deleting the other copy (R)"),
                (USE_MAIN, f"Keep {self.main}'s", f"For files changed on both: keep the version on {self.main}"),
                (USE_DEVICE, f"Keep {self.device}'s", f"For files changed on both: keep the version on {self.device}")):
            button = Gtk.Button(label=label, tooltip_text=tooltip)
            button.connect("clicked", lambda b, d=decision: self.decide_selected(d))
            self.buttons[decision] = button
            actions.append(button)
        actions.append(Gtk.Box(hexpand=True))
        self.accept_all = Gtk.Button(label="Accept All Undecided")
        self.accept_all.connect("clicked", lambda b: self.accept_undecided())
        actions.append(self.accept_all)
        box.append(actions)

        if self.suspicious:
            sides = " and ".join(sorted(side for _, side in self.suspicious))
            warning = Gtk.Label(xalign=0, wrap=True, css_classes=["warning"], label=(
                f"Many files look deleted on {sides}. Check that it is the right device and that nothing is missing "
                "on it. Accept All Undecided leaves these deletions out: select them to accept them."))
            box.append(warning)
        self.can_run = sorted({path.removeprefix("./") for key, files in self.classified.items()
                               if key in ((NEW, self.device), (MOVED, self.device), (CHANGED, self.device), CONFLICT) for path in files if can_run(path)})
        if self.can_run:
            box.append(Gtk.Label(xalign=0, wrap=True, css_classes=["warning"], tooltip_text=shorten(self.can_run, 20, "\n"),
                                 label=(f"{count_files(len(self.can_run))} coming from {self.device} can run programs: "
                                        f"{shorten(self.can_run, 3)}. Accept only what you expect.")))
        if self.classified.refused:
            refused = [f"{path.removeprefix('./')}: {why}" for path, why in sorted(self.classified.refused.items())]
            box.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], tooltip_text=shorten(refused, 20, "\n"),
                                 label=f"{count_files(len(refused))} cannot be copied. {shorten(refused, 2, '; ')}."))

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, wide_handle=True, vexpand=True, position=700)
        box.append(paned)

        self.store = Gio.ListStore(item_type=Node)
        for root in self.roots:
            self.store.append(root)
        self.tree = Gtk.TreeListModel.new(self.store, False, True, self._children_of)
        self.selection = Gtk.MultiSelection(model=self.tree)
        self.selection.connect("selection-changed", lambda *a: self._show_details())
        self.view = Gtk.ColumnView(model=self.selection, show_row_separators=False, vexpand=True)
        self.view.append_column(self._column("File", self._setup_name, self._bind_name, expand=True))
        decision_column = self._column("What happens", self._setup_decision, self._bind_decision)
        decision_column.set_fixed_width(300)
        self.view.append_column(decision_column)
        self._add_context_menu()
        self._add_shortcuts()
        scroller = Gtk.ScrolledWindow(child=self.view, hexpand=True)
        if self.roots:
            paned.set_start_child(scroller)
        else:
            paned.set_start_child(Gtk.Label(label="Everything is up to date: nothing to sync.", vexpand=True))
        paned.set_end_child(self._build_details())

        footer = Gtk.Box(spacing=12)
        self.status = Gtk.Label(xalign=0, hexpand=True, css_classes=["dim-label"])
        footer.append(self.status)
        self.progress = Gtk.ProgressBar(visible=False, valign=Gtk.Align.CENTER)
        self.progress.set_size_request(200, -1)
        footer.append(self.progress)
        self.cancel_btn = Gtk.Button(label="Cancel")
        self.cancel_btn.connect("clicked", lambda b: self.close())
        footer.append(self.cancel_btn)
        self.btn_do_sync = Gtk.Button(label="Sync", css_classes=["suggested-action"])
        self.btn_do_sync.connect("clicked", lambda b: self.confirm())
        footer.append(self.btn_do_sync)
        box.append(footer)

    def _children_of(self, node):
        if node.is_file:
            return None
        store = Gio.ListStore(item_type=Node)
        for child in node.children:
            store.append(child)
        return store

    @staticmethod
    def _column(title, setup, bind, expand=False):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", setup)
        factory.connect("bind", bind)
        factory.connect("unbind", SyncWindow._unbind)
        column = Gtk.ColumnViewColumn(title=title, factory=factory, expand=expand, resizable=True)
        return column

    def _setup_name(self, factory, item):
        row = Gtk.Box(spacing=6)
        row.icon = Gtk.Image()
        row.label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
        row.append(row.icon)
        row.append(row.label)
        item.set_child(Gtk.TreeExpander(child=row))

    def _bind_name(self, factory, item):
        tree_row = item.get_item()
        node = tree_row.get_item()
        expander = item.get_child()
        expander.set_list_row(tree_row)
        expander.tree_row = tree_row
        row = expander.get_child()
        conflict = node.category.key == CONFLICT and (node.is_file or tree_row.get_depth() == 0)
        if conflict:
            row.icon.set_from_icon_name("dialog-warning-symbolic")
        elif node.is_file:
            row.icon.set_from_icon_name(icon_for(node.name))
        elif tree_row.get_depth() == 0:
            row.icon.set_from_icon_name("emblem-synchronizing-symbolic")
        else:
            row.icon.set_from_icon_name("folder-symbolic")
        count = sum(1 for _ in node.files())
        old = self.old_path(node)
        if old:         # only its name, if it is in the same folder
            old = os.path.relpath(old, os.path.dirname(node.place) or ".") if os.path.dirname(old) == os.path.dirname(node.place) else old
        row.label.set_text(f"{node.name}  (it was {old})" if old else node.name if node.is_file else f"{node.name}  ({count})")
        row.icon.set_css_classes(["conflict"] if conflict else [])
        row.label.set_css_classes((["heading"] if tree_row.get_depth() == 0 else []) + (["conflict"] if conflict else []))

    @staticmethod
    def _unbind(factory, item):
        if getattr(item, "binding", None):
            item.binding.unbind()
            item.binding = None
        for handler in getattr(item, "kind_handlers", None) or []:
            item.kind_node.disconnect(handler)
        item.kind_handlers = None
        if getattr(item, "expanded_handler", None):
            item.tree_row.disconnect(item.expanded_handler)
            item.expanded_handler = None

    def _setup_decision(self, factory, item):
        cell = Gtk.Box(spacing=6)
        cell.what = Gtk.Label()
        cell.source = Gtk.Label()
        cell.arrow = Gtk.Label(label="→", css_classes=["dim-label"])
        cell.target = Gtk.Label()
        for part in (cell.what, cell.source, cell.arrow, cell.target):
            cell.append(part)
        item.set_child(cell)

    def _bind_decision(self, factory, item):
        tree_row = item.get_item()
        node = tree_row.get_item()
        cell = item.get_child()
        cell.tree_row = tree_row

        def paint(*_):
            # an open group or folder leaves its badge to the rows inside it
            cell.set_visible(not tree_row.get_expanded())
            cell.what.set_label(node.decision_text)
            kind = node.decision_kind
            cell.what.set_css_classes([] if kind == MIXED else ["decision-badge", f"badge-{kind}"])
            way = node.decision_way
            for part in (cell.source, cell.arrow, cell.target):
                part.set_visible(bool(way))
            if way:
                source, target = ends(way, self.main, self.device)
                for part, name in ((cell.source, source), (cell.target, target)):
                    part.set_label(name)
                    part.set_css_classes(["device-name", "device-main" if name == self.main else "device-other"])
        paint()
        item.kind_node = node
        item.kind_handlers = [node.connect(f"notify::{name}", paint)
                              for name in ("decision-text", "decision-kind", "decision-way")]
        item.tree_row = tree_row
        item.expanded_handler = tree_row.connect("notify::expanded", paint)

    def _add_context_menu(self):
        """Right-click: the decisions, then the folders on each device. A popover of flat buttons rather than a
        menu model, so the devices' names keep their colors."""
        main, device = self.colored(self.main), self.colored(self.device)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.menu = Gtk.Popover(child=box, has_arrow=False)
        self.menu.add_css_class("menu")          # added, not set: the popover keeps its own background
        self.menu.set_parent(self.view)
        self.menu_buttons = {}
        entries = [(DO, "Accept"), (SKIP, "Skip"), (RESTORE, "Restore"),
                   (USE_MAIN, f"Keep {main}'s"), (USE_DEVICE, f"Keep {device}'s"),
                   ("solve", "Solve by Hand…"), None, ("text", TREAT), ("text_ending", TREAT), None,
                   (("show", self.main), f"Show in Folder on {main}"),
                   (("show", self.device), f"Show in Folder on {device}")]
        for entry in entries:
            if entry is None:
                box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
                continue
            key, label = entry
            button = Gtk.Button(child=Gtk.Label(label=label, use_markup=True, xalign=0), css_classes=["flat"])
            button.connect("clicked", lambda b, k=key: self._menu_chosen(k))
            self.menu_buttons[key] = button
            box.append(button)
        click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        click.connect("pressed", self._on_right_click)
        self.view.add_controller(click)

    def _menu_chosen(self, key):
        self.menu.popdown()
        if isinstance(key, tuple):
            self.show_in_folder(key[1])
        elif key == "solve":
            self.solve_by_hand()
        elif key in ("text", "text_ending"):
            self.mark_text(ending=key == "text_ending")
        else:
            self.decide_selected(key)

    def colored(self, name):
        """A device's name in its color, as Pango markup."""
        color = MAIN_COLOR if name == self.main else OTHER_COLOR
        return f'<span foreground="{color}" weight="bold">{GLib.markup_escape_text(name)}</span>'

    def _on_right_click(self, gesture, n_press, x, y):
        # as in a file manager: right-clicking a row that is not selected selects it alone
        widget = self.view.pick(x, y, Gtk.PickFlags.DEFAULT)
        while widget is not None and not hasattr(widget, "tree_row"):
            widget = widget.get_parent()
        if widget is not None and widget.tree_row is not None:
            position = widget.tree_row.get_position()
            if not self.selection.is_selected(position):
                self.selection.select_item(position, True)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        self.menu.set_pointing_to(rect)
        files = self.selected_files()
        for decision in (DO, SKIP, RESTORE, USE_MAIN, USE_DEVICE):
            self.menu_buttons[decision].set_sensitive(any(decision in node.category.actions for node in files))
        self.menu_buttons["solve"].set_visible(self.to_solve() is not None)
        self._name_text_buttons(self.menu_buttons["text"], self.menu_buttons["text_ending"])
        for name in (self.main, self.device):
            self.menu_buttons[("show", name)].set_sensitive(bool(self.selected_nodes()))
        self.menu.popup()

    def _add_shortcuts(self):
        controller = Gtk.ShortcutController()
        for key, decision in (("a", DO), ("s", SKIP), ("r", RESTORE)):
            controller.add_shortcut(Gtk.Shortcut(
                trigger=Gtk.ShortcutTrigger.parse_string(key),
                action=Gtk.CallbackAction.new(lambda *a, d=decision: self.decide_selected(d) or True)))
        self.view.add_controller(controller)

    def _build_details(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=6)
        self.detail_title = Gtk.Label(xalign=0, wrap=True, css_classes=["heading"])
        self.detail_info = Gtk.Label(xalign=0, wrap=True, selectable=True)
        box.append(self.detail_title)
        box.append(self.detail_info)
        actions = Gtk.Box(layout_manager=WrapLayout())
        self.solve_button = Gtk.Button(label="Solve by Hand…", visible=False, tooltip_text=(
            "See both versions side by side and make the text that both devices will have"))
        self.solve_button.connect("clicked", lambda *_: self.solve_by_hand())
        self.text_button = Gtk.Button(child=Gtk.Label(), visible=False)
        self.text_button.connect("clicked", lambda *_: self.mark_text())
        self.text_ending_button = Gtk.Button(child=Gtk.Label(), visible=False)
        self.text_ending_button.connect("clicked", lambda *_: self.mark_text(ending=True))
        for button in (self.solve_button, self.text_button, self.text_ending_button):
            actions.append(button)
        box.append(actions)
        self.diff_view = Gtk.TextView(editable=False, monospace=True, cursor_visible=False,
                                      wrap_mode=Gtk.WrapMode.CHAR)
        self.diff_scroller = Gtk.ScrolledWindow(child=self.diff_view, vexpand=True, visible=False)
        box.append(self.diff_scroller)
        return box

    def old_path(self, node, device=None):
        """Where a renamed file was, and still is on the other device; "" for the rest. `device`: only on that one."""
        old = self.classified.moved.get(node.rpath) if node.is_file and node.category.key[0] == MOVED else None
        return os.path.normpath(old) if old and device != node.category.key[1] else ""

    # ----- selection and decisions -----

    def selected_nodes(self):
        selected = self.selection.get_selection()
        return [self.tree.get_item(selected.get_nth(i)).get_item() for i in range(selected.get_size())]

    def selected_files(self):
        seen, files = set(), []
        for node in self.selected_nodes():
            for file_node in node.files():
                key = (file_node.category.key, file_node.rpath)
                if key not in seen:
                    seen.add(key)
                    files.append(file_node)
        return files

    def decide_selected(self, decision):
        """Apply `decision` to the selected files it means something for."""
        if self.syncing or self.failed:
            return
        for node in self.selected_files():
            if decision in node.category.actions:
                self.decisions[(node.category.key, node.rpath)] = decision
        self._refresh()

    def accept_undecided(self):
        # keeping both versions writes on both devices: in a folder that goes one way, only if chosen for each
        one_way = folder_direction(self.config, self.device, self.folder) not in (BIDIRECTIONAL, PARTIAL)
        for key, decision in self.decisions.items():
            if decision is UNDECIDED and key[0] not in self.suspicious and not (one_way and key[0] == CONFLICT):
                self.decisions[key] = DO
        self._refresh()

    # ----- texts -----

    def is_text(self, node):
        return texts.is_text(node.rpath, text_files(self.config, self.folder))

    def to_solve(self):
        """The selected file, if it is one text changed on both."""
        files = self.selected_files()
        if len(files) == 1 and files[0].category.key == CONFLICT and self.is_text(files[0]) and not (
                self.syncing or self.failed):
            return files[0]

    def solve_by_hand(self):
        node = self.to_solve()
        if node is None:
            return
        rpath = node.rpath

        def read():
            versions = [texts.read_version(path_on(get_folder_root(self.config, device, self.folder), rpath))
                        for device in (self.main, self.device)]
            if tuple(version.found for version in versions) != tuple(self.classified.seen.get(rpath) or ()):
                raise texts.NotText("It changed since the check: check again.")     # the sync would refuse it
            return versions

        def show(versions, error):
            if error:
                self.status.set_text(f"{rpath.removeprefix('./')} cannot be solved by hand: {error}")
            elif not self.syncing:
                self.solve_window = solve_window.SolveWindow(
                    self, rpath, self.main, self.device, versions, (self.device, self.folder, rpath), solved)
                self.solve_window.present()

        def solved(content):
            self.solved[rpath] = content
            self.decisions[(CONFLICT, rpath)] = BY_HAND
            self._refresh()
        self._jobs.run("solve", read, show)

    def mark_text(self, ending=False):
        """Treat the selected files as text, or all with their ending. If they already are because the user said so,
        no longer."""
        if self.syncing or self.failed:
            return
        files, marks = self.selected_files(), text_files(self.config, self.folder)
        others = [node for node in files if not self.is_text(node)]
        if others:
            marks += [f"*{texts.ending_of(node.rpath)}" if ending and texts.ending_of(node.rpath) else
                      texts.clean_path(node.rpath) for node in others]
        else:
            drop = {mark for node in files for mark in texts.marks_of(node.rpath, marks)}
            marks = [mark for mark in marks if mark not in drop]
        config = set_text_files(load_config(), self.folder, marks)       # as it is now, with only this changed
        self.config[CONFIG_FOLDERS_KEY_NAME][self.folder] = config[CONFIG_FOLDERS_KEY_NAME][self.folder]
        self._show_details()

    def _name_text_buttons(self, one, all_with_ending, likely=True):
        """Say what mark_text would do. `likely`: whether an unknown file may be text."""
        files, marks = self.selected_files(), text_files(self.config, self.folder)
        others = [node for node in files if not self.is_text(node)]
        said = {mark for node in files for mark in texts.marks_of(node.rpath, marks)}
        one.set_visible(bool(others and likely or not others and said))
        one.get_child().set_text(TREAT if others else f"Do Not Treat {'Them' if len(files) > 1 else 'It'} as Text")
        if not others:
            one.set_tooltip_text(f"Forget {shorten(sorted(said), 5)}")
        else:
            one.set_tooltip_text("Compare its two versions line by line, whatever its ending")
        endings = {texts.ending_of(node.rpath) for node in others}
        ending = endings.pop() if len(endings) == 1 else ""
        all_with_ending.set_visible(bool(ending) and likely)
        all_with_ending.get_child().set_text(f"Treat All {ending} as Text")

    def _refresh(self):
        for root in self.roots:
            self._update_text(root)
        undecided = sum(1 for d in self.decisions.values() if d is UNDECIDED)
        total = len(self.decisions)
        self.status.set_text(count_files(total) +
                             (f" · {undecided} undecided" if undecided else " · all decided"))
        self.btn_do_sync.set_sensitive(undecided == 0 and total > 0)
        self._update_buttons()

    def _update_text(self, node):
        if node.is_file:
            text, kind, way = node.category.badge(self.decisions[(node.category.key, node.rpath)])
        else:
            for child in node.children:
                self._update_text(child)
            counts = {}
            for file_node in node.files():
                badge = node.category.badge(self.decisions[(file_node.category.key, file_node.rpath)])
                counts[badge] = counts.get(badge, 0) + 1
            if len(counts) == 1:              # the whole folder does the same: its badge
                text, kind, way = next(iter(counts))
            else:
                text = " · ".join(f"{n} {what.lower()}" + (f" to {ends(w, self.main, self.device)[1]}" if w else "")
                                  for (what, _, w), n in counts.items())
                kind, way = MIXED, NO_WAY
        for name, value in (("decision_text", text), ("decision_kind", kind), ("decision_way", way)):
            if node.get_property(name) != value:
                node.set_property(name, value)

    def _update_buttons(self):
        if self.syncing or self.failed:
            return
        files = self.selected_files()
        for decision, button in self.buttons.items():
            button.set_sensitive(any(decision in node.category.actions for node in files))

    def _show_details(self):
        if self.failed:         # the list of failures stays
            return
        self._update_buttons()
        self._details_asked += 1        # an answer still to come is about another file
        asked = self._details_asked
        files = self.selected_files()
        self.diff_scroller.set_visible(False)
        for button in (self.solve_button, self.text_button, self.text_ending_button):
            button.set_visible(False)
        if len(files) != 1:
            self.detail_title.set_text(f"{len(files)} files selected" if files else "")
            self.detail_info.set_text("")
            return
        node = files[0]
        rpath = node.rpath.removeprefix("./")
        self.detail_title.set_text(rpath)
        self.detail_info.set_text(f"{node.category.title}\nReading…")
        self.solve_button.set_visible(self.to_solve() is not None)
        text = self.is_text(node)

        def read():
            lines, paths = [node.category.title], []
            for device in (self.main, self.device):
                path = path_on(get_folder_root(self.config, device, self.folder), self.old_path(node, device) or node.rpath)
                paths.append(path)
                info = describe(path)
                if info is None:
                    lines.append(f"{device}: not there")
                else:
                    when = datetime.fromtimestamp(info[1]).strftime("%Y-%m-%d %H:%M")
                    lines.append(f"{device}: {format_size(info[0])}, modified {when}")
            diff, note = texts.compare(*paths, self.main, self.device) if text else ("", "")
            likely = not text and any(map(texts.looks_like_text, paths))
            return "\n".join(lines + ([note] if note else [])), diff, likely

        def show(details, error):
            if asked != self._details_asked or self.failed:
                return
            info, diff, likely = details or (f"{node.category.title}\nIt could not be read: {error}", "", False)
            self.detail_info.set_text(info)
            self._name_text_buttons(self.text_button, self.text_ending_button, likely)
            if diff:
                self.diff_view.get_buffer().set_text(diff)
                self.diff_scroller.set_visible(True)
        self._jobs.run("details", read, show)

    def show_in_folder(self, device):
        """Show the first selected row on a device in the file manager: a file in its folder, a folder or group
        itself. Something that is not there opens the closest folder that is."""
        nodes = self.selected_nodes()
        if not nodes:
            return
        node = nodes[0]

        def find():
            root = os.path.realpath(get_folder_root(self.config, device, self.folder))   # the device, not our link to it
            path = os.path.normpath(path_on(root, self.old_path(node, device) or node.place)) if node.place else root
            if node.is_file and os.path.isfile(path):
                return path, True
            while not os.path.isdir(path) and os.path.dirname(path) != path:
                path = os.path.dirname(path)
            return path, False
        self._jobs.run("show", find, lambda found, error: found and open_path(
            self, found[0], containing=found[1], folder=not found[1]))

    # ----- syncing -----

    def confirm(self):
        """Say what will be done before doing it."""
        if self.failed:         # Retry
            self.execute()
            return
        todo = plan(self.classified, self.decisions, self.main, self.device)
        if not todo:
            self.execute()
            return
        deletes = any(key[0] == DELETE for key in todo)
        coming = sorted(path.removeprefix("./") for key in ((NEW, self.device), (MOVED, self.device), (CHANGED, self.device), CONFLICT, SOLVED)
                        for path in todo.get(key) or () if can_run(path))
        warning = f"\n\nThey include files that can run programs: {shorten(coming, 5)}." if coming else ""
        dialog = Adw.MessageDialog(transient_for=self, modal=True, heading=f"Sync {self.folder}?",
                                   body="\n".join(summary(todo, self.classified.seen, self.main, self.device)) + warning +
                                        "\n\nReplaced and deleted files are kept in the trash (see Settings).")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("sync", "Sync")
        dialog.set_response_appearance("sync", Adw.ResponseAppearance.DESTRUCTIVE if deletes
                                       else Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("sync")
        dialog.connect("response", lambda d, r: self.execute() if r == "sync" else None)
        self.confirm_dialog = dialog
        dialog.present()

    def execute(self):
        todo = plan(self.classified, self.decisions, self.main, self.device)
        if self.failed:           # Retry: only those
            again = {path for path, _ in self.failed}
            todo = {key: files & again for key, files in todo.items() if files & again}
        if not todo:              # everything skipped: nothing to do, and the next check shows them again
            self.destroy()
            return
        self.syncing, self.stop, self.failed = True, False, []
        by_hand = {path: self.solved[path] for path in todo.get(SOLVED) or ()}
        for button in (self.solve_button, self.text_button, self.text_ending_button):
            button.set_visible(False)
        self.btn_do_sync.set_sensitive(False)
        self.accept_all.set_sensitive(False)
        for button in self.buttons.values():
            button.set_sensitive(False)
        self.cancel_btn.set_label("Stop")
        self.progress.set_visible(True)
        application = self.get_application() or Gio.Application.get_default()
        if application:
            application.hold()      # closing the other windows does not stop the copy

        def progress(done, total, path):
            GLib.idle_add(self._show_progress, done, total, path)

        def worker():
            report = error = None
            try:
                report = sync_files(self.config, self.device, self.folder, todo, self.classified,
                                    progress_callback=progress, should_stop=lambda: self.stop, solved=by_hand)
                config = load_config()      # as it is now, with only what the sync adds
                update_sync_time(config, self.device, self.folder, self.classified.checked_at)
                keep_choices(config, self.config, self.folder)
                for name in (self.main, self.device):
                    if self.config[CONFIG_DEVICES_KEY_NAME][name].get("id"):
                        config[CONFIG_DEVICES_KEY_NAME][name]["id"] = self.config[CONFIG_DEVICES_KEY_NAME][name]["id"]
                save_config(config)
                for path in by_hand if not report.stopped else ():       # written: its draft is not needed any more
                    if path not in dict(report.failed):
                        solve_window.drafts.pop((self.device, self.folder, path), None)
            except Exception as e:      # shown, not lost in a thread
                log.warning("syncing %s with %s failed: %s", self.folder, self.device, e)
                error = e
            GLib.idle_add(self._finished, report, error, application)

        threading.Thread(target=worker, daemon=True).start()

    def _show_progress(self, done, total, path):
        self.progress.set_fraction(done / total)
        if not self.stop:
            self.status.set_text(f"{done} of {total} · {path.removeprefix('./')}")
        return GLib.SOURCE_REMOVE

    def _on_close_request(self, window):
        """While syncing, closing means stopping, after the file being copied."""
        if self.syncing:
            self.stop = True
            self.cancel_btn.set_sensitive(False)
            self.status.set_text("Stopping after this file…")
            return True
        if self.failed:
            self.on_synced_callback and self.on_synced_callback(self.folder, f"{count_files(len(self.failed))} failed")
        return False

    def _finished(self, report, error, application):
        self.syncing = False
        if application:
            application.release()
        self.progress.set_visible(False)
        self.cancel_btn.set_sensitive(True)
        self.cancel_btn.set_label("Close")
        if error is not None:
            self.status.set_text(f"Syncing failed: {error}")
            if self.on_synced_callback:
                self.on_synced_callback(self.folder, "Syncing failed")
            return GLib.SOURCE_REMOVE
        if report.failed:
            self.failed = report.failed
            self.status.set_text(f"{count_files(report.done)} synced, {len(report.failed)} failed")
            self.detail_title.set_text(f"{count_files(len(report.failed))} could not be synced")
            self.detail_info.set_text("They are as they were, and shown again at the next check.")
            self.diff_view.get_buffer().set_text(
                "\n".join(f"{path.removeprefix('./')}: {reason}" for path, reason in report.failed))
            self.diff_scroller.set_visible(True)
            self.btn_do_sync.set_label("Retry")
            self.btn_do_sync.set_sensitive(True)
            return GLib.SOURCE_REMOVE
        if self.on_synced_callback:
            self.on_synced_callback(self.folder, "Stopped" if report.stopped else "")
        self.destroy()
        return GLib.SOURCE_REMOVE

