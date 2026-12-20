"""
GUI backend bridge: wraps synclib/cmd_frontend functionality without
modifying them. Captures stdout (tqdm / prints) and routes it to a callback.
"""
import io
import os
from contextlib import redirect_stdout
from pathlib import Path

from noserversync.synclib import CONFIG_FOLDERS_KEY_NAME
from noserversync.synclib import (
    CONFIG_PATH, CONFIG_DEVICES_KEY_NAME, DEVICES_DEFAULT_PATH,
    load_config as _load_config, save_config, set_main_device,
    get_main_device, add_tracking_to_folder, add_sync_folder_settings, FOLDER_SETTINGS,
    init_sync_tracker,
)
from noserversync.synclib import add_device as _add_device

MODE_DIFF = "diff"
MODE_SYNC = "sync"


def _capture(fn, *args, **kwargs):
    """Run a synclib function, capturing its print output."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        result = fn(*args, **kwargs)
    return result, buf.getvalue()


def _ensure_config():
    """Ensure config file exists by running init_sync_tracker if needed."""
    if not os.path.exists(CONFIG_PATH):
        init_sync_tracker(path=CONFIG_PATH)


def load_config():
    """Load or initialize configuration. Creates config.yml automatically if missing."""
    _ensure_config()
    return _load_config()


def list_devices(config) -> list:
    """List all devices with their types and connection status."""
    main = get_main_device(config)
    rows = []

    for name, dev in config[CONFIG_DEVICES_KEY_NAME].items():
        connected = Path(dev["path"]).exists()

        rows.append({
            "name": name,
            "subtitle": f"{dev['type']} — {dev['path']}",
            "connected": connected,
            "is_main": name == main,
            "type": dev.get("type", "COMPUTER"),
            "badge": "main" if name == main else ("online" if connected else "offline"),
        })

    return rows


def save_config_debug(config):
    """Write config.yml (its folder too, the first time)."""
    Path(CONFIG_PATH).parent.mkdir(parents=True, exist_ok=True)
    save_config(config)


def add_device(config, device_name, mount_path, device_type, device_direction, set_as_main=False):
    """Add a device and persist to disk."""

    (msg, config), out = _capture(
        _add_device, config, name=device_name, mount_path=mount_path, device_type=device_type
    )

    if set_as_main:
        config = set_main_device(config, device_name)

    save_config_debug(config)
    return msg, config


def find_counterpart(device_path, folder_name, max_depth=4):
    """A folder called `folder_name` inside `device_path` (breadth first, hidden folders skipped), or None.

    NoServerSync pairs folders across devices by name, so the main device's copy
    is usually there under the same name.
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


def track_folder(config, device_name, path, direction="bidirectional", append_strategy_to_file_endings=()):
    """Track the folder at `path` on `device_name` (it must be inside the device); persists."""
    dev = config[CONFIG_DEVICES_KEY_NAME][device_name]
    rel = os.path.relpath(path, dev["path"])
    (msg, config), out = _capture(
        add_tracking_to_folder, config=config, device_name=device_name, relative_path=rel,
        direction=direction, append_strategy_to_file_endings=list(append_strategy_to_file_endings),
        devices_symlink_path=DEVICES_DEFAULT_PATH)
    save_config_debug(config)
    return msg, config


def add_folder(config, device_name, path, direction, append_strategy_to_file_endings,
               folder_settings, icon=None, main_path=None):
    """Add a folder tracking and persist to disk.

    `main_path` is the same folder on the main device: a folder is only synced
    once both devices track it.
    """

    dev = config[CONFIG_DEVICES_KEY_NAME][device_name]
    rel = os.path.relpath(path, dev["path"])

    (msg, config), out = _capture(
        add_tracking_to_folder,  # This one doesn't shadow, it's fine
        config=config,
        device_name=device_name,
        relative_path=rel,
        direction=direction,
        append_strategy_to_file_endings=append_strategy_to_file_endings,
        devices_symlink_path=DEVICES_DEFAULT_PATH
    )

    folder = path.rstrip("/").split("/")[-1]

    if icon:
        config[CONFIG_FOLDERS_KEY_NAME][folder]["icon"] = icon

    for setting in FOLDER_SETTINGS:
        vals = folder_settings.get(setting, [])
        if vals:
            config = add_sync_folder_settings(setting, config, folder, *vals)

    main = get_main_device(config)
    if main_path and main and main != device_name:
        main_msg, config = track_folder(config, main, main_path, direction, append_strategy_to_file_endings)

    save_config_debug(config)
    return msg, config


