# The brief

This is the owner's vision, written down so every contributor works from the same page. Where something is an interpretation or still open, it says so.

## The story

**One family, many generations.** The game starts with one boy in 1612 and follows his line into the modern age. The choices he makes shape his children, their children, and how Africa develops. **The point of the whole game is to show how the choices you make affect the lives of your progeny.** Once he is home and grown, he drinks from a special spring and sees his family tree open up. A child raised by someone absent or unhappy can't become all they might have been. There are chances to go back, inhabit an ancestor, and do better. [generations.md](story/generations.md) is the design.

**Generation one is the present scope.** Everything below is the first character's life, and it is all we are building now.

**Prologue: the village.** The hero is about eight when we meet him, in a village on the Nigerian coast. He plays with his friends and runs small errands: collect a herb for the village elder, go and speak to your mum, go and speak to your dad. These missions teach the controls and make the player love the place.

**The danger.** The village is not safe. Early on he meets a wild animal he cannot fight, and has to run. When he comes back as a grown man he meets that danger again, and the player feels how far he has come. His strength then comes from joining both his educations, the village's and Lisbon's, and not from Europe alone.

**The unseen world.** Traditional medicine, healers and diviners, the old religions, and the stories the elders tell are a pillar of the game. We use the real names for these roles. "Witch doctor" was the outsiders' word.

**The ship.** Exploring, he stumbles on a beach where the first European ship to reach this shore has anchored. The voyage is exploratory. He is fascinated, sneaks aboard, and the ship leaves with him. The crew argue over what to do with him and he is punished, but one of them takes him under their wing.

**Lisbon.** He grows up learning the European way of life: mathematics, science, letters, trade. Missions run all across the city.

**The return: the real game.** He finds a way back to Africa. His own village rejects him at first. He founds a village, helps his people modernise, builds resources, and trades with Europeans when they come. This part is a strategy game and an RPG at once. The goal is to establish a superpower in Africa.

**The premise.** What if someone with a strategic mind had been there at first contact and helped Africa speed up its own development, the way Japan later did?

**Travel.** Once the real game begins, the player moves between Africa and Europe freely, and to other countries over time. He may marry one person or several, in Africa and in Portugal.

**The fighting.** The world is open and dangerous. In Africa he learns the bow and the spear. In Lisbon he learns guns and cannons. Everywhere he can punch, roll and dodge. He also learns to build mechanical things that do work for him, and that skill carries into the strategy game. Over the generations, fighting grows from wild animals to warfare. The player commands armies, plans how to win, and fights in the same battle, in Europe's big wars as well as at home.

## What it must be

- **For adults, 18+.** Fights are violent, with visible blood and gore, and must be visually compelling. The game is made, rated and marketed for adults, and a public build says so before it starts.
- **Open world.** The references for feel are *Red Dead Redemption* for what you can do and how people respond to you, and *The Witcher* for fighting. Nothing is copied from either.
- **Photoreal.** Graphics come first. The game should look as real as we can make it: a modern game, in full HDR, that feels filmed. The bar for fidelity is *Grand Theft Auto VI*. It is a bar to measure against, never assets, names, places or designs to copy.
- **Full of things to do.** The world has many points of interaction. Things can be picked up, moved, opened, climbed, broken and used, and the world shows it: footprints, bent grass, wet clothes, ripples, dust.
- **Solid.** Things have weight. A chair can be knocked over, and destroyed with the right weapon: a stick, a spear. Buildings can be damaged. All of it can be repaired, by the player and by others. [physical-world.md](physical-world.md) is the plan.
- **Fast.** Great looks that miss the frame budget do not count.
- **Voiced.** Full voice acting with ElevenLabs. The game is in English. Lisbon's people have authentic Portuguese accents and the village has authentic West African ones.
- **Playable everywhere.** Web and desktop first, Xbox controllers, and mobile web.
- **Several RPGs in one.** It is a large game. Generation one comes first, and each later era downloads as its own pack. Updates never break a family's save.
- **Alive.** Later, each character can be given autonomy through an AI agent (DeepSeek), talk off the cuff, and help invent missions. Not now, but nothing we build may rule it out.
- **Debuggable.** Step in at any point in the game, watch characters interact, and set up any scenario: with a visual tool for people, and with a CLI for agents.
- **Self-tested.** Agents must be able to play the game and prove that it plays.

## Open questions for the owner

1. **The hero's name.** Undecided. Call him "the boy" in documents and `hero` in code.
2. **The game's name.** "RPG" for now.
3. **The period.** The working answer is Lisbon in the 1600s, a coast no European ship has charted, and the prologue in 1612, as [world.md](story/world.md) proposes. Portuguese ships really reached the West African coast in the mid to late 1400s, so the uncharted coast is *fictional*.
4. **The story choices still waiting.** They are in the table [Decisions for the owner](story/world.md#decisions-for-the-owner). Each has a recommendation, and none is decided yet.
5. **The generations.** How often a player can go back, what can't be changed, and more, are in [the open questions](story/generations.md#open-questions-for-the-owner) of generations.md.

## Decided

| Decision | Date |
| --- | --- |
| Adults only, 18+, violent, with visible blood | 29 December 2026 |
| Open world, with melee, bows, spears, then guns and cannons | 29 December 2026 |
| The village is on the Nigerian coast | 29 December 2026 |
| The prologue has a danger he must run from, answered when he returns | 29 December 2026 |
| Traditional medicine, religion and elders' stories are a pillar | 29 December 2026 |
| The first-choice voices in [voices.md](research/voices.md) are the starting cast, and may change | 29 December 2026 |
| The repository is licensed under Apache-2.0 | 29 December 2026 |
| There are several invented peoples who deal with each other, and each is free to blend real African cultures | 29 December 2026 |
| An interesting game matters more than strict historical accuracy | 29 December 2026 |
| The game is photoreal, in full HDR, with *Grand Theft Auto VI* as the bar for fidelity | 29 December 2026 |
| The world has many points of interaction | 29 December 2026 |
| The sky in our Blender pictures is the sky to keep | 29 December 2026 |
| Village life is harsh, and people are lost to illness, injury and animals. Lisbon's medicine visibly advances, with some inventions pulled forward in time | 29 December 2026 |
| The game spans many generations, into the modern age. Its point is how your choices affect your progeny | 31 December 2026 |
| Only the first generation is being built now | 31 December 2026 |
| It is a large game, several RPGs in one, and each era downloads as its own pack | 31 December 2026 |
| Things can be toppled and destroyed, buildings damaged, and all of it repaired by the player or by others | 1 January 2027 |

## How we treat the subject

**No gore is done to a child or by one.** The prologue's hero is eight. He learns the bow and the spear by hunting, fishing, playing and training, and meets danger by hiding, running and being clever. Bloody combat starts once he is grown. This is a design rule set by the team, not by the owner, who can change it.

**Enemies are people with reasons.** Neither Africans nor Europeans are a faceless horde.


The people in this game are people. The village is a particular place with its own names, food, music, architecture, politics and jokes. So is the home of every other people in the game. Each people is invented and may blend several real cultures, but they must never blur into one. "Tribal" as a look is not a design direction. The Atlantic slave trade was under way in this period and place, so the story has to know about it even where the game does not dwell on it, and a child aboard a ship is written with that in mind.
