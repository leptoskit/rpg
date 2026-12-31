//! Draws a place with the game's own renderer.
//!
//! This is the one reader of `look.json`. `rpg-look` puts what it draws beside
//! the target, and the game walks about in it, so the light, the sky and the
//! exposure are the same in both.

mod cli;
mod files;
mod label;
mod look;
mod nodes;
mod open;
mod place;
mod shot;
mod stage;
mod time;
mod water;

pub use cli::{Size, main, nearest_art};
pub use label::Pen;
pub use look::{MaterialKind, Trunk};
pub use place::{Place, read_model};
pub use shot::must_be_named;
pub use stage::SHADOWS;
