"""Settings: where NoServerSync keeps its files, to open or edit them by hand."""
import os
from pathlib import Path

from gi.repository import Gdk, Gio, Gtk, Pango
from noserversync.synclib import CONFIG_PATH, DEVICES_DEFAULT_PATH


def config_file() -> Path:
    """The device and folder list. NoServerSync keeps it relative to the working directory."""
    return Path(os.path.abspath(CONFIG_PATH))


def devices_folder() -> Path:
    """config.yml and a link to each device."""
    return Path(os.path.abspath(DEVICES_DEFAULT_PATH))


def open_path(parent: Gtk.Window, path: Path, containing: bool = False) -> None:
    """Open `path` in its default app, or its folder in the file manager."""
    launcher = Gtk.FileLauncher.new(Gio.File.new_for_path(str(path)))
    if containing:
        launcher.open_containing_folder(parent, None, None, None)
    else:
        launcher.launch(parent, None, None, None)


class SettingsWindow(Gtk.Window):
    def __init__(self, parent: Gtk.Window, gui_config: Path, on_reload):
        super().__init__(title="Settings", transient_for=parent, modal=True, default_width=640)
        self.on_reload = on_reload
        self.rows: dict[str, Path] = {}
        self.buttons: dict[str, dict[str, Gtk.Button]] = {}
        header = Gtk.HeaderBar()
        self.set_titlebar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                      margin_top=18, margin_bottom=18, margin_start=18, margin_end=18)
        self.set_child(box)
        box.append(self._row("config", "Configuration file",
                             "Devices, their folders and the main device. Edit it by hand only while "
                             "no sync is running, then press Reload.", config_file()))
        box.append(self._row("devices", "Devices folder",
                             "The configuration file and a link to each device.", devices_folder(), folder=True))
        box.append(self._row("gui", "Window settings",
                             "What the window remembers between runs.", gui_config))

        actions = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        self.reload_button = Gtk.Button(label="Reload Configuration")
        self.reload_button.set_tooltip_text("Read the configuration file again, after editing it")
        self.reload_button.connect("clicked", self._reload)
        actions.append(self.reload_button)
        box.append(actions)
        self.status = Gtk.Label(xalign=0, css_classes=["dim-label"])
        box.append(self.status)
        self.reload_button.grab_focus()      # not a path label, which would show all selected

    def _row(self, key: str, title: str, description: str, path: Path, folder: bool = False) -> Gtk.Widget:
        self.rows[key] = path
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        row.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"]))
        row.append(Gtk.Label(label=description, xalign=0, wrap=True, css_classes=["dim-label"]))
        line = Gtk.Box(spacing=6)
        label = Gtk.Label(label=str(path), xalign=0, selectable=True, hexpand=True,
                          ellipsize=Pango.EllipsizeMode.START, tooltip_text=str(path))
        label.add_css_class("monospace")
        line.append(label)
        buttons = {}
        if not folder:
            buttons["open"] = Gtk.Button(label="Open", tooltip_text="Open it in your text editor")
            buttons["open"].connect("clicked", lambda b: self._open(path))
        buttons["show"] = Gtk.Button(label="Open Folder" if folder else "Show in Folder",
                                     tooltip_text="Open the folder in the file manager")
        buttons["show"].connect("clicked", lambda b: self._open(path, containing=not folder))
        buttons["copy"] = Gtk.Button(icon_name="edit-copy-symbolic", tooltip_text="Copy the path")
        buttons["copy"].connect("clicked", lambda b: self._copy(path))
        for button in buttons.values():
            line.append(button)
        self.buttons[key] = buttons
        row.append(line)
        return row

    def _open(self, path: Path, containing: bool = False) -> None:
        if not path.exists():
            self.status.set_text(f"{path} does not exist yet.")
            return
        open_path(self, path, containing)

    def _copy(self, path: Path) -> None:
        Gdk.Display.get_default().get_clipboard().set(str(path))
        self.status.set_text("Path copied.")

    def _reload(self, button=None) -> None:
        try:
            self.on_reload()
        except Exception as e:   # a hand edit can break the file: say so, keep the window
            self.status.set_text(f"Could not read the configuration: {e}")
            return
        self.status.set_text("Configuration reloaded.")
