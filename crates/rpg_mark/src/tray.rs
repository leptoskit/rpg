//! The marks that wait to be sent: one file each, in `out/marks/`.

use std::fs;
use std::io::ErrorKind;
use std::path::{Path, PathBuf};

use rpg_moment::mark::{Group, Mark, MarkId, Moved, group};

/// Which marks the owner put together or took apart.
const GROUPS: &str = "groups.json";

/// Where a mark goes that nobody wants. It can be fetched from there by hand.
const THROWN: &str = "thrown";

/// Where a mark goes that is on the list of issues, in a folder for each.
const SENT: &str = "sent";

/// The folder that marks wait in.
#[derive(Clone, Debug)]
pub struct Tray {
    folder: PathBuf,
}

/// What is in it.
#[derive(Clone, Debug, Default)]
pub struct Waiting {
    /// The most pressing first.
    pub groups: Vec<Group>,
    /// Files that aren't marks, and why.
    pub problems: Vec<String>,
}

impl Tray {
    /// The one beside a content folder. It needn't exist.
    #[must_use]
    pub fn beside(content: &Path) -> Self {
        Self { folder: content.join("../out/marks") }
    }

    /// Where it is.
    #[must_use]
    pub fn folder(&self) -> &Path {
        &self.folder
    }

    /// Everything that waits.
    ///
    /// # Errors
    ///
    /// The folder can't be read, or `groups.json` in it can't.
    pub fn read(&self) -> Result<Waiting, String> {
        let entries = match fs::read_dir(&self.folder) {
            Ok(entries) => entries,
            Err(error) if error.kind() == ErrorKind::NotFound => return Ok(Waiting::default()),
            Err(error) => return Err(wrong(&self.folder, &error)),
        };
        let mut marks = Vec::new();
        let mut problems = Vec::new();

        for entry in entries {
            let path = entry.map_err(|error| wrong(&self.folder, &error))?.path();
            let is_mark = path.extension().is_some_and(|extension| extension == "json")
                && path.file_name().is_some_and(|name| name != GROUPS);

            if is_mark {
                match read_mark(&path) {
                    Ok(mark) => marks.push(mark),
                    Err(problem) => problems.push(problem),
                }
            }
        }

        problems.sort();

        Ok(Waiting { groups: group(marks, &self.moved()?), problems })
    }

    /// Puts one in, or writes one again that is there.
    ///
    /// # Errors
    ///
    /// It isn't a mark that could be read again, or it can't be written.
    pub fn add(&self, mark: &Mark) -> Result<PathBuf, String> {
        mark.validate()?;
        let path = self.file(&mark.id);
        write(&path, &mark.to_json())?;

        Ok(path)
    }

    /// The one with this id.
    ///
    /// # Errors
    ///
    /// It isn't here, or it can't be read.
    pub fn mark(&self, id: &MarkId) -> Result<Mark, String> {
        let path = self.file(id);

        if path.is_file() { read_mark(&path) } else { Err(format!("no mark called {id} is waiting")) }
    }

    /// Changes what somebody said about it. Once it is sent, nobody can.
    ///
    /// # Errors
    ///
    /// It isn't here, or it can't be written.
    pub fn note(&self, id: &MarkId, note: &str) -> Result<(), String> {
        let mut mark = self.mark(id)?;
        note.trim().clone_into(&mut mark.note);

        self.add(&mark).map(drop)
    }

    /// Puts the groups that these two are in together.
    ///
    /// # Errors
    ///
    /// One of them isn't here, or they are together already.
    pub fn join(&self, id: &MarkId, with: &MarkId) -> Result<(), String> {
        let waiting = self.read()?;
        let (one, other) = (find(&waiting, id)?, find(&waiting, with)?);

        if one.id() == other.id() {
            return Err(format!("{id} and {with} are together already"));
        }

        self.place(&waiting, |moved| {
            for mark in one.marks.iter().chain(&other.marks) {
                moved.insert(mark.id.clone(), other.id().clone());
            }
        })
    }

