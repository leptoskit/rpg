//! `rpg mark`, as somebody types it, with a `gh` that isn't GitHub's: this same
//! program, when that is what it is called.

mod fake_gh;

use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode, Output};
use std::{env, fs};

use libtest_mimic::{Arguments, Trial};
use serde_json::{Value, json};

/// The tests, by their names.
macro_rules! tests {
    ($($test:ident),* $(,)?) => {
        vec![$(Trial::test(stringify!($test), || {
            $test();
            Ok(())
        })),*]
    };
}

fn main() -> ExitCode {
    let name = env::args_os().next().map(PathBuf::from).unwrap_or_default();

    if name.file_stem().is_some_and(|name| name == "gh") {
        return fake_gh::main();
    }

    let tests = tests![
        a_dry_run_prints_all_that_would_be_public_and_nothing_private,
        nothing_is_sent_unless_somebody_says_so_and_nothing_private_ever,
        a_secret_by_its_name_is_never_sent,
        what_it_was_seen_on_stays_here,
        ten_marks_on_a_line_are_one_issue_that_opens_at_the_same_moment_elsewhere,
        sending_twice_makes_one_issue_while_the_search_is_behind,
        a_mark_far_down_an_issue_is_found,
        what_is_public_is_named_when_the_rest_fails,
        a_mark_that_cannot_be_read_is_reported_and_stops_the_sending,
        the_next_one_comes_with_what_helps_to_mend_it,
        a_fix_is_shown_as_far_as_it_can_be_without_a_gpu,
        a_player_who_is_stuck_leaves_a_mark,
    ];

    libtest_mimic::run(&Arguments::from_args(), tests).exit_code()
}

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
        let gh = root.join(format!("bin/gh{}", env::consts::EXE_SUFFIX));
        let here = env::current_exe().expect("this program");
        // A copy can't be run while another test is starting something.
        fs::hard_link(&here, &gh).or_else(|_| fs::copy(&here, &gh).map(drop)).expect("a gh of ours");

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
            .env("GH_HOST", "elsewhere.example")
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

    fn all(&self) -> Value {
        serde_json::from_str(&fs::read_to_string(&self.issues).expect("issues")).expect("JSON")
    }

    fn issues(&self) -> Vec<Value> {
        self.all()["issues"].as_array().expect("a list").clone()
    }

    /// Something happens on GitHub.
    fn change(&self, change: impl FnOnce(&mut Value)) {
        let mut all = self.all();
        change(&mut all);
        fs::write(&self.issues, all.to_string()).expect("a file");
    }

    /// Puts the marks back that were sent, as if nobody had heard that they got
    /// there.
    fn forget(&self, issue: u64) {
        copy(&self.root.join(format!("out/marks/sent/{issue}")), &self.root.join("out/marks"));
    }

    /// What it says when it fails.
    fn no(&self, arguments: &[&str]) -> String {
        let output = self.run(arguments);
        assert!(!output.status.success(), "{arguments:?}");

        format!("{}{}", String::from_utf8_lossy(&output.stdout), String::from_utf8_lossy(&output.stderr))
    }

    fn asked(&self) -> Vec<String> {
        self.all()["asked"]
            .as_array()
            .expect("a list")
            .iter()
            .map(|asked| asked.as_str().expect("text").to_owned())
            .collect()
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
    desk.forget(1);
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

fn the_next_one_comes_with_what_helps_to_mend_it() {
    let desk = Desk::new("next");
    desk.add("Q2-340", "text", "old");
    desk.yes(&["mark", "send", "--public"]);
    desk.add("Q2-310", "bug", "it stops here");
    desk.yes(&["mark", "send", "--public"]);

    let next = desk.yes(&["mark", "next"]);
    assert_eq!((&next["issue"], &next["open"]), (&json!(2), &json!("rpg mark open 2")), "a bug comes first");

    // Somebody takes it.
    desk.change(|all| all["issues"][1]["assignees"] = json!([{ "login": "a-friend" }]));
    let next = desk.yes(&["mark", "next"]);
    assert_eq!(next["issue"], json!(1));
    assert_eq!(next["line"]["around"].as_array().map(Vec::len), Some(11));
    assert!(next["line"]["cast"].as_str().is_some_and(|cast| cast.starts_with("## His mother")));
    assert_eq!(desk.yes(&["mark", "list", "--issues"])["issues"][0]["assignees"], json!(["a-friend"]));
}

fn a_secret_by_its_name_is_never_sent() {
    let desk = Desk::new("secret");
    let secret = "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY";
    desk.add("Q2-310", "text", secret);
    desk.add("Q2-340", "text", "there is nothing wrong with this one");

    for how in ["--dry-run", "--public"] {
        let (yes, answer) = desk.ask(&["mark", "send", how]);
        assert!(!yes && answer.to_string().contains(&format!("a key: {secret}")), "{answer}");
    }

    assert!(desk.no(&["mark", "send", "--dry-run"]).contains("`--public` sends nothing at all"));
    assert_eq!(desk.issues(), Vec::<Value>::new(), "not the other one either");
}

fn what_it_was_seen_on_stays_here() {
    let desk = Desk::new("machine");
    let id = desk.add("Q2-310", "picture", "it floats");
    let file = desk.root.join(format!("out/marks/{id}.json"));
    let mut mark: Value = serde_json::from_str(&fs::read_to_string(&file).expect("a mark")).expect("JSON");
    mark["on"] = json!({ "surface": "desktop", "system": "plan9", "gpu": "Voodoo 2", "size": [1111, 777] });
    fs::write(&file, mark.to_string()).expect("a mark");

    let dry = String::from_utf8(desk.run(&["mark", "send", "--dry-run"]).stdout).expect("text");
    assert!(dry.contains("it floats"), "{dry}");
    desk.yes(&["mark", "send", "--public"]);
    let sent = desk.issues()[0].to_string();

    for text in ["plan9", "Voodoo", "1111", "777", "surface"] {
        assert!(!dry.contains(text) && !sent.contains(text), "{text} is in it:\n{dry}");
    }

    let here = fs::read_to_string(desk.root.join(format!("out/marks/sent/1/{id}.json"))).expect("it is put away");
    assert!(here.contains("Voodoo 2"), "{here}");
}

fn sending_twice_makes_one_issue_while_the_search_is_behind() {
    let desk = Desk::new("behind");
    desk.add("Q2-310", "text", "shorter");
    desk.yes(&["mark", "send", "--public"]);
    desk.forget(1);
    assert_eq!(desk.yes(&["mark", "send", "--public"])["there"], json!(1));
    assert_eq!(desk.issues().len(), 1);

    // One like it goes under it. What is printed has no title, for a comment has
    // none.
    desk.add("Q2-310", "lips", "late");
    let dry = desk.yes(&["mark", "send", "--dry-run"]);
    assert_eq!((&dry["would_send"][0]["issue"], &dry["would_send"][0]["title"]), (&json!(1), &Value::Null));
    let said = String::from_utf8(desk.run(&["mark", "send", "--dry-run"]).stdout).expect("text");
    assert!(said.contains("A comment on leptoskit/rpg#1") && !said.contains("Title:"), "{said}");
    desk.yes(&["mark", "send", "--public"]);
    let issue = desk.issues()[0].clone();
    assert_eq!(issue["labels"], json!([{ "name": "mark" }, { "name": "text" }, { "name": "lips" }]));

    // Anybody can make an issue, and only some people can give it a label.
    desk.change(|all| {
        let mut theirs = issue.clone();
        theirs["number"] = json!(2);
        theirs["labels"] = json!([]);
        all["issues"].as_array_mut().expect("a list").push(theirs);
    });
    assert_eq!(desk.yes(&["mark", "list", "--issues"])["issues"].as_array().map(Vec::len), Some(1));
}

fn a_mark_far_down_an_issue_is_found() {
    let desk = Desk::new("far");
    desk.add("Q2-310", "text", "shorter");
    desk.yes(&["mark", "send", "--public"]);
    let id = desk.add("Q2-310", "lips", "late");
    desk.yes(&["mark", "send", "--public"]);
    desk.change(|all| {
        let comments = all["issues"][0]["comments"].as_array_mut().expect("a list");
        let chat = json!({ "body": "I see it too", "authorAssociation": "NONE" });
        comments.splice(0..0, std::iter::repeat_n(chat, 120));
    });

    desk.forget(1);
    let sent = desk.yes(&["mark", "send", "--public"]);
    assert_eq!((&sent["sent"], &sent["there"]), (&json!([]), &json!(2)), "{id} is the 121st comment");
    assert_eq!(desk.issues()[0]["comments"].as_array().map(Vec::len), Some(121));
}

fn what_is_public_is_named_when_the_rest_fails() {
    let desk = Desk::new("fails");

    for line in ["Q2-310", "Q2-340", "Q2-360"] {
        desk.add(line, "text", "shorter");
    }

    desk.run(&["mark", "send", "--dry-run"]);
    desk.change(|all| all["fails"] = json!({ "label list": 1 }));
    let said = desk.no(&["mark", "send", "--public"]);
    assert!(said.contains("nothing was sent: `gh label list` failed"), "{said}");

    desk.change(|all| all["fails"] = json!({ "issue create": 2 }));
    let said = desk.no(&["mark", "send", "--public"]);
    assert!(said.contains("the network has gone") && said.contains("this was made public: #1."), "{said}");
    assert!(!said.contains("nothing"), "{said}");
    assert_eq!(desk.issues().len(), 1);

    desk.change(|all| all["fails"] = json!({}));
    assert_eq!(desk.yes(&["mark", "send", "--public"])["sent"].as_array().map(Vec::len), Some(2));
    assert_eq!(desk.issues().len(), 3);

    // The labels come first, so the comment isn't there without them.
    desk.add("Q2-310", "lips", "late");
    desk.change(|all| all["fails"] = json!({ "issue edit": 1 }));
    let said = desk.no(&["mark", "send", "--public"]);
    assert!(said.contains("this was made public: nothing."), "{said}");
    assert!(desk.issues().iter().all(|issue| issue["comments"] == json!([])), "and that is so");
}

fn a_mark_that_cannot_be_read_is_reported_and_stops_the_sending() {
    let desk = Desk::new("newer");
    desk.add("Q2-310", "text", "shorter");
    desk.yes(&["mark", "send", "--public"]);
    desk.change(|all| {
        let body = all["issues"][0]["body"].as_str().expect("text");
        let newer = body.replace("{\"version\":1,\"id\"", "{\"version\":2,\"mood\":\"cross\",\"id\"");
        assert_ne!(newer, body);
        all["issues"][0]["body"] = json!(newer);
    });
    let why = "#1 has a mark that can't be read: the mark is version 2, and this build reads version 1";

    for ask in [&["mark", "list", "--issues"][..], &["mark", "next"]] {
        let said = desk.no(ask);
        assert!(said.contains(why), "{said}");
    }

    desk.forget(1);

    for how in ["--dry-run", "--public"] {
        let said = desk.no(&["mark", "send", how]);
        assert!(said.contains(why), "{said}");
    }

    assert_eq!(desk.issues().len(), 1, "there is no second one");

    // When it is closed nothing can go under it, and it is only named.
    desk.change(|all| all["issues"][0]["state"] = json!("CLOSED"));
    let sent = desk.yes(&["mark", "send", "--public"]);
    assert_eq!((&sent["unread"][0]["issue"], &sent["sent"][0]["issue"]), (&json!(1), &json!(2)));
}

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
