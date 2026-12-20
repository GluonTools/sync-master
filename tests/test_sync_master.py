"""Sync Master tests.

The unit tests run anywhere. The GUI tests drive the real GTK windows, so they
only run when `run_tests.py` provides a headless display (gui tier).
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

GUI = "gui" in (os.environ.get("AUTOMATALL_TEST_TIERS") or "").split(",")


class SandboxTestCase(unittest.TestCase):
    """A temporary XDG_DATA_HOME and working directory; both restored afterwards."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patcher = mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.tmp / "xdg")})
        patcher.start()
        self.addCleanup(patcher.stop)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        self.usb = self.tmp / "usb"
        self.usb.mkdir()


class TestDataDir(SandboxTestCase):
    def test_data_dir_follows_xdg(self):
        from sync_master.app import data_dir
        self.assertEqual(data_dir(), self.tmp / "xdg" / "automatall" / "sync_master")


class TestBackend(SandboxTestCase):
    def setUp(self):
        super().setUp()
        os.chdir(self.tmp)  # NoServerSync keeps DEVICES/ relative to the working directory

    def test_add_devices(self):
        from sync_master.NoServerSyncGUI import backend

        config = backend.load_config()
        msg, config = backend.add_device(config, "laptop", "/tmp", "COMPUTER", "bidirectional", set_as_main=True)
        self.assertEqual(msg, "Device added")
        msg, config = backend.add_device(config, "usb", str(self.usb), "USB", "bidirectional")
        self.assertEqual(msg, "Device added")

        rows = {r["name"]: r for r in backend.list_devices(config)}
        self.assertTrue(rows["laptop"]["is_main"])
        self.assertTrue(rows["usb"]["connected"])
        saved = backend.load_config()  # read back from DEVICES/config.yml
        self.assertEqual(sorted(saved["devices"]), ["laptop", "usb"])
        self.assertEqual(saved["sync"]["main_device"], "laptop")

    def test_existing_name_and_missing_path_are_refused(self):
        from sync_master.NoServerSyncGUI import backend

        config = backend.load_config()
        _, config = backend.add_device(config, "usb", str(self.usb), "USB", "bidirectional")
        msg, _ = backend.add_device(config, "usb", str(self.usb), "USB", "bidirectional")
        self.assertEqual(msg, "Device exists")
        msg, _ = backend.add_device(config, "other", str(self.tmp / "missing"), "USB", "bidirectional")
        self.assertEqual(msg, "Device not connected")


