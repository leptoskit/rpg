//! Changes one line of one quest file, and nothing else in it.

use std::collections::BTreeMap;
use std::fs::{self, OpenOptions};
use std::io::Write as _;
use std::path::Path;

use rpg_core::Content;
use serde::{Deserialize, Serialize};
use toml_edit::{Array, DocumentMut, InlineTable, Value};

use crate::library::read_text;
use crate::lines::{self, Author, Entry, LINES, Lines};
use crate::play::{BEGINNING, find_boredom};
use crate::script::{revision, warning};
use crate::{Library, Prologue};

/// A change to one line.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Edit {
    /// The id of the line.
    pub line: String,
    /// The new words, if they change.
    pub says: Option<String>,
    /// The new direction, if it changes. An empty one takes it away.
    pub how: Option<String>,
    /// Whose words they are now.
    pub by: Author,
    /// Whether to unlock it first.
    pub unlock: bool,
}

/// What an [`Edit`] did.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Saved {
    /// The quest file that the line is in.
    pub file: String,
    /// What the line said before.
    pub said: String,
    /// What it says now.
    pub says: String,
    /// How it is said now.
    pub how: Option<String>,
    /// What is worth another look in it.
    pub warning: Option<String>,
    /// What `docs/story/prologue.md` has to say now, if it doesn't.
    pub prologue: Option<String>,
}

/// Why nothing was changed.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case", tag = "refused", content = "why")]
pub enum Refusal {
    /// There is no such line, or the words aren't words.
    Wrong(String),
    /// It is locked.
    Locked(String),
    /// The file isn't the one that was read.
    Stale(String),
    /// `rpg check` would refuse it.
    Broken(String),
    /// A file couldn't be read or written.
    Failed(String),
}

impl Refusal {
    /// Why, in words.
    #[must_use]
    pub fn why(&self) -> &str {
        match self {
            Self::Wrong(why) | Self::Locked(why) | Self::Stale(why) | Self::Broken(why) | Self::Failed(why) => why,
        }
    }
}

/// The content, and which of its files a line is in.
struct Found {
    library: Library,
    file: String,
    line: rpg_core::Line,
}

/// Changes the words of a line, how it is said, or both.
///
/// `read` is the revision of the quest file that the change was made to. With
/// `None`, whatever is there now will do.
///
/// # Errors
///
/// It is refused, and no file has changed.
pub fn set(folder: &Path, edit: &Edit, read: Option<&str>) -> Result<Saved, Refusal> {
    let Found { library, file, line } = find(folder, &edit.line, read)?;
    let says = edit.says.as_deref().map_or(Ok(line.says.as_str()), |says| one_line("The words", says))?;
    let how = edit.how.as_deref().map_or(Ok(line.how.as_deref()), |how| one_line("The direction", how).map(Some))?;
    let how = how.filter(|how| !how.is_empty());

    if says.is_empty() {
        return Err(Refusal::Wrong(format!("{} has to say something", line.id)));
    }

    read_open_lines(folder, edit)?;

    let before = &library.files[&file];
    let after = replace(before, &line.id, says, how)
        .ok_or_else(|| Refusal::Failed(format!("{file}: {} can't be found in it", line.id)))?;
    let is_new = after != *before;
    let content = if is_new { &check(&library, &file, &after, &line)? } else { &library.content };

    // The check takes seconds, and somebody can lock a line in that time.
    let mut lines = read_open_lines(folder, edit)?;
    lines.0.insert(line.id.clone(), Entry { by: edit.by, locked: false, words: lines::hash(says) });

    if is_new {
        write(folder, &file, Some(before), &after)?;
    }

    if let Err(refusal) = write(folder, LINES, None, &lines.to_toml()) {
        if is_new {
            write(folder, &file, Some(&after), before)?;
        }

        return Err(refusal);
    }

    let new = content.line(&line.id).unwrap_or(&line);
    // Without the page nobody can tell, and `rpg check` says that it isn't there.
    let prologue = Prologue::read(folder).ok().and_then(|page| page.problem(content, new));

    Ok(Saved {
        file,
        said: line.says.clone(),
        says: new.says.clone(),
        how: new.how.clone(),
        warning: warning(&new.says),
        prologue,
    })
}

