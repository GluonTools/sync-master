Sync Master for Linux: Ubuntu 24.04 or newer, Debian 13 or newer, and systems
based on them. Download the `.deb` below and open it with your software
installer, or run:

    sudo apt install ./sync-master_*_all.deb

It adds itself to the app menu. Other distributions:
[see the README](https://github.com/GluonTools/sync-master#install).

## New in 0.2.0

- Files that could not be synced are listed with the reason, with **Retry**.
- What changed is found file by file: skipped deletions stay deletions, and a
  file replaced by an older one is noticed.
- Another device, or none, at a device's place is noticed, and many deletions at
  once are pointed out.
- Files edited after the check are left alone. An interrupted copy leaves no
  half file.
- Replaced and deleted files are kept in a trash; above 1 GB the app asks whether
  to clean it up.
- Fixed: removing a device whose name was a path deleted the files in that folder.
- The app says when there is a newer version (Settings can turn it off).

At the first check, files that had become different without notice may show as
changed on both sides.
