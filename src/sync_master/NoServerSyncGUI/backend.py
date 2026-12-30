"""What the windows ask of NoServerSync: its functions, saving the configuration after each change."""
import json
import os
import shutil
from pathlib import Path

from noserversync import synclib
from noserversync.synclib import (
    BIDIRECTIONAL, CONFIG_DEVICES_KEY_NAME, CONFIG_FOLDERS_KEY_NAME, CONFIG_PATH, DEVICE_ADDED, DEVICE_CHANGED,
    DEVICE_DIRECTIONS, DEVICE_NOT_CONNECTED,
    CHOSEN_FILES, DEVICES_DEFAULT_PATH, FOLDER_SETTINGS, PARTIAL,
    FOLDER_NAME_TAKEN, FOLDER_TRACKING_ADDED, FOLDER_TRACKING_ALREADY_ADDED, FOLDER_RELINKED, IGNORED_FILE_ENDINGS, ONLY_FILE_ENDINGS,
    add_sync_folder_settings, add_tracking_to_folder, get_main_device, init_sync_tracker, save_config, set_main_device,
)
from noserversync.synclib import Choice, load_config as _load_config

TRACKED = (FOLDER_TRACKING_ADDED, FOLDER_TRACKING_ALREADY_ADDED, FOLDER_RELINKED)


# how NoServerSync reads the folder settings: endings with or without their dot, whole path names
def _clean_ending(ending):
    return str(ending).strip().lstrip(".").lower()


def _clean_path(path):
    return str(path).strip().replace("\\", "/").strip("/").removeprefix("./")


def folder_settings(config, folder_name) -> dict:
    """The folder's lists of FOLDER_SETTINGS (ignored endings, ignored paths...)."""
    settings = config.get(CONFIG_FOLDERS_KEY_NAME, {}).get(folder_name, {})
    return {key: list(settings.get(key) or []) for key in FOLDER_SETTINGS}


def set_folder_setting(config, folder_name, key, values):
    """Replace one of the folder's FOLDER_SETTINGS lists (duplicates dropped, order kept); persists."""
    if key not in FOLDER_SETTINGS:
        raise ValueError(f"{key} is not a folder setting")
    clean = _clean_ending if key in (ONLY_FILE_ENDINGS, IGNORED_FILE_ENDINGS) else _clean_path
    kept = []
    for value in values:
        value = str(value).strip()
        if value and clean(value) not in map(clean, kept):
            kept.append(value)
    config[CONFIG_FOLDERS_KEY_NAME][folder_name][key] = kept
    save_config_debug(config)
    return config


def media_by_size(config, folder_name):
    """Whether pictures and videos of the same name and size are taken as the same, without reading them."""
    return (config[CONFIG_FOLDERS_KEY_NAME].get(folder_name) or {}).get(synclib.MEDIA_BY_SIZE, True)


def set_media_by_size(config, folder_name, by_size):
    config[CONFIG_FOLDERS_KEY_NAME][folder_name][synclib.MEDIA_BY_SIZE] = by_size
    save_config_debug(config)
    return config


TEXT_FILES = "text_files"       # folder setting: files the user says are text, as "*.zim" or a path in the folder


def text_files(config, folder_name):
    return list((config[CONFIG_FOLDERS_KEY_NAME].get(folder_name) or {}).get(TEXT_FILES) or [])


def set_text_files(config, folder_name, marks):
    """`marks`: ".zim" is taken as "*.zim", every file that ends like that."""
    marks = [str(mark).strip() for mark in marks]
    marks = [f"*{mark}" if mark.startswith(".") and "/" not in mark and mark.count(".") == 1 else mark for mark in marks]
    config[CONFIG_FOLDERS_KEY_NAME][folder_name][TEXT_FILES] = list(dict.fromkeys(mark for mark in marks if mark))
    save_config_debug(config)
    return config


def rename_folder(config, folder_name, new_name):
    """Call the folder in another way in the list; persists. Returns (problem, config), the problem "" if done."""
    message, config = synclib.rename_folder(config, folder_name, new_name)
    if message != synclib.FOLDER_RENAMED:
        return message, config
    save_config_debug(config)
    return "", config


def folder_direction(config, device_name, folder_name):
    settings = config[CONFIG_FOLDERS_KEY_NAME].get(folder_name) or {}
    return (settings.get("devices_direction") or {}).get(device_name) or BIDIRECTIONAL


