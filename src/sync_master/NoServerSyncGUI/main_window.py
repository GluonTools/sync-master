import itertools
import logging
import math
import os
import threading
import time
from pathlib import Path

import yaml
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango
from noserversync.synclib import (
    CHANGED, CHECK_STEPS, CONFIG_DEVICES_KEY_NAME, CONFLICT, DELETE, DEVICE_ADDED, MOVED, NEW, NOT_CLASSIFIED, PARTIAL, READING, TAKE_OFF,
    UNCHANGED, WrongDevice,
    classify_linked_files, empty_trash, get_main_device, trash_size,
)

from . import backend, background, drives, file_types, updates
from .dialogs import TYPES, AddFolderDialog, DeviceDialog, choose_folder
from .files_window import FilesWindow
from .rename_window import RenameWindow
from .settings_window import TRASH_DAYS, open_path
from .sync_window import SyncWindow

APP_NAME = "Sync Master"
TRASH_LIMIT = 10 ** 9       # bytes: above it, ask whether to clean it up
LOOK_EVERY = 30             # seconds between looks at the devices, for what the desktop does not announce
PATIENCE = 3                # seconds a device may take to answer before it is no longer shown as connected
log = logging.getLogger(__name__)


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(title=APP_NAME, default_width=1100, default_height=800, **kwargs)
        self._selected_device = None
        self._selected_folder = None
        self._folder_sync_cache = {}  # {folder name: {"classified", "main", "device", "has_changes"} or {"error"}}
        self._checking_folders = set()  # Tracks which folders are actively running checks
        self._outdated_checks = set()  # of those, the ones whose folder was changed meanwhile
        self._folder_progress = {}  # {folder name: its last CheckProgress, None before its turn}
        self._progress_rows = {}  # {folder name: the row data with its progress bar, while it is checked}
        self._just_synced_folders = set()  # Track folders that were just synced
        self._sync_problems = {}  # {folder name: what was left undone by its last sync}
        self._check_number = 0  # of the last check started: the results of earlier ones are dropped
        self._device_rows = None  # what the device list shows
        self._jobs = background.Jobs()
        self._connected = {}  # {path of a device: whether it is there}, as last seen
        self._patience_timer = None
        self._folder_rows = (None, [])  # (device, the rows of its folders), as last read
        self._add_device_dialog = None
        self._numbers = itertools.count()
        icons = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        if str(Path(__file__).parent / "icons") not in icons.get_search_path():
            icons.add_search_path(str(Path(__file__).parent / "icons"))  # sync-unlink-symbolic
        file_types.use(self._load_gui_config().get("file_types"))
        self._build_ui()
        self.refresh_all()

        css_provider = Gtk.CssProvider()
        css_path = Path(__file__).parent / "style.css"
        css_provider.load_from_path(str(css_path))

        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self._watcher = drives.Watcher(self.on_drives_changed)
        self.connect("close-request", lambda *_: self._watcher.stop())
        GLib.timeout_add_seconds(LOOK_EVERY, self._on_device_poll_tick)
        self.sync_window = None
        self.rename_window = None
        self.trash_dialog = None
        self.check_trash()
        self._show_update()
        self.check_updates()
        GLib.timeout_add_seconds(3600, lambda: self.check_updates() or True)     # if it stays open for days

    def _on_device_poll_tick(self):
        """Called periodically by GLib to refresh devices and check connectivity."""
        try:
            self.refresh_devices()
        except Exception as error:  # e.g. config.yml while it is edited by hand: the next time may work
            log.warning("The devices could not be refreshed: %s", error)
        return True

    def on_drives_changed(self):
        """Something was plugged in or out."""
        self._on_device_poll_tick()
        if self._add_device_dialog is not None:
            self._add_device_dialog.show_places(self._places_to_add())

    def _places_to_add(self):
        try:
            return drives.not_added(drives.mounted(), self.get_config()[CONFIG_DEVICES_KEY_NAME])
        except Exception as error:      # only an offer: the path can be written
            log.warning("What is plugged in could not be listed: %s", error)
            return []

    def _get_gui_config_path(self):
        """Returns the path to the GUI-specific config file (config_gui.yml).

        Kept in the user's config dir: the package folder is replaced on every update.
        """
        config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        path = config_home / "automatall" / "sync_master" / "config_gui.yml"
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _load_gui_config(self):
        """Load GUI configuration from config_gui.yml."""
        path = self._get_gui_config_path()
        if path.exists():
            try:
                with open(path, "r") as f:
                    data = yaml.safe_load(f)
                    if isinstance(data, dict):
                        return data
            except Exception as e:
                print(f"Error loading config_gui.yml: {e}")
        return {"disabled_folders": []}

    def _save_gui_config(self, config_data):
        """Save GUI configuration to config_gui.yml."""
        path = self._get_gui_config_path()
        try:
            with open(path, "w") as f:
                yaml.safe_dump(config_data, f)
        except Exception as e:
            print(f"Error saving config_gui.yml: {e}")

    def _change_gui_config(self, **values):
        self._save_gui_config({**self._load_gui_config(), **values})

    def set_file_types(self, own):
        self._change_gui_config(file_types=own)

    def _build_ui(self):
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # HeaderBar
        header = Gtk.HeaderBar()
        menu = Gio.Menu()
        menu.append("Trash", "app.trash")
        menu.append("Settings", "app.settings")
        menu.append("About", "app.about")
        menu.append("Quit", "app.quit")
        menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic")
        menu_btn.set_menu_model(menu)
        header.pack_end(menu_btn)

        title_label = Gtk.Label(label=APP_NAME, css_classes=["title"])
        header.set_title_widget(title_label)
        self.set_titlebar(header)    # the window's own title bar, not a second one inside it

        # A newer version, when there is one
        self.update_bar = Gtk.Box(spacing=12, visible=False, margin_start=24, margin_end=12, margin_top=12)
        self.update_label = Gtk.Label(xalign=0, hexpand=True, css_classes=["heading"])
        self.update_button = Gtk.Button(label="See and Download", css_classes=["suggested-action"],
                                        tooltip_text=updates.DOWNLOAD_PAGE)
        self.update_button.connect("clicked", lambda b: Gtk.UriLauncher(uri=updates.DOWNLOAD_PAGE).launch(self))
        self.update_dismiss = Gtk.Button(icon_name="window-close-symbolic", css_classes=["flat"],
                                         tooltip_text="Do not show this version again")
        self.update_dismiss.connect("clicked", lambda b: self._dismiss_update())
        for part in (self.update_label, self.update_button, self.update_dismiss):
            self.update_bar.append(part)
        main_box.append(self.update_bar)

        # Top Panel: Devices
        devices_panel = self._build_devices_panel()
        main_box.append(devices_panel)

        # Bottom / Single Central Panel
        main_panel = self._build_single_main_panel()
        main_box.append(main_panel)

        self.set_child(main_box)

    def _build_devices_panel(self):
        frame = Gtk.Frame(margin_start=12, margin_end=12, margin_top=12)
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                       margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)

        header_row = Gtk.Box(spacing=12)
        header_row.append(Gtk.Label(label="Devices", css_classes=["title-3"]))
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        header_row.append(spacer)
        add_btn = Gtk.Button(icon_name="list-add-symbolic", valign=Gtk.Align.CENTER,
                             tooltip_text="Add Device")
        add_btn.connect("clicked", lambda *_: self.on_add_device())
        header_row.append(add_btn)
        vbox.append(header_row)

        scroller = Gtk.ScrolledWindow(vexpand=False, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                      min_content_height=130, max_content_height=280,
                                      propagate_natural_height=True)
        self.devices_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE,
                                        css_classes=["boxed-list"])
        self.devices_list.connect("row-selected", self.on_device_selected)
        scroller.set_child(self.devices_list)
        vbox.append(scroller)

        frame.set_child(vbox)
        return frame

    def _build_single_main_panel(self):
        """Single panel containing folders and check button."""
        frame = Gtk.Frame(margin_start=12, margin_end=12, margin_top=6, margin_bottom=12, vexpand=True)
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                       margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)

        top_row = Gtk.Box(spacing=12)
        top_row.append(Gtk.Label(label="Tracked Folders & Differences", css_classes=["title-3"]))

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        top_row.append(spacer)

        add_folder_btn = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add Folder")
        add_folder_btn.connect("clicked", lambda *_: self.on_add_folder())
        top_row.append(add_folder_btn)

        self.btn_check = Gtk.Button(label="Check for differences", css_classes=["suggested-action"])
        self.btn_check.connect("clicked", lambda *_: self.run_check_diff())
        self.btn_check.set_sensitive(False)
        top_row.append(self.btn_check)

        vbox.append(top_row)

        folders_scroll = Gtk.ScrolledWindow(vexpand=True)
        folders_scroll.set_min_content_height(70)
        self.folders_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["boxed-list"])
        self.folders_list.connect("row-selected", self.on_folder_selected)
        self.folders_placeholder = Gtk.Label(css_classes=["dim-label"], margin_top=12, margin_bottom=12, wrap=True)
        self.folders_list.set_placeholder(self.folders_placeholder)
        folders_scroll.set_child(self.folders_list)
        vbox.append(folders_scroll)

        frame.set_child(vbox)
        return frame

    def refresh_all(self):
        self.refresh_devices()
        self.refresh_folders()

    def refresh_devices(self):
        """Look at the devices, each in its own thread: one that does not answer holds nothing else."""
        config = self.get_config()
        in_time = True

        def look(path, wait):
            def seen(connected, error):
                if bool(connected) != self._connected.get(path):
                    log.info("%s is %s", path, "there" if connected else "not there")
                self._connected[path] = bool(connected) and error is None
                if not in_time and self.get_application() is not None:     # it was slow: show it now
                    self._show_devices()
            self._jobs.run(("device", path), lambda: backend.is_connected(path), seen, wait)

        until = time.monotonic() + background.WAIT          # for all of them together
        for path in {device["path"] for device in config[CONFIG_DEVICES_KEY_NAME].values()}:
            look(path, max(0, until - time.monotonic()))
        in_time = False
        self._show_devices(config)

    def _connected_now(self, config):
        """{path: True, False, or None if it has not answered}"""
        found, waiting = {}, False
        for path in {device["path"] for device in config[CONFIG_DEVICES_KEY_NAME].values()}:
            running_for = self._jobs.running_for(("device", path))
            found[path] = None if running_for >= PATIENCE else self._connected.get(path)
            waiting |= 0 < running_for < PATIENCE
        if waiting and self._patience_timer is None:
            def out_of_patience():
                self._patience_timer = None
                if self.get_application() is not None:
                    self._show_devices()
                return GLib.SOURCE_REMOVE
            self._patience_timer = GLib.timeout_add(int(PATIENCE * 1000) + 100, out_of_patience)
        return found

    def _show_devices(self, config=None):
        """Show what is known of the devices, and the folders again if theirs came or went."""
        config = config or self.get_application().get_config()
        rows = backend.list_devices(config, self._connected_now(config))
        for row in rows:
            row["can_eject"] = bool(row["connected"] and not row["is_main"]
                                    and drives.mount_of(config[CONFIG_DEVICES_KEY_NAME][row["name"]]["path"]))
        before = self._folders_reachable()
        self._show_device_rows(rows)
        if self._folders_reachable() != before:
            self.refresh_folders()

    def _folders_reachable(self):
        """Whether the devices whose folders are shown are there."""
        rows = self._device_rows[0] if self._device_rows else []
        return {row["name"]: row["connected"] for row in rows if row["is_main"] or row["name"] == self._selected_device}

    def _show_device_rows(self, rows):
        if (rows, self._selected_device) != self._device_rows:      # rebuilding it loses the keyboard focus
            self._device_rows = (rows, self._selected_device)
            self._fill_list_devices(self.devices_list, rows)
        self._update_check_button()

    def _selected_is_connected(self):
        rows = self._device_rows[0] if self._device_rows else []
        return any(row["connected"] for row in rows if row["name"] == self._selected_device)

    def _update_check_button(self):
        self.btn_check.set_sensitive(self._selected_is_connected() and not self._checking_folders)

    def _when_reachable(self, paths, do):
        """`do()` once these paths answer. If they do not, say so and do nothing: what `do` changes on a device that
        does not answer would freeze the window."""
        waiting = True

        def answered(*_):
            nonlocal waiting
            if waiting and self.get_application() is not None:
                waiting = False
                do()

        def give_up():
            nonlocal waiting
            if waiting and self.get_application() is not None:
                waiting = False
                self._tell("Nothing was changed: the device does not answer. Unplug it, plug it in and try again.")
            return GLib.SOURCE_REMOVE
        if not self._jobs.run(("answers", next(self._numbers)), lambda: [os.path.isdir(p) for p in paths if p], answered):
            GLib.timeout_add(int(PATIENCE * 1000), give_up)

    def _read_folders(self, what_for, config, then):
        """`then(rows)` with the folders of the selected device, unless another one is selected meanwhile.
        Returns whether it was called already."""
        device = self._selected_device

        def read(rows, error):
            if self.get_application() is None or device != self._selected_device:
                return
            if error is not None:
                log.warning("The folders could not be read: %s", error)
                self.folders_placeholder.set_text(f"The folders of {device} could not be read: {error}")
                rows = []
            self._folder_rows = (device, rows)
            then(rows)
        return self._jobs.run(
            (what_for, device), lambda: backend.list_folders(config, list(config[CONFIG_DEVICES_KEY_NAME]), device),
            read)

    def refresh_folders(self):
        config = self.get_config()
        self.folders_placeholder.set_text("")
        if self._read_folders("show", config, self._show_folders):
            return
        # not answered yet: what was known of this device, and never the folders of another one
        device, rows = self._folder_rows
        tracked = config[CONFIG_DEVICES_KEY_NAME].get(self._selected_device, {}).get("tracked_folders") or []
        rows = [row for row in rows if row["name"] in tracked] if device == self._selected_device else []
        if not rows:
            self.folders_placeholder.set_text(f"Waiting for {self._selected_device}…")
        self._show_folders(rows)

    def _show_folders(self, rows):
        self._fill_list_folders(self.folders_list, rows)
        self._update_check_button()

    def _update_list(self, listbox, items, build):
        """Show `items`, [(row data, whatever else the row shows)], replacing only the rows that changed: the others
        keep the keyboard focus, and a new row takes the focus and the selection of the one it replaces."""
        old = {}
        while (row := listbox.get_row_at_index(len(old))) is not None:
            old[row.row_data["name"]] = row
        focus = self.get_focus()
        focused = next((row for row in old.values() if focus and (focus is row or focus.is_ancestor(row))), None)
        position = focused.get_index() if focused else 0
        part = next((key for key, widget in focused.row_data.items() if isinstance(widget, Gtk.Widget)
                     and (focus is widget or focus.is_ancestor(widget))), None) if focused else None
        selected = listbox.get_selected_row()

        wanted = {row_data["name"] for row_data, _ in items}
        for name in [name for name in old if name not in wanted]:
            listbox.remove(old.pop(name))
        for index, (row_data, state) in enumerate(items):
            name, shows = row_data["name"], (row_data, state)
            row = old.get(name)
            if row is not None and row.shows == shows and row.get_index() == index:
                continue
            if row is not None:
                listbox.remove(row)
            if row is None or row.shows != shows:
                new = build(dict(row_data))         # a copy: the row's buttons are added to it
                new.shows = shows
            else:
                new = row
            listbox.insert(new, index)
            if row is not None and row is selected:
                listbox.select_row(new)

        if focused and focused.get_parent() is None:            # gone, or replaced
            row = next((row for row in self._rows(listbox) if row.row_data["name"] == focused.row_data["name"]), None)
            if row is None and items:                           # its neighbour
                row, part = listbox.get_row_at_index(min(position, len(items) - 1)), None
            if row is not None and not (part in row.row_data and row.row_data[part].grab_focus()):
                row.grab_focus()

    @staticmethod
    def _rows(listbox):
        index = 0
        while (row := listbox.get_row_at_index(index)) is not None:
            yield row
            index += 1

    def _fill_list_devices(self, listbox, rows):
        # Sort so main device is at the very top
        rows_sorted = sorted(rows, key=lambda d: not d.get("is_main", False))

        self._update_list(listbox, [(row, row["name"] == self._selected_device) for row in rows_sorted],
                          self._device_row)
        for row in self._rows(listbox):
            if row.row_data["name"] == self._selected_device and not row.is_selected():
                listbox.select_row(row)

    def _device_row(self, row_data):
        is_main = row_data.get("is_main", False)
        connected = row_data.get("connected", False)
        is_selected = (row_data["name"] == self._selected_device)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12,
                      margin_top=8, margin_bottom=8,
                      margin_start=12, margin_end=12)

        device_type = row_data.get("type", "COMPUTER").upper()

        icon_name = TYPES.get(device_type, TYPES["COMPUTER"])[0]
        icon = Gtk.Image(icon_name=icon_name)
        box.append(icon)

        label = Gtk.Label(label=row_data["name"], halign=Gtk.Align.START,
                          css_classes=["device-main" if is_main else "device-other"])
        sub = Gtk.Label(label=row_data["subtitle"], halign=Gtk.Align.START, css_classes=["dim-label"])
        box.append(label)
        box.append(sub)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        box.append(spacer)

        if is_main:
            main_badge = Gtk.Label(label="MAIN DEVICE", css_classes=["main-device"], valign=Gtk.Align.CENTER)
            box.append(main_badge)
        elif is_selected and connected:
            sel_badge = Gtk.Label(label="Selected to Sync", css_classes=["selected-badge"])
            box.append(sel_badge)
        elif connected:
            online_badge = Gtk.Label(label="Connected", css_classes=["connected-badge"])
            box.append(online_badge)
        elif connected is None:
            row_data["waiting_badge"] = Gtk.Label(label="Waiting…", css_classes=["dim-label"],
                                                  tooltip_text="This device has not answered yet")
            box.append(row_data["waiting_badge"])
        else:
            offline_badge = Gtk.Label(label="Offline", css_classes=["dim-label"])
            box.append(offline_badge)
        if row_data.get("can_eject"):
            eject = Gtk.Button(icon_name="media-eject-symbolic", css_classes=["flat"],
                               tooltip_text=f"Eject {row_data['name']}, to unplug it")
            eject.connect("clicked", lambda b, n=row_data["name"]: self.on_eject(n, b))
            row_data["eject_button"] = eject
            box.append(eject)
        open_btn = Gtk.Button(icon_name="folder-open-symbolic", css_classes=["flat"], sensitive=bool(connected),
                              tooltip_text=f"Open {row_data['name']} in the file manager")
        open_btn.connect("clicked", lambda _, p=row_data["path"]: self.open_folder(p))
        row_data["open_button"] = open_btn
        box.append(open_btn)
        settings_btn = Gtk.Button(icon_name="emblem-system-symbolic", css_classes=["flat"],
                                  tooltip_text="Device settings: its name, path, type and sync direction")
        settings_btn.connect("clicked", lambda _, n=row_data["name"]: self.on_device_settings(n))
        row_data["settings_button"] = settings_btn
        box.append(settings_btn)
        if not is_main:
            remove_btn = Gtk.Button(icon_name="sync-unlink-symbolic", css_classes=["flat"],
                                    tooltip_text=f"Stop syncing with {row_data['name']} (no file is deleted)")
            remove_btn.connect("clicked", lambda _, n=row_data["name"]: self.on_remove_device(n))
            row_data["remove_button"] = remove_btn
            box.append(remove_btn)

        row = Gtk.ListBoxRow(child=box)
        row.row_data = row_data
        right_click = Gtk.GestureClick(button=3)
        right_click.connect("pressed", lambda *_, n=row_data["name"]: self.on_device_settings(n))
        row.add_controller(right_click)

        if is_main:
            row.add_css_class("main-device")
            row.set_selectable(False)
            row.set_activatable(False)

        return row

    def _fill_list_folders(self, listbox, rows):
        disabled_folders = self._load_gui_config().get("disabled_folders", [])

        def state(name):        # all that _folder_row shows besides its row data
            return (self._selected_device, name not in disabled_folders, self._sync_problems.get(name),
                    name in self._just_synced_folders, name in self._checking_folders, self._folder_sync_cache.get(name))
        self._update_list(listbox, [(row, state(row["name"])) for row in rows],
                          lambda row_data: self._folder_row(row_data, row_data["name"] not in disabled_folders))
        self._progress_rows = {row.row_data["name"]: row.row_data for row in self._rows(listbox)
                               if "progress_bar" in row.row_data}

    def _folder_row(self, row_data, is_active):
        folder_name = row_data["name"]

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12,
                      margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)

        # Checkbox to activate or deactivate sync checks for this folder
        check_btn = Gtk.CheckButton(active=is_active)
        check_btn.set_valign(Gtk.Align.CENTER)
        check_btn.connect("toggled", lambda btn, f=folder_name: self._on_folder_toggle_sync(f, btn.get_active()))
        row_data["check_button"] = check_btn
        box.append(check_btn)

        icon_name = row_data.get("icon", "folder-symbolic")
        icon = Gtk.Image(icon_name=icon_name)
        box.append(icon)

        label = Gtk.Label(label=folder_name, halign=Gtk.Align.START, css_classes=["heading"])
        sub = Gtk.Label(label=row_data["subtitle"], halign=Gtk.Align.START, css_classes=["dim-label"])
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        sub.set_tooltip_text(row_data["subtitle"])
        box.append(label)
        self._show_sizes(box, row_data)
        box.append(sub)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        box.append(spacer)

        if row_data.get("missing_on"):
            check_btn.set_sensitive(False)
            found = row_data.get("found")
            fix_btn = Gtk.Button(label="Use It" if found else "Choose Folder…", css_classes=["suggested-action"])
            fix_btn.set_tooltip_text(f"Track this folder on {row_data['missing_on']} too, so it can be synced")
            fix_btn.connect("clicked", lambda _, r=row_data: self.on_set_up_on_main(r))
            row_data["fix_button"] = fix_btn
            box.append(fix_btn)
        elif row_data.get("problems"):
            sub.add_css_class("warning")
            row_data["relink_buttons"] = {}
            for device in row_data.get("relink_on", []):      # one per device to fix that is plugged in
                location = row_data["locations"][device]
                relink = Gtk.Button(label=f"Link on {device}…", css_classes=["suggested-action"],
                                    valign=Gtk.Align.CENTER,
                                    tooltip_text=f"Choose the real '{folder_name}' folder on {device}")
                relink.connect("clicked", lambda _, f=folder_name, d=device, p=location["path"]:
                               self.on_change_location(f, d, p))
                row_data["relink_buttons"][device] = relink
                box.append(relink)
        elif folder_name in self._sync_problems:
            problem = self._sync_problems[folder_name]
            failed = Gtk.Label(label=f"{problem}: check again", css_classes=["warning"])
            row_data["sync_problem"] = failed
            box.append(failed)
        elif folder_name in self._just_synced_folders:
            synced_badge = Gtk.Label(label="Just synced", css_classes=["connected-badge"])
            box.append(synced_badge)
        elif not is_active:
            disabled_badge = Gtk.Label(label="Check disabled", css_classes=["dim-label"])
            box.append(disabled_badge)
        elif folder_name in self._checking_folders:
            pbar = Gtk.ProgressBar(valign=Gtk.Align.CENTER, pulse_step=0.1)
            pbar.set_size_request(160, -1)
            box.append(pbar)
            sub.add_css_class("numeric")            # digits of one width: the text does not tremble
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            row_data["progress_bar"], row_data["progress_text"] = pbar, sub
            show_progress(row_data, self._folder_progress.get(folder_name))
        elif folder_name in self._folder_sync_cache:
            cache_entry = self._folder_sync_cache[folder_name]
            if "classified" in cache_entry and cache_entry["classified"].renames:
                rename = Gtk.Button(label="Rename…", valign=Gtk.Align.CENTER,
                                    tooltip_text=f"See names that {cache_entry['device']} accepts, and choose")
                rename.connect("clicked", lambda _, f=folder_name: self.on_rename(f))
                row_data["rename_button"] = rename
                box.append(rename)
            if cache_entry.get("error"):
                sub.set_text(f"Couldn't check: {cache_entry['error']}")
                sub.add_css_class("warning")
                failed = Gtk.Label(label="Couldn't check", css_classes=["warning"],
                                   tooltip_text=cache_entry["error"])
                row_data["check_error"] = failed
                box.append(failed)
                if cache_entry.get("wrong_device"):
                    accept = Gtk.Button(label=f"It Is {cache_entry['wrong_device']}…", valign=Gtk.Align.CENTER)
                    accept.connect("clicked", lambda _, d=cache_entry["wrong_device"]: self.on_accept_device(d))
                    row_data["accept_button"] = accept
                    box.append(accept)
            elif cache_entry["has_changes"]:
                sync_btn = Gtk.Button(label="Do Sync", css_classes=["suggested-action"])
                sync_btn.connect("clicked", lambda _, f=folder_name: self._open_sync_for_folder(f))
                row_data["sync_button"] = sync_btn
                box.append(sync_btn)
            else:
                badge = Gtk.Label(label="Nothing new to sync", css_classes=["dim-label"])
                box.append(badge)
            if cache_entry.get("notes"):
                sub.set_text(cache_entry["notes"][0])
                sub.set_tooltip_text(cache_entry["notes"][1])

        if not row_data.get("missing_on") and not row_data.get("problems"):
            files = Gtk.Button(label="Manage Files…", css_classes=["flat"], valign=Gtk.Align.CENTER, tooltip_text=(
                "Look at its files, rename, move or delete them"
                + (f", and choose which ones {self._selected_device} has" if row_data.get("partial") else "")))
            files.connect("clicked", lambda _, f=folder_name: self.on_manage_files(f))
            row_data["files_button"] = files
            box.append(files)
            row_data["location_button"] = self._locations_button(row_data)
            box.append(row_data["location_button"])

        settings_btn = Gtk.Button(icon_name="emblem-system-symbolic", css_classes=["flat"],
                                  valign=Gtk.Align.CENTER,
                                  tooltip_text="Folder settings: name, sync direction, and what is left out")
        settings_btn.connect("clicked", lambda _, f=folder_name: self.on_folder_settings(f))
        row_data["settings_button"] = settings_btn
        box.append(settings_btn)

        remove_btn = Gtk.Button(icon_name="sync-unlink-symbolic", css_classes=["flat"], valign=Gtk.Align.CENTER,
                                tooltip_text=f"Stop syncing this folder with {self._selected_device} "
                                             "(no file is deleted)")
        remove_btn.connect("clicked", lambda _, f=folder_name: self.on_remove_folder(f))
        row_data["remove_button"] = remove_btn
        box.append(remove_btn)

        row = Gtk.ListBoxRow(child=box)
        row.row_data = row_data
        right_click = Gtk.GestureClick(button=3)
        right_click.connect("pressed", lambda *_, f=folder_name: self.on_folder_settings(f))
        row.add_controller(right_click)
        return row

    def _show_sizes(self, box, row_data):
        """How much the folder holds and, once checked, how much there is to sync and whether there are conflicts."""
        sizes = (self._folder_sync_cache.get(row_data["name"]) or {}).get("sizes")
        text = sizes.text if sizes else GLib.format_size(row_data["size"]) if row_data.get("size") else ""
        if text:
            row_data["size_label"] = Gtk.Label(
                label=text, css_classes=["numeric"],
                tooltip_text=sizes.details if sizes else "What it held when it was last in step: check to see it now")
            box.append(row_data["size_label"])
        if sizes and sizes.conflicts:
            row_data["conflicts"] = Gtk.Box(spacing=4, css_classes=["conflict"], tooltip_text=(
                "Changed on both sides since the last sync: Do Sync asks what to keep"))
            row_data["conflicts"].append(Gtk.Image(icon_name="dialog-warning-symbolic"))
            row_data["conflicts"].append(Gtk.Label(
                label=f"{number(sizes.conflicts)} conflict{'s' if sizes.conflicts != 1 else ''}"))
            box.append(row_data["conflicts"])

    def _confirm(self, heading, body, action_label, on_yes):
        dialog = Adw.MessageDialog(transient_for=self, modal=True, heading=heading, body=body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("yes", action_label)
        dialog.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda d, r: on_yes() if r == "yes" else None)
        self.confirm_dialog = dialog
        dialog.present()

    def on_remove_device(self, name):
        def remove():
            config = backend.remove_device(self.get_config(), name)
            self.get_application().update_config(config)
            if self._selected_device == name:
                self._selected_device = None
                self._stop_checking()
            self._folder_sync_cache.clear()
            self.refresh_all()
        self._confirm(f"Stop syncing with {name}?",
                      f"Sync Master forgets {name} and the folders it synced with it. "
                      "No file is deleted, on any device.", "Stop Syncing", remove)

    def on_device_settings(self, name):
        config = self.get_config()
        device = config[CONFIG_DEVICES_KEY_NAME][name]
        dlg = DeviceDialog(self, existing=list(config[CONFIG_DEVICES_KEY_NAME]), places=self._places_to_add(),
                           device=name, path=device["path"], device_type=device.get("type"),
                           is_main=name == get_main_device(config), main=get_main_device(config),
                           direction=backend.device_direction(config, name),
                           folders=backend.folder_directions(config, name))

        def answered(_, response):
            self._add_device_dialog = None
            values = dlg.get_values()
            dlg.destroy()
            if response == "ok":
                self._change_device(name, values["device_name"], values["mount_path"], values["device_type"],
                                    values["direction"])
        self._add_device_dialog = dlg       # told of what is plugged in
        dlg.connect("response", answered)
        dlg.present()

    def _change_device(self, name, new_name, path, device_type, direction):
        config = self.get_config()
        device = config[CONFIG_DEVICES_KEY_NAME][name]
        if (new_name, path, device_type, direction) == (name, device["path"], device.get("type"),
                                                        backend.device_direction(config, name)):
            return
        self._stop_checking()               # what it finds is about the device as it was
        self._folder_sync_cache.clear()

        def done(result, error):
            problem, _, told = result or (str(error), None, "")
            if self._selected_device == name and new_name in self.get_config()[CONFIG_DEVICES_KEY_NAME]:
                self._selected_device = new_name
            self.refresh_all()
            if problem or told:
                self._tell(f"{name} was not changed: {problem}." if problem else told)
        self._jobs.run("change device", lambda: backend.change_device(
            config, name, new_name, path, device_type, direction), done)

    def open_folder(self, path):
        """Open it in the file manager, if it is there. A device may not answer: it is asked away from the interface."""
        def answered(there, error):
            if there:
                open_path(self, path, folder=True)
            else:
                self._tell(f"{path} is not there now. Is the device plugged in?")
        self._jobs.run(("open", path), lambda: os.path.isdir(path), answered)

    def on_remove_folder(self, folder_name):
        device = self._selected_device

        def remove():
            config = backend.untrack_folder(self.get_config(), device, folder_name)
            self.get_application().update_config(config)
            self._forget_check(folder_name)
            self.refresh_folders()
        self._confirm(f"Stop syncing {folder_name} with {device}?",
                      "Its files stay where they are, on both devices.", "Stop Syncing", remove)

    def _on_folder_toggle_sync(self, folder_name, is_active):
        """Save folder enabled/disabled state to config_gui.yml."""
        gui_config = self._load_gui_config()
        if "disabled_folders" not in gui_config:
            gui_config["disabled_folders"] = []

        if not is_active and folder_name not in gui_config["disabled_folders"]:
            gui_config["disabled_folders"].append(folder_name)
        elif is_active and folder_name in gui_config["disabled_folders"]:
            gui_config["disabled_folders"].remove(folder_name)

        self._save_gui_config(gui_config)
        GLib.idle_add(self.refresh_folders)         # not now: it removes the box that was just clicked

    def get_config(self):
        """config.yml as it is now: it may have been edited by hand."""
        config = backend.load_config()
        self.get_application().update_config(config)
        return config

    def on_device_selected(self, listbox, row):
        if row is None or row.row_data.get("is_main") or row.row_data["name"] == self._selected_device:
            return
        self._selected_device = row.row_data["name"]
        self._folder_sync_cache.clear()
        self._stop_checking()
        self._just_synced_folders.clear()
        self._sync_problems.clear()
        self.refresh_folders()
        GLib.idle_add(self.refresh_devices)     # its badge; not now: it removes the row that was just clicked

    def _stop_checking(self):
        self._check_number += 1
        self._checking_folders.clear()

    def on_folder_selected(self, listbox, row):
        if row is None:
            self._selected_folder = None
            return
        data = row.row_data
        self._selected_folder = data["name"]

    def run_check_diff(self):
        if not self._selected_device or self._checking_folders:
            return
        config = self.get_config()

        def start(folders):
            if not self._checking_folders:      # asked twice while the device did not answer
                self._start_check(config, folders)
        self._read_folders("check", config, start)

    def _start_check(self, config, folders):
        main = get_main_device(config)
        target_device = self._selected_device
        disabled_folders = self._load_gui_config().get("disabled_folders", [])

        folder_names = [f["name"] for f in folders
                        if f["name"] not in disabled_folders and not f.get("missing_on")
                        and not f.get("problems")]  # never compare a stale copy or a missing folder
        if not folder_names:
            return

        self._just_synced_folders.clear()
        self._sync_problems.clear()
        self._folder_sync_cache.clear()
        self._check_number += 1
        number = self._check_number
        self._checking_folders = set(folder_names)
        self._outdated_checks.clear()
        self._folder_progress = dict.fromkeys(folder_names)
        self.refresh_folders()

        def worker():
            for folder_name in folder_names:
                if number != self._check_number:        # another device was selected meanwhile
                    return

                def update_progress(progress, name=folder_name):
                    GLib.idle_add(self._show_progress, number, name, progress)

                try:
                    classified = classify_linked_files(config, target_device, folder_name,
                                                       progress_callback=update_progress)
                    # anything but files unchanged on both sides, changed-on-both (conflicts) included
                    has_any = any(files for key, files in classified.items() if key not in (UNCHANGED, NOT_CLASSIFIED))
                    data = {"classified": classified, "main": main, "device": target_device, "has_changes": has_any,
                            "notes": check_notes(classified, target_device),
                            "sizes": Sizes(classified, main, target_device, backend.folder_direction(
                                config, target_device, folder_name) == PARTIAL)}
                    log.info("checked %s with %s: %s", folder_name, target_device, ", ".join(
                        f"{len(files)} {' on '.join(key) if isinstance(key, tuple) else key}"
                        for key, files in classified.items() if files) or "no files")
                except Exception as error:  # FolderNotReachable, a folder it may not read...: shown on the row
                    log.warning("%s could not be checked with %s: %s", folder_name, target_device, error)
                    data = {"error": str(error) or type(error).__name__,
                            "wrong_device": error.device if isinstance(error, WrongDevice) else None}
                GLib.idle_add(self._store_folder_cache, number, folder_name, data)

        threading.Thread(target=worker, daemon=True).start()

    def _forget_check(self, folder_name):
        """What was found in this folder, or is being found now, no longer holds."""
        self._folder_sync_cache.pop(folder_name, None)
        if folder_name in self._checking_folders:
            self._outdated_checks.add(folder_name)

    def _show_progress(self, number, folder_name, progress):
        if number == self._check_number:
            self._folder_progress[folder_name] = progress
            if folder_name in self._progress_rows:
                show_progress(self._progress_rows[folder_name], progress)
        return GLib.SOURCE_REMOVE

    def _store_folder_cache(self, number, folder_name, data):
        if number == self._check_number:
            self._checking_folders.discard(folder_name)
            if folder_name not in self._outdated_checks:
                self._folder_sync_cache[folder_name] = data
            self.refresh_folders()
        return GLib.SOURCE_REMOVE

    def on_accept_device(self, device):
        def accept():
            self.get_application().update_config(backend.accept_device(self.get_config(), device))
            for name in {*self._folder_sync_cache, *self._checking_folders}:
                self._forget_check(name)
            self.refresh_folders()
        path = self.get_config()[CONFIG_DEVICES_KEY_NAME][device]["path"]
        self._confirm(f"Use what is at {path} as {device}?",
                      "Do this if you replaced or formatted the device. Its folders start over: files missing on one "
                      "side are copied, none is seen as deleted. If it is just not mounted, or another device, "
                      "cancel.", "Use It", lambda: self._when_reachable([path], accept))

    def _open_sync_for_folder(self, folder_name):
        cache_data = self._folder_sync_cache.get(folder_name)
        if not cache_data:
            return

        self.sync_window = SyncWindow(
            parent=self,
            config=self.get_config(),
            device=cache_data["device"],
            folder=folder_name,
            classified=cache_data["classified"],
            main=cache_data["main"],
            on_synced_callback=self._on_folder_synced
        )
        self.sync_window.present()

    def on_rename(self, folder_name):
        """Offer names that the other device accepts for those it refused at the check."""
        checked = self._folder_sync_cache.get(folder_name)
        if not checked:
            return

        def renamed(count):
            self._forget_check(folder_name)
            self._sync_problems[folder_name] = f"{count} renamed"
            self.refresh_folders()
        self.rename_window = RenameWindow(self, self.get_config(), folder_name, checked["device"],
                                          checked["classified"].renames, renamed)
        self.rename_window.present()

    def _on_folder_synced(self, folder_name, problem=""):
        """`problem`: what was not done, e.g. "2 files failed"."""
        self._forget_check(folder_name)
        if problem:
            self._sync_problems[folder_name] = problem
        else:
            self._just_synced_folders.add(folder_name)
        self.refresh_folders()
        self.check_trash()

    def on_restored(self, folders):
        """Files came back from the trash: earlier checks of these folders no longer hold."""
        for name in folders:
            self._forget_check(name)
            self._just_synced_folders.discard(name)
        self.refresh_folders()

    def on_eject(self, name, button):
        if name == self._selected_device and self._checking_folders:
            self._tell(f"{name} is being checked. Eject it when that ends.")
            return
        mount = drives.mount_of(self.get_config()[CONFIG_DEVICES_KEY_NAME][name]["path"])
        if mount is None:           # unplugged meanwhile
            self.refresh_devices()
            return
        button.set_sensitive(False)

        def done(error):
            if self.get_application() is None:
                return
            button.set_sensitive(True)
            log.info("%s ejected%s", name, "" if error is None else f": failed, {error or 'cancelled'}")
            if error is None:
                self._tell(f"You can unplug {name} now.")
            elif error:
                self._tell(f"{name} could not be ejected, do not unplug it yet: {error}")
            self.refresh_devices()
        drives.eject(mount, self, done)

    # ----- newer versions -----

    def updates_allowed(self):
        return self._load_gui_config().get("check_updates", True) is True

    def set_updates_allowed(self, allowed):
        self._change_gui_config(check_updates=allowed)
        self._show_update()
        self.check_updates()

    def check_updates(self, on_done=None):
        """Ask for the latest version, once a day; with `on_done(text)`, now, and tell it the answer."""
        if on_done is None and not (self.updates_allowed() and
                                    updates.is_due(self._load_gui_config().get("updates_checked_at"), time.time())):
            return

        def worker():
            latest = error = None
            try:
                latest = updates.latest_version()
            except Exception as e:      # offline, usually: it is asked again later
                log.info("The latest version could not be found: %s", e)
                error = e
            GLib.idle_add(self._updates_checked, latest, error, on_done)
        threading.Thread(target=worker, daemon=True).start()

    def _updates_checked(self, latest, error, on_done):
        if latest:
            self._change_gui_config(updates_checked_at=time.time(), latest_version=latest)
            self._show_update()
        if on_done and error is not None:
            on_done(f"The latest version could not be found: {error}")
        elif on_done:
            on_done(f"Version {latest} is available." if updates.is_newer(latest, updates.app_version())
                    else "You have the latest version.")
        return GLib.SOURCE_REMOVE

    def _show_update(self):
        config = self._load_gui_config()
        latest = config.get("latest_version")
        self.update_label.set_text(f"Sync Master {latest} is available (you have {updates.app_version()})")
        self.update_bar.set_visible(self.updates_allowed() and updates.is_newer(latest, updates.app_version())
                                    and latest != config.get("dismissed_version"))

    def _dismiss_update(self):
        self._change_gui_config(dismissed_version=self._load_gui_config().get("latest_version"))
        self._show_update()

    # ----- the trash does not grow unnoticed -----

    def trash_limit(self):
        """Bytes above which to ask about the trash; 0: never."""
        limit = self._load_gui_config().get("trash_limit", TRASH_LIMIT)
        return limit if isinstance(limit, int) and limit >= 0 else TRASH_LIMIT

    def set_trash_limit(self, limit):
        config = self._load_gui_config()
        config["trash_limit"] = limit
        config.pop("trash_left_at", None)
        self._save_gui_config(config)

    def check_trash(self):
        """Ask what to do with the trash when it is over the limit. Measured aside: it may have many files."""
        limit = self.trash_limit()
        if not limit:
            return

        def worker():
            try:
                size, old = trash_size()[1], trash_size(older_than_days=TRASH_DAYS)[1]
            except OSError as error:        # emptied meanwhile, for example: the next time
                log.warning("The trash could not be measured: %s", error)
                return
            GLib.idle_add(self._trash_measured, size, old, limit)
        threading.Thread(target=worker, daemon=True).start()

    def _trash_measured(self, size, old, limit):
        config = self._load_gui_config()
        left_at = config.get("trash_left_at", 0)      # its size when the answer was "Not Now"
        if size <= limit:
            if left_at:
                config.pop("trash_left_at")
                self._save_gui_config(config)
            return GLib.SOURCE_REMOVE
        if left_at and size <= left_at + limit:
            return GLib.SOURCE_REMOVE
        if self.trash_dialog is not None or (self.sync_window is not None and self.sync_window.get_visible()):
            return GLib.SOURCE_REMOVE                   # not over another question: the next time
        dialog = Adw.MessageDialog(
            transient_for=self, modal=True, heading=f"The trash takes {GLib.format_size(size)}",
            body="It keeps every file a sync replaced or deleted, on this computer, in case you need one back. "
                 "What you delete from it is gone for good." +
                 (f"\n\n{GLib.format_size(old)} has been there for more than {TRASH_DAYS} days." if old else
                  f"\n\nAll of it is from the last {TRASH_DAYS} days."))
        dialog.add_response("later", "Not Now")
        if old:
            dialog.add_response("old", f"Delete Older Than {TRASH_DAYS} Days")
            dialog.set_response_appearance("old", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.add_response("all", "Delete All")
        dialog.set_response_appearance("all", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("later")
        dialog.set_close_response("later")
        dialog.connect("response", self._on_trash_answer, size)
        self.trash_dialog = dialog
        dialog.present()
        return GLib.SOURCE_REMOVE

    def _on_trash_answer(self, dialog, response, size):
        self.trash_dialog = None
        if response not in ("old", "all"):
            config = self._load_gui_config()
            config["trash_left_at"] = size
            self._save_gui_config(config)
            return

        def worker():
            try:
                empty_trash(older_than_days=TRASH_DAYS if response == "old" else None)
            except Exception as error:      # shown, not lost in a thread
                GLib.idle_add(self._tell, f"The trash could not be emptied: {error}")
        threading.Thread(target=worker, daemon=True).start()

    def on_add_device(self):
        config = self.get_config()
        dlg = DeviceDialog(self, existing=list(config[CONFIG_DEVICES_KEY_NAME]), main=get_main_device(config),
                           places=self._places_to_add())
        self._add_device_dialog = dlg
        dlg.connect("response", self.on_add_device_response)
        dlg.present()

    def on_add_device_response(self, dlg, response):
        self._add_device_dialog = None
        if response == "ok":
            values = dlg.get_values()

            def add():
                msg, config = backend.add_device(self.get_config(), **values)
                self.get_application().update_config(config)
                self.refresh_all()
                if msg != DEVICE_ADDED:
                    self._tell(f"The device was not added: {msg}.")
            self._when_reachable([values["mount_path"]], add)
        dlg.destroy()

    def on_add_folder(self):
        devices = backend.list_devices(self.get_config(), self._connected)
        non_main_devices = [d["name"] for d in devices if not d.get("is_main", False)]

        target_device = self._selected_device
        if not target_device:
            if non_main_devices:
                target_device = non_main_devices[0]
            else:
                return

        dlg = AddFolderDialog(self, device_name=target_device, config=self.get_config())
        dlg.connect("response", self.on_add_folder_response)
        dlg.present()

    def _start_choosing(self, device, folder_name):
        """A folder just added with only chosen files: those the device has, until the user says."""
        def done(config, error):
            if error:           # all is chosen meanwhile: nothing would be taken off
                self._tell(f"What {device} has could not be read: {error}")
                return
            self.get_application().update_config(config)
            self.refresh_folders()
            if self._selected_device == device:
                self.on_manage_files(folder_name)
        self._jobs.run("choice", lambda: backend.start_choosing(device, folder_name), done)

    def on_set_up_on_main(self, row_data):
        """Track on the main device a folder only the selected device tracks."""
        main = row_data["missing_on"]
        name = row_data["name"]

        def use(path):
            config = self.get_config()
            already = backend.tracked_as(config, main, path)
            if already and already != name:
                self._tell(f"This folder of {main} is already in use, as {already}.")
                return
            direction = config.get("tracked_folders", {}).get(name, {}).get("devices_direction", {}).get(
                self._selected_device, "bidirectional")
            msg, config = backend.track_folder(config, main, path, direction, name=name)
            self.get_application().update_config(config)
            self.refresh_folders()
            if msg not in backend.TRACKED:
                self._tell(f"The folder was not set up: {msg}.")

        if row_data.get("found"):
            self._when_reachable([row_data["found"]], lambda: use(row_data["found"]))
        else:
            main_path = self.get_config()["devices"][main]["path"]
            choose_folder(self, lambda path: self._when_reachable([path], lambda: use(path)), initial_folder=main_path,
                          title=f"'{name}' on {main}")

    def _locations_button(self, row_data):
        """A button showing where the folder is on each device, each with an Open and a Change… button."""
        row_data["open_buttons"] = {}
        folder_name = row_data["name"]
        grid = Gtk.Grid(column_spacing=12, row_spacing=8, margin_top=8, margin_bottom=8,
                        margin_start=8, margin_end=8)
        popover = Gtk.Popover(child=grid)
        for i, (device, location) in enumerate(row_data["locations"].items()):      # the main one first
            path = location["path"] or "not set"
            if location["problem"] == backend.NOT_A_LINK:
                path += "  (separate copy, not linked)"
            elif location["problem"] == backend.UNREACHABLE:
                path += "  (not reachable)"
            name = Gtk.Label(label=device, halign=Gtk.Align.START,
                             css_classes=["device-name", "device-main" if i == 0 else "device-other"])
            where = Gtk.Label(label=path, halign=Gtk.Align.START, selectable=True,
                              ellipsize=3, max_width_chars=60, tooltip_text=path)  # 3 = Pango.EllipsizeMode.START
            if location["problem"] and not (location["problem"] == backend.UNREACHABLE and i > 0):
                where.add_css_class("warning")
            show = Gtk.Button(label="Open", sensitive=location["problem"] in (None, backend.NOT_A_LINK),
                              tooltip_text="Open it in the file manager")
            show.connect("clicked", lambda _, p=location["path"]: (popover.popdown(), self.open_folder(p)))
            row_data["open_buttons"][device] = show
            grid.attach(show, 2, i, 1, 1)
            change = Gtk.Button(label="Change…", tooltip_text="It is in another place: choose it")
            change.connect("clicked", lambda _, d=device, p=location["path"]: (
                popover.popdown(), self.on_change_location(folder_name, d, p)))
            grid.attach(name, 0, i, 1, 1)
            grid.attach(where, 1, i, 1, 1)
            grid.attach(change, 3, i, 1, 1)

        return Gtk.MenuButton(popover=popover, css_classes=["flat"], valign=Gtk.Align.CENTER,
                              icon_name="folder-open-symbolic", tooltip_text=f"Open {folder_name}, or change where it is on each device")

    def on_change_location(self, folder_name, device, current_path):
        """Point the folder on `device` at another folder. It starts over there: nothing is seen as deleted."""
        root = self.get_config()["devices"][device]["path"]
        there = []
        if current_path:
            self._jobs.run(("start", current_path), lambda: os.path.isdir(current_path), lambda *a: there.append(a[0]))
        start = current_path if there and there[0] else root

        def use(path):
            try:
                message, config = backend.relocate_folder(self.get_config(), device, folder_name, path)
            except ValueError as error:
                self._tell(str(error))
                return
            self.get_application().update_config(config)
            self._forget_check(folder_name)
            self.refresh_folders()
            self._tell(message)

        choose_folder(self, lambda path: self._when_reachable([path, current_path], lambda: use(path)),
                      initial_folder=start, title=f"'{folder_name}' on {device}")

    def on_manage_files(self, folder_name):
        """Its files on the main device or the selected one: rename, move, delete, and choose those for the device."""
        config = self.get_config()

        def changed():
            self._forget_check(folder_name)
            self._just_synced_folders.discard(folder_name)
            self.refresh_folders()
        self.files_window = FilesWindow(self, config, self._selected_device, folder_name, get_main_device(config), changed)
        self.files_window.present()

    def on_folder_settings(self, folder_name):
        """The folder's ignored endings, files and subfolders, to add or remove."""
        from .folder_settings import FolderSettingsDialog
        main = get_main_device(self.get_config())
        locations = next((row["locations"] for row in self._folder_rows[1] if row["name"] == folder_name
                          and "locations" in row), {})          # read already, when they were listed
        root = locations.get(main, {}).get("path")

        def changed():  # what is compared changed: an earlier check no longer holds
            self._forget_check(self.folder_settings_dialog.folder_name)     # it may have been renamed
            self.refresh_folders()

        self.folder_settings_dialog = FolderSettingsDialog(self, folder_name, root, self._selected_device, on_changed=changed)
        self.folder_settings_dialog.present(self)

    def rename_folder(self, name, new_name, on_done):
        """Call a folder in another way in the list. `on_done(problem)`: "" if it was done."""
        config = self.get_config()

        def done(result, error):
            problem = str(error) if error else result[0]
            if not problem:
                self._forget_check(name)
                self._just_synced_folders.discard(name)
                self._sync_problems.pop(name, None)
                gui_config = self._load_gui_config()
                self._change_gui_config(disabled_folders=[new_name if folder == name else folder for folder in
                                                          gui_config.get("disabled_folders") or []])
                if self._selected_folder == name:
                    self._selected_folder = new_name
            self.refresh_folders()
            on_done(problem)
        self._jobs.run("rename folder", lambda: backend.rename_folder(config, name, new_name), done)

    def _tell(self, message):
        dialog = Gtk.AlertDialog(message=message)
        dialog.show(self)

    def on_add_folder_response(self, dlg, response):
        if response == "ok":
            values = dlg.get_values()

            def add():
                msg, config = backend.add_folder(self.get_config(), **values)
                self.get_application().update_config(config)
                self.refresh_all()
                if msg not in backend.TRACKED:
                    self._tell(f"The folder was not added: {msg}.")
                elif values["direction"] == PARTIAL and values["main_path"]:
                    self._start_choosing(values["device_name"], backend.tracked_as(
                        config, values["device_name"], values["path"]))
            self._when_reachable([values["path"], values["main_path"]], add)
        dlg.destroy()


def show_progress(row_data, progress):
    """Show how far the check of a folder is in its row. `progress`: a CheckProgress, None before its turn."""
    bar = row_data["progress_bar"]
    if progress is not None and progress.fraction is None and progress.done:
        bar.pulse()                 # how many files there are is not known: it moves, without saying how far
    else:
        bar.set_fraction(progress.fraction or 0 if progress else 0)
    row_data["progress_text"].set_text(progress_text(progress))


def number(count):
    """1 234 567, with thin spaces: next to a size, a comma could be a decimal one ("1,5 GB" in many languages)."""
    return f"{count:,}".replace(",", "\u202f")


def progress_text(progress):
    if progress is None:
        return "Waiting for its turn"
    if progress.step == READING:
        doing = f"Reading {progress.device}"
        files = f"{number(progress.done)} of about {number(progress.total)} files" if progress.total and progress.done < progress.total \
            else f"{number(progress.done)} files"
    else:
        doing, files = "Comparing", f"{number(progress.done)} of {number(progress.total)} files"
        if progress.bytes_total:
            files += f", {GLib.format_size(progress.bytes_done)} of {GLib.format_size(progress.bytes_total)}"
    left = f" · {time_left(progress.seconds_left)}" if progress.seconds_left else ""
    return f"Step {progress.number} of {CHECK_STEPS} · {doing} · {files}{left}"


def time_left(seconds):
    """About how long, without a precision it does not have."""
    if seconds < 10:
        return "a few seconds left"
    if seconds < 55:
        return f"about {math.ceil(seconds / 10) * 10} s left"
    minutes = round(seconds / 60)
    return f"about {minutes} min left" if minutes < 60 else f"about {minutes // 60} h {minutes % 60} min left"


class Sizes:
    """How much a checked folder holds, and how much a sync would copy."""

    def __init__(self, classified, main, device, partial=False):
        """`partial`: the device has only the files chosen for it."""
        def size(files, side):
            return sum(classified.seen[path][side][0] for path in files if classified.seen[path][side])
        self.held = [size(classified.seen, side) for side in (0, 1)]
        # what goes to the main device, and to the other one
        self.to_copy = [sum(size(classified.get((kind, source)) or (), side) for kind in (NEW, CHANGED))
                        for source, side in ((device, 1), (main, 0))]
        self.deleted = sum(len(classified.get((DELETE, name)) or ()) for name in (main, device))
        self.moved = sum(len(classified.get((MOVED, name)) or ()) for name in (main, device))
        self.conflicts = len(classified.get(CONFLICT) or ())
        self.names, self.partial = (main, device), partial
        self.to_take_off = size(classified.get((TAKE_OFF, device)) or (), 1)

    @property
    def text(self):
        """10 GB ← 500 MB | 5% new"""
        held, new = self.held[self.partial], sum(self.to_copy)
        text = GLib.format_size(held)
        if self.partial:
            text += f" of {GLib.format_size(self.held[0])}"
        if new:
            text += f" ← Sync {GLib.format_size(new)}"
            if held:
                percent = 100 * new / held
                text += f" | {'<1' if percent < 1 else number(round(percent))}% new"
        if self.to_take_off:
            text += f" | {GLib.format_size(self.to_take_off)} to take off"
        return text

    @property
    def details(self):
        lines = [f"{GLib.format_size(held)} on {name}" for held, name in zip(self.held, self.names)]
        lines += [f"{GLib.format_size(size)} to copy to {name}" for size, name in zip(self.to_copy, self.names) if size]
        if self.to_take_off:
            lines.append(f"{GLib.format_size(self.to_take_off)} to take off {self.names[1]}: not chosen for it")
        if self.moved:
            lines.append(f"{number(self.moved)} file{'s' if self.moved != 1 else ''} to rename: nothing to copy")
        if self.deleted:
            lines.append(f"{number(self.deleted)} file{'s' if self.deleted != 1 else ''} deleted on one side")
        return "\n".join(lines)


def check_notes(classified, device):
    """(text, details) of what a check found but does not propose, or None."""
    hidden = sorted(path for files in classified.hidden.values() for path in files)
    texts, details = [], []         # what the user can solve goes first
    if classified.refused:
        count = len(classified.refused)
        texts.append(f"{count} file{'s' if count != 1 else ''} cannot be copied (point here to see why)")
        details += [f"{path.removeprefix('./')}: {why}" for path, why in sorted(classified.refused.items())]
    if hidden:
        texts.append(f"{len(hidden)} other change{'s' if len(hidden) != 1 else ''} not proposed: "
                     f"the folder's sync direction with {device}")
        details += [path.removeprefix("./") for path in hidden]
    if classified.not_synced:
        count = len(classified.not_synced)
        texts.append("1 link or special file is not synced" if count == 1 else
                     f"{count} links or special files are not synced")
        details += [f"{path.removeprefix('./')}: {why}" for path, why in sorted(classified.not_synced.items())]
    if not texts:
        return None
    return " · ".join(texts), "\n".join(details[:20] + (["…"] if len(details) > 20 else []))
