from gi.repository import Adw, Gio, Gtk
from noserversync.synclib import ConfigError, restore_config_backup

from .backend import load_config as _load_config
from .main_window import MainWindow
from .settings_window import config_file, open_path
from .updates import app_version


class NoServerSyncGUIApp(Gtk.Application):
    def __init__(self, **kwargs):
        super().__init__(flags=Gio.ApplicationFlags.DEFAULT_FLAGS, **kwargs)
        self.config = None
        self.window = None
        self.config_window = None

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

        trash = Gio.SimpleAction.new("trash", None)
        trash.connect("activate", self.on_trash)
        self.add_action(trash)

        # Create Quit action
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", self.on_quit)
        self.add_action(quit_action)

    def do_activate(self):
        if self.window is None:
            try:
                self.config = _load_config()
            except ConfigError as error:
                self._ask_about_config(error)
                return
            self.window = MainWindow(application=self)
        self.window.present()

    def _ask_about_config(self, error):
        """The configuration cannot be read: say so, instead of not opening."""
        if self.config_window is None:
            self.config_window = Gtk.ApplicationWindow(application=self, title="Sync Master", default_width=500)
        window = self.config_window
        window.present()
        dialog = Adw.MessageDialog(transient_for=window, modal=True, heading="The configuration cannot be read",
                                   body=f"{error}\n\nYour files are not affected.")
        dialog.add_response("quit", "Quit")
        dialog.add_response("open", "Open the File")
        dialog.add_response("again", "Try Again")
        if config_file().with_name(config_file().name + ".bak").exists():
            dialog.add_response("restore", "Restore the Last Good One")
            dialog.set_response_appearance("restore", Adw.ResponseAppearance.SUGGESTED)

        def answered(_, response):
            if response in ("restore", "again"):
                if response == "restore":
                    try:
                        restore_config_backup()
                    except OSError as e:
                        self._ask_about_config(e)
                        return
                self.config_window = None
                self.activate()         # opens the main window, or asks again
                window.destroy()
            elif response == "open":
                open_path(window, config_file())
                self._ask_about_config(error)
            else:
                self.quit()
        dialog.connect("response", answered)
        self.config_dialog = dialog
        dialog.present()

    def get_config(self):
        """Return the app's config (single source of truth)."""
        return self.config

    def update_config(self, new_config):
        """Update the app's config and persist to disk."""
        self.config = new_config

    def on_about(self, action, param):
        """Show About dialog."""
        # Not Adw.AboutDialog: it loads libadwaita's style, and the look of the whole app would change
        self.about_dialog = Gtk.AboutDialog(
            transient_for=self.window,
            modal=True,
            program_name="Sync Master",
            version=app_version(),
            comments="Keep folders in step between your computer and your devices, without a server",
            authors=["Agus Somacal"],
            website="https://github.com/GluonTools/sync-master",
            website_label="github.com/GluonTools/sync-master",
            license_type=Gtk.License.GPL_3_0_ONLY,
            logo_icon_name=self.get_application_id(),
        )
        self.about_dialog.present()

    def on_settings(self, action=None, param=None):
        """Where the configuration lives, to open or edit it by hand."""
        from .settings_window import SettingsWindow
        self.settings_window = SettingsWindow(self.window, self.window._get_gui_config_path(), self.reload_config)
        self.settings_window.present()

    def on_trash(self, action=None, param=None):
        """What syncs replaced or deleted, to look at or put back."""
        from .trash_window import TrashWindow
        self.trash_window = TrashWindow(self.window, self.window.on_restored)
        self.trash_window.present()

    def reload_config(self):
        """Read config.yml again (after a hand edit) and show it."""
        self.config = _load_config()
        if self.window is not None:
            self.window.refresh_all()

    def on_quit(self, action, param):
        """Quit the application."""
        self.quit()

