//! The quests as a script in a browser: read them, change a line, say that it
//! is finished or that it is wrong, and sort what was marked.
//!
//! ```text
//! rpg-studio (server) ◄── ask ── the page (page, words, compare, marks)
//!      │
//!      ├─► rpg_script ─► content/quests/*.toml, content/lines.toml,
//!      │                 and the same line in docs/story/prologue.md
//!      └─► rpg_mark ───► out/marks/, and the list of issues
//! ```
//!
//! The library is both halves. `leptoskit build` compiles the page for the
//! browser, and the `rpg-studio` program is the server.

pub mod ask;
mod compare;
mod marks;
pub mod page;
#[cfg(not(target_arch = "wasm32"))]
pub mod server;
#[cfg(all(target_arch = "wasm32", feature = "csr"))]
mod web;
pub mod words;
