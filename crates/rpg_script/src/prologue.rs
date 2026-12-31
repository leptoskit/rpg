//! The same lines, as `docs/story/prologue.md` has them.
//!
//! The quests are the truth. The page is where people read them as a story, and
//! holds every line a second time, so something has to notice when the two
//! disagree.

use std::path::Path;

use rpg_core::{Content, Line};

use crate::library::read_text;

/// The page, from the content folder.
const PAGE: &str = "../docs/story/prologue.md";
/// The same page, for people.
const NAME: &str = "docs/story/prologue.md";

/// The spoken lines of the page.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Prologue(Vec<Row>);

/// ``- `Q2-450` · **Dad** · So I have. · (looks down, surprised by his own knees)``
#[derive(Clone, Debug, PartialEq, Eq)]
struct Row {
    /// Where it is on the page.
    number: usize,
    id: String,
    speaker: String,
    says: String,
    how: How,
}

#[derive(Clone, Debug, PartialEq, Eq)]
enum How {
    /// At the end, or not at all, as in the quests.
    Said(Option<String>),
    /// In the middle of the line, where only a page can put it. The quests say
    /// the same in other words.
    Between,
}

impl Prologue {
    /// Reads the page that belongs to a content folder.
    ///
    /// # Errors
    ///
    /// The page isn't there.
    pub fn read(folder: &Path) -> Result<Self, String> {
        read_text(&folder.join(PAGE)).map(|text| Self::parse(&text))
    }

    fn parse(text: &str) -> Self {
        Self(text.lines().enumerate().flat_map(|(index, line)| read_rows(index + 1, line)).collect())
    }

    /// Every line that the page and the quests don't agree about.
    #[must_use]
    pub fn problems(&self, content: &Content) -> Vec<String> {
        let mut problems: Vec<String> = content.lines().filter_map(|line| self.problem(content, line)).collect();

        // The page is ahead of the quests, so only the quests that are written
        // can be missing something.
        let quest = |id: &str| id.split_once('-').map(|(quest, _)| quest.to_owned());
        let is_written = |id: &str| content.lines().any(|line| quest(&line.id) == quest(id));
        let extra = self.0.iter().filter(|row| content.line(&row.id).is_none() && is_written(&row.id));
        problems.extend(extra.map(|row| format!("{NAME}:{}: no quest has {}", row.number, row.id)));

        problems
    }

    /// What the page has wrong about one line, and what it should say instead.
    #[must_use]
    pub fn problem(&self, content: &Content, line: &Line) -> Option<String> {
        let name = content.name(&line.who);
        let Some(row) = self.0.iter().find(|row| row.id == line.id) else {
            return Some(format!("{NAME} doesn't have {}: {}", line.id, words(&line.says, line.how.as_deref())));
        };

        // "Boy" is the boy, and "Nkoyo" is Mma Nkoyo.
        let is_the_speaker = name.split(' ').any(|word| word.eq_ignore_ascii_case(&row.speaker));
        let is_said_so = match &row.how {
            How::Said(how) => *how == line.how,
            How::Between => true,
        };

        if is_the_speaker && is_said_so && row.says == line.says {
            return None;
        }

        let theirs = match &row.how {
            How::Said(how) => words(&row.says, how.as_deref()),
            How::Between => row.says.clone(),
        };

        Some(format!(
            "{NAME}:{}: {} is {}: {theirs}\n    In the quests it is {name}: {}",
            row.number,
            line.id,
            row.speaker,
            words(&line.says, line.how.as_deref())
        ))
    }
}

/// The words and the direction, as the page writes them.
fn words(says: &str, how: Option<&str>) -> String {
    how.map_or_else(|| says.to_owned(), |how| format!("{says} · ({how})"))
}

/// The spoken lines in one line of the page: one, none, or two that are said by
/// the same person at different times, with a `/` between them.
fn read_rows(number: usize, line: &str) -> Vec<Row> {
    let mut rows: Vec<Row> = Vec::new();
    let Some(line) = line.strip_prefix("- `") else {
        return rows;
    };
    let Some((first, rest)) = line.split_once("` · **") else {
        return rows;
    };
    let Some((speaker, rest)) = rest.split_once("** · ") else {
        return rows;
    };
    let row = |id: &str| Row {
        number,
        id: id.to_owned(),
        speaker: speaker.to_owned(),
        says: String::new(),
        how: How::Said(None),
    };
    let mut now = row(first);

    for part in rest.split(" · ") {
        if part == "/" {
            continue;
        }

        if let Some(id) = part.strip_prefix('`').and_then(|part| part.strip_suffix('`')) {
            rows.push(std::mem::replace(&mut now, row(id)));
        } else if let Some((how, more)) = part.strip_prefix('(').and_then(|part| part.split_once(')')) {
            now.how = if more.is_empty() { How::Said(Some(how.to_owned())) } else { How::Between };
            now.says.push_str(more);
        } else {
            now.says.push_str(part);
        }
    }

    rows.push(now);
    rows
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(line: &str) -> Vec<(String, String, How)> {
        read_rows(1, line).into_iter().map(|row| (row.id, row.says, row.how)).collect()
    }

    #[test]
    fn it_reads_every_way_that_the_page_writes_a_line() {
        let said = |how: Option<&str>| How::Said(how.map(str::to_owned));
        let line = |id: &str, says: &str, how: How| (id.to_owned(), says.to_owned(), how);

        assert_eq!(row("- `Q2-410` · **Dad** · A net."), [line("Q2-410", "A net.", said(None))]);
        assert_eq!(
            row("- `Q2-112` · **Mum** · ...It's a handsome pot. · (softer)"),
            [line("Q2-112", "...It's a handsome pot.", said(Some("softer")))]
        );
        assert_eq!(
            row("- `Q2-131` · **Mum** · With those hands? · (then, thinking) Hm. With those hands."),
            [line("Q2-131", "With those hands? Hm. With those hands.", How::Between)]
        );
        assert_eq!(
            row("- `Q2-730` · **Boy** · Udo? · / · `Q2-731` · Umo?"),
            [line("Q2-730", "Udo?", said(None)), line("Q2-731", "Umo?", said(None))]
        );
        assert_eq!(row("- **Uyai** follows him."), []);
    }
}