    /// Takes one out of its group.
    ///
    /// # Errors
    ///
    /// It isn't here, or it is on its own already.
    pub fn split(&self, id: &MarkId) -> Result<(), String> {
        let waiting = self.read()?;
        let group = find(&waiting, id)?;
        let mut rest = group.marks.iter().filter(|mark| mark.id != *id).peekable();
        let name = rest.peek().map(|mark| mark.id.clone()).ok_or_else(|| format!("{id} is on its own already"))?;

        self.place(&waiting, |moved| {
            // The others are told where they belong too. Otherwise the next
            // one like them could go to either.
            for mark in rest {
                moved.insert(mark.id.clone(), name.clone());
            }

            moved.insert(id.clone(), id.clone());
        })
    }

    /// Throws one away, into a folder of its own.
    ///
    /// # Errors
    ///
    /// It isn't here, or it can't be moved.
    pub fn throw(&self, id: &MarkId) -> Result<(), String> {
        self.mark(id)?;

        self.put(id, &self.folder.join(THROWN))
    }

    /// Puts one away that is in this issue.
    pub(crate) fn sent(&self, id: &MarkId, issue: u64) -> Result<(), String> {
        self.put(id, &self.folder.join(SENT).join(issue.to_string()))
    }

    fn put(&self, id: &MarkId, folder: &Path) -> Result<(), String> {
        let from = self.file(id);
        fs::create_dir_all(folder).map_err(|error| wrong(folder, &error))?;

        fs::rename(&from, folder.join(format!("{id}.json"))).map_err(|error| wrong(&from, &error))
    }

    fn file(&self, id: &MarkId) -> PathBuf {
        self.folder.join(format!("{id}.json"))
    }

    /// Changes who belongs with whom, and forgets marks that have gone.
    fn place(&self, waiting: &Waiting, change: impl FnOnce(&mut Moved)) -> Result<(), String> {
        let mut moved = self.moved()?;
        change(&mut moved);
        moved.retain(|id, _| waiting.groups.iter().flat_map(|group| &group.marks).any(|mark| mark.id == *id));

        write(&self.folder.join(GROUPS), &serde_json::to_string_pretty(&moved).map_err(|error| error.to_string())?)
    }

    pub(crate) fn moved(&self) -> Result<Moved, String> {
        let path = self.folder.join(GROUPS);

        match fs::read_to_string(&path) {
            Ok(text) => serde_json::from_str(&text).map_err(|error| format!("{}: {error}", path.display())),
            Err(error) if error.kind() == ErrorKind::NotFound => Ok(Moved::new()),
            Err(error) => Err(wrong(&path, &error)),
        }
    }
}

fn find<'a>(waiting: &'a Waiting, id: &MarkId) -> Result<&'a Group, String> {
    let is_in = |group: &&Group| group.marks.iter().any(|mark| mark.id == *id);

    waiting.groups.iter().find(is_in).ok_or_else(|| format!("no mark called {id} is waiting"))
}

fn read_mark(path: &Path) -> Result<Mark, String> {
    let read = || {
        let mark = Mark::from_json(&fs::read_to_string(path).map_err(|error| error.to_string())?)?;

        // Everything else finds it by its name.
        if path.file_stem().is_some_and(|name| name == mark.id.as_str()) {
            Ok(mark)
        } else {
            Err(format!("the mark in it is called {}", mark.id))
        }
    };

    read().map_err(|problem: String| format!("{}: {problem}", path.display()))
}

/// Goes to a second file first, so that stopping half-way never leaves half a
/// mark.
fn write(path: &Path, text: &str) -> Result<(), String> {
    let unfinished = path.with_extension("json.part");
    let folder = path.parent().unwrap_or(path);

    fs::create_dir_all(folder).map_err(|error| wrong(folder, &error))?;
    fs::write(&unfinished, format!("{text}\n")).map_err(|error| wrong(&unfinished, &error))?;
    fs::rename(&unfinished, path).map_err(|error| wrong(path, &error))
}

fn wrong(path: &Path, error: &std::io::Error) -> String {
    format!("{}: {error}", path.display())
}
