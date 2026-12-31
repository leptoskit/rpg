//! The quests in the order they are read: scenes, lines, choices, and what
//! happens in between.

use rpg_core::Content;
use serde::{Deserialize, Serialize};
use toml_edit::{Array, DocumentMut, InlineTable, Value};

use crate::lines::{self, Author, Lines};
use crate::{Library, stage};

/// Every quest.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Script {
    /// In the order of their files.
    pub quests: Vec<Quest>,
}

/// One quest.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Quest {
    /// Its id, such as `q2`.
    pub id: String,
    /// What it is called.
    pub title: String,
    /// Its file, inside the content folder.
    pub file: String,
    /// The hash of that file. An edit gives it back, to show which words it is
    /// a change to.
    pub revision: String,
    /// Its scenes, in the order they are written.
    pub scenes: Vec<Scene>,
}

/// One scene.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Scene {
    /// Its id.
    pub id: String,
    /// What has to be true before it plays, as the file says it.
    pub when: Vec<String>,
    /// What is in it.
    pub parts: Vec<Part>,
}

/// One thing in a scene.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Part {
    /// Somebody speaks.
    Line(Line),
    /// It goes one of several ways.
    Fork(Fork),
    /// Something happens, in plain words.
    Stage(String),
}

/// One spoken line.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Line {
    /// Its id, which is also the name of the recorded voice.
    pub id: String,
    /// The id of whoever says it.
    pub who: String,
    /// What to call them.
    pub speaker: String,
    /// The words.
    pub says: String,
    /// How to say it.
    pub how: Option<String>,
    /// Who wrote it. `None` is a draft: a machine wrote it, or we don't know
    /// who did.
    pub by: Option<Author>,
    /// Whether it is finished.
    pub locked: bool,
    /// Whether the words have changed since somebody last said who wrote them.
    pub changed: bool,
}

/// Several ways to go on, which come together again.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Fork {
    /// The id of the choice, or of the wait.
    pub id: String,
    /// What decides it.
    pub asks: String,
    /// The ways.
    pub ways: Vec<Way>,
}

/// One way that a [`Fork`] can go.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Way {
    /// What takes him there.
    pub label: String,
    /// What happens then.
    pub parts: Vec<Part>,
}

impl Script {
    /// Reads every quest.
    ///
    /// # Errors
    ///
    /// Content that has loaded can always be read, so any error is about a
    /// kind of entry that this doesn't know.
    pub fn read(library: &Library, lines: &Lines) -> Result<Self, String> {
        let reader = Reader { content: &library.content, lines };
        let quests = library.quests().map(|(file, text)| {
            let document: DocumentMut = text.parse().map_err(|error| format!("{file}: {error}"))?;

            reader.quest(file, text, &document).ok_or_else(|| format!("{file}: this can't be read as a script"))
        });

        Ok(Self { quests: quests.collect::<Result<_, _>>()? })
    }

    /// Every line, in the order it is read.
    pub fn lines(&self) -> impl Iterator<Item = &Line> {
        self.quests.iter().flat_map(Quest::lines)
    }
}

impl Quest {
    /// Every line in it, in the order it is read.
    #[must_use]
    pub fn lines(&self) -> Vec<&Line> {
        let mut lines = Vec::new();
        self.scenes.iter().for_each(|scene| collect(&scene.parts, &mut lines));

        lines
    }
}

fn collect<'a>(parts: &'a [Part], lines: &mut Vec<&'a Line>) {
    for part in parts {
        match part {
            Part::Line(line) => lines.push(line),
            Part::Fork(fork) => fork.ways.iter().for_each(|way| collect(&way.parts, lines)),
            Part::Stage(_) => {}
        }
    }
}

/// The most words that a line should have. The skill for writing them says so.
const WORDS: usize = 14;

/// What is worth another look in the words of a line, though nothing refuses it.
#[must_use]
pub fn warning(says: &str) -> Option<String> {
    let words = says.split_whitespace().count();

    (words > WORDS).then(|| format!("That is {words} words. Over {WORDS} is a lot to say at once"))
}

