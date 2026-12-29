//! Finds and reads the content folder and the scenarios in it.
//!
//! `rpg_cli` does the same and keeps it to itself. `rpg_core` may not read files.

use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use rpg_core::{Content, Recording, Scenario};

/// The content folder, and what is in it.
pub(crate) struct Library {
    folder: PathBuf,
    pub(crate) content: Content,
}

impl Library {
    /// Opens the folder that was asked for, or the nearest `content` here or above.
    pub(crate) fn open(asked_for: Option<PathBuf>) -> Result<Self, String> {
        let folder = match asked_for {
            Some(folder) => folder,
            None => find()?,
        };
        let mut files = BTreeMap::new();
        collect(&folder, "", &mut files)?;
        let content = Content::load(&files).map_err(|problems| problems.to_string())?;
        Ok(Self { folder, content })
    }

    /// A scenario by its name, or a saved game by its path.
    pub(crate) fn scenario(&self, name: &str) -> Result<Scenario, String> {
        let shipped = self.folder.join("scenarios").join(format!("{name}.json"));
        let path = if shipped.is_file() { shipped } else { PathBuf::from(name) };
        Scenario::parse(&path.display().to_string(), &read(&path)?, &self.content)
            .map_err(|problems| problems.to_string())
    }
}

/// What somebody did, as `rpg record` prints it.
pub(crate) fn recording(path: &Path) -> Result<Recording, String> {
    serde_json::from_str(&read(path)?).map_err(|error| format!("{}: {error}", path.display()))
}

fn find() -> Result<PathBuf, String> {
    let here = std::env::current_dir().map_err(|error| error.to_string())?;
    let found = here.ancestors().map(|folder| folder.join("content")).find(|folder| folder.join("cast.toml").is_file());
    found.ok_or_else(|| "there is no content folder here or above. Say where it is with --content".to_owned())
}

/// Every TOML file, by its path in the content folder.
fn collect(folder: &Path, inside: &str, files: &mut BTreeMap<String, String>) -> Result<(), String> {
    let wrong = |error: std::io::Error| format!("{}: {error}", folder.display());

    for entry in fs::read_dir(folder).map_err(wrong)? {
        let path = entry.map_err(wrong)?.path();
        let name = path.file_name().unwrap_or_default().to_string_lossy();

        if path.is_dir() {
            collect(&path, &format!("{inside}{name}/"), files)?;
        } else if name.ends_with(".toml") {
            files.insert(format!("{inside}{name}"), read(&path)?);
        }
    }

    Ok(())
}

fn read(path: &Path) -> Result<String, String> {
    fs::read_to_string(path).map_err(|error| format!("{}: {error}", path.display()))
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    pub(crate) fn library() -> Library {
        let folder = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content");
        Library::open(Some(folder)).expect("the content is whole")
    }

    pub(crate) fn content() -> Content {
        library().content
    }
}
