from gi.repository import Gtk, Gio
from noserversync.synclib import get_main_device

from .backend import load_config as _load_config
from .main_window import MainWindow


class NoServerSyncGUIApp(Gtk.Application):
    def __init__(self, **kwargs):
        super().__init__(flags=Gio.ApplicationFlags.NON_UNIQUE, **kwargs)
        self.config = None
        self.window = None

    def do_startup(self):
        Gtk.Application.do_startup(self)

        # Create About dialog
        action = Gio.SimpleAction.new("about", None)
        action.connect("activate", self.on_about)
        self.add_action(action)

        settings = Gio.SimpleAction.new("settings", None)
        settings.connect("activate", self.on_settings)
        self.add_action(settings)
        self.set_accels_for_action("app.settings", ["<Control>comma"])

        # Create Quit action
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", self.on_quit)
        self.add_action(quit_action)

    def do_activate(self):
        print("[GUI_APP] Loading config on startup...")
        self.config = _load_config()

        # Check if main device is set
        main = get_main_device(self.config)
        if not main:
            print("[GUI_APP] WARNING: No main device configured!")
            # Could show warning dialog, or just rely on run_sync() check

        print(f"[GUI_APP] Config loaded: devices={list(self.config['devices'].keys())}, main={main}")

        if self.window is None:
            self.window = MainWindow(application=self)
        self.window.present()

    def get_config(self):
        """Return the app's config (single source of truth)."""
        return self.config

    def update_config(self, new_config):
        """Update the app's config and persist to disk."""
        self.config = new_config
        print(f"[GUI_APP] Config updated in memory")

    def on_about(self, action, param):
        """Show About dialog."""
        dialog = Gtk.AboutDialog(
            transient_for=self.window,
            program_name="NoServerSync",
            version="0.1.0",
            comments="Serverless folder synchronization between devices",
            authors=["Agus Somacal"],
            license_type=Gtk.License.MIT_X11,
            logo_icon_name="folder-sync-symbolic"
        )
        dialog.connect("response", lambda d, r: d.destroy())
        dialog.present()

    def on_settings(self, action=None, param=None):
        """Where the configuration lives, to open or edit it by hand."""
        from .settings_window import SettingsWindow
        self.settings_window = SettingsWindow(self.window, self.window._get_gui_config_path(), self.reload_config)
        self.settings_window.present()

    def reload_config(self):
        """Read config.yml again (after a hand edit) and show it."""
        self.config = _load_config()
        if self.window is not None:
            self.window.refresh_all()

    def on_quit(self, action, param):
        """Quit the application."""
        self.quit()
