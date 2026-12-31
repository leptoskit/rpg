//! What the lines said before, in a repository of the test's own.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use rpg_script::{Author, Edit, Library, compare, earlier, set};

const Q2: &str = "content/quests/q2_the_goat_on_the_roof.toml";

struct Repository(PathBuf);

impl Repository {
    fn new(name: &str) -> Self {
        let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("past-{name}"));

        if root.exists() {
            fs::remove_dir_all(&root).expect("an old folder of ours");
        }

        for file in [
            "content/cast.toml",
            "content/items.toml",
            "content/places/village.toml",
            "content/quests/q1_the_shy_leaf.toml",
            Q2,
            "content/scenarios/quest1-start.json",
            "docs/story/prologue.md",
        ] {
            fs::create_dir_all(root.join(file).parent().expect("a folder")).expect("a new folder");
            fs::copy(Path::new(env!("CARGO_MANIFEST_DIR")).join("../..").join(file), root.join(file)).expect(file);
        }

        let repository = Self(root);
        repository.git(&["init", "--quiet", "--initial-branch=main"]);
        repository.keep("main");

        repository
    }

    fn git(&self, arguments: &[&str]) -> String {
        let said = Command::new("git")
            .arg("-C")
            .arg(&self.0)
            .args(arguments)
            .envs(["AUTHOR", "COMMITTER"].map(|who| (format!("GIT_{who}_NAME"), "A test")))
            .envs(["AUTHOR", "COMMITTER"].map(|who| (format!("GIT_{who}_EMAIL"), "test@example.invalid")))
            .output()
            .expect("git");
        assert!(said.status.success(), "{arguments:?}: {}", String::from_utf8_lossy(&said.stderr));

        String::from_utf8(said.stdout).expect("text").trim().to_owned()
    }

    /// Commits everything to a branch, on top of where we are, and goes there.
    fn keep(&self, branch: &str) {
        self.git(&["add", "."]);
        let tree = self.git(&["write-tree"]);
        let mut make = vec!["commit-tree", &tree, "-m", "a test"];
        let head =
            Command::new("git").arg("-C").arg(&self.0).args(["rev-parse", "--verify", "--quiet", "HEAD"]).output();
        let head = String::from_utf8(head.expect("git").stdout).expect("text");

        if !head.trim().is_empty() {
            make.extend(["-p", head.trim()]);
        }

        let commit = self.git(&make);
        self.git(&["update-ref", &format!("refs/heads/{branch}"), &commit]);
        self.git(&["symbolic-ref", "HEAD", &format!("refs/heads/{branch}")]);
    }

    fn library(&self) -> Library {
        Library::open(Some(self.0.join("content"))).expect("the content")
    }

    fn say(&self, line: &str, says: &str, by: Author) {
        let edit = Edit { line: line.to_owned(), says: Some(says.to_owned()), how: None, by, unlock: false };
        set(&self.0.join("content"), &edit, None).expect("it can be said");
    }
}

#[test]
fn only_what_was_changed_here_differs() {
    let repository = Repository::new("compare");
    let before = repository.library().content.line("Q2-310").expect("a line").says.clone();
    assert_eq!(compare(&repository.library(), "main").expect("it is there").changes, []);

    // Somebody changes another line where we came from, after we left.
    repository.keep("mine");
    repository.git(&["symbolic-ref", "HEAD", "refs/heads/main"]);
    repository.say("Q2-340", "Not from here.", Author::Owner);
    repository.keep("main");
    repository.git(&["symbolic-ref", "HEAD", "refs/heads/mine"]);
    repository.git(&["checkout", "--quiet", "--force", "mine"]);

    repository.say("Q2-310", "You can have whatever he leaves.", Author::Ai);
    let found = compare(&repository.library(), "main").expect("it is there");
    let [change] = &found.changes[..] else { panic!("one line, and not {:?}", found.changes) };
    let (old, new) = (change.old.as_ref().expect("old words"), change.new.as_ref().expect("new words"));
    assert_eq!((&*change.line, &*old.says, old.by), ("Q2-310", &*before, None), "without a commit");
    assert_eq!((&*new.says, new.by), ("You can have whatever he leaves.", Some(Author::Ai)));

    for wrong in ["nowhere", "--help", "", "main:content"] {
        assert!(compare(&repository.library(), wrong).expect_err(wrong).contains("Git knows no version"), "{wrong}");
    }
}

#[test]
fn everything_that_a_line_has_said_is_known() {
    let repository = Repository::new("earlier");
    let first = repository.library().content.line("Q2-310").expect("a line").says.clone();
    assert_eq!(earlier(&repository.library(), "Q2-310"), Ok(Vec::new()));

    repository.say("Q2-310", "You can have whatever he leaves.", Author::Ai);
    repository.keep("main");
    repository.say("Q2-310", "Have what he leaves.", Author::Ai);
    repository.keep("main");
    let found = earlier(&repository.library(), "Q2-310").expect("Git answers");
    let said: Vec<&str> = found.iter().map(|earlier| earlier.words.says.as_str()).collect();
    assert_eq!(said, ["You can have whatever he leaves.", &first]);
}