def set_folder_direction(config, device_name, folder_name, direction):
    """Which way the changes of `folder_name` go with this device; persists."""
    if direction not in DEVICE_DIRECTIONS:
        raise ValueError(f"{direction} is not a sync direction")
    config[CONFIG_FOLDERS_KEY_NAME][folder_name].setdefault("devices_direction", {})[device_name] = direction
    save_config_debug(config)
    return config


# ----- only the files chosen for a device -----

def start_choosing(device_name, folder_name):
    """Sync only the files chosen for this device, starting with those it has: that changes nothing. Persists.
    Reads the folder on both devices: not for the interface's thread. Returns the config."""
    choice = synclib.choice_of_what_is_there(load_config(), device_name, folder_name)
    config = synclib.set_choice(load_config(), device_name, folder_name, choice)
    return set_folder_direction(config, device_name, folder_name, PARTIAL)


def save_choice(device_name, folder_name, choice):
    config = synclib.set_choice(load_config(), device_name, folder_name, choice)
    save_config_debug(config)
    return config


def remember_choice(device_name, folder_name, on_main):
    """After save_choice: what is renamed before the next check stays as it was, ticked or not. `on_main`: from
    files_to_choose. Not for the interface's thread."""
    try:
        synclib.remember_choice(load_config(), device_name, folder_name, on_main)
    except (OSError, synclib.Busy) as error:        # the choice is saved: the next check remembers it
        synclib.log.warning("what was chosen of %s for %s is not remembered yet: %s", folder_name, device_name, error)


def keep_choices(config, changed, folder_name, renamed=False):
    """Put in `config` what a sync, or giving other names, did to the choices of `changed`, an earlier copy of it."""
    choices = changed[CONFIG_FOLDERS_KEY_NAME][folder_name].get(CHOSEN_FILES)
    if choices and folder_name in config[CONFIG_FOLDERS_KEY_NAME]:
        config[CONFIG_FOLDERS_KEY_NAME][folder_name][CHOSEN_FILES] = choices
    for key in (synclib.IGNORED, synclib.NOT_IGNORED) if renamed and folder_name in config[CONFIG_FOLDERS_KEY_NAME] else ():
        rules = changed[CONFIG_FOLDERS_KEY_NAME][folder_name].get(key)      # the same places by their new names, too
        if rules:
            config[CONFIG_FOLDERS_KEY_NAME][folder_name][key] = rules
    return config


def folder_files(config, device_name, folder_name):
    """({path: size} on that device, free bytes on it or None). Not for the interface's thread."""
    root = synclib.reachable_folder(config, device_name, folder_name)
    files = {Choice._clean(path): size for path, (size, _) in synclib.list_folder(config, root, folder_name).files.items()}
    try:
        usage = shutil.disk_usage(root)
        return files, usage.free if usage.total else None       # some devices do not say it
    except OSError:
        return files, None


def why_not_reachable(config, device_name, folder_name):
    """"" if its files can be read now. Not for the interface's thread."""
    try:
        synclib.reachable_folder(config, device_name, folder_name)
        return ""
    except (synclib.FolderNotReachable, synclib.WrongDevice, OSError) as error:
        return str(error) or "It is not connected"


def rename_file(device_name, folder_name, path, name):
    """Returns ({old path: new one}, [(path, why not)]), as move_files. Not for the interface's thread."""
    config = load_config()
    done, failed = synclib.rename_files(config, folder_name, [synclib.Rename(device_name, path, name)])
    if done and device_name == get_main_device(config):
        save_config_debug(config)
    return ({path: os.path.normpath(os.path.join(os.path.dirname(path), name))} if done else {},
            [(path, why) for _, why in failed])


def move_files(device_name, folder_name, paths, into):
    """What is ticked or ignored of them still is: persists. Not for the interface's thread."""
    config = load_config()
    done, failed = synclib.move_files(config, device_name, folder_name, paths, into)
    if done and device_name == get_main_device(config):
        save_config_debug(config)
    return done, failed


