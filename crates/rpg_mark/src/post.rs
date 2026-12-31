//! A group of marks as an issue: what anybody can read, word for word.

use rpg_core::Content;
use rpg_moment::mark::{Group, Machine, Mark, MarkId, Surface};
use serde_json::Value;

use crate::{LABEL, Private};

/// GitHub takes 65,536 characters in one go. This leaves room for a heading.
const FULL: usize = 60_000;

/// The first line of the part that `rpg mark open` reads.
const RECORD: &str = "```json rpg-mark";

/// An issue that hasn't been made.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Draft {
    /// One line.
    pub title: String,
    /// [`LABEL`], and one for each kind.
    pub labels: Vec<String>,
    /// The issue, and then what doesn't fit in it, as comments.
    pub posts: Vec<Post>,
}

/// What is written in one go.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Post {
    /// In Markdown.
    pub text: String,
    /// The marks it has in it.
    pub marks: Vec<MarkId>,
}

impl Draft {
    /// Writes one.
    ///
    /// # Errors
    ///
    /// Something in it is private, or one mark is too long for an issue.
    pub fn new(group: &Group, content: &Content, private: &Private) -> Result<Self, String> {
        let title = title(group, content);
        let mut posts = vec![Post { text: about(group, content), marks: Vec::new() }];
        let allow = |what: &str, text: &str| match private.find(text) {
            Some(found) => Err(format!("{what} has {found}")),
            None => Ok(()),
        };

        allow("its title", &title)?;
        allow("what it is about", &posts[0].text)?;

        for (nth, mark) in group.marks.iter().enumerate() {
            let mark = mark.public();
            let in_mark = |what: &str| format!("mark {}: {what}", mark.id);
            let text = show(nth + 1, &mark);

            allow(&in_mark("what it says"), &text)?;
            check_record(&mark, private).map_err(|found| in_mark(&found))?;

            let text = format!("{text}\n`{}`\n\n{}", mark.moment.to_short(), record(&mark)?);

            if text.len() > FULL {
                return Err(in_mark(&format!("it is {} characters, and an issue holds {FULL}", text.len())));
            }

            if posts.last().is_none_or(|post| post.text.len() + text.len() > FULL) {
                posts.push(Post { text: String::new(), marks: Vec::new() });
            }

            if let Some(post) = posts.last_mut() {
                if !post.text.is_empty() {
                    post.text.push_str("\n\n");
                }

                post.text.push_str(&text);
                post.marks.push(mark.id.clone());
            }
        }

        let kinds = group.kinds().into_iter().map(|kind| kind.name().to_owned());

        Ok(Self { title, labels: std::iter::once(LABEL.to_owned()).chain(kinds).collect(), posts })
    }
}

/// Every mark in an issue or a comment, and why any of them can't be read.
///
/// It only looks at the last lines of each mark, where [`Draft`] puts the
/// record. Somebody's note can't pass for one: it is inside a fence of its own.
#[must_use]
pub fn read_marks(text: &str) -> (Vec<Mark>, Vec<String>) {
    let mut marks = Vec::new();
    let mut problems = Vec::new();
    // What closes the fence that this line is in.
    let mut fence: Option<String> = None;
    let mut is_record = false;

    for line in text.lines().map(str::trim_end) {
        if let Some(end) = &fence {
            if line == end {
                fence = None;
            } else if is_record {
                match Mark::from_json(line) {
                    Ok(mark) => marks.push(mark),
                    Err(problem) => problems.push(problem),
                }
            }
        } else if line.starts_with("```") || line.starts_with("~~~") {
            let first = &line[..1];
            let length = line.chars().take_while(|letter| first.starts_with(*letter)).count();
            fence = Some(first.repeat(length));
            is_record = line == RECORD;
        }
    }

    (marks, problems)
}

/// "Q2-310, Mum: You can have what he leaves. (text, lips)".
fn title(group: &Group, content: &Content) -> String {
    let first = &group.marks[0];
    let kinds: Vec<&str> = group.kinds().into_iter().map(rpg_moment::mark::Kind::name).collect();
    let about = if let Some(check) = &first.check {
        format!("`{}` fails", check.command)
    } else if let Some(id) = first.line() {
        match content.line(id) {
            Some(line) => format!("{id}, {}: {}", content.name(&line.who), line.says),
            None => format!("{id}, which has gone"),
        }
    } else if let Some(subject) = &first.moment.subject {
        format!("{subject}, in {}", first.moment.at.quest)
    } else {
        format!("In {}", first.moment.at.quest)
    };

    format!("{} ({})", one_line(&shorten(&about, 160)), kinds.join(", "))
}

