"""Settings: where NoServerSync keeps its files, to open or edit them by hand."""
import logging
import os
from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango
from noserversync.synclib import CONFIG_PATH, DEVICES_DEFAULT_PATH, TRASH_FOLDER_NAME, Busy, empty_trash, trash_size

from .logs import log_file
from .trash_window import TrashWindow
from .types_window import TypesWindow
from .updates import app_version


log = logging.getLogger(__name__)

TRASH_DAYS = 30             # what the trash offers to delete first


def config_file() -> Path:
    """The device and folder list. NoServerSync keeps it relative to the working directory."""
    return Path(os.path.abspath(CONFIG_PATH))


def devices_folder() -> Path:
    """config.yml and a link to each device."""
    return Path(os.path.abspath(DEVICES_DEFAULT_PATH))


def open_path(parent: Gtk.Window, path: Path, containing: bool = False, folder: bool = False) -> None:
    """Open `path` in its default app, or its folder in the file manager. `folder`: it is one."""
    file = Gio.File.new_for_path(str(path))
    if folder and not containing:
        # A phone's folder is an mtp:// address for the system, and no app is registered for those: asked to open it,
        # Ubuntu looks for one in the App Center. The file manager can, so it is asked by name.
        manager = Gio.AppInfo.get_default_for_type("inode/directory", True)
        if manager is not None:
            try:
                manager.launch([file], parent.get_display().get_app_launch_context())
                return
            except GLib.Error as error:
                log.warning("%s could not open %s: %s", manager.get_id(), path, error)
    launcher = Gtk.FileLauncher.new(file)
    if containing:
        launcher.open_containing_folder(parent, None, None, None)
    else:
        launcher.launch(parent, None, None, None)