def files_to_choose(config, device_name, folder_name):
    """({path: size} on the main device, those of them the device has, free bytes on it or None, the Choice,
    how many files were renamed since the last sync: the Choice has their new names, what to give remember_choice).
    A device that is not connected has what it had at the last sync. Not for the interface's thread."""
    clean = Choice()._clean
    main = synclib.reachable_folder(config, get_main_device(config), folder_name)
    on_main = synclib.list_folder(config, main, folder_name).files
    choice, moved = synclib.choice_with_new_names(config, device_name, folder_name, on_main)
    files = {clean(path): size for path, (size, _) in on_main.items()}
    free = None
    try:
        root = synclib.reachable_folder(config, device_name, folder_name)
        there = synclib.list_folder(config, root, folder_name).files
        usage = shutil.disk_usage(root)
        free = usage.free if usage.total else None          # some devices do not say it
    except (synclib.FolderNotReachable, synclib.WrongDevice, OSError):
        there = synclib.load_synced_files(config, device_name, folder_name)
    there = {clean(path) for path in there}
    moved = {clean(new) for new, old in moved.items() if clean(old) in there}       # they will be renamed there
    return files, (there | moved) & files.keys(), free, choice, len(moved), on_main


def _ensure_config():
    """Ensure config file exists by running init_sync_tracker if needed."""
    if not os.path.exists(CONFIG_PATH):
        init_sync_tracker(path=CONFIG_PATH)


def load_config():
    """Load or initialize configuration. Creates config.yml automatically if missing."""
    _ensure_config()
    return _load_config()


def is_connected(path) -> bool:
    """Whether a device is there. It may take long, or never answer: not for the interface's thread."""
    return os.path.exists(path)     # not Path.exists, which fails when a phone was unplugged without unmounting it


def list_devices(config, connected=None) -> list:
    """List all devices with their types and connection status.

    `connected`: {path: whether it is there, None if not known yet}, to not touch the devices here."""
    main = get_main_device(config)
    rows = []

    for name, dev in config[CONFIG_DEVICES_KEY_NAME].items():
        there = is_connected(dev["path"]) if connected is None else connected.get(dev["path"])

        rows.append({
            "name": name,
            "subtitle": f"{dev['type']} — {dev['path']}",
            "path": dev["path"],
            "connected": there,
            "is_main": name == main,
            "type": dev.get("type", "COMPUTER"),
            "badge": "main" if name == main else ("waiting" if there is None else "online" if there else "offline"),
        })

    return rows


def save_config_debug(config):
    """Write config.yml (its folder too, the first time)."""
    Path(CONFIG_PATH).parent.mkdir(parents=True, exist_ok=True)
    save_config(config)


def device_direction(config, device_name):
    """The sync direction that new folders of this device start with."""
    direction = config[CONFIG_DEVICES_KEY_NAME][device_name].get("direction")
    return direction if direction in DEVICE_DIRECTIONS else BIDIRECTIONAL


def folder_directions(config, device_name) -> dict:
    """{folder: its sync direction with this device}"""
    return {folder: folder_direction(config, device_name, folder)
            for folder in config[CONFIG_DEVICES_KEY_NAME][device_name].get("tracked_folders") or []}


def _set_device_direction(config, device_name, direction):
    """Its folders with the same direction as it had follow; those set in another way keep theirs."""
    before = device_direction(config, device_name)
    if direction not in DEVICE_DIRECTIONS:
        raise ValueError(f"{direction} is not a sync direction")
    config[CONFIG_DEVICES_KEY_NAME][device_name]["direction"] = direction
    for folder, its_own in folder_directions(config, device_name).items():
        if its_own == before:
            config[CONFIG_FOLDERS_KEY_NAME][folder].setdefault("devices_direction", {})[device_name] = direction


def add_device(config, device_name, mount_path, device_type, set_as_main=False, direction=BIDIRECTIONAL):
    """Add a device and persist to disk. Returns (message, config): anything but DEVICE_ADDED changed nothing."""
    msg, config = synclib.add_device(config, name=device_name, mount_path=mount_path, device_type=device_type)
    if msg == DEVICE_ADDED:
        if set_as_main:
            config = set_main_device(config, device_name)
        else:
            _set_device_direction(config, device_name, direction)
        save_config_debug(config)
    return msg, config


