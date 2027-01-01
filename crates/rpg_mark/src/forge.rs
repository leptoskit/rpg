//! The list of issues, and the `gh` that is installed.

use std::io::Write as _;
use std::process::{Command, Stdio};

use rpg_moment::mark::Mark;
use serde::Deserialize;
use serde::de::DeserializeOwned;

use crate::read_marks;

/// Where the issues are.
pub const REPOSITORY: &str = "leptoskit/rpg";

/// The same place for `gh`. Without the host in it, `GH_HOST` could send it to
/// another one.
const PLACE: &str = "github.com/leptoskit/rpg";

/// More issues than there will ever be. A list that is cut short would look as
/// if a mark weren't there.
const MOST: usize = 10_000;

/// How many comments `gh issue list` gives of each issue, at most.
const FIRST_COMMENTS: usize = 100;

/// The label of every issue that has marks in it.
pub const LABEL: &str = "mark";

/// Each label, its colour, and what it means.
const LABELS: [(&str, &str, &str); 7] = [
    (LABEL, "0f766e", "A moment of the game that somebody marked. `rpg mark open` goes there"),
    ("audio", "7c3aed", "How it sounds"),
    ("lips", "a21caf", "The lips don't match"),
    ("picture", "1d4ed8", "How it looks"),
    ("text", "b45309", "The words"),
    ("bug", "d73a4a", "Something isn't working"),
    ("idea", "15803d", "Something new"),
];

/// A place that keeps issues.
pub trait Forge {
    /// Every issue with [`LABEL`], closed ones too.
    ///
    /// # Errors
    ///
    /// It can't be reached, or it says no.
    fn issues(&self) -> Result<Vec<Issue>, String>;

    /// Makes the labels that aren't there.
    ///
    /// # Errors
    ///
    /// It can't be reached, or it says no.
    fn prepare(&self) -> Result<(), String>;

    /// Makes an issue, and gives its number.
    ///
    /// # Errors
    ///
    /// It can't be reached, or it says no.
    fn create(&self, title: &str, labels: &[String], text: &str) -> Result<u64, String>;

    /// Adds to an issue. The comment comes last, so a problem means that nobody
    /// can read it.
    ///
    /// # Errors
    ///
    /// It can't be reached, or it says no.
    fn comment(&self, issue: u64, labels: &[String], text: &str) -> Result<(), String>;
}

/// An issue, as `gh` tells it.
#[derive(Clone, Debug, Default, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Issue {
    /// Its number.
    pub number: u64,
    /// Its title.
    pub title: String,
    /// `OPEN` or `CLOSED`.
    pub state: String,
    /// What was written first.
    pub body: String,
    /// Who is on it.
    #[serde(default)]
    pub assignees: Vec<Account>,
    /// What it is filed under.
    #[serde(default)]
    pub labels: Vec<Label>,
    /// What was written after that.
    #[serde(default)]
    pub comments: Vec<Comment>,
}

/// A label.
#[derive(Clone, Debug, Default, PartialEq, Eq, Deserialize)]
pub struct Label {
    /// What it says.
    pub name: String,
}

/// Somebody on GitHub.
#[derive(Clone, Debug, Default, PartialEq, Eq, Deserialize)]
pub struct Account {
    /// What they are called there.
    pub login: String,
}

/// A comment.
#[derive(Clone, Debug, Default, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Comment {
    /// What it says.
    pub body: String,
    /// What whoever wrote it is to the repository.
    #[serde(default)]
    pub author_association: String,
}

impl Issue {
    /// Whether there is still something to do.
    #[must_use]
    pub fn is_open(&self) -> bool {
        self.state.eq_ignore_ascii_case("open")
    }

    /// The marks in it, and why any of them can't be read.
    ///
    /// Anybody can comment on a public issue, so only the comments of people
    /// who can change the repository count.
    #[must_use]
    pub fn marks(&self) -> (Vec<Mark>, Vec<String>) {
        let ours =
            |comment: &&Comment| matches!(comment.author_association.as_str(), "OWNER" | "MEMBER" | "COLLABORATOR");
        let mut marks: Vec<Mark> = Vec::new();
        let mut problems = Vec::new();

        for text in std::iter::once(&self.body).chain(self.comments.iter().filter(ours).map(|comment| &comment.body)) {
            let (found, wrong) = read_marks(text);
            problems.extend(wrong);

            // The first is the one that was sent.
            for mark in found {
                if !marks.iter().any(|known| known.id == mark.id) {
                    marks.push(mark);
                }
            }
        }

        (marks, problems)
    }
}

