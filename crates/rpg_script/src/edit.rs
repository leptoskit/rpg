//! Changes one line of one quest file, and the row of the page that has the same
//! line. Nothing else in either.

use std::collections::BTreeMap;
use std::fs::{self, OpenOptions};
use std::io::Write as _;
use std::path::{Path, PathBuf};

use rpg_core::Content;
use serde::{Deserialize, Serialize};
use toml_edit::{Array, DocumentMut, InlineTable, Value};

use crate::library::read_text;
use crate::lines::{self, Author, Entry, LINES, Lines};
use crate::play::{BEGINNING, find_boredom};
use crate::script::{revision, warning};
use crate::{Library, Prologue, prologue};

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
    /// The row of `docs/story/prologue.md` that says so too, if it had to
    /// change.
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
    let new = reword(&line, says, how);
    let mut files = Vec::new();
    let mut prologue = None;

    if after != *before {
        // The check takes seconds, so this is asked first.
        let page = Prologue::read(folder).map_err(Refusal::Failed)?;
        let rewritten = page.rewrite(&library.content, &line, &new).map_err(Refusal::Broken)?;

        check(&library, &file, &after, &line)?;
        prologue = page.place(&line.id);
        files.push(New::inside(folder, &file, Some(before), after));
        files.push(New::inside(&folder.join(prologue::ROOT), prologue::NAME, Some(page.text()), rewritten));
    }

    // The check takes seconds, and somebody can lock a line in that time.
    let mut lines = read_open_lines(folder, edit)?;
    lines.0.insert(line.id.clone(), Entry { by: edit.by, locked: false, words: lines::hash(&new) });
    files.push(New::inside(folder, LINES, None, lines.to_toml()));
    write(&files)?;

    Ok(Saved { said: line.says.clone(), warning: warning(&new.says), says: new.says, how: new.how, prologue, file })
}