def change_device(config, name, new_name, mount_path, device_type, direction=None):
    """Change what a device is; persists. Returns (problem, config, what to tell the user), the problem "" if done."""
    device = config[CONFIG_DEVICES_KEY_NAME][name]
    moved = mount_path != device["path"]
    if moved and not os.path.isdir(mount_path):         # before changing the rest
        return DEVICE_NOT_CONNECTED, config, ""
    if new_name != name:
        message, config = synclib.rename_device(config, name, new_name)
        if message != DEVICE_CHANGED:
            return message, config, ""
        save_config_debug(config)                       # its links have the new name already
    config[CONFIG_DEVICES_KEY_NAME][new_name]["type"] = device_type
    if direction and new_name != get_main_device(config):
        _set_device_direction(config, new_name, direction)
    told = []
    if moved:
        message, config, starts_over, missing = synclib.move_device(config, new_name, mount_path)
        if message != DEVICE_CHANGED:
            save_config_debug(config)
            return message, config, ""
        again = [folder for folder in starts_over if folder not in missing]
        if missing:
            told.append(f"Not found in {mount_path}: {', '.join(missing)}. Use Change… in the folder button of each to "
                        "say where it is.")
        if again:
            told.append(f"Compared from the start at the next check, with nothing seen as deleted: {', '.join(again)}.")
    save_config_debug(config)
    return "", config, "\n\n".join(told)


def accept_device(config, device_name):
    """What is at the device's path is the device from now on; its folders start over."""
    synclib.accept_device(config, device_name)
    save_config_debug(config)
    return config


def find_counterpart(device_path, folder_name, max_depth=4):
    """A folder called `folder_name` inside `device_path` (breadth first, hidden folders skipped), or None.

    The main device's copy is usually there under the same name. When it is not, the user chooses it.
    """
    level = [Path(device_path)]
    for _ in range(max_depth):
        below = []
        for folder in level:
            try:
                children = sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith("."))
            except OSError:
                continue
            for child in children:
                if child.name == folder_name:
                    return str(child)
            below += children
        level = below
    return None


def tracked_as(config, device_name, path):
    """The name under which `device_name` tracks the folder at `path`, or None."""
    for folder in config[CONFIG_DEVICES_KEY_NAME][device_name].get("tracked_folders", []):
        link = folder_link(device_name, folder)
        if link.is_symlink() and os.path.realpath(link) == os.path.realpath(path):
            return folder
    return None


def name_to_track(config, device_name, path, main_path=None):
    """(name, problem) for syncing the folder at `path` with `main_path` on the main device.

    It is called as on the main device, unless one of them is tracked already: a folder has one name only."""
    main = get_main_device(config)
    on_device = tracked_as(config, device_name, path)
    if not main_path or not main or main == device_name:
        return on_device or os.path.basename(os.path.normpath(path)), ""
    on_main = tracked_as(config, main, main_path)
    # what the device has under that name is synced with another folder, unless that one is not there any more
    if on_device and on_main != on_device and (on_main or os.path.isdir(folder_link(main, on_device))):
        return on_device, f"This folder of {device_name} is already in the list, as {on_device}"
    return on_main or on_device or os.path.basename(os.path.normpath(main_path)), ""


def track_folder(config, device_name, path, direction="bidirectional", append_strategy_to_file_endings=(), name=None):
    """Track the folder at `path` on `device_name` (it must be inside the device), as `name`; persists.
    Returns (message, config): a message not in TRACKED changed nothing."""
    dev = config[CONFIG_DEVICES_KEY_NAME][device_name]
    msg, config = add_tracking_to_folder(
        config=config, device_name=device_name, relative_path=os.path.relpath(path, dev["path"]),
        direction=direction, append_strategy_to_file_endings=list(append_strategy_to_file_endings), folder_name=name)
    if msg in TRACKED:
        save_config_debug(config)
    return msg, config


def add_folder(config, device_name, path, direction, append_strategy_to_file_endings, folder_settings, main_path=None):
    """Track a folder, on the main device too (`main_path`: the same folder there): only then is it synced.
    Returns (message, config): a message not in TRACKED changed nothing."""
    main = get_main_device(config)
    folder, problem = name_to_track(config, device_name, path, main_path)
    if problem:
        return problem, config
    new_on_main = False
    if main_path and main and main != device_name:
        msg, config = track_folder(config, main, main_path, direction, append_strategy_to_file_endings, folder)
        if msg not in TRACKED:
            hint = ". Give that one another name in its settings, then add this one" if msg == FOLDER_NAME_TAKEN else ""
            return f"{msg} (on {main}){hint}", config
        new_on_main = msg == FOLDER_TRACKING_ADDED

    msg, config = track_folder(config, device_name, path, direction, append_strategy_to_file_endings, folder)
    if msg not in TRACKED:
        if new_on_main:
            synclib.untrack_folder(config, main, folder)
            _drop_unused_folders(config)
            save_config_debug(config)
        return f"{msg} (on {device_name})", config
    if msg == FOLDER_TRACKING_ALREADY_ADDED and not new_on_main:
        return f"{folder} is already synced with {device_name}. Its gear button changes its settings", config
    if msg != FOLDER_TRACKING_ADDED:        # it was half set up: as chosen now
        settings = config[CONFIG_FOLDERS_KEY_NAME][folder]
        settings.setdefault("devices_direction", {})[device_name] = direction
        settings.setdefault("devices_append_strategy_to_file_endings", {})[device_name] = \
            list(append_strategy_to_file_endings)

    for setting in FOLDER_SETTINGS:
        if folder_settings.get(setting):
            config = add_sync_folder_settings(setting, config, folder, *folder_settings[setting])
    save_config_debug(config)
    return msg, config


