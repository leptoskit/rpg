//! `rpg mark`, as somebody types it, with a `gh` that isn't GitHub's.

use std::ffi::OsString;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::{Value, json};

/// A copy of the repository's content, with a list of issues of its own.
struct Desk {
    root: PathBuf,
    issues: PathBuf,
}

impl Desk {
    fn new(name: &str) -> Self {
        let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("mark-{name}"));

        if root.exists() {
            fs::remove_dir_all(&root).expect("an old folder of ours");
        }

        let from = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
        copy(&from.join("content"), &root.join("content"));
        copy(&from.join("docs/story"), &root.join("docs/story"));
        fs::create_dir_all(root.join("bin")).expect("a new folder");
        let name = format!("bin/gh{}", std::env::consts::EXE_SUFFIX);
        fs::copy(env!("CARGO_BIN_EXE_fake-gh"), root.join(name)).expect("a gh of ours");

        Self { issues: root.join("issues.json"), root }
    }

    /// Somebody else's copy, with the same list of issues.
    fn another(&self, name: &str) -> Self {
        Self { issues: self.issues.clone(), ..Self::new(name) }
    }

    fn run(&self, arguments: &[&str]) -> Output {
        let mut paths = vec![self.root.join("bin")];
        paths.extend(std::env::split_paths(&std::env::var_os("PATH").unwrap_or_default()));
        let path: OsString = std::env::join_paths(paths).expect("a path");

        Command::new(env!("CARGO_BIN_EXE_rpg"))
            .current_dir(&self.root)
            .env("PATH", path)
            .env("FAKE_GH", &self.issues)
            .env("USER", "somebody99")
            .args(arguments)
            .output()
            .expect("rpg")
    }

    /// The answer as JSON, and whether it was yes.
    fn ask(&self, arguments: &[&str]) -> (bool, Value) {
        let output = self.run(&[&["--json"], arguments].concat());
        let answer = serde_json::from_slice(&output.stdout)
            .unwrap_or_else(|error| panic!("{error}: {}", String::from_utf8_lossy(&output.stderr)));

        (output.status.success(), answer)
    }

    fn yes(&self, arguments: &[&str]) -> Value {
        let (yes, answer) = self.ask(arguments);
        assert!(yes, "{arguments:?}: {answer}");

        answer
    }

    fn add(&self, line: &str, kind: &str, note: &str) -> String {
        let mark = self.yes(&["mark", "add", "--line", line, "--kind", kind, "--from", "owner", "--note", note]);

        mark["id"].as_str().expect("an id").to_owned()
    }

    fn issues(&self) -> Vec<Value> {
        let all: Value = serde_json::from_str(&fs::read_to_string(&self.issues).expect("issues")).expect("JSON");

        all["issues"].as_array().expect("a list").clone()
    }

    fn asked(&self) -> Vec<String> {
        let all: Value = serde_json::from_str(&fs::read_to_string(&self.issues).expect("issues")).expect("JSON");

        all["asked"].as_array().expect("a list").iter().map(|asked| asked.as_str().expect("text").to_owned()).collect()
    }
}

fn copy(from: &Path, to: &Path) {
    fs::create_dir_all(to).expect("a new folder");

    for entry in fs::read_dir(from).expect("a folder") {
        let path = entry.expect("an entry").path();
        let to = to.join(path.file_name().expect("a name"));

        if path.is_dir() {
            copy(&path, &to);
        } else {
            fs::copy(&path, &to).expect("a copy");
        }
    }
}

