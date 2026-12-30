Sync Master for Linux: Ubuntu 24.04 or newer, Debian 13 or newer, and systems
based on them. Download the `.deb` below and open it with your software
installer, or run:

    sudo apt install ./sync-master_*_all.deb

It adds itself to the app menu. Other distributions:
[see the README](https://github.com/GluonTools/sync-master#install).

## New in 0.4.0

- **Chosen files**, a new sync direction for a folder: the device has only the files and
  subfolders you tick, such as part of your music on a phone, and the computer keeps them
  all. **Manage Files…** shows the folder with sizes, a search, and what will be copied and
  taken off. Nothing is deleted on the computer because of it.
- Files and folders renamed or moved on one device are renamed on the other, instead of
  copied again and deleted. What is ticked for a device stays
  ticked, and what is not stays unticked.
- **Manage Files…**, in every folder: look at its files on the computer or on the device, and
  open, rename, move or delete them. What is deleted goes to the trash.
- **File Types…**, in the settings: say which endings are music, pictures, documents, and so
  on, to see them with that icon. More are known from the start, such as `.opus`.

## New in 0.3.2

- Each folder shows how much it holds and, after a check, how much there is to sync:
  `10 GB ← Sync 500 MB | 5% new`.
- Conflicts stand out, in orange with a warning sign, in the list and in the sync window.
- **Trash**, in the menu: go through what syncs replaced or deleted, by folder or by sync,
  and open a file to look at it before restoring it.
- **Solve by Hand…**: a text file changed on both devices opens with both versions side
  by side and the result in the middle, to choose one version, both, or write your own
  for each difference.
- **Treat as Text**: files with an unusual ending can be compared and solved like the
  other text files, one by one or all with that ending.

## New in 0.3.1

- Fixed: **Add Folder** refused a link on the computer that leads outside the
  computer's path, such as `Documents/Notes/Songs` leading to `Music/Songs`.
- A clearer **Add Folder** window: each device in its color, the sync direction as
  three buttons, and paths that can be copied and opened.
- The check says what it is doing: reading each device, then comparing, with the
  files, the data and about how long is left.
- A folder can have another name on each device: `Camera` on the phone and
  `Pixel photos` on the computer.
- The first check of a folder with many pictures and videos is much faster: the same
  name and size is enough. It can be turned off in the folder's settings.
- A check that is interrupted, by closing the app or unplugging the device, no longer
  starts from zero: what was compared is kept.
- A folder can be renamed in the list, in its settings. The folders on the devices keep
  their names. Two folders with the same name can now both be synced.
- **Device settings** (the gear button of a device): change its name, path or type. Its
  folders and what was synced are kept.
- The sync direction can be set for a whole device: its folders follow, unless you gave
  them another one.
- The folder button of a device opens it in the file manager, and that of a folder has
  **Open** for each device.
- A clearer **Add Device** window. Removing a device has the unlink icon, as folders:
  no file is deleted.
- What is left out of a folder is shown as badges, there and in its settings.
- The sync direction of a folder can be changed in its settings.
- **From the device to the main one** is now truly one way: files changed on the
  device are copied, not asked about, and those changed on the main device are not
  offered to it. This applies to folders already set to `to_main`.
- Security: a folder of a stick or phone that was replaced by a link is refused. It
  could have led a sync to your own files.
- Fixed: a folder moved, or whose settings changed, while it was being checked could
  show what no longer held, or files as deleted.
- Fixed: adding a folder again ignored the direction chosen, without saying so.
- Names that a phone refuses, with `" ? : * < > |`, are said at the check instead of
  failing with "Input/output error". **Rename…** suggests names that work: you can
  edit them, and nothing changes until you accept.
- Fixed: **About** did not open.
- Fixed: **Show in Folder** on a phone opened the App Center.

## New in 0.3.0

- Devices are noticed when you plug them in, and **Add Device** offers them.
- A slow or stuck device no longer freezes the window: it shows **Waiting…**.
- **Restore Files…** (in Settings) puts back what a sync replaced or deleted.
- An eject button on each device that can be ejected.
- Names and sizes that a FAT or exFAT stick cannot hold are said at the check,
  instead of failing during the sync.
- Files coming from a device that can run programs are pointed out.
- A log of what was copied, deleted and restored, on your computer only.
- The lists keep the keyboard focus and the selection when they are refreshed.
- Fixed: a phone unplugged without unmounting it made the device list fail.
- Fixed: files with accents in their names could look new, or deleted, on an
  iPad or another device that writes accents in another way.
- Fixed: files in a folder that is a link on one device were offered as new at
  every check, and always failed. Now they are listed as not synced.
