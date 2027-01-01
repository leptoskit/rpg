//! What happens to a mark after it is made.
//!
//! ```text
//! the game, the studio, `rpg` ──► Tray (out/marks/*.json)
//!                                   │  group, join, split, throw away
//!                                   ▼
//!                                 Plan ── Private: is anything in it nobody else should see?
//!                                   │
//!                                   ▼
//!                                 Forge (`gh`) ──► issues, where anybody can read them
//! ```
//!
//! The list of issues is public, so nothing is sent unless a person asks for
//! it, and a [`Plan`] holds, word for word, all that would be.

mod forge;
mod post;
mod private;
mod send;
mod tray;

pub use forge::{Comment, Forge, Gh, Issue, LABEL, Label, REPOSITORY};
pub use post::{Draft, Post, read_marks};
pub use private::Private;
pub use send::{Parcel, Plan, Refused, Sent, To, Unread, plan, send};
pub use tray::{Tray, Waiting};
