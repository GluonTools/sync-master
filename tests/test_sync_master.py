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
        patcher = mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.tmp / "xdg"),
                                               "XDG_CONFIG_HOME": str(self.tmp / "xdg-config")})  # not yours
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

    def two_devices(self):
        from sync_master.NoServerSyncGUI import backend
        self.computer, self.ipad = self.tmp / "SecondMind", self.usb
        (self.computer / "Files" / "Latex documents").mkdir(parents=True)
        (self.computer / "Bayt").mkdir()
        (self.ipad / "Files" / "Latex documents").mkdir(parents=True)
        (self.ipad / "Bayt").mkdir()
        config = backend.load_config()
        _, config = backend.add_device(config, "computer", str(self.computer), "COMPUTER", "bidirectional",
                                       set_as_main=True)
        _, config = backend.add_device(config, "iPad", str(self.ipad), "IPAD", "bidirectional")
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
        from noserversync.synclib import CHANGED, UNCHANGED, classify_linked_files, do_sync, left_out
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
        config = do_sync(config, "iPad", "Bayt", todo, "computer", checked_at=classified.checked_at,
                         skipped=left_out(classified, todo))          # as the sync window does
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
        _, config = backend.add_device(config, "usb", str(self.usb), "USB", "bidirectional")
        msg, _ = backend.add_device(config, "usb", str(self.usb), "USB", "bidirectional")
        self.assertEqual(msg, "Device exists")
        msg, _ = backend.add_device(config, "other", str(self.tmp / "missing"), "USB", "bidirectional")
        self.assertEqual(msg, "Device not connected")


@unittest.skipUnless(GUI, "gui tier: run with `python3 run_tests.py`")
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
            dialog.main_entry.set_text(str(self.tmp / "main" / "Notes"))    # another name: not the same folder
            self.assertFalse(dialog.get_response_enabled("ok"))
            dialog.main_entry.set_text(str(self.tmp / "main" / "Notes" / "Bayt"))
            dialog.response("ok")
            yield 300
            names = [r.row_data["name"] for r in self.rows(window.folders_list)]
            self.assertEqual(names, ["Bayt"])
            self.assertNotIn("missing_on", self.rows(window.folders_list)[0].row_data)

        config = self.run_app(steps)
        self.assertEqual(config["devices"]["computer"]["tracked_folders"], ["Bayt"])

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
            with mock.patch("sync_master.NoServerSyncGUI.dialogs.choose_folder",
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
            entry = dialog.groups["ignored_file_endings"].entry
            entry.set_text(".gz .aux")
            entry.emit("apply")
            dialog.use_chosen("ignored", str(self.tmp / "main" / "Bayt" / "logseq" / "bak"))
            dialog.use_chosen("ignored", str(self.usb))                  # outside the folder: refused
            yield 300
            settings = backend.folder_settings(backend.load_config(), "Bayt")
            self.assertEqual((settings["ignored_file_endings"], settings["ignored"]), ([".gz", ".aux"], ["logseq/bak"]))
            dialog.rows["ignored_file_endings"][0].remove_button.emit("clicked")
            yield 100
            self.assertEqual(backend.folder_settings(backend.load_config(), "Bayt")["ignored_file_endings"], [".aux"])
            self.assertEqual([r.get_title() for r in dialog.rows["ignored_file_endings"]], [".aux"])
            dialog.close()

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
                              on_synced_callback=done.append)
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
            with mock.patch.object(sync_window, "open_path", lambda parent, path, containing=False:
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

    def test_removing_from_the_window(self):
        def steps(window, app):
            yield from self.add_device(window, "laptop", "/tmp", True, use_chooser=False)
            yield from self.add_device(window, "usb", str(self.usb), False, use_chooser=False)
            row = [r for r in self.rows(window.devices_list) if r.row_data["name"] == "usb"][0]
            self.assertNotIn("remove_button", [r for r in self.rows(window.devices_list)
                                               if r.row_data["name"] == "laptop"][0].row_data)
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
                               lambda parent, path, containing=False: opened.append((path, containing))):
            self.run_app(steps)


if __name__ == "__main__":
    unittest.main()
