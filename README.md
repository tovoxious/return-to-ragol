# Return to Ragol

Return to Ragol (RtR) is a romhack of **Phantasy Star Online Episode I & II Plus** for the GameCube (USA, GPOE8P revision 2) by GMK and tovox. It rebalances items, drops and enemies, turns S-Rank weapons into weapons worth hunting, and lets a character's Item Pack grow from 30 to 45 slots.

This repository holds RtR's code, its change lists, the tools that build it, and what we learned about the game program. It is also the meeting point for bringing RtR to PC together with the [pre:burst](https://github.com/team-osp/re-burst) team.

**Start with the [roadmap](ROADMAP.md):** what works, what is broken, what comes next and what we need help with.

## Playing Return to Ragol

This repository is for people who want to work on the game. If you want to play it:

- Downloads, installation and game data: the [Return to Ragol wiki](https://return-to-ragol-pso.fandom.com).
- Questions and problems with the romhack: [r/PSOReturntoRagol](https://www.reddit.com/r/PSOReturntoRagol/).

## The repositories

| Repository | What is in it |
|---|---|
| return-to-ragol (this one) | The GameCube romhack and the roadmap |
| [re-burst fork](https://github.com/tovoxious/re-burst/tree/rtr), branch `rtr` | RtR on PC: Item Packs, the direct link, shared enemies |
| [sonarlib fork](https://github.com/tovoxious/sonarlib/tree/rtr), branch `rtr` | Rounded models and fur |

## What is in here

| Folder or page | What it is |
|---|---|
| `asm/` | The Item Pack code in PowerPC assembly, and the list of places where it hooks into the game |
| `data/` | Item names, descriptions and drops. `data/changes/` has one change list per release |
| `ragol/` | The Python tools that read a disc and build a release |
| `tools/editor/` | The RtR version of the ItemPMT Editor. RtR's item table can't be edited safely without it: [read this first](docs/item-pmt-editor.md) |
| `tools/re/` | Small research tools for the game program |
| [docs/setup.md](docs/setup.md) | How to set this up, run the tests and build |
| [docs/releases.md](docs/releases.md) | What each release changed |
| [docs/item-packs-technical.md](docs/item-packs-technical.md) | How the bigger Item Packs work |
| [docs/item-packs-everywhere.md](docs/item-packs-everywhere.md) | What it takes to make them work online |
| [docs/research/game-program.md](docs/research/game-program.md) | Addresses and findings about the game program |
| [docs/research/program-changes.md](docs/research/program-changes.md) | Every place where RtR's program differs from the original, and why |
| [docs/research/action-replay-codes.md](docs/research/action-replay-codes.md) | Which cheat codes fix real bugs, and how they could be built in |
| [docs/ideas.md](docs/ideas.md) | Ideas for the PC version |

## Good to know

- **No game files.** Nothing from the disc is in here, and please don't add any. You need your own copy of the game.
- **Unofficial.** This is a fan project. It is not made, approved or supported by SEGA. Phantasy Star Online is a trademark of SEGA.
- **How it is made.** GMK worked for 2+ years balancing and editing weapons, armor, enemies and more via the existing PSO community modding tools. Claude was brought in near the end of the project to research and see if larger inventory space was possible. That code, and the updated ItemPMT Editor to support it, were written with Claude, an AI assistant, and directed and playtested by tovox. The release build tools for updates after the Item Packs were implemented and the research notes were made the same way.
- **License.** Our own work is under the [GPL-3.0](LICENSE) or any later version. The ItemPMT Editor and the Action Replay codes are other people's work and are not covered by it: see [credits](CREDITS.md).
