"""Text files: which ones are, reading the two versions of one, what differs, and writing the result back."""
import codecs
import difflib
import os
import stat
import unicodedata
from dataclasses import dataclass

from . import file_types

TEXT_ENDINGS = {"txt", "md", "tex", "bib", "py", "yml", "yaml", "json", "csv", "org", "rst", "html", "css",
                "js", "toml", "ini", "cfg", "sh", "xml", "svg", "sty", "cls"}
MAX_BYTES = 512 * 1024
DIFF_MAX_LINES = 400


class NotText(Exception):
    """Why a file cannot be shown as text."""


def clean_path(rpath):
    return unicodedata.normalize("NFC", os.path.normpath(rpath))


def ending_of(rpath):
    """".zim" for a/b.zim, "" for a file without one."""
    return os.path.splitext(rpath)[1].lower()


def marks_of(rpath, marks):
    """Which of the user's `marks` say that this file is text: "*.zim" for an ending, or a path in the folder."""
    name, path = os.path.basename(rpath).lower(), clean_path(rpath)
    return [mark for mark in marks
            if (name.endswith(mark[1:].lower()) if mark.startswith("*.") else clean_path(mark) == path)]


def is_text(rpath, marks=()):
    return (ending_of(rpath)[1:] in TEXT_ENDINGS or file_types.type_of(os.path.basename(rpath)) == file_types.TEXT
            or bool(marks_of(rpath, marks)))


def looks_like_text(path):
    """Whether the start of a file of unknown ending has only what texts have."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return False
        with open(path, "rb") as f:
            start = f.read(8192)
    except OSError:
        return False
    return bool(start) and not any(byte < 32 and byte not in b"\t\n\r\f\x1b" for byte in start)


@dataclass
class Version:
    """A text as it is compared, and how it was written in its file."""
    text: str               # lines end in \n, the last one too
    encoding: str = "utf-8"
    bom: bytes = b""
    crlf: bool = False      # Windows' line ends, all of them; if they are mixed they stay in the text
    ended: bool = True      # whether the last line had its end
    found: tuple = None     # (size, date) of the file, as in a classification's `seen`


def _decode(content):
    for bom, encoding in ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be")):
        if content.startswith(bom):
            try:
                return content[len(bom):].decode(encoding), encoding, bom
            except UnicodeDecodeError:
                raise NotText("It does not look like text.") from None
    for encoding in ("utf-8", "cp1252", "latin-1"):     # the last one takes anything, and gives back the same bytes
        try:
            return content.decode(encoding), encoding, b""
        except UnicodeDecodeError:
            pass


def read_version(path):
    found = os.stat(path)
    if not stat.S_ISREG(found.st_mode):     # opening a pipe waits for ever
        raise NotText("It is not a regular file.")
    if found.st_size > MAX_BYTES:
        raise NotText(f"It is too large to compare as text (over {MAX_BYTES // 1024} KB).")
    with open(path, "rb") as f:
        text, encoding, bom = _decode(f.read())
    if "\0" in text:
        raise NotText("It does not look like text.")
    crlf = "\r\n" in text and text.count("\n") == text.count("\r\n")
    if crlf:
        text = text.replace("\r\n", "\n")
    ended = not text or text.endswith("\n")
    return Version(text if ended else text + "\n", encoding, bom, crlf, ended, (found.st_size, found.st_mtime_ns))


def write_like(text, version):
    """The bytes of `text`, written as `version` was."""
    if not version.ended:
        text = text.removesuffix("\n")
    if version.crlf:
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    try:
        return version.bom + text.encode(version.encoding)
    except UnicodeEncodeError:              # something in the other version that this encoding does not have
        return text.encode("utf-8")


def _lines(text):
    return [line + "\n" for line in text.split("\n")[:-1]]      # not splitlines: it cuts at other characters too


def blocks(a, b):
    """[(whether it is the same, text in a, text in b)], in order; the differences are never next to each other."""
    a, b = _lines(a), _lines(b)
    start = 0               # what is the same at both ends, first: large files are compared much sooner
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    end = 0
    while end < min(len(a), len(b)) - start and a[-1 - end] == b[-1 - end]:
        end += 1
    found = [(True, a[:start], a[:start])]
    middle = a[start:len(a) - end], b[start:len(b) - end]
    for kind, a1, a2, b1, b2 in difflib.SequenceMatcher(None, *middle).get_opcodes():
        found.append((kind == "equal", middle[0][a1:a2], middle[1][b1:b2]))
    found.append((True, a[len(a) - end:], a[len(a) - end:]))
    return [(same, "".join(in_a), "".join(in_b)) for same, in_a, in_b in found if in_a or in_b]


def compare(path_a, path_b, name_a, name_b):
    """(the differences between two versions of a text file, a note about them), each "" if there is none."""
    try:
        versions = [read_version(path) for path in (path_a, path_b)]
    except NotText as why:
        return "", str(why)
    except OSError:         # only on one device, or not readable
        return "", ""
    lines = list(difflib.unified_diff(*(version.text.split("\n")[:-1] for version in versions),
                                      fromfile=name_a, tofile=name_b, lineterm=""))
    if not lines:
        return "", "The text is the same: only its line ends or its encoding differ."
    if len(lines) > DIFF_MAX_LINES:
        lines = lines[:DIFF_MAX_LINES] + [f"… {len(lines) - DIFF_MAX_LINES} more lines"]
    return "\n".join(lines), ""