class SettingsWindow(Gtk.Window):
    def __init__(self, parent: Gtk.Window, gui_config: Path, on_reload):
        super().__init__(title="Settings", transient_for=parent, modal=True, default_width=640)
        self.on_reload = on_reload
        self.rows: dict[str, Path] = {}
        self.descriptions: dict[str, Gtk.Label] = {}
        self.buttons: dict[str, dict[str, Gtk.Button]] = {}
        header = Gtk.HeaderBar()
        self.set_titlebar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                      margin_top=18, margin_bottom=18, margin_start=18, margin_end=18)
        self.set_child(Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                          propagate_natural_height=True, max_content_height=760))
        box.append(self._row("config", "Configuration file",
                             "Devices, their folders and the main device. Edit it by hand only while "
                             "no sync is running, then press Reload.", config_file()))
        box.append(self._row("devices", "Devices folder",
                             "The configuration file and a link to each device.", devices_folder(), folder=True))
        box.append(self._row("gui", "Window settings",
                             "What the window remembers between runs.", gui_config))
        box.append(self._row("log", "Log",
                             "What was copied, deleted and restored, and what failed: names of files, never contents. "
                             "It stays on this computer.", log_file()))
        box.append(self._row("trash", "Trash", "", devices_folder() / TRASH_FOLDER_NAME, folder=True))
        clean = Gtk.Box(spacing=6)
        self.empty_old = Gtk.Button(label=f"Empty Older Than {TRASH_DAYS} Days")
        self.empty_old.connect("clicked", lambda b: self._empty_trash(TRASH_DAYS))
        self.empty_all = Gtk.Button(label="Empty Trash…", css_classes=["destructive-action"])
        self.empty_all.connect("clicked", lambda b: self._empty_trash(None))
        self.restore = Gtk.Button(label="Restore Files…")
        self.restore.connect("clicked", lambda b: self._restore_files(parent))
        clean.append(self.restore)
        clean.append(self.empty_old)
        clean.append(self.empty_all)
        box.append(clean)
        ask = Gtk.Box(spacing=6)
        ask.append(Gtk.Label(label="Ask about it when it takes more than"))
        self.trash_limit = Gtk.SpinButton.new_with_range(0, 1000, 0.5)
        self.trash_limit.set_value(parent.trash_limit() / 1e9)
        self.trash_limit.connect("value-changed", lambda b: parent.set_trash_limit(round(b.get_value() * 1e9)))
        ask.append(self.trash_limit)
        ask.append(Gtk.Label(label="GB (0: never)"))
        box.append(ask)
        self._show_trash()

        line = Gtk.Box(spacing=12, margin_top=6)
        about = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        about.append(Gtk.Label(label="File types", xalign=0, css_classes=["heading"]))
        about.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"],
                               label="Which endings are music, pictures, documents… and are shown with that icon."))
        line.append(about)
        self.types_button = Gtk.Button(label="File Types…", valign=Gtk.Align.CENTER)
        self.types_button.connect("clicked", lambda b: self._choose_types(parent))
        line.append(self.types_button)
        box.append(line)

        box.append(Gtk.Label(label="Updates", xalign=0, css_classes=["heading"], margin_top=6))
        box.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], label=(
            f"You have version {app_version() or 'unknown'}. Once a day, Sync Master asks GitHub whether there is a "
            "newer one. It sends nothing about you or your files, and installs nothing.")))
        line = Gtk.Box(spacing=12)
        self.updates_switch = Gtk.Switch(active=parent.updates_allowed(), valign=Gtk.Align.CENTER)
        self.updates_switch.connect("notify::active", lambda s, _: parent.set_updates_allowed(s.get_active()))
        line.append(self.updates_switch)
        line.append(Gtk.Label(label="Check for updates", xalign=0, hexpand=True))
        self.check_now = Gtk.Button(label="Check Now")
        self.check_now.connect("clicked", self._check_updates, parent)
        line.append(self.check_now)
        box.append(line)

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
        about = Gtk.Label(label=description, xalign=0, wrap=True, css_classes=["dim-label"])
        self.descriptions[key] = about
        row.append(about)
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

    def _check_updates(self, button, parent) -> None:
        button.set_sensitive(False)
        self.status.set_text("Asking GitHub…")

        def done(text):
            button.set_sensitive(True)
            self.status.set_text(text)
        parent.check_updates(on_done=done)

    def _show_trash(self) -> None:
        count, size = trash_size()
        self.descriptions["trash"].set_text(
            "Every file that a sync, or you in Manage Files, deleted or replaced is kept here, on this computer, until you empty it. "
            f"Now: {count} file{'s' if count != 1 else ''}, {GLib.format_size(size)}.")
        self.restore.set_sensitive(count > 0)
        self.empty_old.set_sensitive(count > 0)
        self.empty_all.set_sensitive(count > 0)

    def _choose_types(self, parent) -> None:
        self.types_window = TypesWindow(self, parent.set_file_types)
        self.types_window.present()

    def _restore_files(self, parent) -> None:
        def restored(folders):
            parent.on_restored(folders)
            self._show_trash()
        self.trash_window = TrashWindow(self, restored)
        self.trash_window.present()

    def _empty_trash(self, older_than_days) -> None:
        which = "Everything in the trash" if older_than_days is None else \
            f"What has been in the trash for more than {older_than_days} days"
        dialog = Adw.MessageDialog(transient_for=self, modal=True, heading="Empty the trash?",
                                   body=f"{which} will be deleted for good.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("yes", "Delete for Good")
        dialog.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(_, response):
            if response != "yes":
                return
            try:
                empty_trash(older_than_days=older_than_days)
                self.status.set_text("Trash emptied.")
            except (OSError, Busy) as e:
                self.status.set_text(f"The trash could not be emptied: {e}")
            self._show_trash()
        dialog.connect("response", answered)
        self.confirm_dialog = dialog
        dialog.present()

    def _open(self, path: Path, containing: bool = False) -> None:
        if not path.exists():
            self.status.set_text(f"{path} does not exist yet.")
            return
        open_path(self, path, containing, folder=path.is_dir())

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
