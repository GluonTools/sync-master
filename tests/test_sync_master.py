"""Sync Master tests.

The unit tests run anywhere. The GUI tests drive the real GTK windows, so they
only run when `run_tests.py` provides a headless display (gui tier).
"""
import itertools
import logging
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

_NUMBERS = itertools.count()
GUI = "gui" in (os.environ.get("AUTOMATALL_TEST_TIERS") or "").split(",")


def load_tests(loader, tests, pattern):
    """All the tests, or the part of them run_tests.py asks this process for."""
    part, parts = map(int, (os.environ.get("AUTOMATALL_TEST_SHARD") or "0/1").split("/"))

    def each(suite):
        for test in suite:
            yield from each(test) if isinstance(test, unittest.TestSuite) else (test,)
    return unittest.TestSuite(list(each(tests))[part::parts])


def fake_monitor(mounts=()):
    """What Gio.VolumeMonitor.get() gives, without your drives (nor the desktop's services, which it starts)."""
    from gi.repository import GObject

    class Monitor(GObject.Object):
        __gtype_name__ = f"TestMonitor{next(_NUMBERS)}"
        __gsignals__ = {name: (GObject.SignalFlags.RUN_LAST, None, (object,))
                        for name in ("mount-added", "mount-removed", "mount-changed")}

        def get_mounts(self):
            return list(mounts)
    return Monitor()


class SandboxTestCase(unittest.TestCase):
    """A temporary XDG_DATA_HOME and working directory; both restored afterwards."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patcher = mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.tmp / "xdg"),
                                               "XDG_CONFIG_HOME": str(self.tmp / "xdg-config"),
                                               "XDG_STATE_HOME": str(self.tmp / "xdg-state")})  # not yours
        patcher.start()
        self.addCleanup(patcher.stop)
        # never the network: the tests that need an answer give one
        network = mock.patch("sync_master.NoServerSyncGUI.updates._fetch", side_effect=OSError("offline"))
        self.fetch = network.start()
        self.addCleanup(network.stop)
        # never your drives, and no answer that is only late because the computer is busy: see answers_slowly
        self.monitor = fake_monitor()
        for name, value in (("drives.volume_monitor", lambda: self.monitor), ("background.WAIT", 10)):
            patcher = mock.patch(f"sync_master.NoServerSyncGUI.{name}", value)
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


class TestFileTypes(unittest.TestCase):
    def test_types(self):
        from sync_master.NoServerSyncGUI import file_types
        self.addCleanup(file_types.use, {})
        for name, key in (("a.opus", "music"), ("A.MP3", "music"), ("x.tar.gz", "archive"), ("notes.v2.md", "text"),
                          ("Makefile", "other"), (".hidden", "other"), ("a.", "other"), ("a.docx", "document")):
            self.assertEqual((name, file_types.type_of(name)), (name, key))
        for wrong in (None, [], "music", 3):
            self.assertEqual(file_types.use(wrong), {})
        self.assertEqual(file_types.use({".Foo": "music", "bar": "nonsense", "mp3": "music", "": "music", 7: "text", "zip": ["x"]}),
                         {"foo": "music", "7": "text"})
        file_types.use({"backup.md": "archive"})
        self.assertEqual((file_types.type_of("a.backup.md"), file_types.type_of("a.md")), ("archive", "text"))


class TestUpdates(SandboxTestCase):
    def test_versions(self):
        from sync_master.NoServerSyncGUI.updates import is_newer
        self.assertTrue(is_newer("0.10.0", "0.9.1") and is_newer("v1.0.0", "0.9.1"))
        for found in ("0.9.1", "0.9.0", "1.0.0-rc1", "", None, 3, "1.0.0; rm"):
            self.assertFalse(is_newer(found, "0.9.1"), found)
        self.assertFalse(is_newer("1.0.0", ""))

    def test_only_a_version_is_taken_from_the_answer(self):
        from sync_master.NoServerSyncGUI.updates import latest_version
        self.fetch.side_effect = [b'{"tag_name": "v0.3.0"}', b'{"tag_name": "<b>now</b>"}', b"{}", b"not json"]
        self.assertEqual(latest_version(), "0.3.0")
        for _ in range(3):
            self.assertRaises(ValueError, latest_version)

    def test_once_a_day(self):
        from sync_master.NoServerSyncGUI.updates import OFF, is_due
        day = 24 * 3600
        self.assertEqual([is_due(at, 10 * day) for at in (None, "x", 8 * day, 9.5 * day, 11 * day)],
                         [True, True, True, False, True])
        with mock.patch.dict(os.environ, {OFF: "1"}):
            self.assertFalse(is_due(None, 10 * day))


class TestJobs(unittest.TestCase):
    """Work away from the interface's thread, whose main loop is run by hand here."""

    def setUp(self):
        from sync_master.NoServerSyncGUI.background import Jobs
        self.jobs, self.answers, self.gate = Jobs(), [], threading.Event()
        self.addCleanup(self.gate.set)

    def done(self, result, error):
        self.answers.append((result, error, threading.current_thread() is threading.main_thread()))

    def loop_until(self, condition):
        from gi.repository import GLib
        end = time.monotonic() + 10
        while not condition() and time.monotonic() < end:
            GLib.MainContext.default().iteration(False)
            time.sleep(0.005)
        self.assertTrue(condition())
        for _ in range(20):                                     # and nothing more comes
            GLib.MainContext.default().iteration(False)

    def test_a_quick_answer_comes_at_once_and_only_once(self):
        self.assertTrue(self.jobs.run("a", lambda: 1, self.done, wait=10))
        self.assertEqual(self.answers, [(1, None, True)])
        self.loop_until(lambda: True)
        self.assertEqual(len(self.answers), 1)
        self.assertEqual(self.jobs.running_for("a"), 0)

    def test_an_error_is_an_answer(self):
        error = OSError("unplugged")

        def fail():
            raise error
        self.assertTrue(self.jobs.run("a", fail, self.done, wait=10))
        self.assertEqual(self.answers, [(None, error, True)])
        self.assertTrue(self.jobs.run("a", lambda: 2, self.done, wait=10))      # and it can be asked again

    def test_a_late_answer_comes_in_the_interfaces_thread(self):
        self.assertFalse(self.jobs.run("a", lambda: self.gate.wait(10), self.done, wait=0.01))
        self.assertGreater(self.jobs.running_for("a"), 0)
        self.assertTrue(self.jobs.run("b", lambda: 1, self.done, wait=10))      # the others do not wait for it
        self.gate.set()
        self.loop_until(lambda: len(self.answers) == 2)
        self.assertEqual(self.answers, [(1, None, True), (True, None, True)])

    def test_asked_again_meanwhile_only_the_newest_counts(self):
        ran = []

        def work(name):
            ran.append(name)
            self.gate.wait(10)
            return name
        for name in ("first", "second", "third"):
            self.assertFalse(self.jobs.run("a", lambda n=name: work(n), self.done, wait=0.01))
        self.assertEqual(ran, ["first"])                        # one at a time: a stuck device gets one thread
        self.gate.set()
        self.loop_until(lambda: self.answers)
        self.assertEqual((ran, self.answers), (["first", "third"], [("third", None, True)]))


class TestLog(SandboxTestCase):
    def setUp(self):
        super().setUp()
        from sync_master.NoServerSyncGUI import logs
        self.logs, self.file = logs, self.tmp / "xdg-state" / "automatall" / "sync_master" / "sync-master.log"

    def write(self, *lines):
        handler = self.logs.start()
        for name, line in lines:
            logging.getLogger(name).info("%s", line)
        self.logs.stop(handler)

    def test_what_is_written(self):
        self.write(("noserversync.synclib", "copied a.md"), ("sync_master.app", "two\nlines \x1b[31m"),
                   ("another", "not ours"), ("noserversync", "odd \udcff name"))
        self.write(("sync_master", "later"))                    # added to, and each line once
        lines = self.file.read_text().splitlines()
        self.assertEqual([line.split(" INFO ")[1] for line in lines],
                         ["copied a.md", "two\\nlines \\x1b[31m", "odd \\udcff name", "later"])
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_it_does_not_grow_for_ever(self):
        with mock.patch.object(self.logs, "MAX_BYTES", 1000):
            self.write(*[("sync_master", "x" * 90)] * 200)
        files = list(self.file.parent.iterdir())
        self.assertEqual(len(files), 1 + self.logs.OLD_FILES)
        self.assertTrue(all(f.stat().st_size <= 1000 and f.stat().st_mode & 0o777 == 0o600 for f in files))

    def test_the_app_works_without_it(self):
        self.file.parent.parent.mkdir(parents=True)
        self.file.parent.write_text("a file where its folder should be")
        self.write(("sync_master", "x"))
        self.file.parent.unlink()
        handler = self.logs.start()
        with mock.patch.object(handler, "stream", mock.Mock(write=mock.Mock(side_effect=OSError("disk full")))), \
                mock.patch("sys.stderr") as terminal:
            logging.getLogger("sync_master").info("x")
        terminal.write.assert_not_called()
        self.logs.stop(handler)


class TestRunnable(unittest.TestCase):
    def test_files_that_can_run_by_themselves(self):
        from sync_master.NoServerSyncGUI.runnable import can_run
        for path in ("./run.sh", "a/Setup.EXE", "./.bashrc", "home/.profile", "x/.git/hooks/pre-commit", ".git/config",
                     ".git/hooks/sub/x", ".config/autostart/x", "my.desktop", ".vscode/tasks.json", ".config/fish/a.fish"):
            self.assertTrue(can_run(path), path)
        for path in ("./notes.md", "script.py", "bashrc", ".git/hooks/pre-commit.sample", ".git/HEAD", "hooks/pre-commit",
                     "./sh", "tasks.json", "config", "a.sh/readme.md", "fish/config", ".gitignore", "."):
            self.assertFalse(can_run(path), path)