/// Who wrote each line, if this edit may change the one that it is about.
fn read_open_lines(folder: &Path, edit: &Edit) -> Result<Lines, Refusal> {
    let lines = Lines::read(folder).map_err(Refusal::Failed)?;

    if lines.0.get(&edit.line).is_some_and(|entry| entry.locked) && !edit.unlock {
        return Err(Refusal::Locked(format!(
            "{} is locked: the owner has finished with it. Unlock it first, or give --unlock",
            edit.line
        )));
    }

    Ok(lines)
}

/// Says that a line is finished, as it is now.
///
/// # Errors
///
/// It is refused, and no file has changed.
pub fn lock(folder: &Path, line: &str, read: Option<&str>) -> Result<(), Refusal> {
    let Found { line, .. } = find(folder, line, read)?;
    let mut lines = Lines::read(folder).map_err(Refusal::Failed)?;
    // Nobody has said who wrote a draft, and that is what "ai" means too.
    let by = lines.0.get(&line.id).map_or(Author::Ai, |entry| entry.by);

    lines.0.insert(line.id, Entry { by, locked: true, words: lines::hash(&line.says) });
    write(folder, LINES, None, &lines.to_toml())
}

/// Lets a line be changed again. It is still known who wrote it.
///
/// # Errors
///
/// It is refused, and no file has changed.
pub fn unlock(folder: &Path, line: &str) -> Result<(), Refusal> {
    let Found { line, .. } = find(folder, line, None)?;
    let mut lines = Lines::read(folder).map_err(Refusal::Failed)?;

    match lines.0.get_mut(&line.id) {
        Some(entry) if entry.locked => {
            entry.locked = false;
            write(folder, LINES, None, &lines.to_toml())
        }
        _ => Err(Refusal::Wrong(format!("{} isn't locked", line.id))),
    }
}

fn find(folder: &Path, id: &str, read: Option<&str>) -> Result<Found, Refusal> {
    let library = Library::open(Some(folder.to_owned())).map_err(Refusal::Failed)?;
    let line = library.content.line(id).cloned().ok_or_else(|| Refusal::Wrong(format!("there is no line {id}")))?;
    let is_in = |text: &str| text.parse::<DocumentMut>().is_ok_and(|mut quest| find_in(&mut quest, id).is_some());
    let file = library.quests().find(|(_, text)| is_in(text)).map(|(file, _)| file.to_owned());
    let file = file.ok_or_else(|| Refusal::Failed(format!("{id} isn't in any quest file")))?;

    if read.is_some_and(|read| read != revision(&library.files[&file])) {
        return Err(stale(&file));
    }

    Ok(Found { library, file, line })
}

fn stale(file: &str) -> Refusal {
    Refusal::Stale(format!("{file} has changed since it was read"))
}

/// Checks that it is one line of text, and takes the space off its ends.
fn one_line<'a>(what: &str, text: &'a str) -> Result<&'a str, Refusal> {
    let text = text.trim();

    if text.contains(char::is_control) {
        return Err(Refusal::Wrong(format!("{what} must be one line of text")));
    }

    Ok(text)
}

/// The same file with a line changed. `None` when the line isn't in it.
fn replace(text: &str, id: &str, says: &str, how: Option<&str>) -> Option<String> {
    let mut document: DocumentMut = text.parse().ok()?;
    let beat = find_in(&mut document, id)?;

    put(beat, "says", says);

    // The space before the closing bracket belongs to the last value. When a
    // value comes or goes, that is another one, and `fmt` puts it right.
    match how {
        Some(how) => put(beat, "how", how),
        None if beat.remove("how").is_some() => beat.fmt(),
        None => {}
    }

    Some(document.to_string())
}

/// Changes a value, and leaves alone one that is right already. The space round
/// it stays as it was.
fn put(beat: &mut InlineTable, key: &str, text: &str) {
    match beat.get_mut(key) {
        Some(value) if value.as_str() == Some(text) => {}
        Some(value) => {
            let decor = value.decor().clone();
            *value = text.into();
            *value.decor_mut() = decor;
        }
        None => {
            beat.insert(key, text.into());
            beat.fmt();
        }
    }
}

