# The prologue: something is taking the goats

Four days in January 1612, a little over an hour of play. The place is in [world.md](world.md) and the people are in [cast.md](cast.md).

## The shape

**The goal, from the first evening:** something is taking the goats, and no adult will say what. The boy finds out before they do. He tells nobody, because then he would have to say where he was standing. **By the time he tells the truth, it is nearly too late.**

Under that runs a quieter story: his small sister gets ill.

| | Quest | When | Teaches | It seems to be about | It is really about | Time |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **The Shy Leaf** | Day 1, afternoon | Move, look, walk or run | Medicine for the elder | Getting rid of a boy who gives away the elder's moves | 7 min |
| 2 | **The Goat on the Roof** | Day 1, golden hour | Talk, choose, listen | Two parents who may be quarrelling | A secret present, and a goat that won't come down | 11 min |
| | *Tale: The Man Who Borrowed His Face* | Night 1 | | | | 2 min |
| 3 | **Nobody Finds Afiong** | Day 2 | **Bow, then spear**: crouch, aim, let go | Hide-and-seek with a bow | A print in the mud, and a lie | 14 min |
| | *Tale: The Leopard Sends His Shadow First* | Night 2 | | | | 2 min |
| 4 | **Honey and Salt** | Day 3 | Carry, give, trade | Fetching honey for Uyai | Finding out what people want | 12 min |
| | *Tale: Is There Room?* | Night 3 | | | | 2 min |
| | **No Sound of Sweeping** | Day 4, morning | Nothing | | | 5 min |
| 5 | **Past the Old Canoe** | Day 4, dusk | Climb, hide, **run** | Saving a goat | Leaving | 15 min |

