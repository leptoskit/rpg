//! The quests as a script in a browser: read them, change a line, and say that
//! it is finished.
//!
//! ```text
//! rpg-studio (server) ◄── ask ── the page (page, words)
//!      │
//!      └─► rpg_script ─► content/quests/*.toml, content/lines.toml,
//!                       and the same line in docs/story/prologue.md
//! ```
//!
//! The library is both halves. `leptoskit build` compiles the page for the
//! browser, and the `rpg-studio` program is the server.

pub mod ask;
pub mod page;
#[cfg(not(target_arch = "wasm32"))]
pub mod server;
#[cfg(all(target_arch = "wasm32", feature = "csr"))]
mod web;
pub mod words;
