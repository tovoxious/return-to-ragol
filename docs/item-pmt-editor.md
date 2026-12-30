# ItemPMT Editor and the Item Pack hack

`ItemPMT Editor.exe` (version 1.3.3.0, the community tool for editing `ItemPMT.prs`) cannot safely open a PMT that contains the three pack tools. This page explains why, and how to edit the PMT anyway with the fixed copy that is in this repository.

## What goes wrong with the stock editor

- Opening our PMT shows wrong star numbers on rare weapons, armor and units (for example Partisan 10, Halbert 50 instead of 1, 2).
- Saving it, even with no edits at all, throws the whole star table away (612 entries become 4 zeros). In the game every rare then shows as a plain green item without stars and without the yellow name.
- Typing star values back in by hand does nothing: they are never written to the file.
- It happened to a PMT the author never meant to change: File > Save is the only thing in the editor that writes a PMT (it never saves on its own), and one Save is enough.

Nothing in the hack, the game, GCFT or newserv is at fault. The game reads the star table from the position stored in the file, and our file has all 612 entries.

## Why (for the record)

The editor assumes every tool has a lower item ID than every weapon, armor and unit, so it takes "highest tool ID + 1" (`ItemPMT.MaxTool`) as the first item ID of the star table, and reads and writes each star at `item ID - MaxTool`. On the original file that is 148, which equals the file's own `StarValueBaseIndex`. The pack tools have IDs 831 to 833 (they must: those are the next free positions in the name and description text), so `MaxTool` becomes 834. Every star is then read from the wrong place, and on save the table length (`MaxDesc - MaxTool + 1`, which is 1, padded to 4) leaves room for nothing and every item is skipped.

## The fix: `tools/editor/ItemPMT Editor (RtR).exe`

