"""Files that can run programs by themselves, or with one click: worth a look when they come from another device.

Told by their name only. Source code is not here: it runs only if someone runs it."""
from pathlib import PurePosixPath

ENDINGS = {".sh", ".bash", ".zsh", ".fish", ".desktop", ".run", ".appimage", ".service", ".exe", ".bat", ".cmd",
           ".ps1", ".msi", ".scr", ".vbs", ".lnk", ".jar", ".command"}
START_UP = {".bashrc", ".bash_profile", ".bash_login", ".bash_logout", ".bash_aliases", ".profile", ".zshrc", ".zshenv",
            ".zprofile", ".zlogin", ".zlogout", ".envrc", ".xprofile", ".xinitrc", ".xsession", ".xsessionrc",
            ".gitconfig", ".vimrc", ".exrc"}
FOLDERS = ((".git", "hooks"), (".config", "fish"), (".config", "autostart"), ("systemd", "user"))
FILES = ((".git", "config"), (".vscode", "tasks.json"), (".vscode", "settings.json"), (".idea", "workspace.xml"))


def can_run(rpath):
    path = PurePosixPath(rpath)
    parts = tuple(part.lower() for part in path.parts)
    if not parts or parts[-1].endswith(".sample"):          # as git's examples of hooks
        return False
    return (path.suffix.lower() in ENDINGS or parts[-1] in START_UP or parts[-2:] in FILES
            or any(pair in FOLDERS for pair in zip(parts[:-1], parts[1:-1])))