class TestDrives(unittest.TestCase):
    def test_what_would_be_ejected(self):
        from types import SimpleNamespace as Mount
        from sync_master.NoServerSyncGUI import drives

        def mount(path, eject=True, unmount=True, shadowed=False):
            return Mount(get_root=lambda: mock.Mock(get_path=lambda: path), can_eject=lambda: eject,
                         can_unmount=lambda: unmount, is_shadowed=lambda: shadowed)
        stick, inner, phone = mount("/media/usb"), mount("/media/usb/inner"), mount("/run/phone", eject=False)
        mounts = [stick, inner, phone, mount("/"), mount("/fixed", False, False), mount("/covered", shadowed=True),
                  mount(None)]
        with mock.patch.object(drives, "volume_monitor", lambda: fake_monitor(mounts)):
            for path, expected in (("/media/usb", stick), ("/media/usb/", stick), ("/media/usb/backup", stick),
                                   ("/media/usb/inner/x", inner), ("/media/usb2", None), ("/run/phone/x", phone),
                                   ("/home/me", None), ("/fixed/x", None), ("/covered", None)):
                self.assertIs(drives.mount_of(path), expected, path)

    def mount(self, name, uri, removable=None, shadowed=False, path=""):
        from gi.repository import Gio
        file = Gio.File.new_for_uri(uri)
        root = mock.Mock(get_path=lambda: file.get_path() if path == "" else path,
                         get_uri_scheme=lambda: uri.split(":")[0])
        drive = None if removable is None else mock.Mock(is_removable=lambda: removable)
        return mock.Mock(get_root=lambda: root, get_name=lambda: name, is_shadowed=lambda: shadowed,
                         get_drive=lambda: drive)

    def test_what_is_mounted(self):
        from sync_master.NoServerSyncGUI import drives
        mounts = [self.mount("stick", "file:///media/me/stick", removable=True),
                  self.mount("Backup", "file:///media/me/Backup", removable=False),
                  self.mount("image", "file:///media/me/image"),                        # no drive behind it
                  self.mount("Pixel", "mtp://pixel/", path="/run/gvfs/mtp:host=pixel"),
                  self.mount("iPad", "afc://1234/", path="/run/gvfs/afc:host=1234"),
                  self.mount("hidden", "file:///media/me/hidden", shadowed=True),
                  self.mount("web", "dav://example.org/", path=None),                   # nowhere in the file system
                  self.mount("system", "file:///"),
                  self.mount("stick", "file:///media/me/stick", removable=True)]        # said twice
        with mock.patch.object(drives, "volume_monitor", lambda: fake_monitor(mounts)):
            found = drives.mounted()
        self.assertEqual([(p["name"], p["path"], p["type"]) for p in found], [
            ("Backup", "/media/me/Backup", "DRIVE"), ("image", "/media/me/image", "DRIVE"),
            ("iPad", "/run/gvfs/afc:host=1234", "IPAD"), ("Pixel", "/run/gvfs/mtp:host=pixel", "PHONE"),
            ("stick", "/media/me/stick", "USB")])
        devices = {"usb": {"path": "/media/me/stick/"}, "old": {"path": "/media/me/Back"}, "odd": {}}
        self.assertEqual([p["name"] for p in drives.not_added(found, devices)], ["Backup", "image", "iPad", "Pixel"])

    def test_names_offered_can_be_used(self):
        from noserversync.synclib import device_name_is_valid
        from sync_master.NoServerSyncGUI.drives import free_name
        for name, taken, expected in (("KINGSTON", (), "KINGSTON"), ("usb", ("usb",), "usb 2"),
                                      ("usb", ("usb", "usb 2"), "usb 3"), ("a/b\\c", (), "a b c"),
                                      ("../..", (), "device"), ("", (), "device"), (" . ", ("device",), "device 2"),
                                      ("config.yml", (), "device"), ("set_aside", (), "device"),
                                      ("two\nlines", (), "two lines"), ("Clé d'Añil", (), "Clé d'Añil")):
            self.assertEqual(free_name(name, taken), expected)
        self.assertTrue(device_name_is_valid(free_name("x" * 300, ["x" * 90])))

    def test_changes_that_come_together_are_looked_at_together(self):
        from gi.repository import GLib
        from sync_master.NoServerSyncGUI import drives
        monitor, looks = fake_monitor(), []

        def loop(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                GLib.MainContext.default().iteration(False)
                time.sleep(0.002)
        with mock.patch.object(drives, "LOOK_AFTER", (50, 150)), \
                mock.patch.object(drives, "volume_monitor", lambda: monitor):
            watcher = drives.Watcher(lambda: looks.append(1))
            for signal in ("mount-added", "mount-changed", "mount-removed"):
                monitor.emit(signal, None)
            loop(0.6)
            self.assertEqual(len(looks), 2)             # at once, and later for what takes a moment
            monitor.emit("mount-added", None)
            watcher.stop()
            monitor.emit("mount-added", None)
            loop(0.4)
            self.assertEqual(len(looks), 2)             # nothing for a closed window


class TestBackend(SandboxTestCase):
    def setUp(self):
        super().setUp()
        os.chdir(self.tmp)  # NoServerSync keeps DEVICES/ relative to the working directory

    def test_add_devices(self):
        from sync_master.NoServerSyncGUI import backend

        config = backend.load_config()
        msg, config = backend.add_device(config, "laptop", "/tmp", "COMPUTER", set_as_main=True)
        self.assertEqual(msg, "Device added")
        msg, config = backend.add_device(config, "usb", str(self.usb), "USB")
        self.assertEqual(msg, "Device added")

        rows = {r["name"]: r for r in backend.list_devices(config)}
        self.assertTrue(rows["laptop"]["is_main"])
        self.assertTrue(rows["usb"]["connected"])
        saved = backend.load_config()  # read back from DEVICES/config.yml
        self.assertEqual(sorted(saved["devices"]), ["laptop", "usb"])
        self.assertEqual(saved["sync"]["main_device"], "laptop")

    def test_a_phone_unplugged_without_unmounting_is_offline(self):
        import errno
        from sync_master.NoServerSyncGUI import backend
        config = {"devices": {"phone": {"path": "/run/phone", "type": "PHONE"}}, "sync": {"main_device": None}}
        for code in (errno.ENOTCONN, errno.EIO, errno.EACCES):
            with mock.patch("os.stat", side_effect=OSError(code, os.strerror(code))):
                self.assertEqual([r["badge"] for r in backend.list_devices(config)], ["offline"])

    def test_what_is_known_of_the_devices_is_shown_without_touching_them(self):
        from sync_master.NoServerSyncGUI import backend
        config = {"devices": {n: {"path": f"/{n}", "type": "USB"} for n in "abc"}, "sync": {"main_device": None}}
        with mock.patch.object(backend, "is_connected", side_effect=AssertionError):
            rows = backend.list_devices(config, {"/a": True, "/b": False})
        self.assertEqual([(r["connected"], r["badge"]) for r in rows],
                         [(True, "online"), (False, "offline"), (None, "waiting")])

    def two_devices(self):
        from sync_master.NoServerSyncGUI import backend
        self.computer, self.ipad = self.tmp / "SecondMind", self.usb
        (self.computer / "Files" / "Latex documents").mkdir(parents=True)
        (self.computer / "Bayt").mkdir()
        (self.ipad / "Files" / "Latex documents").mkdir(parents=True)
        (self.ipad / "Bayt").mkdir()
        config = backend.load_config()
        _, config = backend.add_device(config, "computer", str(self.computer), "COMPUTER",
                                       set_as_main=True)
        _, config = backend.add_device(config, "iPad", str(self.ipad), "IPAD")
        return backend, config

    def test_a_folder_only_on_the_other_device_shows_and_can_be_set_up(self):
        backend, config = self.two_devices()
        empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
        for name in ("Bayt", "Files/Latex documents"):      # added before the dialog asked for the main side
            _, config = backend.add_folder(config, "iPad", str(self.ipad / name), "bidirectional", [], empty)
        rows = {r["name"]: r for r in backend.list_folders(config, ["computer", "iPad"], "iPad")}
        self.assertEqual(sorted(rows), ["Bayt", "Latex documents"])
        self.assertEqual(rows["Latex documents"]["missing_on"], "computer")
        self.assertEqual(rows["Latex documents"]["found"], str(self.computer / "Files" / "Latex documents"))
        self.assertIn("found at Files/Latex documents", rows["Latex documents"]["subtitle"])
        _, config = backend.track_folder(config, "computer", rows["Latex documents"]["found"])
        rows = {r["name"]: r for r in backend.list_folders(backend.load_config(), ["computer", "iPad"], "iPad")}
        self.assertNotIn("missing_on", rows["Latex documents"])
        self.assertEqual(rows["Latex documents"]["badge"], "Shared")
        self.assertEqual(rows["Bayt"]["missing_on"], "computer")

    def test_a_linked_folder_as_a_folder_of_its_own(self):
        """assets/XX is a link on the computer, so that its files are there only once, and a real folder on the iPad."""
        from noserversync.synclib import classify_linked_files, sync_files
        from sync_master.NoServerSyncGUI.dialogs import AddFolderDialog
        backend, config = self.two_devices()
        store, there = self.computer / "Library" / "All papers", self.ipad / "Bayt" / "assets" / "XX"
        link = self.computer / "Bayt" / "assets" / "XX"
        for folder in (store, there, link.parent):
            folder.mkdir(parents=True)
        link.symlink_to(store)
        for folder in (store, there):
            (folder / "a.pdf").write_text("same")
        (there / "new.pdf").write_text("from the iPad")
        (self.computer / "Bayt" / "note.md").write_text("note")

        def changes(name):
            checked = classify_linked_files(config, "iPad", name)
            return checked, {key: sorted(files) for key, files in checked.items() if files and key != "unchanged"}

        empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], empty,
                                       main_path=str(self.computer / "Bayt"))
        self.assertEqual(len(changes("Bayt")[0].not_synced), 2)
        config = backend.set_folder_setting(config, "Bayt", "ignored", ["assets/XX"])
        checked, found = changes("Bayt")
        self.assertEqual((checked.not_synced, found), ({}, {("new", "computer"): ["./note.md"]}))

        # the link is chosen on the computer: it has the name of the iPad's folder, which the real one has not
        self.assertEqual(AddFolderDialog._place_problem(str(link), str(self.computer), "computer"), "")
        msg, config = backend.add_folder(config, "iPad", str(there), "bidirectional", [], empty, main_path=str(link))
        self.assertIn(msg, backend.TRACKED)
        for edit, after in ((None, {("new", "iPad"): ["./new.pdf"]}),
                            (there, {("changed", "iPad"): ["./a.pdf"]}), (store, {("changed", "computer"): ["./a.pdf"]})):
            if edit:
                (edit / "a.pdf").write_text(f"edited in {edit}")
            checked, found = changes("XX")
            self.assertEqual(found, after)
            self.assertEqual(sync_files(config, "iPad", "XX", checked, checked).failed, [])
            self.assertEqual((store / "a.pdf").read_text(), (there / "a.pdf").read_text())
        self.assertEqual((store / "new.pdf").read_text(), "from the iPad")
        self.assertTrue(link.is_symlink())                      # still a link, and nothing copied next to it
        self.assertEqual(changes("XX")[1], {})

    def test_a_folder_with_another_name_on_the_device(self):
        from noserversync.synclib import classify_linked_files, sync_files
        backend, config = self.two_devices()
        camera, photos = self.ipad / "DCIM" / "Camera", self.computer / "Pixel photos"
        for path in (camera, photos, self.computer / "Camera", self.computer / "Other", self.ipad / "Second"):
            path.mkdir(parents=True)
        (camera / "1.jpg").write_text("one")

        def add(there, here):
            return backend.add_folder(backend.load_config(), "iPad", str(there), "to_main", [], {"ignored": ["x"]},
                                      main_path=str(here))
        msg, config = add(camera, photos)
        self.assertIn(msg, backend.TRACKED)
        config = backend.load_config()
        self.assertEqual(list(config["tracked_folders"]), ["Pixel photos"])
        self.assertEqual(config["tracked_folders"]["Pixel photos"]["ignored"], ["x"])
        row, = backend.list_folders(config, [], "iPad")
        self.assertEqual((row["name"], row["problems"], row["subtitle"]),
                         ("Pixel photos", [], "Shared between computer and iPad, where it is Camera"))
        checked = classify_linked_files(config, "iPad", "Pixel photos")
        self.assertEqual(sync_files(config, "iPad", "Pixel photos", checked, checked).failed, [])
        self.assertEqual((photos / "1.jpg").read_text(), "one")
        config = backend.load_config()

        for there, here, said in ((camera, photos, "already synced with iPad"),
                                  (camera, self.computer / "Camera", "already in the list, as Pixel photos"),
                                  (self.ipad / "Second", photos, "Another folder with this name")):
            self.assertIn(said, add(there, here)[0])
            self.assertEqual(backend.load_config(), config)                 # nothing changed
        backend.untrack_folder(backend.load_config(), "iPad", "Pixel photos")
        self.assertTrue((camera / "1.jpg").exists() and (photos / "1.jpg").exists())
        self.assertEqual(dict(backend.load_config()["tracked_folders"]), {})

    def test_a_folder_keeps_the_name_it_is_already_tracked_with(self):
        backend, config = self.two_devices()
        (self.computer / "Songs").mkdir()
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], {})  # only there
        self.assertEqual(backend.name_to_track(config, "iPad", str(self.ipad / "Bayt"), str(self.computer / "Songs")),
                         ("Bayt", ""))
        msg, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], {},
                                         main_path=str(self.computer / "Songs"))
        self.assertIn(msg, backend.TRACKED)
        self.assertEqual(list(backend.load_config()["tracked_folders"]), ["Bayt"])
        usb = self.tmp / "stick"
        (usb / "Music").mkdir(parents=True)                                 # another device with the same one
        _, config = backend.add_device(config, "stick", str(usb), "USB")
        msg, config = backend.add_folder(config, "stick", str(usb / "Music"), "bidirectional", [], {},
                                         main_path=str(self.computer / "Songs"))
        self.assertIn(msg, backend.TRACKED)
        self.assertEqual(list(backend.load_config()["tracked_folders"]), ["Bayt"])

    def test_adding_a_folder_again(self):
        backend, config = self.two_devices()
        here, there = str(self.computer / "Bayt"), str(self.ipad / "Bayt")
        backend.add_folder(config, "iPad", there, "bidirectional", [], {})              # half set up, as long ago
        msg, config = backend.add_folder(backend.load_config(), "iPad", there, "to_main", ["md"], {"ignored": ["x"]},
                                         main_path=here)
        self.assertIn(msg, backend.TRACKED)
        settings = backend.load_config()["tracked_folders"]["Bayt"]
        self.assertEqual((settings["devices_direction"]["iPad"], settings["ignored"],
                          settings["devices_append_strategy_to_file_endings"]["iPad"]), ("to_main", ["x"], ["md"]))
        msg, config = backend.add_folder(config, "iPad", there, "bidirectional", [], {"ignored": ["y"]}, main_path=here)
        self.assertIn("already synced with iPad", msg)              # said, and nothing changed
        self.assertNotIn(msg, backend.TRACKED)
        self.assertEqual(backend.load_config()["tracked_folders"]["Bayt"], settings)

    def test_adding_a_folder_tracks_it_on_the_main_device_too(self):
        backend, config = self.two_devices()
        self.assertEqual(backend.find_counterpart(str(self.computer), "Latex documents"),
                         str(self.computer / "Files" / "Latex documents"))
        self.assertIsNone(backend.find_counterpart(str(self.computer), "Nowhere"))
        empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], empty,
                                       main_path=str(self.computer / "Bayt"))
        rows = backend.list_folders(backend.load_config(), ["computer", "iPad"], "iPad")
        self.assertEqual([(r["name"], r["badge"]) for r in rows], [("Bayt", "Shared")])

    def test_removing_a_folder_or_a_device_keeps_the_files(self):
        backend, config = self.two_devices()
        empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], empty,
                                       main_path=str(self.computer / "Bayt"))
        (self.ipad / "Bayt" / "note.md").write_text("keep me")
        config = backend.untrack_folder(config, "iPad", "Bayt")
        saved = backend.load_config()
        self.assertEqual((saved["devices"]["iPad"]["tracked_folders"], saved["devices"]["computer"]["tracked_folders"]),
                         ([], []))                              # no other device used it: the main forgets it too
        self.assertNotIn("Bayt", saved["tracked_folders"])
        self.assertEqual((self.ipad / "Bayt" / "note.md").read_text(), "keep me")
        config = backend.remove_device(saved, "iPad")
        saved = backend.load_config()
        self.assertEqual(sorted(saved["devices"]), ["computer"])
        self.assertTrue((self.ipad / "Bayt" / "note.md").exists())
        self.assertFalse((self.tmp / "DEVICES" / "iPad").exists())

    def test_a_stale_copy_is_flagged_and_relocating_fixes_it(self):
        backend, config = self.two_devices()
        empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Files" / "Latex documents"), "bidirectional",
                                       [], empty, main_path=str(self.computer / "Files" / "Latex documents"))
        config["tracked_folders"]["Latex documents"]["devices_sync"] = {"iPad": 1234.0}
        backend.save_config_debug(config)
        # what a sync made when the link was missing: a plain folder in its place, holding a copy
        link = self.tmp / "DEVICES" / "computer" / "Latex documents"
        link.unlink()
        link.mkdir()
        (link / "old.tex").write_text("stale")

        rows = {r["name"]: r for r in backend.list_folders(backend.load_config(), ["computer", "iPad"], "iPad")}
        self.assertEqual(rows["Latex documents"]["problems"],
                         ["on computer it is a separate copy, not linked to the real folder"])
        self.assertIn("Can't compare", rows["Latex documents"]["subtitle"])
        self.assertEqual(rows["Latex documents"]["relink_on"], ["computer"])
        backend.folder_link("iPad", "Latex documents").unlink()      # broken on both: a button for each
        rows = {r["name"]: r for r in backend.list_folders(backend.load_config(), ["computer", "iPad"], "iPad")}
        self.assertEqual(rows["Latex documents"]["relink_on"], ["computer", "iPad"])
        self.ipad.rename(self.tmp / "unplugged")                        # but not for an unplugged device
        rows = {r["name"]: r for r in backend.list_folders(backend.load_config(), ["computer", "iPad"], "iPad")}
        self.assertEqual(rows["Latex documents"]["relink_on"], ["computer"])
        (self.tmp / "unplugged").rename(self.ipad)
        backend.relocate_folder(backend.load_config(), "iPad", "Latex documents",
                                str(self.ipad / "Files" / "Latex documents"))

        with self.assertRaises(ValueError):                    # not on the computer
            backend.relocate_folder(backend.load_config(), "computer", "Latex documents", str(self.ipad / "Bayt"))
        message, config = backend.relocate_folder(backend.load_config(), "computer", "Latex documents",
                                                  str(self.computer / "Files" / "Latex documents"))
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.readlink(link), str(self.computer / "Files" / "Latex documents"))
        aside = list((self.tmp / "DEVICES" / "set_aside" / "computer").iterdir())
        self.assertEqual([(p / "old.tex").read_text() for p in aside], ["stale"])   # moved, not deleted
        self.assertIn(str(aside[0]), message)
        saved = backend.load_config()
        self.assertEqual(saved["tracked_folders"]["Latex documents"]["devices_sync"], {"iPad": 1234.0})
        rows = {r["name"]: r for r in backend.list_folders(saved, ["computer", "iPad"], "iPad")}
        self.assertEqual(rows["Latex documents"]["problems"], [])

    def test_ignored_endings_and_paths(self):
        import sync_master.NoServerSyncGUI  # noqa: F401  (as in the app)
        from noserversync.synclib import check_eligibility_of_file as is_synced
        folder = {"ignored_file_endings": [".gz", "aux", ".synctex.gz"], "ignored": ["logseq/bak", ".git"],
                  "not_ignored": ["logseq/bak/keep.md"], "only_file_endings": []}
        synced = lambda path: is_synced(folder, path, path.rsplit("/", 1)[-1])
        self.assertFalse(synced("./notes.tar.gz"))                 # ".gz" written with its dot
        self.assertFalse(synced("paper/main.synctex.gz"))
        self.assertFalse(synced("paper/main.AUX"))
        self.assertTrue(synced("paper/auxiliary notes.md"))       # "aux" is an ending, not any "aux" in a path
        self.assertFalse(synced("logseq/bak/pages/a.md"))
        self.assertTrue(synced("logseq/bak/keep.md"))              # always synced wins
        self.assertFalse(synced(".git/HEAD"))
        self.assertTrue(synced("./.gitignore"))                    # whole names only
        self.assertTrue(synced("pages/A land so strange.md"))
        only = dict(folder, only_file_endings=[".pdf"])
        self.assertTrue(is_synced(only, "logseq/bak/x.pdf", "x.pdf"))
        self.assertFalse(is_synced(only, "x.md", "x.md"))

    def test_folder_settings_are_saved_and_used_when_comparing(self):
        from noserversync.synclib import classify_linked_files
        backend, config = self.two_devices()
        empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], empty,
                                       main_path=str(self.computer / "Bayt"))
        for name in ("a.md", "b.tar.gz", "old/c.md"):
            (self.ipad / "Bayt" / name).parent.mkdir(exist_ok=True)
            (self.ipad / "Bayt" / name).write_text("x")
        config = backend.set_folder_setting(config, "Bayt", "ignored_file_endings", [".gz", "gz", " .gz "])
        config = backend.set_folder_setting(config, "Bayt", "ignored", ["old/"])
        saved = backend.load_config()
        self.assertEqual(backend.folder_settings(saved, "Bayt")["ignored_file_endings"], [".gz"])
        classified = classify_linked_files(saved, "iPad", "Bayt", progress_callback=lambda *a: None)
        self.assertEqual(sorted(p for files in classified.values() for p in files), ["./a.md"])

    def test_a_skipped_change_is_shown_again(self):
        from noserversync.synclib import CHANGED, UNCHANGED, classify_linked_files, do_sync, sync_files
        from sync_master.NoServerSyncGUI.sync_window import DO, SKIP, plan
        backend, config = self.two_devices()
        empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], empty,
                                       main_path=str(self.computer / "Bayt"))
        for name in ("a.md", "b.md"):
            (self.computer / "Bayt" / name).write_text(name)
        config = do_sync(config, "iPad", "Bayt", classify_linked_files(config, "iPad", "Bayt"), "computer")
        import time
        time.sleep(0.02)
        for name in ("a.md", "b.md"):
            (self.ipad / "Bayt" / name).write_text(name + " edited")
        classified = classify_linked_files(config, "iPad", "Bayt")
        decisions = {((CHANGED, "iPad"), "./a.md"): SKIP, ((CHANGED, "iPad"), "./b.md"): DO}
        todo = plan(classified, decisions, "computer", "iPad")
        sync_files(config, "iPad", "Bayt", todo, classified)            # as the sync window does
        again = classify_linked_files(config, "iPad", "Bayt")
        self.assertEqual({k: sorted(v) for k, v in again.items() if v and k != UNCHANGED},
                         {(CHANGED, "iPad"): ["./a.md"]})

    def test_badges_say_what_happens_and_which_way(self):
        from noserversync.synclib import DELETE
        from sync_master.NoServerSyncGUI.sync_window import DO, RESTORE, SKIP, categories, ends
        by_key = {c.key: c for c in categories("computer", "iPad")}
        deleted = by_key[(DELETE, "iPad")]
        self.assertEqual(deleted.badge(DO)[:2], ("Delete", "delete"))
        self.assertEqual(ends(deleted.badge(DO)[2], "computer", "iPad"), ("iPad", "computer"))
        self.assertEqual(deleted.badge(RESTORE)[:2], ("Restore", "add"))
        self.assertEqual(ends(deleted.badge(RESTORE)[2], "computer", "iPad"), ("computer", "iPad"))
        self.assertEqual(deleted.badge(SKIP), ("Skip", "skip", ""))
        self.assertEqual(deleted.badge(None), ("Undecided", "undecided", ""))

    def test_the_sync_plan_follows_the_decisions(self):
        from noserversync.synclib import CHANGED, CONFLICT, DELETE, NEW
        from sync_master.NoServerSyncGUI.sync_window import DO, RESTORE, SKIP, USE_DEVICE, plan
        decisions = {((NEW, "pc"), "./a"): DO, ((NEW, "ipad"), "./b"): SKIP,
                     ((DELETE, "ipad"), "./c"): RESTORE, ((DELETE, "pc"), "./d"): DO,
                     (CONFLICT, "./e"): USE_DEVICE, (CONFLICT, "./f"): DO}
        self.assertEqual(plan({}, decisions, "pc", "ipad"),
                         {(NEW, "pc"): {"./a", "./c"}, (DELETE, "pc"): {"./d"},
                          (CHANGED, "ipad"): {"./e"}, CONFLICT: {"./f"}})

    def test_existing_name_and_missing_path_are_refused(self):
        from sync_master.NoServerSyncGUI import backend

        config = backend.load_config()
        _, config = backend.add_device(config, "usb", str(self.usb), "USB")
        msg, _ = backend.add_device(config, "usb", str(self.usb), "USB")
        self.assertEqual(msg, "Device exists")
        msg, _ = backend.add_device(config, "other", str(self.tmp / "missing"), "USB")
        self.assertEqual(msg, "Device not connected")


class TestRefusals(TestBackend):
    """What must change nothing."""

    def test_a_device_named_as_a_path_and_its_removal(self):
        backend, config = self.two_devices()
        thesis = self.computer / "thesis.txt"
        thesis.write_text("x")
        msg, config = backend.add_device(config, str(self.computer), str(self.computer), "USB", set_as_main=True)
        self.assertEqual((msg, config["sync"]["main_device"]), ("Device name not valid", "computer"))
        config["devices"][str(self.computer)] = {"path": str(self.computer), "type": "USB", "tracked_folders": []}
        backend.save_config_debug(config)                                   # as an earlier version left it
        config = backend.remove_device(backend.load_config(), str(self.computer))
        self.assertTrue(thesis.exists())
        self.assertEqual(sorted(backend.load_config()["devices"]), ["computer", "iPad"])

    def test_a_second_folder_with_the_same_name(self):
        backend, config = self.two_devices()
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], {},
                                       main_path=str(self.computer / "Bayt"))
        for root in (self.ipad, self.computer):
            (root / "Files" / "Bayt").mkdir()
        msg, config = backend.add_folder(config, "iPad", str(self.ipad / "Files" / "Bayt"), "bidirectional", [], {},
                                         main_path=str(self.computer / "Bayt"))
        self.assertEqual(msg, "Another folder with this name is already tracked (on iPad)")
        msg, config = backend.add_folder(config, "iPad", str(self.ipad / "Files" / "Bayt"), "bidirectional", [], {},
                                         main_path=str(self.computer / "Files" / "Bayt"))
        self.assertNotIn(msg, backend.TRACKED)
        self.assertEqual(backend.folder_location("iPad", "Bayt")["path"], str(self.ipad / "Bayt"))

    def test_a_folder_refused_on_the_device_is_not_left_on_the_main_one(self):
        backend, config = self.two_devices()
        msg, config = backend.add_folder(config, "iPad", str(self.ipad / "missing" / "Bayt"), "bidirectional", [], {},
                                         main_path=str(self.computer / "Bayt"))
        self.assertIn("not reachable", msg)
        saved = backend.load_config()
        self.assertEqual((saved["devices"]["computer"]["tracked_folders"], dict(saved["tracked_folders"])), ([], {}))

    def test_another_location_starts_over(self):
        from noserversync.synclib import NEW, classify_linked_files, do_sync
        backend, config = self.two_devices()
        _, config = backend.add_folder(config, "iPad", str(self.ipad / "Bayt"), "bidirectional", [], {},
                                       main_path=str(self.computer / "Bayt"))
        (self.computer / "Bayt" / "a.md").write_text("a")
        do_sync(config, "iPad", "Bayt", classify_linked_files(config, "iPad", "Bayt"), "computer")
        (self.ipad / "Empty").mkdir()
        _, config = backend.relocate_folder(config, "iPad", "Bayt", str(self.ipad / "Empty"))
        found = {k: v for k, v in classify_linked_files(config, "iPad", "Bayt").items() if v}
        self.assertEqual(found, {(NEW, "computer"): {"./a.md"}})             # not "deleted on iPad"


for _name in [n for n in dir(TestBackend) if n.startswith("test_")]:
    setattr(TestRefusals, _name, None)      # its helpers are used there, not its tests again


