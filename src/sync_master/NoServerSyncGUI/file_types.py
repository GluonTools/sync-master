"""What kind of file each ending is, for its icon. The user can say otherwise in the settings."""

OTHER = "other"
TEXT = "text"

# {type: (name, icon, endings)}
TYPES = {
    "music": ("Music", "audio-x-generic-symbolic", "mp3 opus ogg oga flac wav m4a aac wma aiff aif alac ape mid midi mka"),
    "picture": ("Pictures", "image-x-generic-symbolic",
                "jpg jpeg png gif webp heic heif avif svg bmp eps tif tiff ico raw cr2 nef arw dng xcf psd"),
    "video": ("Videos", "video-x-generic-symbolic", "mp4 mkv avi mov wmv flv webm m4v 3gp mpg mpeg mts m2ts ogv"),
    "document": ("Documents", "x-office-document-symbolic", "pdf doc docx rtf odt epub mobi djvu ps tex bib"),
    "spreadsheet": ("Spreadsheets", "x-office-spreadsheet-symbolic", "ods xls xlsx csv tsv"),
    "presentation": ("Presentations", "x-office-presentation-symbolic", "odp ppt pptx key"),
    "code": ("Code", "text-x-script-symbolic", "py js ts html css json xml yaml yml toml c cpp h hpp java rs go sh ipynb"),
    "archive": ("Archives", "package-x-generic-symbolic", "zip tar gz tgz bz2 xz zst rar 7z iso"),
    TEXT: ("Plain text", "text-x-generic-symbolic", "txt md log ini cfg conf org rst"),
}
DEFAULT = {ending: key for key, (_, _, endings) in TYPES.items() for ending in endings.split()}

_own = {}           # {ending: type}, what the user said, where it is not the default


def clean(ending):
    return str(ending).strip().lower().removeprefix("*").strip(".")


def use(own):
    """Take the user's types, {ending: type}. What makes no sense in it (a hand edit) is left out. Returns it."""
    own = own if isinstance(own, dict) else {}
    _own.clear()
    _own.update({clean(ending): key for ending, key in own.items()
                 if clean(ending) and isinstance(key, str) and (key == OTHER or key in TYPES) and DEFAULT.get(clean(ending), OTHER) != key})
    return dict(_own)


def own():
    return dict(_own)


def type_of(name):
    """The longest ending that is known decides: "tar.gz" before "gz"."""
    parts = name.lower().split(".")[1:]
    for start in range(len(parts)):
        ending = ".".join(parts[start:])
        found = _own.get(ending) or DEFAULT.get(ending)
        if found:
            return found
    return OTHER


def icon_for(name):
    key = type_of(name)
    return TYPES[key][1] if key in TYPES else "text-x-generic-symbolic"


def endings_of(key):
    return sorted([ending for ending, default in DEFAULT.items() if _own.get(ending, default) == key]
                  + [ending for ending, said in _own.items() if said == key and ending not in DEFAULT])


def with_endings(key, endings):
    """The user's types once `key` has exactly these `endings`: one of another type is not of that one any more."""
    endings = {clean(ending) for ending in endings} - {""}
    return {**_own, **dict.fromkeys(set(endings_of(key)) - endings, OTHER), **dict.fromkeys(endings, key)}
