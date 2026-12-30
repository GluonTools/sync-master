"""Give files and folders names that the other device accepts, if the user agrees."""
import os
from dataclasses import replace

from gi.repository import Gtk, Pango
from noserversync.synclib import name_problem, rename_files

from . import backend, background

SHOWN = 200         # names at a time: each one has its own entry


def problem_of(name):
    """Why this cannot be the new name, or ""."""
    if not name.strip():
        return "a name is needed"
    if "/" in name:
        return "a name cannot have /"
    return name_problem(name, "vfat")       # the strictest: it will do on any device


class Row(Gtk.Box):
    """One name to change: whether to do it, what it is called now, and the new name."""

    def __init__(self, rename, on_changed):
        super().__init__(spacing=12, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        self.rename = rename
        folder, name = os.path.split(rename.path)
        self.check = Gtk.CheckButton(active=True, valign=Gtk.Align.CENTER, tooltip_text="Rename this one")
        self.check.connect("toggled", lambda *_: on_changed())
        self.append(self.check)
        now = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        for text, styles in ((name, []), (f"in {folder}" if folder else "", ["dim-label", "caption"])):
            if text:
                now.append(Gtk.Label(label=text.replace("\n", "↵"), xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                     tooltip_text=text, css_classes=styles))
        self.append(now)
        self.append(Gtk.Label(label="→", css_classes=["dim-label"]))
        self.entry = Gtk.Entry(text=rename.name, hexpand=True, valign=Gtk.Align.CENTER)
        self.entry.connect("changed", lambda *_: on_changed())
        self.append(self.entry)
        self.failed = Gtk.Label(css_classes=["warning"], wrap=True, xalign=0, max_width_chars=30, visible=False)
        self.append(self.failed)

    def problem(self):
        """Why it cannot be done as written, or "". Shown on the entry too."""
        problem = problem_of(self.entry.get_text()) if self.check.get_active() else ""
        (self.entry.add_css_class if problem else self.entry.remove_css_class)("error")
        self.entry.set_tooltip_text(problem or None)
        return problem

    def wanted(self):
        return replace(self.rename, name=self.entry.get_text())


class RenameWindow(Gtk.Window):
    def __init__(self, parent, config, folder, device, renames, on_renamed):
        """`device`: the one that does not accept the names. `on_renamed(count)`: called if any was changed."""
        super().__init__(title=f"Rename in {folder}", transient_for=parent, modal=True,
                         default_width=860, default_height=460)
        self.config, self.folder, self.on_renamed = config, folder, on_renamed
        self.working = False
        self._jobs = background.Jobs()
        self.connect("close-request", lambda *_: self.working)      # until it is said how it went
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
        self.set_child(box)
        where = " and ".join(sorted({rename.device for rename in renames}))
        box.append(Gtk.Label(xalign=0, wrap=True, label=(
            f"{device} does not accept these names. They can be changed on {where}, and then synced. Edit a new name, "
            "or untick what should stay as it is.")))
        box.append(Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"], label=(
            "No file is replaced. Links to a file written inside your notes are not changed, and other devices synced "
            "with this folder will show it as deleted and new.")))
        rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"],
                           valign=Gtk.Align.START)
        self.rows = [Row(rename, self._update) for rename in renames[:SHOWN]]
        self._same_width = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        for row in self.rows:
            self._same_width.add_widget(row.entry)
            rows.append(Gtk.ListBoxRow(child=row, activatable=False, focusable=False))
        box.append(Gtk.ScrolledWindow(child=rows, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.left = len(renames) - len(self.rows)
        footer = Gtk.Box(spacing=12)
        self.status = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=["dim-label"])
        footer.append(self.status)
        self.close_button = Gtk.Button(label="Cancel", valign=Gtk.Align.CENTER)
        self.close_button.connect("clicked", lambda *_: self.close())
        footer.append(self.close_button)
        self.rename_button = Gtk.Button(css_classes=["suggested-action"], valign=Gtk.Align.CENTER)
        self.rename_button.connect("clicked", lambda *_: self.rename())
        footer.append(self.rename_button)
        box.append(footer)
        self._update()

    def _update(self):
        problems = [problem for problem in [row.problem() for row in self.rows] if problem]
        count = sum(row.check.get_active() for row in self.rows)
        self.rename_button.set_label(f"Rename {count}" if count else "Rename")
        self.rename_button.set_sensitive(bool(count) and not problems)
        self.status.set_text(f"To correct, in red: {problems[0]}" if problems else
                             f"{self.left} more after these: check again to see them." if self.left else "")

    def rename(self):
        rows = {row.wanted(): row for row in self.rows if row.check.get_active()}
        self.working = True
        for widget in (self.rename_button, self.close_button, *self.rows):
            widget.set_sensitive(False)
        self.status.set_text("Renaming…")

        def done(result, error):
            self.working = False
            renamed, failed = result or ([], [])
            if renamed:
                backend.save_config_debug(backend.keep_choices(backend.load_config(), self.config, self.folder, renamed=True))
                self.on_renamed(len(renamed))
            if not failed and not error:
                self.close()
                return
            # what is left may be in a folder renamed just now: only a new check knows where it is
            for rename, why in failed:
                rows[rename].failed.set_text(why)
                rows[rename].failed.set_visible(True)
            self.status.set_text(f"Nothing was renamed: {error}" if error else
                                 f"{len(renamed)} renamed, {len(failed)} could not be. Check again to retry.")
            self.close_button.set_label("Close")
            self.close_button.set_sensitive(True)
        self._jobs.run("rename", lambda: rename_files(self.config, self.folder, list(rows)), done)
