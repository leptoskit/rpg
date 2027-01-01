//! Everything that changes while the game runs. Plain data, and nothing hidden.

use std::collections::{BTreeMap, BTreeSet};

use serde::{Deserialize, Serialize};

use crate::{Changed, Copying, Going, HERO, Heading, Mending, Pace, Pressing, Vec3};

/// The whole world at one tick.
///
/// Fields with a default may be left out of a scenario file.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct State {
    /// The map everybody is on. The name of a file in `content/places`.
    pub place: String,
    /// The day of the story, from 1.
    pub day: u32,
    /// The light. The story sets it, not a clock.
    pub time_of_day: TimeOfDay,
    /// Everything that varies by chance varies with this.
    pub seed: u64,
    /// How many ticks have passed.
    #[serde(default)]
    pub tick: u64,
    /// Who is here.
    pub cast: BTreeMap<String, Character>,
    /// The shy leaves that are growing. Any patch left out starts whole and open.
    #[serde(default)]
    pub plants: BTreeMap<String, Plants>,
    /// Everything that is not as the content first says: moved, opened, wet.
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub things: BTreeMap<String, Changed>,
    /// The step each quest has reached. A quest that has not begun is not here.
    #[serde(default)]
    pub quests: BTreeMap<String, String>,
    /// What the world remembers.
    #[serde(default)]
    pub flags: BTreeSet<String>,
    /// Scenes that have played, and will not play again.
    #[serde(default)]
    pub scenes_done: BTreeSet<String>,
    /// The scene that is playing.
    #[serde(default)]
    pub scene: Option<Playing>,
    /// What the button is being held down on.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pressing: Option<Pressing>,
    /// Who is about to do what he just did.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub copying: Option<Copying>,
}

/// The six kinds of light in the story's day.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
#[expect(missing_docs, reason = "the names are the table in docs/story/world.md")]
pub enum TimeOfDay {
    FirstLight,
    Morning,
    HotNoon,
    Afternoon,
    GoldenHour,
    Night,
}

/// One person or animal.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Character {
    /// Where they stand. A scenario file may name a spot instead. `z` is 0 on
    /// the ground, and more on a roof.
    pub at: Vec3,
    /// The way they face, one metre long.
    #[serde(default = "south")]
    pub facing: Vec3,
    /// What they are looking at on purpose. Without it they look where they go.
    #[serde(default)]
    pub look: Option<Heading>,
    /// Where they are going now.
    #[serde(default)]
    pub going: Option<Going>,
    /// How many ticks they have stood still.
    #[serde(default)]
    pub still_ticks: u32,
    /// How many ticks something that could be moved has kept them from where they
    /// are going.
    #[serde(default, skip_serializing_if = "is_zero")]
    pub blocked_ticks: u32,
    /// What is in their hands.
    #[serde(default)]
    pub carrying: Vec<Carried>,
    /// What they have been told to do.
    #[serde(default)]
    pub order: Option<Order>,
    /// The spot an animal wanders around when it has no order.
    #[serde(default)]
    pub grazes_at: Option<String>,
    /// What they have left their place to put right.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mending: Option<Mending>,
    /// What they are sitting or standing on, until they next set off.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub sits_on: Option<String>,
    /// How often they have done each verb, by its id.
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub did: BTreeMap<String, u32>,
}

fn south() -> Vec3 {
    Vec3::new(0.0, -1.0, 0.0)
}

/// Something in somebody's hands.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Carried {
    /// The item's id.
    pub item: String,
    /// If it is a shy leaf, how it feels about that.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub plant: Option<Plants>,
    /// For how many ticks it has been run with.
    #[serde(default, skip_serializing_if = "is_zero")]
    pub run_ticks: u32,
}

impl Carried {
    pub(crate) fn new(item: &str, plant: Option<Plants>) -> Self {
        Self { item: item.to_owned(), plant, run_ticks: 0 }
    }
}

#[expect(clippy::trivially_copy_pass_by_ref, reason = "serde asks for a reference")]
fn is_zero(number: &u32) -> bool {
    *number == 0
}

/// What somebody's body does once they reach where an order sends them.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Pose {
    /// Carving wood.
    Carve,
    /// Eating.
    Eat,
    /// Painting a wall.
    Paint,
    /// Sitting down where they are.
    Sit,
    /// Leaning back against a wall.
    Lean,
    /// Holding up a hand to show it.
    LookHand,
    /// Pointing at what they are looking at.
    Point,
    /// Pulling at something that won't budge.
    Pull,
}

/// What somebody has been told to do, and why. It stands until the next order.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Order {
    /// The spots still to reach, in order.
    #[serde(default)]
    pub route: Vec<String>,
    /// How quickly.
    #[serde(default = "walk")]
    pub pace: Pace,
    /// What to look at once they are there.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub look: Option<String>,
    /// Somebody to stay close to after that.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub follow: Option<String>,
    /// What is in their hands for this order, if anything: an item or loose thing id.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub carries: Option<String>,
    /// What their body does once they are there, if not just standing.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub pose: Option<Pose>,
    /// What they would say they are doing.
    pub doing: String,
    /// What they would say if you asked why.
    pub why: String,
}

fn walk() -> Pace {
    Pace::Walk
}

/// A group of shy leaves that feel the same footsteps. A leaf in the boy's
/// hands is a group of one.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Plants {
    /// Each leaf, in the order the content lists them.
    pub leaves: Vec<Leaf>,
    /// How long nothing has moved near them.
    #[serde(default)]
    pub still_ticks: u32,
    /// Who has made them shut, and how many times.
    #[serde(default)]
    pub startled: BTreeMap<String, u32>,
}