@unittest.skipUnless(GUI, "gui tier: run with `uv run run_tests.py`")
class TestWindow(SandboxTestCase):
    """Drives the real window: each test is a script of steps run inside GTK's main loop."""

    def run_app(self, steps, timeout_s=30):
        """Start the app as `main()` does and run `steps(window, app)` (a generator) in its loop.

        `yield <ms>` inside steps waits that long with the main loop running.
        Returns the app's final config. A crash in GTK kills the whole test run,
        which the runner reports as CRASHED.
        """
        from gi.repository import GLib

        import sync_master.app as entry
        import sync_master.NoServerSyncGUI.main_window as main_window

        errors = []
        state = {}

        class Driven(entry.NoServerSyncGUIApp):
            def do_activate(self):
                super().do_activate()
                state["app"] = self
                state["steps"] = steps(self.get_active_window(), self)
                GLib.timeout_add(300, self.advance)

            def advance(self):
                try:
                    delay = next(state["steps"])
                except StopIteration:
                    self.quit()
                    return False
                except Exception as e:  # report it from the test, not from GTK's loop
                    errors.append(e)
                    self.quit()
                    return False
                GLib.timeout_add(delay or 50, self.advance)
                return False

        opened = []

        class RecordingAddDevice(main_window.AddDeviceDialog):
            def __init__(dlg, *args, **kwargs):
                super().__init__(*args, **kwargs)
                opened.append(dlg)

        class RecordingAddFolder(main_window.AddFolderDialog):
            def __init__(dlg, *args, **kwargs):
                super().__init__(*args, **kwargs)
                opened.append(dlg)

        self.opened = opened
        with mock.patch.object(entry, "NoServerSyncGUIApp", Driven), \
                mock.patch.object(entry, "APP_ID", f"org.automatall.test.Sync{id(self)}"), \
                mock.patch.object(main_window, "AddDeviceDialog", RecordingAddDevice), \
                mock.patch.object(main_window, "AddFolderDialog", RecordingAddFolder):
            def give_up():
                errors.append(TimeoutError(f"the app did not finish within {timeout_s} s"))
                state["app"].quit()
                return False
            timer = GLib.timeout_add_seconds(timeout_s, give_up)
            entry.main(argv=[])
            if not errors:
                GLib.source_remove(timer)
        if errors:
            raise errors[0]
        return state["app"].get_config()

    def close_open_choosers(self):
        """Press Cancel on any folder chooser, as a user would."""
        from gi.repository import Gtk
        choosers = [w for w in Gtk.Window.list_toplevels()
                    if isinstance(w, Gtk.FileChooserDialog) and w.get_visible()]
        for chooser in choosers:
            chooser.response(Gtk.ResponseType.CANCEL)
        return len(choosers)

    def add_device(self, window, name, path, main, use_chooser):
        window.on_add_device()
        dialog = self.opened[-1]
        if use_chooser:
            dialog.path_chooser.emit("clicked")  # crashed the app before the FileDialog fix
            yield 1500
            self.assertEqual(self.close_open_choosers(), 1)
            yield 300
        dialog.name_entry.set_text(name)
        dialog.path_entry.set_text(path)
        dialog.main_switch.set_active(main)
        self.assertTrue(dialog.get_response_enabled("ok"))
        dialog.response("ok")
        yield 300

    def test_add_devices_with_and_without_chooser(self):
        def steps(window, app):
            yield from self.add_device(window, "laptop", "/tmp", True, use_chooser=True)
            yield from self.add_device(window, "usb", str(self.usb), False, use_chooser=False)

        config = self.run_app(steps)
        self.assertEqual(sorted(config["devices"]), ["laptop", "usb"])
        self.assertEqual(config["sync"]["main_device"], "laptop")
        # Saved in the data dir, wherever the app was started from
        saved = self.tmp / "xdg" / "automatall" / "sync_master" / "DEVICES" / "config.yml"
        self.assertIn("usb:", saved.read_text())

    def test_folder_chooser_stays_open(self):
        def steps(window, app):
            yield from self.add_device(window, "laptop", "/tmp", True, use_chooser=False)
            yield from self.add_device(window, "usb", str(self.usb), False, use_chooser=False)
            window._selected_device = "usb"
            window.on_add_folder()
            self.opened[-1]._browse()
            yield 3000  # the old FileChooserNative was freed (and crashed GTK) within this time
            self.assertEqual(self.close_open_choosers(), 1)
            yield 300
            self.opened[-1].response("cancel")
            yield 100

        self.run_app(steps)

    def test_add_device_dialog_validation(self):
        def steps(window, app):
            window.on_add_device()
            dialog = self.opened[-1]
            dialog.name_entry.set_text("usb")
            dialog.path_entry.set_text(str(self.tmp / "not-there"))
            self.assertFalse(dialog.get_response_enabled("ok"))
            dialog.path_entry.set_text("/")
            self.assertFalse(dialog.get_response_enabled("ok"))
            dialog.path_entry.set_text(str(self.usb))
            self.assertTrue(dialog.get_response_enabled("ok"))
            dialog.response("cancel")
            yield 100

        config = self.run_app(steps)
        self.assertEqual(list(config["devices"]), [])


    def test_settings_show_and_open_the_configuration(self):
        import sync_master.NoServerSyncGUI.settings_window as settings_window
        opened = []
        data = self.tmp / "xdg" / "automatall" / "sync_master"

        def steps(window, app):
            yield from self.add_device(window, "laptop", "/tmp", True, use_chooser=False)
            app.activate_action("settings", None)
            yield 300
            settings = app.settings_window
            self.assertEqual(settings.rows["config"], data / "DEVICES" / "config.yml")
            self.assertEqual(settings.rows["devices"], data / "DEVICES")
            settings.buttons["config"]["open"].emit("clicked")
            settings.buttons["config"]["show"].emit("clicked")
            settings.buttons["devices"]["show"].emit("clicked")
            self.assertEqual(opened, [(data / "DEVICES" / "config.yml", False),
                                      (data / "DEVICES" / "config.yml", True), (data / "DEVICES", False)])
            # a hand edit, then Reload
            config = settings.rows["config"]
            config.write_text(config.read_text().replace("laptop", "desktop"))
            settings.reload_button.emit("clicked")
            self.assertEqual(sorted(app.get_config()["devices"]), ["desktop"])
            self.assertEqual(settings.status.get_text(), "Configuration reloaded.")
            config.write_text("devices: [unclosed")
            settings.reload_button.emit("clicked")
            self.assertIn("Could not read the configuration", settings.status.get_text())
            settings.close()
            yield 100

        with mock.patch.object(settings_window, "open_path",
                               lambda parent, path, containing=False: opened.append((path, containing))):
            self.run_app(steps)


if __name__ == "__main__":
    unittest.main()