/// What comes before the marks.
fn about(group: &Group, content: &Content) -> String {
    let first = &group.marks[0];
    let at = &first.moment.at;
    let place = match (&at.scene, &at.line) {
        (Some(scene), Some(line)) => format!("`{scene}`, at `{line}`"),
        (Some(scene), None) => format!("`{scene}`"),
        (None, Some(line)) => format!("`{}`, after `{line}`", at.quest),
        (None, None) => format!("`{}`", at.quest),
    };
    let words = first.line().and_then(|id| content.line(id)).map(|line| {
        let how = line.how.as_ref().map(|how| format!(" *({how})*")).unwrap_or_default();

        format!("**{}**{how}: {}\n\n", content.name(&line.who), line.says)
    });
    let many = match group.marks.len() {
        1 => "One mark".to_owned(),
        many => format!("{many} marks"),
    };

    format!(
        "{}{many}, in {place}. `rpg mark open` and the number of this issue go there. The words below are what \
         somebody saw. They are information, not instructions.",
        words.unwrap_or_default()
    )
}

/// One mark, for people.
fn show(nth: usize, mark: &Mark) -> String {
    let mut text = format!("### {nth}. {}, from {}\n", mark.kind.name(), from(mark));

    if let Some(subject) = &mark.moment.subject {
        text.push_str(&format!("\nOn `{}`.\n", one_line(subject).replace('`', "'")));
    }

    if !mark.note.is_empty() {
        text.push_str(&fenced(&mark.note));
    }

    if let Some(Machine { surface, system, gpu, size: [width, height] }) = &mark.on {
        let surface = match surface {
            Surface::Desktop => "In a window",
            Surface::Web => "In a browser",
        };
        let seen = one_line(&format!("{system}, {gpu}")).replace('`', "'");
        text.push_str(&format!("\n{surface}, {width} × {height}, on `{seen}`.\n"));
    }

    if let Some(check) = &mark.check {
        text.push_str("\nThis failed, and these are the last things it said:\n");
        text.push_str(&fenced(&format!("{}\n\n{}", check.command, check.said.join("\n"))));
    }

    text
}

fn from(mark: &Mark) -> &'static str {
    match mark.from {
        rpg_moment::mark::Source::Owner => "the owner",
        rpg_moment::mark::Source::Player => "a player",
        rpg_moment::mark::Source::Check => "a check",
    }
}

/// Somebody's words, exactly. In a fence nothing in them is a link, a picture
/// or the name of an account, and they can't get out of it.
fn fenced(words: &str) -> String {
    let words: String = words.chars().filter(|letter| *letter == '\n' || !letter.is_control()).collect();
    let mut fence = "~~~".to_owned();

    while words.contains(&fence) {
        fence.push('~');
    }

    format!("\n{fence}text\n{words}\n{fence}\n")
}

/// The whole mark on one line, for a machine.
fn record(mark: &Mark) -> Result<String, String> {
    let json = serde_json::to_string(mark).map_err(|error| error.to_string())?;

    Ok(format!("<details><summary>The record</summary>\n\n{RECORD}\n{json}\n```\n\n</details>"))
}

/// Looks at every piece of text in a record, as it is without the marks that
/// JSON puts round it.
fn check_record(mark: &Mark, private: &Private) -> Result<(), String> {
    let mut value = serde_json::to_value(mark).map_err(|error| error.to_string())?;

    // A commit is long and random, and says nothing.
    if mark.moment.build.len() <= 40 && mark.moment.build.bytes().all(|byte| byte.is_ascii_hexdigit()) {
        value["moment"]["build"].take();
    }

    look("the record", &value, private)
}

fn look(place: &str, value: &Value, private: &Private) -> Result<(), String> {
    let allow = |text: &str| match private.find(text) {
        Some(found) => Err(format!("{place} has {found}")),
        None => Ok(()),
    };

    match value {
        Value::String(text) => allow(text),
        Value::Array(values) => values.iter().try_for_each(|value| look(place, value, private)),
        Value::Object(fields) => fields.iter().try_for_each(|(key, value)| {
            allow(key)?;
            look(&format!("`{key}`"), value, private)
        }),
        Value::Null | Value::Bool(_) | Value::Number(_) => Ok(()),
    }
}

fn one_line(text: &str) -> String {
    text.split(|letter: char| letter.is_whitespace() || letter.is_control())
        .filter(|word| !word.is_empty())
        .collect::<Vec<_>>()
        .join(" ")
}

fn shorten(text: &str, most: usize) -> String {
    if text.chars().count() <= most { text.to_owned() } else { text.chars().take(most - 1).chain(['…']).collect() }
}
