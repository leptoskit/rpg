---
name: story-and-voice
description: Write characters, dialogue, quests, enemies and voice lines for this game's world (the four invented peoples, the village of Esuk Eyo in 1612, the ship, Lisbon). Use it whenever you write or edit anything a character says, design a quest or a fight, name a person or place, prepare lines for ElevenLabs, or review story text for tone, accuracy and respect.
---

# Story and voice

Read [world.md](../../../docs/story/world.md) first, then what your scene needs:

| Writing about | Read |
| --- | --- |
| A person | [cast.md](../../../docs/story/cast.md) |
| Anyone from another people, or a faction | [peoples.md](../../../docs/story/peoples.md) |
| Healing, spirits, oaths, tales | [belief-and-medicine.md](../../../docs/story/belief-and-medicine.md) |
| Uyai, Lisbon's wards, the return | [life-and-death.md](../../../docs/story/life-and-death.md) |
| Facts, weapons, machines | [setting.md](../../../docs/research/setting.md) |

[prologue.md](../../../docs/story/prologue.md) is the model for format and tone.

## The voice in one paragraph

Warm, dry and specific. People tease because they love each other. Nobody explains themselves. The joke comes from someone wanting something badly and pretending they don't. Sadness sits under ordinary talk and is never announced.

**Who it is for.** Adults, 18+. The game is violent. The warmth is there to make the violence matter, so never cut it to look "mature", and never use swearing or cruelty as a substitute for stakes.

## Dialogue rules

1. **Write for a mouth.** One breath, one idea. Aim for under 12 words; 14 is the limit. Read it aloud.
2. **Plain English, their rhythm.** The English stands for a language they speak perfectly. No pidgin, no dropped grammar, no "dey", no phonetic spelling, no "wise old African" grandeur.
3. **The rhythm comes from** repetition ("What goat, he says. What goat."), answering a question with a question, statements where an English person would hedge, and titles in place of names.
4. **Children sound like children**: concrete, literal, sudden. They don't deliver themes.
5. **Proverbs are rare.** One a scene at most, and somebody should undercut it. Use a sourced one or an obviously home-made one. Never write "as the ancient proverb says".
6. **Each person has a tempo.** Cover the names. If you can't tell who is speaking, rewrite.
7. **Leave the important thing unsaid.** Give it to an object, a pause or a job for the hands.
8. **No line says the hero's name** until the owner has chosen one. Use *small one*, *my friend*, *you*.
9. **Words in Efik or Ibibio:** only if they are sourced in `setting.md` or approved by the language reader. The boy says *Eka* (mother) and *Ete* (father). In quest titles and menus, use Mum and Dad.
10. **Languages he doesn't know stay unknown.** Portuguese has no subtitles until he learns it. When he comes home, his own language has gone a little strange.

**Weak:** "My son, the sea is dangerous, and you must never go there, for it has taken many."
**Better:** "It doesn't listen. A creek will listen."

## Quest rules

Every quest needs all five. If one is missing, it is an errand.

- **A want** that somebody would be embarrassed to admit.
- **A twist** that changes what the task was about.
- **One idea taught**, by playing and not by telling.
- **A laugh.**
- **A trace** left in the world that can come back years later.

Test: take away the item being fetched. Is there still a scene?

## Respect

- **People, not types.** Give the smallest part a want and an opinion.
- **Distinct, not averaged.** Four peoples, each blended from named cultures. Cover the names: roof, walk, weapon and joke must still tell you which people it is. Never write "African" as a style.
- **Everyone has a view of everyone else**, usually unfair and partly right.
- **Sacred things stay closed.** See [closed doors](../../../docs/story/belief-and-medicine.md#closed-doors). Invent a name before you borrow a god. The Quiet Grove is never explained.
- **Spirits are lived as true.** Characters act as if they are real, and the narration never winks. At most five unexplained things in the whole game: check with the owner before you spend one.
- **Only Europeans say "witch doctor"**, rarely, and it should sting. No accusation of witchcraft is ever correct.
- **The slave trade** is never a joke, a mechanic that rewards, a backdrop, or something a kind European solves. At a child's eye level, show the object and not the meaning: iron rings, an empty mat, adults going quiet. No captive counts. Say "enslaved people", not "slaves", in our own text.
- **No child is put in sexual danger**, shown or implied.
- **Strength comes from joining both.** For everything he learns in Lisbon, he brings something from home. Sometimes let Lisbon's tool fail in front of the player.
- **Medicine is not advice.** Never print a dose or a recipe.
- **The mentor isn't a saviour.** Black Lisboetas and their brotherhood protect him too.
- **Never write that he "wanted" to be taken.**

## Grief

- Uyai's death is never shown, never explained by a villain, and never used to win an argument. Mention her rarely. Prefer the object: the cup, the broom, the second handprint.
- Children we meet can die in this world. They are never hurt on screen.
- After a loss, people *do* things. They fetch the water. Nobody makes a speech.

## Violence

The full rules are in [world.md](../../../docs/story/world.md#who-fights-and-why).

- **While he is a child, he never fights a person**, and no gore is done to a child or by one, at any point in the game. Before he is 18: hunting, fishing, wrestling, practice, hiding, running.
- **Every enemy has a reason you could say aloud**, and the player hears it before the blood. Write that line first. If you can't, there is no fight yet.
- **No hordes.** Not of Africans, not of foreigners. They have names, use them, get scared and can give up.
- **Blood belongs to fights between armed adults.** The pain of captives is never a spectacle or a reward.
- **Something is left afterwards**: a stain, a widow, a debt, a silence.
- **Weapons and machines** come from the tables in [setting.md](../../../docs/research/setting.md#6-weapons-fighting-and-machines). Not there? Source it first.

## Facts

**The better game wins.** When you change history, say so in one line. Label claims as **fact** (with a source), **debated** or **invention**. Avoid cassava, pineapples, chillies as a staple, printed wax cloth and guns in village hands in 1612. Say "the first ship to reach *this* shore", never "first contact with Africa".

## Format

```markdown
- `Q1-450` · **Etebom** · It has been sitting near you. · (direction, only if needed)
```

- IDs are `Q<quest>-<number>`, in tens, with `a`, `b` for alternatives. Scenes outside a quest use two letters: `NS-010`. **Never reuse or renumber an ID that has been recorded**: it is the audio file's name.
- Brackets hold what we see or do. Round brackets hold how to say it, and never go to the voice model as words.
- Mark every branch, and mark where it rejoins. A branch may change the joke. It may not hide the quest.

## Voices

- Start from the approved cast in [voices.md](../../../docs/research/voices.md), as matched in [cast.md](../../../docs/story/cast.md#voices). Produce lines with the voice-production skill.
- The village's accents need a listener from Akwa Ibom or Cross River. Lisbon's need one from Portugal, not Brazil. African Lisboetas have their own voices, shaped by where they came from.
- Children are voiced by adults. Never clone, design or prompt for a child's voice.
- Direct with a want, not an adjective: "you are hiding a smile", not "warm".
- Listen to every take. Reject stressed proverbs, sing-song "storyteller" delivery, and any accent played for laughs.

## Before you hand it over

- [ ] Read aloud, start to finish, no stumbles
- [ ] No line over 14 words, no speech over three lines
- [ ] Every speaker recognisable with the names covered
- [ ] Twist, laugh and trace all present
- [ ] Every enemy's reason is spoken before the fight
- [ ] New names and words listed for the language reader
- [ ] Claims marked as fact, debated or invention
- [ ] You have said what you did not check
