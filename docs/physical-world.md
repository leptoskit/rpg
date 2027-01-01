# The physical world: knocking it over, breaking it, mending it

How a chair goes over when somebody walks into it, what a stick does that a spear doesn't, how a wall shows that it was hit, and who puts it all right again.

This is a plan. **The game draws the stool and both baskets in [slice 1](#slice-1-it-goes-over).** The owner asked for it on 1 January 2027. The environment should feel as real as possible, so chairs can be toppled, furniture can be destroyed with the right weapon, and buildings can be damaged. All of it can be repaired, by the player and by others.

Read on the same day: this repository at `ff8f7aa`, and LeptosKit at `a7c67b981` on `feat/rpg-engine`. The engine's physics is the same there as in the commit this game uses, `23dc7e915`. A claim marked **run** was tried, **read** was seen in the code, and **computed** is arithmetic. A *starting value* is ours, and is there to be changed by looking.

**The short version**

1. **The rules decide and the engine draws.** `rpg_core` says whether a thing slides, tips or stays, where it ends up lying, and what breaks. Physics draws how it got there. That keeps replays and saves exact on every machine.
2. **A blow is four facts:** what struck (blunt, edge or point), how much energy, how much push, and where. A material is two numbers for each of the three kinds. That is all it takes for a stick and a spear to be different things.
3. **Things break into pieces that an artist made beforehand.** Nothing is cut while the game runs.
4. **Houses are hurt, and never fall.** A wall loses clay and a roof loses thatch. Posts hold.
5. **Mending is work that somebody does, with something, in a place.** It always shows afterwards.
6. **The engine's physics can't do this yet.** A chair would fall straight through our ground. The first slice doesn't need it.
7. **The first slice is one stool that goes over** and is set up again, with no new art and no engine change.

## 1. What there is today

| | What it does | What is missing |
| --- | --- | --- |
| **The rules**, `rpg_core` | A thing can be touched, carried, thrown, rolled, and become something else. `[[change]]` lets time put it right: Dad rolls his log back after 45 seconds. `rest` lets the engine say where a thing stopped, and the save and the recording both keep it | How a thing lies, what it is made of, and any idea of a blow. "Break" can only be written as one word becoming another, as with a seed pod. Furniture isn't in the way: the boy walks straight through the stool by Dad's shelter (**run**) |
| **The game**, `rpg_game` | Draws the Landing and Home. Things with a model of their own fly from hand to ground. One part of a place, Dad's gift, moves | No rigid body is used anywhere. Nothing sends `rest`. There is no sound |
| **The engine**, `leptoskit_game` | Rigid bodies, collision shapes, walking on a model's triangles, rays, a hand that reaches, holds and throws, motions in layers, named parts of a model that move | See below |

**What the engine's physics really does.** We built its source by itself, unchanged, and ran it (**run**, Linux, x86-64):

| We tried | What happened |
| --- | --- |
| A box dropped on a ground made of triangles, as all of our ground is | It fell through. Bodies meet only simple shapes, never a `MeshCollider` |
| A box the size of a chair, on an endless plane, pushed at the top | A small push rocks it back, and a larger one tips it over. That much is right. Afterwards it trembles at 6 cm a second and never stops: nothing ever goes to sleep |
| The same box on a wide flat box, with the smallest push | It bounced higher and faster by itself, passed 8 metres a second after two seconds, and left the floor. The one point of contact is put halfway between the two middles |
| Two, three and five boxes in a stack | All of them fell down within ten seconds |
| A 10 cm box thrown at a 6 cm wall | Stopped at 5 and 15 metres a second. Went through at 30 |
| The same scene twice on one machine | The same to the last bit |
| The same scene natively and in WebAssembly | **Different after one step.** After five seconds a single box lay a third of a millimetre away. Of the two boxes we compared in a heap of 40, one was a centimetre away by then, and the other 6 cm after 15 seconds |
| Time for one step | 0.08 ms for 10 boxes, 0.13 ms for 24, 0.33 ms for 40, on a busy server |

Also **read**: one shape for each body, so a stool can't have legs; turning weight is a single average number, so a spear tumbles like a ball; there is no way to push a body anywhere but its middle; an event for a collision doesn't say how hard it was; and there are no joints.

So the seam in the rules is right, and the physics behind it has to be replaced or finished. [Section 8](#8-what-the-engine-has-to-gain) decides which.

## 2. A thing, a blow, and what the blow does

### What a thing is made of

A new entry, `[[make]]`, which things that are built alike share. A thing with no make can't be tipped or broken, as now.

```toml
[[make]]
id = "three_legged_stool"
mass = 4.4                                            # kilograms
stands = { edge = 0.10, middle = 0.24, high = 0.34, wide = 0.34 }  # metres: see section 3
pieces = [
  { id = "seat", of = "hardwood" },
  { id = "leg_a", of = "hardwood", on = "seat", bears = true },
  { id = "leg_b", of = "hardwood", on = "seat", bears = true },
  { id = "leg_c", of = "hardwood", on = "seat", bears = true },
]

[[thing]]
id = "stool"
make = "three_legged_stool"
whose = "dad"
```

- **Pieces hang from each other like a tree.** When one goes, whatever is `on` it goes too. Nothing else about structure is worked out.
- **Lose one piece that `bears`, and it can't stand.** It goes over, and nobody can sit on it.
- A jar is one piece. A chair is about six. A house is described by its patches, in [section 5](#5-buildings).

**What the save keeps** is only what differs from the content: how it lies (standing, over, or upside down), which way it points, the harm to each piece from 0 to 100, and who mended what with what. That is 160 bytes for a stool with a mended leg (**computed**), with the place and the tick that it keeps today.

**Harm has four words,** so that pictures and conditions are written as they are now, in words: `sound` below 35, `hurt` below 70, `failing` below 100, and `broken`. The stool's look is then `shows.leg_a.failing`, and a scene can ask `is stool broken`.

### What a blow is

```rust
struct Blow {
    kind: Kind,     // Blunt, Edge or Point: which part of the tool arrived
    energy: f64,    // joules: what it can break
    push: f64,      // newton seconds: what it can move
    way: [f64; 2],  // the direction, as a unit vector
    at: Vec3,       // where it landed, which also says which piece it hit
    by: Option<String>,
}
```

It comes from a hand, a foot, a shoulder, a tool, a thrown thing, or something falling. **A tool brings the weight that arrives, and a person brings the speed.** Energy is half the weight times the speed squared, and push is the weight times the speed. So the stick the boy swings at eight does more at 23 with nobody changing the stick.

**A thing that is free to move takes half the harm.** It goes over instead. Lying on the ground, against a wall or under somebody's foot, it takes all of it. Players learn that by themselves, and it is how people really break up a chair.

### What the blow does

Each material has two energies for each kind. Below the first there is a mark and no harm. At the second, one blow does it. Between them, the harm is the part of the way from one to the other, rounded down. Joules, all *starting values*:

| Material | Blunt | Edge | Point | How it looks when it is hurt |
| --- | --- | --- | --- | --- |
| Thatch and raffia mat | 10 to 200 | 5 to 60 | 5 to 400 | Hangs, then comes away in handfuls |
| Cane and raffia rib: a light chair, a basket | 5 to 40 | 4 to 30 | 8 to 120 | Kinks, and the binding opens |
| Bamboo and mangrove pole | 30 to 300 | 15 to 120 | 30 to 400 | Crushes flat on one side, then splits along its length |
| Hardwood leg or plank | 15 to 110, at the joint | 20 to 180 | 40 to 200 | The joint works loose. Edges bite. Points stick |
| Mud and wattle, a patch of wall | 12 to 120 | 10 to 150 | 6 to 250 | A star of cracks, then clay falls and the lattice shows |
| Clay pot | 2 to 12 | 2 to 12 | 2 to 10 | A crack that weeps, then pieces |
| Calabash | 3 to 20 | 4 to 18 | 3 to 25 | A crack, then two halves |
| Rope, net and lashing | Never | 3 to 30 | Never | Frays, then parts |
| Iron | Never | Never | Never | Rings. It nicks the wood it hits |

What that gives, **computed** from those numbers. "–" is a mark and no more:

| | Energy | A raffia chair, lying down | A hardwood stool, lying down | A patch of wall | A clay pot |
| --- | --- | --- | --- | --- | --- |
| The boy's stick | 10 J | 8 blows | – | – | 2 |
| The boy's kick | 15 J | 4 | – | Hardly | 1 |
| The boy, with the big pestle | 25 J | 2 | 10 | 9 | 1 |
| A man's stick | 36 J | 2 | 5 | 5 | 1 |
| A man's kick | 106 J | 1 | 2 | 2 | 1 |
| A man's spear, pushed | 50 J | 3 | 17, and it sticks | 6, and leaves holes | 1 |
| A man's spear, thrown | 96 J | 2 | 3 | 3 | 1 |
| A matchet | 43 J | 1 | 8, each with a bite | 5 | 1 |

**So a stick breaks joints, and a spear makes holes, sticks, and is the wrong tool for a stool unless it is thrown.** The wall that only marks when he hits it at eight loses its clay to the same stick when he comes home. Nobody has to say how much he has grown.

**The ground has a say when a thing falls.** What arrives is its weight times how far its middle dropped, half as much again on stone or wood, a quarter on mud, and nothing in water. A small full pot that goes over on clay cracks and empties. Empty, it rolls.

## 3. Going over, and coming to rest

### Who decides what

| | Decided by | Why |
| --- | --- | --- |
| Whether it slides, tips or stays. Which way it falls. What it falls on | The rules, on the tick of the blow | A quest, a person and a save all need the answer |
| Where it lies in the end | The rules, and the engine may correct it | See below |
| The fall, the bounce, the roll, splinters, dust | The engine | Nobody needs it twice |

This is what `carry.rs` already says: "The core always says where a thing ends up… The engine draws how it gets there."

**So physics doesn't have to be the same on every machine.** Today it isn't. It may report another resting place with `rest`, which gains how the thing lies: `rest stool 43.6,93.1 over 0.6,0.8`. The core takes its word only if that is within a metre of its own answer, on the map, clear of walls, and clear of the spots that quests use. Otherwise its own answer stands, and the picture eases there. The words go into the recording, so a replay lands in the same place to the last bit with no physics at all. The way down may differ by a hand's width on another machine. The place it lies never does. Today `rest` has no such limit, and takes any point on the map.

### When it tips

One rule, with nothing in it but `+ − × ÷` and a square root, so it is the same everywhere. `edge` is from the middle to the nearest line between two feet, `middle` is how high its weight is, and *z* is how high it was pushed.

- **Pushed low, it slides.** Below `edge ÷ friction` there isn't enough lever to lift a foot. Friction is 0.5 on clay.
- **Pushed higher, it rocks or goes over.** It goes over if `push × z ≥ √(2 × turning weight × energy to lift its middle over the edge)`.

| | Weight | Slides if pushed below | Goes over at |
| --- | --- | --- | --- |
| Three-legged stool | 4.4 kg | 20 cm | 2.7 N s at 30 cm, just under the seat |
| Light chair with a high back, backwards | 3.5 kg | 28 cm | 1.5 N s at 80 cm, 2.1 at 60 cm |
| Small water pot, full | 12.5 kg | 14 cm | 5.3 N s at 25 cm |
| The big water pot, full | 80 kg | 26 cm | 48 N s at 50 cm. The boy hugs it and nothing happens |

(**computed**. The chair is one we imagine: [there is none yet](#what-only-the-owner-can-decide).) We put the same stool and chair into [Rapier](#e1-our-own-solver-or-rapier) to check the rule (**run**). The stool went over at 2.8 N s where the rule says 2.7, and the chair at 1.6 where it says 1.5. The worst was the chair pushed forwards: 3.3 where the rule says 4.2, because its feet slip back. Pushed towards a leg, the stool takes twice as much. We use the smaller number from every side.

**Walking into it is a push like any other.** What a person puts in is a share of their weight times their speed: a tenth at a walk, when they feel it and check their step, and a quarter at a run. Then only the part that goes straight into the thing counts.

| | Puts in, straight on | So |
| --- | --- | --- |
| The boy at a walk | 3.6 N s | Straight into the stool, or the front of the chair, and it goes over. Brushing past, it scrapes along |
| The boy at a run | 19.5 N s | It goes flying. He stumbles |
| A man at a walk | 9.1 N s | As the boy, and pots too |
| A man at a run | 79 N s | Everything a person could lift, and the big pot |

### Things are in the way

**Loose furniture becomes solid, and gives.** In the rules each is a circle that people can push. Everybody else walks round circles already, so the village does too, with nothing new. Lying down, a long thing is two or three circles in a row.

- **Nobody is ever shut in.** Whoever stands blocked for two seconds bends down and moves the thing aside. The boy simply pushes it along.
- **Nothing comes to rest on a spot a quest needs,** or in a doorway if too little room is left to pass. Home's door is 1.02 m, and a stool lying in it leaves 66 cm for people who need 60.

### It falls on things

A chair that goes over strikes whatever stands in the strip it falls along: as wide as itself, and as long as it is high. That is a blunt blow with the energy of its fall. So a chair can take a pot with it, and the pot can put the fire out. It goes three things deep at most, nearest first, so that one push can't empty a house. People step out of the way. Nobody is hurt by furniture.

**In the middle of a fall, a save is whole.** The result is settled on the tick of the blow. What happens when it lands is already in the state, with its tick. Load it, and the thing is on the ground, and the pot it is about to hit still breaks on time.

## 4. Breaking

**Pieces made beforehand, swapped in.** [The modelling skill](../.agents/skills/game-3d-modelling/SKILL.md) already says so, and it is the right rule. A cut made while the game runs gives flat faces and stretched grain, and it can't show that a leg comes out of its socket before it snaps.

| Material | How it breaks | What the artist makes | Extra work, *estimate* |
| --- | --- | --- | --- |
| Cane and raffia rib | Comes apart at the bindings | Each rib as a piece, two kinked ones, loose ends of binding | Half a day |
| Hardwood | The joint first: leg out of its hole. Then a split along the grain | Each leg and the seat as closed pieces, with the hole and the tenon. One leg also split in two, with torn ends | Half a day |
| Pole | One long split, then two halves that hold by a few fibres | The pole in two, with a fibrous end | An hour or two |
| Clay pot | Seven to nine sherds, and dust. The base often stays whole | The sherds, with real thickness and the unglazed inside. One crack as a mark | Half a day for the first, an hour for each after it, because a script can cut any pot |
| Calabash | In half along the crack, seeds out | Two halves, pale inside | An hour |
| Thatch and mat | Loses a handful, then a strip | A loose bundle, a strip that hangs, and the dark gap under it | A day, shared by every roof |
| Mud and wattle | Crumbs, then a patch of clay | Three ragged patches of bare lattice, and eight crumbs | A day or two, shared by every wall |
| Rope and net | Parts, and what it held drops | The fallen state | An hour |

**It shows before it goes.** `hurt` is a mark and a small change: a leg leaning three degrees, a binding open, a crack that is wet outside. `failing` is a piece that hangs. Nothing in the village ever goes from perfect to broken without one of those, unless the blow was big enough to deserve it. A failing stool still holds the boy, and gives way under Dad.

**The story needs the calabash first.** In [Quest 3](story/prologue.md#quest-3-nobody-finds-afiong) he shoots gourds with a bow, and one of them "bursts beautifully". It is the first thing that the story needs him to break.

**What the files must have**, for anything that can break: every piece a closed mesh with its own node, its origin where it joins, and the same name as in `[[make]]`. Put together, the pieces must be the whole thing, to half a millimetre. The colours hold no damage, which comes from marks. The stool by Dad's shelter is nearly there: [its script](../art/blender/landing_real/workshop.py) builds a seat and three legs as four tubes, and then joins them.

**How big the pieces get.** The smallest that is a body is 4 cm. Below that it is a splinter, drawn for a second and then a speck on the ground.

## 5. Buildings

**A wall is a grid of patches, and a roof is rows of courses.** The [art direction](art-direction.md) gives the unit already: wall courses of 40 to 60 cm, and thatch layers of 15 to 25. A patch is one course high and half a metre wide. So a wall 6 metres long and 2 metres high is about 48 patches, and the save keeps only the ones somebody has touched.

| Part | How it is hurt | How far it can go |
| --- | --- | --- |
| **Wall** | Cracks, then the clay falls and the lattice of sticks is bare | The lattice holds. Never a hole to walk or shoot through |
| **Roof** | A handful gone, then a strip hanging, then a gap that light and rain come through | One course at a time, never the poles under it |
| **Post** | Nicks and bites. A hard blow shakes dust from the thatch above | It never fails |
| **Door, mat wall, fence** | As furniture: loose, hanging, off | All the way. These can be broken |
| **Lashings** | Cut, and the thing they held sags | The mat or the crossbar drops. The frame stands |

**We don't work out whether a house would stand.** It means a graph of forces for every house, houses in pieces inside and out, people who know how to leave, and a rule for what happens to everybody's home. What the player would see for all that is a heap. A patch of bare lattice beside a handprint says more.

**When cannon come,** in the strategy years, a struck bay is swapped for one that an artist has made ruined, and it takes days and people to rebuild. That is the same model with bigger patches, so nothing here has to be undone.

**What can never be broken, and why**

| | Why |
| --- | --- |
| The frame and posts of any house | People live there, and quests happen inside |
| Mum's painted wall with the two handprints, the great tree, the Spring | [They have to be there in every era](story/generations.md#what-we-must-not-do-now) |
| The Quiet Grove | He wouldn't |
| Canoes that people live by | They can be marked and holed, and are always mended |
| Whatever a quest is waiting for, while it waits | See [section 7](#7-who-minds) |

**How the player is told.** There is no sign and no message:

- **For what is sacred or loved, he won't.** The swing stops a hand's width short, and he puts his open hand there instead. It works in every era, and it says who he is.
- **For a post, it is too strong.** A low thud, dust from the roof, the hens leave, and everybody looks up. His hands sting. The mark he left stays.

## 6. Mending

**Mending is content, like a verb:** what it mends, what it uses, which tool, how long, who can, and how it looks.

```toml
[[mend]]
id = "lash_a_leg"
of = "hardwood"
harm = "broken"
takes = ["raffia_cord"]     # things that lie in the world, not a number in a bag
tool = "knife"
who = ["dad", "efiong"]
shown = 2                   # he can do it alone after helping twice
hold = 6                    # seconds of work that the player sees
hands = "The leg goes back in its hole. Cord round, and under, and round, and Dad's teeth for the last pull."
looks = "lashed"
```

| What | With what | By whom | How it looks for ever after |
| --- | --- | --- | --- |
| A leg out of its hole | A wedge, and something to hit it with | Anybody grown | A pale wedge in dark wood |
| A snapped leg | A new one, cut and shaped | Dad, at the Landing, in the afternoon | One leg paler than the others for a year |
| A raffia chair | Split raffia | Anybody grown | Crossed bindings |
| A wall | Clay, water and hands, in two coats | Mum and whoever is passing. The boy carries | Dark and wet, then paler than the rest. Finger strokes. No painting until she paints again |
| Thatch | A new leaf mat, pushed up under the course above | Dad on the roof, Efiong handing up | One gold strip in a grey roof |
| A cracked pot | Nothing makes it hold water again | – | It holds dry things now, in another corner |
| A broken pot | Another pot, from Mma Adiaha | Mum sends somebody | Not the same pot. A sherd of the old one is the hens' dish |
| A calabash | Thread, through holes along the crack | Mum | Stitches |
| A net | Cord and a needle | Dad, by the fire | Knots of another colour |

**A mended piece is never new.** It starts at 15 harm the first time and 25 the second. After that it is replaced. The canoe with the sewn split is the model for all of this: it is the best-looking thing on the bank, *because* it was mended.

### The village mends by itself

1. **Somebody has to notice.** Whoever comes within 12 metres with a clear view sees it. Until then it lies there. An owner also hears of it from anybody who saw.
2. **The owner decides.** `whose` says who. What belongs to everybody is Etebom's to worry about, and he points at somebody.
3. **It is done when that person does such things.** Dad works wood at the Landing in the afternoon and line by the fire at night. Mum does clay in the morning, after sweeping. [The routine](story/world.md#the-day) has the hours.
4. **It is done with the hands,** if the player is there to see it. If not, it is finished on the tick it would have been.
5. **A quest always comes first.** Nobody leaves a scene to fix a chair.

Small things are put right within a minute, as Dad's log is now: stood up again, swept together. **Real mending waits for the next part of the day.** Between Quest 1 and Quest 2 the afternoon passes, so what he broke in the first is mended in the second, and he can see by whom.

### The player mends

**He is handed something.** There is no list and no *repair* button. Dad holds out the end of the cord and goes on looking at the leg, and the prompt is "Hold it." After he has held it twice, he can do it by himself, with cord that he found. What he needs hangs and lies where it would: raffia on the racks, clay at the bank, and a knife only if Dad gives him one.

**Mending what you broke is the better ending of breaking it.** It takes longer, people stop to look, and the thing is a little yours afterwards. It is also the only forgiveness there is.

**The stool he mends at eight should still be there when he is 23,** with the same cord, and somebody sitting on it. Nothing else in this plan is as cheap, or as close to what the game is about.

## 7. Who minds

**There is no meter.** People behave differently because of what they saw, and they talk. The story has the rule already: "[Shoot a gourd, and its owner's sister knows by supper](story/world.md)."

| What they know | Where it comes from |
| --- | --- |
| That something happened | They heard it. How far depends on the energy: a stool about 8 metres, a pot 15 |
| Who did it | They saw him. If nobody did, nobody knows, and he can say so or not |
| Whether he meant it | Walking into a thing is an accident. A kick or a stick isn't |
| Whether he made it good | He set it up, helped to mend it, or brought another |

- **An accident** gets a look, a word, or nothing. He is eight.
- **On purpose, once,** and he is given the broom, or the end of the cord.
- **On purpose, three times,** and people pick up their things when he comes. The stool goes on the roof. Nobody says why, and there is much less left to break.
- **Mended with his help,** and it stops counting.

That takes one new condition: how many things he broke on purpose and hasn't helped to mend. At most **one** of the ten or so deeds that the family's record keeps from the prologue should come from here: that he mended something with his father. A record of every pot would say nothing.

**The lines belong to the story.** None is written here. Each thing that somebody owns needs one for an accident and one for the other kind, and they go through `rpg script set` so the owner can read them.

### No quest can be broken

1. **What a quest waits for can't be lost while it waits.** `rpg check` can read which things each quest names. Such a thing can still go over, be marked and be hurt, and stops short of broken. So the board at the Shed can be knocked, and the seeds can't be lost.
2. **Or the quest says what happens `instead`.** That is better, and costs lines. Dad's fish that arrives in pieces is one already.
3. **Nothing that breaks can close a way.** Pieces don't block anybody. Only whole things do.
4. **A fourth way to play, `clumsy`,** beside careful, hasty and curious. It runs everywhere, walks into everything, and hits whatever it can reach. Both quests have to finish, with every option picked. It is in the first slice, because it guards everything after it.

## 8. What the engine has to gain

General work, in `feat/rpg-engine`, one pull request each. In this order:

| | What | Why it is needed | Size |
| --- | --- | --- | --- |
| **E1** | **Bodies that land and stay.** They meet a model's triangles. Several shapes in one body, with their true turning weight. Contact over an area, so that things stand and stack. Sleep. Something thin and fast doesn't pass through a wall. A push at a point. An event that says how hard | Everything that falls | M with Rapier, L without |
| **E2** | **A model's parts as bodies.** Hide the whole, show its pieces where it was, each with a shape and its share of the speed. Then back to still parts when they sleep. They share draws, and remember their last place for temporal AA | Breaking | M |
| **E3** | **A tool that sweeps.** The edge, point or head of whatever is in the hand, from one tick to the next. It gives the first thing it meets, where, which material, and how fast | The fight needs the same thing | M |
| **E4** | **Marks on things and walls.** [Step 11](engine-steps.md) as planned, and also on a part that moves. Two that grow: a crack, and bare lattice with a ragged lip | Harm that shows | M, with step 11 |
| **E5** | **Sound that can be heard.** Slice 5a of [the tools](tools.md#slice-5a-a-game-window-that-can-be-heard). Then one call: this material met that one, this hard, here | Half of how heavy a thing feels | S after 5a |
| **E6** | **A body that gives.** A stumble, a shove and the sting of a hit, laid over whatever he is doing. Feet that step over what lies there | People who are in the same world as the chair | S. The layers and the reach exist |

Joints come later, with [ragdolls](research/graphics.md#techniques-and-cost). Only things that hang would use them here.

### E1: our own solver, or Rapier?

**Rapier, behind the engine's own `RigidBody` and `Collider`, and only for apps that ask for it.** Nearly everything in E1 is missing from our solver. Finishing it would mean writing another Rapier, and finding out again what its authors already know. We gave both the same scenes, on the same machine (**run**, Rapier 0.36.1):

| | Our solver | Rapier |
| --- | --- | --- |
| A box on a ground of triangles | Falls through | Lies still |
| The chair-sized box on a box, pushed gently, then hard | Thrown off | Rocks back, then goes over. Asleep within two seconds |
| Stacks of two, three and five | All fall | All stand, 5 mm low at worst |
| 30 metres a second at a 6 cm wall | Goes through | Stops |
| 40 boxes, while they fall, and when they lie still | 0.33 ms, and they never lie still | 0.36 ms (0.56 in WebAssembly), then 0.002 ms |
| A stool of four shapes, with its true turning weight | Can't be made | Works |
| The same scene natively and in WebAssembly | Different | The same to the last bit after 900 steps, with its `enhanced-determinism` option |
| Joints, for ragdolls later | None | Has them |

**What it costs:** our test was 2.46 MB of WebAssembly with Rapier and 0.24 with our solver, or 0.67 and 0.06 once compressed. Neither was trimmed for size. That is 3% of the 20 MB a phone may download before play. It brings about 45 small crates, all under Apache-2.0, MIT, Zlib or Unicode licences. It uses another version of `glam`, so numbers are converted at the border. [The graphics research](research/graphics.md#techniques-and-cost) had left the same choice open for ragdolls, and this settles both.

**It still doesn't decide anything in the game,** although it could be the same everywhere. A phone simulates ten bodies where a laptop does 32, a test has none, and a new version of any solver would move the furniture in every saved game.

**What would change our mind:** more than 1 MB added to the download of the web build, or more than 1 ms for ten bodies on the phone. Slice 4 measures both first. Then we would finish our own, for this list and nothing more.

### What the fight shares, and what it doesn't

**Shared:** `Blow`, E3, the moment of contact in a motion (`hits` and `passes` are [in the clips already](motion.md#a-man-who-fights)), the [50, 100 or 160 ms that a hit is held](art-direction.md#making-a-hit-land), marks, sound, and E6. Milestone 3 and this plan should each find the other's half done.

**Not shared:** what a blow does to a person. A body doesn't have harm from 0 to 100. The fight owns guards, wounds, blood and dying. Here we only make sure that the table in the arena goes over.

**In the prologue there is no attack button near people.** [That rule stands](story/prologue.md#the-shape). The boy gets prompts on *things*: shove it, kick it, hit it with the stick. Swinging freely comes with the grown hero. Both make the same `Blow`.

## 9. Cost and limits

*Starting values*, until E1 is measured on a phone:

| | Desktop | Phone |
| --- | --- | --- |
| Time for bodies, each frame | 0.5 ms | 2 ms |
| Bodies awake at once | 32 | 10 |
| Pieces lying about that are drawn | 60 | 20 |
| Pieces that cast a shadow | All over 10 cm | Over 20 cm, within 8 m |
| Splinters and crumbs in the air | 200 | 40 |
| One breakable thing, whole and in pieces, all levels | About 0.7 MB in memory and 150 kB to download, with the colours of its place | The smaller levels: 0.15 MB and 40 kB |

The last row is an *estimate* from about 12,000 triangles at the nearest level. The phone's whole budget is 300 draws, and a piece with its shadow is two or three. That is why 20, and no more.

- **Everything sleeps** after half a second of quiet. Asleep, it costs next to nothing.
- **Only what the player can see is a body.** A thing that goes over out of sight is simply over.
- **Over the limit, the picture gives way and the world doesn't.** The oldest pieces that nobody is looking at stop being drawn one by one, and the heap they belong to is drawn instead.
- **Somebody clears up.** Pieces are `scattered`, then `gathered`, then gone: wood goes by the hearth and is burnt, sherds go to the edge of the yard, clay goes back to the bank. Mum sweeps at first light, and the village is clean in the morning because she did it. What a player has carried somewhere stays there.
- **For the rules it is cheap.** They take 17 µs a tick today, with everybody in the village (**run**). Allow 5 more.

## 10. The order of work

Each slice is one pull request and is useful by itself.

| | Slice | What the player gets | Repository | Needs first |
| --- | --- | --- | --- | --- |
| **1** | It goes over | A stool that can be walked into, shoved, and set up again | `leptoskit/rpg` | |
| **2** | Things in pieces | (art) The stool in pieces, a light chair, a small pot and its sherds | `leptoskit/rpg` | The owner, for the chair |
| **3** | It breaks, and Dad mends it | The chair and the pot break, and he holds the chair while Dad binds it | `leptoskit/rpg` | 1, 2 |
| **4** | Bodies that land and stay | | `leptoskit/leptoskit` | |
| **5** | It really falls | Pieces scatter, roll and lie on each other. A thrown stone knocks things down | `leptoskit/rpg` | 3, 4, and E2 |
| **6** | The house is hurt | Cracks, bare lattice, a gap in the thatch. Clay with Mum | Both | E4, and art for walls and roofs |
| **7** | The village minds, and mends | Everybody's things, everybody's hours, and people who pick up their stools | `leptoskit/rpg` | 3, 6 |
| **8** | Weapons | The stick, the spear and the bow break what they should | Both, with Milestone 3 | 5, E3 |

**1, 2 and 4 share no files, and can be done at the same time.** E5 and E6 can come whenever somebody is free, and make each of these better.

**We split the first slice that was suggested.** One chair, one stool, a pot that breaks and one repair were to come together. But the chair doesn't exist, the stool isn't in pieces yet, and the engine can't hold either of them up. A stool that goes over needs none of that. It is one rigid thing turning on one edge, which the game can draw exactly.

Rules for all: read `CLAUDE.md` first. Branch from `origin/main`. Run `cargo` through `mbx`. No binaries in Git. Commit as the owner, with no AI lines. Open a pull request, and don't merge it. **Return** the commands with their real output, the diffstat, and what you didn't check.

### Slice 1: it goes over

- **Repository:** `leptoskit/rpg`. No engine change, no new art, no decision needed.
- **Goal:** he runs along the bank, hits the stool by Dad's shelter, and it goes over the way he was going. If he doesn't set it up again, Dad does.
- **In scope:**
  - `crates/rpg_core`: `[[make]]` without materials yet; the push and the tipping rule; furniture that is in the way and gives; what lies in the strip; how a thing lies and points, in the state and in `rest`, with the one-metre limit; the events *slid*, *went over* and *stood up*. The save's version goes up, and the nine scenarios still load.
  - `crates/rpg_cli`: the words for those events, `rest … over`, and the `clumsy` style in `autoplay`.
  - `crates/rpg_game`: draw a part of a place turning on its edge, from the push it got to the ground, with one small bounce and dust. Draw it standing up again in somebody's hands. `reach_for` puts a hand on it for the shove. He has no kick among his motions, so a kick waits.
  - `content/`: makes for `stool`, `basket_path` and `crab_basket`. Verbs: shove, set up. A `[[change]]` in which Dad does it after 45 seconds.
- **Leave alone:** breaking, materials, physics bodies, the words of every line. `basket_shelter` and `basket_net`, which stand among things that can't move yet.
- **Accept when:**
  1. At a run it goes over, away from him, from each of eight sides. At a walk it goes over straight on, and only scrapes when he brushes past at 60° or more.
  2. Nobody can walk through it, standing or lying. Dad, Mum and the goat go round. A test blocks Home's door with it, and everybody still gets in.
  3. A game saved on any tick of the fall and carried on ends with the same hash as one that wasn't.
  4. One recording with a `rest` in it gives the same hash natively and in WebAssembly. Today we only check that the WebAssembly builds.
  5. In the picture it lands without a jump: less than 1 cm between the last frame of the fall and where the rules say, and no part more than 1 cm under the clay.
  6. `clumsy` finishes both quests with every option picked.
  7. The rules take no more than 2 µs a tick longer, before and after on the same machine.
- **Prove it with:** `mbx test --workspace && target/release/rpg check && target/release/rpg autoplay --all && target/release/rpg bench`, then a film of six falls from beside him, labelled `engine_`.
- **Return:** that output, the film, and what looks wrong in it beside a film of a real stool.

> **There now.** The rules live in `crates/rpg_core/src/make.rs` and `furniture.rs`. Criteria 1 to 4 and 6 have tests in `going_over.rs` and `crates/rpg_wasm`. For criterion 5, run `mbx test --release --locked furniture -- --include-ignored --nocapture --test-threads=1` in `crates/rpg_game` with the local game art. The test reads the Landing part transforms, checks every stool vertex against the ground on each tick of six runs, measures the horizontal distance to the ruled centre over the last two ticks and reloads each fall. Another test checks the boy's hand during the shove and lift.
>
> **The boy takes the side the rules chose.** He follows the route, then bends in place while the brace counts down. Loading during the brace leaves him only the remaining ticks to reach. A fresh movement cancels the reach and leaves the thing alone. On `Did` the picture follows the shove or lift once, even if his hand missed. His feet stay at the chosen spot when he lets go.
>
> To repeat the south lift, start a metre north of the stool, run south on tick 0 and stop on tick 29. Look at the stool on tick 65 and use `set_up` on tick 77. Save on tick 100, with 25 ticks of the brace left. The release test checks the hand before the stool turns and compares the end with uninterrupted play.
>
> **Dad walks over to the stool.** The rules send him within reach and give him a moment before he walks back. He stops, bends and takes hold of the seat before it rolls upright. If he leaves or misses his grip, the picture releases his hand and finishes the roll. A save made during the lift already records the stool standing, so loading it shows the stool upright.
>
> What turned out differently:
>
> - **A make also needs how `wide` it is.** The turning weight, the circle it fills and the strip it falls along all come from that.
> - **A push lands just under the rim,** nine tenths of the way up, so 31 cm for the stool.
> - **The basket by the shelter never goes over.** It is too wide for how high it is, so it slides.
> - **Only steering walks into things.** Whoever is on their way to a place looks where they are going, the boy too.
> - **A `rest` that is too far off isn't refused.** The rules' own answer stands, and the event says where that is. If it were refused, the recording wouldn't play again.
> - **One push moves nothing further than a metre.**
> - **Whoever moves a thing out of their way puts it an arm's length off.** Going by straight lines alone, Dad stayed between the crab basket, a post and the net rack for ever.
> - **Nothing stops in any gap that people go through,** not only in a door. Dad's way home is between two posts of his own shelter.
> - **Dad walks over to do it,** in `mend.rs`. He goes when he has nothing else to do, acts when he can reach it, and goes back. The basket comes home a pull at a time. He looks for a way before he sets off, in `way.rs`, because what is in between closes the straight one. Where there is no way, he stays at work.
> - **Dad's short log is solid too,** and doesn't give. Its footprint was measured on the model, and goes where the model goes when he rolls it. The stool stands 23 cm into that place, so the log pushes it along. It doesn't roll when somebody stands in front of it, or when what it would push has nowhere to go.
> - **Nothing comes to rest in what never gives, or goes through it to get there:** the stump, the basket under the shelter, the net on its rack, the log, the posts and the walls. **What it strikes stops it on the line of the push, half a centimetre short, and it never skates along what it struck.** With the log right behind it, the stool comes down where it stood and its feet slip back. When there is no room to go over at all, it stays on its feet. The footprints of those were measured on the models too. People still squeeze past the stump and hide in the net.
> - **Dad drags a basket round what is in between,** not through it.
> - **The boy goes up to a thing before his hands are on it,** in `approach.rs`. One tap is enough. He walks to where he can do it, up to two metres, stands there for as long as the animation reaches, and then it goes, the way he meant to push it when he tapped. He is still there afterwards. Steer him away before that and nothing has happened. Where he stands comes from the content, so the picture has no place of its own for him. Running into things is as it was.

### Slice 2: things in pieces

- **Repository:** `leptoskit/rpg`, in `art/blender`. Uploads go to the bucket, and only manifests are committed. Needs the owner's answer about the chair.
- **Goal:** three things that can come apart, each proven whole and in pieces.
- **In scope:** the Landing's stool as a seat and three legs, one of them also split, and a lashed leg; a light chair of raffia ribs, whole, with kinked ribs, and with its bindings mended; a small clay pot, whole, cracked, and in seven to nine sherds; and a stick worth swinging. Makes for them, with materials. Target pictures first.
- **Leave alone:** everything else at the Landing. Its other files must come out the same, byte for byte.
- **Accept when:**
  1. The pieces put together are the whole thing to half a millimetre, and each is closed. A script checks both.
  2. From one metre, in Cycles, nobody can see where the whole one will come apart.
  3. Torn wood shows fibres and is paler inside. Broken clay shows its thickness and a dark core.
  4. Nearest levels of at most 12,000 triangles on desktop and 2,500 on a phone, for a whole thing or all its pieces.
  5. Both [gates](art-direction.md#draw-the-target-then-match-it), with the differences listed.
- **Prove it with:** `cycles_` and `engine_` pictures of each, whole, hurt and broken, beside the target, and the script's output.
- **Return:** links to those, sizes in memory and to download, and the hours it took. The hours decide how many things in the village get this.

### Slice 3: it breaks, and Dad mends it

- **Repository:** `leptoskit/rpg`. No engine change. Needs 1 and 2.
- **Goal:** he breaks the chair with a stick, and Dad makes him hold it while it is mended.
- **In scope:**
  - `crates/rpg_core`: `Blow`, materials and harm; pieces that go with the piece they were on; `[[mend]]`; `whose`, seen and heard; the two ways a quest is kept safe.
  - `crates/rpg_cli`: `rpg act … hit chair stick`, a table of blows to break everything in the place, and `rpg check` refusing a quest's thing that can be lost.
  - `crates/rpg_game`: swap the whole for its pieces. They fall with the slice 1 drawing, each on its own. Marks wait for E4, so the `hurt` look is the kinked part.
  - `content/`: the three things, hit with a stick, mend with Dad and then alone.
- **Leave alone:** walls, roofs, weapons, people who aren't at the Landing.
- **Accept when:**
  1. The table that `rpg` prints matches the one in [section 2](#what-the-blow-does).
  2. The pot holds water, weeps, then doesn't, and never goes back.
  3. Dad mends with his hands while the boy watches, without being asked, before the next part of the day is over. Out of sight, the result is the same on the same tick.
  4. After helping twice, the boy does it alone. What was mended looks mended after a save and a load.
  5. `clumsy` breaks the chair and the pot, and both quests finish. The boy's stick never breaks the stool. A man's does it in five blows, in a test.
- **Prove it with:** the same commands as slice 1, `rpg replay` of a recording where all of it happens, and a film of the blow, the break and the mending in one take.
- **Return:** that output and film, and which motions were missing. We expect three: a kick, swinging a stick down, and lashing. None [is recorded yet](motion.md).

### Slice 4: bodies that land and stay (E1)

- **Repository:** `leptoskit/leptoskit`, into `feat/rpg-engine`. Nothing in it may know about this game.
- **Goal:** a stool made of four shapes, dropped on a ground of triangles, lands, rocks and lies still.
- **Accept when:**
  1. Everything that failed in [section 1](#1-what-there-is-today) passes, as tests: the ground of triangles, the pushed box on a box, stacks of two, three and five, and 30 metres a second at a thin wall.
  2. What lies still is asleep within a second, and then costs under 1 µs.
  3. The push that tips a stool is within a quarter of the rule in [section 3](#when-it-tips), for eight shapes.
  4. 32 bodies falling on 20,000 triangles take under 0.5 ms a step on the desktop, and ten under 1 ms on the phone. Say what was measured and on what.
  5. Everything that uses `RigidBody` and `Collider` today still builds. An app without physics grows by nothing.
- **Prove it with:** the crate's tests, a bench, a film of the stool, and the size of a WebAssembly build before and after.

### After those

Each gets a full brief when the one before it has been seen.

| | Goal, and where | Art first | Accept when | Prove it with |
| --- | --- | --- | --- | --- |
| **5. It really falls** | The drawn fall becomes a body, and physics starts to send `rest`. `crates/rpg_game`, after E1 and E2 | No | Pieces scatter differently each time, and a recording still replays to the same hash. The limits in [section 9](#9-cost-and-limits) hold with `clumsy` at Home. Nothing sinks or floats | `rpg replay`, frame times on the desktop and the phone, and a film at a quarter of the speed |
| **6. The house is hurt** | Home's east and north walls and one roof. Never the west wall, which is Mum's. `crates/rpg_core`, `crates/rpg_game`, `art/blender/home_real`, after E4 | **Yes:** lattice, crumbs, the hanging strip | Five blows with a man's stick bare the lattice. A mended patch dries over a day. Rain comes through a gap, and stops when it is thatched | `rpg autoplay --all`, and `engine_` beside `cycles_` for each state |
| **7. The village minds, and mends** | Everybody's things and everybody's hours. `crates/rpg_core` and `content/` | Only where a thing breaks | After a day in which the player sleeps, everything he broke was mended by the right person at the right hour, or waits for a reason | `rpg inspect`, which gives that reason, and a day filmed at twenty times the speed |
| **8. Weapons** | The stick, spear and bow of Milestone 3 make the same `Blow`. After E3 | The weapons, which Milestone 3 needs anyway | A thrown spear stays in a stool, carries it over, and comes out with his foot on the seat. A gourd bursts | The table of blows again, now from real swings, and a film in the arena |

**The other engine work**, each in `leptoskit/leptoskit` with a test and a small example of its own, and nothing about this game:

| | Accept when |
| --- | --- |
| **E2** | A model of ten parts comes apart and goes back to still parts, with no flash, no jump and no trail behind it. Ten copies of it share their draws |
| **E3** | A rod swung at 15 metres a second through a 3 cm pole is caught on every try, at the right place, whatever the frame rate |
| **E4** | A crack stays where it was put on a part that turns. 128 marks on a desktop and 32 on a phone, inside the 0.2 ms that [step 11](engine-steps.md) has |
| **E5** | Three materials and three strengths can be told apart with the eyes shut |
| **E6** | A stumble over a walk never lifts the foot that is on the ground |

## 11. What we shouldn't build

| | Why not |
| --- | --- |
| **Houses that fall down** | See [section 5](#5-buildings). All that work ends in a heap |
| **Cutting things as the game runs** | Worse to look at, and slower |
| **Physics that decides** | Laptops and phones would disagree about what happened, and every new version would move what people saved |
| **Picking up, stacking and building with anything** | Another game. Things are carried and put down, and that is enough until he founds a village |
| **Everything breakable** | Ten things that break well and are mended beat two hundred that crumble. Each costs an artist half a day or more |
| **A repair skill, points, or a bag of materials** | He learns it because Dad showed him |
| **Fire that spreads** | A burning village is a story, and not an accident with a lamp |
| **Rewards for smashing** | No coins in pots. He would empty his own mother's kitchen |
| **Bodies thrown about for a laugh** | [Dead people are people](art-direction.md#limits-we-recommend) |
| **Rubbish that lies there for ever** | People sweep |

## 12. What is open

### What only the owner can decide

| # | Question | Recommendation, and what it costs |
| --- | --- | --- |
| 1 | **There is no chair in this village, only stools.** Do you want one? | Yes: one light chair with a high back, made of raffia ribs, by Dad's shelter. It goes over far better than a stool. About two days of art. We haven't checked that such a chair is right for this coast in 1612, and [an interesting game matters more](brief.md#decided). European chairs arrive with the ship |
| 2 | **May the boy break things on purpose, near people?** The rule is no attack button near people | Yes, with prompts on things only, never a free swing. It costs two lines for each thing somebody owns |
| 3 | **Should the stool he mends at eight come back when he is 23?** | Yes, and it takes one of the ten places in the family's record |
| 4 | **How far may a grown hero go in his own village?** | He can damage any house and ruin none. People pick up their things, then shut their doors. If you want houses that can be ruined, it belongs with the cannon in Milestone 6, at about a week of art for each kind of house |
| 5 | **May the engine take in Rapier,** a physics library by somebody else? | Yes. [We ran both](#e1-our-own-solver-or-rapier). Without it, things still go over and break, and slices 4 and 5 take several times as long |

### What we didn't check

- **Nothing here was seen in the game.** The weights, energies and shares are ours. Nobody has hit a stool with a stick and measured it.
- **No phone was measured.** The times are from a shared Linux server that was busy, so only their order of size is worth anything.
- **We ran the engine's physics by itself,** with a stand-in for the parts of `leptoskit_3d` it uses. What we say about triangles, legs and events was also read in the code.
- **Raffia chairs, leg joints, stitched calabashes and sherds as hens' dishes** are general knowledge of West Africa. None has a source for this coast yet. [Setting](research/setting.md) is where they go.
- **The days of art are guesses.** Slice 2 is there to replace them.
