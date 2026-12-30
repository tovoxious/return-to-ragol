# Item Packs that work everywhere

Goal for the PC version: 35, 40 and 45 slots that work the same offline and online. This page collects what we know about why that is hard on the GameCube, and what the PC version has to solve.

## Today

- **GameCube, one player:** up to 45 slots.
- **GameCube, split screen and online:** the pack shows 30. Items 31 and up are hidden, stay in the save, and come back in single player.
- **PC version:** up to 45 slots offline. Items past 30 are not saved yet, and the bigger pack is off online.

How the GameCube version stores the extra items is in [item-packs-technical.md](item-packs-technical.md), section 3.2.

## Why online stops at 30

- The character data a game sends has a fixed list of 30 items, both to a server and to a player who joins.
- A server such as newserv keeps its own copy of every pack, with 30 places. If a player acts on an item the server doesn't know, the server closes the connection.
- newserv's author does not plan 45 real slots, which is understandable: its other players use the original game.

## On the GameCube: a pocket beside the pack

Newserv's author is fine with this idea, which needs no change to a server:

- Online, the real pack stays at 30. The 5, 10 or 15 extra slots become a small personal store that only the player's own game knows about, opened like the bank.
- Putting an item in sends the game's own message for removing an item (6x29). Taking it out sends the one for creating an item (6x2B). newserv accepts both in a game, not in the lobby.
- Before an item comes back, the game must check that the pack has room.
- Back in single player, those items are slots 31 to 45 again.

It is designed but not built.

## On PC: the real thing

Everyone in a room uses the new version, so we can add to the messages instead of working around them. What it needs:

1. **Saving.** Slots 31 and up are part of the character's save, written together with the first 30. A crash must never leave one half older than the other.
2. **Joining a room.** A joining player gets every other player's pack. That needs a second part after the original 30 item list.
3. **The host's copy.** Whoever plays the server's part must know all 45 slots, or it will refuse items it has never heard of.
4. **The three items.** Rico's Blessing, Elly's Grace and Soul of Heathcliff need to work online, once per character and in order, as they do offline.
5. **Every list.** The game's menus had room for 30 to 33 items. On PC, the shop, bank, mag and equip menus still show only the first 30.
6. **Battle and Challenge mode** use their own packs. Items must not cross over.

Connecting to an ordinary server with players of the original game means going back to 30 and the pocket idea.

## Questions for the pre:burst team

- Where should a larger pack live in your save format?
- If you build a room host into the game, can it read a pack size per player?
- How should two games find out that they both know the longer list?
