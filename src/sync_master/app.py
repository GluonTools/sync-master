"""
NoServerSync microApp entry point.

This file is ONLY the adapter for the microApp manager.
All internal logic lives in synclib.py / backend.py,
all UI lives in NoServerSyncGUI/ module.
"""
import logging
import os
import sys
from pathlib import Path

from .NoServerSyncGUI import logs
from .NoServerSyncGUI.gui_app import NoServerSyncGUIApp
from .NoServerSyncGUI.updates import app_version

log = logging.getLogger(__name__)

APP_ID = "org.agussomacal.NoServerSync"
APP_NAME = "NoServerSync"
APP_VERSION = "0.1.0"
APP_DESCRIPTION = "Serverless folder synchronization between devices"


def get_app_info() -> dict:
    """Metadata consumed by the microApp manager."""
    return {
        "id": APP_ID,
        "name": APP_NAME,
        "version": APP_VERSION,
        "description": APP_DESCRIPTION,
        "icon": "folder-sync-symbolic",
        "entrypoint": "main",
    }


def data_dir() -> Path:
    """Where NoServerSync's DEVICES/ folder (config.yml and device links) lives."""
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return data_home / "automatall" / "sync_master"


def main(parent=None, argv=None) -> int:
    """Called by the microApp manager to start the app."""
    # NoServerSync resolves DEVICES/config.yml against the working directory, so
    # without this every launch place (app menu, a terminal, the repo) would
    # read and write a different, mostly empty, device list.
    data_dir().mkdir(parents=True, exist_ok=True)
    os.chdir(data_dir())
    handler = logs.start()
    log.info("Sync Master %s started", app_version() or "(unknown version)")
    try:
        app = NoServerSyncGUIApp(application_id=APP_ID)
        app.props.register_session = False
        return app.run(argv if argv is not None else sys.argv)
    finally:
        logs.stop(handler)


if __name__ == "__main__":
    raise SystemExit(main())
