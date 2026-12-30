# Item Packs for Return to Ragol: Technical Write-up

A romhack of Return to Ragol v1.1.0 BETA (Phantasy Star Online Episode I & II Plus, GameCube, US, game ID GPOE8P). It adds three tool items that permanently enlarge a character's Item Pack from 30 slots to 35, 40 and 45. It exists for both the Widescreen and the Native (4:3) discs and was designed together with the Return to Ragol author.

This document describes the finished product only. The evidence is in `docs/research/game-program.md`.

## 1. The items

| | Rico's Blessing | Elly's Grace | Soul of Heathcliff |
|---|---|---|---|
| Tier | 1 | 2 | 3 |
| Effect | Item Pack 30 to 35 | Item Pack 35 to 40 | Item Pack 40 to 45 |
| Requires | nothing | Rico's Blessing used | Elly's Grace used |
| Item code | `03 11 03` | `03 11 04` | `03 11 05` |
| Text id | 831 (0x33F) | 832 (0x340) | 833 (0x341) |
| Shop sell price | 2,000 | 4,000 | 6,000 |

Rules of use:

- Each item works once per character, in tier order. The effect is permanent for that character.
- Using one out of order, or a second copy of one already used, is refused. An error sound plays, no message appears and the item stays in the pack.
- A successful use plays the normal item-use sound and consumes the item.
- The Item List counter in the top right shows the character's own capacity: `N/30`, `N/35`, `N/40` or `N/45`.
- Items in slots 31 to 45 behave like any other item (equip, use, drop, sell, bank, mag feeding). Shop purchases and bank withdrawals are refused at the character's own capacity.
- A character that never uses an item behaves exactly like an unmodified one.

Appearance and text:

- They are ordinary tools: ItemPMT class 0x11, subtypes 3 to 5, model 0, texture 0. The ItemPMT flag byte is 0xBB, which includes bit 0x80 (rare). The game itself draws such an item with a yellow name and a red pickup box, exactly like Magic Water or Photon Drop. The names contain no color codes.
- The sale price comes from the ItemPMT cost field (16,000 / 32,000 / 48,000); a shop pays one eighth of it.
- Names and descriptions are written into all five language archives (Japanese, English, German, French, Spanish). The text is English in all of them.

Descriptions as shown in game:

- Rico's Blessing: "Bestows additional space to the item pack. Can only be used once per character."
- Elly's Grace: "Further enhances your item pack. Receive Rico's Blessing first. Once per character."
- Soul of Heathcliff: "Maximizes the void. Accept Elly's Grace first. Once per character."

## 2. Where they drop

Ultimate difficulty only, from enemy rare slots. Each item takes over one existing rare entry in the Return to Ragol drop tables, in all ten section IDs, and the replaced rare no longer drops from that enemy. Nothing else in the drop tables changes, and no box (chest) drop is touched.

| Item | Enemy | Replaces | Rate |
|---|---|---|---|
| Rico's Blessing | Bartle (Episode 1; the Booma slot, called Bartle on Ultimate in Return to Ragol) | Weapons Silver Badge | 1 in 512 (Whitill ID: 1 in 256) |
| Elly's Grace | Delsaber (Episode 1) | DELSABER'S BUSTER | 1 in 512 |
| Soul of Heathcliff | Sinow Berill (Episode 2) | METEOR CUDGEL | 1 in 512 (Oran ID: 1 in 256) |

The edit is made in the rare-drop archive `itemrt.gsl` of the Return to Ragol disc (30 enemy entries, 20 archive members). The tables used are Return to Ragol's own, not vanilla PSO's.

## 3. How it works

### 3.1 What changes on the disc

The build starts from an untouched Return to Ragol ISO (its SHA-256 is checked, any other file is refused) and replaces 13 files; everything else is byte-identical:

- `ItemPMT.prs`: the three new item definitions.
- The five `TextXxx.pr2` archives and their `.pr3` key files: names and descriptions.
- `itemrt.gsl`: the drop edits.
- `PsoV3.dol`: the game executable, with the code below.

The Widescreen and Native discs differ only in `PsoV3.dol` (the Native one has no widescreen code), and none of the differing words lie at or inside anything this hack touches, so the same code applies to both.

### 3.2 Code

