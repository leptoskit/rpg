//! What the lines said before, out of Git.

use std::collections::BTreeMap;
use std::path::Path;
use std::process::Command;

use serde::{Deserialize, Serialize};

use crate::{Author, LINES, Library, Line, Lines, Script};

/// The lines that differ from another version of the repository.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Comparison {
    /// The version, as it was asked for.
    pub with: String,
    /// In the order they are read. Lines that have gone come last.
    pub changes: Vec<Change>,
}

/// A line that differs.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Change {
    /// Its id.
    pub line: String,
    /// What it was, unless it is new.
    pub old: Option<Words>,
    /// What it is, unless it has gone.
    pub new: Option<Words>,
}

/// What a line says, and how.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Words {
    /// The id of whoever says it.
    pub who: String,
    /// The words.
    pub says: String,
    /// How to say them.
    pub how: Option<String>,
    /// Who wrote them, if anybody has said so.
    pub by: Option<Author>,
}

/// What a line said once.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Earlier {
    /// The commit that made it say so.
    pub commit: String,
    /// What it said.
    pub words: Words,
}

/// Compares the lines with those of a branch, a tag or a commit, where the two
/// went apart. What has happened on that branch since then isn't a change that
/// was made here.
///
/// # Errors
///
/// There is no such version, or the content can't be read.
pub fn compare(library: &Library, with: &str) -> Result<Comparison, String> {
    let folder = &library.folder;
    let commit = format!("{with}^{{commit}}");
    let commit = git(folder, &["rev-parse", "--verify", "--quiet", "--end-of-options", &commit])
        .map_err(|_| format!("Git knows no version called \"{with}\""))?;
    let base = git(folder, &["merge-base", &commit, "HEAD"])
        .map_err(|_| format!("\"{with}\" and this version have nothing in common"))?;
    let mut old = lines_at(folder, &base)?;
    let script = Script::read(library, &Lines::read(folder)?)?;
    let mut changes = Vec::new();

    for line in script.lines() {
        let new = Words::from(line);
        let old = old.remove(&line.id);

        if old.as_ref().is_none_or(|old| (&old.says, &old.how) != (&new.says, &new.how)) {
            changes.push(Change { line: line.id.clone(), old, new: Some(new) });
        }
    }

    changes.extend(old.into_iter().map(|(line, old)| Change { line, old: Some(old), new: None }));

    Ok(Comparison { with: with.to_owned(), changes })
}

/// Everything a line has said that it doesn't say now, the newest first.
///
/// # Errors
///
/// Git can't be asked.
pub fn earlier(library: &Library, line: &str) -> Result<Vec<Earlier>, String> {
    let folder = &library.folder;
    let now = library.content.line(line).map(|line| (line.says.clone(), line.how.clone()));
    let touched = git(folder, &["log", "--format=%h", "-G", &format!("\"{line}\""), "--", "quests"])?;
    let mut found: Vec<Earlier> = Vec::new();

    for commit in touched.lines() {
        if let Some(words) = line_at(folder, commit, line)? {
            let is_known = |says: &str, how: &Option<String>| words.says == says && words.how == *how;
            let is_old = now.as_ref().is_none_or(|(says, how)| !is_known(says, how))
                && !found.iter().any(|earlier| is_known(&earlier.words.says, &earlier.words.how));

            if is_old {
                found.push(Earlier { commit: commit.to_owned(), words });
            }
        }
    }

    Ok(found)
}

/// The commit that a content folder is at, in seven digits or more. `"unknown"`
/// when Git doesn't know.
#[must_use]
pub fn version(folder: &Path) -> String {
    git(folder, &["rev-parse", "--short=7", "HEAD"]).unwrap_or_else(|_| "unknown".to_owned())
}

impl From<&Line> for Words {
    fn from(line: &Line) -> Self {
        Self { who: line.who.clone(), says: line.says.clone(), how: line.how.clone(), by: line.by }
    }
}

