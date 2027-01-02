//! Finds and reads the content folder.

use std::collections::{BTreeMap, VecDeque};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::{LazyLock, Mutex};

use rpg_core::{Content, Scenario};
use sha2::{Digest, Sha256};

use crate::LINES;

const CONTENT_CACHE_CAPACITY: usize = 16;

type ContentCacheEntry = ([u8; 32], Content);

static CONTENT_CACHE: LazyLock<Mutex<VecDeque<ContentCacheEntry>>> =
    LazyLock::new(|| Mutex::new(VecDeque::with_capacity(CONTENT_CACHE_CAPACITY)));

pub(crate) fn files_digest(files: &BTreeMap<String, String>) -> [u8; 32] {
    let mut hasher = Sha256::new();
    for (path, text) in files {
        hasher.update(path.as_bytes());
        hasher.update([0]);
        hasher.update(text.as_bytes());
        hasher.update([0]);
    }
    hasher.finalize().into()
}

pub(crate) fn load_content(files: &BTreeMap<String, String>) -> Result<Content, String> {
    let key = files_digest(files);
    if let Ok(cache) = CONTENT_CACHE.lock()
        && let Some((_, cached)) = cache.iter().rev().find(|(k, _)| *k == key)
    {
        return Ok(cached.clone());
    }

    let content = Content::load(files).map_err(|problems| problems.to_string())?;
    if let Ok(mut cache) = CONTENT_CACHE.lock()
        && !cache.iter().any(|(k, _)| *k == key)
    {
        if cache.len() >= CONTENT_CACHE_CAPACITY {
            cache.pop_front();
        }
        cache.push_back((key, content.clone()));
    }
    Ok(content)
}

/// Where the scenarios are, inside the content folder.
const SCENARIOS: &str = "scenarios";

/// TOML files under `content/` that belong to tooling rather than `rpg_core`'s rules.
/// Every loader that reads `content/` whole skips these before calling [`Content::load`].
pub const NON_CONTENT: &[&str] = &[LINES];

/// The content folder, and what is in it.
#[derive(Debug)]
pub struct Library {
    /// Where it is.
    pub folder: PathBuf,
    /// The text of each file that the rules read, by its path in the folder.
    pub files: BTreeMap<String, String>,
    /// What they say.
    pub content: Content,
}

impl Library {
    /// Opens the folder that was asked for, or the nearest `content` folder at
    /// or above the working directory.
    ///
    /// # Errors
    ///
    /// There is no such folder, a file in it can't be read, or the content is
    /// broken.
    pub fn open(asked_for: Option<PathBuf>) -> Result<Self, String> {
        let folder = match asked_for {
            Some(folder) => folder,
            None => find_folder()?,
        };
        let mut files = BTreeMap::new();
        read_toml(&folder, &folder, &mut files)?;
        for file in NON_CONTENT {
            files.remove(*file);
        }

        let content = load_content(&files)?;

        Ok(Self { folder, files, content })
    }

    /// The name and file of every scenario that comes with the game.
    ///
    /// # Errors
    ///
    /// Their folder can't be read.
    pub fn scenarios(&self) -> Result<BTreeMap<String, PathBuf>, String> {
        let entries = list(&self.folder.join(SCENARIOS))?;
        let is_scenario = |path: &PathBuf| path.extension().is_some_and(|extension| extension == "json");

        Ok(entries
            .into_iter()
            .filter(is_scenario)
            .filter_map(|path| Some((path.file_stem()?.to_str()?.to_owned(), path)))
            .collect())
    }

    /// Reads a scenario by name, or a saved game by path.
    ///
    /// # Errors
    ///
    /// There is no such file, or something in it is wrong.
    pub fn read(&self, name: &str) -> Result<Scenario, String> {
        let shipped = self.folder.join(SCENARIOS).join(format!("{name}.json"));
        let path = if shipped.is_file() { shipped } else { PathBuf::from(name) };

        self.read_file(&path)
    }

    /// Reads a saved game.
    ///
    /// # Errors
    ///
    /// There is no such file, or something in it is wrong.
    pub fn read_file(&self, path: &Path) -> Result<Scenario, String> {
        let text = read_text(path)?;

        Scenario::parse(&path.display().to_string(), &text, &self.content).map_err(|problems| problems.to_string())
    }

    /// The quest files, in order.
    pub(crate) fn quests(&self) -> impl Iterator<Item = (&str, &str)> {
        self.files
            .iter()
            .filter(|(file, _)| file.starts_with("quests/"))
            .map(|(file, text)| (file.as_str(), text.as_str()))
    }
}

/// Reads a file, or says which one couldn't be read.
///
/// # Errors
///
/// It isn't there, or isn't text.
pub fn read_text(path: &Path) -> Result<String, String> {
    fs::read_to_string(path).map_err(|error| format!("{}: {error}", path.display()))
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

#[cfg(test)]
mod tests {
    use super::*;

    fn copy_dir(src: &Path, dst: &Path) {
        fs::create_dir_all(dst).expect("mkdir");
        for entry in fs::read_dir(src).expect("read dir") {
            let entry = entry.expect("entry");
            let from = entry.path();
            let to = dst.join(entry.file_name());
            if from.is_dir() {
                copy_dir(&from, &to);
            } else {
                fs::copy(&from, &to).expect("copy");
            }
        }
    }

    #[test]
    fn skips_non_content_files_and_refuses_unknown_toml() {
        let dir = std::env::temp_dir().join(format!("rpg-script-non-content-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        copy_dir(&Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content"), &dir);

        fs::write(dir.join(LINES), "[Q2-310]\nby = \"owner\"\nlocked = true\nwords = \"77d0c1e2\"\n")
            .expect("write lines.toml");
        let library = Library::open(Some(dir.clone())).expect("content folder with lines.toml must load");
        assert!(!library.files.contains_key(LINES));

        fs::write(dir.join("unexpected.toml"), "a = 1\n").expect("write unknown toml");
        let err = Library::open(Some(dir.clone())).expect_err("unknown toml must still be refused");
        assert!(err.contains("unexpected.toml"), "{err}");

        let _ = fs::remove_dir_all(&dir);
    }
}
