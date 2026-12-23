"""What is plugged in: the drives and phones the desktop has mounted, and when that changes."""
import os

from gi.repository import Gio, GLib, Gtk
from noserversync.synclib import DRIVE, IPAD, PHONE, USB, device_name_is_valid

LOOK_AFTER = (300, 2500)    # ms after a change: a phone's files take a moment to be there

_PHONE_SCHEMES = ("mtp", "gphoto2")
_APPLE_SCHEMES = ("afc",)


def volume_monitor():
    return Gio.VolumeMonitor.get()


def mounted():
    """[{"name", "path", "type"}] of what is mounted and has a folder, by name."""
    places = {}
    for mount in volume_monitor().get_mounts():
        root = mount.get_root()
        path = root.get_path()      # None: its files cannot be opened as files
        if mount.is_shadowed() or not path or path == "/":
            continue
        drive = mount.get_drive()
        places[os.path.normpath(path)] = {
            "name": mount.get_name(), "path": os.path.normpath(path),
            "type": _type(root.get_uri_scheme(), bool(drive and drive.is_removable()))}
    return sorted(places.values(), key=lambda place: (place["name"].lower(), place["path"]))


def _type(scheme, removable):
    if scheme in _PHONE_SCHEMES:
        return PHONE
    if scheme in _APPLE_SCHEMES:
        return IPAD
    return USB if removable else DRIVE


def mount_of(path):
    """What to eject to unplug the device at `path`, or None if it is not on something that can be."""
    path, found, longest = os.path.normpath(path), None, 0
    for mount in volume_monitor().get_mounts():
        root = mount.get_root().get_path()
        if not root or root == "/" or mount.is_shadowed() or not (mount.can_eject() or mount.can_unmount()):
            continue
        root = os.path.normpath(root)
        if (path == root or path.startswith(root + "/")) and len(root) > longest:
            found, longest = mount, len(root)
    return found


def eject(mount, window, done):
    """Eject it, writing what is left to write. `done(error)`: None if it can be unplugged, "" if the user was told."""
    kind = "eject" if mount.can_eject() else "unmount"

    def finished(source, result):
        try:
            getattr(mount, f"{kind}_with_operation_finish")(result)
        except GLib.Error as error:
            handled = error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.FAILED_HANDLED)
            done("" if handled else error.message)
        else:
            done(None)
    getattr(mount, f"{kind}_with_operation")(Gio.MountUnmountFlags.NONE, Gtk.MountOperation(parent=window), None,
                                             finished)


def not_added(places, config_devices):
    """The `places` that are not yet the place of one of the devices."""
    used = {os.path.normpath(device["path"]) for device in config_devices.values() if device.get("path")}
    return [place for place in places if os.path.normpath(place["path"]) not in used]


def free_name(name, taken):
    """A device name like `name` that can be used and is not in `taken`."""
    name = "".join(c if c.isprintable() and c not in "/\\" else " " for c in name)
    name = " ".join(name.split()).lstrip(". ")[:90].strip()
    if not device_name_is_valid(name):
        name = "device"
    found, number = name, 2
    while found in taken:
        found, number = f"{name} {number}", number + 1
    return found


class Watcher:
    """Calls `on_change()` shortly after something is mounted or unmounted, once for changes that come together."""

    def __init__(self, on_change):
        self._on_change = on_change
        self._monitor = volume_monitor()      # kept: it says nothing once it is freed
        self._timers = []
        self._handlers = [self._monitor.connect(signal, self._changed)
                          for signal in ("mount-added", "mount-removed", "mount-changed")]

    def _changed(self, *_):
        self._cancel()
        self._timers = [GLib.timeout_add(delay, self._look) for delay in LOOK_AFTER]

    def _look(self):
        self._timers.pop(0)         # they run in order
        self._on_change()
        return GLib.SOURCE_REMOVE

    def _cancel(self):
        for timer in self._timers:
            GLib.source_remove(timer)
        self._timers = []

    def stop(self):
        self._cancel()
        for handler in self._handlers:
            self._monitor.disconnect(handler)
        self._handlers = []
