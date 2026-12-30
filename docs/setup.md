# Setup

These steps are for Windows, where we work. The Python tools need version 3.12 or newer.

## What you need

- Your own disc image of Phantasy Star Online Episode I & II Plus (USA, GPOE8P revision 2), and the RtR patches from the [wiki](https://return-to-ragol-pso.fandom.com). Without images the tools can still be read and part of the tests run.
- [newserv](https://github.com/fuzziqersoftware/newserv/releases/tag/v2026-09-02), version v2026-09-02. Put the contents of its `release.zip` into `tools/newserv`, so that `tools/newserv/newserv-windows.exe` exists.
- Dolphin, to play what you built.

## Install

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item local.example.json local.json
```

Then fill in `local.json`:

| Setting | What it is |
|---|---|
| `iso`, `iso_native` | GMK's RtR v1.1.0 BETA discs, Widescreen and Native. Only the tests of the Item Pack code use them |
| `newserv` | The newserv program |
| `releases` | Where the release images are: `RtR-1.3.4c8-Wide.iso` and `RtR-1.3.4c8-Native.iso` |
| `build` | Where the tools write |
| The rest | Dolphin's program and folders. Nothing in this repository uses them yet |

`local.json`, disc images and game files are ignored by git. Keep it that way.

## Test

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests that need an image or newserv are skipped when it is missing.

## Look into a release

```powershell
.\.venv\Scripts\python.exe -m ragol.gamedata
```

This reads the newest release image and writes `build/gamedata/<release>/gamedata.json`: items, drops, enemies, classes and shops in one file.

## Build a release

A release is the previous release's image plus a change list, `data/changes/<release>.json`. The image must match the SHA-256 in `ragol/config.py`.

```powershell
.\.venv\Scripts\python.exe -m ragol.release <release> --check
.\.venv\Scripts\python.exe -m ragol.release <release>
.\.venv\Scripts\python.exe -m ragol.release <release> --native
```

`--check` compares every change with the base image and writes nothing. The second line builds the Widescreen image, the third the Native one. Two builds never have the same SHA-256, because newserv encrypts the text files with a random key.

## Play safely

The game keeps the original game's ID, so Dolphin uses the same memory card for both. **Test with a separate Dolphin user folder** (start Dolphin with `-u <folder>`) and a copy of your card, never with your real one.

## Edit items

Read [item-pmt-editor.md](item-pmt-editor.md) first. The original ItemPMT Editor damages RtR's item table when it saves.