def remove_device(config, device_name):
    """Forget a device: its folders, its links and its records. No file of yours is touched."""
    synclib.remove_device(config, device_name)
    _drop_unused_folders(config)
    save_config_debug(config)
    return config


def untrack_folder(config, device_name, folder_name):
    """Stop syncing `folder_name` with `device_name`. The main device keeps it while another device uses it."""
    synclib.untrack_folder(config, device_name, folder_name)
    main = get_main_device(config)
    others = [name for name, dev in config[CONFIG_DEVICES_KEY_NAME].items()
              if name != main and folder_name in dev.get("tracked_folders", [])]
    if main and main != device_name and not others:
        synclib.untrack_folder(config, main, folder_name)
    _drop_unused_folders(config)
    save_config_debug(config)
    return config


NOT_A_LINK = "not a link"
NO_LINK = "no link"
UNREACHABLE = "unreachable"


def folder_link(device_name, folder_name) -> Path:
    """DEVICES/<device>/<folder>: the only record of where a device keeps a folder."""
    return Path(DEVICES_DEFAULT_PATH) / device_name / folder_name


def folder_location(device_name, folder_name) -> dict:
    """Where `folder_name` is on `device_name`, and what is wrong with it.

    `problem` is None, NOT_A_LINK (a plain folder sits where the link should be:
    comparing would read that copy, not the device's folder), NO_LINK, or
    UNREACHABLE (the link points nowhere, e.g. the device is unplugged).
    """
    link = folder_link(device_name, folder_name)
    if link.is_symlink():
        target = os.readlink(link)
        return {"path": target, "problem": None if os.path.isdir(link) else UNREACHABLE}
    if link.exists():
        return {"path": str(link.resolve()), "problem": NOT_A_LINK}
    return {"path": None, "problem": NO_LINK}


def relocate_folder(config, device_name, folder_name, new_path):
    """Point `folder_name` on `device_name` at `new_path`.

    What was synced before no longer says anything about the new place, so it starts over: files missing there are
    new, not deleted. A plain folder found where the link should be is moved aside, never deleted.
    Returns (message, config); the message says where it was moved, if it was.
    """
    new_path = os.path.abspath(new_path)
    if not os.path.isdir(new_path):
        raise ValueError(f"{new_path} is not a folder")
    root = config[CONFIG_DEVICES_KEY_NAME][device_name]["path"]
    if os.path.commonpath([new_path, os.path.abspath(root)]) != os.path.abspath(root):
        raise ValueError(f"{new_path} is not on {device_name} (its folders are under {root})")
    link = folder_link(device_name, folder_name)
    link.parent.mkdir(parents=True, exist_ok=True)
    message = f"{folder_name} on {device_name} is now {new_path}"
    if not link.is_symlink() or os.path.realpath(link) != os.path.realpath(new_path):
        synclib.forget_synced_files(config, device_name, folder_name)
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        import time
        aside = Path(DEVICES_DEFAULT_PATH) / "set_aside" / device_name / \
            f"{folder_name} {time.strftime('%Y-%m-%d %H-%M-%S')}"
        aside.parent.mkdir(parents=True, exist_ok=True)
        link.rename(aside)
        message += f". The copy that was in its place was moved to {aside.resolve()}"
    link.symlink_to(new_path, target_is_directory=True)
    tracked = config[CONFIG_DEVICES_KEY_NAME][device_name].setdefault("tracked_folders", [])
    if folder_name not in tracked:
        tracked.append(folder_name)
    save_config_debug(config)
    return message, config


def folder_problems(config, folder_name, device_names) -> list:
    """Human readable reasons `folder_name` cannot be compared between `device_names`."""
    return [text for _, text in _problems_by_device(config, folder_name, device_names)]