/// One line as it was at a commit, skipping quest files that don't mention it.
fn line_at(folder: &Path, commit: &str, target: &str) -> Result<Option<Words>, String> {
    let files = git(folder, &["ls-tree", "-r", "--name-only", commit, "--", "quests", LINES])?;
    let read = |file: &str| git(folder, &["show", &format!("{commit}:./{file}")]);
    let mut authors: Option<Lines> = None;

    for file in files.lines().filter(|file| file.ends_with(".toml") && *file != LINES) {
        let text = read(file)?;
        if !text.contains(target) {
            continue;
        }
        let quest: toml::Value = toml::from_str(&text).map_err(|error| format!("{commit}: {file}: {error}"))?;
        let by_map = match &authors {
            Some(loaded) => loaded,
            None => {
                let loaded = if files.lines().any(|f| f == LINES) {
                    toml::from_str(&read(LINES)?).unwrap_or_default()
                } else {
                    Lines::default()
                };
                authors.insert(loaded)
            }
        };
        if let Some(found) = find_line(&quest, target, by_map) {
            return Ok(Some(found));
        }
    }

    Ok(None)
}

fn find_line(value: &toml::Value, target: &str, authors: &Lines) -> Option<Words> {
    match value {
        toml::Value::Array(values) => values.iter().find_map(|value| find_line(value, target, authors)),
        toml::Value::Table(table) => {
            if table.get("line").and_then(toml::Value::as_str) == Some(target)
                && let Some(says) = table.get("says").and_then(toml::Value::as_str)
            {
                let who = table.get("who").and_then(toml::Value::as_str).unwrap_or_default().to_owned();
                let how = table.get("how").and_then(toml::Value::as_str).map(str::to_owned);
                let by = authors.0.get(target).map(|entry| entry.by);
                return Some(Words { who, says: says.to_owned(), how, by });
            }
            table.values().find_map(|value| find_line(value, target, authors))
        }
        _ => None,
    }
}

/// Every line of every quest, as they were at a commit.
fn lines_at(folder: &Path, commit: &str) -> Result<BTreeMap<String, Words>, String> {
    let files = git(folder, &["ls-tree", "-r", "--name-only", commit, "--", "quests", LINES])?;
    let read = |file: &str| git(folder, &["show", &format!("{commit}:./{file}")]);
    let authors = if files.lines().any(|file| file == LINES) {
        // Who wrote it is worth less than what it said, so an old format of
        // this file isn't in the way.
        toml::from_str(&read(LINES)?).unwrap_or_default()
    } else {
        Lines::default()
    };
    let mut lines = BTreeMap::new();

    for file in files.lines().filter(|file| file.ends_with(".toml") && *file != LINES) {
        let quest: toml::Value = toml::from_str(&read(file)?).map_err(|error| format!("{commit}: {file}: {error}"))?;
        collect(&quest, &authors, &mut lines);
    }

    Ok(lines)
}

/// Finds them wherever they are. An old quest can have a shape that the rules
/// don't read any more.
fn collect(value: &toml::Value, authors: &Lines, lines: &mut BTreeMap<String, Words>) {
    match value {
        toml::Value::Array(values) => values.iter().for_each(|value| collect(value, authors, lines)),
        toml::Value::Table(table) => {
            let text = |key: &str| table.get(key).and_then(toml::Value::as_str).map(str::to_owned);

            if let (Some(id), Some(says)) = (text("line"), text("says")) {
                let by = authors.0.get(&id).map(|entry| entry.by);
                lines.insert(id, Words { who: text("who").unwrap_or_default(), says, how: text("how"), by });
            }

            table.values().for_each(|value| collect(value, authors, lines));
        }
        _ => {}
    }
}

fn git(folder: &Path, arguments: &[&str]) -> Result<String, String> {
    let said = Command::new("git")
        .arg("-C")
        .arg(folder)
        .args(arguments)
        .output()
        .map_err(|error| format!("`git` can't be run: {error}"))?;

    if said.status.success() {
        String::from_utf8(said.stdout).map(|said| said.trim().to_owned()).map_err(|error| error.to_string())
    } else {
        Err(format!("`git {}` failed: {}", arguments[0], String::from_utf8_lossy(&said.stderr).trim()))
    }
}