- 15 hooks and 307 single-word patches, written in PowerPC assembly and assembled at fixed addresses.
- The code and its data live in a region of `PsoV3.dol` that the main program never uses: 0x803C5E78 to 0x803C84D0. No new executable section is added. The region is also checked against the Return to Ragol relocatable modules (such as `movie.rel`) that call into the executable, so none of them uses it.
- A hook replaces one instruction at a known address with a branch to our code; the patcher refuses to patch if the original word is not what it expects.
- Use: two hooks (the send-item-use path and the item object's use function) enforce the tier rules and set the level.
- Level storage: three quest flags (0x3F0, 0x3F1, 0x3F2) in the Normal-difficulty part of the game's global quest flag array. The game already saves, encrypts and checksums those flags with the character and clears them when a character is created, so the level needs no new save code and is shared by all difficulties of that character. Capacity is 30 plus 5 for each flag set in order.
- Capacity: every place that compares the inventory count with 30 now compares with the character's own capacity.
- User interface: the menus that list the whole inventory had buffers sized for 30 to 33 entries (mag menu, equip lists, shop sell and buy, bank deposit and withdraw, the Item List window). They are enlarged to 45 (about 300 patched words).
- Items 31 to 45: the unmodified game has only 30 slots in its inventory structure and in the save file. Items 31 to 45 are kept in a table of four records (one per character slot, 0x1C0 bytes each, with a signature, the character's creation timestamp, a count and 15 items). On save the table is copied into unused padding at the end of the PSO_CHARACTER file; on load it is copied back. A record is only used when its timestamp matches the character, so it cannot attach to a different character, and it is cleared when the character is wiped.
- One table per memory card (from release 1.2.3c7): the game holds memory card A's character file in one object and, for a split screen player brought in from memory card B, card B's file in a second one. Each has its own table in memory (`0x803C7D00` and `0x803C61A0`); a load fills the table of its object and a save writes the table of the object it saves, so neither card ever receives the other's records.
- A save writes a character's record only when that session's load of the character filled its items 31 and up into the inventory (the load remembers the record, `0x803C7CFC`). A session that loaded the character with the feature off (split screen, online) can therefore never write a 30 item inventory over the record and empty it.

### 3.3 Build and verification

- Python tooling (`python -m ragol.build`, and `--native` for the 4:3 disc; retired on 2026-11-23, releases are now built from the previous release with `python -m ragol.release`) edits the data files with newserv used as a command line converter, assembles the code with Keystone, and writes the new ISO.
- 492 automated tests at release 1.1.0c1 (678 on 2026-11-25), including Unicorn emulation of every assembly routine against synthetic memory.
- From release 1.2.3c7 a change of the code goes into a release as a "code" change of `python -m ragol.release`: our section is built from `asm/` and swapped into the previous release's `PsoV3.dol` in place of its build. The change list pins the SHA-256 of the base's section and of the new one, the build refuses anything else, and only the section and the hook branch words change.
- Checked by script on both final images: each executable equals the code build from its original disc, exactly the 13 files above differ, and the drop archive differs in enemy entries only.
- Played through the in-game checklists in Dolphin 2609a on both discs: new character, using all three items in and out of order, filling the pack to 45, shops, bank, mag and equip menus, saving, quitting and reloading, plus drop checks on test builds.
- Builds are not byte-reproducible. newserv encrypts the text archives with a random key, so every build has its own SHA-256 while the contents are identical.

Final images:

```
Widescreen  releases/RtR-1.1.0c1-Wide.iso    d7cd92220b648acea87aab050eaedb042168a3a0d8acf1cd9236999b3bd3104b
Native 4:3  releases/RtR-1.1.0c1-Native.iso  955f2d262070336b9d32ed3362c17ab288674be44767a2f1f0f6a25a2b0cf37f
```

(Release 1.1.0c1. Until 2026-11-16 the two files were `build/RtR-Packs.iso` and `build/RtR-Packs-Native.iso`; only the name and folder changed.)

## 4. Caveats

**Online and multiplayer**

- Single player only. In split screen (every player, player 1 included) and online (connected to a server such as ragol.org) the Item Pack holds 30, the three items are refused, and items 31 to 45 are hidden but kept: they stay in the save and come back when the character is next played in single player. The feature checks the game's split screen player count (`0x805D34B8`, 1 in single player and online), the server connection (`0x805D5580`, set only online) and that the inventory belongs to the local player.
- Online the server only knows 30 items: the character data the game sends it has 30 slots. That is why the pack stays at 30 there.
- History, fixed in release 1.2.3c7: up to 1.2.2c6, a split screen player brought in from memory card B made card A's characters lose items 31 and up (card B's table replaced card A's in memory, and the next save of card A wrote it), and online the pack was on (all 45 items showed in the lobby, and acting on an item the server did not know disconnected the player).
- Drops are decided by whichever tables are in use. A server uses its own tables, so these drops only apply to this disc played offline.
- Played online on ragol.org (2026-11-24 and 2026-11-25, Dolphin). Our code and data sit away from the memory used by newserv's online client patches (0x8000B050 to 0x8000C25C).

**Saves**

- The unmodified game knows only 30 slots. Never save a character that holds more than 30 items on an unmodified build; items 31 to 45 would be lost. Whether the extra table survives a re-save by an unmodified game was not tested, so keep a backup of the memory card.
- Split screen with a character from memory card B: answer Yes when the game asks to move it back. This is the game's own behavior, not the hack's: at the import the game clears the character's pack on card B and marks it as transferred, and only moving it back returns the items. Closing the game at that question can cost the character items.
- The hack keeps the game ID GPOE8P, so Dolphin gives it the same memory card as the normal game. Test it with a separate Dolphin user folder first, and back up the real memory card before ever running it with the real one.

**Testing coverage**

- Tested in Dolphin 2609a only. Not tested on a real GameCube or Wii.
- Split screen was tested with two, three and four players, with one and with two players from memory card B, Battle mode and Challenge mode with two players, and online on one server.
- The real Ultimate drops were not played through; the drop tables were checked by decoding the finished archive, and the drop path was exercised in game with a test build that put the items in Forest boxes.
- The other three language versions show English descriptions.

**Distribution**

- The ISO contains Return to Ragol and SEGA's game and is not to be shared. Players get RtR as a patch for their own disc, and this repository holds the source.