/// The hash of a file's text.
pub(crate) fn revision(text: &str) -> String {
    lines::digits(text, 8)
}

struct Reader<'a> {
    content: &'a Content,
    lines: &'a Lines,
}

impl Reader<'_> {
    fn quest(&self, file: &str, text: &str, document: &DocumentMut) -> Option<Quest> {
        let quest = document.get("quest")?;
        let scenes = document.get("scene")?.as_array_of_tables()?.iter().map(|scene| {
            Some(Scene {
                id: scene.get("id")?.as_str()?.to_owned(),
                when: words(scene.get("when").and_then(|when| when.as_array())),
                parts: self.parts(scene.get("beats")?.as_array()?)?,
            })
        });

        Some(Quest {
            id: quest.get("id")?.as_str()?.to_owned(),
            title: quest.get("title")?.as_str()?.to_owned(),
            file: file.to_owned(),
            revision: revision(text),
            scenes: scenes.collect::<Option<_>>()?,
        })
    }

    fn parts(&self, beats: &Array) -> Option<Vec<Part>> {
        beats.iter().map(|beat| self.part(beat.as_inline_table()?)).collect()
    }

    fn part(&self, beat: &InlineTable) -> Option<Part> {
        let text = |key: &str| beat.get(key).and_then(Value::as_str).map(str::to_owned);

        if let Some(id) = text("line") {
            let line = self.content.line(&id)?;
            let entry = self.lines.0.get(&id);

            return Some(Part::Line(Line {
                speaker: stage::capitalised(self.content.name(&line.who)),
                who: line.who.clone(),
                says: line.says.clone(),
                how: line.how.clone(),
                by: entry.map(|entry| entry.by),
                locked: entry.is_some_and(|entry| entry.locked),
                changed: entry.is_some_and(|entry| entry.words != lines::hash(&line.says)),
                id,
            }));
        }

        if let Some(id) = text("choice") {
            let options = beat.get("options")?.as_array()?.iter().map(|option| {
                let option = option.as_inline_table()?;
                let words_of_it =
                    option.get("words").and_then(Value::as_str).map(|words| format!("\u{201c}{words}\u{201d}"));

                Some(Way {
                    label: words_of_it.unwrap_or_else(|| self.looks(option)),
                    parts: self.way(option.get("beats"))?,
                })
            });

            return Some(Part::Fork(Fork { id, asks: text("prompt")?, ways: options.collect::<Option<_>>()? }));
        }

        let happens = stage::describe(self.content, beat);

        // What is said to him while he takes his time.
        if let (Some(id), Some(nudge)) = (text("wait"), beat.get("nudge").and_then(Value::as_inline_table)) {
            let turns = nudge.get("turns")?.as_array()?.iter().enumerate().map(|(nth, turn)| {
                let label = if nth == 0 { "If he takes his time" } else { "And after that" };

                Some(Way { label: label.to_owned(), parts: self.way(Some(turn))? })
            });

            return Some(Part::Fork(Fork { id, asks: happens, ways: turns.collect::<Option<_>>()? }));
        }

        Some(Part::Stage(happens))
    }

    /// An option without any beats has nothing in it.
    fn way(&self, beats: Option<&Value>) -> Option<Vec<Part>> {
        beats.map_or(Some(Vec::new()), |beats| self.parts(beats.as_array()?))
    }

    fn looks(&self, option: &InlineTable) -> String {
        let marks = words(option.get("look").and_then(Value::as_array));
        let names: Vec<&str> = marks.iter().map(|mark| self.content.name(mark)).collect();

        format!("He looks at {}", names.join(", or "))
    }
}

/// The text in a list of text.
pub(crate) fn words(list: Option<&Array>) -> Vec<String> {
    list.into_iter().flatten().filter_map(Value::as_str).map(str::to_owned).collect()
}