/// The `gh` on the path, with whatever account it is signed in to.
#[derive(Clone, Copy, Debug, Default)]
pub struct Gh;

impl Gh {
    fn run(arguments: &[&str], input: &str) -> Result<String, String> {
        let failed = |error: std::io::Error| {
            format!("`gh` can't be run: {error}. https://cli.github.com says how to install it")
        };
        let mut gh = Command::new("gh")
            .args(arguments)
            .args(["--repo", PLACE])
            // It would stop and ask otherwise.
            .env("GH_PROMPT_DISABLED", "1")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(failed)?;

        if let Some(mut into) = gh.stdin.take() {
            // One that doesn't read it says why when it is done.
            let _ = into.write_all(input.as_bytes());
        }

        let said = gh.wait_with_output().map_err(failed)?;

        if said.status.success() {
            String::from_utf8(said.stdout).map_err(|error| format!("`gh` didn't answer in text: {error}"))
        } else {
            let why = String::from_utf8_lossy(&said.stderr);

            Err(format!("`gh {}` failed: {}", arguments[..2].join(" "), why.trim()))
        }
    }

    fn read<T: DeserializeOwned>(arguments: &[&str]) -> Result<T, String> {
        serde_json::from_str(&Self::run(arguments, "")?)
            .map_err(|error| format!("`gh` answered something else: {error}"))
    }
}

impl Forge for Gh {
    fn issues(&self) -> Result<Vec<Issue>, String> {
        #[derive(Deserialize)]
        struct Comments {
            comments: Vec<Comment>,
        }

        // With `--label`, `gh` asks GitHub's search, which can be minutes
        // behind. An issue that was just made wouldn't be there, and would be
        // made again.
        let fields = "number,title,state,body,assignees,labels,comments";
        let most = MOST.to_string();
        let mut issues: Vec<Issue> =
            Self::read(&["issue", "list", "--state", "all", "--limit", &most, "--json", fields])?;

        if issues.len() >= MOST {
            return Err(format!("{REPOSITORY} has more than {MOST} issues, and only so many are read"));
        }

        issues.retain(|issue| issue.labels.iter().any(|label| label.name == LABEL));

        for issue in issues.iter_mut().filter(|issue| issue.comments.len() >= FIRST_COMMENTS) {
            let all: Comments = Self::read(&["issue", "view", &issue.number.to_string(), "--json", "comments"])?;
            issue.comments = all.comments;
        }

        Ok(issues)
    }

    fn prepare(&self) -> Result<(), String> {
        let there: Vec<Label> = Self::read(&["label", "list", "--limit", "1000", "--json", "name"])?;

        for (name, colour, about) in LABELS {
            if !there.iter().any(|label| label.name == name) {
                Self::run(&["label", "create", name, "--color", colour, "--description", about], "")?;
            }
        }

        Ok(())
    }

    fn create(&self, title: &str, labels: &[String], text: &str) -> Result<u64, String> {
        let labels = labels.join(",");
        let said = Self::run(&["issue", "create", "--title", title, "--label", &labels, "--body-file", "-"], text)?;
        let number = said.trim().strip_prefix(&format!("https://{PLACE}/issues/"));

        number
            .and_then(|number| number.parse().ok())
            .ok_or_else(|| format!("`gh issue create` made an issue, and didn't say which: {}", said.trim()))
    }

    fn comment(&self, issue: u64, labels: &[String], text: &str) -> Result<(), String> {
        let issue = issue.to_string();
        Self::run(&["issue", "edit", &issue, "--add-label", &labels.join(",")], "")?;
        Self::run(&["issue", "comment", &issue, "--body-file", "-"], text)?;

        Ok(())
    }
}