The tales are in [belief-and-medicine.md](belief-and-medicine.md#three-tales). The why of day four is in [life-and-death.md](life-and-death.md#1-the-loss-uyai).

**He uses all of it in the last quest.** Walk softly (1). Carry the words you were given (2). Look busy, keep still (3). Know what people want (4).

**No gore, and he never fights a person.** He shoots gourds and spears one fish. Near people, there is no attack button. Quests 1 to 4 can't be failed. In the chase, if the leopard reaches him, the screen cuts to black on a breath, and he is back at the last turn.

### How to read the dialogue

`ID · Speaker · line · (direction)`. Stage directions are in brackets on their own line. Branches are marked **A**, **B**, **C**, then rejoin. Lines stay under about 14 words, and nobody says the boy's name. In the [voice manifest](../research/voices.md#line-manifest-proposal), this ID is the line's `id`.

---

## Quest 1: The Shy Leaf

**Where:** Meeting Shed → Spring → Meeting Shed, 62 m each way.
**Voices:** Boy, Etebom Asuquo, Mma Nkoyo, one line from Efiong.
**Journal:** *Etebom has a bad knee. Or two. He needs a leaf from the spring.*

**How it plays.** Shy leaves fold shut, like hands, when anything comes near them fast, or touches them. Run within four metres and the whole patch closes. Stand still and it opens again after six seconds. Walk, and it stays open. A goat wanders through once and shuts everything, so nobody gets it perfect first time.

### Scene 1: the step of the Meeting Shed

*[Afternoon. Two old people, a wooden board with pits, a few dark seeds. The boy lies on his stomach with his chin on his fists. A goat chews something it shouldn't. The player can only look.]*

- `Q1-010` · **Nkoyo** · Your turn, Etebom. · (patient)
- `Q1-020` · **Etebom** · I know whose turn it is.
- `Q1-030` · **Nkoyo** · It has been your turn since that goat was young.
- `Q1-040` · **Etebom** · A good move is like a yam. You don't pull it up early.

*[Three pits glow as the player looks at them. Prompt: **Say it.** The player picks one.]*

**A, the right pit**
- `Q1-050a` · **Boy** · The big one! Take from the big one! · (can't hold it in)

**B, either wrong pit**
- `Q1-050b` · **Boy** · That one! No... wait. The big one! Take the big one!

*[Rejoin. Nkoyo calmly moves her seeds out of danger.]*

- `Q1-060` · **Nkoyo** · Thank you, small one. I hadn't seen that. · (she had)
- `Q1-070` · **Etebom** · Whose child is this? · (eyes closed)
- `Q1-080` · **Nkoyo** · Everybody's. That is the trouble.
- `Q1-090` · **Etebom** · Small one. My knee is bad today.
- `Q1-100` · **Boy** · Which knee?
- `Q1-110` · **Etebom** · ...Both. I need a leaf. From the spring.
- `Q1-120` · **Boy** · Which leaf?
- `Q1-130` · **Etebom** · The shy leaf. It shuts its hands if you rush at it.
- `Q1-140` · **Etebom** · Bring me one that is still open.
- `Q1-145` · **Nkoyo** · And come straight back. The goats are nervous today.
- `Q1-150` · **Boy** · What if it closes?
- `Q1-160` · **Etebom** · Then you rushed.
- `Q1-170` · **Nkoyo** · The spring? That is far, for a knee.
- `Q1-180` · **Etebom** · It is exactly far enough.

*[Control. The path to the spring starts behind him.]*

**If he drums on the step** while they play
- `Q1-185` · **Nkoyo** · Don't stop. He is losing count.

**If he kicks seed pods,** twice
- `Q1-187` · **Etebom** · What did that pod ever do to you?

### Scene 2: the spring

*[Cool green light. A patch of small open leaves among the ferns.]*

**First time they close**
- `Q1-200` · **Boy** · Oh! All of you?

**Again**
- `Q1-210` · **Boy** · Sorry. Sorry, sorry, sorry. · (backing away on tiptoe)

*[When the player has nearly reached a leaf at a walk, the goat strolls through the patch. Everything shuts.]*

- `Q1-220` · **Boy** · No. No! We were nearly friends!

*[Stand still. They open, one at a time. Walk in.]*

- `Q1-230` · **Boy** · It's only me. · (a whisper)

**If he floats a leaf across the pool,** it gets there, and the goat eats it.
- `Q1-235` · **Boy** · That was a *boat*.

*[He lifts one plant with the earth still round its roots, and carries it in two cupped hands.]*

- `Q1-240` · **Boy** · Small walk. No running.

### Scene 3: the way back

*[Running shuts the leaf. Standing still opens it. The player can run most of the way and wait at the end. That is clever, not cheating.]*

- `Q1-300` · **Efiong** · Small one! Since when do you *walk*? · (passing, nets on his shoulder)
- `Q1-310` · **Boy** · Since now. Don't make me laugh.

**If the leaf shuts**
- `Q1-320` · **Boy** · All right. All right. I'm standing still. See?

**If he has dragged a foot through her swept clay**
- `Q1-330` · **Nkoyo** · Somebody has put a foot in my sweeping. · (not looking at his feet)

### Scene 4: the step again

- `Q1-400` · **Nkoyo** · He is back.
- `Q1-410` · **Etebom** · So soon? · (dismay)
- `Q1-420` · **Boy** · I got it. And it's open. Look!

*[Hold still to show the leaf. It stays open.]*

- `Q1-430` · **Nkoyo** · Let me see. This is for a sore stomach. · (sniffs it)
- `Q1-435` · **Nkoyo** · I'll keep two. There is a lot of sore stomach about.
- `Q1-440` · **Nkoyo** · What is wrong with your knee, Etebom?
- `Q1-450` · **Etebom** · It has been sitting near you.
- `Q1-460` · **Nkoyo** · There is nothing wrong with your knee. It is your playing that limps.
- `Q1-470` · **Boy** · You sent me away!
- `Q1-480` · **Etebom** · I sent your mouth away. The rest of you had to go with it.
- `Q1-490` · **Etebom** · Sit. Look at the board. What do you see?

*[The player looks again. The seeds have moved and there is one good pit. It glows only when they look straight at it. Prompt: **Whisper it.**]*

- `Q1-500` · **Boy** · Take the...
- `Q1-510` · **Etebom** · Ah-ah. In my ear.

*[A whisper we can't hear. Etebom's eyebrows rise. He moves. Click, click, click, click.]*

- `Q1-520` · **Nkoyo** · ...That move is eight years old. · (after a long look at the board)
- `Q1-530` · **Etebom** · I am younger than I look.
- `Q1-540` · **Nkoyo** · Thirty years I wait for you to beat me. And you borrow it.
- `Q1-550` · **Etebom** · Small one. A good thought is like this leaf.
- `Q1-560` · **Etebom** · Run at people with it, and they close.
- `Q1-570` · **Boy** · And if I walk?
- `Q1-580` · **Etebom** · Then, sometimes, they hold still.

*[He takes one seed from the board and folds the boy's fingers round it.]*

- `Q1-590` · **Etebom** · Keep this. One seed.
- `Q1-600` · **Nkoyo** · Now the board is one short!
- `Q1-610` · **Etebom** · Yes. From today, nobody can say who won.
- `Q1-620` · **Etebom** · Go home, small one. Your mother is calling.
- `Q1-630` · **Boy** · I don't hear her.
- `Q1-640` · **Etebom** · You will.
- `Q1-650` · **Mum** · Small one! Come here! · (far off, sung more than shouted)

*[Behind him, Etebom kneels to plant the leaf beside his own step. Both knees are fine.]*

**He keeps:** one seed. **The world keeps:** the plant. **The player should half notice:** nervous goats, sore stomachs.

**The Spring matters later, and nobody says so.** He comes back here on day four to fill a small cup, and as a grown man he drinks here and [sees his whole family](generations.md#the-awakening). In the prologue it is only water. Let the pool reflect clearly, so the player has once seen the boy's face in it, and leave it at that: no glow, no music, no lingering camera, no line.

---

## Quest 2: The Goat on the Roof

**Where:** Home → Landing → Home, 51 m each way.
**Voices:** Mum, Dad, Boy, Uyai, and a goat.
**Journal:** *Eka and Ete are sending each other words about a goat. We don't have a goat.*

**How it plays.** He carries a message, and the player chooses how to say it. The boy thinks his parents are quarrelling. In fact the "goat" is a present, and Dad is late finishing it.

**Clues for a sharp player:** wood chips on Dad's knees, a shape under the net, and Uyai, who is four, says one word at a time, and is right every time.

### Speaking to Mum

*[Golden hour. The west wall glows. Mum has white paint to the elbow and doesn't turn round. Uyai sits against the wall with a painted nose.]*

- `Q2-010` · **Mum** · Stop there. Don't lean on anything.
- `Q2-020` · **Boy** · I wasn't going to.
- `Q2-030` · **Mum** · You were leaning already. Show me your hands.
- `Q2-040` · **Mum** · Is that dirt, or is that your skin?
- `Q2-050` · **Boy** · Some of it's leaf.
- `Q2-060` · **Mum** · Hold this for me. Two hands.

*[He holds the paint bowl. The player can look over the whole wall: bold white and charcoal marks in rows, half finished.]*

- `Q2-070` · **Boy** · What does it say?
- `Q2-080` · **Mum** · It says, mind your own business.
- `Q2-090` · **Boy** · That's a lot of wall, for that.
- `Q2-100` · **Mum** · You ask a lot of questions.

*[Choose one.]*

**A, "Is that one me?"**
- `Q2-110` · **Boy** · Is that one me? With the ears?
- `Q2-111` · **Mum** · That's a pot.
- `Q2-112` · **Mum** · ...It's a handsome pot. · (softer)

**B, "Is that the creek?"**
- `Q2-120` · **Boy** · Is that one the creek?
- `Q2-121` · **Mum** · It was. Now it's a road. I changed my mind.
- `Q2-122` · **Boy** · Where does it go?
- `Q2-123` · **Mum** · I haven't painted that part.

**C, "Can I do one?"**
- `Q2-130` · **Boy** · Can I do one?
- `Q2-131` · **Mum** · With those hands? Hm. With those hands. · (then, thinking, after the question)

*[Rejoin.]*

- `Q2-140` · **Mum** · Come. Give me the clean one.
- `Q2-150` · **Boy** · Neither of them's clean.
- `Q2-160` · **Mum** · Then give me the one you like best.

*[**Hold the button.** She presses his palm into the wet clay and keeps her own hand over it. Let go too soon, and she just puts it back.]*

- `Q2-170` · **Boy** · It's cold!
- `Q2-180` · **Mum** · Hold it. Hold it. There.

**If he lets go too soon**
- `Q2-181` · **Mum** · Did I say let go?

**And every time after that**
- `Q2-182` · **Mum** · The clay can wait. I can't.

*[It holds.]*

- `Q2-190` · **Mum** · Now the wall knows you.
- `Q2-200` · **Boy** · Won't the rain wash it off?
- `Q2-210` · **Mum** · The rain can try.
- `Q2-212` · **Uyai** · Me.
- `Q2-214` · **Mum** · And you. Flat hand. No, not the tongue.

*[A second print beside his, half the size.]*

*[She wipes his hand with her thumb, one finger at a time. For a moment that is all she does.]*

- `Q2-220` · **Mum** · Now. Take a word to your father.
- `Q2-230` · **Boy** · Why don't *you* go?
- `Q2-240` · **Mum** · Why did I make you legs?
- `Q2-250` · **Mum** · Tell him, the goat is still on the roof.
- `Q2-260` · **Boy** · We've got a goat on the roof?
- `Q2-270` · **Mum** · Say it just like that.
- `Q2-272` · **Uyai** · Goat. · (pointing at the trees)
- `Q2-274` · **Boy** · There isn't a goat, Uyai.

**If the player looks up first.** The roof is empty.
- `Q2-280` · **Boy** · Eka. There's no goat on the roof.
- `Q2-281` · **Mum** · I know what is on my roof.

**If he and Uyai pull faces behind her back**
- `Q2-283` · **Mum** · I can hear your faces. · (painting)

**If he makes a mark of his own on her wall.** She was holding one of his hands at the time. She paints round it, and it stays.
- `Q2-284` · **Mum** · And I saw what the other hand did.

**If he drags a foot through the swept clay by her door**
- `Q2-286` · **Mum** · I can read that one. It says, sweep me again. · (looking at the ground by the door)

*[She hands him a leaf parcel, warm.]*

- `Q2-290` · **Mum** · And give him this. He forgets to eat when he's cutting wood.
- `Q2-300` · **Boy** · Can I have some?
- `Q2-310` · **Mum** · You can have what he leaves.
- `Q2-320` · **Boy** · He never leaves any!
- `Q2-330` · **Mum** · Then sit close, and look hungry.
- `Q2-340` · **Mum** · And not past the old canoe. The tide is quick there.
- `Q2-350` · **Boy** · That's not even the way!
- `Q2-360` · **Mum** · Then it will be easy.

### On the way

*[Uyai follows him, three steps behind. Whatever he does, she does too, a moment later and not as well. Nobody ever mentions it. A hen that he chases goes up on Mum's roof. If he knocks on the hollow root, Dad's mallet answers from the Landing, and there is a net over the long thing before he gets there. If he climbs it instead, he sees Dad bent over something pale.]*

**If he climbs the root,** she stands under it with both arms up.
- `Q2-370` · **Uyai** · Up.
- `Q2-371` · **Boy** · Next year.

### Speaking to Dad

*[The Landing. Low sun on brown water. Dad sees the boy and, without hurrying, drops a net over something long.]*

- `Q2-400` · **Boy** · Ete! What's that?
- `Q2-410` · **Dad** · A net.
- `Q2-420` · **Boy** · *Under* the net.
- `Q2-430` · **Dad** · ...More net.
- `Q2-440` · **Boy** · You've got wood on your knees.
- `Q2-450` · **Dad** · So I have. · (looks down, surprised by his own knees)

**If he throws a stone at the water.** The next one skips.
- `Q2-456` · **Dad** · Lower. Then the water carries it.

**If he splashes through the shallows,** and she has had her turn
- `Q2-457` · **Dad** · Which of you is wet?
- `Q2-458` · **Uyai** · Me. · (proudly)

**If he unties Efiong's canoe.** The tide takes it, and Efiong opens his eyes at the end of the verse.
- `Q2-459` · **Efiong** · It was here. I was *singing* to it!

**If he pulls the long canoe in.** Nine metres of it, on one rope. Nothing happens until he has stopped expecting it to.
- `Q2-445` · **Dad** · It takes three men to bring that in.
- `Q2-446` · **Boy** · I did it slowly.

**If he stands a twig up where the water stops,** and the water leaves it behind
- `Q2-449` · **Dad** · Now you know which way it's going. · (looking at a twig)

**If he tips out the crabs,** and Uyai has picked one up
- `Q2-447` · **Uyai** · Mine. · (holding up one finger, with a crab on it)
- `Q2-448` · **Boy** · You haven't got him. He's got you.

**If he touches what is round Dad's stump.** Every one of these is a joke to one of them, and somebody's house or somebody's work to the other.

He rolls the short log over, and a great many legs leave.
- `Q2-441` · **Dad** · Put the roof back. Somebody lives under that.

He looks along the new paddle, the way Dad does.
- `Q2-442` · **Dad** · The other eye.

He hides in the net that is hung up to dry. From the knees down he isn't hidden.
- `Q2-443` · **Dad** · That net had feet. · (to nobody)

He slides down the canoe that has been sewn shut.
- `Q2-444` · **Dad** · That is how it split.

He sits down on the stool in front of the shelter, with his hands on his knees.
- `Q2-435` · **Dad** · That one is for guests.
- `Q2-436` · **Boy** · I'm visiting.

**If he eats what the tree dropped.** Three bush mangoes lie where the path ends. One is ripe, one landed on its nose, and one is green.
- `Q2-451` · **Dad** · Keep the stone. The stone is the good part.
- `Q2-452` · **Boy** · Who says?
- `Q2-453` · **Dad** · Your mother's soup.

He bites the green one.
- `Q2-454` · **Dad** · That one was for next week.

He gives one to Uyai.
- `Q2-465` · **Uyai** · It's got hair. · (with her mouth full)
- `Q2-466` · **Boy** · So have you.

He gives one to Dad.
- `Q2-467` · **Dad** · What did you do?
- `Q2-468` · **Boy** · Nothing.
- `Q2-469` · **Dad** · Then I'll keep it until I find out.

*[Give him the parcel.]*

**If he ran with it,** Dad opens it first.
- `Q2-455` · **Dad** · This was a fish, when she gave it to you?

*[Rejoin.]*

- `Q2-460` · **Dad** · Did she send a word with it?

*[Choose how to carry it.]*

**A, exactly**
- `Q2-470` · **Boy** · She said, the goat is still on the roof.

**B, make it nicer**
- `Q2-480` · **Boy** · She said hello. And... something about a goat.
- `Q2-481` · **Dad** · Carry the words she gave you. Not the ones you like.
- `Q2-482` · **Boy** · ...The goat is still on the roof.

**C, ask him**
- `Q2-490` · **Boy** · Are you and Eka quarrelling?
- `Q2-491` · **Dad** · Who says so?
- `Q2-492` · **Boy** · She won't walk here. You won't walk there.
- `Q2-493` · **Dad** · Hm. No. We are not quarrelling. What did she say? · (nearly a smile, before the question)
- `Q2-494` · **Boy** · The goat is still on the roof.

*[Rejoin.]*

- `Q2-500` · **Dad** · Ah. That goat.
- `Q2-510` · **Boy** · There *isn't* a goat!
- `Q2-520` · **Dad** · Tell her, the goat needs one more day.
- `Q2-530` · **Boy** · To do what?
- `Q2-540` · **Dad** · To come down.

*[He pats the log beside him. The player sits. The camera is free, and nothing is happening. That is the point.]*

- `Q2-550` · **Dad** · Sit. What can you hear?

*[Turn to find sounds. A kingfisher. Efiong, singing off key. And, from the south, something low. The scene moves on when the player faces the low sound.]*

- `Q2-560` · **Boy** · Something big. It's breathing. Over there.
- `Q2-570` · **Dad** · That's the sea.
- `Q2-580` · **Boy** · Have you been on it?
- `Q2-590` · **Dad** · ...I've been near it.
- `Q2-600` · **Boy** · What's it like?
- `Q2-610` · **Dad** · It doesn't listen. A creek will listen.
- `Q2-620` · **Dad** · You don't go past the old canoe. That surf takes grown men.
- `Q2-630` · **Boy** · I know.
- `Q2-640` · **Dad** · You say that like someone who knows. · (looks at him)

*[The boy studies his feet. Dad lets him.]*

- `Q2-650` · **Dad** · Say your names for me.
- `Q2-660` · **Boy** · Now?
- `Q2-670` · **Dad** · While I eat.
- `Q2-680` · **Boy** · I'm the son of Inyang. Inyang, son of Etim. Etim, son of Edet. · (sing-song, fast)
- `Q2-690` · **Boy** · Edet, son of... son of...
- `Q2-700` · **Boy** · Don't tell me!
- `Q2-710` · **Dad** · I said nothing.

*[Choose the fourth name: **Udo**, **Nyong**, **Umo**.]*

**Right**
- `Q2-720` · **Boy** · Nyong!

**Wrong, either one**
- `Q2-730` · **Boy** · Udo? · / · `Q2-731` · Umo?
- `Q2-732` · **Dad** · That was his dog.
- `Q2-733` · **Boy** · Nyong! It's Nyong!

*[Rejoin.]*

- `Q2-740` · **Dad** · Nyong. The one who went away and came back.
- `Q2-750` · **Boy** · Where did he go?
- `Q2-760` · **Dad** · Nobody asked. They were too busy being glad.
- `Q2-770` · **Boy** · Nyong, son of Esien. Esien, son of Ekpenyong. Ekpenyong, son of Eyo.
- `Q2-780` · **Boy** · And Eyo stopped here, because the sun was on it.
- `Q2-790` · **Dad** · Good. If you are ever lost, say those.
- `Q2-800` · **Dad** · Somebody will know one of them.

*[He looks into the empty parcel, then finds one piece of fish he has "missed", and passes it over.]*

- `Q2-810` · **Dad** · Go on. One more day. Just like that.

### Back to Mum

**If he threw the wood curls in the air,** and she sat down in the rest
- `Q2-895` · **Mum** · There is wood in your sister's hair. · (painting)
- `Q2-896` · **Boy** · It was there before.

*[Rejoin.]*

- `Q2-900` · **Boy** · He said, the goat needs one more day.
- `Q2-910` · **Mum** · One more day! It was one more day *yesterday*!
- `Q2-920` · **Boy** · Eka. *What goat?*
- `Q2-930` · **Mum** · What goat, he says. What goat.

*[A bleat. They both look up, slowly. The goat from Quest 1 is standing on the roof.]*

- `Q2-940` · **Boy** · ...That goat?
- `Q2-950` · **Mum** · ...Yes. That goat. · (a long pause, and great dignity)
- `Q2-955` · **Uyai** · *Goat.* · (to her brother, kindly)
- `Q2-960` · **Mum** · GET OFF MY ROOF!

**If there is a hen up there as well**
- `Q2-965` · **Mum** · And the *hen*!

*[It doesn't. Mum claps. Dad comes home and pulls. It would rather fall than come down. It is staring at the trees.]*

- `Q2-970` · **Uyai** · Cat. · (pointing at the same place)
- `Q2-980` · **Boy** · We haven't got a cat.

*[Nobody else heard her. The light goes. The birds have stopped.]*

**Journal:** *There are two goats. One is a secret. One is on the roof and won't come down. I don't know why.*
**The world keeps:** two handprints. **The game remembers:** how he carried the message. People say later that he is a boy who "brings your words whole", or one who "brings them with sauce".

---

## Quest 3: Nobody Finds Afiong

**Where:** Farm Edge, the whole village, then the Landing. **Voices:** Afiong, Uko, Boy, Mma Adiaha, Etebom, Dad.

**Seems to be:** hide-and-seek, with a bow. Each hider hangs a gourd near where they hide. Find the gourd, hit it with an arrow, and they're caught.

**The bow.** Small, light, made for birds. The arrows are palm-rib, with blunt ends wrapped in fibre. It belongs to Uko.

### 1. Learning it

Three gourds on yam stakes at the Farm Edge. **Crouch, draw, breathe, let go.** Hold too long and his arm shakes. The third gourd is swinging.

- **Uko** · It's my bow. I'm only resting it.
- **Afiong** · You shot your own foot.
- **Uko** · It was a *blunt* one!
- **Afiong** · Don't shoot where it is. Shoot where it's going to be.

### 2. Looking

Uyai plays too. She stands in the middle of the Square with her hands over her eyes. *The rule is that nobody can see her.* Uko takes a moment to find. He is behind a post, eating, with his gourd at his elbow. Afiong can't be found at all. The player reads signs: birds lift where someone has gone to ground, a swinging mat has just been touched, wet footprints dry as you watch.

The birds lead to the old canoe, and then stop. **Two steps past it, in the mud, is a print as wide as his hand.** Afiong doesn't have feet like that. When he turns round, Etebom is standing there.

- **Etebom** · Not past the old canoe.
- **Boy** · Why?
- **Etebom** · Because I said so. What did you see?
- **Boy** · ...Nothing.
- **Etebom** · Hm. Then you have nothing to tell. · (and he waits until the boy has gone first)

**The lie matters.** Tonight the men will hunt on the north side, by the farms, because nobody has told them otherwise.

### 3. The twist

She isn't hiding. The gourd is on her head, full of water, and she has walked past him three times with the women. The player will have seen her.

- **Afiong** · I wasn't hiding. You weren't looking.
- **Boy** · That's not fair! You were *working*!
- **Afiong** · Nobody looks at someone who's working.
- **Uko** · I'd have looked. If you'd been carrying food.
- **Boy** · I can't shoot that. It's on your head.
- **Afiong** · No. You can't.

*[She lifts it down, sets it on a post, walks ten steps and doesn't look back.]*

- **Afiong** · *Now* you can.

One arrow. The gourd bursts beautifully. A silence.

- **Adiaha** · Is that my GOURD? · (from two compounds away)

**Now they really hide.** Pick up a basket, fall in behind somebody, and cross the Square under Aunt Adiaha's eye. Match their pace and nobody turns round. *This is the skill that gets him on to the ship.*

### 4. The goat comes down

Golden hour, at the Landing. Dad lifts the net. It is a **fish spear**, cut to the boy's height, with one of Mum's marks on the shaft. A canoe will follow, *after the rains*.

- **Boy** · It's a *stick*. · (then he sees the point) It's a SPEAR!
- **Dad** · It's for fish. Only fish.

*[Knee-deep, warm water, low sun. **Stand still, aim, thrust.** The first try always misses.]*

- **Boy** · It moved!
- **Dad** · The water moved it. Aim under what you see.
- **Boy** · Why does the water lie?
- **Dad** · It doesn't. You are only looking from up here.

*[He hits one. A thread of blood in the water, and gone. He looks at that for longer than he looks at the fish.]*

- **Boy** · It's looking at me.
- **Dad** · Yes. · (he lets that be the whole answer)

*[Dad opens the door of the woven trap beside them. The falling tide has left it full.]*

- **Boy** · You didn't even *do* anything!
- **Dad** · The creek did it. I only shut the door.

That is his first machine. Dad carries Uyai home asleep on his shoulder. She is hot, and nobody thinks much of it.

---

## Quest 4: Honey and Salt

**Where:** the Market, now loud. **Voices:** Mma Nkoyo, Mma Adiaha, a potter, a yam farmer, a honey man, Efiong, Boy.

**Seems to be:** fetching honey. Uyai has been sick all night. Mma Nkoyo needs honey, to get the bitter leaf down her. Aunt Adiaha gives him a cup of salt to buy it with. The honey man doesn't want salt.

**How it plays.** Talk, listen, carry, give, swap. Each person says what they *want*, not what they'll *pay*. Trading up by price works, slowly.

**The twist.** The best trade needs no salt. The potter has cracked pots and nowhere to dry fish. The yam farmer has a dry shed and nothing to carry seed yams in. They complain about each other's kind of person, ten steps apart. **Introduce them.** The yam farmer is the honey man's brother-in-law. The boy walks away with honey, a full cup of salt, and two people who owe him a favour.

- **Adiaha** · That's my own salt. You've brought me back my own salt.
- **Boy** · I didn't need it.
- **Adiaha** · ...Sister! What have you been *feeding* this child?

It is the first lesson of the strategy game, two hours before the player knows there is one.

**Under it.** Efiong is at the next mat, selling his good knife and his best wrapper, cheerfully and for far too little. He leaves today, west, with an Ozuren trader, to work off his father's debt. The player may buy back the knife and give it to him. Nothing keeps him here, and the game doesn't point that out.

- **Efiong** · Two rains! Then I'm back, fat, and too good for you all.
- **Boy** · Where is it, the place?
- **Efiong** · West! · (too bright) You can't miss it.

**The bedside.** He stands by her mat with the honey in one hand and the salt in the other. Mma Nkoyo takes the honey. **She doesn't look at the salt. Nobody does. Don't let the camera.** Uyai swallows, and makes a face, and that evening she sits up.

*[Etebom tells "Is There Room?".]*

- **Uyai** · Again.

*[He tells it again.]*

---

## No Sound of Sweeping

**Not a quest.** Morning of day four. No music, no journal, no prompt except to walk. About five minutes.

*[He wakes. It is light. Something is missing, and it takes a moment to know what. Every morning of the game has begun with Mum's broom.]*

*[The broom is against the wall. The mat is down over the inner door. Dad sits outside it with a small piece of wood in his hand. He isn't carving.]*

- `NS-010` · **Dad** · Come here. · (and then nothing)

*[The player can sit with him for as long as they like.]*

*[He fetches the water, because it is morning. At the spring he fills the big pot, and then the small cup. He looks at the cup. The player decides when to go.]*

*[Women are coming in from every path with food. Nobody asks what is needed. Uko is standing in the road.]*

- `NS-020` · **Uko** · My mother says I should say something. I don't know what it is.
- `NS-030` · **Boy** · No.
- `NS-040` · **Uko** · I brought you half. · (a yam, with a bite out of it)

*[Mum, at the wall, paint dry on her hands. Aunt Adiaha beside her.]*

- `NS-050` · **Adiaha** · Somebody did this. Somebody looked at that child.
- `NS-060` · **Mum** · No. She was ill. Leave me that.

*[Mma Nkoyo on the step, washing one bowl, over and over. She has a cord across her knees.]*

- `NS-070` · **Boy** · You gave her the leaf.
- `NS-080` · **Nkoyo** · I did.
- `NS-090` · **Boy** · It was open. I walked.
- `NS-100` · **Nkoyo** · You did it right. So did I. · (she lets him look at her)
- `NS-110` · **Nkoyo** · One knot for each child. Two, if they stayed.
- `NS-120` · **Boy** · Why did those ones stay?
- `NS-130` · **Nkoyo** · I don't know. I have asked everyone I can ask.

*[**Hold the button** to run the cord through his fingers. He counts under his breath. It is a long cord. The last knot is new.]*

*[The adults go out together. The children stay. From a roof, for the first time in three days, the goat comes down by itself, looks for somebody, and lies down in her place against the wall.]*

---

## Quest 5: Past the Old Canoe

**Where:** the Square → Old Canoe → Root Tunnel → the Crossing → the Beach → the ship.
**Voices:** Boy, Uko, Etebom, sailors in Portuguese.

**Seems to be:** saving a goat.

1. **The rope.** Dusk. The goat's rope is broken, and it has gone south. The men are north, with their spears, on the wrong side. Uko has gone after it alone. "She liked it," he told his sister. He was crying. He didn't take his bow.
2. **The words you were given.** Etebom is on his stool. This time the player gets one line, and it is the true one.
   - **Boy** · I saw a foot. In the mud. Past the canoe. I said nothing, and it wasn't nothing.
   - **Etebom** · ...No. It never is. · (he is already standing, and there is nothing wrong with his knees) Fetch your father.

   Fetching Dad is right, and too slow. The player can call out as he passes, and then has to choose the south path. **There is no other way to finish the sentence.**
3. **The shy leaf.** Uko is on top of the old canoe, holding the goat. Something is lying along a branch. **Walk. Don't run.** Slow and steady, past it, with the button barely pressed. He passes his spear up to Uko, who has nothing. *So now he has nothing.*
4. **The goat sneezes.** The leopard looks at the only thing on the ground. He runs, and he runs **away from the village**, because Uko can't.
5. **The chase, ninety seconds.** We hardly see it: a gap in the birdsong, a weight on a branch, a cough. Roots to duck and climb. In the tunnel he is small and it isn't. At the Crossing the tide is already coming in. Knee, waist, chest. He turns round on the far side. It is walking up and down on the other bank, looking at the water. **It has all night. So does the tide.**
6. **The fire.** He can't go back. Ahead, over the ridge: a light, a mast, voices. Men with red, peeling faces, rolling the last barrels. One sings, badly, just like Efiong. They look tired and a bit silly, not like monsters. He is shaking. He wants to be near a fire, and he doesn't want to be seen. *Nobody looks at someone who's working.* He picks up the smallest cask, and falls in.
7. **The gun.** Behind the ridge, the cough again. It has found another way over. One man lifts a long iron tube with a glowing cord, and fires into the dark. It is the loudest thing the boy has ever heard. Everybody runs for the boat. So does he. There is a heap of sailcloth. **The player presses the button to hide.** He puts his hands over his eyes, *because then nobody can see you.* The boat moves.
8. **The ship.** Dark, tar, chickens. An orange rolls against his foot, and he holds on to it. Below, a long low empty space, and iron rings bolted along a beam. He puts a finger through one. *He wonders what they tie down.* Nobody tells him.
9. **The rail.** A great rattle, and the floor leans. The player runs up. The beach is already small. There are torches, and men dragging up canoes. They came round by the creek mouth, as fast as anyone ever has. In front of them all, up to his waist in the surf, somebody small is holding up a spear.
10. **The names.** *If you are ever lost, say those.* One press for each, called across the water. This time he gets the fourth one right. After the seventh, there is one more press.
    - **Boy** · And Uyai.

    The sea doesn't listen.
11. **A voice behind him**, in Portuguese, with no subtitle, neither kind nor cruel:

> *E tu, de onde saíste?*

*[Black. The wall, at night. Two small handprints, still damp.]*

**On choice.** He hid from a leopard in a boat. That is all he chose. An eight-year-old can't consent to the rest, and the game must never say "you wanted this". At the return, someone will. Let the player answer.

**The pair.** He meets a leopard again at twenty-three. See [the leopard, twice](world.md#the-leopard-twice).

*For the translator: "And you, where did you come out of?" Check it for a sailor of about 1612.*

---

## What the simulation must remember

| Flag | Set in | Used later |
| --- | --- | --- |
| `elder_seed` | Q1 | Kept through Lisbon. The missing seed on the board |
| `shy_leaf_planted` | Q1 | Overgrown at the return |
| `handprints` | Q2 | The wall |
| `message_style`: exact, kind, asked | Q2 | His reputation, as adults remember it |
| `fourth_name_first_try` | Q2 | How the names go in Q5; the return |
| `seen_afiong_early` | Q3 | Afiong's respect |
| `spear_with_uko` | Q5, always | Uko returns it. The grip and timing return in the first real fight |
| `saw_print` | Q3, always | He admits it in Q5. Etebom remembers |
| `market_introduction` | Q4 | Two families who speak up for him at the return |
| `efiong_knife` | Q4 | How he is identified, years later |
| `orange` | Q5 | The first thing the crew ask about. Later, scurvy |

## Before recording

1. A native speaker from Akwa Ibom or Cross River reads every line aloud and changes what sounds wrong. **Ask first about "No Sound of Sweeping"**: who may see what, and whether children stay behind.
2. Record all of Q1 with scratch voices, and play it. If the "eight years old" line doesn't get a laugh, fix the pause before the words.
3. Test the shy leaf, the bow and the spear with a controller, a keyboard and a thumb.
4. Nothing may depend on hearing alone. The sea, the broom and the leopard each need something to see as well.
5. Offer a content note before day four, and a way to skip to dusk.
