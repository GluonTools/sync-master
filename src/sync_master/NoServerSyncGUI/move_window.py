"""Choose the subfolder where files go."""
from gi.repository import Gtk, Pango

from .widgets import natural_key


class MoveWindow(Gtk.Window):
    def __init__(self, parent, folder, items, root, on_chosen):
        """`root`: the Item of all the folder; `on_chosen(path)`: the subfolder, "." for the folder itself."""
        what = items[0].name if len(items) == 1 else f"{len(items)} files and folders"
        super().__init__(title=f"Move {what}", transient_for=parent, modal=True, default_width=520, default_height=560)
        self.on_chosen = on_chosen
        moving = {item.path for item in items}
        places = []

        def add(item):          # not into itself
            if item.is_file or item.path in moving:
                return
            places.append(item.path)
            for child in item.children:
                add(child)
        add(root)
        places.sort(key=lambda path: (path != ".", [natural_key(part) for part in path.split("/")]))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
        self.set_child(box)
        self.search = Gtk.SearchEntry(placeholder_text="Search a subfolder")
        box.append(self.search)
        name = Gtk.PropertyExpression.new(Gtk.StringObject, None, "string")
        self.filter = Gtk.StringFilter(expression=name, ignore_case=True, match_mode=Gtk.StringFilterMatchMode.SUBSTRING)
        self.search.connect("search-changed", lambda entry: self.filter.set_search(entry.get_text()))
        self.selection = Gtk.SingleSelection(model=Gtk.FilterListModel(model=Gtk.StringList.new(places), filter=self.filter))
        factory = Gtk.SignalListItemFactory()

        def setup(_, cell):
            line = Gtk.Box(spacing=6)
            line.append(Gtk.Image(icon_name="folder-symbolic"))
            line.label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
            line.append(line.label)
            cell.set_child(line)

        def bind(_, cell):
            path = cell.get_item().get_string()
            cell.get_child().label.set_text(folder if path == "." else path)
            cell.get_child().label.set_tooltip_text(path)
        factory.connect("setup", setup)
        factory.connect("bind", bind)
        self.view = Gtk.ListView(model=self.selection, factory=factory)
        self.view.connect("activate", lambda *_: self.move())
        box.append(Gtk.ScrolledWindow(child=self.view, vexpand=True))
        self.new = Gtk.Entry(placeholder_text="New subfolder in it (optional)")
        self.new.connect("activate", lambda *_: self.move())
        self.new.connect("changed", lambda *_: self._update())
        box.append(self.new)
        footer = Gtk.Box(spacing=12)
        self.where = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE, css_classes=["dim-label"])
        footer.append(self.where)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        footer.append(cancel)
        self.move_button = Gtk.Button(label="Move", css_classes=["suggested-action"])
        self.move_button.connect("clicked", lambda *_: self.move())
        footer.append(self.move_button)
        box.append(footer)
        self.folder = folder
        self.selection.connect("notify::selected-item", lambda *_: self._update())
        self._update()

    def chosen(self):
        """The subfolder, or None."""
        item, new = self.selection.get_selected_item(), self.new.get_text().strip().strip("/")
        if item is None or any(part in (".", "..") for part in new.split("/")):
            return None
        return "/".join(part for part in (item.get_string() if item.get_string() != "." else "", new) if part) or "."

    def _update(self):
        path = self.chosen()
        self.move_button.set_sensitive(path is not None)
        self.where.set_text("" if path is None else f"To {self.folder}" + (f"/{path}" if path != "." else ""))

    def move(self):
        path = self.chosen()
        if path is not None:
            self.close()
            self.on_chosen(path)
