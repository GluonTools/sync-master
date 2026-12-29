"""Solve a text changed on both devices by hand: the two versions at the sides, and the result, to edit, in the middle.

What is the same is in the result already. Each difference starts with both versions, so that nothing is lost by
overlooking it, and is solved by choosing one, keeping both, or writing in it. Without the version from before the
changes, nobody can know if a line that is on one device only was added there or deleted on the other.
"""
import os
import time

from gi.repository import Gdk, Gtk

from . import texts

MAIN, DEVICE, BOTH, EDITED = "main", "device", "both", "edited"
UNSOLVED = None
UNDO_MAX, UNDO_MAX_CHARACTERS = 500, 20_000_000
TYPING = 1.0            # seconds: what is typed without a longer pause is undone at once

# (device, folder, file) -> (the two texts, the state of the result): kept until synced or the app closes
drafts = {}

GREEN, BLUE, SOLVED = "one-side", "both-sides", "solved"
COLORS = {GREEN: ("rgba(46,194,126,0.20)", "rgba(46,194,126,0.45)"),
          BLUE: ("rgba(53,132,228,0.16)", "rgba(53,132,228,0.38)"),
          SOLVED: ("rgba(119,118,123,0.10)", "rgba(119,118,123,0.28)")}


class Pane:
    """One of the three texts, with the places of the differences in it."""

    def __init__(self, title, style, editable=False):
        self.view = Gtk.TextView(editable=editable, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, vexpand=True,
                                 cursor_visible=editable, left_margin=6, right_margin=6, top_margin=6, bottom_margin=6)
        self.buffer = self.view.get_buffer()
        self.buffer.set_enable_undo(False)      # the window has its own, which knows of the differences
        for name, (color, now) in COLORS.items():
            self.buffer.create_tag(name, paragraph_background=color)
            self.buffer.create_tag(f"{name}-now", paragraph_background=now)
        self.marks = []
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        self.box.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"] + ([style] if style else [])))
        self.box.append(Gtk.Frame(child=Gtk.ScrolledWindow(child=self.view)))

    def text(self):
        return self.buffer.get_text(*self.buffer.get_bounds(), True)

    def load(self, text, places):
        self.buffer.set_text(text)
        for marks in self.marks:
            for mark in marks:
                self.buffer.delete_mark(mark)
        # what is written right after a difference is not in it, except at the end of the text
        self.marks = [(self.buffer.create_mark(None, self.buffer.get_iter_at_offset(start), True),
                       self.buffer.create_mark(None, self.buffer.get_iter_at_offset(end), end < len(text)))
                      for start, end in places]

    def places(self):
        return [tuple(self.buffer.get_iter_at_mark(mark).get_offset() for mark in marks) for marks in self.marks]

    def paint(self, index, tag):
        start, end = (self.buffer.get_iter_at_mark(mark) for mark in self.marks[index])
        self.buffer.remove_all_tags(start, end)
        self.buffer.apply_tag_by_name(tag, start, end)

    def show(self, index):
        self.view.scroll_to_mark(self.marks[index][0], 0, True, 0, 0.25)


