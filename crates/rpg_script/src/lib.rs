//! The quests as a script that can be read, and changed one line at a time.
//!
//! ```text
//! content/quests/*.toml ──┐
//!                         ├─► Script ──► `rpg script show`, and the studio's page
//! content/lines.toml ─────┘
//!                              Edit ──► one line of one quest file, the same line
//!                                       in docs/story/prologue.md, and lines.toml
//! ```
//!
//! The words live in the quest files. Who wrote a line, and whether anybody may
//! change it, is in `content/lines.toml`, which the rules of the game never
//! read.
//!
//! Of all the files outside the content folder, only `docs/story/prologue.md`
//! beside it is ever written, and only the row of the line that changes. It
//! repeats the quests for people to read, so they are the truth, and it follows.
//! An edit changes all of these files or none.

mod edit;
mod library;
mod lines;
mod past;
mod play;
mod prologue;
mod script;
mod stage;

pub use edit::{Edit, Refusal, Saved, lock, set, unlock};
pub use library::{Library, NON_CONTENT, read_text};
pub use lines::{Author, Entry, LINES, Lines};
pub use past::{Change, Comparison, Earlier, Words, compare, earlier, version};
pub use play::{BEGINNING, Empty, Played, find_boredom, play, style};
pub use prologue::Prologue;
pub use script::{Fork, Line, Part, Quest, Scene, Script, Way, warning};
