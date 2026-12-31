//! Who wrote each line, and which ones are finished: `content/lines.toml`.

use std::collections::BTreeMap;
use std::path::Path;

use rpg_core::{Content, Line};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use toml_edit::Key;

use crate::library::read_text;

/// The file, in the content folder.
pub const LINES: &str = "lines.toml";

const HEADER: &str = "\
# Who wrote each line, and which ones are finished. `rpg script` and the studio write this file, and
# don't keep comments in it. What the fields mean is in docs/tools.md.
#
# A line that isn't here is a draft.
";

/// Whose words they are.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Author {
    /// The owner of the game wrote it.
    Owner,
    /// A machine did, or nobody knows who.
    Ai,
}

/// What is known about one line.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Entry {
    /// Who wrote the words.
    pub by: Author,
    /// Nobody changes it without being asked to.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub locked: bool,
    /// The hash of the words that this is about, and of how they are said.
    pub words: String,
}

/// Every entry, by the id of its line.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(transparent)]
pub struct Lines(pub BTreeMap<String, Entry>);

impl Lines {
    /// Reads them from a content folder. Without the file, every line is a draft.
    ///
    /// # Errors
    ///
    /// The file can't be read, or says something that means nothing.
    pub fn read(folder: &Path) -> Result<Self, String> {
        let path = folder.join(LINES);

        if !path.exists() {
            return Ok(Self::default());
        }

        toml::from_str(&read_text(&path)?).map_err(|error| format!("{LINES}: {}", error.to_string().trim_end()))
    }

    pub(crate) fn to_toml(&self) -> String {
        let mut text = HEADER.to_owned();

        for (line, Entry { by, locked, words }) in &self.0 {
            let by = match by {
                Author::Owner => "owner",
                Author::Ai => "ai",
            };
            let locked = if *locked { "locked = true\n" } else { "" };
            text.push_str(&format!("\n[{}]\nby = \"{by}\"\n{locked}words = \"{words}\"\n", Key::new(line)));
        }

        text
    }

    /// What is wrong: a locked line that has changed, and an entry for a line
    /// that isn't there.
    #[must_use]
    pub fn problems(&self, content: &Content) -> Vec<String> {
        let wrong = self.0.iter().filter_map(|(id, entry)| match content.line(id) {
            None => Some(format!("{LINES}: {id}: there is no such line")),
            Some(line) if entry.locked && entry.words != hash(line) => Some(format!(
                "{LINES}: {id} is locked, and it has changed: its words, or how they are said. Put it back, or \
                 keep it as it is now with `rpg script lock {id}`"
            )),
            Some(_) => None,
        });

        wrong.collect()
    }

    /// What isn't wrong, and is worth knowing: a line that somebody has changed
    /// without saying who.
    #[must_use]
    pub fn notes(&self, content: &Content) -> Vec<String> {
        let changed = self
            .0
            .iter()
            .filter(|(id, entry)| !entry.locked && content.line(id).is_some_and(|line| entry.words != hash(line)));

        changed.map(|(id, _)| format!("{LINES}: {id} has changed since this was written about it")).collect()
    }
}

/// What a line says and how it is said, in eight digits. They are plenty to
/// notice a change by.
pub(crate) fn hash(line: &Line) -> String {
    match &line.how {
        // Neither has more than one line of text, so this can't be read twice.
        Some(how) => digits(&format!("{}\n{how}", line.says), 4),
        None => digits(&line.says, 4),
    }
}

/// The first few bytes of a SHA-256, in hexadecimal.
pub(crate) fn digits(text: &str, bytes: usize) -> String {
    Sha256::digest(text.as_bytes()).iter().take(bytes).map(|byte| format!("{byte:02x}")).collect()
}
