# Localization to-do

Written 2026-11-12. This lists text the hack has added or changed only in English, so it can be translated into the other four languages later. Nothing here is done yet.

## How the game's text works

- The game reads one text archive per language: `TextEnglish`, `TextJapanese`, `TextGerman`, `TextFrench`, `TextSpanish` (`.pr2` plus its `.pr3`).
- Item names are collection 0 and item descriptions are collection 1, both indexed by the item's `ID` in ItemPMT. The game never bounds-checks these lookups, so every language file must have an entry at every id an item uses.
- Special names (Freeze, Tempest and so on) are collection 0 entries 459 plus the special's index, and each language file already has its own. Changing a weapon's special needs no text work in any language.
- newserv's JSON holds the Japanese file's text as Latin-1 characters that stand for Shift-JIS bytes. To read a Japanese string: `s.encode("latin-1").decode("shift_jis")`; to write one, do the reverse.
- Lesson from the item packs: no tab color escapes in item names. The pickup popup sizes its box from the raw string, so an escape leaves blank space. Rare items are colored by ItemPMT flag 0x80 instead.
- Length: item names up to 23 characters already appear in the game. Keep description lines about as long as the existing ones (most are under 21 characters, up to 5 lines). Japanese full-width characters take more room, so check them in the game.
- First step before translating anything: confirm in the isolated Dolphin profile that this US disc really switches language when Dolphin's GameCube system language changes. If it only ever uses English (and maybe Japanese), the other files never show.

## 1. Item packs (ids 831 to 833)

All four non-English files currently hold the English text below (written there so the game never reads an empty entry). Source of truth: `data/packs.json`.

| Id | English name | English description (one line per row in game) |
|---|---|---|
| 831 (0x33F) | Rico's Blessing | Bestows additional / space to the item / pack. Can only be / used once per / character. |
| 832 (0x340) | Elly's Grace | Further enhances / your item pack. / Receive Rico's / Blessing first. / Once per character. |
| 833 (0x341) | Soul of Heathcliff | Maximizes the void. / Accept Elly's Grace / first. Once per / character. |

Needed: names and descriptions in Japanese, German, French and Spanish. Rico, Elly and Heathcliff are game characters: look up how each language file already spells them (quest and story text) rather than inventing a spelling.

## 2. Weapon renames and special changes (1.1.8c3, still in 1.1.9c4)

tovox decided on 2026-11-12 to rename these 27 weapons in English only (the 27th, STING TIP to KALI'S FURY, was added the same day before the release). Source of truth: `data/weapon_names.json`.

- German, French and Spanish already use the same English names as the English file for all 27 weapons (checked against the v1.1.4c2 files). For those three, "localizing" can simply mean copying the 27 new English names in, with no translation, unless translated names are wanted.
- Japanese has its own names (below), so it needs Japanese versions of the new names.
- The six special changes need no text work (see above).
- Until this is done, a player in another language sees the old name with the new special, for example "FLOWEN'S SWORD" showing Freeze.

| Text id | New English name | Special after this change | Japanese now | German, French, Spanish now |
|---|---|---|---|---|
| 243 (0x0F3) | NEI'S REPCA | Devil's | ネイクロー | NEI'S CLAW |
| 433 (0x1B1) | TWIN LIGHTNING | Tempest | 迅雷 | PARTISAN of LIGHTNING |
| 291 (0x123) | TWIN FREEZE | Blizzard | 流星棍 | METEOR CUDGEL |
| 396 (0x18C) | SWORD of REVIVAL | Fill | フロウウェンの大剣 | FLOWEN'S SWORD |
| 397 (0x18D) | SWORD of FROST | Freeze | フロウウェンの大剣 | FLOWEN'S SWORD |
| 398 (0x18E) | SWORD of FLAMES | Burning | フロウウェンの大剣 | FLOWEN'S SWORD |
| 399 (0x18F) | SWORD of STORMS | Tempest | フロウウェンの大剣 | FLOWEN'S SWORD |
| 400 (0x190) | SWORD of DEVILS | Devil's | フロウウェンの大剣 | FLOWEN'S SWORD |
| 401 (0x191) | SWORD of CHARGE | Charge | フロウウェンの大剣 | FLOWEN'S SWORD |
| 402 (0x192) | SWORD of MANA | Soul | フロウウェンの大剣 | FLOWEN'S SWORD |
| 404 (0x194) | SWORD of DARKNESS | Dark | フロウウェンの大剣 | FLOWEN'S SWORD |
| 403 (0x193) | FLOWEN'S OATH | Spirit | フロウウェンの大剣 | FLOWEN'S SWORD |
| 405 (0x195) | SABER of REVIVAL | Fill | ＤＢの剣 | DB's SWORD |
| 406 (0x196) | SABER of FROST | Freeze | ＤＢの剣 | DB's SWORD |
| 407 (0x197) | SABER of FLAMES | Burning | ＤＢの剣 | DB's SWORD |
| 408 (0x198) | SABER of STORMS | Tempest | ＤＢの剣 | DB's SWORD |
| 409 (0x199) | SABER of DEVILS | Devil's | ＤＢの剣 | DB's SWORD |
| 410 (0x19A) | SABER of CHARGE | Charge | ＤＢの剣 | DB's SWORD |
| 411 (0x19B) | SABER of MANA | Soul | ＤＢの剣 | DB's SWORD |
| 413 (0x19D) | SABER of DARKNESS | Hell | ＤＢの剣 | DB's SWORD |
| 412 (0x19C) | DONOPH'S SPIRIT | Spirit | ＤＢの剣 | DB's SWORD |
| 253 (0x0FD) | BURNING KATANA | Burning | アギト | AGITO |
| 254 (0x0FE) | BLIZZARD KATANA | Blizzard | アギト | AGITO |
| 255 (0x0FF) | TEMPEST KATANA | Tempest | アギト | AGITO |
| 256 (0x100) | SPIRIT KATANA | Spirit | アギト | AGITO |
| 257 (0x101) | BERSERK KATANA | Berserk | アギト | AGITO |
| 277 (0x115) | KALI'S FURY | Berserk | スティングティップ | STING TIP |

## 3. Weapon descriptions (1.1.9c4)

Release 1.1.9c4 rewrites the English description of 35 weapons whose special no longer matches the text (source of truth: `data/weapon_descriptions.json`; the review and the wording are in `docs/research/game-program.md`, "Weapon descriptions and online EXP"). The other four languages still carry the original game's descriptions, so a player in German, French, Spanish or Japanese still reads the old special on these weapons (for example ALIVE AQHU says it steals HP, its Soul special steals TP).

- The list is the 35 text ids in `data/weapon_descriptions.json`. Each row has the weapon name, the text id (which is also the index into description collection 1), and the lines that change. Three of the phrases are new in English: "uses TP for power", "sacrifices HP for power", "costs Meseta for power". The Japanese, German, French and Spanish files need their own wording of the special sentence for each series (steals HP, steals TP, steals experience points, halves HP, cuts HP to 1/4, fire, freeze, paralysis, confusion, instant kill, lightning, Berserk, Spirit, Charge).
- Not checked in any language: about 22 descriptions also state tech boosts, TP costs or percentages, which GMK may have changed.
- S-Rank text: see section 4 (1.3.0c8 gave 21 S-Ranks their own text entries).

## 4. S-Rank names and descriptions (1.3.0c8)

Added 2026-12-05 at tovox's request. Release 1.3.0c8 gives 21 S-Ranks their own text entry (ids 834 to 854), so each can carry a description of its own. Source of truth: the `s_ranks` entries with a `text_id` in `data/changes/1.3.0c8.json`. The English descriptions are still drafts waiting for GMK's OK (round 2 questions file), so translate them only after that.

What each language file holds now (checked in the 1.3.0c8 image):
- **Names:** every language has the regular weapon's name in that language (in English too, the S-Rank has the regular weapon's name). German, French and Spanish use the English names for all 21, as for the other weapons; Japanese has its own. No name work is needed unless the S-Ranks should get names of their own.
- **Descriptions:** English has the new description. Japanese, German, French and Spanish have the regular weapon's description in that language, which often names a different special. For example, German ANGRY FIST says it freezes enemies, while the S-Rank's special uses HP for power.
- **Needed:** descriptions for the 21 ids in Japanese, German, French and Spanish, from the English ones. Each mentions the S-Rank's special; the phrases "uses HP for power", "uses TP for power", "lowers enemy defense", "cuts enemy HP to 1/4", "paralyzes enemies" and "can kill in a single strike" cover all 21, so the special sentence needs only those six wordings in each language.
- The other S-Ranks have no text entry of their own: they show the regular weapon's name and description in every language, the same as before 1.3.0c8, and need nothing here.

