# The plan

## Shape

| Part | What it is | Rule |
| --- | --- | --- |
| `crates/rpg_core` | The simulation: time, quests, dialogue, inventory, characters and their schedules, combat, later machines and the economy | Deterministic. No clock, no random source, no GPU. Seeds and time are passed in. |
| `crates/rpg_world` | Places as data: terrain, props, spawn points, navigation, lighting moods | Data in files, so tools and agents can edit a level without compiling |
| `crates/rpg_client` | The game people play, on web and desktop | Draws the simulation and sends it actions. Holds no rules. |
| `crates/rpg_cli` | `rpg`: load a scenario, step, act, inspect, take a screenshot, replay | Every command has JSON output. Anything the studio can do, the CLI can do. |
| `crates/rpg_studio` | The visual scenario builder and debugger, on LeptosKit | Uses the same scenario files and control protocol as the CLI |
| `crates/rpg_assets` | Fetch, check, convert, pack and credit assets, and voice lines | Every asset has a source, a licence and a hash, or it does not ship |

The simulation, the CLI and the studio share one **scenario** format: a place, a time, a cast, quest state and a seed. "Step in at any point" means loading a scenario, and a saved game is one too.

## Milestones

1. **Foundations.** Research, a game frame drawn to a real surface in the browser and in a window, and an asset taken from source to screen.
2. **The village.** A small, beautiful, complete slice: the boy with a third-person camera, the elder, mum and dad with voices, and the first two quests from start to finish. In [Quest 1](story/prologue.md#quest-1-the-shy-leaf) he fetches a herb for the elder, in the afternoon. In [Quest 2](story/prologue.md#quest-2-the-goat-on-the-roof) he speaks to mum and dad, and the village turns to golden hour. Playable on web and desktop, with keyboard, controller and touch. This is where the look and the frame budget are proven.
3. **The fight.** A small arena with the grown hero: punch, roll, dodge, spear and bow against two kinds of enemy, with hits that land, blood, and a camera that sells it. Built beside the village rather than after the whole prologue, because combat is the riskiest thing to get right and everything later depends on it.
4. **The beach and the ship.** Exploring, stowing away, and the voyage.
5. **Lisbon.** The first district, the first lessons, and firearms.
6. **The return.** Founding a village: resources, trade, standing, machines, and defending it.
7. **Living characters.** AI-driven conversation and missions.

Quality before quantity: milestone 4 does not start until the owner is happy with how the village looks and how the fight feels.

The story behind these milestones starts in [world.md](story/world.md), which links to the rest.

## Starting targets

Corrected by [the graphics research](research/graphics.md), which says where each number comes from. None has been measured yet; the shipped build decides.

| Target | Desktop | Mobile web |
| --- | --- | --- |
| Device | MacBook Pro, M2 Max | Pixel 9a or iPhone 16e; floor, Galaxy A56 |
| Frame rate | 60 fps | 30 fps |
| Internal resolution | 2560×1440 | About 1280×720; 960×540 on the floor device |
| GPU time per frame | 12 ms | 22 ms, so the phone stays cool |
| Download before play | 40 MB | 20 MB |
| Memory for the tab | 1.5 GB | 450 MB |
| Draw calls, shadows included | 1,000 | 300 |
| Triangles, shadows included | 1.2 million | 200,000 |

How it should look is in [art-direction.md](art-direction.md).

## The engine

Engine work happens on the `feat/rpg-engine` branch of `leptoskit/leptoskit`. Each change is its own pull request **into that branch**. One draft pull request tracks the branch against `main` and stays unmerged until the owner has verified the work is useful. An engine API earns its place by being general: nothing in LeptosKit may know about this game, and nothing may slow an app that does not use it.