/// The same line with other words. It doesn't say how long they take.
fn reword(line: &rpg_core::Line, says: &str, how: Option<&str>) -> rpg_core::Line {
    let mut line = line.clone();
    says.clone_into(&mut line.says);
    line.how = how.map(str::to_owned);

    line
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

    let words = lines::hash(&line);

    lines.0.insert(line.id, Entry { by, locked: true, words });
    write_lines(folder, &lines)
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
            write_lines(folder, &lines)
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
fn check(library: &Library, file: &str, text: &str, old: &rpg_core::Line) -> Result<(), Refusal> {
    let mut files: BTreeMap<String, String> = library.files.clone();
    files.insert(file.to_owned(), text.to_owned());

    let content = Content::load(&files).map_err(|problems| Refusal::Broken(problems.to_string()))?;
    let new = content.line(&old.id).ok_or_else(|| Refusal::Failed(format!("{file}: {} has gone", old.id)))?;
    // A line takes as long as its words do. When that is the same, so is
    // everything after it, and there is no need to play the story again.
    if reword(old, &new.says, new.how.as_deref()) != *new {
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

    Ok(())
}

fn write_lines(folder: &Path, lines: &Lines) -> Result<(), Refusal> {
    write(&[New::inside(folder, LINES, None, lines.to_toml())])
}

/// What a file has to say from now on.
struct New {
    /// The folder that it must not leave.
    root: PathBuf,
    /// Where it is in there.
    file: String,
    /// What has to be there still. Without it, whatever is there will do, and
    /// it can't be put back.
    before: Option<String>,
    after: String,
}

/// Writes all of the files or none of them. One that can't be put back goes
/// last.
///
/// Each new text goes to a second file first, so that stopping half-way never
/// leaves half a quest, and so that nearly everything that can go wrong does so
/// before anything has changed.
fn write(files: &[New]) -> Result<(), Refusal> {
    let mut parts = Vec::new();
    let done = files
        .iter()
        .try_for_each(|new| {
            parts.push(new.prepare()?);

            Ok(())
        })
        // Checking takes seconds, and somebody else can write in that time.
        .and_then(|()| files.iter().try_for_each(New::is_expected))
        .and_then(|()| {
            for (nth, (new, part)) in files.iter().zip(&parts).enumerate() {
                if let Err(refusal) = part.keep(&new.file) {
                    return Err(put_back(&files[..nth], refusal));
                }
            }

            Ok(())
        });

    if done.is_err() {
        for part in &parts {
            // It may have been used already. If it can't be removed, the next
            // edit does it.
            let _ = fs::remove_file(&part.unfinished);
        }
    }

    done
}

/// Puts back what was written before something went wrong.
fn put_back(written: &[New], refusal: Refusal) -> Refusal {
    let undo = |new: &New| -> Result<(), Refusal> {
        let Some(before) = &new.before else {
            return Err(Refusal::Failed(format!("{} can't be put back", new.file)));
        };
        let old = New::inside(&new.root, &new.file, Some(&new.after), before.clone());
        let part = old.prepare()?;
        old.is_expected()?;

        part.keep(&old.file)
    };
    let stuck: Vec<String> = written
        .iter()
        .filter_map(|new| undo(new).err().map(|why| format!("{} has changed all the same: {}", new.file, why.why())))
        .collect();

    if stuck.is_empty() { refusal } else { Refusal::Failed(format!("{}. {}", refusal.why(), stuck.join(". "))) }
}

/// A new text that is written, and isn't used yet.
struct Part {
    unfinished: PathBuf,
    path: PathBuf,
}

impl Part {
    fn keep(&self, file: &str) -> Result<(), Refusal> {
        fs::rename(&self.unfinished, &self.path).map_err(|error| Refusal::Failed(format!("{file}: {error}")))
    }
}

impl New {
    fn inside(root: &Path, file: &str, before: Option<&str>, after: String) -> Self {
        Self { root: root.to_owned(), file: file.to_owned(), before: before.map(str::to_owned), after }
    }

    /// Writes the text beside the file. It never leaves the folder: what is on
    /// the way there can't be a link.
    fn prepare(&self) -> Result<Part, Refusal> {
        let file = &self.file;
        let failed = |error: std::io::Error| Refusal::Failed(format!("{file}: {error}"));
        let inside = Path::new(file);
        let way = inside.parent().unwrap_or(Path::new(""));
        let expected = self.root.canonicalize().map_err(failed)?.join(way);
        let parent = self.root.join(way).canonicalize().map_err(failed)?;

        if parent != expected {
            return Err(Refusal::Failed(format!("{file} is outside its folder: there is a link on the way")));
        }

        let path = parent.join(inside.file_name().unwrap_or_default());
        let mut name = path.clone().into_os_string();
        name.push(".part");
        let unfinished = PathBuf::from(name);

        if unfinished.symlink_metadata().is_ok() {
            fs::remove_file(&unfinished).map_err(failed)?;
        }

        // `create_new` never follows a link to somewhere else.
        let mut part = OpenOptions::new().write(true).create_new(true).open(&unfinished).map_err(failed)?;
        let written = Part { unfinished, path };

        if let Err(error) = part.write_all(self.after.as_bytes()) {
            let _ = fs::remove_file(&written.unfinished);

            return Err(failed(error));
        }

        Ok(written)
    }

    /// Whether the file still says what it said.
    fn is_expected(&self) -> Result<(), Refusal> {
        match &self.before {
            Some(before) if read_text(&self.root.join(&self.file)).map_err(Refusal::Failed)? != *before => {
                Err(stale(&self.file))
            }
            _ => Ok(()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Everything is ready, and then the last file can't be replaced.
    #[test]
    fn what_was_written_is_put_back() {
        let folder = std::env::temp_dir().join(format!("rpg_script_put_back_{}", std::process::id()));
        fs::create_dir_all(folder.join("c")).expect("a folder where a file should go");
        fs::write(folder.join("a"), "old a").expect("a file");
        fs::write(folder.join("b"), "old b").expect("a file");
        let new = |file, before| New::inside(&folder, file, before, format!("new {file}"));

        let refused = write(&[new("a", Some("old a")), new("b", Some("old b")), new("c", None)]);
        let mut left: Vec<_> = fs::read_dir(&folder)
            .expect("the folder")
            .map(|entry| entry.expect("a file").file_name().into_string().expect("a name"))
            .collect();
        left.sort();
        let text = |file| fs::read_to_string(folder.join(file)).expect("a file");
        let (a, b) = (text("a"), text("b"));

        write(&[new("a", Some("old a")), new("b", Some("old b"))]).expect("nothing is in the way");
        let stale = write(&[new("b", Some("new b")), new("a", Some("old a"))]);
        let written = [text("a"), text("b")];
        fs::remove_dir_all(&folder).expect("our own folder");

        assert!(matches!(&refused, Err(Refusal::Failed(why)) if why.starts_with("c: ")), "{refused:?}");
        assert_eq!((a.as_str(), b.as_str()), ("old a", "old b"));
        assert_eq!(left, ["a", "b", "c"]);
        assert!(matches!(stale, Err(Refusal::Stale(_))), "{stale:?}");
        assert_eq!(written, ["new a", "new b"]);
    }
}