/// How one leaf is.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Leaf {
    /// Open.
    Open,
    /// Folded shut, like a hand.
    Shut,
    /// Lifted out of the ground.
    Taken,
}

impl Plants {
    /// A group with every leaf open.
    #[must_use]
    pub fn open(count: usize) -> Self {
        Self { leaves: vec![Leaf::Open; count], still_ticks: 0, startled: BTreeMap::new() }
    }

    /// Whether any leaf is open.
    #[must_use]
    pub fn any_open(&self) -> bool {
        self.leaves.contains(&Leaf::Open)
    }

    /// Which of the leaves that will do is closest to somebody.
    pub(crate) fn nearest(&self, roots: &[Vec3], from: Vec3, will_do: impl Fn(Leaf) -> bool) -> Option<usize> {
        self.leaves
            .iter()
            .zip(roots)
            .enumerate()
            .filter(|(_, (leaf, _))| will_do(**leaf))
            .min_by(|(_, (_, one)), (_, (_, other))| from.distance(**one).total_cmp(&from.distance(**other)))
            .map(|(index, _)| index)
    }
}

impl Character {
    /// Somebody who has only just arrived.
    pub(crate) fn standing_at(at: Vec3) -> Self {
        Self {
            at,
            facing: south(),
            look: None,
            going: None,
            still_ticks: 0,
            blocked_ticks: 0,
            carrying: Vec::new(),
            order: None,
            grazes_at: None,
            mending: None,
            sits_on: None,
            did: BTreeMap::new(),
        }
    }

    /// Looks where the order says, once there is nowhere left to go.
    pub(crate) fn look_when_there(&mut self) {
        let is_there = self.order.as_ref().filter(|order| order.route.is_empty());

        self.look = is_there.and_then(|order| order.look.as_deref()).map(Heading::toward);
    }
}

/// Where a scene has got to.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Playing {
    /// The scene's id.
    pub scene: String,
    /// The line, choice or pause it is on. An id, so that a saved game still
    /// loads after a writer adds a line above it.
    pub at: String,
    /// How long this line has left. Left out, it starts from the beginning.
    #[serde(default)]
    pub ticks_left: u32,
    /// Whether the player has asked to get past this line.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub hurry: bool,
    /// The line of a list that is lit up, from 0.
    #[serde(default)]
    pub current: usize,
    /// Whether he has gone too far off, and they are waiting for him.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub away: bool,
    /// How many ticks until somebody loses patience with him, while there is
    /// reason to.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub patience: Option<u32>,
    /// How often they have, during this wait.
    #[serde(default, skip_serializing_if = "is_none_yet")]
    pub nudges: usize,
}

#[expect(clippy::trivially_copy_pass_by_ref, reason = "serde asks for a reference")]
fn is_none_yet(count: &usize) -> bool {
    *count == 0
}

impl Playing {
    pub(crate) fn new(scene: &str, at: &str, ticks_left: u32) -> Self {
        Self {
            scene: scene.to_owned(),
            at: at.to_owned(),
            ticks_left,
            hurry: false,
            current: 0,
            away: false,
            patience: None,
            nudges: 0,
        }
    }
}

impl State {
    /// The player's character.
    ///
    /// # Panics
    ///
    /// If there is none. [`crate::Scenario::parse`] refuses such a state.
    #[must_use]
    pub fn hero(&self) -> &Character {
        self.cast.get(HERO).expect("a checked state has a hero")
    }

    /// The player's character, to change.
    pub(crate) fn hero_mut(&mut self) -> &mut Character {
        self.cast.get_mut(HERO).expect("a checked state has a hero")
    }

    /// Whether the player wants this line to be over. Whoever runs the game then
    /// runs it faster than life until this is false.
    ///
    /// Time is hurried and not skipped, so that a goat sent off in the first
    /// scene has always got as far as the story needs by the end of it.
    #[must_use]
    pub fn is_hurrying(&self) -> bool {
        self.scene.as_ref().is_some_and(|playing| playing.hurry)
    }

    /// Sixteen letters that are the same for the same state, on every machine.
    ///
    /// It is FNV-1a over the state's compact JSON, so any tool can work it out
    /// from a saved game. It finds accidents, not forgeries.
    ///
    /// # Panics
    ///
    /// Never: a state is plain data, and plain data always has a JSON form.
    #[must_use]
    pub fn hash(&self) -> String {
        let json = serde_json::to_vec(self).expect("a state is plain data");

        format!("{:016x}", fnv1a(&json))
    }

    /// A number from 0 up to, but not including, `sides`.
    ///
    /// It depends only on the seed, the tick and what it is for, so a new use
    /// of chance somewhere else never changes this one.
    pub(crate) fn roll(&self, what_for: &str, sides: u32) -> u32 {
        // The last steps are SplitMix64's. FNV alone barely stirs the low bits.
        let mut mixed = fnv1a(what_for.as_bytes()) ^ self.seed.rotate_left(32) ^ self.tick;
        mixed = (mixed ^ (mixed >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        mixed = (mixed ^ (mixed >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        mixed ^= mixed >> 31;

        u32::try_from(mixed % u64::from(sides)).expect("the remainder is smaller than `sides`")
    }
}

fn fnv1a(bytes: &[u8]) -> u64 {
    bytes.iter().fold(0xcbf2_9ce4_8422_2325, |hash, byte| (hash ^ u64::from(*byte)).wrapping_mul(0x0100_0000_01b3))
}
