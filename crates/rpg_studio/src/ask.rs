//! What the page can ask of the server.

use serde::{Deserialize, Serialize};

/// Where the script is, from the page's own address. `GET` reads it, and `POST`
/// takes an [`Ask`].
pub const SCRIPT: &str = "api/script";

/// One thing to do. The owner is the only one here, so every edit is theirs.
///
/// A `revision` is the [`rpg_script::Quest::revision`] of what they were looking at.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case", deny_unknown_fields)]
pub enum Ask {
    /// Change the words of a line, and how it is said.
    Save {
        /// Its id.
        line: String,
        /// The new words.
        says: String,
        /// The new direction, or nothing.
        how: String,
        /// Of its quest.
        revision: String,
    },
    /// Say that a line is finished.
    Lock {
        /// Its id.
        line: String,
        /// Of its quest.
        revision: String,
    },
    /// Let a line be changed again.
    Unlock {
        /// Its id.
        line: String,
    },
}
