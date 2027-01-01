//! What happened. Sound, pictures and tests listen to these.

use serde::{Deserialize, Serialize};

use crate::{HERO, TimeOfDay, Vec3};

/// One thing that happened during a tick.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(tag = "event", rename_all = "snake_case")]
#[expect(missing_docs, reason = "the variants say it, and every field is an id from the content")]
pub enum Event {
    /// The player asked for something that cannot be done now.
    Refused { action: String, why: String },
    /// Somebody began to speak.
    Said { line: String, who: String },
    /// A scene began.
    SceneStarted { scene: String },
    /// A scene ran to its end, and will not play again.
    SceneEnded { scene: String },
    /// He has gone out of earshot, so they stop after this line and wait for him.
    SceneBroken { scene: String },
    /// He is back, and they go on from where they were.
    SceneResumed { scene: String },
    /// The player has to pick one of these.
    ChoiceOffered { choice: String, prompt: String, options: Vec<String> },
    /// The player picked.
    Chose { choice: String, picked: String },
    /// A quest reached a step.
    QuestStep { quest: String, step: String },
    /// The world will remember this.
    Remembered { flag: String },
    /// The boy has something new in his hands.
    Gained { item: String },
    /// The boy no longer has it.
    Lost { item: String },
    /// Something fast came near, or something touched them, and they folded.
    LeavesShut { plant: String, by: String },
    /// One shy leaf opened again.
    LeafOpened { plant: String },
    /// Somebody did something to something: the boy, or whoever copies him. The
    /// verb is the content's own word, and says which animation to play. `is` is
    /// how the thing is now, and `at` is where it was done.
    Did {
        #[serde(default = "the_boy")]
        who: String,
        verb: String,
        on: String,
        is: Option<String>,
        #[serde(default)]
        at: Vec3,
    },
    /// He pressed the button for something that has to be held.
    Began { verb: String, on: String },
    /// He let go too soon, and it is as it was.
    LetGo { verb: String, on: String },
    /// A scene, or time, changed how something is. `at` is where it is now.
    Became {
        on: String,
        is: String,
        #[serde(default)]
        at: Vec3,
    },
    /// He was up on something, and has jumped off it.
    JumpedDown { who: String, from: String },
    /// Something that was carried, thrown, kicked, rolling or falling has stopped here.
    CameToRest { thing: String, at: Vec3 },
    /// Somebody pushes it, or something fell on it, and it scrapes along the
    /// ground. Only the start of it is an event: the thing is where the state says
    /// for as long as it is pushed. Somebody who moves it out of their way says
    /// this too. `by` is a person or a thing.
    Slid { thing: String, from: Vec3, at: Vec3, by: Option<String> },
    /// It is on its way over, and lands after this many `seconds`. It stood at
    /// `from`, and the middle of it will lie at `at`, `way` from its feet to its
    /// top. What happens when it lands comes then, as another event.
    WentOver { thing: String, from: Vec3, at: Vec3, way: Vec3, seconds: f64, by: Option<String> },
    /// Somebody has set it up again, where it lay.
    StoodUp { thing: String, at: Vec3, by: Option<String> },
    /// There is a sound, and the words for those who cannot hear it. It comes
    /// from there.
    Heard { from: String, sound: String },
    /// There is something to see, there. It is not only for those who cannot
    /// hear, but it has to be enough for them.
    Seen { at: String, sight: String },
    /// Something has touched the water, or will after this many `seconds`. The
    /// ring is `radius` metres from its middle to its edge. `speed` is metres a
    /// second, up, and less than 0 for something going in. `velocity` is metres a
    /// second, east and north.
    Rippled { at: Vec3, radius: f64, speed: f64, velocity: [f64; 2], seconds: f64 },
    /// The light starts to turn into this.
    LightChanged { to: TimeOfDay },
    /// Somebody was given something to do.
    Ordered { who: String, doing: String, why: String },
    /// Somebody got where they were going.
    Arrived { who: String, at: String },
}

/// Until he had a follower, nobody else did anything.
fn the_boy() -> String {
    HERO.to_owned()
}

/// An event, and the tick it happened on.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Happened {
    /// The tick.
    pub tick: u64,
    /// The event.
    #[serde(flatten)]
    pub event: Event,
}
