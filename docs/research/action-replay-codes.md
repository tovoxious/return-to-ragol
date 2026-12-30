# Building the Action Replay codes into RtR (research, 2026-12-06)

Most RtR players run a set of Action Replay codes in Dolphin, nearly all of them by Ralf, who published them on public forums. This page looks at whether Return to Ragol can do without them, by building the useful ones into the game: drop Ralf's tech boost codes, make every other code a permanent part of RtR, find a way to turn the item stats popup on and off, and name the bug each bug fix addresses. This is research only: no release was built and nothing changed for players. Everything below was read from the 1.3.0c8 executables (`PsoV3.dol` on both discs; 1.3.1c8 has byte for byte the same `PsoV3.dol` on both discs, SHA-256 `1863ceada291...` Wide and `be9183d71f6e...` Native, so everything here holds for 1.3.1c8) and the original PSO disc (Rev 2).

## In short

1. **The list has 27 Action Replay codes, 23 of them on.** This was the full list of 2026-12-06. The six codes players are asked to use now are in `data/GPOE8P.ini` (Dolphin) and `data/GPOE8P.txt` (GameCube).
2. **11 of the 23 are written in Gecko format but sit in the Action Replay list.** Dolphin reads that list as Action Replay only (checked in Dolphin's source), so their Gecko checks become different Action Replay checks. Result: **6 of them never did anything** (all four tech boost codes, Berdysh, Windmill), **2 work only in part** (Twin Psychogun: only its damage number; Lock On HP bar: everything but its window size line), **3 work fully** (Newman TP, Drill Launcher, logo skip). This comes from Dolphin's source and a simulation of its code engine, and a memory dump from Dolphin with the codes on confirmed it for every code (2026-12-07, see Tests).
3. **Dropping the four tech boost codes changes nothing in play**: they never wrote anything in Dolphin, so RtR's own technique levels have been what players got all along, codes on or off. Nothing else depends on them (details below).
4. **The 19 other enabled codes can become permanent** (17 of them do something in Dolphin; Berdysh and Windmill never did), on both discs, with no Dolphin code engine needed (so they would also work on a real GameCube): 20 one-word changes in place, 19 hook words, and three blocks of code (the item stats popup, the download quest fix and the boss drop fix) moved into RtR's own code area, where the item pack code lives. Two candidate executables were built from 1.3.0c8 and checked: every word the codes write is in them, nothing else changed, and in emulation the game paths behave the same as with the codes (48 checks per disc, all passed). A live check in Dolphin (Widescreen disc, 2026-12-07) passed too: with no codes, the test image ran the same as the release with the codes, word for word in memory and in play. tovox (2026-12-08): also make the parts that never ran work (Berdysh, Windmill, Twin Psychogun's combo step, the Lock On window's size line): 7 more one-word changes, the same on both discs, and new in play for everyone (see "Making the parts that never ran work").
5. **Four of the codes fix real game bugs**: Dark Falz never drops an item, Olga Flow never drops an item, some enemies in the Episode 2 VR Spaceship drop nothing, and download quests stop loading when the serial number saved with the characters changes (three codes for this one). RtR's Widescreen disc already has its own fix for the VR Spaceship bug; the Native disc does not.
6. **The popup toggle**: the most fitting choice is a per-character setting saved the way the item packs save theirs (a free quest flag), switched in game either by a button combination or by a small tool item, with an Options menu entry possible but much more work. tovox (2026-12-08): the popup starts off and gets an entry in the Options menu (option C), which needs its own research before the release.

## Why some codes never ran: Gecko lines in the Action Replay list

A Gecko code like Ralf's "Improved Twin Blaze Special" is three lines: `20125C3C 807F00F0` (Gecko: only if the word at 0x80125C3C is 807F00F0), `04125C38 38A30012` (write a word), `E2000001 80008000` (Gecko: end if). Dolphin's Action Replay engine (`Source/Core/Core/ActionReplay.cpp`) takes every line of `[ActionReplay]` as an Action Replay line and never as Gecko. Read as Action Replay, `20125C3C ...` is "if the **byte** at 0x80125C3C is greater than 0xF0, run the next line": the byte is 0x80, so the write is skipped. `E2000001 80008000` becomes a harmless "if" on the game ID that skips nothing that is left. Plain `04` writes are the same in both formats, so they always run.

For each Gecko-format code the outcome depends on whether the first byte of the checked word is greater than its last byte; the table below lists it per code. The codes written for Action Replay (the six with `8C...` or `0C...` checks and `00000000 40000000` end lines, and the ones that only write words) work as written.

Correction for the repository: `tools/re/ar_map.py`, `memmap.AR_PATCHES` and the notes in `game-program.md` ("Technique-series weapons: Ralf's Action Replay codes") and the README/checklists (R3, R4) assumed these codes write their words while cheats are on. They do not; RtR's own technique levels were never overwritten. The scripts used here simulate Dolphin's engine line by line (see "Scripts").

## Every code

Category: **bug** (fixes a game bug), **QoL** (quality of life: display or convenience), **balance** (changes game numbers), **weapon special** (tovox's "Weapon Special Adjustments", their own group and not tech boost codes: how a weapon's special attack works, its HP cost and its damage), **tech** (Ralf's tech boost codes, to drop). "In Dolphin now" is what the code really does with the list as it is. Effort and risk are for making it permanent the way described under "How each one becomes permanent".

| # | Code (on/off) | What it does, in plain words | Category | In Dolphin now | Recommendation | How | Effort | Risk | Test result |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 01 Download Quests: Decryption Key Saver (on) | When a quest is downloaded to the memory card, saves the key it is encrypted with inside the quest file | bug | works | keep, with 2 and 3 | code block, 1 hook | medium (with 2, 3) | low | script and emulation: same |
| 2 | 02 Download Quests: Decryption Key Enabler (on) | When a download quest is loaded, uses the key saved in the file if there is one, else the usual key | bug | works | keep | code block, 1 hook | (with 1) | low | same |
| 3 | 03 Download Quests: PRS Compression Enabler (on) | Lets the game load download quest files that are only compressed, not encrypted (the file starts with a 0 word) | bug | works | keep | code block, 7 hook words | (with 1) | low | same |
| 4 | Dark Falz Drop Items (on) | Makes Dark Falz drop an item when it dies, always (drop chance 100) | bug | works | keep, with 6 | code block, 2 hooks | medium (with 6) | low to medium (new drops for players without codes) | same |
| 5 | Extended Dressing Room (on) | The Dressing Room offers the full character creation choices instead of its shorter list | QoL | works | keep | 1 word | small | low | same |
| 6 | Olga Flow Drop Items (on) | Makes Olga Flow drop an item when it dies, always (drop chance 100) | bug | works | keep | code block, 2 hooks | (with 4) | low to medium | same |
| 7 | Improved Hildeblue's Cane Special (on) | Meant: Gibarta level 19 to 28 (RtR: always 20) | tech | **nothing** | drop | none | none | none | script: writes nothing |
| 8 | Improved Orochi-Agito Special (on) | OROTIAGITO's special costs 0.02 of HP instead of 0.07 and hits 6 times as hard instead of 3.5 | weapon special | works | keep | 2 words | small | low | same |
| 9 | Improved Caduceus Special (off) | Meant: CADUCEUS casts Grants level 30 instead of Foie | tech | off | leave out | none | none | none | not used |
| 10 | Improved S-Red's Blade Special (off) | Meant: Deband and Shifta level 11 | tech | off | leave out | none | none | none | not used |
| 11 | Lock On Window: Show Enemy HP Bar (on) | Shows an HP bar in the lock-on window when you target an enemy, and changes three layout values of that window (one size 50 to 44, another 64 to 80, and a color) | QoL | works, except the window size line | keep, and make the size line work (tovox) | 8 words | small | low | the 4 that run: same; the size line is not built yet |
| 12 | Newmans: Improved TP Regeneration (on) | Newman characters regain 2 TP per tick instead of 1 | balance | works | keep | 1 word | small | low | same |
| 13 | Shifta/Deband: Cast Shifta + Deband (off) | One cast gives both Shifta and Deband | balance | off | leave out | none | none | none | not used |
| 14 | Improved Lavis Cannon Special (on) | LAVIS CANNON's special costs 0.01 of HP instead of 0.05 and hits 4 times as hard instead of 1 | weapon special | works | keep | 2 words | small | low | same |
| 15 | Improved Lavis Blade Special (on) | LAVIS BLADE's special costs 0.015 of HP instead of 0.05 and hits 4 times as hard instead of about 1.17 | weapon special | works | keep | 2 words | small | low | same |
| 16 | Improved Drill Launcher Special (on) | DRILL LAUNCHER's special hits 4 times as hard instead of 1 | weapon special | works | keep | 1 word | small | low | same |
| 17 | Improved Berdysh Special (on) | Meant: BERDYSH gets the setup of the other weapons of its group (a value 70 becomes 100, a special flag is not set) | weapon special | **nothing** | make it work (tovox) | 1 word | small | low (new in play) | dump: writes nothing; the meant word is not built yet |
| 18 | Improved Twin Blaze Special (on) | Meant: Gifoie level 19 to 22 with RtR's roll (RtR: 7 to 10) | tech | **nothing** | drop | none | none | none | script: writes nothing |
| 19 | Improved Twin Psychogun Special (on) | Its special hits 6 times as hard instead of 3 per shot; meant also to skip a two-step loop before the shots | weapon special | only the 6 | keep the 6, make the rest work (tovox) | 2 words | small | low (new in play) | the 6: same; the rest is not built yet |
| 20 | Improved Windmill Special (on) | Meant: halves a threshold in WINDMILL's special (6553 to 3276) | weapon special | **nothing** | make it work (tovox) | 1 word | small | low (new in play) | dump: writes nothing; the meant word is not built yet |
| 21 | VR spaceship item drop bugfix (on) | Enemies in the Episode 2 VR Spaceship that stand high up drop items again | bug | works | keep, 220 on both discs (tovox) | 1 word | small (needs the per-disc base word) | low | same |
| 22 | Improved Plantain Huge Fan Special (off) | Its special hits 4 times as hard | weapon special | off | leave out | none | none | none | not used |
| 23 | Improved Technical Crozier Special (on) | Meant: Barta level 30 (RtR: 20) | tech | **nothing** | drop | none | none | none | script: writes nothing |
| 24 | Improved The Sigh of a God Special (on) | Meant: Gizonde level 25 and up (RtR: always 20) | tech | **nothing** | drop | none | none | none | script: writes nothing |
| 25 | Improved Belra Cannon Special (on) | BELRA CANNON's special hits 4 times as hard instead of 1 | weapon special | works | keep | 1 word | small | low | same |
| 26 | Stat Display (on) | The item stats popup: standing near a weapon, armor, shield or mag on the floor opens its info window (the one the Item List shows). Not for units, tools or Meseta, not in split screen, hidden while the main menu is open, opens without its sound | QoL | works | keep, with a toggle | code block, 6 hooks, 1 word | medium, plus the toggle | low (toggle: see below) | same |
| 27 | Disable Logo Screens (on) | Skips the logo screens when the game starts | QoL | works | keep | 3 words | small | low | same |

"Same" in the test column means: the candidate executables (Wide and Native) hold exactly the words Dolphin writes for that code (moved blocks re-aimed), and where the code has logic, the emulated game path gives the same result with the candidate and no codes as with the original executable and the code. The live check in Dolphin (below) confirmed this on the Widescreen disc.

## The bug fixes, and the bug each one addresses

**Dark Falz never drops an item (code 4).** About 25 enemy death routines call 0x800F6B14 just before 0x8020C5A4, and 0x800F6B14 leads to the game's "enemy drops an item" function (0x80105538, through 0x800F6B48). Dark Falz's death routine (around 0x8004B700) calls 0x8020C5A4 without it, so nothing drops, although the drop tables have Dark Falz entries and give it a drop chance (DAR) of 100. The code adds the call at the end of the death routine (hook 0x8004B710, where the game calls 0x8020C5A4): it first sets the boss's rare table index (object + 0x370 = 0x2F) and places the drop at a fixed spot of the arena (x 9920, z 155, or 0, 0, chosen by the game flag at r13 - 0x50B0), then calls the drop function. A second hook in the drop chance check (0x8010668C, `cmplw r3, r0` against the DAR byte) forces the chance to 100 for index 0x2F.

**Olga Flow never drops an item (code 6).** The same bug for Olga Flow (death routine around 0x802AB538, hook 0x802AB548): index 0x4E, drop spot x -9984, z 0. Its drop chance entry is missing in the table, so RtR's data shows Olga Flow's DAR as empty and every Olga Flow drop chance as 0 in the game data; the code's second hook (0x80106688) forces 100. The two codes share the drop chance site: Olga's check runs first and continues into Dark Falz's.

**Episode 2 VR Spaceship enemies drop nothing (code 21).** The drop function looks for the floor under a dead enemy from a fixed height, the float at 0x805DAAB4 (read only by 0x80105638). In the original game it is 100.0; where the floor is higher than that, no floor is found and nothing drops (newserv: "allows items to drop from enemies above a certain Y position"). The code sets 220.0. **RtR's Widescreen executable already holds 250.0 there** (a fix that came with the v1.1.0 Widescreen disc), while the Native executable still has the original 100.0. With the code on, both are 220.0, so that is what players have now.

**Download quests stop loading (codes 1 to 3; a limit of the original game rather than a coding slip, but it bites on private servers and in Dolphin).** The game encrypts a downloaded quest with a key made from the serial number saved at the end of the character file (0x80218430 reads it as hex text at file object + 0x1152C, through 0x800FA8A4 and 0x8032182C). If that number changes (another memory card, another serial entered, a quest file from someone else), the quest no longer decrypts. Code 1 (hook 0x801E1858, in the download) saves the key into the quest file's header (+0x1C) when the quest is written to the card; code 2 (the start of 0x80218430) uses a saved key when the header has one, and the usual key otherwise, so quests downloaded before still load as they did; code 3 (hooks 0x800F9648 and the three loaders at 0x8021898C, 0x80218F08, 0x80219524) skips the decryption calls for quest files whose first word is 0, so files stored only compressed load too (what the skipped calls do is read from the code's name and the calls' place, not traced further). tovox's card holds about 90 downloaded quest files, so this matters for players who keep download quests.

Not bug fixes: the Weapon Special Adjustments (8, 14 to 17, 19, 20, 25; tovox, 2026-12-08: their own group, all kept), the Newman TP code (12, balance) and the QoL codes (5, 11, 26, 27).

## The tech boost codes (drop)

| Code | Weapon and site | Original game | Code meant | RtR 1.3.0c8 | In Dolphin |
|---|---|---|---|---|---|
| Improved Hildeblue's Cane Special | HILDEBLUE'S CANE, 0x80122648 | Gibarta, random level 1 to 10 | random 19 to 28 | always 20 | not applied |
| Improved Twin Blaze Special | TWIN BLAZE, 0x80125C38 | Gifoie, random 1 to 10 | 19 to 28 (19 to 22 with RtR's roll range) | random 7 to 10 | not applied |
| Improved Technical Crozier Special | TECHNICAL CROZIER, 0x8012F528 | Barta 4 | 30 | 20 | not applied |
| Improved The Sigh of a God Special | THE SIGH OF A GOD, 0x8012F980 | Gizonde, random | 25 plus the roll | always 20 | not applied |
| Improved Caduceus Special (off) | CADUCEUS, 0x80122BB8 to 0x80122BC0 | Foie 4 | Grants 30 (it also swaps the Foie call for 0x80233188, which by the alphabetical order of the technique functions is Grants) | Foie 25 | off |
| Improved S-Red's Blade Special (off) | S-RED'S BLADE, 0x8012EADC, 0x8012EAF0 | Deband and Shifta 3 | 11 | 6 | off |

- **Nothing depends on them.** No other code writes, checks or jumps to their words. In the repository only developer lists mention them: `memmap.AR_PATCHES` and `FORBIDDEN_HOOKS` (the build refuses to hook those words), `ragol.techlevels`' `superseded` argument and its test. These can be trimmed when the codes are dropped; players see no difference.
- **Does any of them do something RtR's changes do not cover?** Not in practice: the four enabled ones never wrote anything in Dolphin. As written they would raise the four weapons above RtR's levels. The only effect RtR has no equivalent for is in the disabled Caduceus code: it makes CADUCEUS cast Grants instead of Foie. If someone switched it on today, Dolphin would apply its Grants call (two plain writes) but not its level line, so CADUCEUS would cast Grants at RtR's level 25.

## How each one becomes permanent

Everything goes into `PsoV3.dol`, the same on the Widescreen and the Native disc (all addresses are the same on both; only the VR Spaceship base word differs). The release tooling already has both kinds of change this needs:

- **One-word changes** (codes 5, 8, 11, 12, 14 to 16, 19, 21, 25, 27 and the popup's data word): the `dol_patches` list of `data/changes/<release>.json`, each naming the word the base holds. 20 words, plus 7 for the parts that never ran (next section): 27. The VR Spaceship word needs a small extension because the base word differs per disc (Wide 0x437A0000, Native 0x42C80000); both become 0x435C0000 (220.0).
- **Code blocks with hooks** (codes 1 to 3, 4 and 6, 26): the `code` change type (asm/lib.s and the hook groups of asm/hooks.toml, built into RtR's code area 0x803C5E78 to 0x803C84D0 and swapped in by `ragol.patcher.replace_section`), as the split screen fix of 1.2.3c7 did. The codes keep their blocks in low memory (0x80005000, 0x8000AFD0, which the game clears and which newserv uses online) or in padding of the first code section (0x8000E0A8, 0x8000E19C); a permanent version cannot rely on either, so they move into the unused stub space of RtR's area (0x803C6F20 to 0x803C7CA0, 0xD80 bytes free; the blocks need 0x298). The popup's two pointers and two floats move with it. Three new hook groups (for example `bossdrops`, `dlquest`, `iteminfo`), each with Unicorn tests in the style of `tests/`, would carry them.
- **What RtR's patches already change**: none of the kept codes touches a word that RtR's own changes (item packs, technique levels, S-Rank star limit) or RtR's built-in widescreen Gecko hooks change. Only the four tech codes overlap RtR's technique words. RtR's built-in Gecko list (Widescreen disc only, 12 widescreen hooks) has no room and the Native disc has none, so it is not a place for these codes.
- **Codes left on by accident** after the change: the one-word codes write the same word again (no effect); the boss drop, quest and popup codes check words the permanent version does not change, so they write their own hooks over the built-in ones and their own copies run instead: the same behavior as today, except that the popup toggle would not work while "Stat Display" is on. Release notes should tell players to switch the codes off.
- **Offline, online, split screen**:
  - Popup (26): the code itself stays off in split screen; online it works as offline. newserv offers the same popup ("Ext item info") as an optional server patch; if a player picks it online, newserv's copy takes over the same hooks, which is harmless.
  - Boss drops (4, 6): offline the item drops at once; online the game sends the server a drop request for the boss like for any enemy, and the server decides the item (as it already does for players who run the codes). Split screen: the same as offline.
  - VR Spaceship (21) and the specials and Newman TP (8, 12, 14 to 16, 19, 25): worked out by the player's own game, the same in every mode. Online, players on different RtR versions would see different numbers for each other's specials, as with any balance change.
  - Download quests (1 to 3): the key is saved at download (online) and used offline; quests downloaded before still load as they did.
  - Lock On HP bar, Dressing Room, logos (11, 5, 27): display only, every mode.
- **Real GameCube**: built-in changes work without Dolphin's code engine, so a console player would get them too (never tested on a console, as for every RtR change).
- **The Sheet and the wiki**: with the boss drop fix built in, Dark Falz and Olga Flow always drop, so their drop chances in the game data (Olga Flow's are 0 now because its DAR is empty) should be worked out with a DAR of 100. That is a change to `ragol.gamedata` for the release that carries the fix, and then Sheet and wiki updates as usual.

## Making the parts that never ran work (tovox, 2026-12-08)

tovox chose to give players what the codes' author meant. These are new in play: nobody has had them, codes on or off. Each code's own Gecko check word holds on both discs of 1.3.1c8, so the writes apply as the author meant them; all seven are one-word `dol_patches` entries with the same base word on the Widescreen and the Native disc.

| Code | Word | Disc now | Meant | What changes |
|---|---|---|---|---|
| Improved Berdysh Special | 0x80355BE0 | `4082001C` (branch if not BERDYSH) | `4800001C` (always branch) | The special's setup (0x80355BA0) checks whether the weapon is BERDYSH (index 0x3D, byte +0xED of the item). BERDYSH gets the value 70.0 at +0x1F8 and the flag 0x100000 in the flags at +0x1B8; every other weapon that shares this code gets 100.0 and no flag. The change gives BERDYSH the others' setup. What the value and the flag do in play was not traced. |
| Improved Twin Psychogun Special | 0x8012FB28 | `807D00F0` | `48000020` (jump over 8 words) | The special adds 2 to a counter in the player object (+0x7CC, counter at +0x18) that the player's attack code raises by 1 per attack and that ends the combo at 3 (0x801CEEE0 to 0x801CEEF0), so the special counts as the end of a combo. Three other weapon specials add the same 2, but only on the first attack of a combo. The change skips the loop, so the special no longer ends the combo. Read from the code; the counter's role is inferred from 0x801CEEE0. Its damage (3 to 6) already runs today. |
| Improved Windmill Special | 0x801304C0 | `2C001999` (compare with 6553) | `2C000CCC` (compare with 3276) | WINDMILL's special keeps a spin value (+0x1FC): it starts at 3276 (0x801306EC), rises by 182 every fourth frame up to 13107 (0x80130600), falls back by 182 to 3276 (0x801305E8), and is the angle added each frame (0x80130630). The special takes one path above 6553 and another at 6553 or below. The change lowers that line to the starting value, so the upper path runs as soon as the spin has sped up at all. What each path does in play was not traced. |
| Lock On Window: Show Enemy HP Bar (size line) | 0x804D0158, 0x804D0188, 0x804D01B8, 0x804D01E8 | 44.0 each | 57.0 each | A row of four small elements in the lock-on window's layout table (x 10, 26, 42 and 58, all at y 44, one record every 0x30 bytes). The code's other lines put the HP bar at y 44 (0x804D0218, 50 to 44) and make the window taller (0x805DD104, 64 to 80); this line moves the row of four 13 lower, under the HP bar. Today the HP bar shares their line. Which elements they are was not traced; if they show only in some situations, that would explain why the window looked right in the live check. |

They change how four weapons play and how one window looks, so the release that carries them needs a play test: BERDYSH's and WINDMILL's specials, TWIN PSYCHOGUN's special inside a combo, and the lock-on window on several enemies. As weapon changes they are also GMK's area as co-designer.

## The popup toggle

The popup is the game's own item info window, opened by the code from the lock-on window. The code has no switch; Dolphin's cheat list is the only way to turn it off today. What the game allows:

| Option | How a player uses it | Where the setting lives | Effort | Risk | Notes |
|---|---|---|---|---|---|
| A. Button combination | press a combination in the field (for example while the popup is showing); a sound confirms | a free quest flag, per character (below) | about a day plus a play test | low to medium | every button already does something in the field, so the combination must be one that does nothing today; newserv's patches read the controller at 0x8050E270 to 0x8050E276 for this game version (bits to confirm with the debugger) |
| B. A tool item | use a new tool from the Item Pack (for example "Item Lens", name to choose) to switch the popup on or off; it stays in the pack, like a pack tool used out of order | the same quest flag | one to two days | low | uses RtR's existing item use hooks; needs an ItemPMT tool row, a name and description in five languages, and a place to get it (shop or drop: tovox's call); takes a pack slot while carried |
| C. Options menu entry (tovox's choice) | "Drop Info Popup ON/OFF" (the name tovox chose on 2026-12-08) next to Message Speed, Rumble and the others | bit 19 of the game's options word (free, shown 2026-12-08), or the quest flag | about two days (was "several days" before the research) | low to medium (was medium to high) | the list gets a seventh row, its value window and setter one more case each, and one new text entry; see "Option C researched" below |
| D. Session switch | as A, but forgotten at power off (starts ON or OFF) | memory only | half a day | low | simplest; players switch it again each session |
| E. Hold to show | the popup shows only while a button is held | none | half a day | medium | changes how the popup feels and takes over that button's normal use |
| F. No switch in the game | the popup is always on (or off) | none | none | none | or leave Stat Display as an optional Dolphin code that players add themselves, as today |

Where a lasting setting can be stored:

- **A free quest flag (recommended)**: the item packs keep their level in quest flags 0x3F0 to 0x3F2 (Normal difficulty, byte 0x7E); 0x3F3 to 0x3FF are free by the same evidence (the disc's 366 quest scripts use flags up to 0x188). The game saves, encrypts and checksums them with the character and clears them for a new character, so no new save code is needed, and RtR's code already sets these flags. New characters start with the flag clear, so the flag should mean "popup off" if the popup is to start on.
- The game's options word (part 2 + 0x10 of each character): shown on 2026-12-08 to be the Options menu's word, saved with the character; bits 19 to 31 are free (see "Option C researched"). The best home for option C.
- RtR's own item overflow table in the character file: it belongs to the item pack code and holds items 31 to 45; tying a setting to that code's save logic is possible but not a good home.
- The system file (`PSO_SYSTEM`): shared by all characters; its layout was not researched.

tovox (2026-12-08): the popup starts off. Stored in quest flag 0x3F3, the flag then means "popup on"; no character has it set, so after the update the popup is off on every character, new or old, until the player switches it on. **tovox's choice (2026-12-08): C, an entry in the Options menu.** It is the most work and risk of the six, so it needs its own research before the release that carries it:

- find the Options menu's code: its list of entries, the cursor and row count, the drawing of each row and its ON/OFF value, and where each value is applied and saved;
- settle where the setting lives: quest flag 0x3F3 (set = on; saved per character with no new save code, and RtR's code already sets these flags) or a spare bit of the options word, if the word at part 2 + 0x10 proves to be it and has one;
- check that one more row fits the menu window on both discs (Widescreen and Native) and in split screen;
- add the entry's name and its help text in the five languages of the text archives, as the S-Rank names were added.

### Option C researched (2026-12-08)

Read in the 1.3.0c8 Widescreen and Native `PsoV3.dol` (byte for byte the 1.3.1c8 ones); every address below holds the same word on both discs and in the original game, and none is touched by RtR, its widescreen hooks, the Action Replay codes or newserv's client patches.

**The menu.** The Options list is built by 0x8027CB84: title "Options" (text group 10, entry 42), a list window made by 0x8026652C with room for 6 rows (`li r4, 6` at 0x8027CBB4), then one row per option through 0x80266354 (text, style 6, row id):

| Row id | Option (group 10 entry) | Choices | Bits of the options word |
|---|---|---|---|
| 0 | Map Direction (102) | Fixed, Non-fixed | bit 0 |
| 1 | Button Config (103) | the two L/R layouts | bit 1 |
| 2 | Cursor Position (104) | Saved, Non-Saved | bit 2 |
| 3 | Message Speed (105) | Slow, Normal, Fast, Very Fast | bits 8 and 9 |
| 4 | Rumble (106) | ON, OFF (entries 166, 167) | bit 3 |
| 5 | Auto Disconnect (110) | 15, 30, 45, 60 minutes | bits 10 to 12 |

In split screen rows 0 and 5 are left out (0x80019690 checks at 0x8027CBC0 and 0x8027CC58); the ids stay the same, so the code always works with a row's id, not its place. Choosing a row opens its value window (0x8027C884, a `switch` on the id: title, choices, current value); confirming calls the matching setter (0x8027C7CC, a `switch` on the id, setters 0x8027CED8 to 0x8027CFA0), all through 0x801A52E8 (player, value, mask: and-mask, then or). Values are read through 0x801A529C (player, bit) and two field readers. The menu's state machine is 0x8027CCCC (state byte at +0x1C, player number at +0x20).

**Where the options live.** One word at +0x10 of the player's character data (0x80202990: in single player `[r13 - 0x469C]`, in split screen the per-player table at 0x805137D8). It is the word seen at part 2 + 0x10 of each character in the save (0x00040058, 0x00070058), so it is saved and loaded with the character, separately for each character. A new character gets 0x00040058 (0x801A5338, called by 0x80201354). Besides the Options menu, four other settings use bits 4 to 7 (0x8025EB74, 0x8026038C), 13 to 15 (0x800FCCC8), 16 and 17 (0x8026F638) and 18 (0x802751FC, read by 0x8013A324); what they are was not identified. **Bits 19 to 31 are free**: none of the word's 9 bit reads, 13 bit writes or 6 field readers touches them, the default word has them clear, and both saved characters too. The only whole-word write is the creation default.

**What the entry takes** (about 50 to 70 instructions in RtR's code area, next to the other blocks):

1. Room for a seventh row: 0x8027CBB4 `38800006` to `38800007`. The window allocates its row list from this number (0x80266A48: capacity at +0x76, 8 bytes per row at +0x80) and refuses rows past it (0x80266200).
2. The row: a hook at 0x8027CC80 (`mr r3, r31`, where both split screen paths meet) adds row id 6 with the new text, outside split screen only (the popup never shows in split screen), then continues at 0x8027CC84.
3. Its value window: a hook at 0x8027C8DC (`cmpwi r28, 5`) runs the same tests for 5 and higher and adds id 6: the new title, the choices ON and OFF (166, 167, as for Rumble) and the current value from bit 19, then continues at 0x8027CB44 like the other cases.
4. Saving the choice: a hook at 0x8027C81C (`cmpwi r31, 5`) does the same in the setter `switch` and, for id 6, calls 0x801A52E8 with bit 19 and its mask.
5. The popup: the Stat Display block asks 0x801A529C for bit 19 and stays closed when it is clear. Bit set means ON, so every character, new or old, starts with the popup off (tovox's choice) with no extra code.
6. Text: one new entry, group 10 entry 287, in the five archives (all five have exactly 287 entries in group 10 now; the text lookup 0x80132F2C has no bounds check, and RtR already grows text groups for the packs). On this US disc the German, French and Spanish archives use the English option names, so the entry is English in four archives and Japanese in one. Wording: "Drop Info Popup" (tovox, 2026-12-08), 15 characters, as long as the longest name now ("Auto Disconnect"); the window sizes itself to its widest row (0x80265E60), so a slightly wider name widens it instead of being cut off. The Japanese archive gets the same English text unless a Japanese name is chosen, as with RtR's other new text (`docs/localization-todo.md`).

**Storage**: bit 19 of the options word, rather than quest flag 0x3F3: it is where the game keeps the other options, it is separate per player in split screen, and it leaves the quest flags to the item packs (the pockets work). The quest flag stays the fallback.

**Fit**: rows are 20 units apart (0x80266200) and the window sizes itself from its rows (0x80265E60 measures each one), so it grows by one row. How it looks on both discs has to be seen in Dolphin.

**To confirm in Dolphin** with the release build: the seven rows and their window on both discs; five rows in split screen; ON and OFF switch the popup; the setting survives saving and loading (expected, since the game saves this word whole and keeps bits 16 to 18 the same way); a new character starts OFF.

**Effort and risk now**: about two days with Unicorn tests and one Dolphin session, risk low to medium (the table above said several days and medium to high before this research).

The other options stay possible if C turns out too costly (B, a tool item, was the second choice; ItemPMT has 96 bytes left in 1.3.1c8, 65,440 of the game's 65,536 byte buffer, `release.ITEMPMT_MAX_SIZE`).

## Tests

Done (scripts listed under "Scripts"):

1. **Simulation of Dolphin's code engine** on the 1.3.0c8 executables, line by line, following Dolphin's `ActionReplay.cpp` (bit layout of the code word, unsigned 8 and 16 bit compares, skip rules, `00000000 40000000` lines): which lines of each code write, which are skipped. The table above ("In Dolphin now") comes from it.
2. **Candidate executables** for Wide and Native with the 19 kept codes built in as described (203 words changed; nothing else). Checks, 48 per disc, all passed:
   - every word each kept code writes in Dolphin is in the candidate (in place, or moved with its branches re-aimed); no other word of the executable changed; the four tech codes write nothing;
   - emulation (Unicorn, the repository's `ragol.emu`), the same path run on the original executable with the codes applied and on the candidate with no codes, from the same synthetic state: the drop chance check for Dark Falz, Olga Flow and an ordinary enemy (100, 100, the table's value); Dark Falz's death with the arena flag clear and set (index 0x2F, drop spot, the drop function and the original call, in that order); Olga Flow's death; the quest key with and without a saved key; the key saver for the quest being saved and another; the four quest loaders with an encrypted and an unencrypted file; the popup for a weapon, a unit and a tool, alone and in split screen (window made and shown only for the weapon outside split screen).

Live check in Dolphin (2026-12-07, Widescreen disc): with the codes on, memory held exactly what the simulation says. A test image with the changes built in and the codes off held all 203 changed words, nothing else differed, and the logo screens, HP bar, stats popup and Dressing Room worked.

Not tested and not planned for this research: killing Dark Falz or Olga Flow, the VR Spaceship drops, a quest download from a server, the Newman TP gain and the weapon specials in play (all are exactly what the codes do today, by the checks above), the Native disc in Dolphin, online play, a real console.

## Scripts

In `tools/re/` (listed in its README), research quality like the other scripts there:

- `ar_sim.py`: simulates Dolphin's Action Replay engine on a DOL (which lines write, which are skipped).
- `ar_dis.py`: disassembles a DOL, optionally with every code write applied as its author meant it.
- `ar_candidate.py`: builds a candidate `PsoV3.dol` with the kept codes built in as Dolphin runs them today.
- `ar_verify.py`: the 48 static and emulated checks per disc.
- `ar_dumpcheck.py`: compares Dolphin memory dumps (codes on, candidate) with the simulation and the candidate.

They need the repository's `.venv` (capstone, unicorn) and its `ragol` package; the executables are read from a release image and stay out of the repository. Rerun on 2026-12-08 from `tools/re/`: the same candidate executables (Widescreen `abb03189...`, Native `c7e37d8d...`), 0 failures, and the same result on the two dumps.

## Ideas for later (not asked)

newserv's `BugFixes.s` carries about 40 more fixes by Ralf and others for this exact game version (for example Olga Flow's Barta weakness, Morfos hitting a frozen player many times, Bulclaw's HP, shields not reaching their true maximum DFP and EVP, invalid items, the offline quest drop table, Mag revival priority). Some of them could be built into RtR the same way if tovox and GMK want them.

