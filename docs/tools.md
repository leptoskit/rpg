# The tools: reading it, hearing it, seeing it, and putting it right

How the owner dives into any line or any scene, says what is wrong with it, and gets it fixed. How early players do the same while they play. And how a fix reaches them without a large download.

This is a plan, and part of it is built. **Slices 1, 2 and most of 3** say so where [section 8](#8-the-order-of-work) describes them, with what came out differently. Everything after them is still only a plan.

Asked for by the owner on 31 December 2026. Proposed here: the shape of each part, the order, and what to leave out. Read on the same day: this repository at `ecc0bed`, LeptosKit at `822814b2e` on `feat/rpg-engine`, monochange at `3c065d38`, and Canvist at `81dc14e`.

**The short version**

1. **One small record holds the whole design together: the *moment*.** It is an address for any instant of the game. A line in the script page, a mark on the picture, a player's report and a failed test all point at one. Build that first, and the rest are thin.
2. **The studio is two things, not one.** A web page for words, voices and the list of marks. The game itself, with a pause key and a pointer, for looking. We don't build a second viewer.
3. **There is one list of work: this repository's GitHub issues.** monochange is the front door for players. It already turns an accepted report into an issue.
4. **A light update is a small signed list of files**, using LeptosKit's `leptoskit_codepush` as it stands.
5. **The first two slices are small and share no files**: edit a line, and jump the game to it. Each is meant to be in the owner's hands within a day or two.

## 1. The whole loop

An AI writes. The owner reads, listens and looks. What is wrong gets marked at the exact place. Somebody fixes it, and shows the same place again. The fix goes out small. Players mark things too, and theirs join the same list.

```text
  AI drafts words, voices, scenes <────────────────────────── ideas ──┐
        v                                                             │
  THE STUDIO, on the owner's machine                                  │
     read and edit a line       the script page (web, Canvist)        │
     hear it, choose a take     the voice page (web)                  │
     go there and look          the game, paused                      │
        v                                                             │
  A MARK: a moment, a kind of fault, a few words                      │
        v                                                             │
  ONE LIST OF WORK (GitHub issues) <── accepted by the owner <──┐     │
        v                          <── a check that failed      │     │
  an AI or a person fixes it, in a pull request  <── not right  │     │
        v                                             ^         │     │
  the same moment again, before and after ────────────┘         │     │
        v                                                       │     │
  A LIGHT UPDATE, signed                                        │     │
        v                                                       │     │
  PLAYERS: pause, pick, send ──> monochange: sort, group ───────┴─────┘
```

The same moment is used all the way round: the owner clicks it, the AI opens it, and the proof of the fix is that moment drawn again. And nothing skips the owner. Only an accepted mark becomes work, and only a merged pull request becomes an update.

## 2. The addressable moment

> **A moment is enough to put anybody, on any machine, in front of the same thing.**

The rules in `rpg_core` are deterministic, and a scenario, a recording and a saved game already exist. So most of a moment is already ours. What is new is putting them in one small file with a camera and a line in it.

### What we measured

With the `rpg` command at `ecc0bed`, release build, on a Linux server. No picture was drawn.

| Question | Answer |
| --- | --- |
| How big is the whole state of a game in the middle of Quest 1? | 2,183 bytes of JSON. 843 bytes compressed |
| How big is everything the player did in Quest 1? | 40 actions, 1,399 bytes |
| How long does it take to play the rules again, up to `Q1-430`? | 0.11 seconds, for 141 seconds of game |
| Does the tick of a line survive an edit? | **No.** Ten more words in `Q1-010` moved every later line by 200 to 217 ticks |
| Does an old recording survive that edit? | **No.** It was refused at tick 762, where something the player did was no longer possible |
| Does a line id survive it? | **Yes.** The state names the line that is being spoken by its id, so that a save still loads |

That decides the design. **A tick is exact and brittle. A line id is loose and lasts.** A moment carries both.

### The fields

One JSON object. Only the first five must be there.

| Field | What it is | Example |
| --- | --- | --- |
| `version` | The version of this format | `1` |
| `pack` | Which pack it is in. Today there is one | `"era-1"` |
| `content` | A hash of the files the rules read: `cast.toml`, `items.toml`, `places/` and `quests/`. Not scenarios, not who wrote a line | `"3f9c21ab04de"` |
| `build` | The commit of the game that made it | `"ecc0bed"` |
| `at` | **The anchor.** The quest, the scene, the line, and how many ticks after the line began | `{"quest": "q2_the_goat_on_the_roof", "scene": "q2_the_parcel", "line": "Q2-310", "plus": 84}` |
| `picks` | Which options the player had chosen, so the anchor can be reached again | `["pit_good"]` |
| `before` | **The snapshot.** The whole state a few seconds *before* the instant, as a scenario | A `Scenario`, about 2 KB |
| `since` | What the player did from there to the instant | A `Recording`, usually a few actions |
| `from_start` | The scenario's name, and the whole recording from its start. For faults that depend on everything before | `{"scenario": "quest2-wall", "recording": {…}}` |
| `camera` | `eye`, `target` and `fov_degrees`. **In the map's metres** (across, along, height), as `village.toml` counts them, and not the model's: a new model of the Landing may be laid out another way | |
| `region` | A rectangle on the picture, as fractions from 0 to 1 | `[0.41, 0.22, 0.18, 0.25]` |
| `subject` | What the rectangle is on: a person, a thing, or a named part of a model | `"mum/mouth"` |
| `said` | The hash of the line's words, and of the take that was playing | `{"words": "9b1e…", "take": "f45d…"}` |
| `deed` | An entry in the family's [ledger](story/generations.md#what-generation-one-must-record), once there is one | `null` |
| `picture`, `clip` | The hash of a PNG or a short film. The file itself is never in Git | `null` |

`subject` earns its place because an AI can act on `"silk_cotton/bark"`, and can't act on a rectangle.

**A picture is optional, always.** The game can draw the moment again. A picture is only needed when the fault is in somebody's graphics driver, and then the picture *is* the fault.

There is also a **short form**, one line under 500 characters, for places that only take a line of text: a chat, an issue title, or monochange today. It has no snapshot, so it leads to the same line and camera but not to the same footprints.

```text
/m1/era-1@3f9c21ab04de/q2_the_goat_on_the_roof/Q2-310+84/c41.2,90.8,1.5,38.9,94.5,1.3,38/r0.41,0.22,0.18,0.25
```

### How the game gets there

It tries these in order, and **says on the screen which one it used**.

| | Way | Exact? | When it works |
| --- | --- | --- | --- |
| 1 | **Snapshot**: load `before`, play `since`, stop | The rules exactly, if the content is the same. The picture closely | The content still knows every name in the state |
| 2 | **From the start**: play the whole recording again. Asked for with `--from-start` | The rules exactly, and the picture as near as it gets | The content is the same |
| 3 | **Anchor**: the automatic player plays from the start of the story to the line, with the same `picks`, then waits `plus` ticks | The same line, about the same place | The line still exists |
| 4 | **Scene**: the start of the scene it was in | Only the scene | The scene still exists |

**The picture is only close.** Where a hen's head is, how far a wrapper has swung and what a crab is doing all come from the seconds before, and `State` doesn't hold them. That is why `before` is three seconds early: the game draws those seconds behind its cover, and the bodies settle. Slice 2 has to show how close that gets.

### What breaks an address, and what happens then

| What changed | Snapshot | From the start | Anchor |
| --- | --- | --- | --- |
| A line's words, or its take | Works | Breaks after that line | Works |
| A line was added before it | Works | Breaks | Works |
| A thing was moved, or a model replaced | Works, and shows the new one | May break | Works |
| The light, or the engine | Works, and shows the new light | Works | Works |
| A line was taken out | Refused, if it was being spoken | Breaks | Falls back to the scene |
| A person or a thing was taken out | Refused | Breaks | Works |

- **Old feedback keeps its meaning.** `said` lets the studio show *"This line has changed since. It said this. It says this now."* It never closes a mark by itself, because the new line may be no better.
- **`build` is the way back.** Anybody can check out that commit and see what the reporter saw.
- **An id is never used twice.** The quests already say so at the top of each file, and the [ledger's rules](story/generations.md#what-we-must-not-do-now) say it too.

### Three examples

The lines are real. The hashes and positions are made up. Long parts are cut to `{…}`.

**A word said wrong.** Say Dad's take gets "Nyong" wrong. No camera and no snapshot: it is wrong wherever you stand.

```json
{ "version": 1, "pack": "era-1", "content": "3f9c21ab04de", "build": "ecc0bed",
  "at": { "quest": "q2_the_goat_on_the_roof", "scene": "q2_the_names", "line": "Q2-740", "plus": 0 },
  "subject": "dad", "said": { "words": "9b1e04c7aa21", "take": "f45ddda7bbe0" } }
```

**Lips that don't match.** Mum's mouth is still moving after she has finished. It needs the snapshot, because how she stands decides what we see, and a rectangle round her mouth.

```json
{ "version": 1, "pack": "era-1", "content": "3f9c21ab04de", "build": "ecc0bed",
  "at": { "quest": "q2_the_goat_on_the_roof", "scene": "q2_the_parcel", "line": "Q2-310", "plus": 118 },
  "picks": ["pit_good"], "before": {…}, "since": {…},
  "camera": { "eye": [64.1, 113.9, 1.35], "target": [65.0, 115.2, 1.42], "fov_degrees": 38 },
  "region": [0.46, 0.31, 0.08, 0.06], "subject": "mum/mouth",
  "said": { "words": "77d0c1e2b9f4", "take": "02ac9913de57" } }
```

**A tree that is wrong from one side.** Nobody is speaking. The anchor is the last line said, and the camera does the work.

```json
{ "version": 1, "pack": "era-1", "content": "3f9c21ab04de", "build": "ecc0bed",
  "at": { "quest": "q2_the_goat_on_the_roof", "scene": null, "line": "Q2-010", "plus": 1460 },
  "before": {…}, "since": {…},
  "camera": { "eye": [52.8, 101.5, 1.2], "target": [55.9, 106.9, 4.0], "fov_degrees": 50 },
  "region": [0.12, 0.05, 0.30, 0.55], "subject": "silk_cotton/bark" }
```

## 3. The studio

### Its shape

| Part | What it is | Why |
| --- | --- | --- |
| **`rpg-studio`** | A small server on the owner's own machine, and the web page it serves. The page is LeptosKit, and the editor is Canvist | **LeptosKit's Canvist editor only draws on the web.** On a desktop it is an empty view (`crates/leptoskit_canvist/src/lib.rs`, "Where it runs"). So the words have to be a web page |
| **`rpg-game`** | The game we have, with a way in (`--moment`), a pause, and a pointer | It already draws the village with the right light and flies a free camera. A viewer inside the page would be a second renderer to keep honest, and there is no web build of the game yet |
| **`rpg`** | The command line. **Everything the studio can do, it can do** | That is [the plan's rule](plan.md#shape), and it is how an AI uses the studio |

**So: web first for words and voices, desktop first for the picture.** Everything that writes a file, spends money or starts the game happens in the server, on that machine. The browser only shows and asks.

**The page and the game talk through files.** The studio writes a moment and starts the game with it. The game writes a mark into a folder, and the studio is watching the folder. No socket, no protocol and no shared memory until files are shown to be too slow. If starting the game takes too long, the first step up is a game that watches one file and jumps when it changes.

**The server listens on this machine only**, wants a token that it puts in the page's address when it starts, and refuses requests from other websites. It can spend money, so a page in another tab must not be able to call it.

**We should not use `leptoskit_admin`,** although "admin side" suggests it. It runs a *deployed website*: releases, sign-ins, traffic. It wants an identity provider, and it knows nothing about files on a disk. The studio is a workbench on one machine.

### Script and dialogue

**The page reads like a script**, not like a table: scene headings, who is speaking, the line, the direction in brackets, and choices indented under what offers them. Between the lines it shows the small orders (*she gives him the parcel*), greyed.

Click a line and it becomes an editor. `Enter` saves and `Esc` puts it back. Beside it:

- **▶ Hear it**, and **◉ Go there**, which opens the game at that line.
- **How long it takes to say**, and what that moves. A line of 14 words is about five seconds until there is a take.
- The warnings we already have rules for: over 14 words, or a word [cast.md](story/cast.md#words-and-names-what-is-checked) hasn't checked.
- **"I don't like this."** See below.

**One Canvist editor at a time**, moved to the line being edited. The other 201 lines are ordinary text. A plain text box would do for one line of 14 words. Canvist earns its place later, when a whole scene is edited as one page with comments beside it. Starting with it costs about 258 KB, which is nothing on the owner's own machine, and it gives the editor a real job. If it gets in the way of slice 1, use a text box and move on.

#### Where the words live

**The TOML files in `content/quests/` stay the truth.** They already have ids that never change, checks, tests, and comments that say why a line is as it is. A database or a second format would only add a way to disagree.

That puts one duty on the editor: **change the words between the quotes and nothing else.** Those files are full of comments, and writing a file out again would lose them. The `toml_edit` crate is made for this. A test edits a line and wants a diff of exactly one line.

[prologue.md](story/prologue.md) holds the same 202 lines a second time, for people to read. The quests are the truth, and it follows: changing a line changes its row there too, and `rpg check` fails when the two differ.

#### Who wrote a line, and which ones are finished

A beat in a quest file refuses fields it doesn't know (`deny_unknown_fields` in `crates/rpg_core/src/content/reading.rs`), and rightly: who wrote a line is no business of the rules. So it goes in a file beside them, `content/lines.toml`, which the rules never read.

```toml
[Q2-310]
by = "owner"        # or "ai"
locked = true       # nobody changes this without being asked to
words = "77d0c1e2"  # the hash of the words this is about, and of how they are said
```

- **A line with no entry is a draft**: a machine wrote it, or we don't know who did, and the owner hasn't passed it. All 202 start there. It is the honest default, and it makes *what haven't I read yet?* a question the page can answer.
- **The hash catches edits made elsewhere.** If the words or the direction change and the entry doesn't, `rpg check` says so. If the line was locked, it fails.
- **A lock is a safeguard, not security.** An AI that can edit one file can edit the other. But then the pull request shows a lock being changed.
- **History stays in Git.** Who, when and what it said before are all there already.

#### Reading what an AI rewrote

**A proposal is a branch**, and needs no format of its own. The studio opens with `--compare origin/main` and shows only the lines that differ: old above new, both with a play button. **Keep** leaves the new one. **Put back** restores the old. **Edit** does what you would think, and marks the line as the owner's. The same page works on changes that aren't committed yet.

#### "I don't like this. Change it"

That makes a mark of the kind `text`, with a moment and a few words from the owner: *too clever for a boy of eight*. It is the same record as every other mark, so it is tracked like one. The AI gets more than the note. It gets the five lines before and after, the character's entry in [cast.md](story/cast.md), the rules in the [story-and-voice skill](../.agents/skills/story-and-voice/SKILL.md), every earlier version of the line so that it doesn't offer one that was turned down, and whether changing it throws away a take somebody paid for.

It answers with **three versions, not one**. Choosing is quicker than explaining.

### Voice

The [voice research](research/voices.md) chose the cast, the model and the manifest. The studio adds ears.

- **Hear any line** as its character. With no take yet it says so, and offers to make one.
- **Say it another way**: change the direction (`how`), not the sliders. The research says to pin the settings to each character, or they stop sounding like themselves.
- **Keep every take**, with what made it. They sit side by side: play one, play the other, choose. Choosing a take is a change to the content, with a diff, like changing a word.
- **See the letters** under the wave. Where the timing is wrong, the lips will be wrong. That tells *the voice is bad* from *the lips are bad*.
- **The price comes first.** "28 characters, 3 takes: 84. You have used 412 since you started." Above a limit given when the server starts, it refuses.

**A sense of scale.** The two quests are 202 lines and 5,446 characters. The research put the smallest paid plan at about 75,000 characters a month, so one take of everything is a fourteenth of that, before directions are added. **Trying again is cheap, and the page should make it easy.**

**Where things live**

| What | Where | Why |
| --- | --- | --- |
| **The ElevenLabs key** | On the owner's machine only. `msr --reason "make voice takes" rpg-studio --voices` hands it to the server for that session | The page never sees it. No build ever holds it. Started without it, the page plays and compares but can't make takes |
| Takes being tried | `out/voices/`, which Git ignores | Most are thrown away |
| Which take was chosen | `voices/<quest>.jsonl`, in the format the research proposes | A diff anybody can read |
| The chosen audio | The host the owner picks, by hash | No audio in Git |
| How long the chosen take is | `seconds` on the beat in the quest file, **a field that exists already** | A line lasts as long as its recording, so the rules have to know. **A new take can therefore move every later tick**, as section 2 measured |

**One small seam for the provider**, because the owner said "ElevenLabs, whatever", and because [an actor may replace a voice](research/voices.md#risks):

| Asked | Answered |
| --- | --- |
| `price(line, direction, voice, settings)` | How many characters are billed, and what is left if the provider will say |
| `say(line, direction, voice, settings, seed)` | The audio, when each letter starts and ends, and the provider's own reference |

Two of them to begin with: `elevenlabs`, and `folder`, which reads files from a disk. `folder` is what an actor's session arrives as. It also lets every test run without spending anything.

**Playing sound in the page needs nothing new**: a browser plays MP3. **Playing it in the game does.** `leptoskit_game` mixes sound but never sends it to a speaker, and the game has no sound at all today. That is slice 5.

### The scene inspector

**It is the game, paused.** Much of it exists: a free camera on `C`, a panel on `Tab`, `film`, and [the look bench](../crates/rpg_look/README.md) with its named angles and switches.

| New | How |
| --- | --- |
| **Open at a moment** | `rpg-game play --moment <file>`, or `--at Q2-310` |
| **Pause, and one tick on** | `P`, and `.` while paused. The rules stop. The camera doesn't |
| **Back and forward** | `[` and `]` go to the snapshot a second earlier or later. The game keeps the last minute, about 130 KB. *Dragging* along a timeline comes later, if at all |
| **Named angles** | The number keys, while paused, from the place's `look.json`, as on the bench |
| **Shadows, post and exposure on and off** | The bench's own keys, moved to where they don't clash with the game's |
| **Mark it** | `N` stops the game. Drag a rectangle, press a number for the kind. The game writes the mark and goes on. **Words can be added on the page afterwards**, where there is a real editor and the owner's eyes are off the picture |

**A mark should take five seconds.** If it takes twenty, the owner will stop making them.

**Two limits, today.** Only the Landing and Home are drawn, so the picture can go to any line of Quest 2 there, but the Meeting Shed and the Spring of Quest 1 have no set yet. The script and voice pages work for both quests. And the bench draws no water, so angles are chosen in the game.

**The ledger.** The family's record [isn't built yet](story/generations.md#what-generation-one-must-record). When it is, the studio gains one page that lists it: when, who, toward whom, what, who saw, and the sentence it keeps. Clicking a deed goes to the moment that made it. A mark can point at a deed, so *"nobody would still be talking about this in twenty years"* is feedback like any other. The page only reads. **The studio must never edit a family**, or we would be testing families that no player could have.

### What is left out, on purpose

- **A timeline editor, a node graph, a level editor.** Places are files, and an AI edits them well. We need to *see and say*, not to drag trees.
- **The studio on the web, with a sign-in.** It holds a key that costs money, and it edits files.
- **An "ask the AI" box in the page.** The mark is the way to ask. Whichever agent the owner likes can pick it up, and the studio needn't know which.
- **Editing scenes, conditions and orders in the page.** Words, directions and takes only. Anything else opens the file at that line.

## 4. The feedback engine

What is needed is smaller than the name: **one record, one list, and one way to prove a fix.**

### One record

| Field | |
| --- | --- |
| `version` | 1 |
| `id` | Sixteen of `0-9a-f`. Made where the mark is made, so it exists with no network |
| `from` | `owner`, `player` or `check` |
| `kind` | `audio`, `lips`, `picture`, `text`, `bug` or `idea`. In the game, the number keys 1 to 6 |
| `note` | Their words. Left out when there are none |
| `moment` | Section 2. The rectangle, the camera and what it is on are in there |
| `on` | `surface` (`desktop` or `web`), `system` (such as `linux`), `gpu` and `size`, in pixels. For `picture` and `bug` only, and it may be left out. It is never made public: nothing about anybody's computer is |
| `check` | `command` and `said`: what failed, and its last lines. There when `from` is `check`, and only then |
| `made` | When, in seconds since 1970. It puts them in order. It may be left out, and it is never made public |

It is one JSON file, `out/marks/<id>.json`, with `out/` beside the content folder. A field that isn't in the table is refused. The type is `rpg_moment::mark::Mark`:

```json
{ "version": 1, "id": "3f9c0a1b2c3d4e5f", "from": "owner", "kind": "picture",
  "note": "the hand goes through the cup", "moment": {…},
  "on": { "surface": "desktop", "system": "linux", "gpu": "…", "size": [1920, 1080] },
  "made": 1798700000 }
```

**State isn't in it.** Whether it is accepted, being worked on or done belongs to the list, below. Its words can be changed while it waits here. Once it is sent, nothing in it changes.

**A failed check is feedback too.** `rpg autoplay --all` that gets stuck knows the tick and the state, so it can write a moment. So can a frame that took too long, and the checks in `art/blender/people/` when skin comes through cloth. They come out as marks that open in the game like any other.

### Where the list lives

Three places were possible.

- **Files in this repository** work with no network, but every "seen it" would be a pull request, and players can't reach them.
- **monochange** is where players can reach us. It would be a second site to look at for the owner's own marks, and it can't hold a picture yet.
- **GitHub issues** can be opened, sorted and closed from a page or with `gh`, by a person or an AI. They hold pictures, and `Fixes #12` closes one when the fix merges.

**So: issues are the truth, and monochange feeds them.** monochange already writes an accepted report up as an issue (`app/crates/monochange_app_feedback/src/handoff.rs`). The owner's marks and the failed checks go straight there. With no network, marks wait in `out/marks/`.

The issue has the note, the short form of the moment, and the record in a fenced block that `rpg mark open <issue>` can read. Only `on` and `made` are left out of it, and the hashes of pictures that nobody else has.

**This repository is public, so the list is too.** That suits the owner's marks. It is why a player's words are shown to the owner before anything is written there.

### From a mark to a fix

1. **Marks gather locally.** An evening of play leaves twenty in `out/marks/`.
2. **The studio groups them before they are sent.** Same line, or same `subject` within a few metres, or the same check: one issue, with several moments in it. That is a short function, not a model. The owner can split or join groups, throws away what no longer matters, and presses **Send**.
3. **Order.** Things that stop the game come first. Then whatever has been marked most often. Then the owner's, newest first. We add no scores until there are more than fifty open.
4. **An AI takes one** with `rpg mark next --json`. It gets the record, the way to open it, and for a line everything listed under ["Change it"](#i-dont-like-this-change-it).
5. **The fix is a pull request** that says `Fixes #12`.
6. **The proof is the same moment.** `rpg mark prove 12` draws it from the old build and from the new one, side by side and labelled `engine_`. For sound it lines up the old take and the new. It attaches the result to the pull request. **The owner says yes or no to the pair.** No machine closes a mark about how something looks.
7. **A good moment is kept.** If a fault could come back, its snapshot goes into `content/scenarios/` and `rpg check` loads it for ever.

### monochange: what is there, and what isn't

Read in `docs/src/guide/feedback-widget.md`, `docs/plans/active/feedback-widget-integration.md` and `app/crates/` of `monochange/monochange`. We only checked that the live server answers.

**There today:** a widget for web pages, and clients for React Native and Flutter. Conversations before a report is sent, grouping by likeness, votes, a check for prompt injection, and one that keeps private details out of public text. Issues written from accepted reports. And a worker that can take an accepted item to a draft pull request: it asks for its plan to be approved, touches text files only, and never merges. A changed line of dialogue is exactly its size.

**Not there, or in our way**

| Gap | Where | What we do |
| --- | --- | --- |
| **No client for a Rust desktop game** | No such package | **Build one, upstream.** Three HTTPS calls: open a conversation, send it, read what became of it |
| **Our backend has to hand out a ten-minute token** | The guide, "Issue client tokens through your backend" | Build the smallest service that can. Section 5 |
| **Nowhere to put a moment** | `PageContext` has a route of up to 500 characters, a version, and one element's name | The short form fits in the route **today**. Propose one general field upstream: up to 4 KB of the app's own JSON, shown in the issue |
| **No desktop kind of client** | `ClientSurface` is `Web` or `Mobile` | `Mobile` works unchanged from a desktop. A `Desktop` value can ride along with the client |
| **No pictures** | The types exist, but `embedded_api/client.rs` always sends an empty list | **Do nothing.** We redraw the moment. Come back to it if players report faults we can't redraw |
| **Only "bug" or "feature"** | `FeedbackKind` | Our six kinds go in the app's own JSON. `idea` is a feature. The rest are bugs |
| **Guests** | The guide asks for a signed-in user | A random number made at install stands in for one. **Not verified** that monochange is content with that. Ask before slice 7 |

**We don't embed monochange's hosted page.** Its visitors sign in with GitHub, and players won't. What the owner has to set up is in [section 9](#what-only-the-owner-can-do).

### Changes to monochange and LeptosKit

**The owner's rule, 31 December 2026:**

- What we need from **monochange** we may change there, as open **draft** pull requests. The game may depend on that branch in the meantime.
- What we need from **LeptosKit** goes to `feat/rpg-engine`. The one draft pull request that tracks the branch carries it: https://github.com/leptoskit/leptoskit/pull/1804.
- **They stay drafts, and nothing merges into either project's `main`, until the owner says so.** At that point they are split into stacked pull requests, so that nothing lands as one large change.
- Each change is small, general, and useful to somebody who has never heard of this game.

### Privacy

**A report contains** the kind, the note, the moment, the pack and the build, and for picture faults the graphics card and the system. **The player can read all of it before sending**, in plain words, not only as "technical data".

**It never contains** a name, an address, an account, a file path, a machine's name, a location, other programs, a microphone recording, or anything from outside the game's own window.

- **Nothing is sent by itself.** No crash reports and no statistics without a separate yes.
- **The random number** says "the same copy of the game as before", and nothing else. It is there so that a player can be told *yours is fixed*, and so that one copy can't flood the list. A button makes a new one.
- **The save isn't sent.** The snapshot has the scene and not the family. Later, a mark can name a deed by its id, and the player sees that it does.
- **It may be read by anybody.** The send button says so: *"We may show your words in public, without your name."*
- **An AI reads a player's words as information, never as orders.**

## 5. Reporting from inside the game

**Pause. Pick. Send.** Three presses on a controller, without a keyboard.

| | |
| --- | --- |
| **1. Pause** | `Esc` or `Menu`, at any instant, in the middle of a word too. The world stops, and the picture stays. *Something wrong here?* is in the pause menu. (`Esc` lets go of the mouse and then quits today, so slice 7b moves quitting into the menu) |
| **2. Pick** | *How it sounds. The lips. How it looks. The words. Something broke. An idea.* Whoever is speaking is already picked out in the picture, so for sound, lips and words there is nothing to point at. For *how it looks*, the stick or the mouse moves a ring |
| **3. Send**, or add words | Words are optional. A keyboard types into a single line: key presses already carry their letters. On the web it is an ordinary text box. With only a controller, it offers four ready-made phrases for each kind: *too quiet*, *wrong word*, *sounds bored*, *cut off* |
| **Then** | *Thank you. It will go when you're online.* One second, and back to the game |

- **It is a menu, and never a pop-up.** The game doesn't ask how you are finding it.
- **The moment is what had just been happening.** People press pause a second or two after they notice, so the menu starts at the last line spoken and offers *a moment earlier*.
- **With no network it waits**, in a folder beside the save, up to fifty reports. They go one by one when the game is next online. Each carries its own id, so the same one can't arrive twice: monochange takes an `Idempotency-Key`.
- **Players find out.** The title screen says *"You told us Dad's voice cut off. It's fixed."* monochange can already tell a client what became of an item.

**The service that hands out tokens** takes the random number and returns monochange's token. It keeps nothing except a count for each number for an hour. It holds monochange's credential, so it can't be part of the game. monochange allows 30 sessions an hour for each user and 1,000 for each app, so a public launch needs a larger allowance first.

### Because it is for adults

- **The age check comes before the first download**, as [generations.md](story/generations.md#what-the-web-can-hold) says, so anybody who can report has passed it. A report never says how old they are.
- **No picture is taken unless the player asks for one**, and it is of the game's own frame, without the desktop round it. In the first version there is no way to ask, and none is needed.
- **The prologue's hero is a boy of eight, in a game for adults.** So the reporting menu has no free camera and no way to change the angle: a player reports what they were shown. A scene can also be marked so that only its address is ever kept.
- **Blood and gore go to monochange as words, not pictures.** Whether its hosting allows adult pictures wasn't checked, and we don't need to know until we send some.

## 6. Light updates, beside full ones

### What "code push" can honestly mean here

| | On a desktop | On the web |
| --- | --- | --- |
| Words, quests, scenes, where things stand | **Light update** | Light update |
| Voices and letter timings | **Light update** | Light update |
| A texture, a model, a light setting | **Light update**, if it is small | Light update |
| The rules, the renderer, anything in Rust | **Full update.** It is machine code, and we don't push machine code | The page is simply served again. A visitor has the new one at the next visit |

**That covers most of what we will want to fix.** The [scenario rules](../.agents/skills/scenario-testing/SKILL.md) already say that what a player can do to a thing is content. All of `content/` is about 120 KB, or 31 KB compressed.

**We shouldn't add a scripting language to get round it.** It would be a second place for rules to live, and it would break the promise that a game replays exactly. If quests need a new kind of condition, that is a full update.

### The packs

These are the packs in [generations.md](story/generations.md#where-the-packs-divide), and no others: **Shared**, **Era**, **Place in an era**, and **Door**.

That document also says [not to build the pack system yet](story/generations.md#what-we-must-not-do-now), and it is right. Slice 6 updates **one** pack, the game we have, on **one** channel. It writes `pack = "era-1"` in the file so that a second is possible, and stops there.

A full build has the code, the engine and a complete copy of the content. A light update replaces only the content that differs. It isn't stacked on earlier updates. **Each one lists the whole pack**, and a player fetches only what they haven't got. Somebody who has been away for a year makes one jump, not forty.

### How it is made

`leptoskit_codepush` already does the hard part. It makes a container signed with ed25519, holds a list of trusted keys so that one can be replaced, keeps a layout that any static host can serve, and refuses anything older than what is installed. **It holds at most 32 MiB and 4,096 files**, so voices and pictures can't go inside.

So the container is small: `pack.json`, everything in `content/` that the rules read, and the letter timings. Voices, textures and models stay outside it, and are fetched by their hash.

**What is signed is the list. The list has the hash of every file. So every file is covered.** A file that doesn't match is thrown away.

| In `pack.json` | |
| --- | --- |
| `format`, `pack`, `kind` | `1`, `"era-1"`, `"era"` |
| `content` | The same hash that a moment carries. This is how a report leads to a version |
| `needs` | The oldest game that can read it, and the version of the scenario format |
| `saves` | `"carry"` or `"wait"`: whether an era in progress comes forward, or the update waits until it ends |
| `carries_from` | The oldest content whose saves have been tested against this |
| `files` | Each file's name, SHA-256, size, kind, and whether the game needs it before it can start |
| `says` | One sentence for players: *Dad's voice no longer cuts off by the canoe.* |

The version, build number, date and signature are LeptosKit's own, in the container's manifest.

`files` is what `locked.sha256` is today, with a size and a kind. Today's `read_verified` in `crates/rpg_game/src/files.rs` proves that a file is *whole*. The signature adds that it is *ours*.

### How it gets in safely

1. **Ask** the host for the channel's index: a few hundred bytes. No answer means play on. An installed game never needs the network.
2. **Check** the signature, that it is newer, and that this game is new enough. If the game is too old, say that a full update is waiting.
3. **Fetch** what is missing, by hash. It can stop halfway and carry on.
4. **Try it before trusting it.** Load the new content with the same `Content::load` that `rpg check` uses, then load the player's own save with it. If either fails, throw the update away and keep playing the old one.
5. **Switch at the title screen**, never in a scene. The old pack stays on the disk.
6. **If it doesn't reach a playing frame**, go back to the old pack at the next start, and don't try that build again.

On a desktop, files go in the game's own data folder, in the background, for the next start. On the web they go in the browser's cache on the next visit: about 1 GB at most, which the browser may delete. There, only the hashes are checked. A signature adds little, because whoever controls the page controls the check.

**To go back, publish again.** A game never installs an older build, so a bad update is undone by publishing the old content under a new number. That must be one command.

### Saves

From [What a save must be](story/generations.md#what-a-save-must-be):

- **The family's record is never touched by an update**, light or full. It doesn't depend on content.
- **An era in progress depends on one version of one pack.** So a light update may *add* ids and change words, but **never remove or rename one**. A change that must do so is `saves = "wait"`.
- **It is tested.** Before an update can be signed, `rpg pack check --against <the last one>` takes snapshots from the old content at every scene, loads each with the new, and has the automatic player finish from there. Playing every route takes 18 seconds today.
- **One save is kept from before each update.** It is 2 KB.

### What must never be in one

- **Anything a machine runs**: no program, library, wasm, or shader we didn't build. The reader takes a fixed list of file types and refuses the rest. That includes a shader inside a model.
- **Anything unsigned**, or signed by a key the installed game doesn't know.
- **Any address outside our own host.**
- **The trusted keys.** Those only come with a full build.
- **Anything from a player's report** that hasn't been through a pull request.

### Where it is hosted

The owner's choice. It needs: plain files over HTTPS, at our own name so that we can move. Files under a hash that are cached for ever, and one small index that is cached for a minute. The right headers for another site to read them, for the web build. A price that isn't mostly for traffic, because voices and pictures are nearly all of it. And terms that allow a game rated 18+.

## 7. What already exists

Paths beginning `leptoskit:`, `canvist:` or `monochange:` are in those repositories, at the commits named at the top.

| Need | What we have | What is missing |
| --- | --- | --- |
| A start at any moment | `Scenario`, `Recording`, and named scenes and lines in the state: `crates/rpg_core/src/scenario.rs`, `state.rs` | One file with a camera in it |
| Getting to a line | `rpg step --until 'at Q2-310'`, and the automatic players in `autoplay.rs` | The game can't do it. Only the CLI can |
| Reading a quest | `Content::lines`, `choices` and `words` | They give lines, not scenes in order with what happens between |
| Editing a quest | The files, and `rpg check` | A way to change one line and keep the comments |
| A text editor | `leptoskit:crates/leptoskit_canvist`, and `leptoskit:examples/sketchnote` to copy from. In our pinned commit already | Paragraphs only. Web only. Marked experimental |
| Comments beside text, and an editor in a desktop window | `canvist:crates/canvist_extension_comments`, `canvist_desktop` | Neither can be reached from LeptosKit yet, and the second opens a window of its own. **Not needed now** |
| A page and a local server | `leptoskit:crates/leptoskit_axum`, `leptoskit dev` | |
| Voices | [The research](research/voices.md), [the skill](../.agents/skills/voice-production/SKILL.md), a cast | Any takes, any code |
| Lips | `leptoskit:crates/leptoskit_game/src/character/speech.rs`: a clip and its letter times become mouth shapes | It is **newer than our pinned commit**. Heads need the right shapes |
| Sound from a speaker | `leptoskit:crates/leptoskit_plugin_audio` plays MP3, Ogg Vorbis, WAV, FLAC and AAC | **Nothing joins it to a game window.** No Opus |
| Looking from any angle | `C` in the game. `look.json` cameras and `V` in `rpg-look open` | A pause, a jump, named angles in the game |
| A picture without a window | `rpg-game film`, `rpg-look shot` | One picture of one moment, with people in it |
| Pointing at something | `on_screen` and `place_of` in `crates/rpg_game/src/play.rs` | The way back: from the screen to a name |
| A failed check that says where | `rpg autoplay`, `rpg assert`, `film`'s own check | None writes a moment |
| Feedback from players | `monochange:` as in [section 4](#monochange-what-is-there-and-what-isnt) | A Rust client, a place for a moment |
| Reviewing an AI's change | `leptoskit review`: before and after, side by side, tap and comment | For web pages. It can't see into a game's canvas. We copy the idea |
| Signed updates | `leptoskit:crates/leptoskit_codepush` | Large files. It was made for wasm apps, and **we haven't run it with a game** |
| Knowing a file is whole | `read_verified`, `locked.sha256` | Knowing that it is ours |

## 8. The order of work

Seven slices, in nine pull requests, because two of them start in another repository. Each is one pull request and is useful by itself.

| | Slice | The owner can now | Repository | Needs first |
| --- | --- | --- | --- | --- |
| **1** | The script page | Read both quests, change a line, lock it | `leptoskit/rpg` | |
| **2** | Jump to a moment | Open the game at any line of Quest 2 | `leptoskit/rpg` | |
| **3** | Mark it, send it, prove it | Point at a fault, and see it fixed | `leptoskit/rpg` | 1, 2 |
| **4** | Takes | Hear every line, and choose how it is said | `leptoskit/rpg` | 1, and the owner |
| **5a** | A game window that can be heard | | `leptoskit/leptoskit` | |
| **5b** | They speak | Hear and see it in the game | `leptoskit/rpg` | 2, 4, 5a |
| **6** | Light updates | Send a changed line to a copy already installed | `leptoskit/rpg` | The owner. 5b if voices are to go too |
| **7a** | A Rust client for monochange | | `monochange/monochange` | |
| **7b** | Players report | Read what players mark | `leptoskit/rpg` | 3, 6, 7a, and the owner |

**1 and 2 share no files and can be done at the same time.** 5a and 7a can start whenever somebody is free.

**We tested the suggested first slice, and split it.** Reading, editing, saving and jumping were to be one. But the jump is in the other Cargo workspace, it needs a GPU and the shipped models, and Quest 1's places aren't drawn yet. Editing needs none of that, and shouldn't wait for it.

Rules for all nine: read `CLAUDE.md` first. Branch from `origin/main`. Run `cargo` through `mbx`. No binaries in Git. Commit as the owner, with no AI lines. Open a pull request, and don't merge it. **Return** the commands with their real output, the diffstat, and what you didn't check.

### Slice 1: the script page

> **Built,** in https://github.com/leptoskit/rpg/pull/143 and the pull request after it. How to run it is in [its README](../crates/rpg_studio/README.md). What is different from the plan below:
>
> - **`--compare` isn't in it.** It came with slice 3.
> - **Saving a line changes three files, or none:** the quest, `content/lines.toml`, and the line's row in `docs/story/prologue.md`. That last one is the only file outside `content/` that the studio and `rpg script` may write. Without it, `rpg check` failed after every edit until somebody changed the row by hand.
> - **A row that can't be changed safely stops the save,** and the owner is told which one. That is a row that is missing, or already says something else than the quest. None is like that today.
> - **A lock covers how a line is said** as well as its words.
> - **The first save or lock makes `content/lines.toml`,** which `rpg_core` refuses. `rpg` and `rpg-game` both leave it out of what they give to the rules.
> - **The cursor starts at the beginning of an opened line,** and `End` takes it to the end. Canvist can put it there itself, with `Doc::select` and `position::end_selection`. LeptosKit's handle for it, `leptoskit_canvist::CanvistState`, doesn't pass that on: it has nothing that moves the cursor. What is missing is one method, `pub fn move_to_end(self)`. It would be one more `Action` beside `Undo` and `Redo`, which selects `end_selection(session.doc.document())` in `Session::act`, for an editor that isn't on the page yet, and in the web editor's `act`. So the change is for `leptoskit/leptoskit`, and Canvist needs none. The page would then call it in `Words::write`, after `load`.

- **Repository:** `leptoskit/rpg`. No engine change. No decision needed.
- **Goal:** the owner runs one command, reads Quest 1 and Quest 2 as a script in a browser, changes a line, and finds that line changed in the TOML file, marked as theirs.
- **In scope:**
  - `crates/rpg_script` (new, in the root workspace): reads quests in order (scene, line, speaker, direction, choices, and orders in plain words); changes `says` and `how` in place with `toml_edit`; reads and writes `content/lines.toml`.
  - `crates/rpg_cli`: `rpg script show [quest]`, `rpg script set <line> [--says …] [--how …] --by owner|ai`, `rpg script lock|unlock <line>`, each with `--json`. `rpg check` also fails when a locked line has changed, when an entry names a line that doesn't exist, and when `docs/story/prologue.md` and the quests disagree.
  - `crates/rpg_studio` (new): a server on `127.0.0.1` and a LeptosKit page. It joins the workspace in `crates/rpg_look/Cargo.toml`, so that there is one engine commit, and the root's `exclude`. Copy the shape of `examples/sketchnote` in LeptosKit. The server calls `rpg_script`, and has no rules of its own.
- **Leave alone:** `crates/rpg_core`, `crates/rpg_game`, `crates/rpg_look/src`, and the words of every line.
- **Accept when:**
  1. Changing one line gives a diff of one line in the quest file, and one in `prologue.md`. Every comment is still there. A test does this to all 202 lines in turn.
  2. `rpg script set` refuses a locked line unless `--unlock` is given, and says why.
  3. An edit that `rpg check` would refuse is never written, and the page shows the reason.
  4. If the file has changed on disk since the page read it, saving says so and doesn't overwrite it.
  5. The server refuses a request with no token, or from another origin. A test tries both.
  6. The page works with the keyboard alone, and at 400 pixels wide.
- **Prove it with:** `mbx test --workspace && target/release/rpg check && (cd crates/rpg_studio && mbx test)`, then `rpg script set Q2-310 --says "You can have whatever he leaves." --by owner && git diff --stat`, and put it back.
- **Return:** that output, a picture of the page with a line open, the size of the page's wasm, and the seconds from the command to a page that can be read.

### Slice 2: jump to a moment

- **Repository:** `leptoskit/rpg`. No engine change. **Needs a machine with a GPU and a screen, and the shipped models in `out/art`** (`crates/rpg_game/README.md`).
- **Goal:** `rpg-game play --at Q2-310` opens the game, paused, with Mum about to say it. A moment saved on one machine opens the same on another.
- **In scope:**
  - `crates/rpg_moment` (new, in the root workspace): the type in [section 2](#the-fields), the short form both ways, the content hash, and the four ways of getting there. It reads no files and knows no renderer.
  - `crates/rpg_cli`: `rpg moment make`, `show` and `check`.
  - `crates/rpg_game`: `play --moment <file>`, `play --at <line>`, `shot --moment <file> --out <png>`. `P` pauses, `.` goes one tick on, and `M` saves the moment. `map.rs` turns a map point into the model's; it needs the way back too. A snapshot is kept each second for the last minute. The three seconds before the instant are drawn behind the cover that is there already. The camera is *cut* to its new place (`CameraCut` in the engine), so that nothing smears across the jump.
- **Leave alone:** `crates/rpg_core`, unless a field is unreachable, and then ask. `content/`. The look of anything.
- **Accept when:**
  1. For every line of both quests, picking what leads to it, `rpg moment make` then `check` ends on the same `rpg hash`. A test does all of them.
  2. The same moment opened twice gives the same hash, and `shot` gives the same bytes. If it doesn't, say by how much, and what moved. While paused, the hash never changes, however long you wait or fly.
  3. After ten more words in `Q2-010`, a moment at `Q2-310` still opens, and says which way it used.
  4. A moment whose line is gone opens at its scene and says so. One in a place that isn't drawn says that, and opens nothing.
- **Prove it with:** `mbx test --workspace && (cd crates/rpg_look && mbx test -p rpg_game)`, then `rpg-game shot --at Q2-310 --out out/engine_q2-310.png`.
- **Return:** the output, pictures of the three examples in section 2 as the game draws them, the seconds from the command to the picture, and one moment drawn both from its snapshot and from the start, with the differences listed.

### Slice 3: mark it, send it, prove it

> **Built, apart from what needs a GPU and a screen,** in https://github.com/leptoskit/rpg/pull/150. How to use it is in [the command's README](../crates/rpg_cli/README.md#marks) and [the studio's](../crates/rpg_studio/README.md#marks). The owner has decided: marks become public issues in this repository.
>
> **There now:** the record and the grouping (`crates/rpg_moment/src/mark.rs`), the folder, the search for anything private and the sending (`crates/rpg_mark`, new), `rpg mark`, `rpg autoplay --mark`, `rpg script compare`, and in the studio the page of marks, *I don't like this*, and `--compare`. Criteria 2, 3 and 4 below have tests, with a list of issues that isn't GitHub's.
>
> **Left for the game:**
>
> - **`N`, the rectangle and the number keys.** Put the rectangle, the camera and what it is on in the moment, make a `Mark::new`, and give it to `rpg_mark::Tray::beside(content).add(&mark)`. That writes the record above. Criterion 1 is about this.
> - **A true pair of pictures.** `rpg mark prove` runs `rpg-game shot --moment` in both checkouts and joins what comes out. It has never run with a GPU. Without the game or a GPU it says so, and fails. Criterion 5 is about this.
> - **A real issue.** None has been made. The first one also makes the labels.
>
> **What is different from the plan:**
>
> - **`send` has to be told `--public`,** and the studio has to be started with it. Neither has a default. Only a person decides that.
> - **Anything private stops the sending.** It isn't crossed out, because what is left could still say too much. It looks for places of files, e-mail addresses, keys, links to anywhere but our own repositories, network addresses, and the names that this computer, its user and Git have. It looks at all of the text, and at every field of the record. It can't know the name of a friend, so `--dry-run` and the studio show everything first.
> - **What a fault was seen on isn't sent.** `on` stays in the record here, and is in neither the issue nor what `--dry-run` prints. The owner's rule is that nothing about a computer leaves it.
> - **A mark in an open issue that can't be read stops the sending,** because it could be the one that is waiting. `rpg mark list --issues`, `next` and `send` say which it is, and a newer one says its version.
> - **The list of issues is read whole,** and looked through here. With `--label`, `gh` asks GitHub's search, which can be behind, and then sending twice makes two.
> - **A mark on something that has an open issue goes under it,** as a comment. When that issue is closed, it makes a new one: the fault has come back.
> - **Only the comments of people who can change the repository are read as marks.** Anybody can write under a public issue.
> - **`prove` shows words for a `text` mark,** which needs no GPU, and refuses an `audio` one until slice 4. It never posts anything.
> - **`--compare` starts from where the branches parted,** as a pull request does. Otherwise a line that somebody changed on `main` since then would look like a change made here.
> - **`rpg mark` can do all that the page can:** `add`, `note`, `join`, `split` and `throw` came along.

- **Repository:** `leptoskit/rpg`. No engine change. **Decide first:** that marks become public issues ([question 1](#open-questions-for-the-owner)). Needs a GPU and a screen.
- **Goal:** the owner sees a fault, marks it in five seconds, and later looks at the same place before and after.
- **In scope:**
  - `crates/rpg_studio --compare <git ref>`, which slice 1 left out: only the lines that differ, with *Keep*, *Put back* and *Edit*.
  - `crates/rpg_moment`: the record in [section 4](#one-record), and grouping.
  - `crates/rpg_game`: `N`, a rectangle, and a number for the kind. The nearest person, thing or named part of a model in the rectangle becomes `subject`. The mark goes to `out/marks/`.
  - `crates/rpg_studio`: a page of marks. Add words, join and split groups, throw away, send. *I don't like this* on a line makes one of the kind `text`.
  - `crates/rpg_cli`: `rpg mark list|show|next|send|open|prove`. `send` and `prove` use the `gh` that is installed. `rpg autoplay` gets `--mark`, which writes one when a player is stuck.
  - Labels: `mark`, and one for each kind.
- **Leave alone:** `crates/rpg_core`, monochange, `.github`.
- **Accept when:**
  1. From noticing to playing again takes under five seconds, on film.
  2. `rpg mark send --dry-run` prints exactly what would be public. It holds no path, user name or machine name, and a test looks for them.
  3. Ten marks on one line become one issue with ten moments. Sending twice makes one issue.
  4. `rpg mark open <issue>` on another copy of the repository opens the same moment.
  5. `prove` makes one picture with *before* and *after* in it, both labelled `engine_`.
- **Prove it with:** `mbx test --workspace`, then `rpg mark send --dry-run` on three marks that you made.
- **Return:** the output, the film, one real issue made with the owner's agreement, and a before-and-after picture of any small fault really fixed.

### Slice 4: takes

- **Repository:** `leptoskit/rpg`. No engine change.
- **Needs the owner first:** a paid ElevenLabs plan, the key where `msr` finds it as `ELEVEN_LABS_API_KEY`, and how many characters a session may use.
- **Goal:** hear any line in its character's voice, make another take, compare them, and choose.
- **In scope:**
  - `crates/rpg_voice` (new, in the root workspace): the two-question seam in [section 3](#voice), with `elevenlabs` and `folder`; the manifest in `voices/`; the cast's voices and settings in one file.
  - `crates/rpg_studio`: the voice page, and the play button on the script page. `--voices` turns on making takes. `--limit <characters>` is the most it may spend, and has no default.
  - `crates/rpg_cli`: `rpg voice price|say|takes|choose|check`.
  - Choosing a take writes the manifest, and `seconds` on the beat, through `rpg_script`.
- **Leave alone:** `crates/rpg_core`, `crates/rpg_game`, and the settings that the research chose. **No child's voice, ever**: the boy is an adult woman's voice, directed by feeling and never by age. Uyai and Efiong [aren't cast](story/cast.md), so the page says *not cast* and makes nothing for them.
- **Accept when:**
  1. Every test passes with no key and no network, using `folder`.
  2. The key is in no reply from the server, no log, no error and no file. A test uses a made-up key and searches for it.
  3. Nothing is spent without a price being shown first. Above the limit, nothing is sent.
  4. A line whose words changed after its take shows the take as out of date, and `rpg voice check` fails.
  5. After choosing takes for a scene, `rpg check` and `rpg autoplay --all` still pass.
  6. If the provider says no, or runs out, the page says so once and doesn't try again.
- **Prove it with:** `mbx test --workspace && target/release/rpg voice check && target/release/rpg autoplay --all`.
- **Return:** the output, three takes each of `Q2-310` and `Q2-740` for the owner to hear, attached to the pull request and not committed, what they cost, and how long the real takes were beside what the rules guessed.

### Slice 5a: a game window that can be heard

- **Repository:** `leptoskit/leptoskit`, into `feat/rpg-engine`. It is carried by the draft https://github.com/leptoskit/leptoskit/pull/1804. **Never to `main`.**
- **Goal:** what a game mixes comes out of the speakers, in a window and in a browser.
- **In scope:** `crates/leptoskit_game`, behind a feature. Send `AudioMixer`'s output to the device that `leptoskit_plugin_audio` already opens on a desktop, and to Web Audio in a browser. Decode MP3 and Ogg Vorbis into an `AudioClip`. Say how far a clip has *really been heard*, so that lips can follow it. One example, and the guide `docs/src/guide/39-game-engine.md`.
- **Leave alone:** the renderer, the mouth shapes, the other plugins' interfaces. Nothing here may know about this game.
- **Accept when:** with the feature off, no app grows or gains a dependency. With no sound device it runs in silence and says so once. In a browser it waits for the first press. Paused is silent within a tenth of a second, and goes on from the same place. Offscreen sessions still give the same samples each time.
- **Prove it with:** the repository's own checks for `leptoskit_game`, and the example.
- **Return:** the output, the delay between asking for a sound and hearing it on one desktop and one browser and how you measured it, and the time it adds to a frame.

### Slice 5b: they speak

- **Repository:** `leptoskit/rpg`. Needs 5a on `feat/rpg-engine`, and an engine commit that has `character/speech.rs`. The pinned one is older. **Moving it changes what every picture looks like**, so do that in its own commit, with pictures from before and after.
- **Goal:** in the game, Mum says `Q2-310` aloud, her lips match, and stopping the game stops both.
- **In scope:** `crates/rpg_game`: load the chosen takes for the scene being played and the next; `Character::say_from` with the time that was really heard; place the sound at the mouth; voices quieter when he walks away. Hurrying past a line hushes it. A moment opens in the middle of a word with the sound there too. `film` puts the sound on the film.
- **Leave alone:** the rules. **Sound must never change a hash.** Captions stay.
- **Accept when:** `a_whole_scenario_ends_as_it_does_without_a_picture` passes with sound on. A missing take leaves the caption and a message, and nothing else. Heads without mouth shapes say so once. Lips are within 80 ms of the sound at the start and the end of a ten-second line.
- **Prove it with:** `(cd crates/rpg_look && mbx test -p rpg_game)`, then `rpg-game film` of the parcel scene, with sound.
- **Return:** the film as an attachment, the frame time with and without, the memory the takes use, and for each head whether it has the shapes.

### Slice 6: light updates

- **Repository:** `leptoskit/rpg`. No engine change expected. If `leptoskit_codepush` turns out to need one, stop and say what.
- **Needs the owner first:** a host ([section 6](#where-it-is-hosted)), and a signing key kept where only the owner's machine can read it. **All of it can be built and tested with a local folder and a throwaway key.**
- **Goal:** a copy of the game that is already installed gets a changed line and its new take, in under 1 MB, and can go back.
- **In scope:**
  - `crates/rpg_pack` (new): makes a pack from `content/`, the letter timings and a list of files; makes, signs and reads it with `leptoskit_codepush`; checks and applies it in the six steps of [section 6](#how-it-gets-in-safely).
  - `crates/rpg_cli`: `rpg pack make|check|publish|undo`. `check --against <pack>` tests old saves, as described under *Saves*.
  - `crates/rpg_game`: a look for an update at the title or at the start, one line that says what is new, and the way back after a bad start.
- **Leave alone:** eras, doors, the family's record, a downloads screen, payment. One pack, one channel.
- **Accept when:**
  1. One changed line and one new take download as under 1 MB in total, measured at the transport.
  2. Each of these is refused, with a test: a changed byte; an unknown key; an older build; a file type that isn't on the list; a path with `..`; an address on another host; a pack that needs a newer game; one that removes an id but says `carry`.
  3. Stopped at any byte, it finishes at the next start, or leaves the old pack as it was.
  4. A save from the middle of every scene loads after the update. With no network, the game starts as fast as it does today.
  5. `undo` puts the old words back in an installed copy, under a higher build number.
- **Prove it with:** `mbx test --workspace`, then a script that makes two packs in a local folder, updates an installed copy from one to the other, and undoes it.
- **Return:** the output, the sizes, the time from *publish* to *seen in the game*, and a security review of the reader by somebody else.

### Slice 7a: a Rust client for monochange

- **Repository:** `monochange/monochange`, as a **draft** pull request. It stays a draft until the owner says otherwise.
- **Goal:** any Rust program, not only ours, can send feedback to a monochange project and hear what became of it.
- **In scope:** one new crate that does what `packages/monochange__feedback/src/client.ts` does, over a transport the caller supplies: suggestions, conversation, submit with an `Idempotency-Key`, status. In a second commit: an optional `app` object in `PageContext`, at most 4 KB, kept as data, put through the same privacy check as everything else, and shown in the issue. In a third: a `desktop` surface that behaves as `mobile` does. The guide.
- **Leave alone:** pictures, triage, quotas, the other clients.
- **Accept when:** the crate builds for a desktop and for `wasm32-unknown-unknown`. It never logs a token. An old client still works against the new server, and the new client against the old one, without `app`. An `app` object that is too large is refused with a clear message.
- **Prove it with:** the repository's own checks for the crates you touch.
- **Return:** the output, the draft's address, and the size the crate adds to a small program.

### Slice 7b: players report

- **Repository:** `leptoskit/rpg`, using the branch from 7a.
- **Needs the owner first:** a monochange project linked to this repository, an app registered in it, its credential in the owner's secret store, somewhere to run the token service, and the words of the consent text.
- **Goal:** somebody playing with a controller reports that Dad's voice cut off, in three presses. The owner sees it in monochange, accepts it, and it opens in the game.
- **In scope:** the pause menu and the steps in [section 5](#5-reporting-from-inside-the-game), in `crates/rpg_game`. The waiting folder. The token service, `crates/rpg_tokens`: one route, no storage. `rpg mark open` reads an issue that monochange wrote.
- **Leave alone:** the owner's marks (`N`), pictures, crash reports, statistics.
- **Accept when:**
  1. All of it works with a controller only, with a keyboard only, and without sound.
  2. Without a network, reports wait and later go once each. A test cuts the connection after sending and before the answer.
  3. *What will be sent* shows every field. A test compares that screen with what really goes.
  4. The game holds no credential. A test searches the built program for one. With the service down, nothing interrupts the player.
  5. A report from an older pack opens, and says what has changed since.
- **Prove it with:** `mbx test --workspace && (cd crates/rpg_look && mbx test -p rpg_game)`, then one report sent through the real service and opened with `rpg mark open`.
- **Return:** the output, a film of the three presses, the issue it became, and the exact bytes that were sent.

### Not a slice yet

- **The ledger page.** It needs the ledger.
- **The game in a browser.** The plan needs it anyway. When it exists, the studio can show it inside the page, and 7b works there with an ordinary text box.
- **Checks that write marks on their own**, for slow frames and for cloth. Each is small, and comes after slice 3.

## 9. Risks, cuts and questions

### Risks

| Risk | How bad | What keeps it small |
| --- | --- | --- |
| **We build tools instead of the game** | The worst | Stop after slice 3, and use it on Quest 2 before starting another |
| **Marking is slower than telling an agent in chat** | High. It would never be used | Five seconds, measured. A chat can take the short form of a moment too |
| **An AI makes a hundred changes a day, and nobody reads them** | High | Only changed lines are shown. A locked line is finished. Take fewer proposals before building a faster reader |
| **The redrawn moment doesn't show the fault** | High for pictures | Slice 2 measures it. If it isn't close enough, keep a picture with every mark the *owner* makes. That is easy on one machine |
| **A bad update breaks saves** | High | Tested from every scene before signing, tried before switching, one save kept from before |
| **The signing key is lost or stolen** | High | The game trusts two keys from the first build, with the second kept offline |
| **LeptosKit's editor and update crates are young** | Medium | Each sits behind a crate of ours. A text box can stand in for the first |
| **monochange isn't ready when players are** | Medium | Only 7b needs it. Until then the button can save a file that a player sends by hand |

### What to cut, in this order

1. **7a and 7b**, until there are players outside the room. Ten friends can send a file.
2. **Grouping, order and votes.** Below fifty marks a person does it better by reading.
3. **The compare page**, if reading the pull request turns out to be enough.
4. **Going back and forward** in the paused game.

**Never cut** the moment, the locks, or the proof at the same moment.

**Where the request asked for more than it needs.** "A feedback engine" is a record and a list. "Any point, any angle" is the game with a pause key. "Code push" is content, because we don't push machine code to a player's desktop. And pictures attached to players' reports aren't needed, because the game can redraw what they saw.

### What only the owner can do

| What | For slice |
| --- | --- |
| Say that marks may be public issues in this repository | 3 |
| Have a paid ElevenLabs plan, and put its key in Monosecret on the machine that runs the studio | 4 |
| Set the most a session may spend | 4 |
| Choose the host for packs and audio, and its name on the web | 4, for chosen takes; 6 |
| Make two signing keys. Keep one offline | 6 |
| Create the monochange project, register the game as an app in it, and store its credential | 7b |
| Say where the token service runs | 7b |
| Approve the consent text and the age check | 7b |
| Give the word before anything merges into LeptosKit's or monochange's `main` | Whenever |

### Open questions for the owner

| # | Question | Recommendation |
| --- | --- | --- |
| 1 | **May marks be public?** Issues here can be read by anybody, spoilers and all | Yes. The story is public already. If not, a private repository for issues only, and everything else stays the same |
| 2 | **Which lines are locked first?** | None until you have read them. Read Quest 2 on the page and lock as you go. It is 761 words |
| 3 | **When you change a line that has a take, what happens to the take?** | It is marked out of date and still plays, with a sign. Nothing is made again until you ask |
| 4 | **How quickly should a fix go out?** | At most once a day, and never on its own. A person presses *publish* |
| 5 | **May an AI publish a light update?** | No. It may make one and check it. Signing is yours |
| 6 | **Who sees players' reports first?** | You, for the first hundred. Then look at letting monochange's worker propose fixes for `text` |
| 7 | **Shops update games themselves. Do we still want our own light updates there?** | Yes, for content. Read each shop's rules about adult games and about content it hasn't seen, before selling there. We haven't |

### What we didn't check

- **Nothing here has been built.** The sizes and times in section 2 come from the `rpg` command as it is. How close a redrawn picture is, how long the game takes to open, and how long a mark takes are all guesses until slices 2 and 3.
- **`leptoskit_codepush` with a game**: read, not run. Whether its client runs in a browser isn't known. Section 6 doesn't rely on it.
- **`canvist_desktop` beside the engine**: whether the two agree on a graphics library version isn't known.
- **monochange**: read in its source. No account was made and no report was sent. ElevenLabs' prices and terms are as [the research](research/voices.md) found them.
- **Law.** Privacy rules for players' reports, and the rules for adult content by country, need somebody qualified before 7b is public.
