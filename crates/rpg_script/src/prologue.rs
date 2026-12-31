//! The same lines, as `docs/story/prologue.md` has them.
//!
//! The quests are the truth. The page is where people read them as a story, and
//! holds every line a second time. So a line that changes in a quest changes here
//! too, and something has to notice when the two disagree.

use std::ops::Range;
use std::path::Path;

use rpg_core::{Content, Line};

use crate::library::read_text;

/// What the page is in, from the content folder.
pub(crate) const ROOT: &str = "..";
/// The page, from there.
pub(crate) const NAME: &str = "docs/story/prologue.md";

/// The page, and the spoken lines in it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Prologue {
    text: String,
    rows: Vec<Row>,
}

/// ``- `Q2-450` · **Dad** · So I have. · (looks down, surprised by his own knees)``
#[derive(Clone, Debug, PartialEq, Eq)]
struct Row {
    /// Where it is on the page.
    number: usize,
    id: String,
    speaker: String,
    says: String,
    how: How,
    /// Where the words and the direction are in the text.
    at: Range<usize>,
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
        read_text(&folder.join(ROOT).join(NAME)).map(Self::parse)
    }

    fn parse(text: String) -> Self {
        let mut rows = Vec::new();
        let mut start = 0;

        for (index, line) in text.split_inclusive('\n').enumerate() {
            rows.extend(read_rows(index + 1, start, line.trim_end_matches(['\n', '\r'])));
            start += line.len();
        }

        Self { text, rows }
    }

    pub(crate) fn text(&self) -> &str {
        &self.text
    }

    /// Where a line is on the page, for people.
    pub(crate) fn place(&self, id: &str) -> Option<String> {
        self.rows.iter().find(|row| row.id == id).map(|row| format!("{NAME}:{}", row.number))
    }

    /// The page with one line changed, as the quests have it now.
    ///
    /// It only touches a row that says what the quests said until now. Any
    /// other holds somebody's words that are nowhere else.
    ///
    /// # Errors
    ///
    /// The row isn't there, or nobody but a person can write it. It says which
    /// row that is, and what it has to say.
    pub(crate) fn rewrite(&self, content: &Content, old: &Line, new: &Line) -> Result<String, String> {
        let mut rows = self.rows.iter().filter(|row| row.id == old.id);
        let Some(row) = rows.next() else {
            return Err(format!("{NAME} has no row for {}, so it can't be changed there too", old.id));
        };
        let place = format!("{NAME}:{}", row.number);

        if let Some(again) = rows.next() {
            return Err(format!("{} is on the page twice, at {place} and {NAME}:{}", old.id, again.number));
        }

        if let Some(problem) = self.problem(content, old) {
            return Err(format!("The page and the quests have to agree about {} before it changes. {problem}", old.id));
        }

        if row.how == How::Between {
            return Err(format!(
                "{place}: {} has its direction in the middle of its words, and only a person can say where it goes now. \
                 Write the row like the others first: {}",
                old.id,
                words(&old.says, old.how.as_deref())
            ));
        }

        let words = words(&new.says, new.how.as_deref());
        let page = Self::parse([&self.text[..row.at.start], &words, &self.text[row.at.end..]].concat());
        // Words that look like a part of the row would be read as one.
        let is_the_same = |(before, after): (&Row, &Row)| {
            before.id == after.id && (before.id == old.id || (&before.says, &before.how) == (&after.says, &after.how))
        };
        let is_read_back = page.problem(content, new).is_none()
            && page.rows.len() == self.rows.len()
            && self.rows.iter().zip(&page.rows).all(is_the_same);

        if is_read_back {
            Ok(page.text)
        } else {
            Err(format!(
                "{place} can't hold these words, because a part of them would be read as something else: {words}"
            ))
        }
    }

    /// Every line that the page and the quests don't agree about.
    #[must_use]
    pub fn problems(&self, content: &Content) -> Vec<String> {
        let mut problems: Vec<String> = content.lines().filter_map(|line| self.problem(content, line)).collect();

        // The page is ahead of the quests, so only the quests that are written
        // can be missing something.
        let quest = |id: &str| id.split_once('-').map(|(quest, _)| quest.to_owned());
        let is_written = |id: &str| content.lines().any(|line| quest(&line.id) == quest(id));
        let extra = self.rows.iter().filter(|row| content.line(&row.id).is_none() && is_written(&row.id));
        problems.extend(extra.map(|row| format!("{NAME}:{}: no quest has {}", row.number, row.id)));

        problems
    }

    /// What the page has wrong about one line, and what it should say instead.
    #[must_use]
    pub fn problem(&self, content: &Content, line: &Line) -> Option<String> {
        let name = content.name(&line.who);
        let Some(row) = self.rows.iter().find(|row| row.id == line.id) else {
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

/// What is between the parts of a row.
const BETWEEN: &str = " · ";

/// The words and the direction, as the page writes them.
fn words(says: &str, how: Option<&str>) -> String {
    how.map_or_else(|| says.to_owned(), |how| format!("{says}{BETWEEN}({how})"))
}

/// The spoken lines in one line of the page: one, none, or two that are said by
/// the same person at different times, with a `/` between them. `start` is where
/// it begins in the text.
fn read_rows(number: usize, start: usize, line: &str) -> Vec<Row> {
    let mut rows: Vec<Row> = Vec::new();
    let end = start + line.len();
    let Some(line) = line.strip_prefix("- `") else {
        return rows;
    };
    let Some((first, rest)) = line.split_once("` · **") else {
        return rows;
    };
    let Some((speaker, rest)) = rest.split_once("** · ") else {
        return rows;
    };
    let mut place = end - rest.len();
    let row = |id: &str, start: usize| Row {
        number,
        id: id.to_owned(),
        speaker: speaker.to_owned(),
        says: String::new(),
        how: How::Said(None),
        at: start..start,
    };
    let mut now = row(first, place);

    for part in rest.split(BETWEEN) {
        let end = place + part.len();
        place = end + BETWEEN.len();

        if part == "/" {
            continue;
        }

        if let Some(id) = part.strip_prefix('`').and_then(|part| part.strip_suffix('`')) {
            rows.push(std::mem::replace(&mut now, row(id, place)));
            continue;
        }

        now.at.end = end;

        if let Some((how, more)) = part.strip_prefix('(').and_then(|part| part.split_once(')')) {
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
        read_rows(1, 0, line).into_iter().map(|row| (row.id, row.says, row.how)).collect()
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

    #[test]
    fn it_knows_where_the_words_are() {
        let page =
            "# Hm.\r\n\r\n- `Q2-730` · **Boy** · Udo? · / · `Q2-731` · Umo? · (softer)\r\n- `Q2-740` · **Dad** · Eh.";
        let page = Prologue::parse(page.to_owned());
        let words: Vec<_> = page.rows.iter().map(|row| (row.number, &page.text[row.at.clone()])).collect();

        assert_eq!(words, [(3, "Udo?"), (3, "Umo? · (softer)"), (4, "Eh.")]);
    }
}