fn find_in<'a>(quest: &'a mut DocumentMut, id: &str) -> Option<&'a mut InlineTable> {
    let scenes = quest.get_mut("scene")?.as_array_of_tables_mut()?;

    scenes.iter_mut().find_map(|scene| find_among(scene.get_mut("beats")?.as_array_mut()?, id))
}

fn find_among<'a>(beats: &'a mut Array, id: &str) -> Option<&'a mut InlineTable> {
    beats.iter_mut().find_map(|beat| {
        let beat = beat.as_inline_table_mut()?;

        if beat.get("line").and_then(Value::as_str) == Some(id) {
            return Some(beat);
        }

        // Only a choice has options, and only a wait has a nudge.
        if beat.contains_key("options") {
            let mut options = beat.get_mut("options")?.as_array_mut()?.iter_mut();

            return options
                .find_map(|way| find_among(way.as_inline_table_mut()?.get_mut("beats")?.as_array_mut()?, id));
        }

        let turns = beat.get_mut("nudge")?.as_inline_table_mut()?.get_mut("turns")?.as_array_mut()?;

        turns.iter_mut().find_map(|turn| find_among(turn.as_array_mut()?, id))
    })
}

/// What `rpg check` has to say about new words. The names of things, and the
/// models, can't change when words do.
fn check(library: &Library, file: &str, text: &str, old: &rpg_core::Line) -> Result<Content, Refusal> {
    let mut files: BTreeMap<String, String> = library.files.clone();
    files.insert(file.to_owned(), text.to_owned());

    let content = Content::load(&files).map_err(|problems| Refusal::Broken(problems.to_string()))?;
    let new = content.line(&old.id).ok_or_else(|| Refusal::Failed(format!("{file}: {} has gone", old.id)))?;
    // A line takes as long as its words do. When that is the same, so is
    // everything after it, and there is no need to play the story again.
    let mut reworded = old.clone();
    reworded.says.clone_from(&new.says);
    reworded.how.clone_from(&new.how);

    if reworded != *new {
        let start = library.read(BEGINNING).map_err(Refusal::Failed)?;
        let mut problems = find_boredom(&content, &start);

        // It isn't to blame for what was wrong already.
        if !problems.is_empty() {
            let before = find_boredom(&library.content, &start);
            problems.retain(|problem| !before.contains(problem));
        }

        if !problems.is_empty() {
            return Err(Refusal::Broken(problems.join("\n")));
        }
    }

    Ok(content)
}

/// Writes a file in the content folder, and never anywhere else. The new text
/// goes to a second file first, so that stopping half-way never leaves half a
/// quest.
///
/// `before` is what has to be there still.
fn write(folder: &Path, file: &str, before: Option<&str>, after: &str) -> Result<(), Refusal> {
    let path = folder.join(file);
    let failed = |error: std::io::Error| Refusal::Failed(format!("{file}: {error}"));
    let root = folder.canonicalize().map_err(failed)?;
    let parent = path.parent().unwrap_or(folder).canonicalize().map_err(failed)?;

    if !parent.starts_with(&root) {
        return Err(Refusal::Failed(format!("{file} is outside the content folder")));
    }

    let unfinished = path.with_extension("toml.part");

    if unfinished.symlink_metadata().is_ok() {
        fs::remove_file(&unfinished).map_err(failed)?;
    }

    // `create_new` never follows a link to somewhere else.
    let mut part = OpenOptions::new().write(true).create_new(true).open(&unfinished).map_err(failed)?;
    part.write_all(after.as_bytes()).map_err(failed)?;
    drop(part);

    // Checking takes seconds, and somebody else can write in that time.
    if let Some(before) = before
        && read_text(&path).map_err(Refusal::Failed)? != before
    {
        fs::remove_file(&unfinished).map_err(failed)?;

        return Err(stale(file));
    }

    fs::rename(&unfinished, &path).map_err(failed)
}
