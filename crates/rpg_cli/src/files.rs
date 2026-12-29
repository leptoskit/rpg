//! Finds and reads the content folder, scenarios and saved games.

use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use rpg_core::{Content, Scenario};

/// Where the scenarios are, inside the content folder.
const SCENARIOS: &str = "scenarios";

/// The content folder, and what is in it.
pub(crate) struct Library {
    pub(crate) folder: PathBuf,
    pub(crate) content: Content,
}

impl Library {
    /// Opens the folder that was asked for, or the nearest `content` folder at
    /// or above the working directory.
    pub(crate) fn open(asked_for: Option<PathBuf>) -> Result<Self, String> {
        let folder = match asked_for {
            Some(folder) => folder,
            None => find_folder()?,
        };
        let mut files = BTreeMap::new();
        read_toml(&folder, &folder, &mut files)?;

        let content = Content::load(&files).map_err(|problems| problems.to_string())?;

        Ok(Self { folder, content })
    }

    /// The name and file of every scenario that comes with the game.
    pub(crate) fn scenarios(&self) -> Result<BTreeMap<String, PathBuf>, String> {
        let entries = list(&self.folder.join(SCENARIOS))?;
        let is_scenario = |path: &PathBuf| path.extension().is_some_and(|extension| extension == "json");

        Ok(entries
            .into_iter()
            .filter(is_scenario)
            .filter_map(|path| Some((path.file_stem()?.to_str()?.to_owned(), path)))
            .collect())
    }

    /// Reads a scenario by name, or a saved game by path.
    pub(crate) fn read(&self, name: &str) -> Result<Scenario, String> {
        let shipped = self.folder.join(SCENARIOS).join(format!("{name}.json"));
        let path = if shipped.is_file() { shipped } else { PathBuf::from(name) };

        self.read_file(&path)
    }

    pub(crate) fn read_file(&self, path: &Path) -> Result<Scenario, String> {
        let text = read_text(path)?;

        Scenario::parse(&path.display().to_string(), &text, &self.content).map_err(|problems| problems.to_string())
    }
}

pub(crate) fn read_text(path: &Path) -> Result<String, String> {
    fs::read_to_string(path).map_err(|error| format!("{}: {error}", path.display()))
}

/// Writes a saved game, making its folder if need be. It goes to a second file
/// first, so that stopping half-way never leaves half a game.
pub(crate) fn write(path: &Path, scenario: &Scenario) -> Result<(), String> {
    let wrong = |error: std::io::Error| format!("{}: {error}", path.display());
    let unfinished = path.with_extension("json.part");

    if let Some(folder) = path.parent() {
        fs::create_dir_all(folder).map_err(wrong)?;
    }

    fs::write(&unfinished, scenario.to_json() + "\n").map_err(wrong)?;
    fs::rename(&unfinished, path).map_err(wrong)
}

fn find_folder() -> Result<PathBuf, String> {
    let here = std::env::current_dir().map_err(|error| error.to_string())?;
    let found = here.ancestors().map(|folder| folder.join("content")).find(|folder| folder.join("cast.toml").is_file());

    found.ok_or_else(|| "there is no content folder here or above. Say where it is with --content".to_owned())
}

/// Collects every TOML file under a folder, by its path inside `root`.
fn read_toml(root: &Path, folder: &Path, files: &mut BTreeMap<String, String>) -> Result<(), String> {
    for path in list(folder)? {
        if path.is_dir() {
            read_toml(root, &path, files)?;
        } else if path.extension().is_some_and(|extension| extension == "toml") {
            let inside = path.strip_prefix(root).unwrap_or(&path);
            let name: Vec<_> = inside.iter().map(|part| part.to_string_lossy()).collect();

            files.insert(name.join("/"), read_text(&path)?);
        }
    }

    Ok(())
}

fn list(folder: &Path) -> Result<Vec<PathBuf>, String> {
    let wrong = |error: std::io::Error| format!("{}: {error}", folder.display());
    let entries = fs::read_dir(folder).map_err(wrong)?;

    entries.map(|entry| entry.map(|entry| entry.path()).map_err(wrong)).collect()
}
