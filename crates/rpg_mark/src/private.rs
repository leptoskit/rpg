//! Finds what must never be public: where files are, who somebody is, what a
//! computer is called, and keys.
//!
//! It never takes anything out. Somebody has to look at what it finds, because
//! what is left could still say too much.

use std::collections::BTreeSet;
use std::process::Command;
use std::sync::LazyLock;
use std::{env, fs};

use regex::Regex;

/// Links to here are public already.
const OURS: &str = "https://github.com/leptoskit/";

/// Paths that everybody has who has the repository.
const PUBLIC: [&str; 9] =
    ["content/", "crates/", "docs/", "assets/", "art/", "quests/", "places/", "scenarios/", "feedback/"];

/// Names that say nothing about anybody.
const ANYBODY: [&str; 14] = [
    "root",
    "user",
    "users",
    "home",
    "runner",
    "admin",
    "administrator",
    "localhost",
    "linux",
    "ubuntu",
    "debian",
    "nixos",
    "macbook",
    "desktop",
];

/// What each kind of thing looks like, and what to call it. The part that is
/// shown is the first group.
static PATTERNS: LazyLock<Vec<(&str, Regex)>> = LazyLock::new(|| {
    [
        ("a link", r"((?:\b[A-Za-z][A-Za-z0-9+.-]*://|\bwww\.)[^\s`<>]*)"),
        ("an e-mail address", r"([\w.%+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,})"),
        ("a file's place on a computer", r"(?:^|[^\w./-])(~?/[\w.@~+-]+(?:/[^\s`']*)?)"),
        ("a file's place on a computer", r"(~[\w-]*/\S*|\.\.[/\\]\S*|\$\{?HOME\b\S*|%[A-Za-z]+%\S*)"),
        ("a file's place on a computer", r"(\b[A-Za-z]:[\\/]\S*|\\\\+[\w.-]+\\\S*)"),
        ("a file's place on a computer", r"(?:^|[^\w./-])([\w.-]+/(?:[\w. -]+/)*[\w-]+\.[A-Za-z][A-Za-z0-9]{1,5}\b)"),
        ("an address on a network", r"(\b\d{1,3}(?:\.\d{1,3}){3}\b|\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b|\blocalhost\b)"),
        ("the name of a computer", r"(\b[\w-]+(?:\.[\w-]+)*\.(?:local|lan|internal|ts\.net)\b)"),
        (
            "a key",
            r"(\bgh[a-z]_\w{16,}|\bgithub_pat_\w+|\bsk[-_][\w-]{16,}|\bxox[a-z]-[\w-]+|\bAKIA[0-9A-Z]{12,}|\bAIza[\w-]{20,}|\bops_\w{16,}|\beyJ[\w-]{8,}\.[\w-]+|-----BEGIN [A-Z ]+)",
        ),
        ("a key", r"(?i)(\b(?:password|passwd|secret|token|api[_-]?key|bearer)\b\s*[:=]\s*\S*\d\S*)"),
    ]
    .into_iter()
    .map(|(what, pattern)| (what, Regex::new(pattern).expect("a pattern that is tested")))
    .collect()
});

/// Long runs of letters and digits. Whether one is a key is for
/// [`is_random`] to say.
static RUN: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"[A-Za-z0-9+]{24,}").expect("a pattern that is tested"));

/// What must not be public, on this computer.
#[derive(Clone, Debug)]
pub struct Private {
    /// Of people and of the computer, in small letters.
    names: BTreeSet<String>,
}

