//! What the page can ask of the server, and what comes back.

use rpg_moment::mark::{Group, MarkId};
use rpg_script::{Comparison, Saved, Script};
use serde::{Deserialize, Serialize};

/// Where everything is, from the page's own address. `GET` reads [`Papers`],
/// and `POST` takes an [`Ask`].
pub const DESK: &str = "api/desk";

/// Everything that is on the page.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Papers {
    /// The quests.
    pub script: Script,
    /// The lines that differ from another version, if it was started with one.
    pub compared: Option<Comparison>,
    /// The marks that wait, the most pressing first.
    pub marks: Vec<Group>,
    /// Files among them that aren't marks, and why.
    pub problems: Vec<String>,
    /// Whether it was started with leave to make a mark public.
    pub sends: bool,
}

/// One thing to do. The owner is the only one here, so every edit is theirs,
/// and so is every mark.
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
    /// Make a line say what it says in the version that this is compared with.
    PutBack {
        /// Its id.
        line: String,
        /// Of its quest.
        revision: String,
    },
    /// Mark a line, because its words are wrong.
    Dislike {
        /// Its id.
        line: String,
        /// What is wrong with it, or nothing.
        note: String,
    },
    /// Change what is said about a mark.
    Note {
        /// Its id.
        mark: MarkId,
        /// The new words, or nothing.
        note: String,
    },
    /// Put the groups of two marks together.
    Join {
        /// The id of one.
        mark: MarkId,
        /// The id of the other.
        with: MarkId,
    },
    /// Take a mark out of its group.
    Split {
        /// Its id.
        mark: MarkId,
    },
    /// Throw a mark away.
    Throw {
        /// Its id.
        mark: MarkId,
    },
    /// Say, word for word, what sending the group of a mark would make public.
    Preview {
        /// Its id.
        mark: MarkId,
    },
    /// Send that group, for anybody to read.
    Send {
        /// Its id.
        mark: MarkId,
        /// The [`Preview::digest`] of what the owner has read.
        digest: String,
    },
}

/// What has been done.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Answer {
    /// It is done, and there is nothing to add.
    Done,
    /// A line was saved.
    Saved(Saved),
    /// This would be sent.
    Preview(Preview),
    /// It is in this issue.
    Sent(u64),
}

/// All that sending a group would make public. With no [`posts`](Self::posts),
/// it is in an issue already, and is only put away.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Preview {
    /// The mark that was asked about.
    pub mark: MarkId,
    /// The issue that it would go under, or is in. Without one, it is a new
    /// issue.
    pub issue: Option<u64>,
    /// The title, if it is a new issue.
    pub title: Option<String>,
    /// Its labels.
    pub labels: Vec<String>,
    /// The issue, and then the comments under it.
    pub posts: Vec<String>,
    /// Changes when any of this does.
    pub digest: String,
}

impl Ask {
    /// The id of the line or the mark that it is about.
    #[must_use]
    pub fn about(&self) -> &str {
        match self {
            Self::Save { line, .. }
            | Self::Lock { line, .. }
            | Self::Unlock { line }
            | Self::PutBack { line, .. }
            | Self::Dislike { line, .. } => line,
            Self::Note { mark, .. }
            | Self::Join { mark, .. }
            | Self::Split { mark }
            | Self::Throw { mark }
            | Self::Preview { mark }
            | Self::Send { mark, .. } => mark.as_str(),
        }
    }
}
