//! The simulation: a village, its people and its quests, with no graphics.
//!
//! ```text
//! content (TOML text) ──► Content ─┐
//!                                  ├─► State::step(content, actions) ──► events
//! scenario (JSON text) ─► State ───┘
//! ```
//!
//! - [`Content`] is everything that never changes while the game runs: the map,
//!   the cast and the quests.
//! - [`State`] is everything that does. It is plain data, and a saved game is
//!   only a [`Scenario`] with that data in it.
//! - [`State::step`] moves the world on by one tick. It is the only thing that
//!   changes a state.
//!
//! # The same everywhere
//!
//! The same scenario and actions must give the same state on every machine. So
//! there is no clock, random source, file or thread in this crate. Positions
//! are `f64`, and the only sums done on them are `+ - * /` and `sqrt`, which
//! give the same bits on every platform. `sin`, `powf` and friends do not, and
//! `clippy.toml` refuses them, along with maps that have no order.

mod action;
mod approach;
pub mod autoplay;
mod bodies;
mod carry;
mod change;
mod condition;
mod content;
mod copy;
mod event;
mod furniture;
mod geometry;
mod make;
mod mend;
mod near;
mod ripple;
mod scenario;
mod scene;
mod show;
mod shy;
mod solid;
mod state;
mod step;
mod verb;
mod view;
mod way;

pub use action::{Action, Going, Heading, Highlight, Pace};
pub use approach::Approach;
pub use condition::Condition;
pub use content::{
    Content, Detail, DetailException, Doing, Model, Obstacle, Patch, Person, Place, Problem, Problems, Prop, Solid,
    Spot, Thing,
};
pub use copy::Copying;
pub use event::{Event, Happened};
pub use furniture::Falling;
pub use geometry::{Shape, Vec3};
pub use make::{Make, Stands};
pub use mend::{Leg, Mending};
pub use ripple::Ripple;
pub use scenario::{History, Recorded, Recording, Scenario, VERSION};
pub use scene::Line;
pub use show::{Mark, Shown};
pub use state::{Carried, Character, Leaf, Order, Plants, Playing, Pose, State, TimeOfDay};
pub use verb::{Changed, Pressing};
pub use view::{Near, OptionView, PersonView, PlantView, Prompt, QuestView, SceneView, ThingView, View};

/// How many ticks make one second of the game.
pub const TICKS_PER_SECOND: u32 = 60;

/// The id of the player's character.
pub const HERO: &str = "hero";

/// Turns seconds from a content file or a command into ticks.
#[expect(
    clippy::cast_possible_truncation,
    clippy::cast_sign_loss,
    reason = "`as` clamps, and no time in the game is near either end"
)]
#[must_use]
pub fn ticks(seconds: f64) -> u32 {
    (seconds * f64::from(TICKS_PER_SECOND)).round() as u32
}
