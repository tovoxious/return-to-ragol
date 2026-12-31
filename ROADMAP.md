# Return to Ragol and the PC version: roadmap

State of 2026-12-30. Return to Ragol (RtR) is a romhack of Phantasy Star Online Episode I & II Plus for the GameCube by GMK and tovox. The version players have now is ver.2. This page is about bringing it to PC on top of [pre:burst](https://github.com/team-osp/re-burst), and what we would like to do together with its team.

## Goals

**RtR on PC**

1. Online play without having to rely on a private server, such as a direct connection between friends.
2. Bigger Item Packs (35, 40 and 45 slots) that work the same offline and online.
3. Better looking enemies and areas, so that every area looks as good as pre:burst's Pioneer 2 with its reflections.
4. The fixes and patches people need to enjoy PSO Episode 1 & 2, built in: Dark Falz and Olga Flow drops, more action palettes for controllers, and others.
5. Episode 4, with its items balanced to RtR's standards.

**Shared with the pre:burst team**

1. Several ways to play online.
2. A finished pre:burst client.
3. A finished re:burst client, with Episode 4, Blue Burst features and more.

## What works today

All of it is experimental and was built on pre:burst `0ba8b3b`.

| Part | State |
|---|---|
| RtR's items, drops and enemy stats | Imported from the player's own RtR disc. Checked against the disc in the running game |
| Item Packs | 35, 40 and 45 slots work offline. Items past 30 are not saved yet |
| Two players in one room | Works with two copies on one PC, with added delay and lost messages. Not yet tried between two homes |
| Direct link (`rtr-link`) | Encrypted, Windows only. newserv runs on the host's PC |
| Enemies the same for everyone | Forest only: places, attacks, hits and misses, wolves' moves, Rappies running off, how handgun shots end |
| Rounded models | The Booma family and one RAmarl outfit, made at import. Claws and gear edges stay sharp |
| Fur | A short coat on the Booma family, about 0.3 ms of GPU time per frame on our test PC |

## Problems we found in pre:burst

| Problem | State |
|---|---|
| The bank shows no meseta | Fixed in our copy, ready to offer |
| Episode 2 floors 5 to 9 crash while loading | v0.1.0 crashes too (floors 5 and 7 tried). Cause not known |
| GameCube saves show as damaged | pre:burst reads and writes them since 2026-12-30. We still have to try it with RtR characters |

## Next

**Online**

- Play between two homes.
- Share enemies in the other areas, Mothmants' attacks and bosses.
- Test three and four players in the real game.
- Room codes, so that nobody has to type an address or start a server.
- Item pickups that feel instant, and items that are never lost.

**Item Packs everywhere**

- Save items past 30.
- Carry more than 30 items through online play. PSO's own messages have room for 30, so this needs an addition to them that every player in the room understands.

**Look**

- Light and shadow in the areas: soft sunlight, haze and contact shadows, with PSO's strong colors kept.
- More rounded enemies, characters and outfits, and fur, scales or hide where it fits.
- Grass, trees, wind and HD textures.
- Every new visual can be switched off.

**Play**

- Lock-on that works together with classic targeting.
- Running at full speed near enemies.
- A dodge hop.
- A boss rush mode.
- An option to keep your meseta when you die.
- The built-in fixes: Dark Falz and Olga Flow drops, four action palettes on the d-pad, enemies in the Episode 2 VR Spaceship that drop nothing, and the public bug fixes for this version of the game.

**Menus and saves**

- Try pre:burst's new GameCube and Dolphin saves with RtR characters and full Item Packs.
- Saving that never pauses the game.
- "Party" in place of "Team" where it means the people in one room.
- A "Quit game" choice on the title screen, and first-start screens that make sense on a PC.

**Episode 4**

- Not started. See the questions below.

## What we would like to know from the pre:burst team

1. Are you already working on online play or on sharing enemies between players? We don't want to build it twice.
2. Which ways to play online do you have in mind, and would a direct link fit beside them?
3. Which of our changes would you like in pre:burst itself, and which should stay an RtR add-on?
4. How do you like to get changes: small pull requests to `staging`, or something else?
5. How did you do Pioneer 2's reflections, and can the same be used in other areas?
6. What do you plan for Episode 4? Where would its models, maps and quests come from, so that nobody has to share game files?
7. Are you working on the Episode 2 crash?
8. How should mods such as RtR plug in, so that your updates don't break them?

## Where to report things

- Problems with the PC game: [pre:burst](https://github.com/team-osp/re-burst/issues).
- The RtR romhack: [r/PSOReturntoRagol](https://www.reddit.com/r/PSOReturntoRagol/).
