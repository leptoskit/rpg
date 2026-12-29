//! What happened. Sound, pictures and tests listen to these.

use serde::{Deserialize, Serialize};

use crate::{TimeOfDay, Vec3};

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
    /// The boy did something to something. The verb is the content's own word,
    /// and says which animation to play. `is` is how the thing is now.
    Did { verb: String, on: String, is: Option<String> },
    /// He pressed the button for something that has to be held.
    Began { verb: String, on: String },
    /// He let go too soon, and it is as it was.
    LetGo { verb: String, on: String },
    /// A scene changed how something is.
    Became { on: String, is: String },
    /// The engine said where something stopped.
    CameToRest { thing: String, at: Vec3 },
    /// There is a sound, and the words for those who cannot hear it. It comes
    /// from there.
    Heard { from: String, sound: String },
    /// There is something to see, there. It is not only for those who cannot
    /// hear, but it has to be enough for them.
    Seen { at: String, sight: String },
    /// The light starts to turn into this.
    LightChanged { to: TimeOfDay },
    /// Somebody was given something to do.
    Ordered { who: String, doing: String, why: String },
    /// Somebody got where they were going.
    Arrived { who: String, at: String },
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
