import io
import os
import threading
from contextlib import redirect_stderr, redirect_stdout
import time
from pathlib import Path

import yaml  # Make sure yaml is imported (or whatever parser backend uses)
from gi.repository import Gtk, GLib, Gdk, Gio
from noserversync.synclib import get_main_device

from .dialogs import AddDeviceDialog, AddFolderDialog
from .sync_window import SyncWindow

APP_NAME = "NoServerSync"


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(title=APP_NAME, default_width=1100, default_height=800, **kwargs)
        self._selected_device = None
        self._selected_folder = None
        self._folder_sync_cache = {}  # Stores {folder_name: {"report": ..., "classified": ..., "has_changes": bool}}
        self._checking_folders = set()  # Tracks which folders are actively running checks
        self._just_synced_folders = set()  # Track folders that were just synced
        icons = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        if str(Path(__file__).parent / "icons") not in icons.get_search_path():
            icons.add_search_path(str(Path(__file__).parent / "icons"))  # sync-unlink-symbolic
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

        # Poll for device connection changes every 5 seconds
        GLib.timeout_add_seconds(5, self._on_device_poll_tick)

    def _on_device_poll_tick(self):
        """Called periodically by GLib to refresh devices and check connectivity."""
        self.refresh_devices()
        return True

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

    def _build_ui(self):
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # HeaderBar
        header = Gtk.HeaderBar()
        menu = Gio.Menu()
        menu.append("Settings", "app.settings")
        menu.append("About", "app.about")
        menu.append("Quit", "app.quit")
        menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic")
        menu_btn.set_menu_model(menu)
        header.pack_end(menu_btn)

        title_label = Gtk.Label(label=APP_NAME, css_classes=["title"])
        header.set_title_widget(title_label)
        self.set_titlebar(header)    # the window's own title bar, not a second one inside it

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
                                      min_content_height=130)
        self.devices_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE,
                                        css_classes=["boxed-list"])
        self.devices_list.connect("row-selected", self.on_device_selected)
        scroller.set_child(self.devices_list)
        vbox.append(scroller)

        frame.set_child(vbox)
        return frame

    def _build_single_main_panel(self):
        """Single panel containing folders and check button."""
        frame = Gtk.Frame(margin_start=12, margin_end=12, margin_top=6, margin_bottom=12)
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

        self.spinner = Gtk.Spinner(spinning=False)
        top_row.append(self.spinner)
        vbox.append(top_row)

        folders_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                            vscrollbar_policy=Gtk.PolicyType.NEVER)
        folders_scroll.set_min_content_height(70)
        self.folders_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["boxed-list"])
        self.folders_list.connect("row-selected", self.on_folder_selected)
        folders_scroll.set_child(self.folders_list)
        vbox.append(folders_scroll)

        frame.set_child(vbox)
        return frame

    def refresh_all(self):
        self.refresh_devices()
        self.refresh_folders()

    def refresh_devices(self):
        from . import backend
        rows = backend.list_devices(self.get_config())
        self._fill_list_devices(self.devices_list, rows)

    def refresh_folders(self):
        from . import backend
        devices = backend.list_devices(self.get_config())
        names = [d["name"] for d in devices]
        rows = backend.list_folders(self.get_config(), names, self._selected_device)
        self._fill_list_folders(self.folders_list, rows)

    def _fill_list_devices(self, listbox, rows):
        self._clear_listbox(listbox)

        # Sort so main device is at the very top
        rows_sorted = sorted(rows, key=lambda d: not d.get("is_main", False))

        for row_data in rows_sorted:
            is_main = row_data.get("is_main", False)
            connected = row_data.get("connected", False)
            is_selected = (row_data["name"] == self._selected_device)

            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12,
                          margin_top=8, margin_bottom=8,
                          margin_start=12, margin_end=12)

            device_type = row_data.get("type", "COMPUTER").upper()

            if device_type == "COMPUTER":
                icon_name = "computer-symbolic"
            elif device_type == "USB":
                icon_name = "media-removable-symbolic"
            elif device_type == "DRIVE":
                icon_name = "drive-harddisk-symbolic"
            elif device_type in ("PHONE", "IPAD"):
                icon_name = "phone-symbolic"
            else:
                icon_name = "computer-symbolic"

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
                main_badge = Gtk.Label(label="MAIN DEVICE", css_classes=["main-device"])
                box.append(main_badge)
            elif is_selected and connected:
                sel_badge = Gtk.Label(label="Selected to Sync", css_classes=["selected-badge"])
                box.append(sel_badge)
            elif connected:
                online_badge = Gtk.Label(label="Connected", css_classes=["connected-badge"])
                box.append(online_badge)
            else:
                offline_badge = Gtk.Label(label="Offline", css_classes=["dim-label"])
                box.append(offline_badge)
            if not is_main:
                remove_btn = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat"],
                                        tooltip_text="Remove this device (no file is deleted)")
                remove_btn.connect("clicked", lambda _, n=row_data["name"]: self.on_remove_device(n))
                row_data["remove_button"] = remove_btn
                box.append(remove_btn)

            row = Gtk.ListBoxRow(child=box)
            row.row_data = row_data

            if is_main:
                row.get_style_context().add_class("main-device")
                row.set_selectable(False)
                row.set_activatable(False)

            listbox.append(row)

    def _fill_list_folders(self, listbox, rows):
        from . import backend
        self._clear_listbox(listbox)
        gui_config = self._load_gui_config()
        disabled_folders = gui_config.get("disabled_folders", [])

        for row_data in rows:
            folder_name = row_data["name"]

            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12,
                          margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)

            # Checkbox to activate or deactivate sync checks for this folder
            is_active = folder_name not in disabled_folders
            check_btn = Gtk.CheckButton(active=is_active)
            check_btn.set_valign(Gtk.Align.CENTER)
            check_btn.connect("toggled", lambda btn, f=folder_name: self._on_folder_toggle_sync(f, btn.get_active()))
            box.append(check_btn)

            icon_name = row_data.get("icon", "folder-symbolic")
            icon = Gtk.Image(icon_name=icon_name)
            box.append(icon)

            label = Gtk.Label(label=folder_name, halign=Gtk.Align.START, css_classes=["heading"])
            sub = Gtk.Label(label=row_data["subtitle"], halign=Gtk.Align.START, css_classes=["dim-label"])
            box.append(label)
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
                    location = backend.folder_location(device, folder_name)
                    relink = Gtk.Button(label=f"Link on {device}…", css_classes=["suggested-action"],
                                        valign=Gtk.Align.CENTER,
                                        tooltip_text=f"Choose the real '{folder_name}' folder on {device}")
                    relink.connect("clicked", lambda _, f=folder_name, d=device, p=location["path"]:
                                   self.on_change_location(f, d, p))
                    row_data["relink_buttons"][device] = relink
                    box.append(relink)
            elif folder_name in self._just_synced_folders:
                synced_badge = Gtk.Label(label="Just synced", css_classes=["connected-badge"])
                box.append(synced_badge)
            elif not is_active:
                disabled_badge = Gtk.Label(label="Check disabled", css_classes=["dim-label"])
                box.append(disabled_badge)
            elif folder_name in self._checking_folders:
                pbar = Gtk.ProgressBar(valign=Gtk.Align.CENTER)
                fraction = getattr(self, "_folder_progress", {}).get(folder_name, 0.0)
                pbar.set_fraction(fraction)
                pbar.set_size_request(120, -1)
                box.append(pbar)
            elif folder_name in self._folder_sync_cache:
                cache_entry = self._folder_sync_cache[folder_name]
                if cache_entry.get("error"):
                    sub.set_text(f"Couldn't check: {cache_entry['error']}")
                    sub.add_css_class("warning")
                    failed = Gtk.Label(label="Couldn't check", css_classes=["warning"],
                                       tooltip_text=cache_entry["error"])
                    row_data["check_error"] = failed
                    box.append(failed)
                elif cache_entry["has_changes"]:
                    sync_btn = Gtk.Button(label="Do Sync", css_classes=["suggested-action"])
                    sync_btn.connect("clicked", lambda _, f=folder_name: self._open_sync_for_folder(f))
                    box.append(sync_btn)
                else:
                    badge = Gtk.Label(label="Nothing new to sync", css_classes=["dim-label"])
                    box.append(badge)

            if not row_data.get("missing_on") and not row_data.get("problems"):
                row_data["location_button"] = self._locations_button(folder_name, None, ["flat"])
                box.append(row_data["location_button"])

            settings_btn = Gtk.Button(icon_name="emblem-system-symbolic", css_classes=["flat"],
                                      valign=Gtk.Align.CENTER,
                                      tooltip_text="Folder settings: ignored file endings, files and subfolders")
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
            listbox.append(row)

    def _confirm(self, heading, body, action_label, on_yes):
        from gi.repository import Adw
        dialog = Adw.MessageDialog(transient_for=self, modal=True, heading=heading, body=body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("yes", action_label)
        dialog.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda d, r: on_yes() if r == "yes" else None)
        self.confirm_dialog = dialog
        dialog.present()

    def on_remove_device(self, name):
        def remove():
            from . import backend
            config = backend.remove_device(self.get_config(), name)
            self.get_application().update_config(config)
            if self._selected_device == name:
                self._selected_device = None
                self.btn_check.set_sensitive(False)
            self._folder_sync_cache.clear()
            self.refresh_all()
        self._confirm(f"Remove {name}?",
                      f"SyncMaster forgets {name} and the folders it synced with it. "
                      "No file is deleted, on any device.", "Remove", remove)

    def on_remove_folder(self, folder_name):
        device = self._selected_device

        def remove():
            from . import backend
            config = backend.untrack_folder(self.get_config(), device, folder_name)
            self.get_application().update_config(config)
            self._folder_sync_cache.pop(folder_name, None)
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

    @staticmethod
    def _clear_listbox(listbox):
        child = listbox.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            listbox.remove(child)
            child = nxt

    def get_config(self):
        from . import backend
        config = backend.load_config()
        self.get_application().update_config(config)
        return config

    def on_device_selected(self, listbox, row):
        if row is None:
            return
        data = row.row_data
        if data.get("is_main", False):
            return

        self._selected_device = data["name"]
        self._folder_sync_cache.clear()
        self._checking_folders.clear()
        self._just_synced_folders.clear()
        self.refresh_folders()
        if data.get("connected", False):
            self.btn_check.set_sensitive(True)

    def on_folder_selected(self, listbox, row):
        if row is None:
            self._selected_folder = None
            return
        data = row.row_data
        self._selected_folder = data["name"]

    def run_check_diff(self):
        from . import backend
        from noserversync.synclib import get_connected_devices, classify_linked_files, UNCHANGED, NOT_CLASSIFIED

        if not self._selected_device:
            return

        config = backend.load_config()
        device_list = get_connected_devices(config)
        if not device_list:
            return

        main = get_main_device(config)
        target_device = self._selected_device

        # Read disabled folders from config_gui.yml
        gui_config = self._load_gui_config()
        disabled_folders = gui_config.get("disabled_folders", [])

        # Get all shared folders for this device, filtering out disabled ones
        folders = backend.list_folders(config, [target_device], target_device)
        folder_names = [f["name"] for f in folders
                        if f["name"] not in disabled_folders and not f.get("missing_on")
                        and not f.get("problems")]  # never compare a stale copy or a missing folder

        if not folder_names:
            return

        self._just_synced_folders.clear()

        self._folder_progress = {}
        for fname in folder_names:
            self._checking_folders.add(fname)
            self._folder_progress[fname] = 0.0

        self.refresh_folders()
        self.btn_check.set_sensitive(False)

        def worker():
            for folder_name in folder_names:
                last_time = [0.0]

                def update_progress(current, total):
                    if total > 0:
                        current_time = time.time()
                        fraction = min(max(current / float(total), 0.0), 1.0)
                        if (current_time - last_time[0] >= 1.0) or (current == total):
                            self._folder_progress[folder_name] = fraction
                            GLib.idle_add(self.refresh_folders)
                            last_time[0] = current_time

                try:
                    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):   # its console progress bar
                        classified = classify_linked_files(
                            config, target_device, folder_name,
                            progress_callback=update_progress
                        )
                except Exception as error:  # FolderNotReachable, a folder it may not read...: shown on the row
                    GLib.idle_add(self._store_folder_cache, folder_name, {"error": str(error) or type(error).__name__})
                    continue

                # anything but files unchanged on both sides, changed-on-both (conflicts) included
                has_any = any(files for key, files in classified.items() if key not in (UNCHANGED, NOT_CLASSIFIED))

                GLib.idle_add(self._store_folder_cache, folder_name, {
                    "classified": classified,
                    "main": main,
                    "device": target_device,
                    "has_changes": has_any
                })

            GLib.idle_add(self._finish_checking)

        threading.Thread(target=worker, daemon=True).start()

    def _store_folder_cache(self, folder_name, data):
        self._checking_folders.discard(folder_name)
        self._folder_sync_cache[folder_name] = data
        self.refresh_folders()
        return GLib.SOURCE_REMOVE

    def _finish_checking(self):
        self.spinner.stop()
        self.btn_check.set_sensitive(True)
        self.refresh_folders()
        return GLib.SOURCE_REMOVE

    def _open_sync_for_folder(self, folder_name):
        cache_data = self._folder_sync_cache.get(folder_name)
        if not cache_data:
            return

        sync_win = SyncWindow(
            parent=self,
            config=self.get_config(),
            device=cache_data["device"],
            folder=folder_name,
            classified=cache_data["classified"],
            main=cache_data["main"],
            on_synced_callback=self._on_folder_synced
        )
        sync_win.present()

    def _on_folder_synced(self, folder_name):
        if folder_name in self._folder_sync_cache:
            del self._folder_sync_cache[folder_name]
        self._just_synced_folders.add(folder_name)
        self.refresh_folders()

    def on_add_device(self):
        from . import backend
        existing = [d["name"] for d in backend.list_devices(self.get_config())]
        dlg = AddDeviceDialog(self, existing=existing)
        dlg.connect("response", self.on_add_device_response)
        dlg.present()

    def on_add_device_response(self, dlg, response):
        from . import backend
        if response == "ok":
            values = dlg.get_values()
            msg, config = backend.add_device(self.get_config(), **values)
            self.get_application().update_config(config)
            self.refresh_all()
        dlg.destroy()

    def on_add_folder(self):
        from . import backend
        devices = backend.list_devices(self.get_config())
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

    def on_set_up_on_main(self, row_data):
        """Track on the main device a folder only the selected device tracks."""
        from . import backend
        from .dialogs import choose_folder
        main = row_data["missing_on"]
        name = row_data["name"]

        def use(path):
            if os.path.basename(os.path.normpath(path)) != name:
                self._tell(f"The folder must be called '{name}' on {main} too (NoServerSync pairs folders by name).")
                return
            config = self.get_config()
            direction = config.get("tracked_folders", {}).get(name, {}).get("devices_direction", {}).get(
                self._selected_device, "bidirectional")
            msg, config = backend.track_folder(config, main, path, direction)
            self.get_application().update_config(config)
            self.refresh_folders()

        if row_data.get("found"):
            use(row_data["found"])
        else:
            main_path = self.get_config()["devices"][main]["path"]
            choose_folder(self, use, initial_folder=main_path, title=f"'{name}' on {main}")

    def _locations_button(self, folder_name, label, css_classes):
        """A button showing where the folder is on each device, each with a Change… button."""
        from . import backend
        config = self.get_config()
        devices = [get_main_device(config), self._selected_device]

        grid = Gtk.Grid(column_spacing=12, row_spacing=8, margin_top=8, margin_bottom=8,
                        margin_start=8, margin_end=8)
        popover = Gtk.Popover(child=grid)
        for i, device in enumerate(devices):
            location = backend.folder_location(device, folder_name)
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
            change = Gtk.Button(label="Change…")
            change.connect("clicked", lambda _, d=device, p=location["path"]: (
                popover.popdown(), self.on_change_location(folder_name, d, p)))
            grid.attach(name, 0, i, 1, 1)
            grid.attach(where, 1, i, 1, 1)
            grid.attach(change, 2, i, 1, 1)

        button = Gtk.MenuButton(popover=popover, css_classes=css_classes, valign=Gtk.Align.CENTER,
                                tooltip_text=f"Where {folder_name} is on each device")
        if label:
            button.set_label(label)
        else:
            button.set_icon_name("folder-open-symbolic")
        return button

    def on_change_location(self, folder_name, device, current_path):
        """Point the folder on `device` at another folder, keeping its sync history."""
        from . import backend
        from .dialogs import choose_folder
        root = self.get_config()["devices"][device]["path"]
        start = current_path if current_path and os.path.isdir(current_path) else root

        def use(path):
            try:
                message, config = backend.relocate_folder(self.get_config(), device, folder_name, path)
            except ValueError as error:
                self._tell(str(error))
                return
            self.get_application().update_config(config)
            self._folder_sync_cache.pop(folder_name, None)
            self.refresh_folders()
            self._tell(message)

        choose_folder(self, use, initial_folder=start, title=f"'{folder_name}' on {device}")

    def on_folder_settings(self, folder_name):
        """The folder's ignored endings, files and subfolders, to add or remove."""
        from . import backend
        from .folder_settings import FolderSettingsDialog
        main = get_main_device(self.get_config())
        root = backend.folder_location(main, folder_name)["path"] if main else None

        def changed():  # what is compared changed: an earlier check no longer holds
            self._folder_sync_cache.pop(folder_name, None)
            self.refresh_folders()

        self.folder_settings_dialog = FolderSettingsDialog(self, folder_name, root, on_changed=changed)
        self.folder_settings_dialog.present(self)

    def _tell(self, message):
        dialog = Gtk.AlertDialog(message=message)
        dialog.show(self)

    def on_add_folder_response(self, dlg, response):
        from . import backend
        if response == "ok":
            values = dlg.get_values()
            msg, config = backend.add_folder(self.get_config(), **values)
            self.get_application().update_config(config)
            self.refresh_all()
        dlg.destroy()
