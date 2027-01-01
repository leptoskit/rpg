---
name: scenario-testing
description: Set up any moment of the game and check what happens, with the `rpg` command line, and write quests and things to interact with in the content files. Use it when you add or change a quest, a line, a place, a character, a thing the player can touch or a rule of the simulation, when you need to know what somebody is doing and why, when you want to reproduce a bug, or when you have to prove that a quest can still be finished.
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

## Write a scene

A scene is a `[[scene]]` in a quest's file. It starts when everything in `when` is true, and plays once. Its `beats` run from top to bottom.

**`holds` says how much of the boy it needs.** `"etebom 8"` keeps him within 8 metres of Etebom, and he can wander, look and touch things all the while. If he goes further, whoever is speaking finishes, everybody waits, and they go on from there when he is back. `false` lets him go anywhere. `true` keeps him where he is: use it only when somebody has hold of him, or when keeping still is what the scene is about.

| Beat | What it does |
| --- | --- |
| `{ line = "Q1-010", who = "nkoyo", says = "…" }` | Somebody speaks. `how` is a direction. `seconds` leaves a silence in it |
| `{ choice = "q1_first_pit", prompt = "…", options = [ … ] }` | The player picks. An option is something to look at, `look = ["pit_big"]`, or a line in a list, `id = "name_udo", words = "Udo"`. With both, looking at the thing picks out the line. Its own `beats` run, and then the scene carries on below the choice |
| `{ wait = "q2_print", until = ["is wall_clay printed"] }` | Nothing happens until this is true, and has been for as long as `seconds` says. With no `until` it is a pause |
| `nudge = { seconds = 6, again = 7, turns = [[ … ], [ … ]] }`, in a wait | What happens if he is slow: the first turn after 6 seconds, the next 7 seconds later, and then the last one over and over. With `when = [ … ]` the time only counts while that is true, so it can also answer a mistake |
| `{ holds = "mum 2" }` | From here on it needs this much of him |
| `{ quest = "q1", step = "fetch" }` · `{ set = "flag" }` | The quest moves on · the world remembers |
| `{ give = "item" }` · `{ take = "item" }` | Into his hands · out of them, whether he was given it or picked it up. With `to = "dad"` something he picked up is then in Dad's |
| `{ order = "goat", route = [ … ], doing = "…", why = "…" }` | Somebody has something to do. `pace` is `walk`, `trot` or `run`, `look` is what they look at when they get there, `follow` is whom they stay close to, and `enters` is where they come in if a scenario left them out |
| `{ becomes = "wet", on = "wall_clay" }` | A thing is different now. With `at = [26, 80.6]` it is somewhere else, too |
| `{ startle = "leaf_patch" }` | Something has frightened the shy leaves, or the one in his hands. If there is none, nothing happens |
| `{ ripple = "open_water", radius = 0.2, speed = -5 }` | The water is touched there, this wide and this fast: see [below](#say-how-it-looks-and-what-it-does-to-the-water) |
| `{ hear = "goat", sound = "a bleat" }` · `{ see = "mangrove_edge", sight = "birds" }` · `{ light = "night" }` | A sound, and where it comes from · something to see, and where · the light turns |

- **A scene waits for the world, never for a button.** Holding, turning round, looking up and standing still are all one `wait`. What the player did to make it true is up to them.
- **There is no `if`.** Write another scene with `done <scene>` and `flag` or `not flag` in its `when`. The first in the file whose time has come goes first.
- **Ask for the person who has to be there, not only for the boy.** `near hero dad 8` and `near hero landing 16` can never both be true once Dad has gone home, and the automatic player walks from one to the other for ever. `near dad landing 16` is what was meant.
- **Never let the player miss a moment by being quick.** Put people where they need to be with an earlier order. Skipping a line only makes time pass faster while somebody has his attention, so they still arrive.
- **Give everything he has to hear something to see as well.** Somebody may be playing with the sound off.

## Add something to interact with

The village is full of things nobody asks him to touch. Put a `[[thing]]` on the map **where he already walks**, and say what can be done to it with a `[[verb]]`. Nothing needs compiling:

```toml
[[thing]]
id = "stool"
name = "Mum's stool"
at = [58.8, 124.6, 0.3]
state = "upright"             # one word, if that can change
loose = true                  # if a hand can pick it up
# node = "stool"              # which part of its place's model it is, if it has one
shows.wobbly = [{ turned = [0, 20, 0] }]

[[verb]]
id = "rock_the_stool"
on = "stool"                  # a thing, an animal, a person or a patch of leaves
verb = "rock"                 # one word: animation, sound and physics go by it
prompt = "Rock it."
hands = "One foot, slowly, while he looks the other way. It goes to and fro with a clack."
when = ["is stool upright"]
becomes = "wobbly"
# reach = 1.2                 # metres
# hold = 2                    # seconds with the button down. Letting go puts it back
# meanwhile = "leaning"       # how it is while the button is down
# stands = [[-0.52, 0.22]]    # where he has to be for it, in metres from its middle
# braces = 0.6                # seconds he stands there before his hands are on it
# even_held = true            # also while a scene keeps him where he is
# sends = 5                   # how far a loose thing rolls away from him
# pushes = 5                  # how hard it pushes a thing with a `make`, in newton seconds
# then = [{ give = "seed" }]  # any beat that happens at once

[verb.copied]                 # how it goes when Uyai does it after him
hands = "She pushes it with both arms. It doesn't move. She sits on it instead."
# becomes, sends and then work here too. Only he pushes

[[change]]                    # what time does to it
on = "stool"
from = "wobbly"               # or a list
after = 30                    # seconds
when = ["not near hero it 8"] # and not before this is true
becomes = "upright"
# by = "dad"                 # who does it, if it is somebody. They walk there first
# at = [57, 122]              # where it is by then
# then = [{ see = "stool", sight = "somebody has put it back" }]
```

- **Say what the hands do.** Somebody will animate it from `hands` and nothing else: which hand, how fast, where he is looking. `rpg verbs` lists them all.
- **One entry can be for several things**: `on = ["brown_hen", "grey_hen"]`. In `when`, and in the beats of a `then`, the word `it` is whichever one he is at.
- **What he can do with the thing in his hand is a verb on that thing**, with `when = ["has hero it"]`. It is offered wherever he looks, after whatever he is looking at. `{ take = "it" }` in its `then` means that the thing is gone, and `{ take = "it", to = "uyai" }` that she has it now.
- **Make sure somebody notices.** Whatever he does has to leave something behind and come up again: somebody mentions it, time or the tide changes it, or it makes something else possible. `rpg check` names a verb that nothing ever asks about. The world counts what he does, so `did hero kick_a_pod 2` can start a scene.
- **Uyai copies him** from the moment she follows him in Quest 2, if the verb has `copied`. She watches for two seconds, waits until nobody is speaking, goes to where he stood and does it her way. Nothing else in the content needs to know. She can't move a quest on.
- **None of it may stop the story.** Give a scene that answers him no `holds`, and let nothing in a quest wait for it.
- **`stands` is for a thing that he has to get behind or beside.** Each place is how far along, and how far to the left. Along is the way he pushes what stands, and the way that what lies there lies. It is still a tap: he walks to the closest of them that he can get to, two metres at most, stands there for `braces`, and only then is it done. Nothing has happened to the thing if he is steered away, if it moves, if somebody is in the way, or if a scene wants him first. Take both numbers from the animation. Without room for it, it isn't offered.
- **Its state is saved**, and anything can ask about it: `is stool upright`, in a scene, a verb, `--until` or `assert`.
- **Doing it sends one event**, `did`, with the verb, the thing and how it is now. A held one, and one with `stands`, also sends `began`, and `let_go` if he stops too soon.
- **The core says where a thing ends up**: kicked, thrown, put down or carried off by the tide. `came_to_rest` and `became` say where that is, and the engine draws the way there. If its physics stops the thing somewhere else, it says so with the action `rest stool 58.9,124.2`, or `rest stool 58.9,124.2 over 0.6,0.8` for one that lies on its side with its top to the north-east. That counts if it is on the map, within a metre of the core's own answer, clear of walls and doorways, and off any small spot that a quest needs. Otherwise the core's answer stands, and `came_to_rest` says where that is. It is in the recording, so a replay is exact, and in the save.
- **A verb that does something no beat can do** is one small function called from `finish` in `crates/rpg_core/src/verb.rs`. There are five: `take`, for a shy leaf, `sit`, `climb`, which leaves him standing at the thing's own height, `carry`, for a `loose` thing, and `throw`, which throws what he carries at whatever the verb is on. `put down` is an action, and works anywhere.

### Furniture that gives

**A thing with a `make` is solid.** Everybody goes round it, and the boy pushes it when he is steered into it. It slides, or it goes over and lies there, and pushes what it falls on. How hard he walks into it comes from his `weight` and speed in `cast.toml`.

```toml
[[make]]
id = "three_legged_stool"
mass = 4.4                    # kilograms
# Metres. From its middle to the nearest line between two feet, how high its weight is, how high it
# is, and how wide. Something wide and low never goes over. It slides.
stands = { edge = 0.10, middle = 0.24, high = 0.34, wide = 0.34 }

[[thing]]
id = "stool"
make = "three_legged_stool"
state = "standing"            # it needs a word for how it stands
# over = "tipped"             # and the word for when it lies on its side. Left out, it is "over"
```

- **Its state and how it lies go together.** Pushed over, it is `over`. A verb or a `[[change]]` that makes it `over` lays it down, away from whoever did it. Anything else that it becomes stands it up again. So *set up* is a verb with `when = ["is stool over"]` and `becomes = "standing"`.
- **It needs no `shows` for lying down.** Whoever draws it has the way it lies.
- **The events** are `slid`, `went_over`, `came_to_rest` when it lands, and `stood_up`.
- **A `[[change]]` with a `by` is done by hand.** Once it is due, whoever it names looks for a way, walks there, does it when they can reach it, and goes back. What has gone far from its `at` comes home a pull at a time. They don't leave a scene, a meal, a seat or a route for it, nor with something in their hands, and they turn back if one of those comes up, or if a `when` no longer holds. Their order stands all the while, so they take it up again. If there is no way, or they aren't there in thirty seconds, they leave it, and try again after thirty more.
- **Something long that nobody can push is `solid`**, such as a log: `solid = { ends = [[43.063, 93.193], [42.228, 93.452]], radius = 0.178, moved.rolled = [0.16, 0.51] }`. `ends` are the middles of its two ends. `moved` says where it is in another state, and has to be what `shows` does to the model. `rpg check` compares them. Whoever it comes to rest on can walk out, and not further in. When it moves, it pushes what has a `make` along. It can't move, and the verb isn't offered, while somebody stands in front of it or something there has nowhere to go.
- **Nothing is ever pushed into what doesn't give, or through it.** That is every `[[obstacle]]` and everything `solid`. So measure a new prop on its model, and give it an obstacle. With `lets_people_by = true` it stops things and not people. That is for cloth, and for the last few centimetres of something that people have to squeeze past.
- **Nobody is shut in.** Whoever can't get past for two seconds moves it out of their way. Nothing that is pushed stops in a gap that people go through, or on a spot of half a metre or less that a quest sends somebody to.

Put verbs that are always there in the map's file, and verbs that belong to a quest in the quest's.

### Say how it looks, and what it does to the water

**`shows` has one entry for every state a thing can be in**, except the first, which is how its model rests. `rpg check` names any that are missing. Each entry is a list of what to do to a model, so whoever draws the game needs no rule about any one thing. An empty list means that nothing shows:

| Field | What it does |
| --- | --- |
| `moved = [0, 0, -0.1]` | Metres east, north and up, on top of where the thing is by now |
| `turned = [0, 90, 0]` | One turn. The three numbers are its axis, east, north and up, and it is as long as the degrees. `[0, 0, 90]` turns from east to north |
| `hidden = true` · `wet = true` | Out of sight · wet, or the ground there is |
| `mark = { what = "heel_curve", size = 0.7, from = [0, 0.2, 0] }` | A picture on the ground or on the thing, this many metres across. `from` is how far from the thing |
| `node = "spear_net"` | Another part of the model, if it isn't the thing itself that changes |

If the thing is in a model, give it that `node`. The names and places are in the table in [docs/places.md](../../../docs/places.md#what-moves-at-the-landing), and `rpg check` fails if the name isn't there or the thing is more than half a metre from it. Move the thing, not the table.

**A verb that touches water says so**, with a `ripple` in its `then` for each time it does. It is in metres and metres a second, and never changes the state:

```toml
then = [
  { ripple = "it", radius = 0.1, speed = -1.6, away = 3, short = 3.6, after = 0.5 },  # it skips
  { ripple = "it", radius = 0.12, speed = -0.8, after = 1.1 },                        # and goes in
]
```

`speed` is up, so whatever goes in is less than 0. `away` drags the water away from the boy, `short` is how far before the place it happens, on his side, and `after` is how long it takes to get there. `rpg verbs` lists them, and the event is `rippled`.

## Prove a quest still works

```sh
rpg check            # every line, place, person, model and scenario makes sense, and he is never bored
rpg autoplay --all   # every option is picked, in four styles, and every line is said by somebody
```

`rpg check` also plays both quests and fails if there are more than 15 seconds with nothing in reach. In reach means something to pick, or something to touch within two metres of his hands' reach. While he is held, it has to be within reach already. One of the players has touched everything on the way once, so a thing that can only be used once doesn't count twice.

The automatic player comes in four styles: careful, hasty, curious, who touches everything once, and clumsy, who runs into everything that gives. It does whatever the next scene or verb is waiting for, so most new quests need no new code in it.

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
- **`hold` lasts until `release`.** `rpg act out/a.json hold --seconds 2` holds for two seconds and is still holding.
- **`use` can take a second or two**, when the verb has `stands`: `rpg act out/a.json use shove --until 'is stool over'`.
- **Look straight at a thing to use it.** `inspect` says what he is looking at. A roof is up: looking at the wall below it is not enough.
- **A scenario made by hand has to list the scenes that are over** in `scenes_done`, or those whose `when` is still true will play. Starting from a saved game does it for you.
- **Put lasting checks in `crates/rpg_core/tests`**, next to the ones for these quests. They use the same words.

## If you need something that isn't there

A new kind of condition is one line in each of four places in `condition.rs`: the list, the check, the answer and the parser. A new action is the same in `action.rs`, plus what it does in `step.rs`. Add one when a quest needs it, not before.
