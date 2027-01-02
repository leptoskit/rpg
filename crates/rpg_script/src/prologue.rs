//! The same lines, as `docs/story/prologue.md` has them.
//!
//! The quests are the truth. The page is where people read them as a story, and
//! holds every line a second time. So a line that changes in a quest changes here
//! too, and something has to notice when the two disagree.

use std::collections::{HashMap, HashSet};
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
    /// Index of the first row for each id, plus a second index when duplicated on the page.
    by_id: HashMap<String, (usize, Option<usize>)>,
}

/// ``- `Q2-450` · **Dad** · So I have. · (looks down, surprised by his own knees)``
#[derive(Clone, Debug, PartialEq, Eq)]
struct Row {
    /// Where it is on the page.
    number: usize,
    id: String,
    speaker: String,
    says: String,
    how: Option<String>,
    /// Where the words and the direction are in the text.
    at: Range<usize>,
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
        let mut by_id: HashMap<String, (usize, Option<usize>)> = HashMap::new();
        let mut start = 0;

        for (index, line) in text.split_inclusive('\n').enumerate() {
            let first_idx = rows.len();
            rows.extend(read_rows(index + 1, start, line.trim_end_matches(['\n', '\r'])));
            for (idx, row) in rows.iter().enumerate().skip(first_idx) {
                match by_id.get_mut(&row.id) {
                    Some((_, second @ None)) => *second = Some(idx),
                    Some(_) => {}
                    None => {
                        by_id.insert(row.id.clone(), (idx, None));
                    }
                }
            }
            start += line.len();
        }

