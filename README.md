<img src="icon.svg" alt="" width="64" align="right">

# Sync Master

Keep folders in step between your computer and a USB stick, an external
drive or another mounted device, without any server or cloud. You register
devices and the folders to keep in sync; when a device is plugged in, the app
compares the folders, shows what is new, changed or deleted on each side, and
copies or deletes files only after you accept.

It is a window around the [NoServerSync](https://codeberg.org/akuasoma/NoServerSync)
library, which does the comparing and copying; its window title is
**NoServerSync**.

## Install

    automatall install sync_master

It needs Git (to fetch NoServerSync), GTK 4 and libadwaita, plus a C compiler
and the GObject-introspection and Cairo headers to build PyGObject; the
manager checks them and offers the install command. It needs Python 3.12 or
newer. Start it from the app menu, or with `sync-master`.

## Ideas

- **Device**: a place where files live, given by a name and a *mount path*
  (for example `/home/me` for the computer, `/media/me/USB` for a stick). The
  device type (COMPUTER, USB, IPAD, PHONE, DRIVE) only changes its icon. A
  device whose mount path exists is **Connected**, otherwise **Offline**.
- **Main device**: the device everything is compared against, usually this
  computer. Syncing always happens between the main device and one other
  device; two USB sticks are never synced with each other directly.
- **Folder**: a folder inside a device's mount path. A folder is synced
  between the main device and another device when both track a folder **with
  the same name** (only the last part of the path counts: `/home/me/Notes`
  and `/media/me/USB/backup/Notes` are both "Notes").
- **Sync direction**, set per folder and device:
  - `bidirectional`: new, changed and deleted files go both ways.
  - `from_main`: only what changed on the main device is proposed (new,
    changed and deleted files go from main to the device).
  - `to_main`: new files on the device are copied to main, and files changed
    on main are copied to the device. Deletions are never proposed, and files
    changed on the device are treated as conflicts (see Good to know).

## How to use

1. Press **+** next to **Devices** (**Add Device**). Fill in **Device name**
   and **Mount path** (or press the folder button to choose it), pick the
   **Device type**, and switch on **Set as main device** for the main one.
   **Add** stays greyed out until the path exists and the name is new.
2. Add the other device(s) the same way, with the switch off.
3. Click a device in the list (the main device cannot be selected; it is
   marked **MAIN DEVICE**). It shows **Selected to Sync** when connected.
4. Press **+** next to **Tracked Folders & Differences** (**Add Folder**) to
   track a folder of the selected device. In the dialog:
   - **Absolute path to folder**: must be inside the device's mount path.
   - **Sync direction**: see above.
   - **Append strategy file endings**, **Only file endings**, **Ignored file
     endings**, **Ignored paths**: space-separated lists, all optional.
     *Only file endings* (e.g. `md txt`) limits the folder to those files;
     otherwise files matching *Ignored file endings* or *Ignored paths*
     (e.g. `.git logseq/bak`) are left out.
5. The list shows the folders the selected device shares with the main
   device. Untick a folder's box to leave it out of checks (**Check
   disabled**).
6. Press **Check for differences**. Each ticked folder shows a progress bar,
   then **Nothing new to sync** or a **Do Sync** button.
7. **Do Sync** opens **Sync Decisions & Differences**, with one card per
   kind of change: *New files*, *Changed files* and *Deleted files*, each in
   both directions (for example `New files (laptop → usb)`). For each card
   choose:
   - **Accept Sync**: apply the whole list.
   - **Manual Sync**: pick file by file. For new and changed files, drag
     files between **Files to Sync** and **Files NOT to Sync (Skip)** (or use
     **Move All to Skip →** / **← Move All to Sync**). For deleted files, tick
     files and send them to **deleat** (delete them on the other side too),
     **add** (copy them back to the side where they were deleted) or **do
     nothing**. Press **Confirm Choices**.
8. When every card has a choice, press **Do Sync** at the bottom. The folder
   then shows **Just synced**.

## What syncing does to your files

- New and changed files are **copied** over the file on the other side
  (contents only; the copy gets a new modification date). A changed file
  **overwrites** the older version on the other side.
- Files deleted on one side are **deleted for good** on the other side (not
  moved to the trash), when you accept the *Deleted files* card or put them
  in **deleat**.
- Nothing happens until you press **Do Sync** in the decisions window.
- Changes are detected by modification time compared with the time of the
  last sync of that folder with that device. A file missing on one side counts
  as deleted if it was there at the last sync, and as new otherwise.

## Where it keeps its data

**Settings** in the menu (Ctrl+,) shows these paths, with buttons to open
each file or show it in the file manager, and **Reload Configuration** to read
`config.yml` again after editing it by hand.

- Devices and folders: `~/.local/share/automatall/sync_master/DEVICES/config.yml`
  (or under `$XDG_DATA_HOME`). The same `DEVICES/` folder holds one subfolder
  per device with links to its tracked folders, and the list of files seen at
  the last sync (`<device>_<folder>_.sync_file_list.json`).
- Folders unticked in the list: `~/.config/automatall/sync_master/config_gui.yml`
  (or under `$XDG_CONFIG_HOME`).

## Good to know

- **Add Folder** adds a folder to the selected device only (or the first
  non-main device if none is selected); the app cannot add a folder to the
  main device. A folder appears in the list only when the main device already
  tracks a folder with the same name, for example added with NoServerSync's
  own command line.
- The main device is chosen when adding a device; it cannot be changed, and
  devices and folders cannot be removed from the app (edit `config.yml`).
- The **Sync direction** in **Add Device** is not used; only the one in
  **Add Folder** counts.
- Files changed on both sides since the last sync (conflicts), including
  files that differ on both sides at the very first sync, are not listed and
  not synced by this app. For the same reason, **Append strategy file
  endings** (append the device's version to the main file instead of making
  a copy) has no effect here.
- A new file you skip can come back at the next check as **deleted** on the
  other side, because it was present at the last sync. Read the *Deleted
  files* cards carefully before accepting them.
- Two different folders with the same name are treated as the same folder.

## Develop

    uv run --project apps/sync_master sync-master   # run from a checkout
    uv run run_tests.py sync_master                  # its tests, headless
