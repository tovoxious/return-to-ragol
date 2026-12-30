# Contributing

Everyone may open an issue or suggest a change. The [roadmap](ROADMAP.md) shows what is needed.

**Where things belong**

- The PC game: [pre:burst](https://github.com/team-osp/re-burst/issues).
- Help with playing the romhack: [r/PSOReturntoRagol](https://www.reddit.com/r/PSOReturntoRagol/).
- RtR's code, tools and research: here.

**Rules**

1. Never add game files or anything decoded from them: no discs, `.dol`, `.prs`, `.pr2`, `.gsl`, `.rel` or save files. `.gitignore` blocks the usual ones, but look at what you are adding.
2. Don't guess about game code. Write down the address and how you know, as in [game-program.md](docs/research/game-program.md).
3. Changes to items, drops and balance are GMK's and tovox's call. Open an issue first.
4. No item may disappear from a drop or a box by accident. A test checks this.
5. Run the tests before you send something (see [setup](docs/setup.md)), and say what you tried in the game itself.

**How changes get in**

This repository is a cleaned copy of the one we work in. If we take your change, it goes into that one with your name on it and comes back here with the next update.