def remove_device(config, device_name):
    """Forget a device: its folders, its links and its file lists. No file of yours is touched."""
    import shutil
    config[CONFIG_DEVICES_KEY_NAME].pop(device_name, None)
    for settings in config.get(CONFIG_FOLDERS_KEY_NAME, {}).values():
        for key in ("devices_direction", "devices_append_strategy_to_file_endings", "devices_sync"):
            (settings.get(key) or {}).pop(device_name, None)
    if config.get("sync", {}).get("main_device") == device_name:
        config["sync"]["main_device"] = None
    links = Path(DEVICES_DEFAULT_PATH) / device_name
    if links.is_dir():
        for link in links.iterdir():           # links to the device's folders, not the folders
            if link.is_symlink() or link.is_file():
                link.unlink()
        shutil.rmtree(links, ignore_errors=True) if not any(links.iterdir()) else None
    _forget_file_lists(device_name)
    _drop_unused_folders(config)
    save_config_debug(config)
    return config


def untrack_folder(config, device_name, folder_name):
    """Stop syncing `folder_name` with `device_name`. The main device keeps it while another device uses it."""
    devices = config[CONFIG_DEVICES_KEY_NAME]
    _untrack(config, device_name, folder_name)
    main = get_main_device(config)
    others = [name for name, dev in devices.items()
              if name != main and folder_name in dev.get("tracked_folders", [])]
    if main and main != device_name and not others:
        _untrack(config, main, folder_name)
    _drop_unused_folders(config)
    save_config_debug(config)
    return config


def _untrack(config, device_name, folder_name):
    dev = config[CONFIG_DEVICES_KEY_NAME].get(device_name)
    if not dev or folder_name not in dev.get("tracked_folders", []):
        return
    dev["tracked_folders"].remove(folder_name)
    settings = config.get(CONFIG_FOLDERS_KEY_NAME, {}).get(folder_name, {})
    for key in ("devices_direction", "devices_append_strategy_to_file_endings", "devices_sync"):
        (settings.get(key) or {}).pop(device_name, None)
    link = Path(DEVICES_DEFAULT_PATH) / device_name / folder_name
    if link.is_symlink():
        link.unlink()
    _forget_file_lists(device_name, folder_name)


def _forget_file_lists(device_name, folder_name="*"):
    for pattern in (f"{device_name}_{folder_name}_.sync_file_list.json",
                    f"{device_name}_with_*_{folder_name}_.sync_file_list.json",
                    f"*_with_{device_name}_{folder_name}_.sync_file_list.json"):
        for path in Path(DEVICES_DEFAULT_PATH).glob(pattern):
            path.unlink()


def _drop_unused_folders(config):
    used = {f for dev in config[CONFIG_DEVICES_KEY_NAME].values() for f in dev.get("tracked_folders", [])}
    for name in list(config.get(CONFIG_FOLDERS_KEY_NAME, {})):
        if name not in used:
            config[CONFIG_FOLDERS_KEY_NAME].pop(name)


def list_folders(config, device_names, selected_device=None) -> list:
    """Folders shared between the main device and the selected secondary device."""
    try:
        main = get_main_device(config)
    except Exception as e:
        return []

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

        row = {
            "name": folder_name,
            "subtitle": f"Shared between {main} and {selected_device}",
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