class SolveWindow(Gtk.Window):
    def __init__(self, parent, rpath, main, device, versions, key, on_solved):
        """`versions`: the two texts.Version. `key`: of its draft. `on_solved(content)`: what to write, in bytes."""
        name = os.path.basename(rpath)
        super().__init__(title=f"Solve {name}", transient_for=parent, modal=True, default_width=1200, default_height=720)
        self.versions, self.key, self.on_solved = versions, key, on_solved
        self.differences = []       # (text on the main device, text on the other)
        self.sides = [[], []]       # the place of each difference in the two versions
        result, places, at = "", [], [0, 0]
        for same, a, b in texts.blocks(*(version.text for version in versions)):
            if not same:
                places.append((len(result), len(result) + len(a) + len(b)))
                for side, text in enumerate((a, b)):
                    self.sides[side].append((at[side], at[side] + len(text)))
                self.differences.append((a, b))
            result += a if same else a + b
            at = [at[0] + len(a), at[1] + len(b)]
        self.start = result, tuple((*place, UNSOLVED) for place in places)
        self.current = 0
        self.past, self.future = [], []
        self._loading = False
        self._touched, self._typed_at = set(), 0
        self._build_ui(name, rpath, main, device)
        self._loading = True
        for pane, version, side in zip((self.main, self.device), versions, self.sides):
            pane.load(version.text, side)
        self._loading = False
        self._put(self._draft() or self.start)
        self.connect("close-request", self._keep_draft)
        if self.differences:
            first = next((i for i, (*_, choice) in enumerate(self.state[1]) if choice is UNSOLVED), 0)
            self.go_to(first)
        self.result.view.grab_focus()

    # ----- layout -----

    def _build_ui(self, name, rpath, main, device):
        header = Gtk.HeaderBar()
        header.set_title_widget(Gtk.Label(label=f"Solve {name}", css_classes=["title"], tooltip_text=rpath))
        self.undo_button = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Undo (Ctrl+Z)")
        self.undo_button.connect("clicked", lambda *_: self.undo())
        self.redo_button = Gtk.Button(icon_name="edit-redo-symbolic", tooltip_text="Redo (Ctrl+Shift+Z)")
        self.redo_button.connect("clicked", lambda *_: self.redo())
        header.pack_start(self.undo_button)
        header.pack_start(self.redo_button)
        self.set_titlebar(header)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                      margin_start=12, margin_end=12, margin_top=12, margin_bottom=12)
        self.set_child(box)

        tools = Gtk.Box(spacing=6)
        moves = Gtk.Box(css_classes=["linked"])
        self.move_buttons = []
        for icon, step, tooltip in (("go-up-symbolic", -1, "Previous difference (Alt+Up)"),
                                    ("go-down-symbolic", 1, "Next difference (Alt+Down)")):
            button = Gtk.Button(icon_name=icon, tooltip_text=tooltip)
            button.connect("clicked", lambda _, s=step: self.go_to(self.current + s))
            self.move_buttons.append(button)
            moves.append(button)
        tools.append(moves)
        self.where = Gtk.Label(margin_start=6, margin_end=6, css_classes=["numeric"])
        tools.append(self.where)
        self.choices = {}
        for choice, label, tooltip in ((MAIN, f"Use {main}'s", f"Here, the text on {main}"),
                                       (DEVICE, f"Use {device}'s", f"Here, the text on {device}"),
                                       (BOTH, "Keep Both", f"Here, the text on {main} and then that on {device}")):
            self.choices[choice] = Gtk.Button(label=label, tooltip_text=tooltip)
            self.choices[choice].connect("clicked", lambda _, c=choice: self.choose(c))
            tools.append(self.choices[choice])
        tools.append(Gtk.Box(hexpand=True))
        self.rest_button = Gtk.Button(label="Keep Both in the Rest", tooltip_text="In all the differences not solved yet")
        self.rest_button.connect("clicked", lambda *_: self.keep_rest())
        tools.append(self.rest_button)
        box.append(tools)

        self.main = Pane(main, "device-main")
        self.result = Pane("Result: you can edit it", None, editable=True)
        self.device = Pane(device, "device-other")
        for tag, color in (("from-main", "#813d9c"), ("from-device", "#c01c75")):
            self.result.buffer.create_tag(tag, foreground=color)
        panes = Gtk.Box(spacing=8, homogeneous=True, vexpand=True)
        for pane in (self.main, self.result, self.device):
            panes.append(pane.box)
            pane.buffer.connect("notify::cursor-position", lambda *_, p=pane: self._cursor_moved(p))
        self.result.buffer.connect("insert-text", self._before_insert)
        self.result.buffer.connect("delete-range", self._before_delete)
        self.result.buffer.connect("changed", lambda *_: self._written())
        box.append(panes)

        footer = Gtk.Box(spacing=12)
        for text, style in (("On one device only", "legend-one"), ("Different on each", "legend-both"),
                            ("Solved", "legend-solved")):
            footer.append(Gtk.Label(label=text, css_classes=["legend", style], valign=Gtk.Align.CENTER))
        self.status = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=["dim-label"])
        footer.append(self.status)
        self.again_button = Gtk.Button(label="Start Over", tooltip_text="Leave what was done here (it can be undone)")
        self.again_button.connect("clicked", lambda *_: self._change(self.start))
        footer.append(self.again_button)
        cancel = Gtk.Button(label="Close", tooltip_text="Decide later: what is done here is kept while the app is open")
        cancel.connect("clicked", lambda *_: self.close())
        footer.append(cancel)
        self.done_button = Gtk.Button(label="Use This Result", css_classes=["suggested-action"])
        self.done_button.connect("clicked", lambda *_: self.finish())
        footer.append(self.done_button)
        box.append(footer)

        keys = Gtk.ShortcutController(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        for trigger, action in (("<Control>z", self.undo), ("<Control><Shift>z", self.redo), ("<Control>y", self.redo),
                                ("<Alt>Up", lambda: self.go_to(self.current - 1)),
                                ("<Alt>Down", lambda: self.go_to(self.current + 1))):
            keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string(trigger),
                                           action=Gtk.CallbackAction.new(lambda *_, a=action: a() or True)))
        self.add_controller(keys)

    # ----- the result: (text, ((start, end, choice) of each difference)) -----

    def _put(self, state):
        """Show this state of the result."""
        self._loading = True
        self.state = state
        self.result.load(state[0], [place[:2] for place in state[1]])
        self._loading = False
        self._paint(range(len(self.differences)))
        self._update()

    def _change(self, state):
        """To another state, which can be undone."""
        if state != self.state:
            self._remember()
            self._typed_at = 0
            self._put(state)
            self._show_current()

    def _remember(self):
        self.past.append(self.state)
        self.future.clear()
        while len(self.past) > UNDO_MAX or (len(self.past) > 1 and
                                            sum(len(text) for text, _ in self.past) > UNDO_MAX_CHARACTERS):
            del self.past[0]

    def _step(self, source, target):
        if source:
            target.append(self.state)
            before = self.state[0]
            self._put(source.pop())
            self._typed_at = 0
            changed = len(os.path.commonprefix([before, self.state[0]]))
            self.result.buffer.place_cursor(self.result.buffer.get_iter_at_offset(changed))
            self.result.view.scroll_to_mark(self.result.buffer.get_insert(), 0.1, False, 0, 0)

    def undo(self):
        self._step(self.past, self.future)

    def redo(self):
        self._step(self.future, self.past)

    def _with(self, state, index, choice):
        """`state` with a difference solved this way."""
        text, places = state
        a, b = self.differences[index]
        chosen = {MAIN: a, DEVICE: b, BOTH: a + b}[choice]
        start, end, _ = places[index]
        longer = len(chosen) - (end - start)
        return text[:start] + chosen + text[end:], (
            *places[:index], (start, start + len(chosen), choice),
            *((s + longer, e + longer, c) for s, e, c in places[index + 1:]))

    def choose(self, choice):
        """Solve the current difference, and go to the next one that is not."""
        if not self.differences:
            return
        self._change(self._with(self.state, self.current, choice))
        left = self.left()
        if left:
            self.go_to(next((i for i in left if i > self.current), left[0]))

    def keep_rest(self):
        state = self.state
        for index in self.left():
            state = self._with(state, index, BOTH)
        self._change(state)

    def left(self):
        return [i for i, (*_, choice) in enumerate(self.state[1]) if choice is UNSOLVED]

    # ----- writing in it -----

    def _before_insert(self, _, where, text, length):
        if not self._loading:
            at, end_of_text = where.get_offset(), self.result.buffer.get_char_count()
            self._touched |= {i for i, (start, end) in enumerate(self.result.places())
                              if start <= at < end or start < at == end == end_of_text}

    def _before_delete(self, _, first, last):
        if not self._loading:
            first, last = first.get_offset(), last.get_offset()
            self._touched |= {i for i, (start, end) in enumerate(self.result.places()) if start < last and first < end}

    def _written(self):
        """By the user: a difference written in is solved."""
        if self._loading:
            return
        now = time.monotonic()
        if now - self._typed_at > TYPING or not self.past:
            self._remember()
        self.future.clear()
        self._typed_at = now
        touched, self._touched = self._touched, set()
        choices = [EDITED if i in touched else choice for i, (*_, choice) in enumerate(self.state[1])]
        self.state = self.result.text(), tuple(
            (*place, choice) for place, choice in zip(self.result.places(), choices))
        self._paint(touched)
        self._update()

    # ----- showing where we are -----

    def _cursor_moved(self, pane):
        if self._loading or self._touched:
            return
        at = pane.buffer.props.cursor_position
        found = next((i for i, (start, end) in enumerate(pane.places()) if start <= at < end), None)
        if found is not None and found != self.current:
            self._set_current(found)
            for other in (self.main, self.result, self.device):
                if other is not pane:
                    other.show(found)

    def go_to(self, index):
        if 0 <= index < len(self.differences):
            self._set_current(index)
            self._loading = True
            self.result.buffer.place_cursor(self.result.buffer.get_iter_at_offset(self.state[1][index][0]))
            self._loading = False
            self._show_current()

    def _show_current(self):
        if self.differences:
            for pane in (self.main, self.result, self.device):
                pane.show(self.current)

    def _set_current(self, index):
        before, self.current = self.current, index
        self._paint({before, index})
        self._update()

    def _paint(self, indices):
        for i in indices:
            (a, b), (start, _, choice) = self.differences[i], self.state[1][i]
            now = "-now" if i == self.current else ""
            kind = BLUE if a and b else GREEN
            self.main.paint(i, kind + now)
            self.device.paint(i, kind + now)
            self.result.paint(i, (kind if choice is UNSOLVED else SOLVED) + now)
            if choice is UNSOLVED and a and b:      # whose each part is
                places = [self.result.buffer.get_iter_at_offset(start + n) for n in (0, len(a), len(a) + len(b))]
                self.result.buffer.apply_tag_by_name("from-main", *places[:2])
                self.result.buffer.apply_tag_by_name("from-device", *places[1:])

    def _update(self):
        count, left = len(self.differences), len(self.left())
        self.where.set_text(f"Difference {self.current + 1} of {count}" if count else "No differences")
        self.move_buttons[0].set_sensitive(self.current > 0)
        self.move_buttons[1].set_sensitive(self.current < count - 1)
        for button in self.choices.values():
            button.set_sensitive(count > 0)
        self.rest_button.set_sensitive(left > 0)
        self.undo_button.set_sensitive(bool(self.past))
        self.redo_button.set_sensitive(bool(self.future))
        self.again_button.set_sensitive(self.state != self.start)
        self.done_button.set_sensitive(left == 0)
        self.status.set_text(
            "The text is the same on both: only its line ends or its encoding differ." if not count else
            f"{left} left to solve" if left else "All solved")

    # ----- closing -----

    def _draft(self):
        """What was done before with these same two versions."""
        both, state = drafts.get(self.key, (None, None))
        return state if both == tuple(version.text for version in self.versions) else None

    def _keep_draft(self, *_):
        if self.state != self.start:
            drafts[self.key] = tuple(version.text for version in self.versions), self.state
        else:
            drafts.pop(self.key, None)
        return False

    def finish(self):
        if not self.left():
            self.on_solved(texts.write_like(self.state[0], self.versions[0]))
            self.close()