@unittest.skipUnless(GUI, "gui tier: run with `python3 run_tests.py`")
class TestTexts(unittest.TestCase):
    """Reading, comparing and writing back the two versions of a text."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "a"

    def read(self, content):
        from sync_master.NoServerSyncGUI import texts
        self.path.write_bytes(content)
        return texts.read_version(self.path)

    def test_what_is_not_touched_keeps_its_bytes(self):
        from sync_master.NoServerSyncGUI import texts
        for content in (b"", b"a", b"a\n", b"a\r\nb\r\n", b"a\r\nb", b"a\r\nb\n", b"a\rb\n", "é\u2028ñ\n".encode(),
                        "\ufeffé\n".encode(), "é\r\n".encode("utf-16"), "né".encode("latin-1"), b"\x81\x93\n", b"\n\n"):
            with self.subTest(content=content):
                version = self.read(content)
                self.assertTrue(not version.text or version.text.endswith("\n"))
                self.assertEqual(texts.write_like(version.text, version), content)

    def test_what_an_encoding_does_not_have_is_written_in_utf_8(self):
        from sync_master.NoServerSyncGUI import texts
        version = self.read("né\n".encode("latin-1"))
        self.assertEqual(texts.write_like("né\n", version), "né\n".encode("latin-1"))
        self.assertEqual(texts.write_like("né نص\n", version), "né نص\n".encode())

    def test_what_is_not_text_is_refused(self):
        from sync_master.NoServerSyncGUI import texts
        for content in (b"a\0b", b"\xff\xfea", b"x" * (texts.MAX_BYTES + 1)):
            with self.subTest(content=content[:5]), self.assertRaises(texts.NotText):
                self.read(content)
        os.mkfifo(self.path.with_name("pipe"))              # reading it would wait for ever
        with self.assertRaises(texts.NotText):
            texts.read_version(self.path.with_name("pipe"))
        for content, likely in ((b"title: x\n", True), ("né".encode("latin-1"), True), (b"\x89PNG\r\n\x1a\n", False),
                                (b"", False)):
            self.path.write_bytes(content)
            self.assertEqual(texts.looks_like_text(self.path), likely)

    def test_the_blocks_make_both_versions_again(self):
        import random
        from sync_master.NoServerSyncGUI import texts
        self.assertEqual(texts.blocks("a\nb\nc\n", "a\nB\nc\nd\n"),
                         [(True, "a\n", "a\n"), (False, "b\n", "B\n"), (True, "c\n", "c\n"), (False, "", "d\n")])
        self.assertEqual(texts.blocks("", ""), [])
        self.assertEqual(texts.blocks("a\na\n", "a\n"), [(True, "a\n", "a\n"), (False, "a\n", "")])
        for seed in range(200):
            rng = random.Random(seed)
            a, b = ("".join(rng.choice("abc\u2028") + "\n" for _ in range(rng.randrange(12))) for _ in "ab")
            found = texts.blocks(a, b)
            self.assertEqual(("".join(x for _, x, _ in found), "".join(x for *_, x in found)), (a, b))
            self.assertTrue(all((x == y) == same for same, x, y in found))
            self.assertFalse(any(not one[0] and not two[0] for one, two in itertools.pairwise(found)))

    def test_which_files_are_text(self):
        from sync_master.NoServerSyncGUI import texts
        marks = ["*.zim", "sub/Makefile", "caf\u00e9.x"]
        for path, expected in (("./a.md", True), ("./a.MD", True), ("./md", False), ("./a.ZIM", True), ("azim", False),
                               ("sub/Makefile", True), ("./Makefile", False), ("./cafe\u0301.x", True)):
            self.assertEqual(texts.is_text(path, marks), expected, path)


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
                try:
                    super().do_activate()
                except Exception as e:      # without a window the app would wait for the timeout
                    errors.append(e)
                    state["app"] = self
                    self.quit()
                    return
                if "app" in state:          # activated again, by itself or a second launch
                    return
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

        class RecordingAddDevice(main_window.DeviceDialog):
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
                mock.patch.object(main_window, "DeviceDialog", RecordingAddDevice), \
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


    def test_add_folder_dialog_finds_the_main_devices_folder(self):
        (self.tmp / "main" / "Notes" / "Bayt").mkdir(parents=True)
        (self.usb / "Bayt").mkdir()

        def steps(window, app):
            yield from self.add_device(window, "computer", str(self.tmp / "main"), True, use_chooser=False)
            yield from self.add_device(window, "iPad", str(self.usb), False, use_chooser=False)
            window._selected_device = "iPad"
            window.on_add_folder()
            dialog = self.opened[-1]
            dialog.path_entry.set_text(str(self.usb / "Bayt"))
            self.assertEqual(dialog.main_entry.get_text(), str(self.tmp / "main" / "Notes" / "Bayt"))
            self.assertTrue(dialog.get_response_enabled("ok"))
            dialog.main_entry.set_text(str(self.tmp / "main" / "Notes"))    # another name: accepted, and said
            self.assertTrue(dialog.get_response_enabled("ok") and dialog.listed_as.get_visible())
            dialog.main_entry.set_text(str(self.tmp / "main" / "Notes" / "Bayt"))
            dialog.response("ok")
            yield 300
            names = [r.row_data["name"] for r in self.rows(window.folders_list)]
            self.assertEqual(names, ["Bayt"])
            self.assertNotIn("missing_on", self.rows(window.folders_list)[0].row_data)

        config = self.run_app(steps)
        self.assertEqual(config["devices"]["computer"]["tracked_folders"], ["Bayt"])

    def test_a_link_on_the_computer_that_leads_outside_its_path(self):
        """~/Documents/Mind/Songs is a link to ~/Music/Songs, and the phone has Music/Songs."""
        from noserversync.synclib import classify_linked_files, sync_files
        from sync_master.NoServerSyncGUI.dialogs import AddFolderDialog
        mind, songs, phone = self.tmp / "Documents" / "Mind", self.tmp / "Music" / "Songs", self.usb / "Music" / "Songs"
        for folder in (mind, songs, phone):
            folder.mkdir(parents=True)
        (mind / "Songs").symlink_to(songs)
        (songs / "here.mp3").write_text("here")
        (phone / "there.mp3").write_text("there")

        def steps(window, app):
            yield from self.add_device(window, "computer", str(mind), True, use_chooser=False)
            yield from self.add_device(window, "phone", str(self.usb), False, use_chooser=False)
            window._selected_device = "phone"
            window.on_add_folder()
            dialog = self.opened[-1]
            dialog.path_entry.set_text("mtp://Pixel/Internal shared storage/Music/Songs")
            self.assertIn("Use the folder button", dialog.problem.get_text())
            self.assertFalse(dialog.get_response_enabled("ok"))
            dialog.path_entry.set_text(str(phone))
            dialog.main_entry.set_text(str(songs))              # outside the computer's path, and not by a link in it
            self.assertIn("must be inside", dialog.problem.get_text())
            dialog.main_entry.set_text(str(mind / "Songs"))
            self.assertEqual(dialog.problem.get_text(), "")
            self.assertTrue(dialog.get_response_enabled("ok"))
            dialog.response("ok")
            yield 300
            [row] = self.rows(window.folders_list)
            self.assertNotIn("missing_on", row.row_data)
            config = window.get_config()
            checked = classify_linked_files(config, "phone", "Songs")
            self.assertEqual(sync_files(config, "phone", "Songs", checked, checked).failed, [])
        self.run_app(steps)
        for folder in (songs, phone):
            self.assertEqual({p.name for p in folder.glob("*.mp3")}, {"here.mp3", "there.mp3"})
        self.assertTrue((mind / "Songs").is_symlink())
        problem = AddFolderDialog._place_problem
        for kind in ("USB", "PHONE", "IPAD", "DRIVE", None):    # there a link could lead to the computer's own files
            self.assertIn("must be inside", problem(str(mind / "Songs"), str(mind), "stick", kind))
        for name, place in (("up", self.tmp), ("self", mind)):  # it would have itself inside
            (mind / name).symlink_to(place)
            self.assertIn("not the whole", problem(str(mind / name), str(mind), "computer", "COMPUTER"))
        self.assertIn("must be inside", problem(str(mind / ".." / ".." / "Music"), str(mind), "computer", "COMPUTER"))

    def test_a_half_set_up_folder_is_fixed_from_the_list(self):
        from sync_master.NoServerSyncGUI import backend
        (self.tmp / "main" / "Files" / "Latex documents").mkdir(parents=True)
        (self.usb / "Latex documents").mkdir()

        def steps(window, app):
            yield from self.add_device(window, "computer", str(self.tmp / "main"), True, use_chooser=False)
            yield from self.add_device(window, "iPad", str(self.usb), False, use_chooser=False)
            empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
            backend.add_folder(window.get_config(), "iPad", str(self.usb / "Latex documents"), "bidirectional",
                               [], empty)                         # as the old dialog did: the iPad side only
            window._selected_device = "iPad"
            window.refresh_folders()
            row = self.rows(window.folders_list)[0].row_data
            self.assertEqual(row["missing_on"], "computer")
            row["fix_button"].emit("clicked")
            yield 300
            row = self.rows(window.folders_list)[0].row_data
            self.assertEqual(row["badge"], "Shared")

        self.run_app(steps)

    def test_a_stale_copy_is_shown_and_fixed_from_the_list(self):
        from sync_master.NoServerSyncGUI import backend
        real = self.tmp / "main" / "Files" / "Latex documents"
        real.mkdir(parents=True)
        (self.usb / "Latex documents").mkdir()

        def steps(window, app):
            yield from self.add_device(window, "computer", str(self.tmp / "main"), True, use_chooser=False)
            yield from self.add_device(window, "iPad", str(self.usb), False, use_chooser=False)
            empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
            backend.add_folder(window.get_config(), "iPad", str(self.usb / "Latex documents"), "bidirectional",
                               [], empty, main_path=str(real))
            link = backend.folder_link("computer", "Latex documents")
            link.unlink()
            link.mkdir()                                          # a plain copy where the link should be
            window._selected_device = "iPad"
            window.refresh_folders()
            row = self.rows(window.folders_list)[0].row_data
            self.assertTrue(row["problems"])
            self.assertEqual(list(row["relink_buttons"]), ["computer"])    # the iPad's link is fine
            self.assertEqual(row["relink_buttons"]["computer"].get_label(), "Link on computer…")
            with mock.patch("sync_master.NoServerSyncGUI.main_window.choose_folder",
                            lambda parent, use, **kw: use(str(real))):
                window.on_change_location("Latex documents", "computer", None)
            yield 300
            row = self.rows(window.folders_list)[0].row_data
            self.assertEqual(row["problems"], [])
            self.assertEqual(row["location_button"].get_icon_name(), "folder-open-symbolic")
            self.assertTrue(link.is_symlink())

        self.run_app(steps)

    def test_folder_settings_dialog_adds_and_removes(self):
        from gi.repository import Gdk, Gtk
        from sync_master.NoServerSyncGUI import backend
        (self.tmp / "main" / "Bayt" / "logseq" / "bak").mkdir(parents=True)
        (self.usb / "Bayt").mkdir()

        def steps(window, app):
            yield from self.add_device(window, "computer", str(self.tmp / "main"), True, use_chooser=False)
            yield from self.add_device(window, "iPad", str(self.usb), False, use_chooser=False)
            empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
            backend.add_folder(window.get_config(), "iPad", str(self.usb / "Bayt"), "bidirectional", [], empty,
                               main_path=str(self.tmp / "main" / "Bayt"))
            window._selected_device = "iPad"
            window.refresh_folders()
            row = self.rows(window.folders_list)[0].row_data
            self.assertEqual(row["remove_button"].get_icon_name(), "sync-unlink-symbolic")
            self.assertTrue(Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).has_icon("sync-unlink-symbolic"))
            row["settings_button"].emit("clicked")
            yield 300
            dialog = window.folder_settings_dialog
            endings = dialog.lists["ignored_file_endings"]
            endings.entry.set_text(".gz .aux, GZ")
            endings.entry.emit("activate")
            self.assertEqual((endings.values, endings.entry.get_text()), ([".gz", ".aux"], ""))     # GZ: there already
            self.assertEqual(dialog.direction.direction, "bidirectional")
            dialog.direction.buttons["to_main"].set_active(True)
            self.assertEqual(backend.folder_direction(backend.load_config(), "iPad", "Bayt"), "to_main")
            self.assertEqual(backend.folder_direction(backend.load_config(), "computer", "Bayt"), "bidirectional")
            dialog.use_chosen("ignored", str(self.tmp / "main" / "Bayt" / "logseq" / "bak"))
            dialog.use_chosen("ignored", str(self.usb))                  # outside the folder: refused
            yield 300
            settings = backend.folder_settings(backend.load_config(), "Bayt")
            self.assertEqual((settings["ignored_file_endings"], settings["ignored"]), ([".gz", ".aux"], ["logseq/bak"]))
            endings.remove_buttons[".gz"].emit("clicked")
            yield 100
            self.assertEqual(backend.folder_settings(backend.load_config(), "Bayt")["ignored_file_endings"], [".aux"])
            self.assertEqual((endings.values, list(endings.remove_buttons)), ([".aux"], [".aux"]))
            dialog.close()

        self.run_app(steps)

    def test_everything_written_in_the_add_folder_window_is_used(self):
        import sync_master.NoServerSyncGUI.dialogs as dialogs
        from sync_master.NoServerSyncGUI import backend
        here, there = self.tmp / "main" / "Photos", self.usb / "Photos"
        here.mkdir(parents=True)
        there.mkdir()

        def steps(window, app):
            yield from self.add_device(window, "computer", str(here.parent), True, use_chooser=False)
            yield from self.add_device(window, "phone", str(self.usb), False, use_chooser=False)
            window._selected_device = "phone"
            for close in (lambda d: d.response("cancel"), lambda d: d.close()):         # nothing is added
                window.on_add_folder()
                yield 100
                close(self.opened[-1])
                yield 100
                self.assertFalse(self.opened[-1].get_visible())
            window.on_add_folder()
            dialog = self.opened[-1]
            dialog.path_entry.set_text(str(there))
            yield 100
            # the paths can be copied and opened
            shown = []
            with mock.patch.object(dialogs, "open_path", lambda parent, path, folder: shown.append(path)):
                dialog.place.show_button.emit("clicked")
                dialog.main_place.show_button.emit("clicked")
                dialog.main_entry.set_text("/not/there")
                dialog.main_place.show_button.emit("clicked")
            self.assertEqual(shown, [str(there), str(here)])
            dialog.main_entry.set_text("")
            self.assertFalse(dialog.main_place.copy_button.get_sensitive())
            dialog.main_entry.set_text(str(here))
            dialog.main_place.copy_button.emit("clicked")
            copied = []
            dialog.get_clipboard().read_text_async(None, lambda board, result: copied.append(
                board.read_text_finish(result)))
            yield from self.until(lambda: copied)
            self.assertEqual(copied, [str(here)])
            # one direction at a time, both ways at first
            ways = dialog.direction
            self.assertEqual(ways.direction, "bidirectional")
            for way in ("from_main", "to_main"):
                ways.buttons[way].set_active(True)
                self.assertEqual([key for key, b in ways.buttons.items() if b.get_active()], [way])
            before = dialog.get_height()
            dialog.options.set_expanded(True)
            yield from self.until(lambda: dialog.get_height() > before)     # room for the lists
            # badges
            paths, endings = dialog.lists["ignored"], dialog.lists["ignored_file_endings"]
            for text in ("my folder", "it's, here", " ", "my folder", "gone"):
                paths.entry.set_text(text)
                paths.entry.emit("activate")
            paths.remove_buttons["gone"].emit("clicked")
            self.assertEqual(paths.values, ["my folder", "it's, here"])
            endings.entry.set_text(".tmp, .bak  .old")          # and Enter forgotten
            dialog.lists["append"].entry.set_text("md")
            self.assertTrue(dialog.get_response_enabled("ok"))
            dialog.response("ok")
            yield 300
            self.assertEqual(len(self.rows(window.folders_list)), 1)

        self.run_app(steps)
        settings = backend.load_config()["tracked_folders"]["Photos"]
        self.assertEqual({key: sorted(settings[key]) for key in ("ignored", "ignored_file_endings", "only_file_endings",
                                                                 "not_ignored")},
                         {"ignored": ["it's, here", "my folder"], "ignored_file_endings": [".bak", ".old", ".tmp"],
                          "only_file_endings": [], "not_ignored": []})
        self.assertEqual(settings["devices_direction"]["phone"], "to_main")
        self.assertEqual(settings["devices_append_strategy_to_file_endings"]["phone"], ["md"])

    def test_folders_open_in_the_file_manager(self):
        """Also a phone's, which is an mtp:// address: no app is registered for it, and the App Center came up."""
        from gi.repository import GLib
        import sync_master.NoServerSyncGUI.settings_window as settings_window

        def steps(window, app):
            manager, launcher = mock.Mock(), mock.Mock()
            with mock.patch.object(settings_window.Gio.AppInfo, "get_default_for_type", return_value=manager) as asked, \
                    mock.patch.object(settings_window.Gtk.FileLauncher, "new", return_value=launcher):
                settings_window.open_path(window, self.usb, folder=True)
                asked.assert_called_once_with("inode/directory", True)
                [[file], _] = manager.launch.call_args.args
                self.assertEqual(file.get_path(), str(self.usb))
                launcher.launch.assert_not_called()
                settings_window.open_path(window, self.usb / "a.txt")               # files: in their own app
                settings_window.open_path(window, self.usb / "a.txt", containing=True)
                self.assertEqual((manager.launch.call_count, launcher.launch.call_count,
                                  launcher.open_containing_folder.call_count), (1, 1, 1))
                manager.launch.side_effect = GLib.Error("no")                       # then as before
                settings_window.open_path(window, self.usb, folder=True)
                asked.return_value = None
                settings_window.open_path(window, self.usb, folder=True)
                self.assertEqual(launcher.launch.call_count, 3)
            yield 100
        self.run_app(steps)

    def test_settings_changed_during_a_check(self):
        import threading
        from sync_master.NoServerSyncGUI import backend, main_window
        here, there = self.tmp / "main" / "Notes", self.usb / "Notes"
        here.mkdir(parents=True)
        there.mkdir()
        (here / "a.jpg").write_text("x")
        go, classify = threading.Event(), main_window.classify_linked_files
        self.addCleanup(go.set)

        def slow(*args, **kwargs):
            found = classify(*args, **kwargs)
            go.wait(20)
            return found

        def steps(window, app):
            yield from self.add_device(window, "computer", str(here.parent), True, use_chooser=False)
            yield from self.add_device(window, "phone", str(self.usb), False, use_chooser=False)
            backend.add_folder(window.get_config(), "phone", str(there), "bidirectional", [], {}, main_path=str(here))
            window._selected_device = "phone"
            window.refresh_all()
            yield 100
            with mock.patch.object(main_window, "classify_linked_files", slow):
                window.run_check_diff()
                yield from self.until(lambda: window._checking_folders)
                window.on_folder_settings("Notes")
                yield 200
                window.folder_settings_dialog.direction.buttons["to_main"].set_active(True)
                go.set()
                yield from self.until(lambda: not window._checking_folders)
            window.folder_settings_dialog.close()
            self.assertEqual(window._folder_sync_cache, {})         # it was found for the earlier direction
            window.run_check_diff()
            yield from self.until(lambda: window._folder_sync_cache)
            self.assertFalse(window._folder_sync_cache["Notes"]["has_changes"])
        self.run_app(steps)

    def test_accept_all_in_a_folder_that_goes_one_way(self):
        from noserversync.synclib import CHANGED, CONFLICT, Classification
        from sync_master.NoServerSyncGUI.sync_window import SyncWindow

        def steps(window, app):
            for direction, decided in (("to_main", None), ("from_main", None), ("bidirectional", "do")):
                config = {"devices": {}, "tracked_folders": {"Notes": {"devices_direction": {"phone": direction}}}}
                found = Classification(set, {CONFLICT: {"./both.md"}, (CHANGED, "phone"): {"./a.md"}})
                sync = SyncWindow(window, config, "phone", "Notes", found, "computer")
                sync.accept_undecided()
                self.assertEqual(sync.decisions, {(CONFLICT, "./both.md"): decided, ((CHANGED, "phone"), "./a.md"): "do"})
                sync.destroy()
            yield 100
        self.run_app(steps)

    def test_about(self):
        def steps(window, app):
            look = Gtk.Settings.get_default().props.gtk_theme_name
            app.activate_action("about", None)
            yield 300
            self.assertTrue(app.about_dialog.get_mapped())
            self.assertEqual(app.about_dialog.get_version(), entry_version())
            app.about_dialog.close()
            yield 300
            self.assertTrue(window.get_mapped())
            self.assertEqual(Gtk.Settings.get_default().props.gtk_theme_name, look)     # as another About changed it
        from gi.repository import Gtk
        from sync_master.NoServerSyncGUI.updates import app_version as entry_version
        self.run_app(steps)

    def test_accents_written_in_another_way_on_the_device(self):
        import sync_master.NoServerSyncGUI.sync_window as sync_window
        from noserversync.synclib import classify_linked_files
        from sync_master.NoServerSyncGUI import backend
        pc, ipad = self.tmp / "main" / "Notes", self.usb / "Notes"
        here, there = "Cl\u00e9.md", "Cle\u0301.md"          # one character, or an "e" and an accent
        for root, name in ((pc, here), (ipad, there)):
            root.mkdir(parents=True)
            (root / name).write_text("the same\n")

        def steps(window, app):
            yield from self.add_device(window, "pc", str(pc.parent), True, use_chooser=False)
            yield from self.add_device(window, "ipad", str(ipad.parent), False, use_chooser=False)
            empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
            backend.add_folder(window.get_config(), "ipad", str(ipad), "bidirectional", [], empty, main_path=str(pc))
            config = window.get_config()
            checked = classify_linked_files(config, "ipad", "Notes")
            self.assertEqual({key for key, files in checked.items() if files}, {"unchanged"})
            self.assertEqual(checked.refused, {})
            (ipad / there).write_text("changed on the iPad\n")
            sync = sync_window.SyncWindow(window, config, "ipad", "Notes", classify_linked_files(config, "ipad", "Notes"),
                                          "pc", on_synced_callback=lambda folder, problem: None)
            sync.present()
            yield 300
            self.assertEqual([r.name for r in sync.roots], ["Changed on ipad"])
            position = [i for i in range(sync.tree.get_n_items()) if sync.tree.get_item(i).get_item().is_file][0]
            sync.selection.select_item(position, True)
            yield from self.until(lambda: "ipad:" in sync.detail_info.get_text())
            self.assertNotIn("not there", sync.detail_info.get_text())
            self.assertIn("changed on the iPad", sync.diff_view.get_buffer().get_property("text"))
            shown = []
            with mock.patch.object(sync_window, "open_path", lambda parent, path, containing=False, folder=False:
                                   shown.append((str(path), containing))):
                sync.show_in_folder("ipad")
                yield from self.until(lambda: shown)
            self.assertEqual(shown, [(str(ipad / there), True)])
            sync.close()
        self.run_app(steps)

    def test_sync_window_tree_selection_and_sync(self):
        import time as clock
        from noserversync.synclib import classify_linked_files, CONFLICT, NEW
        from sync_master.NoServerSyncGUI import backend
        from sync_master.NoServerSyncGUI.sync_window import SyncWindow
        pc, ipad = self.tmp / "main", self.usb
        for root in (pc, ipad):
            (root / "Notes").mkdir(parents=True)
            (root / "Notes" / "same.md").write_text("line\n")
        done = []

        def steps(window, app):
            yield from self.add_device(window, "pc", str(pc), True, use_chooser=False)
            yield from self.add_device(window, "ipad", str(ipad), False, use_chooser=False)
            empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
            backend.add_folder(window.get_config(), "ipad", str(ipad / "Notes"), "bidirectional", [], empty,
                               main_path=str(pc / "Notes"))
            config = window.get_config()
            classify = lambda: classify_linked_files(config, "ipad", "Notes")
            from noserversync.synclib import do_sync
            config = do_sync(config, "ipad", "Notes", classify(), "pc")
            clock.sleep(0.05)
            # same name, different folders; a conflict; a deletion
            for sub in ("2024", "2025"):
                (pc / "Notes" / sub).mkdir()
                (pc / "Notes" / sub / "report.pdf").write_text(sub)
            (pc / "Notes" / "same.md").write_text("line\nfrom the computer\n")
            (ipad / "Notes" / "same.md").write_text("line\nfrom the iPad\n")
            sync = SyncWindow(window, config, "ipad", "Notes", classify(), "pc",
                              on_synced_callback=lambda folder, problem: done.append(folder))
            sync.present()
            yield 300
            names = [r.name for r in sync.roots]
            self.assertEqual(names, ["New on pc", "Changed on both pc and ipad"])
            new = sync.roots[0]
            self.assertEqual([c.name for c in new.children], ["2024", "2025"])     # folders, not two "report.pdf"
            self.assertEqual(new.decision_text, "Undecided")
            self.assertFalse(sync.btn_do_sync.get_sensitive())
            # Ctrl+A, then Skip: everything skipped
            sync.selection.select_all()
            sync.decide_selected("skip")
            self.assertTrue(sync.btn_do_sync.get_sensitive())
            # select the "New on pc" group (row 0) and accept: both files in its folders
            sync.selection.select_item(0, True)
            sync.decide_selected("do")
            self.assertEqual((new.decision_text, new.decision_kind, new.decision_way), ("Add", "add", "from_main"))
            self.assertEqual((sync.roots[1].decision_text, sync.roots[1].decision_kind), ("Skip", "skip"))
            # the conflict: one file selected shows both sides and the differences
            position = [i for i in range(sync.tree.get_n_items())
                        if sync.tree.get_item(i).get_item().name == "same.md"][0]
            sync.selection.select_item(position, True)
            self.assertIn("from the iPad", sync.diff_view.get_buffer().get_property("text"))
            self.assertIn("pc:", sync.detail_info.get_text())
            self.assertFalse(sync.buttons["restore"].get_sensitive())               # not a deleted file
            sync.decide_selected("use_device")
            self.assertEqual(sync.decisions[(CONFLICT, "./same.md")], "use_device")
            conflict = sync.roots[1]
            self.assertEqual((conflict.decision_text, conflict.decision_kind, conflict.decision_way),
                             ("Update", "update", "from_device"))
            # right-click "Show in Folder": the file in its folder, or the closest folder that is there
            import sync_master.NoServerSyncGUI.sync_window as sync_window
            shown = []
            with mock.patch.object(sync_window, "open_path", lambda parent, path, containing=False, folder=False:
                                   shown.append((str(path), containing))):
                sync.menu_buttons[("show", "ipad")].emit("clicked")      # the right-click entry
                report = [i for i in range(sync.tree.get_n_items())
                          if sync.tree.get_item(i).get_item().name == "report.pdf"][0]
                sync.selection.select_item(report, True)
                sync.show_in_folder("pc")
                sync.show_in_folder("ipad")                 # not on the iPad yet, nor its folder
                sync.selection.select_item(report - 1, True)   # its folder, "2024"
                sync.show_in_folder("pc")
            self.assertEqual(shown, [(str(ipad / "Notes" / "same.md"), True),
                                     (str(pc / "Notes" / "2024" / "report.pdf"), True),
                                     (str(ipad / "Notes"), False),
                                     (str(pc / "Notes" / "2024"), False)])
            sync.execute()
            for _ in range(50):
                if done:
                    break
                yield 100
            self.assertEqual(done, ["Notes"])
            self.assertEqual((ipad / "Notes" / "2025" / "report.pdf").read_text(), "2025")
            self.assertEqual((pc / "Notes" / "same.md").read_text(), "line\nfrom the iPad\n")
            from noserversync.synclib import load_config, UNCHANGED
            again = classify_linked_files(load_config(), "ipad", "Notes")   # what was saved after the sync
            self.assertEqual({k: v for k, v in again.items() if v and k != UNCHANGED}, {})  # nothing comes back
            yield 100

        self.run_app(steps)

    def test_a_folder_that_cannot_be_reached_says_so(self):
        from sync_master.NoServerSyncGUI import backend
        (self.tmp / "main" / "Bayt").mkdir(parents=True)
        (self.usb / "Bayt").mkdir()

        def steps(window, app):
            yield from self.add_device(window, "computer", str(self.tmp / "main"), True, use_chooser=False)
            yield from self.add_device(window, "iPad", str(self.usb), False, use_chooser=False)
            empty = {"only_file_endings": [], "ignored_file_endings": [], "ignored": [], "not_ignored": []}
            backend.add_folder(window.get_config(), "iPad", str(self.usb / "Bayt"), "bidirectional", [], empty,
                               main_path=str(self.tmp / "main" / "Bayt"))
            (self.usb / "Bayt").rename(self.usb / "elsewhere")   # the device is there, the folder is not
            window._selected_device = "iPad"
            window.refresh_folders()
            window.run_check_diff()
            for _ in range(30):
                if not window._checking_folders:
                    break
                yield 100
            row = self.rows(window.folders_list)[0].row_data
            self.assertIn("check_error", row)
            self.assertIn("not reachable on iPad", row["check_error"].get_tooltip_text())
            self.assertTrue(window.btn_check.get_sensitive())

        self.run_app(steps)

    def two_with_notes(self, window, *devices):
        """The computer `pc` and other devices, all with the folder Notes and, in it, a file named after each."""
        from sync_master.NoServerSyncGUI import backend
        for name in ("pc", *devices):
            (self.tmp / name / "Notes").mkdir(parents=True)
            (self.tmp / name / "Notes" / f"{name}.md").write_text(name)
            yield from self.add_device(window, name, str(self.tmp / name), name == "pc", use_chooser=False)
        for name in devices:
            backend.add_folder(window.get_config(), name, str(self.tmp / name / "Notes"), "bidirectional", [], {},
                               main_path=str(self.tmp / "pc" / "Notes"))
        window.refresh_all()

    def select_device(self, window, name):
        window.devices_list.select_row([r for r in self.rows(window.devices_list) if r.row_data["name"] == name][0])

    def until(self, condition, tries=60):
        for _ in range(tries):
            if condition():
                return
            yield 100
        self.fail("it did not happen in time")

    def check_folders(self, window):
        window.btn_check.emit("clicked")
        yield from self.until(lambda: not window._checking_folders)

    def test_results_of_a_device_no_longer_selected_are_dropped(self):
        import time as clock
        import sync_master.NoServerSyncGUI.main_window as main_window
        real = main_window.classify_linked_files

        def slow(*args, **kwargs):
            clock.sleep(0.8)
            return real(*args, **kwargs)

        def steps(window, app):
            yield from self.two_with_notes(window, "u1", "u2")
            self.select_device(window, "u1")
            yield 100
            with mock.patch.object(main_window, "classify_linked_files", slow):
                window.run_check_diff()
                self.assertFalse(window.btn_check.get_sensitive())
                yield 200
                self.select_device(window, "u2")
                yield 1200
            self.assertEqual((window._selected_device, window._folder_sync_cache), ("u2", {}))
            yield from self.check_folders(window)
            self.assertEqual(window._folder_sync_cache["Notes"]["device"], "u2")
        self.run_app(steps)

    def test_polling_keeps_the_selection_and_survives_a_broken_config(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.select_device(window, "u1")
            yield 100
            row = window.devices_list.get_selected_row()
            self.assertTrue(window._on_device_poll_tick())
            self.assertIs(window.devices_list.get_selected_row(), row)          # the very same row
            self.assertTrue(window.btn_check.get_sensitive())
            (self.tmp / "u1").rename(self.tmp / "unplugged")
            window._on_device_poll_tick()
            self.assertFalse(window.btn_check.get_sensitive())
            self.assertEqual(window.devices_list.get_selected_row().row_data["name"], "u1")
            (self.tmp / "unplugged").rename(self.tmp / "u1")
            window._on_device_poll_tick()
            self.assertTrue(window.btn_check.get_sensitive())
            config = Path("DEVICES/config.yml")
            good = config.read_text()
            config.write_text("devices: [unclosed")
            self.assertTrue(window._on_device_poll_tick())                      # it goes on
            config.write_text(good)
        self.run_app(steps)

    def answers_slowly(self, name, is_slow):
        """backend.`name` does not answer while `is_slow(*args)`, until the event returned is set. The number of
        calls stuck is in its `stuck`."""
        from sync_master.NoServerSyncGUI import backend, background
        real, answer = getattr(backend, name), threading.Event()
        answer.stuck = 0
        self.addCleanup(answer.set)

        def slow(*args):
            if is_slow(*args) and not answer.is_set():
                answer.stuck += 1
                answer.wait(20)
            return real(*args)
        for patcher in (mock.patch.object(backend, name, slow), mock.patch.object(background, "WAIT", 0.05)):
            patcher.start()
            self.addCleanup(patcher.stop)
        return answer

    def device_row(self, window, name):
        return [r.row_data for r in self.rows(window.devices_list) if r.row_data["name"] == name][0]

    def test_a_device_that_does_not_answer_freezes_nothing(self):
        import sync_master.NoServerSyncGUI.main_window as main_window

        def steps(window, app):
            yield from self.two_with_notes(window, "u1", "u2")
            self.select_device(window, "u1")
            yield 100
            answer = self.answers_slowly("is_connected", lambda path: path.endswith("u1"))
            started = time.monotonic()
            for _ in range(5):
                window.refresh_devices()
            self.assertLess(time.monotonic() - started, 1)
            self.assertEqual(answer.stuck, 1)                                   # not one more thread each time
            self.assertTrue(self.device_row(window, "u1")["connected"])         # it may just be slow
            yield from self.until(lambda: "waiting_badge" in self.device_row(window, "u1"))
            self.assertFalse(window.btn_check.get_sensitive())
            self.assertTrue(self.device_row(window, "u2")["connected"])
            self.assertEqual(window.devices_list.get_selected_row().row_data["name"], "u1")
            answer.set()
            yield from self.until(lambda: self.device_row(window, "u1")["connected"])
            self.assertTrue(window.btn_check.get_sensitive())
        with mock.patch.object(main_window, "PATIENCE", 0.6):
            self.run_app(steps)

    def test_folders_of_a_slow_device_are_waited_for_and_never_mixed_up(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1", "u2")
            (self.tmp / "u2" / "Only2").mkdir()
            from sync_master.NoServerSyncGUI import backend
            backend.track_folder(window.get_config(), "u2", str(self.tmp / "u2" / "Only2"))
            shown = lambda: [r.row_data["name"] for r in self.rows(window.folders_list)]
            self.select_device(window, "u2")
            yield 100
            self.assertEqual(shown(), ["Notes", "Only2"])
            answer = self.answers_slowly("list_folders", lambda config, names, device: device == "u1")
            self.select_device(window, "u1")
            self.assertEqual(shown(), [])                                       # not u2's, whose buttons act on u1
            self.assertEqual(window.folders_placeholder.get_text(), "Waiting for u1…")
            self.select_device(window, "u2")                                    # the others go on
            yield from self.until(lambda: shown() == ["Notes", "Only2"])
            answer.set()
            yield 300
            self.assertEqual(shown(), ["Notes", "Only2"])                       # u1's answer is too late
            self.select_device(window, "u1")
            yield from self.until(lambda: shown() == ["Notes"])
        self.run_app(steps)

    def test_checking_a_slow_device_twice_starts_one_check(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.select_device(window, "u1")
            yield 100
            answer = self.answers_slowly("list_folders", lambda *args: True)
            number = window._check_number
            for _ in range(3):
                window.btn_check.emit("clicked")
            self.assertEqual(window._check_number, number)
            answer.set()
            yield from self.until(lambda: "Notes" in window._folder_sync_cache)
            yield 300
            self.assertEqual(window._check_number, number + 1)
            self.assertTrue(window._folder_sync_cache["Notes"]["has_changes"])
            self.assertTrue(window.btn_check.get_sensitive())
        self.run_app(steps)

    def test_folders_that_cannot_be_read_say_why(self):
        from sync_master.NoServerSyncGUI import backend

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            with mock.patch.object(backend, "list_folders", side_effect=OSError("Input/output error")):
                self.select_device(window, "u1")
                yield 100
            self.assertIn("Input/output error", window.folders_placeholder.get_text())
            window.refresh_folders()
            self.assertEqual([r.row_data["name"] for r in self.rows(window.folders_list)], ["Notes"])
            self.assertEqual(window.folders_placeholder.get_text(), "")
        self.run_app(steps)

    def test_dialogs_wait_for_a_slow_device_without_freezing(self):
        from sync_master.NoServerSyncGUI import background, dialogs
        (self.tmp / "main" / "Bayt").mkdir(parents=True)
        (self.usb / "Bayt").mkdir()
        real, answer = os.path.isdir, threading.Event()
        self.addCleanup(answer.set)

        def slow(path):
            if str(path).startswith(str(self.usb)) and threading.current_thread() is not threading.main_thread():
                answer.wait(20)
            elif str(path).startswith(str(self.usb)) and not answer.is_set():
                raise AssertionError("asked in the interface's thread")
            return real(path)

        def steps(window, app):
            yield from self.add_device(window, "computer", str(self.tmp / "main"), True, use_chooser=False)
            window.on_add_device()
            dialog = self.opened[-1]
            with mock.patch.object(background, "WAIT", 0.05), mock.patch.object(dialogs.os.path, "isdir", slow):
                dialog.name_entry.set_text("iPad")
                dialog.path_entry.set_text(str(self.usb))
                self.assertIn("Looking", dialog.problem.get_text())
                self.assertFalse(dialog.get_response_enabled("ok"))
                dialog.path_entry.set_text(str(self.tmp / "main"))              # another place: not held by the first
                yield from self.until(lambda: dialog.get_response_enabled("ok"))
                dialog.name_entry.set_text("")
                answer.set()
                yield 200
                self.assertIn("a name", dialog.problem.get_text())              # the late answer is about other text
                self.assertFalse(dialog.get_response_enabled("ok"))
                answer.clear()
                dialog.name_entry.set_text("iPad")
                dialog.path_entry.set_text(str(self.usb))
                answer.set()
                yield from self.until(lambda: dialog.get_response_enabled("ok"))
            dialog.response("ok")
            yield 300
            window._selected_device = "iPad"
            window.on_add_folder()
            dialog = self.opened[-1]
            answer.clear()
            with mock.patch.object(background, "WAIT", 0.05), mock.patch.object(dialogs.os.path, "isdir", slow):
                dialog.path_entry.set_text(str(self.usb / "Bayt"))
                self.assertFalse(dialog.get_response_enabled("ok"))
                answer.set()
                yield from self.until(lambda: dialog.get_response_enabled("ok"))
            self.assertEqual(dialog.main_entry.get_text(), str(self.tmp / "main" / "Bayt"))
            dialog.response("cancel")
            yield 100
        self.run_app(steps)

    def test_changes_on_a_device_that_does_not_answer_are_given_up(self):
        import sync_master.NoServerSyncGUI.main_window as main_window
        from sync_master.NoServerSyncGUI import background
        real, answer = os.path.isdir, threading.Event()
        self.addCleanup(answer.set)
        said, done = [], []

        def slow(path):
            if path == "/slow":
                answer.wait(20)
            return real(path)

        def steps(window, app):
            window._tell = said.append
            with mock.patch.object(background, "WAIT", 0.05), mock.patch.object(main_window, "PATIENCE", 0.4), \
                    mock.patch.object(main_window.os.path, "isdir", slow):
                window._when_reachable(["/slow"], lambda: done.append("slow"))
                window._when_reachable(["/tmp", None], lambda: done.append("quick"))
                yield 100
                self.assertEqual((said, done), ([], ["quick"]))
                yield from self.until(lambda: said)
                self.assertIn("does not answer", said[0])
                answer.set()
                yield 200
                self.assertEqual(done, ["quick"])                               # not after saying it was not done
                answer.clear()
                window._when_reachable(["/slow"], lambda: done.append("in time"))
                answer.set()
                yield 600
                self.assertEqual((len(said), done), (1, ["quick", "in time"]))
        self.run_app(steps)

    def test_details_of_a_file_that_come_late(self):
        from noserversync.synclib import classify_linked_files
        from sync_master.NoServerSyncGUI import background, sync_window
        real, answer = sync_window.describe, threading.Event()
        self.addCleanup(answer.set)

        def slow(path):
            answer.wait(20)
            return real(path)

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            config = window.get_config()
            sync = sync_window.SyncWindow(window, config, "u1", "Notes", classify_linked_files(config, "u1", "Notes"), "pc")
            sync.present()
            yield 100
            files = [i for i in range(sync.tree.get_n_items()) if sync.tree.get_item(i).get_item().is_file]
            info = sync.detail_info.get_text
            with mock.patch.object(background, "WAIT", 0.05), mock.patch.object(sync_window, "describe", slow):
                sync.selection.select_item(files[0], True)
                self.assertIn("Reading…", info())
                sync.selection.select_item(files[1], True)
                name = sync.detail_title.get_text()
                answer.set()
                yield from self.until(lambda: "modified" in info())
                self.assertIn(f"{name.removesuffix('.md')}: 2 ", info())        # the second file's
                answer.clear()
                sync.selection.select_item(files[0], True)
                sync.selection.unselect_all()
                answer.set()
                yield 200
                self.assertEqual(info(), "")                                    # nothing selected any more
            with mock.patch.object(sync_window, "describe", side_effect=RuntimeError("odd")):
                sync.selection.select_item(files[0], True)
                self.assertIn("could not be read: odd", info())
            sync.close()
        self.run_app(steps)

    def test_what_a_device_cannot_hold_is_said_after_the_check(self):
        from noserversync import synclib
        stick = os.path.realpath(self.tmp / "u1")

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            (self.tmp / "pc" / "Notes" / "what?.md").write_text("x")
            self.select_device(window, "u1")
            yield 100
            with mock.patch.object(synclib, "_file_system",
                                   lambda path: "vfat" if os.path.realpath(path).startswith(stick) else "ext4"):
                yield from self.check_folders(window)
            entry = window._folder_sync_cache["Notes"]
            self.assertIn("1 file cannot be copied", entry["notes"][0])
            self.assertIn("what?.md: u1 cannot have it", entry["notes"][1])
            self.assertTrue(entry["has_changes"])                               # the others can be synced
        self.run_app(steps)
        text = (self.tmp / "xdg-state" / "automatall" / "sync_master" / "sync-master.log").read_text()
        self.assertIn("started", text)
        self.assertIn("checked Notes with u1", text)

    def fake_mount(self, path, error=None, can_eject=True):
        """A mounted drive. Ejecting it ends when `finish()` is called, with `error`."""
        from gi.repository import GLib
        kind = "eject" if can_eject else "unmount"

        class Mount:
            asked = []

            def get_root(self):
                return mock.Mock(get_path=lambda: str(path))

            def is_shadowed(self):
                return False

            def can_eject(self):
                return can_eject

            def can_unmount(self):
                return True

            def start(self, flags, operation, cancellable, callback):
                self.asked.append(callback)

            def end(self, result):
                if error is not None:
                    raise GLib.Error.new_literal(*error)
                return True
            finish = lambda self: self.asked.pop()(self, None)
        setattr(Mount, f"{kind}_with_operation", Mount.start)
        setattr(Mount, f"{kind}_with_operation_finish", Mount.end)
        return Mount()

    def test_ejecting(self):
        from gi.repository import Gio
        quark = Gio.io_error_quark()
        self.monitor = None
        cases = [(None, True, "You can unplug u1 now."), (None, False, "You can unplug u1 now."),
                 ((quark, "It is being used", Gio.IOErrorEnum.BUSY), True, "do not unplug it yet: It is being used"),
                 ((quark, "shown already", Gio.IOErrorEnum.FAILED_HANDLED), True, None)]

        def steps(window, app):
            said = []
            window._tell = said.append
            yield from self.two_with_notes(window, "u1", "u2")
            self.assertNotIn("eject_button", self.device_row(window, "u1"))     # a folder: nothing to eject
            for error, can_eject, text in cases:
                mount = self.fake_mount(self.tmp / "u1", error, can_eject)
                self.monitor = fake_monitor([mount, self.fake_mount(self.tmp / "pc")])
                window.refresh_devices()
                self.assertNotIn("eject_button", self.device_row(window, "u2"))
                self.assertNotIn("eject_button", self.device_row(window, "pc")) # never the main one
                button = self.device_row(window, "u1")["eject_button"]
                button.emit("clicked")
                self.assertFalse(button.get_sensitive())                        # not twice
                self.assertEqual(said, [])
                mount.finish()
                self.assertTrue(button.get_sensitive())
                self.assertEqual(len(said), 0 if text is None else 1)
                self.assertIn(text or "", "".join(said))
                said.clear()
            self.select_device(window, "u1")
            yield 100
            window._checking_folders = {"Notes"}
            self.device_row(window, "u1")["eject_button"].emit("clicked")
            self.assertIn("is being checked", said.pop())
            self.assertEqual(mount.asked, [])
            window._checking_folders = set()
            button = self.device_row(window, "u1")["eject_button"]
            self.monitor = fake_monitor()                                       # unplugged just before the click
            button.emit("clicked")
            self.assertNotIn("eject_button", self.device_row(window, "u1"))
            self.assertEqual(said, [])
        self.monitor = fake_monitor()
        self.run_app(steps)

    def test_navigating_the_trash(self):
        import sync_master.NoServerSyncGUI.settings_window as settings_window
        from noserversync.synclib import DEVICES_DEFAULT_PATH
        kept = ("u1/Notes/2026-01-02 10-00-00/sub/a.md", "u1/Notes/2026-01-03 10-00-00/sub/a.md",
                "u1/Notes/2026-01-03 10-00-00/b.md", "pc/Notes/2026-01-03 10-00-00/c.pdf")
        opened = []

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            for path in kept:
                place = Path(DEVICES_DEFAULT_PATH) / ".trash" / path
                place.parent.mkdir(parents=True, exist_ok=True)
                place.write_text(path[:20])
            app.activate_action("trash", None)
            trash = app.trash_window
            lines = lambda: [(trash.tree.get_item(i).get_depth(), trash.tree.get_item(i).get_item().name)
                             for i in range(trash.tree.get_n_items())]
            yield from self.until(lambda: len(lines()) == 9)
            self.assertEqual(lines(), [(0, "pc"), (1, "Notes"), (2, "c.pdf"), (0, "u1"), (1, "Notes"), (2, "sub"),
                                       (3, "a.md"), (3, "a.md"), (2, "b.md")])
            self.assertEqual(trash._size_of(trash.tree.get_item(3).get_item()), "60 bytes, 3 files")
            with mock.patch.object(settings_window, "open_path",
                                   lambda parent, path, containing: opened.append((str(path), containing))):
                trash.view.emit("activate", 6)                              # the last version is first
                self.assertTrue(opened[0][0].endswith(kept[1]))
                trash.view.emit("activate", 5)                              # a folder closes, and opens
                self.assertEqual(len(lines()), 7)
                trash.view.emit("activate", 5)
                self.assertEqual(len(lines()), 9)
                trash.selection.select_item(8, True)
                trash.show_button.emit("clicked")
                self.assertEqual((opened[1][0].endswith(kept[2]), opened[1][1]), (True, True))
                (Path(DEVICES_DEFAULT_PATH) / ".trash" / kept[2]).unlink()
                trash.open_button.emit("clicked")
                self.assertEqual((len(opened), "any more" in trash.status.get_text()), (2, True))
            trash.selection.select_item(3, True)                            # with two versions of one: which?
            self.assertFalse(trash.restore_button.get_sensitive() or trash.open_button.get_sensitive())
            trash.by_buttons["sync"].set_active(True)
            self.assertEqual([name for depth, name in lines() if not depth], [
                "2026-01-03 10-00-00 · Notes on pc", "2026-01-03 10-00-00 · Notes on u1", "2026-01-02 10-00-00 · Notes on u1"])
            (Path(DEVICES_DEFAULT_PATH) / ".trash" / kept[2]).write_text("b")
            trash.selection.select_item(lines().index((0, "2026-01-03 10-00-00 · Notes on u1")), True)
            self.assertEqual(trash.restore_button.get_label(), "Restore 2")         # all that a sync did
            trash.selection.select_item(lines().index((0, "2026-01-03 10-00-00 · Notes on u1")) + 1, False)
            self.assertEqual(trash.restore_button.get_label(), "Restore 2")         # what is inside counts once
            self.assertTrue(trash.restore_button.get_sensitive())
            trash.restore_button.emit("clicked")
            yield from self.until(lambda: "2 files restored" in trash.status.get_text())
            self.assertEqual((self.tmp / "u1" / "Notes" / "sub" / "a.md").read_text(), kept[1][:20])
            trash.close()
            yield 100
        self.run_app(steps)

    def test_sizes_and_conflicts_in_the_list(self):
        from noserversync.synclib import classify_linked_files, do_sync
        from sync_master.NoServerSyncGUI import backend

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            pc, usb = self.tmp / "pc" / "Notes", self.tmp / "u1" / "Notes"
            (pc / "big.bin").write_bytes(b"x" * 10_000)
            (pc / "both.md").write_text("a")
            window.refresh_all()
            self.select_device(window, "u1")
            yield 200
            row = lambda: self.rows(window.folders_list)[0].row_data
            self.assertNotIn("size_label", row())                           # never synced: not known yet
            config = window.get_config()
            do_sync(config, "u1", "Notes", classify_linked_files(config, "u1", "Notes"), "pc")
            window.refresh_folders()
            yield from self.until(lambda: "size_label" in row())
            self.assertEqual(row()["size_label"].get_text().replace("\u00a0", " "), "10,0 kB" if "," in row()[
                "size_label"].get_text() else "10.0 kB")                     # before checking
            time.sleep(0.02)
            (usb / "new.bin").write_bytes(b"y" * 5000)
            (pc / "both.md").write_text("here")
            (usb / "both.md").write_text("there")
            yield from self.check_folders(window)
            self.assertRegex(row()["size_label"].get_text(), r"^10.0.kB ← Sync 5.0.kB \| 50% new$")
            self.assertRegex(row()["size_label"].get_tooltip_text(), "5.0.kB to copy to pc")
            self.assertEqual(row()["conflicts"].get_last_child().get_text(), "1 conflict")
            window._open_sync_for_folder("Notes")
            sync = window.sync_window
            yield 300
            node = next(root for root in sync.roots if root.category.key == "conflict").children[0]
            self.assertEqual((node.decision_text, node.decision_kind), ("Conflict", "conflict"))
            sync.close()
            (usb / "new.bin").unlink()
            (usb / "both.md").write_text("here")
            yield from self.check_folders(window)
            self.assertNotIn("conflicts", row())
            self.assertNotIn("Sync", row()["size_label"].get_text())
            (pc / "more.bin").write_bytes(b"z" * 7000)
            before = backend.synced_size("u1", "Notes")
            do_sync(config, "u1", "Notes", classify_linked_files(config, "u1", "Notes"), "pc")
            self.assertEqual(backend.synced_size("u1", "Notes"), before + 7000)     # read again after a sync
        self.run_app(steps)

    def in_conflict(self, window, files):
        """Notes on pc and u1, with these files, {name: (before, on pc, on u1)}, changed on both; its sync window."""
        from noserversync.synclib import classify_linked_files, do_sync
        yield from self.two_with_notes(window, "u1")
        sides = self.tmp / "pc" / "Notes", self.tmp / "u1" / "Notes"
        for name, (before, *_) in files.items():
            (sides[0] / name).parent.mkdir(exist_ok=True)
            (sides[0] / name).write_text(before)
        config = window.get_config()
        do_sync(config, "u1", "Notes", classify_linked_files(config, "u1", "Notes"), "pc")
        time.sleep(0.02)
        for name, (_, *after) in files.items():
            for side, text in zip(sides, after):
                (side / name).write_text(text)
        window.refresh_all()
        self.select_device(window, "u1")
        yield 100
        yield from self.check_folders(window)
        window._open_sync_for_folder("Notes")
        yield 200

    @staticmethod
    def choose_file(sync, name):
        position = [i for i in range(sync.tree.get_n_items()) if sync.tree.get_item(i).get_item().name == name][0]
        sync.selection.select_item(position, True)

    def test_solving_a_conflict_by_hand(self):
        from noserversync.synclib import trash_files
        from sync_master.NoServerSyncGUI import solve_window
        self.addCleanup(solve_window.drafts.clear)
        before = "title\none\nmiddle\ntwo\nend\n"
        on_pc, on_usb = "title\none pc\nmiddle\ntwo\nend\n", "title\none usb\nmiddle\ntwo\nadded\nend\n"

        def steps(window, app):
            yield from self.in_conflict(window, {"sub/a.md": (before, on_pc, on_usb), "b.pdf": ("0", "11", "222")})
            sync = window.sync_window
            self.choose_file(sync, "b.pdf")
            yield 200
            self.assertFalse(sync.solve_button.get_visible())
            sync.decide_selected("skip")
            self.choose_file(sync, "a.md")
            yield 200
            self.assertTrue(sync.solve_button.get_visible())
            sync.solve_button.emit("clicked")
            yield 300
            solve = sync.solve_window
            text = lambda: solve.result.text()
            both = "title\none pc\none usb\nmiddle\ntwo\nadded\nend\n"
            self.assertEqual((solve.main.text(), solve.device.text(), text()), (on_pc, on_usb, both))
            self.assertEqual((solve.left(), solve.done_button.get_sensitive()), ([0, 1], False))
            tags = lambda pane, words: {tag.props.name for tag in pane.buffer.get_iter_at_offset(
                pane.text().index(words)).get_tags()}
            self.assertEqual(tags(solve.main, "one pc"), {"both-sides-now"})
            self.assertEqual(tags(solve.result, "one usb"), {"both-sides-now", "from-device"})
            self.assertEqual((tags(solve.device, "added"), tags(solve.result, "middle")), ({"one-side"}, set()))
            solve.choices["device"].emit("clicked")                             # and on to the next one
            self.assertEqual((text(), solve.current), (both.replace("one pc\n", ""), 1))
            self.assertEqual(tags(solve.result, "one usb"), {"solved"})
            solve.choices["main"].emit("clicked")                               # not on the computer: out
            self.assertEqual(text(), before.replace("one", "one usb"))
            self.assertTrue(solve.done_button.get_sensitive())
            # writing, anywhere, then changing one's mind: the places of the differences follow
            buffer = solve.result.buffer
            write = lambda at, words: buffer.insert_interactive(buffer.get_iter_at_offset(at), words, -1, True)
            write(0, "new ")
            solve.go_to(0)
            solve.choices["both"].emit("clicked")
            self.assertEqual(text(), "new title\none pc\none usb\nmiddle\ntwo\nend\n")
            solve.undo()
            self.assertEqual(text(), "new title\none usb\nmiddle\ntwo\nend\n")
            solve.undo()
            solve.undo()
            self.assertEqual((solve.left(), text()), ([1], both.replace("one pc\n", "")))
            solve.redo()
            self.assertEqual((solve.left(), text()), ([], before.replace("one", "one usb")))
            # writing in a difference solves it; right after it, not
            solve.again_button.emit("clicked")
            self.assertEqual((solve.left(), text()), ([0, 1], both))
            write(text().index("middle"), "- ")
            self.assertEqual((solve.left(), solve.result.places()[0][1]), ([0, 1], text().index("- middle")))
            write(text().index("pc") + 2, " and more")
            self.assertEqual(solve.left(), [1])
            buffer.delete_interactive(*(buffer.get_iter_at_offset(text().index("added") + n) for n in (0, 2)), True)
            self.assertEqual((solve.left(), text()),
                             ([], "title\none pc and more\none usb\n- middle\ntwo\nded\nend\n"))
            # closed and opened again, it is as it was
            solve.close()
            self.assertIsNone(sync.decisions[("conflict", "sub/a.md")])
            sync.solve_by_hand()
            yield 300
            solve = sync.solve_window
            self.assertEqual((solve.left(), "and more" in text()), ([], True))
            done = text()
            solve.done_button.emit("clicked")
            node = next(node for root in sync.roots for node in root.files() if node.name == "a.md")
            self.assertEqual((node.decision_text, node.decision_way), ("Solved by hand", ""))
            sync.confirm()
            self.assertIn("Write your version of 1 file on both pc and u1", sync.confirm_dialog.get_body())
            self.assertNotIn("Keep both", sync.confirm_dialog.get_body())
            sync.confirm_dialog.response("sync")
            yield from self.until(lambda: "Notes" in window._just_synced_folders)
            for side in ("pc", "u1"):
                self.assertEqual((self.tmp / side / "Notes/sub/a.md").read_text(), done)
            self.assertEqual({kept.device for kept in trash_files() if kept.path == "sub/a.md"}, {"pc", "u1"})
            self.assertEqual(solve_window.drafts, {})
            yield from self.check_folders(window)
            self.assertEqual(window._folder_sync_cache["Notes"]["classified"]["conflict"], {"./b.pdf"})
        self.run_app(steps)

    def test_solving_by_hand_does_not_write_over_later_changes(self):
        from sync_master.NoServerSyncGUI import solve_window
        self.addCleanup(solve_window.drafts.clear)

        def steps(window, app):
            yield from self.in_conflict(window, {"a.md": ("0\n", "1\n", "2\n")})
            sync = window.sync_window
            self.choose_file(sync, "a.md")
            sync.solve_by_hand()
            yield 200
            end = sync.solve_window.result.buffer.get_end_iter()            # a difference at the end goes on
            sync.solve_window.result.buffer.insert_interactive(end, "3", -1, True)
            self.assertEqual((sync.solve_window.left(), sync.solve_window.result.places()), ([], [(0, 5)]))
            sync.solve_window.undo()
            sync.solve_window.keep_rest()
            sync.solve_window.finish()
            self.assertEqual(sync.solved, {"./a.md": b"1\n2\n"})
            time.sleep(0.02)
            (self.tmp / "u1" / "Notes" / "a.md").write_text("later\n")
            opened = sync.solve_window
            sync.solve_by_hand()
            yield 200
            self.assertIs(sync.solve_window, opened)                        # not opened: the check is old
            self.assertIn("check again", sync.status.get_text())
            sync.execute()
            yield from self.until(lambda: sync.failed)
            self.assertEqual(((self.tmp / "u1/Notes/a.md").read_text(), (self.tmp / "pc/Notes/a.md").read_text()),
                             ("later\n", "1\n"))
            self.assertEqual(len(solve_window.drafts), 1)                   # what was made is not lost
            sync.close()
            yield 100
        self.run_app(steps)

    def test_only_the_line_ends_differ(self):
        from sync_master.NoServerSyncGUI import texts
        from sync_master.NoServerSyncGUI.solve_window import SolveWindow

        def steps(window, app):
            written = []
            versions = texts.Version("a\nb\n", crlf=True), texts.Version("a\nb\n", ended=False)
            solve = SolveWindow(window, "a.tex", "pc", "u1", versions, ("u1", "Notes", "a.tex"), written.append)
            solve.present()
            yield 100
            self.assertIn("The text is the same", solve.status.get_text())
            solve.choose("both")                                            # nothing to choose: no harm
            solve.go_to(1)
            solve.done_button.emit("clicked")
            self.assertEqual(written, [b"a\r\nb\r\n"])
            yield 50
        self.run_app(steps)

    def test_treating_other_files_as_text(self):
        from sync_master.NoServerSyncGUI import backend, solve_window
        self.addCleanup(solve_window.drafts.clear)

        def steps(window, app):
            yield from self.in_conflict(window, {
                "a.zim": ("0\n", "1\n", "2\n"), "b.zim": ("0\n", "1\n", "2\n"), "Makefile": ("0\n", "1\n", "2\n"),
                "photo.raw": ("0", "\0one", "\0three")})
            sync = window.sync_window
            shown = lambda: [button.get_child().get_text() if isinstance(button.get_child(), Gtk.Label) else ""
                             for button in (sync.text_button, sync.text_ending_button) if button.get_visible()]
            from gi.repository import Gtk
            marks = lambda: backend.text_files(backend.load_config(), "Notes")
            difference = lambda: sync.diff_view.get_buffer().props.text if sync.diff_scroller.get_visible() else ""
            self.choose_file(sync, "photo.raw")
            yield 200
            self.assertEqual(shown(), [])                                   # clearly not a text
            self.choose_file(sync, "Makefile")
            yield 200
            self.assertEqual((shown(), difference()), (["Treat as Text"], ""))
            sync.text_button.emit("clicked")
            yield 200
            self.assertEqual((shown(), marks()), (["Do Not Treat It as Text"], ["Makefile"]))
            self.assertIn("+2", difference())                               # compared at once
            self.assertTrue(sync.solve_button.get_visible())
            self.choose_file(sync, "a.zim")
            yield 200
            self.assertEqual(shown(), ["Treat as Text", "Treat All .zim as Text"])
            sync.text_ending_button.emit("clicked")
            yield 200
            self.choose_file(sync, "b.zim")
            yield 200
            self.assertIn("+2", difference())
            self.assertEqual(marks(), ["Makefile", "*.zim"])
            sync.text_button.emit("clicked")                                # not any more
            yield 200
            self.assertEqual((marks(), difference(), sync.solve_button.get_visible()), (["Makefile"], "", False))
            sync.selection.select_all()                                     # several at once, from the menu
            sync.menu_buttons["text"].emit("clicked")
            self.assertEqual(sorted(marks()), ["Makefile", "a.zim", "b.zim", "photo.raw"])
            self.choose_file(sync, "photo.raw")
            yield 200
            self.assertIn("does not look like text", sync.detail_info.get_text())
            sync.solve_by_hand()
            yield 200
            self.assertFalse(hasattr(sync, "solve_window"))
            sync.close()
            window.refresh_folders()
            yield 100
            from sync_master.NoServerSyncGUI.folder_settings import FolderSettingsDialog
            dialog = FolderSettingsDialog(window, "Notes", str(self.tmp / "pc" / "Notes"), "u1")
            self.assertEqual(sorted(dialog.text_files.values), ["Makefile", "a.zim", "b.zim", "photo.raw"])
            dialog.text_files.add_values(".log")
            self.assertEqual(marks()[-1], "*.log")
            yield 50
        self.run_app(steps)

    def music(self, window):
        """Music on pc, with only Jazz on the phone."""
        from sync_master.NoServerSyncGUI import backend
        for path, size in (("Jazz/a.mp3", 1000), ("Jazz/b.mp3", 2000), ("Pop/c.mp3", 4000), ("Pop/Abba/d.mp3", 8000), ("e.mp3", 16000)):
            for name in ("pc", "phone"):
                place = self.tmp / name / "Music" / path
                if name == "pc" or path.startswith("Jazz"):
                    place.parent.mkdir(parents=True, exist_ok=True)
                    place.write_bytes(b"m" * size)
        for name in ("pc", "phone"):
            yield from self.add_device(window, name, str(self.tmp / name), name == "pc", use_chooser=False)
        self.select_device(window, "phone")

    def on(self, name):
        root = self.tmp / name / "Music"
        return sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file())

    def track_music(self, window, direction="bidirectional"):
        yield from self.music(window)
        window.on_add_folder()
        dialog = self.opened[-1]
        dialog.path_entry.set_text(str(self.tmp / "phone" / "Music"))
        dialog.direction.buttons[direction].set_active(True)
        yield from self.until(lambda: dialog.get_response_enabled("ok"))
        dialog.response("ok")
        yield from self.until(lambda: self.rows(window.folders_list))

    def files_window(self, window):
        old = getattr(window, "files_window", None)
        self.rows(window.folders_list)[0].row_data["files_button"].emit("clicked")
        yield from self.until(lambda: window.files_window is not old and window.files_window.root)

    @staticmethod
    def items(files):
        found = {}
        def collect(item):
            found[item.path] = item
            for child in item.children:
                collect(child)
        collect(files.root)
        return found

    def test_managing_files_whatever_the_direction(self):
        from noserversync.synclib import trash_files

        def steps(window, app):
            yield from self.track_music(window)
            yield from self.files_window(window)
            files = window.files_window
            enabled = lambda: [name for name in ("open", "rename", "move", "delete") if files.actions.get_action_enabled(name)]
            settled = lambda: files.root and not files.working
            self.assertEqual((files.where, files.save_button.get_visible(), files.next_column.get_visible(), enabled()),
                             ("pc", False, False, []))
            self.assertRegex(files.status.get_text(), "^5 files, 31.0.kB")
            files._select(["."])
            self.assertEqual(enabled(), ["open"])                       # not the folder itself
            files._toggle_selected()                                    # nothing to tick here
            files._select(["Jazz", "Jazz/a.mp3", "e.mp3"])
            self.assertEqual(([item.path for item in files.selected()], enabled()), (["Jazz", "e.mp3"], ["open", "move", "delete"][1:]))

            files._select(["e.mp3"])
            files._activate("rename")
            entry, dialog = files.dialog.entry, files.dialog
            self.assertEqual(entry.get_text()[slice(*entry.get_selection_bounds()[-2:])], "e")
            for name, accepted, said in (("", False, True), ("a/b", False, True), ("..", False, True), ("e.mp3", False, False),
                                         ("what?.mp3", True, True), ("new e.mp3", True, False)):
                entry.set_text(name)
                self.assertEqual((name, dialog.get_response_enabled("rename"), dialog.note.get_visible()), (name, accepted, said))
            dialog.response("rename")
            yield from self.until(settled)
            self.assertEqual([item.path for item in files.selected()], ["new e.mp3"])

            files._select(["new e.mp3", "Jazz/a.mp3"])
            files._activate("move")
            move = files.move_window
            places = lambda: [move.selection.get_item(i).get_string() for i in range(move.selection.get_n_items())]
            self.assertEqual(places(), [".", "Jazz", "Pop", "Pop/Abba"])
            move.search.set_text("abb")
            yield from self.until(lambda: places() == ["Pop/Abba"])
            for new, path in (("..", None), ("Live/../..", None), (" Live/ ", "Pop/Abba/Live")):
                move.new.set_text(new)
                self.assertEqual((move.chosen(), move.move_button.get_sensitive()), (path, path is not None))
            move.move_button.emit("clicked")
            yield from self.until(settled)
            self.assertEqual(self.on("pc"), ["Jazz/b.mp3", "Pop/Abba/Live/a.mp3", "Pop/Abba/Live/new e.mp3", "Pop/Abba/d.mp3", "Pop/c.mp3"])
            self.assertEqual({item.path for item in files.selected()}, {"Pop/Abba/Live/a.mp3", "Pop/Abba/Live/new e.mp3"})

            files._select(["Pop/Abba"])
            files._activate("move")
            self.assertEqual([item.get_string() for item in files.move_window.selection], [".", "Jazz", "Pop"])      # not into itself
            files.move_window.close()
            files._activate("delete")
            self.assertRegex(files.dialog.get_body(), r"^3 files, 25.0.kB, go from pc to the trash(.|\n)*offer to delete them on phone too")
            files.dialog.response("cancel")
            self.assertEqual(len(self.on("pc")), 5)
            files._select(["Pop/c.mp3"])
            files._activate("delete")
            files.dialog.response("delete")
            yield from self.until(settled)
            self.assertEqual([(kept.device, kept.path) for kept in trash_files()], [("pc", "Pop/c.mp3")])

            # and on the other device
            files.device_buttons["phone"].set_active(True)
            yield from self.until(lambda: files.root and files.where == "phone")
            self.assertEqual(sorted(self.items(files)), [".", "Jazz", "Jazz/a.mp3", "Jazz/b.mp3"])
            files._select(["Jazz/b.mp3"])
            files.rename(files.selected()[0], "a.mp3")                  # there is one
            yield from self.until(settled)
            self.assertIn("already one called a.mp3", files.status.get_text())
            files.rename(self.items(files)["Jazz/b.mp3"], "z.mp3")
            yield from self.until(settled)
            self.assertEqual((self.on("phone"), "Jazz/b.mp3" in self.on("pc")), (["Jazz/a.mp3", "Jazz/z.mp3"], True))
            files.close()
            # unplugged: only the main one
            (self.tmp / "phone").rename(self.tmp / "away")
            yield from self.files_window(window)
            button = window.files_window.device_buttons["phone"]
            self.assertFalse(button.get_sensitive())
            self.assertTrue(button.get_tooltip_text())
        self.run_app(steps)

    def test_managing_files_with_unsaved_ticks(self):
        from noserversync.synclib import get_choice
        from sync_master.NoServerSyncGUI import backend

        def steps(window, app):
            yield from self.track_music(window, "partial")
            yield from self.until(lambda: getattr(window, "files_window", None) and window.files_window.root)
            self.assertIn("was not checked with phone yet", window.files_window.about.get_text())
            window.files_window.close()
            yield from self.check_folders(window)
            yield from self.files_window(window)
            files = window.files_window
            self.assertNotIn("not checked", files.about.get_text())
            settled = lambda: files.root and not files.working
            ticked = lambda: sorted(path for path, item in self.items(files).items() if item.is_file and item.state)
            files._select(["Pop/Abba", "Jazz/a.mp3"])
            files._toggle_selected()                                    # one of them was not: now both are
            files.toggle(self.items(files)["Jazz/b.mp3"])
            self.assertEqual(ticked(), ["Jazz/a.mp3", "Pop/Abba/d.mp3"])
            files.move([self.items(files)["Pop/Abba"], self.items(files)["Jazz/b.mp3"]], ".")
            yield from self.until(settled)
            self.assertEqual(ticked(), ["Abba/d.mp3", "Jazz/a.mp3"])    # with other names, and not saved yet
            self.assertTrue(get_choice(backend.load_config(), "phone", "Music").has("b.mp3"))       # as before unticking it
            self.assertNotIn("Music", window._folder_sync_cache)        # what was found does not hold any more
            files.rename(self.items(files)["Jazz"], "Swing")
            yield from self.until(settled)
            self.assertEqual(ticked(), ["Abba/d.mp3", "Swing/a.mp3"])
            files.device_buttons["phone"].set_active(True)
            yield from self.until(lambda: files.root and files.where == "phone")
            self.assertFalse(files.next_column.get_visible())
            files.device_buttons["pc"].set_active(True)
            yield from self.until(lambda: files.root and files.where == "pc")
            self.assertEqual(ticked(), ["Abba/d.mp3", "Swing/a.mp3"])
            files.delete([self.items(files)["Swing"]])
            yield from self.until(settled)
            self.assertFalse(files.missing.get_visible())               # deleted here: nothing to explain
            files.save_button.emit("clicked")
            yield from self.until(lambda: not files.get_visible())
            choice = get_choice(backend.load_config(), "phone", "Music")
            self.assertEqual([choice.has(name) for name in ("Abba/d.mp3", "b.mp3", "Pop/c.mp3")], [True, False, False])
            yield from self.check_folders(window)
            window._open_sync_for_folder("Music")
            window.sync_window.selection.select_all()                    # all that it had: not accepted without saying so
            window.sync_window.decide_selected("do")
            window.sync_window.confirm()
            window.sync_window.confirm_dialog.response("sync")
            yield from self.until(lambda: "Music" in window._just_synced_folders)
            self.assertEqual((self.on("phone"), self.on("pc")), (["Abba/d.mp3"], ["Abba/d.mp3", "Pop/c.mp3", "b.mp3", "e.mp3"]))
        self.run_app(steps)

    def test_file_types_in_the_settings(self):
        from sync_master.NoServerSyncGUI import file_types, texts
        self.addCleanup(file_types.use, {})
        gui = self.tmp / "xdg-config/automatall/sync_master/config_gui.yml"
        gui.parent.mkdir(parents=True, exist_ok=True)
        gui.write_text("file_types: {foo: video}\n")

        def steps(window, app):
            yield 100
            self.assertEqual(file_types.type_of("a.foo"), "video")      # kept from the last time
            file_types.use({})
            app.on_settings()
            app.settings_window.types_button.emit("clicked")
            types = app.settings_window.types_window
            self.assertIn("opus", types.lists["music"].values)
            types.lists["music"].entry.set_text(".ZIM pdf")
            types.lists["music"].entry.emit("activate")
            self.assertIn("audio", file_types.icon_for("a.zim"))
            self.assertNotIn("pdf", types.lists["document"].values)
            types.lists["text"].add_values("zim")                       # it changes of type
            self.assertNotIn("zim", types.lists["music"].values)
            self.assertTrue(texts.is_text("notes/a.zim"))
            types.lists["music"].remove_buttons["mp3"].emit("clicked")
            self.assertEqual(file_types.type_of("a.mp3"), "other")
            said = {"zim": "text", "pdf": "music", "mp3": "other"}
            self.assertEqual(window._load_gui_config()["file_types"], said)
            file_types.use({})
            file_types.use(window._load_gui_config()["file_types"])     # as when it is opened again
            self.assertEqual(file_types.own(), said)
            types.reset.emit("clicked")
            self.assertEqual((window._load_gui_config()["file_types"], file_types.type_of("a.mp3")), ({}, "music"))
            self.assertFalse(types.reset.get_sensitive())
        self.run_app(steps)

    def test_renamed_files_stay_ticked_or_not(self):
        from noserversync.synclib import get_choice
        from sync_master.NoServerSyncGUI import backend

        def steps(window, app):
            yield from self.music(window)
            window.on_add_folder()
            dialog = self.opened[-1]
            dialog.path_entry.set_text(str(self.tmp / "phone" / "Music"))
            dialog.direction.buttons["partial"].set_active(True)
            yield from self.until(lambda: dialog.get_response_enabled("ok"))
            dialog.response("ok")
            yield from self.until(lambda: getattr(window, "files_window", None) and window.files_window.root)

            def items():
                found = {}
                def collect(item):
                    found[item.path] = item
                    for child in item.children:
                        collect(child)
                collect(window.files_window.root)
                return found

            def sync():
                window._just_synced_folders.discard("Music")
                yield from self.check_folders(window)
                window._open_sync_for_folder("Music")
                window.sync_window.accept_undecided()
                window.sync_window.confirm()
                window.sync_window.confirm_dialog.response("sync")
                yield from self.until(lambda: "Music" in window._just_synced_folders)

            window.files_window.toggle(items()["Jazz/b.mp3"])              # all of Jazz but this one
            window.files_window.save_button.emit("clicked")
            yield from self.until(lambda: not window.files_window.get_visible())
            yield from sync()
            self.assertEqual(self.on("phone"), ["Jazz/a.mp3"])
            music = self.tmp / "pc/Music"
            (music / "Jazz").rename(music / "Swing")
            (music / "Swing/b.mp3").rename(music / "Swing/z.mp3")
            row = self.rows(window.folders_list)[0].row_data
            old = window.files_window
            row["files_button"].emit("clicked")
            yield from self.until(lambda: window.files_window is not old and window.files_window.root)
            self.assertEqual([items()[f"Swing/{name}.mp3"].state for name in "az"], [True, False])
            window.files_window.toggle(items()["e.mp3"])
            window.files_window.save_button.emit("clicked")
            yield from self.until(lambda: not window.files_window.get_visible())
            (music / "Swing/z.mp3").rename(music / "Swing/y.mp3")           # before any check
            (music / "e.mp3").rename(music / "f.mp3")
            yield from sync()
            self.assertEqual(self.on("phone"), ["Swing/a.mp3", "f.mp3"])
            choice = get_choice(backend.load_config(), "phone", "Music")
            self.assertFalse(choice.has("Swing/y.mp3"))
        self.run_app(steps)

    def test_a_phone_with_only_the_chosen_music(self):
        from noserversync.synclib import get_choice, trash_files
        from sync_master.NoServerSyncGUI import backend

        def steps(window, app):
            yield from self.music(window)
            window.on_add_folder()
            dialog = self.opened[-1]
            dialog.path_entry.set_text(str(self.tmp / "phone" / "Music"))
            dialog.direction.buttons["partial"].set_active(True)
            yield from self.until(lambda: dialog.get_response_enabled("ok"))
            dialog.response("ok")
            yield from self.until(lambda: getattr(window, "files_window", None) and window.files_window.root)
            choose = window.files_window                               # opened to choose, with what the phone has
            chosen = lambda: get_choice(backend.load_config(), "phone", "Music").chosen
            self.assertEqual(chosen(), {"Jazz"})
            items = {}
            def collect(item):
                items[item.path] = item
                for child in item.children:
                    collect(child)
            collect(choose.root)
            states = lambda *paths: [items[path].state for path in paths]
            self.assertEqual(states(".", "Jazz", "Jazz/a.mp3", "Pop", "e.mp3"), [None, True, True, False, False])
            self.assertEqual((choose.root.size, choose.root.chosen, choose.root.to_copy), (31000, 3000, 0))
            checks = {}
            def find(widget):
                if hasattr(widget, "check") and widget.get_mapped():
                    checks[widget.label.get_text()] = widget.check
                child = widget.get_first_child()
                while child:
                    find(child)
                    child = child.get_next_sibling()
            yield 200
            find(choose.view)
            shown = lambda name: (checks[name].get_active(), checks[name].get_inconsistent())
            self.assertEqual((shown("All of Music"), shown("Jazz"), shown("Pop")), ((False, True), (True, False), (False, False)))
            checks["d.mp3"].emit("activate")                                    # its folder has nothing else
            yield 100
            self.assertEqual((states("Pop/Abba", "Pop"), choose.choice.chosen), ([True, None], {"Jazz", "Pop/Abba"}))
            self.assertEqual((shown("Abba"), shown("Pop")), ((True, False), (False, True)))
            checks["a.mp3"].emit("activate")
            self.assertEqual((states("Jazz"), choose.choice.left_out), ([None], {"Jazz/a.mp3"}))
            self.assertEqual((choose.root.to_copy, choose.root.to_take_off), (8000, 1000))
            self.assertRegex(choose.status.get_text(), "10.0.kB chosen of 31.0.kB · 8.0.kB to copy · 1.0.kB to take off")
            choose.toggle(items["Jazz"]), choose.toggle(items["Jazz"])          # part, all, nothing
            self.assertEqual((states("Jazz"), choose.choice.left_out), ([False], set()))
            choose.toggle(items["Jazz/b.mp3"])
            choose.search.set_text("abba")
            yield from self.until(lambda: choose.tree.get_n_items() == 4)
            choose.search.set_text("")
            choose.save_button.emit("clicked")
            self.assertEqual(chosen(), {"Jazz/b.mp3", "Pop/Abba"})
            yield 200
            yield from self.check_folders(window)
            row = self.rows(window.folders_list)[0].row_data
            self.assertRegex(row["size_label"].get_text(), r"3.0.kB of 31.0.kB ← Sync 8.0.kB \| 267% new \| 1.0.kB to take off")
            window._open_sync_for_folder("Music")
            sync = window.sync_window
            self.assertEqual([root.name for root in sync.roots],
                             ["New on pc", "Not chosen for phone, kept on pc"])
            sync.accept_undecided()
            sync.confirm()
            self.assertRegex(sync.confirm_dialog.get_body(), "Take 1 file .1.0.kB. off phone: on pc they stay")
            sync.confirm_dialog.response("sync")
            yield from self.until(lambda: "Music" in window._just_synced_folders)
            self.assertEqual((self.on("phone"), len(self.on("pc")), trash_files()), (["Jazz/b.mp3", "Pop/Abba/d.mp3"], 5, []))
            # deleted on the phone, one of them to have again; and a new one there
            (self.tmp / "phone/Music/Jazz/b.mp3").unlink(), (self.tmp / "phone/Music/Pop/Abba/d.mp3").unlink()
            (self.tmp / "phone/Music/mine.mp3").write_bytes(b"x")
            yield from self.check_folders(window)
            window._open_sync_for_folder("Music")
            sync = window.sync_window
            self.assertEqual([root.name for root in sync.roots],
                             ["New on phone", "Deleted on phone, kept on pc"])
            sync.accept_undecided()                                             # all that was there: maybe the wrong phone
            self.assertEqual([root.decision_text for root in sync.roots], ["Add", "Undecided"])
            yield 100
            sync.selection.select_all()
            sync.decide_selected("do")
            self.assertEqual(sync.roots[1].decision_text, "Not chosen any more")
            self.choose_file(sync, "d.mp3")
            sync.decide_selected("restore")
            sync.execute()
            yield from self.until(lambda: "Music" in window._just_synced_folders and not sync.get_visible())
            self.assertEqual((self.on("phone"), len(self.on("pc"))), (["Pop/Abba/d.mp3", "mine.mp3"], 6))
            self.assertEqual(chosen(), {"Pop/Abba", "mine.mp3"})                # saved in config.yml
            yield from self.check_folders(window)
            self.assertFalse(window._folder_sync_cache["Music"]["has_changes"])
        self.run_app(steps)

    def test_changing_a_folder_to_chosen_files(self):
        from noserversync.synclib import Rename, get_choice, set_choice, Choice, BIDIRECTIONAL, PARTIAL
        from sync_master.NoServerSyncGUI import backend
        from sync_master.NoServerSyncGUI.rename_window import RenameWindow

        def steps(window, app):
            yield from self.music(window)
            backend.add_folder(window.get_config(), "phone", str(self.tmp / "phone/Music"), "bidirectional", [], {},
                               main_path=str(self.tmp / "pc/Music"))
            window.refresh_all()
            yield 200
            row = lambda: self.rows(window.folders_list)[0].row_data
            self.assertIn("files_button", row())
            row()["settings_button"].emit("clicked")
            settings = window.folder_settings_dialog
            self.assertTrue(settings.files_button.get_visible())
            phone = self.tmp / "phone"
            phone.rename(self.tmp / "away")                     # never synced and not there: its files are not known
            direction = lambda: backend.folder_direction(backend.load_config(), "phone", "Music")
            with mock.patch.object(window, "_tell") as told:
                settings.direction.buttons["partial"].set_active(True)
                yield from self.until(lambda: told.called)
            self.assertEqual((direction(), settings.direction.direction), (BIDIRECTIONAL, BIDIRECTIONAL))
            (self.tmp / "away").rename(phone)
            settings.direction.buttons["partial"].set_active(True)
            yield from self.until(lambda: direction() == PARTIAL)
            self.assertEqual((direction(), get_choice(backend.load_config(), "phone", "Music").chosen), (PARTIAL, {"Jazz"}))
            settings.force_close()
            yield 300
            yield from self.check_folders(window)
            self.assertFalse(window._folder_sync_cache["Music"]["has_changes"])     # nothing changes until something is chosen
            # a new name given by the app is still chosen; one given by the user has to be ticked
            renaming = RenameWindow(window, window.get_config(), "Music", "phone", [Rename("pc", "Jazz", "Swing")], lambda count: None)
            renaming.present()
            renaming.rename()
            yield from self.until(lambda: get_choice(backend.load_config(), "phone", "Music").chosen == {"Swing"})
            # one that the user renames is followed too; one that is really gone is told
            (self.tmp / "pc/Music/Swing").rename(self.tmp / "pc/Music/Jazz")
            config = window.get_config()
            set_choice(config, "phone", "Music", Choice(["Swing", "Rock"]))
            backend.save_config_debug(config)
            (self.tmp / "pc/Music/Jazz").rename(self.tmp / "pc/Music/Bebop")
            (self.tmp / "phone/Music/Jazz").rename(self.tmp / "phone/Music/Swing")
            for name in ("a.mp3", "b.mp3"):     # as after syncing that name
                record = backend.synclib._read_record("pc", "phone", "Music", backend.DEVICES_DEFAULT_PATH)
                record[f"Swing/{name}"] = record.pop(f"Jazz/{name}")
                backend.synclib._write_record("pc", "phone", "Music", record, backend.DEVICES_DEFAULT_PATH)
            window.refresh_folders()
            yield 100
            row()["files_button"].emit("clicked")
            choose = window.files_window
            yield from self.until(lambda: choose.root)
            self.assertIn("any more: Rock.", choose.missing.get_text())
            self.assertEqual((choose.choice.chosen, choose.root.to_copy, choose.root.to_take_off), ({"Bebop"}, 0, 0))
            self.assertIn("2 files renamed on pc are still ticked", choose.renamed.get_text())
            self.assertTrue(choose.missing.get_visible())
            choose.free = 0
            choose.toggle(choose.root)
            self.assertIn("does not fit", choose.status.get_text())
            choose.cancel_button.emit("clicked")
            self.assertEqual(get_choice(backend.load_config(), "phone", "Music").chosen, {"Swing", "Rock"})
            yield from self.check_folders(window)
            self.assertIn("2 files to rename: nothing to copy", row()["size_label"].get_tooltip_text())
            window._open_sync_for_folder("Music")
            sync = window.sync_window
            self.assertEqual([root.name for root in sync.roots], ["Renamed or moved on pc"])
            self.choose_file(sync, "a.mp3")
            yield 300
            self.assertNotIn("not there", sync.detail_info.get_text())          # there it has the old name
            texts = []
            def find(widget):
                if isinstance(widget, type(sync.status)):
                    texts.append(widget.get_text())
                child = widget.get_first_child()
                while child:
                    find(child)
                    child = child.get_next_sibling()
            find(sync.view)
            self.assertIn("a.mp3  (it was Swing/a.mp3)", texts)
            sync.accept_undecided()
            sync.confirm()
            self.assertIn("Rename 2 files on phone, as on pc", sync.confirm_dialog.get_body())
            before = (self.tmp / "phone/Music/Swing/a.mp3").stat().st_ino
            sync.confirm_dialog.response("sync")
            yield from self.until(lambda: "Music" in window._just_synced_folders)
            self.assertEqual((self.tmp / "phone/Music/Bebop/a.mp3").stat().st_ino, before)      # the same file
            self.assertEqual(get_choice(backend.load_config(), "phone", "Music").chosen, {"Bebop", "Rock"})
            yield 50
        self.run_app(steps)

    def test_restoring_from_the_trash(self):
        from noserversync.synclib import classify_linked_files, do_sync
        pc, usb = self.tmp / "pc" / "Notes", self.tmp / "u1" / "Notes"

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            def sync():
                config = window.get_config()
                do_sync(config, "u1", "Notes", classify_linked_files(config, "u1", "Notes"), "pc")
                time.sleep(0.02)
            for text in ("one", "two!", "three"):
                (pc / "a.md").write_text(text)
                sync()
            (pc / "u1.md").unlink()
            sync()
            self.select_device(window, "u1")
            yield 100
            yield from self.check_folders(window)
            self.assertFalse(window._folder_sync_cache["Notes"]["has_changes"])

            app.activate_action("settings", None)
            yield 200
            app.settings_window.restore.emit("clicked")
            trash = app.settings_window.trash_window
            rows = lambda: [trash.tree.get_item(i).get_item() for i in range(trash.tree.get_n_items())]
            shown = lambda: [(row.kept.path, row.kept.size) for row in rows() if row.kept]
            choose = lambda *wanted: (trash.selection.unselect_all(), [
                trash.selection.select_item(i, False) for i, row in enumerate(rows())
                if row.kept and (row.kept.path, row.kept.size) in wanted])
            self.assertCountEqual(shown(), [("u1.md", 2), ("a.md", 4), ("a.md", 3)])
            self.assertFalse(trash.restore_button.get_sensitive())
            choose(("a.md", 4), ("a.md", 3))                                    # two versions of one file
            self.assertFalse(trash.restore_button.get_sensitive())
            trash.search.set_text("U1.md notes")
            yield from self.until(lambda: len(shown()) == 1)
            self.assertEqual(trash.selected(), [])                              # nothing hidden stays chosen
            trash.search.set_text("")
            yield from self.until(lambda: len(shown()) == 3)
            choose(("a.md", 3), ("u1.md", 2))
            trash.restore_button.emit("clicked")
            self.assertEqual(trash.status.get_text(), "2 files restored.")
            self.assertEqual(((usb / "a.md").read_text(), (usb / "u1.md").read_text()), ("one", "u1"))
            self.assertIn(("a.md", 5), shown())                                 # what was there is in the trash
            self.assertEqual(window._folder_sync_cache, {})                     # the check no longer holds

            (usb / "u1.md").unlink()
            (usb / "u1.md").mkdir()                                             # one cannot be, the other can
            choose(("u1.md", 2), ("a.md", 4))
            trash.restore_button.emit("clicked")
            self.assertIn("1 file restored. 1 could not be: u1.md: u1.md is a folder now", trash.status.get_text())
            self.assertEqual((usb / "a.md").read_text(), "two!")
            trash.restoring = True
            trash.close()
            self.assertTrue(trash.get_visible())                                # not while it restores
            trash.restoring = False
            trash.close()
            app.settings_window.close()
            yield 100
        self.run_app(steps)
        log = (self.tmp / "xdg-state" / "automatall" / "sync_master" / "sync-master.log").read_text()
        self.assertIn("restored u1.md in Notes on u1", log)
        self.assertIn("u1.md in Notes on u1 could not be restored", log)

    def test_the_window_takes_folders_with_different_names(self):
        import sync_master.NoServerSyncGUI.main_window as main_window

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            camera, photos = self.tmp / "u1" / "DCIM" / "Camera", self.tmp / "pc" / "Pixel photos"
            camera.mkdir(parents=True), photos.mkdir()
            self.select_device(window, "u1")
            dialog = main_window.AddFolderDialog(window, "u1", window.get_config())
            dialog.connect("response", window.on_add_folder_response)
            dialog.present()
            dialog.path_entry.set_text(str(camera))
            yield 300
            self.assertFalse(dialog.get_response_enabled("ok"))             # none with that name: to be chosen
            dialog.main_entry.set_text(str(self.tmp / "pc" / "Notes"))
            yield from self.until(lambda: dialog.listed_as.get_visible())
            self.assertIn("“Notes”", dialog.listed_as.get_text())
            dialog.main_entry.set_text(str(photos))
            yield from self.until(lambda: "“Pixel photos”" in dialog.listed_as.get_text()
                                  and dialog.get_response_enabled("ok"))
            dialog.response("ok")
            yield from self.until(lambda: len(self.rows(window.folders_list)) == 2)
            self.assertEqual([r.row_data["name"] for r in self.rows(window.folders_list)], ["Notes", "Pixel photos"])

            dialog = main_window.AddFolderDialog(window, "u1", window.get_config())
            dialog.path_entry.set_text(str(camera))
            dialog.main_entry.set_text(str(self.tmp / "pc" / "Notes"))
            yield from self.until(lambda: "already in the list, as Pixel photos" in dialog.problem.get_text())
            self.assertFalse(dialog.get_response_enabled("ok") or dialog.listed_as.get_visible())
            dialog.main_entry.set_text("")
            dialog.path_entry.set_text(str(self.tmp / "u1" / "Notes"))      # the same name: nothing to say
            yield from self.until(lambda: dialog.get_response_enabled("ok"))
            self.assertFalse(dialog.listed_as.get_visible())
            dialog.destroy()

            # one only the device has, set up on the main one with a folder called in another way
            (self.tmp / "u1" / "Ebooks").mkdir()
            (self.tmp / "pc" / "Books").mkdir()
            from sync_master.NoServerSyncGUI import backend
            backend.track_folder(window.get_config(), "u1", str(self.tmp / "u1" / "Ebooks"))
            row = {"missing_on": "pc", "name": "Ebooks"}
            with mock.patch.object(window, "_tell") as tell:
                window.on_set_up_on_main({**row, "found": str(photos)})
                yield from self.until(lambda: tell.called)
                self.assertIn("already in use, as Pixel photos", tell.call_args[0][0])
                window.on_set_up_on_main({**row, "found": str(self.tmp / "pc" / "Books")})
                yield from self.until(lambda: "Ebooks" in window.get_config()["devices"]["pc"]["tracked_folders"])
                self.assertEqual(tell.call_count, 1)
            self.assertEqual(backend.folder_location("pc", "Ebooks")["path"], str(self.tmp / "pc" / "Books"))
        self.run_app(steps)

    def test_pictures_compared_by_size_unless_turned_off(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            for device, text in (("pc", "12345"), ("u1", "54321")):
                (self.tmp / device / "Notes" / "a.jpg").write_text(text)
            self.select_device(window, "u1")
            window.on_folder_settings("Notes")
            yield 200
            dialog = window.folder_settings_dialog
            self.assertTrue(dialog.by_size.get_active())
            dialog.by_size.set_active(False)
            dialog.close()
            yield 300
            window.on_folder_settings("Notes")
            yield 200
            dialog = window.folder_settings_dialog
            self.assertFalse(dialog.by_size.get_active())           # it was saved
            yield from self.check_folders(window)
            checked = window._folder_sync_cache["Notes"]["classified"]
            self.assertEqual(checked["conflict"], {"./a.jpg"})      # they were read
            dialog.by_size.set_active(True)
            self.assertNotIn("Notes", window._folder_sync_cache)    # compared in another way: to check again
            yield from self.check_folders(window)
            self.assertFalse(window._folder_sync_cache["Notes"]["classified"]["conflict"])
            dialog.close()
            yield 200
        self.run_app(steps)

    def test_names_a_device_refuses_are_renamed_if_accepted(self):
        from noserversync.synclib import save_config
        here, there = self.tmp / "pc" / "Notes", self.tmp / "u1" / "Notes"

        def row(window):
            return self.rows(window.folders_list)[0].row_data

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            config = window.get_config()
            config["devices"]["u1"]["type"] = "PHONE"
            save_config(config)
            self.select_device(window, "u1")
            yield from self.check_folders(window)
            self.assertNotIn("rename_button", row(window))
            for name in ('Say "hi".md', "Who?.md", "Why?.md", "Live: Paris/One.md"):
                (here / name).parent.mkdir(exist_ok=True)
                (here / name).write_text(name)
            yield from self.check_folders(window)
            row(window)["rename_button"].emit("clicked")
            asked = window.rename_window
            rows = {r.rename.path: r for r in asked.rows}
            self.assertEqual({path: r.entry.get_text() for path, r in rows.items()}, {
                'Say "hi".md': "Say 'hi'.md", "Who?.md": "Who.md", "Why?.md": "Why.md", "Live: Paris": "Live - Paris"})
            self.assertEqual(asked.rename_button.get_label(), "Rename 4")
            for bad in ("", "  ", "a/b.md", "still?.md", "dot."):
                rows["Who?.md"].entry.set_text(bad)
                self.assertFalse(asked.rename_button.get_sensitive(), bad)
                self.assertTrue(rows["Who?.md"].entry.has_css_class("error"))
            rows["Who?.md"].check.set_active(False)                 # stays as it is, whatever is written
            self.assertTrue(asked.rename_button.get_sensitive())
            rows['Say "hi".md'].entry.set_text("Hello.md")
            (here / "Why.md").write_text("another")                 # made after the check
            self.assertTrue((here / 'Say "hi".md').exists())        # nothing done until accepted
            asked.rename_button.emit("clicked")
            yield from self.until(lambda: not asked.working)
            self.assertEqual({p.name for p in here.iterdir()} - {".device_id"},
                             {"Hello.md", "Who?.md", "Why?.md", "Why.md", "Live - Paris", "pc.md"})
            self.assertEqual((here / "Why.md").read_text(), "another")
            self.assertEqual(asked.status.get_text(), "2 renamed, 1 could not be. Check again to retry.")
            self.assertEqual(rows["Why?.md"].failed.get_text(), "there is already one called Why.md")
            self.assertFalse(asked.rename_button.get_sensitive())
            asked.close_button.emit("clicked")
            yield 100
            self.assertFalse(asked.get_visible())
            self.assertEqual(row(window)["sync_problem"].get_label(), "2 renamed: check again")
            self.assertNotIn("Notes", window._folder_sync_cache)    # the old check cannot be synced

            yield from self.check_folders(window)
            checked = window._folder_sync_cache["Notes"]["classified"]
            self.assertEqual(sorted(checked.refused), ["./Who?.md", "./Why?.md"])
            self.assertIn("./Hello.md", checked[("new", "pc")])
            row(window)["rename_button"].emit("clicked")
            asked = window.rename_window
            asked.working = True
            asked.close()
            self.assertTrue(asked.get_visible())                    # not while it renames
            asked.working = False
            asked.rename_button.emit("clicked")
            yield from self.until(lambda: not asked.get_visible())  # all done: closes by itself
            yield from self.check_folders(window)
            self.assertNotIn("rename_button", row(window))
            self.assertIn("sync_button", row(window))
            self.assertEqual([p.name for p in there.iterdir() if "?" in p.name], [])
        self.run_app(steps)

    def test_programs_coming_from_a_device_are_pointed_out(self):
        from noserversync.synclib import classify_linked_files
        from sync_master.NoServerSyncGUI.sync_window import DO, SKIP, SyncWindow

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            (self.tmp / "u1" / "Notes" / "install.sh").write_text("x")
            (self.tmp / "pc" / "Notes" / "mine.sh").write_text("x")             # going there: yours already
            config = window.get_config()
            checked = classify_linked_files(config, "u1", "Notes")
            checked.refused["./what?.md"] = "u1 cannot have it"
            sync = SyncWindow(window, config, "u1", "Notes", checked, "pc")
            sync.present()
            yield 100
            self.assertEqual(sync.can_run, ["install.sh"])
            texts, waiting = [], [sync.get_child()]
            while waiting:
                widget = waiting.pop()
                if hasattr(widget, "get_label"):
                    texts.append(widget.get_label() or "")
                child = widget.get_first_child()
                while child is not None:
                    waiting.append(child)
                    child = child.get_next_sibling()
            self.assertTrue(any("1 file coming from u1 can run programs: install.sh." in text for text in texts))
            self.assertTrue(any("1 file cannot be copied. what?.md: u1 cannot have it." in text for text in texts))
            sync.accept_undecided()
            for decision, warned in ((DO, True), (SKIP, False)):
                for key in sync.decisions:
                    if key[1].endswith("install.sh"):
                        sync.decisions[key] = decision
                sync.confirm()
                self.assertEqual("can run programs: install.sh" in sync.confirm_dialog.get_body(), warned)
                sync.confirm_dialog.response("cancel")
                yield 50
            sync.close()
        self.run_app(steps)

    def test_plugging_in_and_out_is_noticed(self):
        from sync_master.NoServerSyncGUI import drives

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.select_device(window, "u1")
            yield 100
            looks = []
            with mock.patch.object(window, "refresh_folders", lambda: looks.append(1)):
                self.monitor.emit("mount-added", None)
                yield 200
                self.assertEqual(looks, [])                                     # nothing changed for them
                (self.tmp / "u1").rename(self.tmp / "unplugged")
                self.monitor.emit("mount-removed", None)
                yield from self.until(lambda: not self.device_row(window, "u1")["connected"])
                self.assertEqual(looks, [1])
                self.assertFalse(window.btn_check.get_sensitive())
                (self.tmp / "unplugged").rename(self.tmp / "u1")
                self.monitor.emit("mount-added", None)
                yield from self.until(lambda: self.device_row(window, "u1")["connected"])
                self.assertEqual(looks, [1, 1])
        with mock.patch.object(drives, "LOOK_AFTER", (30, 90)):
            self.run_app(steps)

    def test_what_is_plugged_in_is_offered(self):
        from sync_master.NoServerSyncGUI import drives
        stick = {"name": "usb <b>1</b> & co", "path": str(self.usb), "type": "USB"}
        phone = {"name": "Pixel", "path": str(self.tmp), "type": "PHONE"}
        offered = lambda dialog: [row.get_title() for row in dialog.place_rows]

        def steps(window, app):
            window.on_add_device()
            dialog = self.opened[-1]
            self.assertFalse(dialog.places_group.get_visible())
            with mock.patch.object(drives, "mounted", lambda: [stick, phone]):
                window.on_drives_changed()                                      # plugged in with the dialog open
                self.assertEqual(offered(dialog), [stick["name"], "Pixel"])
                dialog.place_rows[1].emit("activated")
                self.assertEqual(dialog.name_entry.get_text(), "Pixel")
                dialog.place_rows[0].emit("activated")                          # another one: its name too
                self.assertEqual(dialog.get_values(), {"device_name": "usb <b>1< b> & co",
                                                       "mount_path": str(self.usb), "device_type": "USB",
                                                       "set_as_main": False, "direction": "bidirectional"})
                dialog.name_entry.set_text("my stick")
                dialog.place_rows[0].emit("activated")
                self.assertEqual(dialog.name_entry.get_text(), "my stick")      # a name written is kept
                dialog.response("ok")
                yield 200
                window.on_drives_changed()                                      # the dialog is gone
                window.on_add_device()
                self.assertEqual(offered(self.opened[-1]), ["Pixel"])           # the stick is a device now
                self.opened[-1].response("cancel")
                yield 100
            with mock.patch.object(drives, "mounted", side_effect=RuntimeError("no desktop")):
                window.on_add_device()                                          # it can still be written
                self.assertEqual(offered(self.opened[-1]), [])
                self.opened[-1].response("cancel")
                yield 100
        self.assertEqual(self.run_app(steps)["devices"]["my stick"]["path"], str(self.usb))

    def add_folders(self, window, device, *names):
        from sync_master.NoServerSyncGUI import backend
        for name in names:
            for place in ("pc", device):
                (self.tmp / place / name).mkdir()
            backend.add_folder(window.get_config(), device, str(self.tmp / device / name), "bidirectional", [], {},
                               main_path=str(self.tmp / "pc" / name))

    def focus_in(self, window, listbox):
        """(name of the row with the keyboard focus, which of its parts), (None, None) if it is elsewhere"""
        focus = window.get_focus()
        for row in self.rows(listbox):
            if focus is not None and (focus is row or focus.is_ancestor(row)):
                parts = [key for key, w in row.row_data.items() if hasattr(w, "is_ancestor")
                         and (focus is w or focus.is_ancestor(w))]
                return row.row_data["name"], parts[0] if parts else None
        return None, None

    def test_refreshing_folders_replaces_only_what_changed(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.add_folders(window, "u1", "Art", "Zoo")
            self.select_device(window, "u1")
            yield 100
            folders, by_name = window.folders_list, lambda: {r.row_data["name"]: r for r in self.rows(window.folders_list)}
            before = by_name()
            self.assertEqual(list(before), ["Art", "Notes", "Zoo"])
            before["Notes"].row_data["settings_button"].grab_focus()
            folders.select_row(before["Notes"])
            window.refresh_folders()
            self.assertEqual(by_name(), before)                                 # the very same rows
            self.assertEqual(self.focus_in(window, folders), ("Notes", "settings_button"))

            yield from self.check_folders(window)                               # the row goes through a check
            after = by_name()
            self.assertIn("sync_button", after["Notes"].row_data)
            self.assertIsNot(after["Notes"], before["Notes"])
            self.assertEqual(self.focus_in(window, folders), ("Notes", "settings_button"))
            self.assertIs(folders.get_selected_row(), after["Notes"])
            self.assertEqual(window._selected_folder, "Notes")

            box = after["Art"].row_data["check_button"]                         # unticked with the keyboard
            box.grab_focus()
            box.set_active(False)
            yield from self.until(lambda: by_name()["Art"] is not after["Art"])
            self.assertEqual(self.focus_in(window, folders), ("Art", "check_button"))
            self.assertFalse(by_name()["Art"].row_data["check_button"].get_active())
            self.assertIs(by_name()["Notes"], after["Notes"])

            after["Notes"].row_data["sync_button"].grab_focus()                 # a button that is gone after it
            window._on_folder_synced("Notes")
            self.assertNotIn("sync_button", by_name()["Notes"].row_data)
            self.assertEqual(self.focus_in(window, folders), ("Notes", None))   # the row itself

            self.add_folders(window, "u1", "Mid")                               # in its place, the others untouched
            kept = by_name()
            window.refresh_folders()
            self.assertEqual(list(by_name()), ["Art", "Mid", "Notes", "Zoo"])
            self.assertTrue(all(by_name()[name] is row for name, row in kept.items()))
            self.assertEqual(self.focus_in(window, folders), ("Notes", None))

            from sync_master.NoServerSyncGUI import backend
            for name, neighbour in (("Zoo", "Notes"), ("Art", "Mid")):          # the last one, and the first
                by_name()[name].row_data["remove_button"].grab_focus()
                backend.untrack_folder(window.get_config(), "u1", name)
                window.refresh_folders()
                self.assertEqual(self.focus_in(window, folders), (neighbour, None))
            for name in ("Mid", "Notes"):
                backend.untrack_folder(window.get_config(), "u1", name)
            window.refresh_folders()
            self.assertEqual(by_name(), {})
        self.run_app(steps)

    def test_a_refresh_leaves_the_focus_elsewhere_alone(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.select_device(window, "u1")
            yield 100
            window.btn_check.grab_focus()
            focus = window.get_focus()
            window._just_synced_folders.add("Notes")                            # the row is replaced
            window.refresh_folders()
            self.assertIs(window.get_focus(), focus)
        self.run_app(steps)

    def test_progress_is_shown_in_the_rows_kept(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.select_device(window, "u1")
            yield 100
            window._checking_folders = {"Notes"}
            window.refresh_folders()
            bar = self.rows(window.folders_list)[0].row_data["progress_bar"]
            window.refresh_folders()
            text = self.rows(window.folders_list)[0].row_data["progress_text"]
            self.assertEqual(text.get_text(), "Waiting for its turn")
            window._show_progress(window._check_number, "Notes", CheckProgress(2, "reading", "u1", 50, 100))
            self.assertIs(self.rows(window.folders_list)[0].row_data["progress_bar"], bar)
            self.assertEqual((bar.get_fraction(), text.get_text()),
                             (0.5, "Step 2 of 3 · Reading u1 · 50 of about 100 files"))
            window._show_progress(window._check_number - 1, "Notes", CheckProgress(3, "comparing", "", 1, 1))
            self.assertEqual(bar.get_fraction(), 0.5)                           # of an earlier check
            window.folders_list.remove(self.rows(window.folders_list)[0])       # another row, as when it is refreshed
            window.refresh_folders()
            self.assertEqual(self.rows(window.folders_list)[0].row_data["progress_bar"].get_fraction(), 0.5)
        from noserversync.synclib import CheckProgress
        self.run_app(steps)

    def test_a_check_says_each_step(self):
        from sync_master.NoServerSyncGUI import main_window
        told, show = [], main_window.show_progress

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.select_device(window, "u1")
            yield 100
            with mock.patch.object(main_window, "show_progress", lambda row, now: (show(row, now), told.append(
                    row["progress_text"].get_text()))):
                window.run_check_diff()
                yield from self.until(lambda: window._folder_sync_cache)
            self.assertNotIn("error", window._folder_sync_cache["Notes"])
        self.run_app(steps)
        steps_told = [text.split(" · ")[:2] for text in told if text.startswith("Step")]
        self.assertEqual([step for i, step in enumerate(steps_told) if i == 0 or step != steps_told[i - 1]],
                         [["Step 1 of 3", "Reading pc"], ["Step 2 of 3", "Reading u1"], ["Step 3 of 3", "Comparing"]])

    def test_progress_in_words(self):
        from noserversync.synclib import CheckProgress
        from sync_master.NoServerSyncGUI.main_window import progress_text, time_left
        for progress, text in (
                (CheckProgress(1, "reading", "pc", 1234), "Step 1 of 3 · Reading pc · 1\u202f234 files"),
                (CheckProgress(1, "reading", "pc", 7, 7), "Step 1 of 3 · Reading pc · 7 files"),
                (CheckProgress(2, "reading", "u1", 1000, 3000, seconds_left=125),
                 "Step 2 of 3 · Reading u1 · 1\u202f000 of about 3\u202f000 files · about 2 min left"),
                (CheckProgress(3, "comparing", "", 5, 9), "Step 3 of 3 · Comparing · 5 of 9 files"),
                (CheckProgress(3, "comparing", "", 9, 9, seconds_left=0), "Step 3 of 3 · Comparing · 9 of 9 files")):
            self.assertEqual(progress_text(progress), text)
        text = progress_text(CheckProgress(3, "comparing", "", 5, 9, 10 ** 9, 2 * 10 ** 9)).replace("\u00a0", " ").replace(",0 GB", ".0 GB")
        self.assertIn("5 of 9 files, 1.0 GB of 2.0 GB", text)
        self.assertEqual([time_left(s) for s in (3, 12, 41, 58, 89, 3590, 5400)],
                         ["a few seconds left", "about 20 s left", "about 50 s left", "about 1 min left",
                          "about 1 min left", "about 1 h 0 min left", "about 1 h 30 min left"])

    def test_the_same_folder_on_another_device_is_another_row(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1", "u2")
            for name in ("u1", "u2"):
                self.select_device(window, name)
                yield 100
                row = self.rows(window.folders_list)[0].row_data
                self.assertEqual(list(row["locations"]), ["pc", name])
                self.assertIn(f"with {name} ", row["remove_button"].get_tooltip_text())
        self.run_app(steps)

    def test_the_device_list_keeps_the_focus(self):
        def steps(window, app):
            yield from self.two_with_notes(window, "u1", "u2")
            row = lambda name: [r for r in self.rows(window.devices_list) if r.row_data["name"] == name][0]
            main, other = row("pc"), row("u2")
            row("u1").grab_focus()
            self.select_device(window, "u1")                                    # as the arrow keys do
            yield 100
            self.assertEqual(self.focus_in(window, window.devices_list), ("u1", None))
            row("u1").row_data["remove_button"].grab_focus()
            (self.tmp / "u1").rename(self.tmp / "unplugged")
            window.refresh_devices()
            self.assertEqual(self.focus_in(window, window.devices_list), ("u1", "remove_button"))
            self.assertIs(window.devices_list.get_selected_row(), row("u1"))
            self.assertIs(row("pc"), main)
            self.assertIs(row("u2"), other)
            self.assertEqual(window._selected_device, "u1")
            from noserversync.synclib import set_main_device
            from sync_master.NoServerSyncGUI import backend
            backend.save_config_debug(set_main_device(window.get_config(), "u2"))    # config.yml edited by hand
            window.refresh_all()
            self.assertEqual([r.row_data["name"] for r in self.rows(window.devices_list)], ["u2", "pc", "u1"])
            self.assertFalse(row("u2").get_selectable())
            self.assertTrue(row("pc").get_selectable())
        self.run_app(steps)

    def test_failures_are_listed_and_retried(self):
        if os.geteuid() == 0:
            self.skipTest("root writes everything")
        from sync_master.NoServerSyncGUI import sync_window
        opened, target = [], self.tmp / "u1" / "Notes"

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.select_device(window, "u1")
            yield 100
            yield from self.check_folders(window)
            with mock.patch.object(sync_window.SyncWindow, "present", lambda w: (opened.append(w), super(
                    sync_window.SyncWindow, w).present())[0]):
                window._open_sync_for_folder("Notes")
            sync = opened[0]
            yield 200
            sync.accept_undecided()
            target.chmod(0o555)
            sync.confirm()
            self.assertIn("Copy 1 file (2 bytes) from pc to u1", sync.confirm_dialog.get_body())
            sync.confirm_dialog.response("sync")
            yield from self.until(lambda: sync.failed)
            self.assertIn("pc.md: Permission denied", sync.diff_view.get_buffer().get_property("text"))
            self.assertEqual((sync.status.get_text(), sync.btn_do_sync.get_label()), ("1 file synced, 1 failed", "Retry"))
            self.assertEqual(window._just_synced_folders, set())
            sync.close()
            yield 100
            row = self.rows(window.folders_list)[0].row_data
            self.assertEqual(row["sync_problem"].get_label(), "1 file failed: check again")
            target.chmod(0o755)
            sync.confirm()                                                      # Retry
            yield from self.until(lambda: "Notes" in window._just_synced_folders)
            self.assertEqual((target / "pc.md").read_text(), "pc")
        self.run_app(steps)

    def test_closing_while_syncing_stops_after_the_file(self):
        import time as clock
        from noserversync import synclib
        from sync_master.NoServerSyncGUI.sync_window import SyncWindow
        done, real = [], synclib._copy

        def slow(*args):
            clock.sleep(0.5)
            return real(*args)

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            (self.tmp / "pc" / "Notes" / "z.md").write_text("z")
            config = window.get_config()
            sync = SyncWindow(window, config, "u1", "Notes", synclib.classify_linked_files(config, "u1", "Notes"), "pc",
                              on_synced_callback=lambda *a: done.append(a))
            sync.present()
            yield 100
            sync.accept_undecided()
            with mock.patch.object(synclib, "_copy", slow):
                sync.execute()
                yield 200
                sync.close()
                yield 50
                self.assertTrue(sync.get_visible())                             # it waits for the file
                yield from self.until(lambda: done)
            self.assertEqual(done, [("Notes", "Stopped")])
            self.assertEqual(sorted(p.name for p in (self.tmp / "u1" / "Notes").iterdir()), ["pc.md", "u1.md"])
        self.run_app(steps)

    def test_many_deletions_are_not_accepted_by_default(self):
        from noserversync.synclib import DELETE, classify_linked_files, do_sync
        from sync_master.NoServerSyncGUI.sync_window import SyncWindow

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            config = window.get_config()
            do_sync(config, "u1", "Notes", classify_linked_files(config, "u1", "Notes"), "pc")
            for path in (self.tmp / "u1" / "Notes").iterdir():
                path.unlink()
            sync = SyncWindow(window, config, "u1", "Notes", classify_linked_files(config, "u1", "Notes"), "pc")
            sync.present()
            yield 100
            sync.accept_undecided()
            self.assertEqual(set(sync.decisions.values()), {None})
            self.assertFalse(sync.btn_do_sync.get_sensitive())
            sync.selection.select_all()
            sync.decide_selected("do")
            self.assertTrue(sync.btn_do_sync.get_sensitive())
            self.assertEqual({key for key, _ in sync.decisions}, {(DELETE, "u1")})
            sync.close()
        self.run_app(steps)

    def test_another_device_at_the_same_place(self):
        from noserversync.synclib import DEVICE_ID_FILENAME

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            (self.tmp / "u1" / DEVICE_ID_FILENAME).unlink()
            self.select_device(window, "u1")
            yield 100
            yield from self.check_folders(window)
            row = self.rows(window.folders_list)[0].row_data
            self.assertIn("is not the 'u1'", row["check_error"].get_tooltip_text())
            row["accept_button"].emit("clicked")
            yield 100
            window.confirm_dialog.response("yes")
            yield 100
            yield from self.check_folders(window)
            self.assertTrue(window._folder_sync_cache["Notes"]["has_changes"])
        self.run_app(steps)

    def test_a_damaged_configuration_is_said_and_restored(self):
        from noserversync.synclib import CONFIG_PATH
        data = self.tmp / "xdg" / "automatall" / "sync_master"

        def first(window, app):
            yield from self.add_device(window, "laptop", "/tmp", True, use_chooser=False)
        self.run_app(first)
        (data / CONFIG_PATH).write_text("devices: [unclosed")

        def second(window, app):
            self.assertIn("is damaged", app.config_dialog.get_body())
            app.config_dialog.response("restore")
            yield 500
            self.assertIsNotNone(app.window)
            self.assertTrue(app.window.get_visible())
        self.assertEqual(sorted(self.run_app(second)["devices"]), ["laptop"])

    def test_many_folders_fit_in_the_window(self):
        import time as clock
        from gi.repository import Gtk
        from sync_master.NoServerSyncGUI import backend

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            for i in range(40):
                for name in ("pc", "u1"):
                    (self.tmp / name / f"F{i}").mkdir()
                backend.add_folder(window.get_config(), "u1", str(self.tmp / "u1" / f"F{i}"), "bidirectional", [], {},
                                   main_path=str(self.tmp / "pc" / f"F{i}"))
            self.select_device(window, "u1")
            yield 200
            self.assertEqual(len(self.rows(window.folders_list)), 41)
            self.assertLess(window.measure(Gtk.Orientation.VERTICAL, -1)[0], 700)
            started = clock.monotonic()
            window.refresh_folders()
            self.assertLess(clock.monotonic() - started, 0.5)
        self.run_app(steps)

    def test_the_trash_is_shown_and_emptied(self):
        def steps(window, app):
            yield from self.add_device(window, "laptop", "/tmp", True, use_chooser=False)
            kept = Path("DEVICES/.trash/usb/Notes/2020-01-01 10-00-00/a.md")
            kept.parent.mkdir(parents=True)
            kept.write_text("12345")
            app.activate_action("settings", None)
            yield 200
            settings = app.settings_window
            self.assertIn("1 file, 5 bytes", settings.descriptions["trash"].get_text())
            settings.empty_old.emit("clicked")
            yield 100
            settings.confirm_dialog.response("yes")
            yield 100
            self.assertFalse(kept.exists())
            self.assertFalse(settings.empty_all.get_sensitive())
            settings.close()
        self.run_app(steps)

    def test_a_newer_version_is_shown_until_dismissed_or_switched_off(self):
        from sync_master.NoServerSyncGUI import updates
        self.fetch.side_effect = None
        self.fetch.return_value = b'{"tag_name": "v99.0.0"}'

        def steps(window, app):
            yield from self.until(lambda: window.update_bar.get_visible())
            self.assertIn("99.0.0 is available", window.update_label.get_text())
            window.check_updates()                              # already asked today
            yield 100
            self.assertEqual(self.fetch.call_count, 1)
            window.update_dismiss.emit("clicked")
            self.assertFalse(window.update_bar.get_visible())
            self.fetch.return_value = b'{"tag_name": "v99.1.0"}'
            app.activate_action("settings", None)
            yield 200
            settings = app.settings_window
            settings.check_now.emit("clicked")
            yield from self.until(lambda: settings.status.get_text() == "Version 99.1.0 is available.")
            self.assertTrue(window.update_bar.get_visible())    # another version: shown again
            settings.updates_switch.set_active(False)
            self.assertFalse(window.update_bar.get_visible())
            window._change_gui_config(updates_checked_at=0)
            window.check_updates()
            yield 100
            self.assertEqual(self.fetch.call_count, 2)          # switched off: not asked
            self.fetch.side_effect = OSError("offline")
            settings.check_now.emit("clicked")
            yield from self.until(lambda: "offline" in settings.status.get_text())
            settings.close()
        with mock.patch.object(updates, "app_version", lambda: "0.2.0"):
            self.run_app(steps)

    def test_a_big_trash_asks_what_to_do(self):
        def put(date, size):
            path = Path(f"DEVICES/.trash/usb/Notes/{date} 10-00-00/{size}.bin")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x" * size)
            return path

        def steps(window, app):
            import time as clock
            yield 200
            self.assertIsNone(window.trash_dialog)
            window.set_trash_limit(1000)
            old, new = put("2020-01-01", 800), put(clock.strftime("%Y-%m-%d"), 700)
            window._on_folder_synced("Notes")                       # after a sync
            yield from self.until(lambda: window.trash_dialog)
            self.assertIn("800 bytes has been there for more than 30 days", window.trash_dialog.get_body())
            window.trash_dialog.response("later")
            yield 100
            self.assertTrue(old.exists() and new.exists())
            window.check_trash()                                    # not again and again...
            yield 300
            self.assertIsNone(window.trash_dialog)
            more = put("2020-01-02", 1100)                          # ...until it grew by the limit
            window.check_trash()
            yield from self.until(lambda: window.trash_dialog)
            window.trash_dialog.response("old")
            yield from self.until(lambda: not old.exists() and not more.exists())
            self.assertTrue(new.exists())
            window.check_trash()                                    # under the limit: it starts over
            yield from self.until(lambda: "trash_left_at" not in window._load_gui_config())
            put(clock.strftime("%Y-%m-%d"), 600)
            window.check_trash()
            yield from self.until(lambda: window.trash_dialog)
            self.assertFalse(window.trash_dialog.has_response("old"))       # nothing that old
            window.trash_dialog.response("all")
            yield from self.until(lambda: not new.exists())
            app.activate_action("settings", None)
            yield 200
            app.settings_window.trash_limit.set_value(0)
            self.assertEqual(window.trash_limit(), 0)
            app.settings_window.close()
            put("2020-01-01", 5000)
            window.check_trash()
            yield 300
            self.assertIsNone(window.trash_dialog)                  # 0: never
        self.run_app(steps)

    def test_dialogs_say_what_is_wrong(self):
        (self.tmp / "main" / "Notes").mkdir(parents=True)

        def steps(window, app):
            yield from self.add_device(window, "computer", str(self.tmp / "main"), True, use_chooser=False)
            window.on_add_device()
            dialog = self.opened[-1]
            for name, path, text in (("", "", "a name"), ("computer", "", "already a device"),
                                     (str(self.usb), str(self.usb), "not a path"), ("usb", "", "where the device")):
                dialog.name_entry.set_text(name)
                dialog.path_entry.set_text(path)
                self.assertIn(text, dialog.problem.get_text())
                self.assertFalse(dialog.get_response_enabled("ok"))
            dialog.response("cancel")
            yield from self.add_device(window, "usb", str(self.usb), False, use_chooser=False)
            window._selected_device = "usb"
            window.on_add_folder()
            dialog = self.opened[-1]
            self.assertIn("not the whole device", dialog.problem.get_text())
            dialog.response("cancel")
            yield 100
        self.run_app(steps)

    def test_folders_and_devices_open_in_the_file_manager(self):
        import sync_master.NoServerSyncGUI.main_window as main_window
        opened = []

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            self.select_device(window, "u1")
            yield 200
            with mock.patch.object(main_window, "open_path", lambda parent, path, folder: opened.append((path, folder))), \
                    mock.patch.object(window, "_tell") as tell:
                row = self.rows(window.folders_list)[0].row_data
                for device in ("pc", "u1"):
                    row["open_buttons"][device].emit("clicked")
                    self.device_row(window, device)["open_button"].emit("clicked")
                yield from self.until(lambda: len(opened) == 4)
                self.assertEqual(opened, [(str(self.tmp / d / f).rstrip("/."), True) for d in ("pc", "u1") for f in ("Notes", "")])
                tell.assert_not_called()
                (self.tmp / "u1").rename(self.tmp / "unplugged")
                self.device_row(window, "u1")["open_button"].emit("clicked")    # before the list knows
                yield from self.until(lambda: tell.called)
                self.assertIn("not there now", tell.call_args[0][0])
                window.refresh_all()
                yield from self.until(lambda: not self.device_row(window, "u1")["open_button"].get_sensitive())
                self.assertFalse(self.rows(window.folders_list)[0].row_data["open_buttons"]["u1"].get_sensitive())
            self.assertEqual(len(opened), 4)
        self.run_app(steps)

    def test_the_direction_of_a_device_goes_to_its_folders(self):
        from sync_master.NoServerSyncGUI import backend

        def steps(window, app):
            yield from self.two_with_notes(window, "u1")
            for name in ("Photos", "Texts"):
                for device in ("pc", "u1"):
                    (self.tmp / device / name).mkdir()
            backend.add_folder(window.get_config(), "u1", str(self.tmp / "u1" / "Texts"), "from_main", [], {},
                               main_path=str(self.tmp / "pc" / "Texts"))
            window.refresh_all()
            self.select_device(window, "u1")
            yield from self.check_folders(window)
            window.on_device_settings("u1")
            dialog = self.opened[-1]
            self.assertEqual(dialog.direction.direction, "bidirectional")
            self.assertIn("they keep: Texts", dialog.follow.get_text())
            dialog.direction.buttons["to_main"].set_active(True)
            self.assertIn("change too: Notes.", dialog.follow.get_text())
            dialog.response("ok")
            yield from self.until(lambda: window.get_config()["devices"]["u1"].get("direction") == "to_main")
            yield 200
            self.assertEqual(backend.folder_directions(window.get_config(), "u1"), {"Notes": "to_main", "Texts": "from_main"})
            self.assertEqual(window._folder_sync_cache, {})                 # it was found for the earlier direction
            window.on_add_folder()                                          # a new one starts with it
            dialog = self.opened[-1]
            self.assertEqual(dialog.direction.direction, "to_main")
            dialog.response("cancel")
            window.on_folder_settings("Notes")
            yield 200
            settings = window.folder_settings_dialog
            self.assertIn("The same as u1", settings.direction_group.get_description())
            settings.direction.buttons["bidirectional"].set_active(True)
            self.assertIn("Its own", settings.direction_group.get_description())
            settings.close()

            window.on_device_settings("pc")                                 # the main one has none
            self.assertIsNone(self.opened[-1].direction)
            self.opened[-1].response("cancel")
            window.on_add_device()
            dialog = self.opened[-1]
            self.assertEqual(dialog.direction.direction, "bidirectional")
            dialog.main_switch.set_active(True)
            self.assertFalse(dialog.direction_card.get_visible())
            dialog.main_switch.set_active(False)
            dialog.name_entry.set_text("Pixel")
            self.assertIn("Pixel", dialog.direction.explanation.get_text() + str(dialog.direction.device))
            dialog.path_entry.set_text(str(self.usb))
            dialog.direction.buttons["from_main"].set_active(True)
            dialog.response("ok")
            yield from self.until(lambda: "Pixel" in window.get_config()["devices"])
            self.assertEqual(backend.device_direction(window.get_config(), "Pixel"), "from_main")
        self.run_app(steps)

    def test_renaming_a_folder(self):
        from sync_master.NoServerSyncGUI import backend

        def steps(window, app):
            yield from self.two_with_notes(window, "u1", "u2")
            self.select_device(window, "u1")
            window._on_folder_toggle_sync("Notes", False)                   # unticked: it stays so
            window.refresh_folders()
            window.on_folder_settings("Notes")
            yield 200
            dialog = window.folder_settings_dialog
            self.assertFalse(dialog.rename_button.get_sensitive())
            for name in ("", "a/b", ".."):
                dialog.name_entry.set_text(name)
                self.assertFalse(dialog.rename_button.get_sensitive(), name)
                self.assertTrue(dialog.name_problem.get_visible())
            dialog.name_entry.set_text("My notes")
            self.assertFalse(dialog.name_problem.get_visible())
            with mock.patch.object(backend.synclib, "rename_folder", side_effect=OSError("disk full")):
                dialog.rename_button.emit("clicked")
                yield from self.until(lambda: dialog.name_problem.get_visible())
            self.assertIn("disk full", dialog.name_problem.get_text())
            self.assertEqual((dialog.folder_name, list(window.get_config()["tracked_folders"])), ("Notes", ["Notes"]))
            dialog.name_entry.set_text("My notes ")
            dialog.name_entry.emit("activate")
            yield from self.until(lambda: dialog.folder_name == "My notes")
            self.assertEqual(dialog.get_title(), "My notes settings")
            dialog.lists["ignored"].add_values("x")                         # saved under the new name
            dialog.direction.buttons["to_main"].set_active(True)
            dialog.close()
            config = window.get_config()
            self.assertEqual(list(config["tracked_folders"]), ["My notes"])
            self.assertEqual(config["tracked_folders"]["My notes"]["ignored"], ["x"])
            self.assertEqual(backend.folder_direction(config, "u1", "My notes"), "to_main")
            self.assertEqual([config["devices"][d]["tracked_folders"] for d in ("pc", "u1", "u2")], [["My notes"]] * 3)
            row, = self.rows(window.folders_list)
            self.assertEqual((row.row_data["name"], row.row_data["subtitle"]),
                             ("My notes", "Shared between pc and u1, where it is Notes"))
            self.assertFalse(row.row_data["check_button"].get_active())
            self.assertTrue((self.tmp / "pc" / "Notes" / "pc.md").exists())
            row.row_data["check_button"].set_active(True)
            yield from self.check_folders(window)
            self.assertIn("classified", window._folder_sync_cache["My notes"])

            for device in ("pc", "u1"):                                     # another folder with the real name
                (self.tmp / device / "work" / "Notes").mkdir(parents=True)
            msg, config = backend.add_folder(window.get_config(), "u1", str(self.tmp / "u1" / "work" / "Notes"),
                                             "bidirectional", [], {}, main_path=str(self.tmp / "pc" / "work" / "Notes"))
            self.assertIn(msg, backend.TRACKED)
            self.assertEqual(sorted(config["tracked_folders"]), ["My notes", "Notes"])
            backend.relocate_folder(config, "u1", "My notes", str(self.tmp / "u1" / "work"))
            self.assertIn("as Notes on pc and work on u1", backend.list_folders(config, [], "u1")[0]["subtitle"])
        self.run_app(steps)

    def test_device_settings(self):
        from sync_master.NoServerSyncGUI import backend, drives
        new_place = self.tmp / "media" / "stick"

        def steps(window, app):
            yield from self.two_with_notes(window, "u1", "u2")
            self.select_device(window, "u1")
            yield from self.check_folders(window)

            def settings(name):
                self.device_row(window, name)["settings_button"].emit("clicked")
                return self.opened[-1]
            dialog = settings("u1")
            self.assertEqual(dialog.get_values(), {"device_name": "u1", "mount_path": str(self.tmp / "u1"),
                                                   "device_type": "USB", "set_as_main": False, "direction": "bidirectional"})
            self.assertTrue(dialog.get_response_enabled("ok"))
            for name, text in (("", "a name"), ("u2", "already a device"), ("a/b", "not a path")):
                dialog.name_entry.set_text(name)
                self.assertIn(text, dialog.problem.get_text())
                self.assertFalse(dialog.get_response_enabled("ok"))
            dialog.response("cancel")
            yield 100
            self.assertIn("u1", window.get_config()["devices"])
            self.assertIn("Notes", window._folder_sync_cache)                   # nothing changed

            new_place.parent.mkdir()
            (self.tmp / "u1").rename(new_place)                                 # mounted at another path
            phone = {"name": "whatever", "path": str(new_place), "type": "DRIVE"}
            with mock.patch.object(drives, "mounted", lambda: [phone]):
                dialog = settings("u1")
                self.assertTrue(dialog.get_response_enabled("ok"))              # unplugged, but its name can change
                self.assertFalse(dialog.moved.get_visible())
                dialog.place_rows[0].emit("activated")
            self.assertEqual((dialog.name_entry.get_text(), dialog.type), ("u1", "USB"))    # only the path
            self.assertTrue(dialog.moved.get_visible())
            dialog.name_entry.set_text("Pixel")
            self.assertEqual(dialog.badge.get_text(), "Pixel")
            dialog.set_type("PHONE")
            with mock.patch.object(window, "_tell") as tell:
                dialog.response("ok")
                yield from self.until(lambda: "Pixel" in window.get_config()["devices"])
                yield 200
                tell.assert_not_called()                                        # the same device: nothing to say
            self.assertEqual(window._selected_device, "Pixel")
            self.assertEqual(self.device_row(window, "Pixel")["subtitle"], f"PHONE — {new_place}")
            self.assertEqual(window._folder_sync_cache, {})
            row, = self.rows(window.folders_list)
            self.assertEqual((row.row_data["name"], row.row_data["problems"]), ("Notes", []))
            yield from self.check_folders(window)
            self.assertIn("classified", window._folder_sync_cache["Notes"])

            dialog = settings("pc")                                             # the main one too
            dialog.name_entry.set_text("laptop")
            (self.tmp / "elsewhere").mkdir()
            dialog.path_entry.set_text(str(self.tmp / "elsewhere"))
            with mock.patch.object(window, "_tell") as tell:
                dialog.response("ok")
                yield from self.until(lambda: tell.called)
                self.assertIn("Not found in", tell.call_args[0][0])
                self.assertIn("Notes", tell.call_args[0][0])
            config = window.get_config()
            self.assertEqual((config["sync"]["main_device"], sorted(config["devices"])), ("laptop", ["Pixel", "laptop", "u2"]))
            self.assertIn("does not exist", self.rows(window.folders_list)[0].row_data["subtitle"])

            with mock.patch.object(window, "_tell") as tell, \
                    mock.patch.object(backend.synclib, "rename_device", side_effect=OSError("disk full")):
                window._change_device("u2", "u3", str(self.tmp / "u2"), "USB", "bidirectional")
                yield from self.until(lambda: tell.called)
                self.assertEqual(tell.call_args[0][0], "u2 was not changed: disk full.")
            self.assertIn("u2", window.get_config()["devices"])
        self.run_app(steps)

    def test_removing_from_the_window(self):
        def steps(window, app):
            yield from self.add_device(window, "laptop", "/tmp", True, use_chooser=False)
            yield from self.add_device(window, "usb", str(self.usb), False, use_chooser=False)
            row = [r for r in self.rows(window.devices_list) if r.row_data["name"] == "usb"][0]
            self.assertNotIn("remove_button", [r for r in self.rows(window.devices_list)
                                               if r.row_data["name"] == "laptop"][0].row_data)
            self.assertEqual(row.row_data["remove_button"].get_icon_name(), "sync-unlink-symbolic")
            row.row_data["remove_button"].emit("clicked")
            yield 200
            window.confirm_dialog.response("yes")
            yield 300

        config = self.run_app(steps)
        self.assertEqual(sorted(config["devices"]), ["laptop"])
        self.assertTrue(self.usb.exists())

    @staticmethod
    def rows(listbox):
        rows, child = [], listbox.get_first_child()
        while child is not None:
            if hasattr(child, "row_data"):
                rows.append(child)
            child = child.get_next_sibling()
        return rows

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
                               lambda parent, path, containing=False, folder=False: opened.append((path, containing))):
            self.run_app(steps)


if __name__ == "__main__":
    unittest.main()
