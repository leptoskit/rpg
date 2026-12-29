---
name: scenario-testing
description: Set up any moment of the game and check what happens, with the `rpg` command line. Use it when you add or change a quest, a line, a place, a character or a rule of the simulation, when you need to know what somebody is doing and why, when you want to reproduce a bug, or when you have to prove that a quest can still be finished.
---

# Scenario testing

A game is one JSON file. `rpg` reads it, does one thing, and writes it back. There is no server, so you can stop at any moment, look, copy the file, try two things, and go back.

Build it once with `mbx build --release -p rpg_cli`. The program is `target/release/rpg`, called `rpg` below. Keep games in `out/`, which Git ignores. Add `--json` to any command to read the answer from a program.

## Ask one question

1. **Start as close to it as you can.** `rpg list` shows the moments that ship. `rpg start quest1-spring out/a.json` starts one.
2. **Move to the moment before.** `rpg step out/a.json --until 'at q1_first_pit'`
3. **Do the thing.** `rpg act out/a.json run to leaf_patch --until 'not open leaf_patch'`
4. **Ask.** `rpg assert out/a.json 'startled hero leaf_patch 1' 'quest q1 fetch'` exits with 0 for yes and 1 for no.
5. **If the answer is a surprise**, look: `rpg inspect out/a.json`, `rpg inspect out/a.json goat`, `rpg events out/a.json`, `rpg map out/a.json --around hero`.

`rpg assert --help` lists every condition, and `rpg act --help` every action. They are the same words in content files, commands and recordings.

## Try two things from one moment

`--out` leaves the file you started from alone:

```sh
rpg act out/a.json run  to leaf_patch --seconds 3 --out out/ran.json
rpg act out/a.json walk to leaf_patch --seconds 3 --out out/walked.json
```

## Make a new situation

Copy the nearest file in `content/scenarios` and change it. Only `place`, `day`, `time_of_day`, `seed` and `cast` are needed. The rest has defaults.

- **Say where people stand by name**: `"at": "spring_edge"`. It still makes sense after somebody moves the spring. Numbers work too.
- **Leave out whoever you don't need.** A scenario at the spring with only the hero in it has no goat to spoil it.
- **Start in the middle of a scene** with `"scene": { "scene": "q1_the_step", "at": "Q1-130" }`.
- **Any saved game is a scenario.** Play to the moment, then `rpg start out/a.json content/scenarios/my-moment.json`, and give it a `title` and an `about`.

Then run `rpg check my-moment`. It checks every name in the file.

## Prove a quest still works

```sh
rpg check            # every line, place, person and scenario makes sense
rpg autoplay --all   # every branch is finished, and every line is said by somebody
```

Do both after any change to `content/`. If the automatic player gets stuck, `rpg autoplay --out out/stuck.json` keeps the game where it stopped, ready for step 5 above.

To keep a bug, keep the recording: `rpg record out/a.json > bug.json`, and later `rpg replay quest1-start bug.json`. A recording only works from the scenario it was made from, with content that behaves the same.

## Rules that will save you time

- **Compare hashes to prove two runs are the same**, and never paste one into a test as the right answer. Moving a tree changes it, and so does adding a field.
- **Wait for conditions, not for seconds.** `--seconds 4.5` breaks when somebody rewrites a line.
- **`act` lasts one tick** unless you give it `--until`, `--seconds` or `--ticks`. Walking goes on until he arrives, or until `stop`. `--until 'still hero 0'` is "until he gets there". Add a shorter `--limit` if a wall could stop him.
- **Scenes begin on the first tick, not before it.** Right after `start`, `free` is true even if the old people are about to talk.
- **He looks where he walks.** To look at something else, stop, then `look`.
- **`--until` gives up** after 120 seconds of the game with exit code 1, and still saves, so you can see why.
- **Exit code 1 means no. 2 means the question made no sense**, such as a misspelt id.
- **Put lasting checks in `crates/rpg_core/tests`**, next to the ones for Quest 1. They use the same words.

## If you need something that isn't there

A new kind of condition is one line in each of four places in `condition.rs`: the list, the check, the answer and the parser. A new action is the same in `action.rs`, plus what it does in `step.rs`. Add one when a quest needs it, not before.