| Text id | Item code | Name |
|---|---|---|
| 834 (0x342) | 007202 | S-RED'S BLADE |
| 835 (0x343) | 007203 | BLADE DANCE |
| 836 (0x344) | 00720B | BLOODY ART |
| 837 (0x345) | 00720D | TWIN CHAKRAM |
| 838 (0x346) | 00740C | DISKA OF BRAVEMAN |
| 839 (0x347) | 007502 | VARISTA |
| 840 (0x348) | 00760D | JUSTY-23ST |
| 841 (0x349) | 007708 | L&K14 COMBAT |
| 842 (0x34A) | 00780A | METEOR SMASH |
| 843 (0x34B) | 007904 | SUMMIT MOON |
| 844 (0x34C) | 007B04 | MAGICAL PIECE |
| 845 (0x34D) | 007B0B | THE SIGH OF A GOD |
| 846 (0x34E) | 007C02 | TWIN BRAND |
| 847 (0x34F) | 007C04 | DOUBLE SABER |
| 848 (0x350) | 007F02 | HOLY RAY |
| 849 (0x351) | 00800A | SOUL EATER |
| 850 (0x352) | 00800C | GAE BOLG |
| 851 (0x353) | 00A50A | YAMATO |
| 852 (0x354) | 00A80A | GOD HAND |
| 853 (0x355) | 00A80B | SONIC KNUCKLE |
| 854 (0x356) | 00A80C | ANGRY FIST |

## 5. GAME MAGAZINE (1.3.0c8)

1.3.0c8 renamed GAME MAGAZNE (the original game's spelling) to GAME MAGAZINE, in English only (`renames` in `data/changes/1.3.0c8.json`). Text id 355 is shared by the regular weapon (008A02) and its S-Rank (007B08). German, French and Spanish still say GAME MAGAZNE, so copying the English name in fixes them; Japanese has its own name (ファミ通) and needs nothing.

## How to do it later

1. Add per-language strings to the data files (for example a `names` map keyed by language in `data/weapon_names.json`, `name` and `description` maps in `data/packs.json`, and a `description` map per S-Rank entry in `data/changes/1.3.0c8.json`).
2. Extend `ragol.rename` and `ragol.text` to write every language file from those maps, with tests that each of the five files holds the expected strings and nothing else changed.
3. Check each language in the isolated Dolphin profile: pickup popup, item list, item info window and shops, as in checklist R1.
