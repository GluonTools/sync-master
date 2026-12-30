<img src="icon.svg" alt="" width="64" align="right">

# Sync Master

<!-- footprint-ai:start -->
[![AI footprint](.footprint-ai/badge.svg)](.footprint-ai/SUMMARY.md)
<!-- footprint-ai:end -->

Keep folders in step between your computer and a USB stick, an external
drive or another mounted device, without any server or cloud. You register
devices and the folders to keep in sync; when a device is plugged in, the app
compares the folders, shows what is new, changed or deleted on each side, and
copies or deletes files only after you accept.

It is a window around the [NoServerSync](https://codeberg.org/akuasoma/NoServerSync)
library, which does the comparing and copying.

## Install

On Ubuntu 24.04 or newer, Debian 13 or newer, and systems based on them:
download `sync-master_…_all.deb` from the
[latest release](https://github.com/GluonTools/sync-master/releases/latest)
and open it with your software installer, or in a terminal:

    sudo apt install ./sync-master_*_all.deb

It brings everything it needs and adds Sync Master to the app menu (the
command is `sync-master`). When there is a newer version, the app says so, with a
link: install the newer file the same way. To remove it, `sudo apt remove sync-master` (your devices and folders stay in your
home folder, see [Where it keeps its data](#where-it-keeps-its-data)).

### Other ways

On other Linux distributions, with
[uv](https://docs.astral.sh/uv/getting-started/installation/), Git, GTK 4,
libadwaita 1.5 or newer, a C compiler and the GObject-introspection and Cairo
headers (to build PyGObject) installed:

    uv tool install "git+https://github.com/GluonTools/sync-master.git"
    sync-master

Or with the [Micro Apps](https://github.com/GluonTools/micro-apps) manager,
which checks those for you: `micro-apps install sync_master`.

All of them use the same settings; install it only one way, or it appears
twice in the app menu.

## Ideas

- **Device**: a place where files live, given by a name and a *mount path*
  (for example `/home/me` for the computer, `/media/me/USB` for a stick). The
  device type (COMPUTER, USB, IPAD, PHONE, DRIVE) only changes its icon. A
  device whose mount path exists is **Connected**, otherwise **Offline**;
  **Waiting…** means it has not answered yet.
- **Main device**: the device everything is compared against, usually this
  computer. Syncing always happens between the main device and one other
  device; two USB sticks are never synced with each other directly.
- **Folder**: a folder inside a device's mount path. A folder is synced
  between the main device and another one. It is listed under its name on the
  main device, and can be called in another way on the other: `DCIM/Camera` on
  a phone can be `Pixel photos` on the computer. The gear button of a folder changes the
  name in the list; the folders on the devices keep theirs.
- **Sync direction**, set per device, and per folder if you want another one. New folders
  start with the device's. When it changes, the folders that had the same one change too:
  - `bidirectional`: new, changed and deleted files go both ways.
  - `from_main`: only what changed on the main device is proposed (new,
    changed and deleted files go from main to the device). The folder's line
    says how many other changes there are.
  - `to_main`: new and changed files go from the device to main, and nothing
    goes to the device: for example, the photos of a phone. Deletions are never
    proposed: a photo deleted on the phone stays on main.
  - `partial` (**Chosen files**, for a folder): the device has only the files and
    subfolders you choose, such as part of your music on a phone. See below.

  A file changed on both sides is a conflict in every direction: you are asked.
  Keeping main's version, or both, writes on the device; keeping the device's
  does not.

### Manage the files of a folder

**Manage Files…**, in the folder's line, shows the files on main, whatever the
sync direction, and on the device with the buttons at the top, if it is plugged
in. Select one or several to open, rename, move to another subfolder or delete
them: with the buttons, a right click, or F2 and Delete.

- It is done at once on the device you are looking at, and on the other one at
  the next sync, after you accept it and if the direction allows it.
- Nothing is replaced, and what you delete goes to the trash of Sync Master.
- Files that are not synced (ignored ones) are not shown, but go with the folder
  they are in.

The icon tells what each file is. In **Settings > File Types…** you can add
endings to music, pictures, documents, and the rest.

### Only some files on a device

With **Chosen files**, main has everything and the device only what you tick in
**Manage Files…**. It can be done with the device unplugged, and shows what will
be copied, taken off, and the free space.

- It starts with what the device has, so nothing changes until you choose.
- What is added later to a ticked folder goes to the device too.
- What is not ticked is taken off the device when you accept it, and stays on
  main. It is not put in the trash if main has the same file; pictures and
  videos of the same name and size count as the same.
- A file you delete on the device stays on main and is not chosen any more;
  **Restore** copies it again. A file new on the device is copied to main and
  stays chosen.
- A file deleted on main is deleted on the device, as always.
- What you rename or move on main stays as it was, ticked or not, and what is
  ticked is renamed on the device. A file both edited and renamed between two
  syncs counts as a new one.

## How to use

1. Press **+** next to **Devices** (**Add Device**). Drives and phones that are
   plugged in are listed under **Connected now**: click one to fill in the rest.
   Or write a **Name** and a **Path** (**Choose…** picks it), pick the **Type**, and
   switch on **Main device** for the main one. While **Add** is greyed out, a line
   below says why. The gear button of a device changes its name, path, type and sync direction later:
   its folders and what was synced are kept, and no file is moved.
2. Add the other device(s) the same way, with the switch off.
3. Click a device in the list (the main device cannot be selected; it is
   marked **MAIN DEVICE**). It shows **Selected to Sync** when connected.
4. Press **+** next to **Tracked Folders & Differences** (**Add Folder**) to
   track a folder of the selected device. In the dialog:
   - The first path is the folder on the device (pink), the other one the same
     folder on the main device (purple). It is filled in when a folder with the
     same name is found there; you can choose one with another name. **Choose…**
     picks a folder, and the buttons next to it copy the path or open it.
   - The three buttons between them are the **sync direction**: see above.
   - **What to leave out, and other options**: lists of files and subfolders, or
     file endings, to leave out; of the only endings to sync; and of the endings
     of texts to join when both sides changed them. Write one and press Enter: it
     becomes a badge, with a button to remove it.

   The gear button of a folder changes its direction and these lists later
   (not yet the endings to join).
5. The list shows the folders the selected device shares with the main
   device. A folder only the selected device tracks shows **Not set up on**
   *main* **yet**, with **Use It** (the same-named folder found on the main
   device) or **Choose Folder…**. Untick a folder's box to leave it out of
   checks (**Check disabled**). The unlink button stops syncing a folder with
   this device; on a device, it removes the device. Neither deletes a file.
6. Press **Check for differences**. Each ticked folder shows how far its check is,
   in three steps: reading the main device, reading the other one, and comparing.
   Each has its files and, after a few seconds, about how long it still takes.
   How many files there are to read is guessed from the last sync. Then it shows
   **Nothing new to sync** or a **Do Sync** button.
7. **Do Sync** opens the folder's sync window. On the left, the files sorted
   by what happened (*New on*, *Changed on*, *Deleted on* each device, and
   *Changed on both*), each group in folders as in the synced folder; click
   the arrows to open and close them. Next to each file and folder: what
   will happen to it, or **Undecided**. The first badge is the kind of
   change, by color: **Add** green, **Update** blue, **Delete** red,
   **Skip** orange. Then which way it goes, for example
   *computer → iPad*: the main device is always purple and the other
   device pink, as in the main window's device list.
   A closed group or folder shows the badge for everything inside; once
   opened, the badges move to the rows inside it.
   - Select rows as in a file manager: click, **Ctrl**+click, **Shift**+click,
     **Ctrl+A**, **Shift**+arrows. Selecting a folder or a group selects every
     file in it.
   - Decide for the selection with the buttons, the right-click menu or the
     keys **A** (Accept: do what the list proposes), **S** (Skip: leave the
     files as they are) and **R** (Restore: copy a deleted file back instead
     of deleting the other copy). Files changed on both sides can also be
     settled with **Keep** *device***'s**; **Accept** keeps both (the other
     device's version is saved next to the main one as a
     `_<device>_conflicted_copy`). **Accept All Undecided** accepts the rest
     (in a folder that goes one way, except the files changed on both).
   - A text file changed on both sides has **Solve by Hand…**: both versions at
     the sides and, in the middle, the result, which you can edit. What is the
     same is there already; for each difference choose one version, **Keep Both**
     or write your own. Green is on one device only, blue is different on each.
     **Use This Result** goes back to the list, and nothing is written until you
     press **Sync**: then both devices get the result, and both versions go to
     the trash.
   - A text file whose ending does not say so can be compared too: **Treat as
     Text**, for that file or for all with its ending. The folder's settings list
     them, under **Also text files**.
   - Right-click → **Show in Folder on** *device* opens the file manager on
     either device: a file in its folder, a folder itself. If it is not on
     that device yet, the closest folder that is.
   - The right side shows the selected file on both devices (size and date)
     and, for a text file, what differs between the two versions.
8. When nothing is **Undecided**, press **Sync**, and confirm the summary of
   what will be copied, replaced and deleted. **Stop** ends after the file being
   copied. The folder then shows **Just synced**. If some files failed, the
   window lists them and why, with **Retry**.

## What syncing does to your files

- Files **renamed** or moved to another folder on one side are renamed on the
  other, without copying them again. They are known by their size and date, so
  one that was also edited is copied as a new file. Some phones cannot move
  files to another folder: there it is copied, and the old one deleted.
- New and changed files are **copied** over the file on the other side, with
  their date and permissions. An interrupted copy never leaves half a file.
- Files deleted on one side are **deleted** on the other side, when you accept
  them; **Restore** copies them back instead.
- Every file a sync replaces or deletes, on any device, is kept in the
  **trash** on your computer. **Settings** shows how big it is, empties it, and
  puts files back with **Restore Files…**. **Trash** in the menu opens the same window,
  where you can go through them by folder or by sync, and look at one: each returns to the device it was on,
  and the next check offers it to the other side. The trash
  is never emptied on its own: when it takes more than 1 GB (you can change it),
  the app asks whether to clean it up. Private files stay in it until then.
- Nothing happens until you press **Sync** in the sync window. Files you skip,
  and files that failed, are shown again at the next check.
- The first check of a folder reads the files that have the same size on both
  sides, to tell if they are the same. Later ones read only what changed,
  and one that was interrupted does not read again what it had compared. Pictures and
  videos are compared by name and size the first time, unless you turn that off in the
  folder's settings (gear button).
- What a device cannot hold is said at the check, and not copied: on FAT and exFAT
  sticks and on phones, names with `: ? * " < > |` or that differ only in capitals, and on FAT
  files over 4 GB. For names, **Rename…** in the folder's row suggests others that
  work everywhere, to edit, accept or leave out. No file is replaced.
- Accents can be written in two ways that look the same, and Apple devices may use
  the other one. It is the same file for the app, and each device keeps its way.
  Only when one device has both at once does the app ask you to rename one.
- The sync window points out files coming from a device that can run programs
  (scripts, `.desktop` files, git hooks…). Accept only what you expect.
- A file edited after the check is left alone and listed as failed: check again.
- A file counts as changed when its size or date is not what it was when both
  sides last had the same. A file missing on one side counts as deleted if it
  was there then, and as new otherwise.
- **Just synced** means that everything is written on the device. Press the eject
  button on its line before unplugging it.

### When a device is not the right one

Each device except the computer gets a small file, `.noserversync_id`, that
tells it from others. If another stick is mounted at the same path, or nothing
is, the check says so instead of showing every file as deleted. If you replaced
or formatted the device, press **It Is** *device***…**: its folders start over.

When many files look deleted (all, or at least 10 and over a quarter), the sync
window warns you, and **Accept All Undecided** leaves those deletions out.

## Where it keeps its data

**Settings** in the menu (Ctrl+,) shows these paths, with buttons to open
each file or show it in the file manager, and **Reload Configuration** to read
`config.yml` again after editing it by hand.

- Devices and folders: `~/.local/share/automatall/sync_master/DEVICES/config.yml`
  (or under `$XDG_DATA_HOME`). The same `DEVICES/` folder holds one subfolder
  per device with links to its tracked folders, `.state/` (what each file was at
  the last sync), `.trash/`, and `config.yml.bak`, the last good configuration:
  if `config.yml` gets damaged, the app offers to go back to it.
- What was copied, deleted and restored, and what failed:
  `~/.local/state/automatall/sync_master/sync-master.log` (or under
  `$XDG_STATE_HOME`), up to 6 MB with the older ones. It has names of files, never
  contents, and stays on your computer. Look at it before sharing it.
- Folders unticked in the list: `~/.config/automatall/sync_master/config_gui.yml`
  (or under `$XDG_CONFIG_HOME`).

## Good to know

- Once a day, the app asks GitHub for the number of the latest version. It sends
  nothing about you or your files, and installs nothing. **Settings** has the
  switch to turn it off. It is the only time the app uses the internet.
- The main device is chosen when adding a device; it cannot be changed from
  the app (edit `config.yml`, see Settings).
- Links, pipes and empty folders are not synced. The folder's line says how many
  links and special files there are.
  Nor are files whose folder is a link on one of the devices, even if the other
  has them in a real folder.
  To sync a linked folder, add it as a folder of its own, choosing the link itself
  on the computer, and add its path to the first folder's ignored paths. The link
  can lead anywhere on the computer, if the device's type is COMPUTER.
- **Change…** (the folder button) makes the folder start over at its new place:
  what is missing there is new, not deleted.
- The devices are not encrypted: whoever finds the stick can read it. Format it
  with LUKS (GNOME Disks: *Password protect volume*) or VeraCrypt if that matters.
- Two folders of the main device with the same name can both be synced: give the first one
  another name in its settings (gear button), then add the other.

## Roadmap

Planned improvements to the app itself are in [ROADMAP.md](ROADMAP.md).

- Packages for other Linux distributions: an `.rpm` for Fedora and openSUSE, a
  PKGBUILD for Arch, and a Flatpak for the rest (it needs access to the
  mounted devices).
- Updates through the system's updater (an apt repository) instead of
  downloading each release.
- Windows and macOS.

## Develop

    uv run sync-master        # run from a checkout
    python3 run_tests.py      # the tests, headless
    python3 packaging/build_deb.py --check                # build the .deb in dist/ and open it, headless
    python3 run_tests.py --packaged build/deb             # the tests, on what was packaged
    PYTHONPATH=../NoServerSync python3 run_tests.py       # with a checkout of NoServerSync being changed

Releases: set the version in `pyproject.toml` and push the tag `v<version>`
(`git tag v0.1.0 && git push origin v0.1.0`). The *Release builds* workflow
builds the `.deb`, tests it on Ubuntu and Debian and publishes it.