        Self { text, rows, by_id }
    }

    pub(crate) fn text(&self) -> &str {
        &self.text
    }

    /// Where a line is on the page, for people.
    pub(crate) fn place(&self, id: &str) -> Option<String> {
        self.by_id.get(id).map(|&(idx, _)| format!("{NAME}:{}", self.rows[idx].number))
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
        let Some(&(first_idx, second_idx)) = self.by_id.get(&old.id) else {
            return Err(format!("{NAME} has no row for {}, so it can't be changed there too", old.id));
        };
        let row = &self.rows[first_idx];
        let place = format!("{NAME}:{}", row.number);

        if let Some(again_idx) = second_idx {
            return Err(format!(
                "{} is on the page twice, at {place} and {NAME}:{}",
                old.id, self.rows[again_idx].number
            ));
        }

        if let Some(problem) = self.problem(content, old) {
            return Err(format!("The page and the quests have to agree about {} before it changes. {problem}", old.id));
        }

        let words = words(&new.says, new.how.as_deref());
        let is_read_back = if !words.contains(['\n', '\r']) {
            // Only the single line holding `row.at` changes, so re-parsing just that line
            // is equivalent to re-parsing the entire document.
            let line_start = self.text[..row.at.start].rfind('\n').map_or(0, |pos| pos + 1);
            let line_end = self.text[row.at.end..].find('\n').map_or(self.text.len(), |off| row.at.end + off);
            let raw_end = if line_end > line_start && self.text.as_bytes()[line_end - 1] == b'\r' {
                line_end - 1
            } else {
                line_end
            };
            let mut edited_line =
                String::with_capacity((raw_end - line_start) - (row.at.end - row.at.start) + words.len());
            edited_line.push_str(&self.text[line_start..row.at.start]);
            edited_line.push_str(&words);
            edited_line.push_str(&self.text[row.at.end..raw_end]);

            let new_line_rows = read_rows(row.number, line_start, &edited_line);
            let mut start_idx = first_idx;
            while start_idx > 0 && self.rows[start_idx - 1].number == row.number {
                start_idx -= 1;
            }
            let mut end_idx = first_idx + 1;
            while end_idx < self.rows.len() && self.rows[end_idx].number == row.number {
                end_idx += 1;
            }
            let old_line_rows = &self.rows[start_idx..end_idx];
            let name = content.name(&new.who);
            old_line_rows.len() == new_line_rows.len()
                && old_line_rows.iter().zip(&new_line_rows).all(|(before, after)| {
                    if before.id != after.id {
                        return false;
                    }
                    if before.id == old.id {
                        let is_the_speaker = name.split(' ').any(|word| word.eq_ignore_ascii_case(&after.speaker));
                        is_the_speaker && after.says == new.says && after.how == new.how
                    } else {
                        (&before.says, &before.how) == (&after.says, &after.how)
                    }
                })
        } else {
            let page = Self::parse([&self.text[..row.at.start], &words, &self.text[row.at.end..]].concat());
            let is_the_same = |(before, after): (&Row, &Row)| {
                before.id == after.id
                    && (before.id == old.id || (&before.says, &before.how) == (&after.says, &after.how))
            };
            page.problem(content, new).is_none()
                && page.rows.len() == self.rows.len()
                && self.rows.iter().zip(&page.rows).all(is_the_same)
        };

        if is_read_back {
            let mut out = String::with_capacity(self.text.len() - (row.at.end - row.at.start) + words.len());
            out.push_str(&self.text[..row.at.start]);
            out.push_str(&words);
            out.push_str(&self.text[row.at.end..]);
            Ok(out)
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
        let written: HashSet<Option<&str>> = content.lines().map(|line| quest_of(&line.id)).collect();
        let extra =
            self.rows.iter().filter(|row| content.line(&row.id).is_none() && written.contains(&quest_of(&row.id)));
        problems.extend(extra.map(|row| format!("{NAME}:{}: no quest has {}", row.number, row.id)));

        problems
    }

    /// What the page has wrong about one line, and what it should say instead.
    #[must_use]
    pub fn problem(&self, content: &Content, line: &Line) -> Option<String> {
        let name = content.name(&line.who);
        let Some(&(idx, _)) = self.by_id.get(&line.id) else {
            return Some(format!("{NAME} doesn't have {}: {}", line.id, words(&line.says, line.how.as_deref())));
        };
        let row = &self.rows[idx];

        // "Boy" is the boy, and "Nkoyo" is Mma Nkoyo.
        let is_the_speaker = name.split(' ').any(|word| word.eq_ignore_ascii_case(&row.speaker));

        if is_the_speaker && row.says == line.says && row.how == line.how {
            return None;
        }

        Some(format!(
            "{NAME}:{}: {} is {}: {}\n    In the quests it is {name}: {}",
            row.number,
            line.id,
            row.speaker,
            words(&row.says, row.how.as_deref()),
            words(&line.says, line.how.as_deref())
        ))
    }
}

/// What is between the parts of a row.
const BETWEEN: &str = " · ";

fn quest_of(id: &str) -> Option<&str> {
    id.split_once('-').map(|(quest, _)| quest)
}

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
        how: None,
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

        match part.strip_prefix('(').and_then(|part| part.strip_suffix(')')) {
            Some(how) => now.how = Some(how.to_owned()),
            None => now.says.push_str(part),
        }
    }

    rows.push(now);
    rows
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(line: &str) -> Vec<(String, String, Option<String>)> {
        read_rows(1, 0, line).into_iter().map(|row| (row.id, row.says, row.how)).collect()
    }

    #[test]
    fn it_reads_every_way_that_the_page_writes_a_line() {
        let line = |id: &str, says: &str, how: Option<&str>| (id.to_owned(), says.to_owned(), how.map(str::to_owned));

        assert_eq!(row("- `Q2-410` · **Dad** · A net."), [line("Q2-410", "A net.", None)]);
        assert_eq!(
            row("- `Q2-112` · **Mum** · ...It's a handsome pot. · (softer)"),
            [line("Q2-112", "...It's a handsome pot.", Some("softer"))]
        );
        assert_eq!(
            row("- `Q2-730` · **Boy** · Udo? · / · `Q2-731` · Umo?"),
            [line("Q2-730", "Udo?", None), line("Q2-731", "Umo?", None)]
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