impl Private {
    /// With the names on this computer: who is using it, what it is called, and
    /// what Git calls them.
    ///
    /// A name that is a word in the story as well, such as Mum, could mean
    /// either. `story` is the text of the content, and such a name is let
    /// through.
    #[must_use]
    pub fn here<'a>(story: impl IntoIterator<Item = &'a String>) -> Self {
        let mut names: Vec<String> = ["USER", "LOGNAME", "USERNAME", "HOSTNAME", "COMPUTERNAME"]
            .iter()
            .filter_map(|key| env::var(key).ok())
            .collect();

        if let Some(home) = env::home_dir() {
            names.extend(home.file_name().map(|name| name.to_string_lossy().into_owned()));
        }

        names.extend(
            ["/proc/sys/kernel/hostname", "/etc/hostname"].iter().filter_map(|file| fs::read_to_string(file).ok()),
        );
        names.extend(ask("hostname", &[]));
        names.extend(ask("git", &["config", "user.name"]));
        names.extend(ask("git", &["config", "user.email"]));

        let mut private = Self::with(names.iter().map(String::as_str));

        for text in story {
            words(text).for_each(|word| {
                private.names.remove(&word);
            });
        }

        private
    }

    /// With these names, and nothing of this computer's.
    pub fn with<'a>(names: impl IntoIterator<Item = &'a str>) -> Self {
        let whole = |name: &str| name.trim().to_lowercase();
        // `the-machine.local` is also `the-machine`, and "A Person" is also
        // "Person".
        let parts =
            names.into_iter().flat_map(|name| std::iter::once(whole(name)).chain(words(name)).collect::<Vec<_>>());

        Self { names: parts.filter(|name| name.chars().count() > 2 && !ANYBODY.contains(&&**name)).collect() }
    }

    /// The first thing in a text that must not be public, and what it is.
    #[must_use]
    pub fn find(&self, text: &str) -> Option<String> {
        for (what, pattern) in PATTERNS.iter() {
            for found in pattern.captures_iter(text) {
                let found = &found[1];

                if !found.starts_with(OURS) && !PUBLIC.iter().any(|folder| found.starts_with(folder)) {
                    return Some(format!("{what}: {found}"));
                }
            }
        }

        if let Some(key) = RUN.find_iter(text).find(|run| is_random(run.as_str())) {
            return Some(format!("what could be a key: {}", key.as_str()));
        }

        let small = text.to_lowercase();
        let is_name = |name: &&String| {
            small.match_indices(name.as_str()).any(|(at, _)| {
                let is_letter = |letter: Option<char>| letter.is_some_and(char::is_alphanumeric);

                !is_letter(small[..at].chars().next_back()) && !is_letter(small[at + name.len()..].chars().next())
            })
        };

        self.names.iter().find(is_name).map(|name| format!("the name of somebody, or of their computer: {name}"))
    }
}

/// Words don't mix letters and digits for this long, and keys do.
fn is_random(run: &str) -> bool {
    run.contains(|letter: char| letter.is_ascii_digit()) && run.contains(|letter: char| letter.is_ascii_alphabetic())
}

fn words(text: &str) -> impl Iterator<Item = String> {
    text.split(|letter: char| !letter.is_alphanumeric()).filter(|word| !word.is_empty()).map(str::to_lowercase)
}

/// What a program says. One that isn't there says nothing.
fn ask(program: &str, arguments: &[&str]) -> Option<String> {
    let said = Command::new(program).args(arguments).output().ok().filter(|said| said.status.success())?;

    String::from_utf8(said.stdout).ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn it_finds_what_is_private() {
        let private = Private::with(["somebody99", "their-machine.example", "Ada Person", "ada@person.example"]);

        for text in [
            "it was in /home/ada/code",
            "see /Users/x",
            "(/tmp/out.json)",
            "\"/var/log/thing\"",
            "~/code/rpg",
            "~ada/x",
            "../../secret",
            "$HOME/x",
            "%USERPROFILE%\\x",
            r"C:\Users\x",
            r"\\server\share",
            "out/evening with ada/play.json",
            "rpg autoplay saves/one.json",
            "file:///etc/passwd",
            "http://127.0.0.1:4100/0123/",
            "https://example.com/?token=1",
            "ada@example.com",
            "sent from 192.168.1.20",
            "my-laptop.local",
            "box.tail1234.ts.net",
            "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
            "github_pat_11ABC",
            "sk-proj-abcdefghijklmnop1234",
            "AKIAIOSFODNN7EXAMPLE",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIx",
            "-----BEGIN OPENSSH PRIVATE KEY-----",
            "password: hunter2222",
            "0123456789abcdef0123456789abcdef",
            "Somebody99 said so",
            "on THEIR-MACHINE",
            "Ada doesn't like it",
        ] {
            assert!(private.find(text).is_some(), "{text}");
        }
    }

    #[test]
    fn it_lets_ordinary_words_through() {
        let private = Private::with(["root", "al", "person"]);

        for text in [
            "",
            "too clever for a boy of eight",
            "and/or, yes/no, 1/2, 16:9, 3.5/10",
            "The hand goes through the cup. It's at the left of the wall/door.",
            "silk_cotton/bark",
            "he personally does it",
            "in q2_the_goat_on_the_roof",
            "quests/q2_the_goat_on_the_roof.toml: Q2-310 says too much",
            "docs/story/prologue.md",
            "https://github.com/leptoskit/rpg/pull/12",
            "NVIDIA GeForce RTX 4070 Ti SUPER/PCIe/SSE2",
            "Apple M4 Max (Metal 4)",
            "[64.103941, 113.91234567890123, 1.35]",
            "wait... what",
            "secret passage, token gesture",
        ] {
            assert_eq!(private.find(text), None, "{text}");
        }
    }

    #[test]
    fn a_name_that_is_in_the_story_too_is_let_through() {
        let all: String = env::vars().filter(|(key, _)| key == "USER").map(|(_, name)| name).collect();

        if !all.is_empty() {
            assert_eq!(Private::here([&all]).find(&format!("so {all} said")), None);
        }
    }
}
