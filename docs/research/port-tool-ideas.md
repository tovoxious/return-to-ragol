# Free tools to look at for the PC version

A list by tovox, 2026-12-30, for the visual updates and more.

Ideas only. Nothing here is chosen, downloaded or tested. The sorting is a first opinion from general knowledge of these projects; none of their pages were opened for it. Before using any of them: check that the license fits pre:burst's GPL-3, and ask the pre:burst team whether they want it in their project or prefer another way.

Checked the same day: neither pre:burst nor sonarlib mentions any of the libraries below in its own files.

## Best fits

| Tool | What it does | Where it could help us |
|---|---|---|
| [meshoptimizer](https://github.com/zeux/meshoptimizer) | Makes 3D models cheaper to draw, and makes simpler versions for far away | The rounded Boomas and hero, fur, grass clusters: more detail at the same frame rate. Try first. |
| [Material Maker](https://github.com/RodZill4/material-maker) | Makes seamless textures from building blocks | The "rebuilt nature+" look: ground, bark, rock, metal. We make the textures ourselves, so no question about whose they are. |
| [3D Game Shaders for Beginners](https://github.com/lettier/3d-game-shaders-for-beginners) | Explains lighting and picture effects step by step | A reference for the area lighting wish: soft light, haze, contact shadows, bloom. To learn from; the effects still have to be written for sonarlib. |
| [Effekseer](https://github.com/effekseer/Effekseer) | An editor and player for spell, hit and explosion effects | Remastered techniques, Photon Blasts and hits. Needs a new link to sonarlib's drawing, so more work than the three above. |

## Maybe, for one specific need

| Tool | What it does | When it would matter |
|---|---|---|
| [Dear ImGui](https://github.com/ocornut/imgui) | Quick on-screen menus for developers | A test panel for us: lighting sliders, warp, enemy places. But sonarlib already draws its settings overlay with another menu library, RmlUi, so first see whether that is enough. |
| [GameNetworkingSockets](https://github.com/ValveSoftware/GameNetworkingSockets) | Sends game messages between PCs, encrypted, and can connect homes directly | If rtr-link has trouble between two real homes (step 8). Compare then. It still needs some way for two players to find each other. |
| [Jolt Physics](https://github.com/jrouwe/JoltPhysics) | Realistic physics | Only for show: cloth, hair, debris, falling bodies. It must not replace the game's own movement and collision, which decide how PSO feels and must match in every copy. |
| [Recast Navigation](https://github.com/recastnavigation/recastnavigation) | Finds walking paths for enemies | Only for new content such as boss rush, if enemies get stuck. The original enemies keep their own behavior. |
| [jfxr](https://github.com/ttencate/jfxr) | Makes retro sound effects | Placeholder sounds for new things such as the dodge hop or new menus. |

## Probably not for this project

| Tool | Why |
|---|---|
| [Nakama](https://github.com/heroiclabs/nakama) | It is a server that someone has to run. Our goal is online play without a host. Only relevant if we ever want leaderboards, for example for boss rush. |
| [Ink](https://github.com/inkle/ink) | For branching stories. PSO's quests already have their own script language, and quests made with it also work on GameCube. |
| [LDtk](https://github.com/deepnight/ldtk) and [Tiled](https://github.com/mapeditor/tiled) | For flat 2D levels. PSO's areas are 3D. |

## Lists to browse later

- [Awesome GameDev Agent Skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills): written for Godot, Unity, Unreal and Bevy. We use none of these, so little should apply directly. It is made of instructions for coding assistants: read any of it before installing it.
- [FronkonGames' Awesome-Gamedev](https://github.com/FronkonGames/Awesome-Gamedev) and [Kavex's GameDev-Resources](https://github.com/Kavex/GameDev-Resources): places to search when we need something specific.