A copy of the editor with three changes. It replaced v3 on 2026-12-04, for release 1.3.0c8, and has no version number on purpose (tovox: 1.3.0c8 is meant as the last content release apart from fixes; we revisit only if a real reason comes up). Nothing else in the program is different. `tools/editor/patch_editor.py` rebuilds it from the original editor (it checks the original's SHA-256 first), so the changes can be reviewed and repeated:

```
python tools/editor/patch_editor.py "<ItemPMT Editor.exe, version 1.3.3.0>" "ItemPMT Editor (RtR).exe"
```

1. Stars (since v2, 2026-11-01). `CalculateMaxValues` now ignores tools whose ID is 760 or more when it works out `MaxTool` and `MaxDesc` (760 is just past the last star table position, 759). 100 bytes changed, all inside that method.
2. Names (since v3, 2026-11-26). The pack tools show their real names (Rico's Blessing, Elly's Grace, Soul of Heathcliff) without any extra file, and since the RtR editor the 21 S-Rank weapons of 1.3.0c8 that have their own name entry (IDs 834 to 854) show as the weapon they copy plus "(S-Rank)", for example "MAGICAL PIECE (S-Rank)"; see the next section.
3. S-Rank weapons (since the RtR editor, 2026-12-04). The editor numbers the special attacks' star entries right after the highest weapon ID. The 21 S-Rank weapons with IDs 834 to 854 would have pushed those entries to 854 and up: the specials would show 0 stars and a save would write zeros over the real ones. `CalculateMaxValues` now ignores weapons whose ID is 760 or more for that number (`MaxWeapon`), but still counts them for the end of the star table (`MaxDesc`), so their own stars are read and written too.

- Original editor SHA-256: `392fcb7943ad40600ed375e14fdfa1818c648cbec98aadda04cd17bf21b43b3c`
- RtR editor SHA-256: `fca40b50cfc04116f9457636fe2a276cfd6ddd8e49a6ccee79939e9dc9d1d3ad` (1,300,480 bytes)
- v3 (stars and pack names, replaced by the RtR editor) SHA-256: `bda01ab2f6df69dc6cac91a3e426550fcc38942525a238791aed6f9c5b29130f`
- v2 (stars only, replaced by v3) SHA-256: `164109dd674ef23e06b402148b36c48697723f126431893c2f18107530f80393`

It is a third party program with small changes. It is not ours and names no author or license; see [credits](../CREDITS.md). If it is yours and you want it taken down, please tell us.

What was tested, by running the editor's own load and save code without a window (the results are in `docs/research/game-program.md`):

- Our pack PMT opens with the right stars, and open + save with no edits gives a file identical to the original in content.
- Changing a pack tool's price and saving changes only that price.
- The original RtR PMT still opens and saves exactly as before.
- The program starts normally.

What was tested for the RtR editor (2026-12-04), with `tools/editor/check_editor.ps1`, which runs the editor's own File > Open and File > Save code without a window (`tests/test_editor_patch.py` runs it on every test run):

- The 1.3.0c8 PMT: `MaxTool` 148, `MaxDesc` 855, 708 stars, 855 names; the specials' stars sit at IDs 459 to 499 again; open and save with no edits gives a file equal in content (newserv decode) to the original, with the grown event boxes (53, 63 and 41 entries), the 42 RangedSpecials and all stars.
- The 1.2.3c7 PMT still opens and saves with the same content.
- The program starts and shows its window.

Not tested: a file saved by v2, v3 or the RtR editor in the game itself, other game versions or other mods (the star change does nothing unless a tool has an ID of 760 or more), and the editor's "Add entry" buttons for tools, armor and units, or its Patch menu, on a file that contains the pack tools or the 1.3.0c8 S-Ranks (they use the same numbers; adding a weapon now takes ID 460 and shifts every ID above it, the S-Rank ones too).

## The names are built in (v3 and the RtR editor)

The editor takes item names from a file called `item_names.txt` in the same folder as the PMT it opens, and otherwise from a list inside the program. In the original and in v2 that list stops at ID 832, so the pack tools show up as "Geung-si", "Unused Mag01" and "Out of bounds", and an `item_names.txt` had to be copied next to the PMT to fix that. In v3 the list inside the program has the pack names on IDs 831 to 833 and every other line is unchanged, so no extra file is needed. The RtR editor adds IDs 834 to 854, the S-Rank weapons of 1.3.0c8 with their own name entry, as "<name of the weapon it copies> (S-Rank)" (the editor's own spelling of that weapon, which tells apart weapons that share a name, as in "AGITO (1975)"). The names are display only; the editor never saves them into the PMT.

- An old `item_names.txt` next to a PMT still wins over the built-in list. The copies made from this repository stop at ID 833, so with one of them the 21 S-Rank entries show without names: delete it.
- How: the longer list does not fit where the program keeps its resources, so v3 carries all of them, with the longer list, in a new part at the end of the program file (that is why v3 is bigger than v2). The other resources are byte for byte the same.

What was tested for v3 (2026-11-26): the program starts normally; its own name loading code, run without a window on a folder with no `item_names.txt`, gives 834 names ending in Rico's Blessing, Elly's Grace and Soul of Heathcliff; all its other resources load. The star code is identical to v2. Not yet seen: the names in the editor's window with a PMT open.

## Editing the PMT of the pack ISO, step by step

1. Extract `ItemPMT.prs` from the pack ISO with GCFT into a working folder. A file straight from the ISO is 16,194 bytes (our build). If it is a different size, someone has already saved it with an editor.
2. Open the PMT with `ItemPMT Editor (RtR).exe`. The stars should look normal (Partisan 1, Halbert 2, Glaive 3 ...) and the three pack tools should show their real names.
3. Make the changes and save. Give the saved file a new name rather than overwriting the only copy.
4. Put the file back into the ISO with GCFT. A PMT saved by the editor is a little larger than the one in our ISO (about 17,100 bytes against 16,194); if GCFT refuses the larger file, use `GcIso.replace` in `ragol/iso.py`, which handles files of a different size.
5. Test in the isolated Dolphin (`docs/setup.md`, section 7) before using it on a real card: rares must show yellow names with stars, and the packs must still work.

Rules for the pack tools:

- Do not change their IDs (831 to 833). The IDs line up with the game text and the hack's code.
- Prices can be changed (the hack's own values are 16,000, 32,000 and 48,000; see `data/packs.json`, which the retired `python -m ragol.build` used; since 2026-11-23 a price change would go into a release change list in `data/changes/`, otherwise the next build keeps the old prices back).
- Do not use "Add entry" on the Tool, Armor or Unit tabs, or the Patch menu, on this file until someone has tested them.

## If a PMT has already lost its stars

Do not open it in any editor and save it again. `tools/editor/restore_stars.py` is not a stand alone program: it needs Python, the project's own code and newserv, so it only runs inside a working copy of this repository that has been set up as in `docs/setup.md` (sections 3 to 5). Start it from the repository folder; the three files it is given can be anywhere (their full paths are passed on the command line). It puts a full star table back from a reference PMT (the original RtR one, or the one from the pack ISO) and keeps every other table in the broken file:

```
python tools/editor/restore_stars.py --broken <the damaged ItemPMT.prs> --reference <ItemPMT.prs with stars> --out <new file>
```

It refuses to write over its inputs, refuses a file that is not damaged, and decodes its own result again to check it. If someone had changed star values on purpose in the damaged file, those are lost (the damaged file has no stars at all) and must be entered again in the RtR editor. It also shows wrong stars for a damaged file, because there is nothing to show.

The repair was tried on the PMT the RtR author sent on 2026-11-01: it kept the weapon, special and photon color edits and the prices for the pack tools (80,000, 120,000 and 160,000, which differ from the hack's own values), and gave back all 612 stars.
