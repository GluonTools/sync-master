# Sync Master: review and roadmap

What is left to do from the review of 2026-12-22. Every item has an ID, where it
is, the problem and the fix. *(read)* marks what was found by reading the code
only. `[lib]` = NoServerSync's `synclib.py`; `[app]` = this repository, where file
names are in `src/sync_master/NoServerSyncGUI/`.

## Done

S1, B1 to B12, R1 to R7, S2, S3, S4, S6, C2, C3, C6, G2, G3, G4, G6; and in
part R8, R9, G1, G5, G8, C4. The tests (`tests/test_sync_master.py`, and in
NoServerSync `tests/test_robustness.py`) say what each one guarantees. Where the
result differs from the plan:

- **Trash (S4)**: above a limit (1 GB, in Settings) the app asks whether to clean
  it up; nothing is deleted from it without asking.
- **Copies (R3)**: files are not flushed one by one, which is slow on USB. All are
  flushed at the end, before anything is recorded as synced.
- **Watching devices (G4)**: the desktop says when something is mounted, and the
  app still looks every 30 s for what it does not announce. Looking at devices
  and their folders is off the interface thread. What is left is G9.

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

- **R8** `[lib]`: names. Two files that differ only in upper and lower case, and
  names with `:` or `?`, cannot both be on FAT/exFAT: they fail with a clear
  reason, but could be pointed out before syncing. Accents may be encoded
  differently by Apple devices, which shows a file as two *(read)*. Empty folders
  are not synced.
- **R9** `[lib]`: `cmd_frontend.py` and `do_sync` still `print`.

## Security

- **S5** *(read)*: **files that run by themselves**. Warn when new or changed
  files from a device include scripts, `.desktop` files, `.git/hooks`, or shell
  start-up files.
- **S7** `pyproject.toml:9`: the pinned commit is only on NoServerSync's branch
  `ia_code_cleanup`, which stays apart from `main` on purpose: it shows where AI
  started to be used. Do not merge it. If it were deleted, installs could break:
  a tag on the pinned commit, without merging, would prevent it.
- **S8**: the README says the stick is not encrypted and how to do it; see F7.

## Interface

- **G1. Refresh without rebuilding** the folder list too (the device list and the
  progress bars already do), which loses the keyboard focus.
- **G5. Change afterwards** what is fixed today: main device, sync direction,
  append endings, device name and path.
- **G7. Sync window**: filter by name, total sizes, image previews, date and size
  columns, and the current file while copying.
- **G8. Small ones**: badge colours for dark mode; labels for screen readers;
  unticked folders remembered per device; "Keep both" renamed when the append
  strategy will be used.

- **G9. The rest of the disk access** still on the interface thread: adding a
  device or folder, checking the paths typed in those dialogs, changing a
  folder's location, and the sync window's file details. A stuck device can still
  freeze those *(read)*.

## Code and tests

- **C1. A proper API in `[lib]`**: a `Store(path)` object instead of paths
  relative to the working directory (the app must `chdir` today), and dataclasses
  instead of nested dicts. The window and the command line already share
  `classify_linked_files` and `sync_files`.
- **C4. Harder tests**: a small FAT image and a really full disk. (Random edits,
  skips and failures are tested.)
- **C5. A log file** of every action, without file contents.

## Features, by value for effort

| ID | Feature | Effort | Needs |
|---|---|---|---|
| F1 | **Trash and history window**: browse, restore, empty, undo the last sync | medium | – |
| F2 | **Check when plugged in**, with a notification; never syncs alone | small | – |
| F3 | **Check all, and one summary** for all folders of a device | small | – |
| F4 | **Eject** button after syncing | small | – |
| F5 | **Verify**: compare all contents to find silent damage | small | – |
| F6 | **Ignore patterns** (`*.tmp`, `**/node_modules`) with presets and a preview | medium | – |
| F7 | **Encrypted device copy** (use an existing tool such as `age` or gocryptfs) | large | C1 |
| F8 | **Three-way merge** for text conflicts, from a saved base version | large | – |
| F9 | **Detect renames**, instead of delete and add | medium | hashes in the record |
| F10 | **Command line** `sync-master check / sync --dry-run`, with JSON output | small | C1 |

Not advised for now: automatic syncing without review, and network sync. Both
weaken what makes the app safe and simple.

## Suggested order

1. S7 (a tag, the user's decision).
2. G1, G5, and F1 to F4.
3. S5, R8, G7, G8.
4. C1, then the rest. C1 changes the design: agree on it with the user first.

## Limits

Not tested: real USB sticks, iPads and phones, FAT/exFAT, very large folders
and the published `.deb`.
