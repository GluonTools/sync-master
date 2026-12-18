"""NoServerSyncGUI package - GTK4 frontend for noserversync."""
__version__ = "0.1.0"

import gi

# Before any module of this package imports Gtk, whichever is imported first
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from .gui_app import NoServerSyncGUIApp
from .main_window import MainWindow
from .dialogs import AddDeviceDialog, AddFolderDialog
from .backend import load_config, list_devices, add_device, list_folders, add_folder

__all__ = [
    "NoServerSyncGUIApp",
    "MainWindow",
    "AddDeviceDialog",
    "AddFolderDialog",
    "load_config",
    "list_devices",
    "add_device",
    "list_folders",
    "add_folder",
]