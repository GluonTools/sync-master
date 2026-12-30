"""Settings: which endings are music, pictures, documents..."""
from gi.repository import Gtk

from . import file_types
from .widgets import Badges


class TypesWindow(Gtk.Window):
    def __init__(self, parent, on_changed):
        """`on_changed({ending: type})`: what the user said, to keep."""
        super().__init__(title="File Types", transient_for=parent, modal=True, default_width=640, default_height=700)
        self.on_changed = on_changed
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                      margin_start=18, margin_end=18, margin_top=18, margin_bottom=18)
        box.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], label=(
            "Files are shown with the icon of their type. An ending added to one type leaves the one it had. The "
            "conflicts of files of type Plain text can be solved line by line. Nothing else changes in how files are synced.")))
        self.lists = {}
        for key, (name, icon, _) in file_types.TYPES.items():
            group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            title = Gtk.Box(spacing=8)
            title.append(Gtk.Image(icon_name=icon))
            title.append(Gtk.Label(label=name, xalign=0, css_classes=["heading"]))
            group.append(title)
            self.lists[key] = Badges("opus" if key == "music" else "ending", endings=True,
                                     on_changed=lambda values, k=key: self._save(file_types.with_endings(k, values)))
            group.append(self.lists[key])
            box.append(group)
        self.set_child(Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER))
        header = Gtk.HeaderBar()
        self.reset = Gtk.Button(label="Reset", tooltip_text="Every ending as Sync Master has it at first")
        self.reset.connect("clicked", lambda *_: self._save({}))
        header.pack_start(self.reset)
        self.set_titlebar(header)
        self._show()

    def _save(self, own):
        self.on_changed(file_types.use(own))
        self._show()

    def _show(self):
        for key, badges in self.lists.items():
            badges.show_values(file_types.endings_of(key))
        self.reset.set_sensitive(bool(file_types.own()))
