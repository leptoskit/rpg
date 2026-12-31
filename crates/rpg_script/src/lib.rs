//! The quests as a script that can be read, and changed one line at a time.
//!
//! ```text
//! content/quests/*.toml ──┐
//!                         ├─► Script ──► `rpg script show`, and the studio's page
//! content/lines.toml ─────┘
//!                              Edit ──► one line of one quest file, and lines.toml
//! ```
//!
//! The words live in the quest files. Who wrote a line, and whether anybody may
//! change it, is in `content/lines.toml`, which the rules of the game never
//! read. Nothing here writes outside the content folder.

mod edit;
mod library;
mod lines;
mod play;
mod prologue;
mod script;
mod stage;

pub use edit::{Edit, Refusal, Saved, lock, set, unlock};
pub use library::{Library, NON_CONTENT, read_text};
pub use lines::{Author, Entry, LINES, Lines};
pub use play::{BEGINNING, Empty, Played, find_boredom, play, style};
pub use prologue::Prologue;
pub use script::{Fork, Line, Part, Quest, Scene, Script, Way, warning};
