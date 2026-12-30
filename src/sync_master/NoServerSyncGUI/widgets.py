"""Parts shared by the windows: a device's name in its color, the sync direction, and lists shown as badges."""
import re

from gi.repository import Graphene, Gsk, Gtk, Pango
from noserversync.synclib import BIDIRECTIONAL, FROM_MAIN, PARTIAL, TO_MAIN


def device_name(name, is_main):
    """A device's name as everywhere in the app: purple for the main device, pink for another one."""
    return Gtk.Label(label=name, ellipsize=Pango.EllipsizeMode.END, max_width_chars=24, tooltip_text=name,
                     valign=Gtk.Align.CENTER, halign=Gtk.Align.START,
                     css_classes=["device-name", "device-main" if is_main else "device-other"])


class DirectionSwitch(Gtk.Box):
    """Buttons, one of them always on: which way the changes go between a device and the main one."""

    def __init__(self, main, device, direction=BIDIRECTIONAL, on_changed=None, partial=False):
        """`partial`: offer to sync only chosen files too, which is for one folder and not for a whole device."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.main, self.device, self.on_changed = main, device, on_changed
        self.buttons = {}
        self._device_names = [device_name(device, False), device_name(device, False)]
        row = Gtk.Box(css_classes=["linked"], homogeneous=not partial)
        for key, parts in (
                (TO_MAIN, (self._device_names[0], Gtk.Label(label="→"), device_name(main, True))),
                (BIDIRECTIONAL, (Gtk.Label(label="Both ways"),)),
                (FROM_MAIN, (device_name(main, True), Gtk.Label(label="→"), self._device_names[1])),
                *([(PARTIAL, (Gtk.Label(label="Chosen files"),))] if partial else [])):
            content = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
            for part in parts:
                content.append(part)
            button = Gtk.ToggleButton(child=content, hexpand=True)
            if self.buttons:
                button.set_group(self.buttons[TO_MAIN])
            self.buttons[key] = button
            row.append(button)
        self.explanation = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        self.append(row)
        self.append(self.explanation)
        self.buttons[direction if direction in self.buttons else BIDIRECTIONAL].set_active(True)
        self._explain()
        for button in self.buttons.values():
            button.connect("toggled", self._toggled)

    def _toggled(self, button):
        if button.get_active():         # the one switched off says it too
            self._explain()
            if self.on_changed:
                self.on_changed(self.direction)

    def set_device(self, name):
        """The device is called in another way: its name is being written."""
        self.device = name
        for label in self._device_names:
            label.set_text(name)
            label.set_tooltip_text(name)
        self._explain()

    def show_direction(self, direction):
        """Without telling `on_changed`."""
        on_changed, self.on_changed = self.on_changed, None
        self.buttons[direction].set_active(True)
        self.on_changed = on_changed

    @property
    def direction(self):
        return next(key for key, button in self.buttons.items() if button.get_active())

    def _explain(self):
        main, device = self.main, self.device
        self.explanation.set_text({
            BIDIRECTIONAL: "New, changed and deleted files go both ways.",
            FROM_MAIN: f"New, changed and deleted files go from {main} to {device}. What is new, changed or deleted "
                       f"on {device} stays there.",
            TO_MAIN: f"New and changed files go from {device} to {main}, and nothing the other way. What is deleted on "
                     f"{device} stays on {main}.",
            PARTIAL: f"{device} has only the files and subfolders you choose, and {main} has them all: as music on a "
                     f"phone. What is new or changed on {device} goes to {main}; nothing is deleted on {main}.",
        }[self.direction])


class WrapLayout(Gtk.LayoutManager):
    """Children one after the other, on as many lines as needed (Adw.WrapBox needs a newer libadwaita)."""
    __gtype_name__ = "SyncMasterWrapLayout"
    SPACING = 6

    def _lines(self, widget, width):
        """[(line height, [(child, its width)])]"""
        lines, used = [], 0
        child = widget.get_first_child()
        while child is not None:
            if child.should_layout():
                least, natural = child.measure(Gtk.Orientation.HORIZONTAL, -1)[:2]
                size = max(least, min(natural, width))
                height = child.measure(Gtk.Orientation.VERTICAL, size)[1]
                if not lines or used + self.SPACING + size > width:
                    lines.append([0, []])
                    used = size
                else:
                    used += self.SPACING + size
                lines[-1][0] = max(lines[-1][0], height)
                lines[-1][1].append((child, size))
            child = child.get_next_sibling()
        return lines

    def do_get_request_mode(self, widget):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_measure(self, widget, orientation, for_size):
        if orientation == Gtk.Orientation.VERTICAL:
            lines = self._lines(widget, for_size if for_size >= 0 else 1 << 20)
            height = sum(line[0] for line in lines) + self.SPACING * max(0, len(lines) - 1)
            return height, height, -1, -1
        widths = [child.measure(Gtk.Orientation.HORIZONTAL, -1)[:2] for _, line in self._lines(widget, 1 << 20)
                  for child, _ in line]
        return (max((w[0] for w in widths), default=0),
                sum(w[1] for w in widths) + self.SPACING * max(0, len(widths) - 1), -1, -1)

    def do_allocate(self, widget, width, height, baseline):
        y = 0
        for line_height, children in self._lines(widget, width):
            x = 0
            for child, size in children:
                child.allocate(size, line_height, -1, Gsk.Transform().translate(Graphene.Point().init(x, y)))
                x += size + self.SPACING
            y += line_height + self.SPACING


class Badges(Gtk.Box):
    """A list that grows: write something and press Enter, and it becomes a badge with a button to remove it."""

    def __init__(self, example, values=(), endings=False, on_changed=None):
        """`endings`: several can be written at once. A path is taken whole: it may have spaces."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.endings, self.on_changed = endings, on_changed
        self.entry = Gtk.Entry(placeholder_text=f"{example}, then Enter", hexpand=True,
                               secondary_icon_name="list-add-symbolic", secondary_icon_tooltip_text="Add")
        self.entry.connect("activate", lambda *_: self.add_written())
        self.entry.connect("icon-press", lambda *_: self.add_written())
        self.box = Gtk.Box(layout_manager=WrapLayout())
        self.append(self.entry)
        self.append(self.box)
        self.remove_buttons = {}
        self.show_values(values)

    def show_values(self, values):
        self.values = list(values)
        for child in list(self.box):
            self.box.remove(child)
        self.remove_buttons = {}
        for value in self.values:
            badge = Gtk.Box(css_classes=["list-badge"])
            badge.append(Gtk.Label(label=value, tooltip_text=value, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                   max_width_chars=48))
            remove = Gtk.Button(icon_name="window-close-symbolic", css_classes=["flat", "circular"],
                                valign=Gtk.Align.CENTER, tooltip_text=f"Remove {value}")
            remove.connect("clicked", lambda _, v=value: self._remove(v))
            badge.append(remove)
            self.remove_buttons[value] = remove
            self.box.append(badge)
        self.box.set_visible(bool(self.values))

    def add_written(self):
        """What is in the entry, too: pressing Enter is easy to forget."""
        text = self.entry.get_text().strip()
        self.entry.set_text("")
        self.add_values(*(re.split(r"[\s,]+", text) if self.endings else [text]))

    def add_values(self, *values):
        new = [value for value in dict.fromkeys(values) if value and value not in self.values]
        if new:
            self._change(self.values + new)

    def _remove(self, value):
        self.entry.grab_focus()         # the button that had it goes away
        self._change([v for v in self.values if v != value])

    def _change(self, values):
        self.show_values(values)
        if self.on_changed:
            self.on_changed(self.values)


def natural_key(text):
    return [(0, int(part)) if part.isdigit() else (1, part.lower()) for part in re.split(r"(\d+)", text)]


def icon_for(name):
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if ext in ("png", "jpg", "jpeg", "gif", "svg", "webp", "bmp", "eps"):
        return "image-x-generic-symbolic"
    if ext in ("mp4", "mkv", "avi", "mov", "wmv", "flv", "webm"):
        return "video-x-generic-symbolic"
    if ext in ("mp3", "wav", "flac", "aac", "ogg", "m4a"):
        return "audio-x-generic-symbolic"
    if ext in ("txt", "md", "pdf", "doc", "docx", "rtf", "odt", "tex", "bib"):
        return "x-office-document-symbolic"
    if ext in ("py", "js", "html", "css", "json", "xml", "yaml", "yml", "c", "cpp", "h"):
        return "text-x-script-symbolic"
    if ext in ("zip", "tar", "gz", "rar", "7z"):
        return "package-x-generic-symbolic"
    return "text-x-generic-symbolic"