#[test]
fn a_dry_run_prints_all_that_would_be_public_and_nothing_private() {
    let desk = Desk::new("dry");
    desk.add("Q2-310", "text", "too clever for a boy of eight");
    desk.add("Q2-310", "lips", "");
    desk.add("Q2-340", "text", "she wouldn't say that");
    // One with a whole game in it.
    let moment = desk.root.join("moment.json");
    let path = moment.to_str().expect("a path");
    desk.yes(&["moment", "make", "--at", "Q2-420", "--out", path, "--subject", "goat/horn"]);
    let picture = ["mark", "add", "--moment", path, "--kind", "picture", "--from", "owner", "--note", "it floats"];
    desk.yes(&picture);

    let output = desk.run(&["mark", "send", "--dry-run"]);
    let said = String::from_utf8(output.stdout).expect("text");
    assert!(output.status.success(), "{said}");
    assert!(said.contains("too clever for a boy of eight"), "{said}");
    assert!(said.contains("A new issue in leptoskit/rpg, which anybody can read"), "{said}");
    assert!(desk.asked().iter().all(|asked| asked == "issue list"), "it only looks");
    assert_eq!(desk.issues(), Vec::<Value>::new());

    // Everything that is this computer's.
    let whole = |key: &str| std::env::var(key).unwrap_or_default();
    let hostname = fs::read_to_string("/etc/hostname").unwrap_or_default();
    let git = |key: &str| {
        let said = Command::new("git").args(["config", key]).output().expect("git");

        String::from_utf8(said.stdout).expect("text").trim().to_owned()
    };
    let mut private = vec![
        "somebody99".to_owned(),
        whole("USER"),
        whole("HOME"),
        hostname.trim().to_owned(),
        git("user.name"),
        git("user.email"),
        desk.root.display().to_string(),
        "/home/".to_owned(),
        "/Users/".to_owned(),
        "/tmp".to_owned(),
        "made".to_owned() + "\":",
    ];
    private.retain(|text| text.len() > 2 && text != "root");

    for text in private {
        assert!(!said.to_lowercase().contains(&text.to_lowercase()), "{text} is in it:\n{said}");
    }

    // What is printed is what is sent, to the letter.
    desk.yes(&["mark", "send", "--public"]);
    let issues = desk.issues();
    assert_eq!(issues.len(), 3);

    for issue in issues {
        assert!(said.contains(issue["title"].as_str().expect("a title")), "{issue}");
        assert!(said.contains(issue["body"].as_str().expect("a body")), "{issue}");
    }
}

#[test]
fn nothing_is_sent_unless_somebody_says_so_and_nothing_private_ever() {
    let desk = Desk::new("refuse");
    let id = desk.add("Q2-310", "text", "it is in /home/ada/notes");
    assert_eq!(desk.run(&["mark", "send"]).status.code(), Some(2));
    assert_eq!(desk.run(&["mark", "send", "--dry-run", "--public"]).status.code(), Some(2));
    assert!(!desk.issues.exists());

    for how in ["--dry-run", "--public"] {
        let (yes, answer) = desk.ask(&["mark", "send", how]);
        assert!(!yes && answer.to_string().contains("a file's place on a computer: /home/ada/notes"), "{answer}");
    }

    desk.yes(&["mark", "note", &id, "somebody99 wants it shorter"]);
    let (yes, answer) = desk.ask(&["mark", "send", "--public"]);
    assert!(!yes && answer.to_string().contains("somebody99"), "{answer}");
    assert_eq!(desk.issues(), Vec::<Value>::new());

    desk.yes(&["mark", "note", &id, "shorter"]);
    desk.yes(&["mark", "send", "--public"]);
    assert_eq!(desk.issues().len(), 1);
}

#[test]
fn ten_marks_on_a_line_are_one_issue_that_opens_at_the_same_moment_elsewhere() {
    let desk = Desk::new("ten");
    // A moment with a game in it, and one that only names a line.
    let moment = desk.root.join("moment.json");
    let path = moment.to_str().expect("a path");
    let made = desk.yes(&["moment", "make", "--at", "Q2-310+84", "--out", path]);
    desk.yes(&["mark", "add", "--moment", path, "--kind", "lips", "--from", "owner"]);

    for nth in 1..10 {
        desk.add("Q2-310", "text", &format!("the {nth}th time"));
    }

    assert_eq!(desk.yes(&["mark", "list"])["groups"][0]["marks"].as_array().map(Vec::len), Some(10));
    let sent = desk.yes(&["mark", "send", "--public"]);
    assert_eq!(sent["sent"], json!([{ "issue": 1, "marks": 10 }]));
    assert_eq!(desk.yes(&["mark", "send", "--public"])["sent"], json!([]));

    // As if we hadn't heard that it got there.
    copy(&desk.root.join("out/marks/sent/1"), &desk.root.join("out/marks"));
    let sent = desk.yes(&["mark", "send", "--public"]);
    assert_eq!((&sent["sent"], &sent["there"]), (&json!([]), &json!(10)));
    assert_eq!(desk.issues().len(), 1);

    let other = desk.another("elsewhere");
    let marks = other.yes(&["mark", "show", "1"])["marks"].as_array().expect("marks").clone();
    // Those of one second are in no order.
    let nth = |kind: &str| (marks.iter().position(|mark| mark["kind"] == kind).expect(kind) + 1).to_string();
    let opened = other.yes(&["mark", "open", "1", "--which", &nth("lips")]);
    assert_eq!((&opened["hash"], &opened["tick"]), (&made["hash"], &made["tick"]));
    assert_eq!(opened["way"], "snapshot");
    let file = opened["file"].as_str().expect("a file");
    assert_eq!(other.yes(&["moment", "check", file])["hash"], made["hash"]);

    let here = desk.yes(&["mark", "open", "1", "--which", &nth("text")]);
    let there = other.yes(&["mark", "open", "#1", "--which", &nth("text")]);
    assert_eq!((&here["hash"], &here["way"]), (&there["hash"], &json!("anchor")));
    assert_eq!(other.run(&["mark", "open", "1", "--which", "11"]).status.code(), Some(2));
    assert_eq!(other.run(&["mark", "open", "2"]).status.code(), Some(2));
}

