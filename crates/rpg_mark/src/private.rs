//! Finds what must never be public: where files are, who somebody is, what a
//! computer is called, and keys.
//!
//! It never takes anything out. Somebody has to look at what it finds, because
//! what is left could still say too much.

use std::borrow::Cow;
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
const ANYBODY: [&str; 46] = [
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
    // What e-mail addresses and computers' names are made of, as well as
    // somebody's own part.
    "com",
    "org",
    "net",
    "edu",
    "gov",
    "info",
    "app",
    "dev",
    "www",
    "web",
    "mail",
    "email",
    "noreply",
    "github",
    "gitlab",
    "gmail",
    "googlemail",
    "google",
    "icloud",
    "outlook",
    "hotmail",
    "live",
    "yahoo",
    "proton",
    "protonmail",
    "fastmail",
    "local",
    "localdomain",
    "lan",
    "internal",
    // Whose repository it is, which everybody can see.
    "leptoskit",
    "rpg",
];

/// What the name of a secret has in it.
const SECRET: &str =
    r"(?:password|passwd|passphrase|secret|token|credential|bearer|(?:api|access|private|auth)[_-]?key)";

/// What each kind of thing looks like, and what to call it. The part that is
/// shown is the first group.
static PATTERN_SPECS: LazyLock<Vec<(&'static str, String)>> = LazyLock::new(|| {
    vec![
        ("a link", r"((?:\b[A-Za-z][A-Za-z0-9+.-]*://|\bwww\.)[^\s`<>]*)".to_owned()),
        ("an e-mail address", r"([\w.%+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,})".to_owned()),
        ("a file's place on a computer", r"(?:^|[^\w./-])(~?/[\w.@~+-]+(?:/[^\s`']*)?)".to_owned()),
        ("a file's place on a computer", r"(~[\w-]*/\S*|\.\.[/\\]\S*|\$\{?HOME\b\S*|%[A-Za-z]+%\S*)".to_owned()),
        ("a file's place on a computer", r"(\b[A-Za-z]:[\\/]\S*|\\\\+[\w.-]+\\\S*)".to_owned()),
        (
            "a file's place on a computer",
            r"(?:^|[^\w./-])([\w.-]+/(?:[\w. -]+/)*[\w-]+\.[A-Za-z][A-Za-z0-9]{1,5}\b)".to_owned(),
        ),
        // Right after an option, as in `-I/home`.
        ("a file's place on a computer", r"(?:^|[^\w-])-{1,2}[A-Za-z][\w-]*?(/[\w.@~+-]+/\S*)".to_owned()),
        // Where people's folders are, without the slash in front.
        (
            "a file's place on a computer",
            r"(?i)(?:^|[^\w./-])((?:[\w.-]+[/\\])*(?:users|home)[/\\][\w.@~+-]+[/\\]\S*)".to_owned(),
        ),
        (
            "an address on a network",
            r"(\b\d{1,3}(?:\.\d{1,3}){3}\b|\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b|\blocalhost\b)".to_owned(),
        ),
        ("the name of a computer", r"(\b[\w-]+(?:\.[\w-]+)*\.(?:local|lan|internal|ts\.net)\b)".to_owned()),
        (
            "a key",
            r"((?:\b|_)(?:gh[a-z]_\w{16,}|github_pat_\w+|gl[a-z]{2,6}-[\w-]{8,}|[sr]k[-_][\w-]{16,}|xox[a-z]-[\w-]+|A[KS]IA[0-9A-Z]{12,}|AIza[\w-]{20,}|ya29\.[\w-]+|ops_\w{16,}|hf_\w{8,}|npm_\w{16,}|whsec_[\w+/=-]{8,}|eyJ[\w-]{8,}\.[\w-]+)|-----BEGIN [A-Z ]+|AGE-SECRET-KEY-\w+)".to_owned(),
        ),
        ("a key", r"(?i)(\bbearer\s+[\w.~+/=-]{16,})".to_owned()),
        // `token: 3f9c`, and `DB_PASSWORD=...` whatever it is. An underscore is
        // a part of a word, so the name can go on at both ends.
        ("a key", format!(r#"(?i)([\w-]*{SECRET}[\w-]*["']?\s*[:=]\s*\S*\d\S*)"#)),
        ("a key", format!(r#"(?i)([\w-]*{SECRET}[\w-]*["']?\s*=\s*[^\s=]\S*)"#)),
        ("a key", format!(r#"(?i)((?:\w+[_-]{SECRET}|{SECRET}[_-]\w+)["']?\s*:\s*\S+)"#)),
    ]
});

static PATTERNS: LazyLock<Vec<(&'static str, Regex)>> = LazyLock::new(|| {
    PATTERN_SPECS
        .iter()
        .map(|(what, pattern)| (*what, Regex::new(pattern).expect("a pattern that is tested")))
        .collect()
});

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
        let hints = TextHints::scan(text.as_bytes());
        for (idx, (what, pattern)) in PATTERNS.iter().enumerate() {
            if !hints.may_match(idx, text) {
                continue;
            }
            let mut from = 0;

            while let Some(found) = pattern.captures_at(text, from).and_then(|found| found.get(1)) {
                let words = found.as_str();

                if !words.starts_with(OURS) && !PUBLIC.iter().any(|folder| words.starts_with(folder)) {
                    return Some(format!("{what}: {words}"));
                }

                // The name of a folder can have spaces in it, so this could be
                // two places. Only the first is known to be public.
                from = found.start() + words.find(char::is_whitespace).unwrap_or(words.len());
            }
        }

        if hints.has_digit && text.len() >= 24 {
            let key = find_key_run(text, false)
                .or_else(|| (hints.has_upper && text.len() >= 40).then(|| find_key_run(text, true)).flatten());
            if let Some(key) = key {
                return Some(format!("what could be a key: {key}"));
            }
        }

        if self.names.is_empty() {
            return None;
        }

        let small: Cow<'_, str> = if text.is_ascii() {
            if text.bytes().any(|byte| byte.is_ascii_uppercase()) {
                Cow::Owned(text.to_ascii_lowercase())
            } else {
                Cow::Borrowed(text)
            }
        } else {
            Cow::Owned(text.to_lowercase())
        };
        let is_name = |name: &&String| {
            small.match_indices(name.as_str()).any(|(at, _)| {
                let is_letter = |letter: Option<char>| letter.is_some_and(char::is_alphanumeric);

                !is_letter(small[..at].chars().next_back()) && !is_letter(small[at + name.len()..].chars().next())
            })
        };

        self.names.iter().find(is_name).map(|name| format!("the name of somebody, or of their computer: {name}"))
    }
}

/// Fast single-pass byte summary of `text` used to skip regexes that cannot possibly match.
#[expect(clippy::struct_excessive_bools, reason = "compact byte-presence summary")]
struct TextHints {
    has_fwd_slash: bool,
    has_backslash: bool,
    has_at: bool,
    has_dot: bool,
    has_colon: bool,
    has_eq: bool,
    has_dollar: bool,
    has_percent: bool,
    has_underscore: bool,
    has_dash: bool,
    has_digit: bool,
    has_upper: bool,
    has_digit_dot_digit: bool,
    has_hex_colon_hex: bool,
}

impl TextHints {
    fn scan(bytes: &[u8]) -> Self {
        let mut h = Self {
            has_fwd_slash: false,
            has_backslash: false,
            has_at: false,
            has_dot: false,
            has_colon: false,
            has_eq: false,
            has_dollar: false,
            has_percent: false,
            has_underscore: false,
            has_dash: false,
            has_digit: false,
            has_upper: false,
            has_digit_dot_digit: false,
            has_hex_colon_hex: false,
        };
        for (i, &b) in bytes.iter().enumerate() {
            match b {
                b'/' => h.has_fwd_slash = true,
                b'\\' => h.has_backslash = true,
                b'@' => h.has_at = true,
                b'.' => {
                    h.has_dot = true;
                    if i > 0 && i + 1 < bytes.len() && bytes[i - 1].is_ascii_digit() && bytes[i + 1].is_ascii_digit() {
                        h.has_digit_dot_digit = true;
                    }
                }
                b':' => {
                    h.has_colon = true;
                    if i > 0
                        && i + 1 < bytes.len()
                        && bytes[i - 1].is_ascii_hexdigit()
                        && bytes[i + 1].is_ascii_hexdigit()
                    {
                        h.has_hex_colon_hex = true;
                    }
                }
                b'=' => h.has_eq = true,
                b'$' => h.has_dollar = true,
                b'%' => h.has_percent = true,
                b'_' => h.has_underscore = true,
                b'-' => h.has_dash = true,
                b'0'..=b'9' => h.has_digit = true,
                b'A'..=b'Z' => h.has_upper = true,
                _ => {}
            }
        }
        h
    }

    /// Necessary byte/substring preconditions for each entry in [`PATTERNS`].
    fn may_match(&self, idx: usize, text: &str) -> bool {
        let has_slash = self.has_fwd_slash || self.has_backslash;
        match idx {
            0 => {
                (self.has_colon && self.has_fwd_slash && text.contains("://"))
                    || (self.has_dot && text.contains("www."))
            }
            1 => self.has_at && self.has_dot,
            2 => self.has_fwd_slash,
            3 => has_slash || self.has_dollar || self.has_percent,
            4 => has_slash,
            5 => self.has_fwd_slash && self.has_dot,
            6 => self.has_fwd_slash && self.has_dash,
            7 => has_slash,
            8 => self.has_digit_dot_digit || self.has_hex_colon_hex || text.contains("localhost"),
            9 => {
                self.has_dot
                    && (text.contains(".local")
                        || text.contains(".lan")
                        || text.contains(".internal")
                        || text.contains(".ts.net"))
            }
            10 => {
                self.has_underscore
                    || self.has_dash
                    || (self.has_upper
                        && (text.contains("AKIA")
                            || text.contains("ASIA")
                            || text.contains("AIza")
                            || text.contains("eyJ")))
                    || (self.has_dot && text.contains("ya29."))
            }
            11 => contains_ascii_ci(text.as_bytes(), b"bearer"),
            12 => (self.has_colon || self.has_eq) && self.has_digit,
            13 => self.has_eq,
            14 => self.has_colon && (self.has_underscore || self.has_dash),
            _ => true,
        }
    }
}

fn contains_ascii_ci(haystack: &[u8], needle_lower: &[u8]) -> bool {
    haystack.windows(needle_lower.len()).any(|window| window.eq_ignore_ascii_case(needle_lower))
}

/// Direct O(N) byte scanner replacing `RUN` (`[A-Za-z0-9+]{24,}`) and `RUN_WITH_SLASHES` (`[A-Za-z0-9+/]{40,}`).
fn find_key_run(text: &str, with_slashes: bool) -> Option<&str> {
    let bytes = text.as_bytes();
    let min_len = if with_slashes { 40 } else { 24 };
    let mut i = 0;

    while i < bytes.len() {
        let b = bytes[i];
        let in_class = |c: u8| c.is_ascii_alphanumeric() || c == b'+' || (with_slashes && c == b'/');
        if !in_class(b) {
            i += 1;
            continue;
        }
        let start = i;
        let (mut has_digit, mut has_upper, mut has_lower) = (false, false, false);
        while i < bytes.len() && in_class(bytes[i]) {
            let c = bytes[i];
            if c.is_ascii_digit() {
                has_digit = true;
            } else if c.is_ascii_uppercase() {
                has_upper = true;
            } else if c.is_ascii_lowercase() {
                has_lower = true;
            }
            i += 1;
        }
        if i - start >= min_len && has_digit {
            let matched = if with_slashes { has_upper && has_lower } else { has_upper || has_lower };
            if matched {
                return Some(&text[start..i]);
            }
        }
    }
    None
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
            "-I/home/bob/include",
            "cc --sysroot/opt/thing/x",
            "Users/bob/code/rpg",
            "it is home/bob/rpg/x",
            r"Users\bob\code",
            "content/a.toml and saves/bob/play.json",
            "content/a.toml content/b.toml out of saves/bob/play.json",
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
            "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
            "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
            "DB_PASSWORD=hunter2222",
            "DB_PASSWORD=letmein",
            "db-password: letmein",
            "GITHUB_TOKEN: abc12345",
            "{\"client_secret\": \"letmein\"}",
            "Authorization: Bearer abcdefghijklmnopqrst",
            "glpat-abcdefgh12345678",
            "ASIAIOSFODNN7EXAMPLE",
            "hf_abcdefghijklmnop",
            "whsec_abcdefghijklmnop",
            "MY_ghp_abcdefghijklmnopqrstuvwxyz",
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
            "the secret: he took it himself",
            "content/a.toml and content/places/village.toml",
            "docs/home/story/prologue.md",
            "a well-known/so-called/half-done thing",
        ] {
            assert_eq!(private.find(text), None, "{text}");
        }
    }

    #[test]
    fn only_their_own_part_of_an_address_is_a_name() {
        let private = Private::with(["ada.person@gmail.com", "1234+somebody99@users.noreply.github.com", "box.local"]);

        for text in ["https://github.com/leptoskit/rpg/pull/12", "it was in the mail", "on the local web"] {
            assert_eq!(private.find(text), None, "{text}");
        }

        for text in ["ask Ada", "a person", "somebody99", "the box", "https://github.com/somebody99/rpg"] {
            assert!(private.find(text).is_some(), "{text}");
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
