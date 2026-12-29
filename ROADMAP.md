# Sync Master: review and roadmap

What is left to do from the review of 2026-12-22. Every item has an ID, where it
is, the problem and the fix. *(read)* marks what was found by reading the code
only. `[lib]` = NoServerSync's `synclib.py`; `[app]` = this repository, where file
names are in `src/sync_master/NoServerSyncGUI/`.

## Done

S1, B1 to B12, R1 to R7, S2, S3, S4, S6, S5, C2, C3, C5, C6, G1, G2, G3,
G4, G6, G9, F4; and in part R8, R9, G5, G8, C4, F1. The tests (`tests/test_sync_master.py`, and in
NoServerSync `tests/test_robustness.py`) say what each one guarantees. Where the
result differs from the plan:

- **Trash (S4)**: above a limit (1 GB, in Settings) the app asks whether to clean
  it up; nothing is deleted from it without asking.
- **Copies (R3)**: files are not flushed one by one, which is slow on USB. All are
  flushed at the end, before anything is recorded as synced.
- **Watching devices (G4)**: the desktop says when something is mounted, and the
  app still looks every 30 s for what it does not announce. Looking at devices
  and their folders is off the interface thread.
- **Stuck devices (G9)**: before changing something on a device, the app checks
  that it answers, and gives up after 3 s. If it stops answering right after
  that, the window can still freeze.
- **Files that run by themselves (S5)** are told by their name, and only pointed
  out: nothing is blocked.
- **Restoring (F1)** copies: the file stays in the trash too.

## Rules for whoever implements this

- `[lib]` fixes go in the NoServerSync repository, on its branch
  `ia_code_cleanup` (never merge it to `main`: the user does), with a test there.
  Then change the commit in `pyproject.toml`. To try both together:
  `PYTHONPATH=<NoServerSync checkout> python3 run_tests.py`.
- One item per commit. Write the failing test first; use temporary folders
  only, never real devices or `~/.local/share/automatall`.
- Run `python3 run_tests.py` (about 12 s, headless) before each commit.
- Never make the app delete or overwrite without keeping a copy in the trash.
- Keep old `config.yml` files and file lists readable, or migrate them.

## Robustness

- **R8** `[lib]`: empty folders are not synced. (Names and sizes a FAT/exFAT
  device cannot hold are said at the check. The file system is read from
  `/proc/self/mounts`; phones are told by their type or their `mtp:` address.)
- **R9** `[lib]`: `cmd_frontend.py` and `do_sync` still `print`.

## Security

- **S7** `pyproject.toml:9`: the pinned commit is only on NoServerSync's branch
  `ia_code_cleanup`, which stays apart from `main` on purpose: it shows where AI
  started to be used. Do not merge it. If it were deleted, installs could break:
  a tag on the pinned commit, without merging, would prevent it.
- **S8**: the README says the stick is not encrypted and how to do it; see F7.

## Interface

- **G5. Change afterwards** what is fixed today: main device and
  append endings.
- **G7. Sync window**: filter by name, total sizes, image previews, date and size
  columns, and the current file while copying.
- **G8. Small ones**: badge colours for dark mode; labels for screen readers;
  unticked folders remembered per device; "Keep both" renamed when the append
  strategy will be used.


## Code and tests

- **C1. A proper API in `[lib]`**: a `Store(path)` object instead of paths
  relative to the working directory (the app must `chdir` today), and dataclasses
  instead of nested dicts. The window and the command line already share
  `classify_linked_files` and `sync_files`.
- **C7. Split the large parts**: `main_window.py` (the folder rows, the checks and
  the trash question could be modules of their own), and `sync_files` `[lib]`
  (checking, doing and recording in one function).
- **C8. Trash work in Settings** (`_show_trash`, `_empty_trash`) runs in the
  interface's thread: with a very large trash the window stops for a while.
- **C9. Run outside Linux**, before F11 and F12. What is Linux only today: links to
  the folders in `DEVICES/` (on Windows they need a permission or Developer Mode),
  the check of FAT sticks (`/proc/self/mounts`), the lock between two programs
  (`fcntl`, missing on Windows), Windows' own forbidden names, phones (they are not
  folders on Windows or macOS), and the places of the settings, trash and log. The
  tests should run on both, on GitHub.
- **C4. Harder tests**: a small FAT image and a really full disk. (Random edits,
  skips and failures are tested.)

## Features, by value for effort

| ID | Feature | Effort | Needs |
|---|---|---|---|
| F1 | **Undo the last sync** in one step (restoring chosen files is done) | medium | – |
| F2 | **Check when plugged in**, with a notification; never syncs alone | small | – |
| F3 | **Check all, and one summary** for all folders of a device | small | – |
| F5 | **Verify**: compare all contents to find silent damage | small | – |
| F6 | **Ignore patterns** (`*.tmp`, `**/node_modules`) with presets and a preview | medium | – |
| F7 | **Encrypted device copy** (use an existing tool such as `age` or gocryptfs) | large | C1 |
| F8 | **Merge texts as git does**: keep a copy of each small text file at every sync, on the computer. With it, what changed on one side only is merged without asking, only lines changed on both are asked, and the solve window can show what was added (green) and deleted (red). Costs about the size of the text files; files not synced since stay as today. The window is done (`solve_window.py`, `texts.py`): this adds a third text to `texts.blocks` | medium | – |
| F9 | **Detect renames**, instead of delete and add | medium | hashes in the record |
| F10 | **Command line** `sync-master check / sync --dry-run`, with JSON output | small | C1 |
| F11 | **Installer for Windows**: an `.exe` or `.msi`, with GTK 4 and libadwaita inside | large | C9 |
| F12 | **Installer for macOS**: a `.dmg` with the app inside, signed and notarized by Apple (a paid developer account), or it opens only after a warning | large | C9 |
| F13 | **Keep names a device refuses** (`"`, `?`, `:`) as they are here, copying them with a similar character there and knowing it is the same file, as with accents. Today the app offers to rename them | medium | – |

Not advised for now: automatic syncing without review, and network sync. Both
weaken what makes the app safe and simple.

## Suggested order

1. S7 (a tag, the user's decision).
2. G5, F2, F3, and the rest of F1.
3. G7, G8.
4. C9, then F11 and F12 (Windows first or macOS first: the user's choice).
5. C1, then the rest. C1 changes the design: agree on it with the user first.

## Limits

Not tested: real USB sticks, iPads and phones, FAT/exFAT, very large folders
and the published `.deb`.