#[test]
fn the_next_one_comes_with_what_helps_to_mend_it() {
    let desk = Desk::new("next");
    desk.add("Q2-340", "text", "old");
    desk.yes(&["mark", "send", "--public"]);
    desk.add("Q2-310", "bug", "it stops here");
    desk.yes(&["mark", "send", "--public"]);

    let next = desk.yes(&["mark", "next"]);
    assert_eq!((&next["issue"], &next["open"]), (&json!(2), &json!("rpg mark open 2")), "a bug comes first");

    // Somebody takes it.
    let mut all: Value = serde_json::from_str(&fs::read_to_string(&desk.issues).expect("issues")).expect("JSON");
    all["issues"][1]["assignees"] = json!([{ "login": "a-friend" }]);
    fs::write(&desk.issues, all.to_string()).expect("a file");
    let next = desk.yes(&["mark", "next"]);
    assert_eq!(next["issue"], json!(1));
    assert_eq!(next["line"]["around"].as_array().map(Vec::len), Some(11));
    assert!(next["line"]["cast"].as_str().is_some_and(|cast| cast.starts_with("## His mother")));
    assert_eq!(desk.yes(&["mark", "list", "--issues"])[0]["assignees"], json!(["a-friend"]));
}

#[test]
fn a_fix_is_shown_as_far_as_it_can_be_without_a_gpu() {
    let (new, old) = (Desk::new("after"), Desk::new("before"));
    let text = new.add("Q2-310", "text", "shorter");
    let lips = new.add("Q2-310", "lips", "");
    let before = old.root.to_str().expect("a path");

    let (yes, same) = new.ask(&["mark", "prove", &text, "--before", before]);
    assert!(!yes, "nothing has changed: {same}");
    new.yes(&["script", "set", "Q2-310", "--says", "You can have whatever he leaves.", "--by", "ai"]);
    let proof = new.yes(&["mark", "prove", &text, "--before", before]);
    assert_eq!(proof["after"], "You can have whatever he leaves.");
    assert_ne!(proof["before"], proof["after"]);

    let output = new.run(&["mark", "prove", &lips, "--before", before]);
    let said = String::from_utf8_lossy(&output.stderr);
    assert_eq!(output.status.code(), Some(2));
    assert!(said.contains("there is no game in") && said.contains("Build it there first"), "{said}");
}

#[test]
fn a_player_who_is_stuck_leaves_a_mark() {
    let desk = Desk::new("stuck");
    let alone = json!({
        "version": 2,
        "title": "Alone",
        "about": "Nobody is here to finish it with.",
        "state": {
            "place": "village",
            "day": 1,
            "time_of_day": "afternoon",
            "seed": 1612,
            "cast": { "hero": { "at": "by_the_board" } },
            "quests": { "q1": "fetch" },
        },
    });
    fs::write(desk.root.join("content/scenarios/alone.json"), alone.to_string()).expect("a scenario");
    fs::write(desk.root.join("alone.json"), alone.to_string()).expect("a saved game");

    let (yes, answer) = desk.ask(&["autoplay", "alone", "--hasty"]);
    assert!(!yes && answer["mark"].is_null() && !desk.root.join("out").exists(), "it wasn't asked to");
    let (yes, answer) = desk.ask(&["autoplay", "alone", "--hasty", "--mark"]);
    let id = answer["mark"].as_str().expect("a mark");
    assert!(!yes);

    let mark = desk.yes(&["mark", "show", id])["marks"][0].clone();
    assert_eq!((&mark["from"], &mark["kind"]), (&json!("check"), &json!("bug")));
    assert_eq!(mark["check"]["command"], "rpg autoplay alone --hasty");
    assert_eq!(mark["check"]["said"].as_array().map(Vec::len), Some(5));
    assert_eq!(desk.yes(&["mark", "open", id])["hash"], answer["hash"], "it opens where he was stuck");

    // What a saved game is called is nobody else's business.
    let file = desk.root.join("alone.json");
    let (_, answer) = desk.ask(&["autoplay", file.to_str().expect("a path"), "--mark"]);
    let mark = desk.yes(&["mark", "show", answer["mark"].as_str().expect("a mark")])["marks"][0].clone();
    assert_eq!(mark["check"]["command"], "rpg autoplay <a saved game>");
    assert!(mark["moment"]["from_start"].is_null());
    desk.yes(&["mark", "send", "--dry-run"]);
}
