"""A log file of what the app does: which files were copied, deleted or restored, and what failed. Never contents."""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGERS = ("sync_master", "noserversync")
MAX_BYTES, OLD_FILES = 2_000_000, 2


def log_file() -> Path:
    state_home = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return state_home / "automatall" / "sync_master" / "sync-master.log"


class _OneLine(logging.Formatter):
    def format(self, record):       # a file name can have line breaks, and pass for another entry
        return "".join(c if c.isprintable() else repr(c)[1:-1] for c in super().format(record))


class _PrivateFile(RotatingFileHandler):
    def _open(self):                # it has the names of the user's files
        return open(self.baseFilename, self.mode, encoding=self.encoding, errors=self.errors,
                    opener=lambda path, flags: os.open(path, flags, 0o600))

    def handleError(self, record):  # a full disk must not stop a sync, nor fill the terminal
        pass


def start():
    """Write the log until `stop(handler)`. None if it cannot be written: the app works without it."""
    path = log_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = _PrivateFile(path, maxBytes=MAX_BYTES, backupCount=OLD_FILES, encoding="utf-8",
                               errors="backslashreplace")
    except OSError as error:
        logging.getLogger(__name__).warning("No log is kept: %s", error)
        return None
    handler.setFormatter(_OneLine("%(asctime)s %(levelname)s %(message)s"))
    for name in LOGGERS:
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        logger.addHandler(handler)
    return handler


def stop(handler):
    if handler is not None:
        for name in LOGGERS:
            logging.getLogger(name).removeHandler(handler)
        handler.close()