def devices_to_relink(config, folder_name, device_names) -> list:
    """The devices among `device_names` whose link to `folder_name` is wrong and that are plugged in now."""
    devices = config[CONFIG_DEVICES_KEY_NAME]
    return [device for device, _ in _problems_by_device(config, folder_name, device_names)
            if os.path.isdir(devices.get(device, {}).get("path", ""))]


def _problems_by_device(config, folder_name, device_names):
    main = get_main_device(config)
    for device in device_names:
        location = folder_location(device, folder_name)
        if location["problem"] == NOT_A_LINK:
            yield device, f"on {device} it is a separate copy, not linked to the real folder"
        elif location["problem"] == NO_LINK:
            yield device, f"no location set on {device}"
        elif location["problem"] == UNREACHABLE and device == main:
            yield device, f"on {device} it points to {location['path']}, which does not exist"


def _drop_unused_folders(config):
    used = {f for dev in config[CONFIG_DEVICES_KEY_NAME].values() for f in dev.get("tracked_folders", [])}
    for name in list(config.get(CONFIG_FOLDERS_KEY_NAME, {})):
        if name not in used:
            config[CONFIG_FOLDERS_KEY_NAME].pop(name)


def _other_names(folder_name, locations):
    """What to add when the folder is called in another way on the devices. `locations`: the main one's first."""
    here, there = (os.path.basename(os.path.normpath(location["path"] or folder_name)) for location in locations.values())
    if here == there:
        return f", where it is {here}" if here != folder_name else ""
    if here == folder_name:
        return f", where it is {there}"
    return ", as " + " and ".join(f"{name} on {device}" for name, device in zip((here, there), locations))


_sizes = {}         # {path of a record: (its date, the size of the files in it)}


def synced_size(device_name, folder_name):
    """Bytes the main device had in the folder when it was last in step with this one, or None. It is read from the
    record of the synced files, not from the disks, which would take long."""
    path = synclib.synced_files_path(device_name, folder_name)
    try:
        date = os.stat(path).st_mtime_ns
        if _sizes.get(path, (None,))[0] != date:
            with open(path) as f:
                files = json.load(f)["files"]
            _sizes[path] = date, sum(on_main[0] or 0 for on_main in files.values())
        return _sizes[path][1] or None
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None


def list_folders(config, device_names, selected_device=None) -> list:
    """Folders shared between the main device and the selected secondary device."""
    main = get_main_device(config)
    if not main or not selected_device or main == selected_device:
        return []

    main_config = config.get(CONFIG_DEVICES_KEY_NAME, {}).get(main, {})
    main_folders = set(main_config.get("tracked_folders", []))

    sel_config = config.get(CONFIG_DEVICES_KEY_NAME, {}).get(selected_device, {})
    sel_folders = set(sel_config.get("tracked_folders", []))

    # Find folders shared between main and the selected device
    shared_folders = main_folders.intersection(sel_folders)
    main_path = main_config.get("path", "")

    folders = []
    tracked_settings = config.get("tracked_folders", {})
    for folder_name in shared_folders:
        folder_config = tracked_settings.get(folder_name, {})
        folder_icon = folder_config.get("icon", "folder")

        locations = {device: folder_location(device, folder_name) for device in (main, selected_device)}
        problems = folder_problems(config, folder_name, [main, selected_device])
        row = {
            "name": folder_name,
            "subtitle": ("Can't compare: " + "; ".join(problems)) if problems
            else f"Shared between {main} and {selected_device}{_other_names(folder_name, locations)}",
            "problems": problems,
            "size": synced_size(selected_device, folder_name),
            "locations": locations,
            "partial": folder_direction(config, selected_device, folder_name) == PARTIAL,
            "relink_on": devices_to_relink(config, folder_name, [main, selected_device]) if problems else [],
            "detail": {"devices": f"{main}, {selected_device}"},
            "badge": "Shared",
            "icon": folder_icon,
        }
        folders.append(row)

    # Tracked on the selected device only: not synced until the main device tracks it too
    for folder_name in sel_folders - main_folders:
        found = find_counterpart(main_path, folder_name) if main_path and os.path.isdir(main_path) else None
        where = f" — found at {os.path.relpath(found, main_path)}" if found else ""
        folders.append({
            "name": folder_name,
            "subtitle": f"Not set up on {main} yet{where}",
            "detail": {"devices": selected_device},
            "badge": "Missing",
            "icon": "folder",
            "missing_on": main,
            "found": found,
        })

    return sorted(folders, key=lambda row: row["name"])

