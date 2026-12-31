//! Changes lines in a copy of the real quests.

use std::fs;
use std::path::{Path, PathBuf};

use rpg_script::{Author, Edit, Entry, Library, Lines, Prologue, Refusal, Script, lock, set, unlock};

const Q1: &str = "quests/q1_the_shy_leaf.toml";
const Q2: &str = "quests/q2_the_goat_on_the_roof.toml";

/// The page has the direction in the middle of these, where only a person can
/// put it.
const BY_HAND: [&str; 2] = ["Q2-131", "Q2-493"];

/// A copy of the content, and of the page with the same lines.
fn copy(name: &str) -> PathBuf {
    let from = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let desk = Path::new(env!("CARGO_TARGET_TMPDIR")).join(name);

    if desk.exists() {
        fs::remove_dir_all(&desk).expect("an old folder of ours");
    }

    for file in [
        "content/cast.toml",
        "content/items.toml",
        "content/places/village.toml",
        "content/quests/q1_the_shy_leaf.toml",
        "content/quests/q2_the_goat_on_the_roof.toml",
        "content/scenarios/quest1-start.json",
        "docs/story/prologue.md",
    ] {
        fs::create_dir_all(desk.join(file).parent().expect("a folder")).expect("a new folder");
        fs::copy(from.join(file), desk.join(file)).expect(file);
    }

    desk.join("content")
}

fn read(content: &Path, file: &str) -> String {
    fs::read_to_string(content.join(file)).expect(file)
}

fn page(content: &Path) -> String {
    read(content, "../docs/story/prologue.md")
}

/// What `rpg check` finds wrong with the page and the entries.
fn problems(content: &Path) -> Vec<String> {
    let library = Library::open(Some(content.to_owned())).expect("good content");
    let page = Prologue::read(content).expect("the page").problems(&library.content);

    [page, Lines::read(content).expect("good entries").problems(&library.content)].concat()
}

fn says(line: &str, says: &str) -> Edit {
    Edit { line: line.to_owned(), says: Some(says.to_owned()), how: None, by: Author::Owner, unlock: false }
}

fn how(line: &str, how: &str) -> Edit {
    Edit { line: line.to_owned(), says: None, how: Some(how.to_owned()), by: Author::Owner, unlock: false }
}

fn script(content: &Path) -> Script {
    let library = Library::open(Some(content.to_owned())).expect("good content");

    Script::read(&library, &Lines::read(content).expect("good entries")).expect("a script")
}

/// The numbers of the lines of text that differ.
fn differ(before: &str, after: &str) -> Vec<usize> {
    let (before, after): (Vec<&str>, Vec<&str>) = (before.split('\n').collect(), after.split('\n').collect());
    assert_eq!(before.len(), after.len(), "a line of the file has come or gone");

    (0..before.len()).filter(|nth| before[*nth] != after[*nth]).collect()
}

/// Every other line of the file is the same, so every comment is too. So is
/// every other row of the page.
#[test]
fn changing_any_line_changes_one_line_of_the_file_and_one_of_the_page() {
    const HANDS: usize = 4;

    // Each has its own copy, so that they don't have to wait for each other.
    let counts = std::thread::scope(|scope| {
        let hands: Vec<_> = (0..HANDS).map(|hand| scope.spawn(move || change_every(HANDS, hand))).collect();

        hands.into_iter().map(|hand| hand.join().expect("every line can be changed")).sum::<usize>()
    });

    assert_eq!(counts, 202);
}

/// Changes one line out of so many and puts it back, all through the script.
fn change_every(step: usize, first: usize) -> usize {
    let content = copy(&format!("every_line_{first}"));
    let script = script(&content);
    let lines = script.quests.iter().flat_map(|quest| quest.lines().into_iter().map(|line| (&quest.file, line)));
    let mut count = 0;

    for (file, line) in lines.skip(first).step_by(step) {
        let id = &line.id;
        let before = read(&content, file);
        let told = page(&content);
        // As many words as before, so that the story takes as long.
        let words = line.says.split(' ').count();
        let new = if words < 3 {
            format!("{}!", line.says)
        } else {
            format!("\"Eh\" isn't C:\\new.{}", " Eh.".repeat(words - 3))
        };

        if BY_HAND.contains(&id.as_str()) {
            for edit in [says(id, &new), how(id, "as if for the first time")] {
                let refusal = set(&content, &edit, None).expect_err("only a person can write that row");
                assert!(refusal.why().contains(&format!("prologue.md:{}: {id}", place(&told, id))), "{refusal:?}");
            }

            assert!(read(&content, file) == before && page(&content) == told, "{id}");
            count += 1;
            continue;
        }

        set(&content, &says(id, &new), None).unwrap_or_else(|refusal| panic!("{id}: {}", refusal.why()));
        let after = read(&content, file);
        let [changed] = differ(&before, &after)[..] else { panic!("{id} changed more than its own line") };
        assert!(after.lines().nth(changed).is_some_and(|line| line.contains(&format!("\"{id}\""))), "{id}");
        assert_eq!(differ(&told, &page(&content)), [place(&told, id) - 1], "{id}");
        assert_eq!(problems(&content), Vec::<String>::new(), "{id}");

        let library = Library::open(Some(content.clone())).expect("good content");
        assert_eq!(library.content.line(id).map(|line| line.says.as_str()), Some(new.as_str()), "{id}");

        set(&content, &says(id, &line.says), None).expect("the old words");
        assert!(read(&content, file) == before, "{id} isn't as it was");

        set(&content, &how(id, "as if for the first time"), None).expect("a direction");
        assert_eq!(differ(&before, &read(&content, file)).len(), 1, "{id}");
        assert_eq!(differ(&told, &page(&content)), [place(&told, id) - 1], "{id}");
        assert_eq!(problems(&content), Vec::<String>::new(), "{id}");
        set(&content, &how(id, line.how.as_deref().unwrap_or_default()), None).expect("the old direction");
        assert!(read(&content, file) == before && page(&content) == told, "{id} isn't as it was");

        count += 1;
    }

    count
}

/// The number of the row that a line has on the page.
fn place(page: &str, id: &str) -> usize {
    page.lines().position(|line| line.contains(&format!("`{id}` ·"))).expect("it is on the page") + 1
}

#[test]
fn the_script_has_every_line_once_and_in_the_order_of_the_file() {
    let content = copy("order");
    let script = script(&content);

    for (quest, file) in script.quests.iter().zip([Q1, Q2]) {
        let text = read(&content, file);
        let places: Vec<_> = quest
            .lines()
            .iter()
            .map(|line| text.find(&format!("line = \"{}\"", line.id)).expect("it is there"))
            .collect();

        assert_eq!(quest.file, file);
        assert!(places.is_sorted_by(|a, b| a < b), "{file}");
    }

    assert_eq!(script.lines().count(), 202);
    assert!(script.lines().all(|line| line.by.is_none() && !line.locked), "every line starts as a draft");
}

#[test]
fn an_edit_says_whose_words_they_are() {
    let content = copy("whose");
    let saved = set(&content, &says("Q2-310", "You can have whatever he leaves."), None).expect("good words");

    assert_eq!((saved.file.as_str(), saved.said.as_str()), (Q2, "You can have what he leaves."));
    assert_eq!(saved.prologue, Some(format!("docs/story/prologue.md:{}", place(&page(&content), "Q2-310"))));
    assert!(page(&content).contains("\n- `Q2-310` · **Mum** · You can have whatever he leaves.\n"));

    let entry = Lines::read(&content).expect("good entries").0["Q2-310"].clone();
    assert_eq!((entry.by, entry.locked, entry.words.len()), (Author::Owner, false, 8));

    set(&content, &Edit { by: Author::Ai, ..says("Q2-310", "You can have what he leaves.") }, None)
        .expect("the old words");
    let Entry { by, words, .. } = Lines::read(&content).expect("good entries").0["Q2-310"].clone();
    assert_eq!(by, Author::Ai);
    assert_ne!(words, entry.words);
}

#[test]
fn a_locked_line_stays_as_it_is() {
    let content = copy("locked");
    lock(&content, "Q2-310", None).expect("it is there");
    let before = (read(&content, Q2), read(&content, "lines.toml"));
    let edit = says("Q2-310", "You can have some of it.");

    let refusal = set(&content, &edit, None).expect_err("it is locked");
    assert!(matches!(&refusal, Refusal::Locked(why) if why.contains("Q2-310 is locked")), "{refusal:?}");
    assert!(matches!(set(&content, &how("Q2-310", "kindly"), None), Err(Refusal::Locked(_))));
    assert_eq!((read(&content, Q2), read(&content, "lines.toml")), before);

    set(&content, &Edit { unlock: true, ..edit.clone() }, None).expect("it was asked to");
    assert!(!Lines::read(&content).expect("good entries").0["Q2-310"].locked);

    lock(&content, "Q2-310", None).expect("it is there");
    unlock(&content, "Q2-310").expect("it is locked");
    assert!(unlock(&content, "Q2-310").is_err(), "once is enough");
    set(&content, &says("Q2-310", "You can have what he leaves."), None).expect("nothing is in the way");
}

#[test]
fn what_the_check_would_refuse_is_never_written() {
    let content = copy("refused");
    let before = read(&content, Q1);
    // Efiong passes, and doesn't stop talking. There is nothing to do on that path.
    let forever = "and another thing ".repeat(90);

    for (new, why) in
        [("  ", "has to say something"), ("One.\nTwo.", "one line of text"), (&forever, "nothing in reach")]
    {
        let refusal = set(&content, &says("Q1-300", new), None).expect_err("it is no good");

        assert!(refusal.why().contains(why), "{}", refusal.why());
        assert!(read(&content, Q1) == before);
        assert!(!content.join("lines.toml").exists());
    }

    assert!(matches!(set(&content, &says("Q9-010", "Hello."), None), Err(Refusal::Wrong(_))));
}

#[test]
fn a_row_that_cannot_be_changed_safely_stops_the_edit() {
    let edit = says("Q2-310", "You can have some of it.");
    let row = "- `Q2-310` · **Mum** · You can have what he leaves.\n";
    let refused = |name: &str, row_now: &str, edit: &Edit, why: &str| {
        let content = copy(name);
        let text = page(&content).replacen(row, row_now, 1);
        fs::write(content.join("../docs/story/prologue.md"), &text).expect("our own copy");
        let before = read(&content, Q2);
        let refusal = set(&content, edit, None).expect_err(name);

        assert!(matches!(&refusal, Refusal::Broken(said) if said.contains(why)), "{refusal:?}");
        assert!(read(&content, Q2) == before && page(&content) == text, "{name}");
        assert!(!content.join("lines.toml").exists(), "{name}");
    };

    refused("row_gone", "", &edit, "has no row for Q2-310");
    refused("row_twice", &row.repeat(2), &edit, "Q2-310 is on the page twice");
    // Somebody changed the page first, and those words are nowhere else.
    refused("row_ahead", &row.replace("what he leaves", "the bones"), &edit, "have to agree about Q2-310");
    refused("row_strange", row, &says("Q2-310", "Him · (you) · `Q2-320`"), "can't hold these words");

    let content = copy("page_gone");
    fs::remove_file(content.join("../docs/story/prologue.md")).expect("our own copy");
    assert!(matches!(set(&content, &edit, None), Err(Refusal::Failed(why)) if why.contains("prologue.md")));
}

#[test]
fn a_row_with_two_lines_keeps_the_other_one() {
    let content = copy("two");
    let row = "- `Q2-730` · **Boy** · Udo? · / · `Q2-731` · Umo?";
    assert!(page(&content).contains(row));

    set(&content, &says("Q2-730", "Udo, then?"), None).expect("good words");
    set(&content, &how("Q2-731", "softer"), None).expect("a direction");
    assert!(page(&content).contains("- `Q2-730` · **Boy** · Udo, then? · / · `Q2-731` · Umo? · (softer)\n"));
    assert_eq!(problems(&content), Vec::<String>::new());
}

#[test]
fn a_file_that_has_changed_is_not_written_over() {
    let content = copy("stale");
    let revision = script(&content).quests[1].revision.clone();
    let theirs = read(&content, Q2).replace("Next year.", "Next month.");
    fs::write(content.join(Q2), &theirs).expect("our own copy");

    let edit = says("Q2-310", "You can have some of it.");
    assert!(matches!(set(&content, &edit, Some(&revision)), Err(Refusal::Stale(_))));
    assert!(matches!(lock(&content, "Q2-310", Some(&revision)), Err(Refusal::Stale(_))));
    assert!(read(&content, Q2) == theirs);
    assert!(!content.join("lines.toml").exists());

    let revision = script(&content).quests[1].revision.clone();
    set(&content, &edit, Some(&revision)).expect("it is the one that was read");
    assert!(read(&content, Q2).contains("Next month."), "their change is still there");
}

#[cfg(unix)]
#[test]
fn all_of_the_files_change_or_none() {
    let edit = says("Q2-310", "You can have some of it.");
    // Where a new text is written before it is used.
    let ways = ["lines.toml.part", "../docs/story/prologue.md.part", "quests/q2_the_goat_on_the_roof.toml.part"];

    for (nth, blocked) in ways.into_iter().enumerate() {
        let content = copy(&format!("half_{nth}"));
        let before = (read(&content, Q2), page(&content));
        fs::create_dir(content.join(blocked)).expect("a new folder");

        let refusal = set(&content, &edit, None).expect_err(blocked);
        assert!(matches!(refusal, Refusal::Failed(_)), "{refusal:?}");
        assert!((read(&content, Q2), page(&content)) == before, "{blocked}: the new words are still there");
        assert!(!content.join("lines.toml").exists(), "{blocked}");
    }
}

#[test]
fn nothing_outside_the_content_folder_and_the_page_is_written() {
    let content = copy("outside");
    let outside = content.join("../outside");
    let edit = says("Q2-310", "You can have some of it.");

    // The whole folder of quests is somewhere else.
    fs::rename(content.join("quests"), &outside).expect("our own copy");
    std::os::unix::fs::symlink(&outside, content.join("quests")).expect("a link");
    let before = fs::read_to_string(outside.join("q2_the_goat_on_the_roof.toml")).expect("a quest");
    assert!(matches!(set(&content, &edit, None), Err(Refusal::Failed(why)) if why.contains("outside")));
    assert_eq!(fs::read_to_string(outside.join("q2_the_goat_on_the_roof.toml")).expect("a quest"), before);

    // A link with the name of the file that is written first.
    fs::remove_file(content.join("quests")).expect("the link");
    fs::rename(&outside, content.join("quests")).expect("our own copy");
    let victim = content.join("../victim");
    fs::write(&victim, "mine").expect("a file");
    std::os::unix::fs::symlink(&victim, content.join("quests/q2_the_goat_on_the_roof.toml.part")).expect("a link");
    set(&content, &edit, None).expect("the link is not followed");
    assert_eq!(fs::read_to_string(&victim).expect("a file"), "mine");

    // The page is in a folder that is somewhere else.
    let (story, elsewhere) = (content.join("../docs/story"), content.join("../elsewhere"));
    fs::rename(&story, &elsewhere).expect("our own copy");
    std::os::unix::fs::symlink(elsewhere.canonicalize().expect("a folder"), &story).expect("a link");
    let before = (read(&content, Q2), page(&content));
    let refusal = set(&content, &says("Q2-310", "None of it."), None).expect_err("the page is outside");
    assert!(refusal.why().contains("prologue.md is outside"), "{refusal:?}");
    assert!((read(&content, Q2), page(&content)) == before);
}

#[test]
fn a_change_that_nobody_owned_up_to_is_noticed() {
    let content = copy("noticed");
    lock(&content, "Q2-310", None).expect("it is there");
    set(&content, &how("Q2-371", "over his shoulder"), None).expect("a direction");
    let edited = read(&content, Q2).replace("what he leaves", "what is left").replace("Next year.", "Next month.");
    fs::write(content.join(Q2), edited).expect("our own copy");
    let entries = read(&content, "lines.toml") + "\n[Q9-010]\nby = \"ai\"\nwords = \"00000000\"\n";
    fs::write(content.join("lines.toml"), entries).expect("our own copy");

    let library = Library::open(Some(content.clone())).expect("good content");
    let lines = Lines::read(&content).expect("good entries");
    let problems = lines.problems(&library.content);

    assert_eq!(problems.len(), 2, "{problems:?}");
    assert!(problems[0].contains("Q2-310 is locked, and it has changed"));
    assert!(problems[1].contains("Q9-010: there is no such line"));
    assert_eq!(lines.notes(&library.content).len(), 1);
    assert!(lines.notes(&library.content)[0].contains("Q2-371"));
}

#[test]
fn a_lock_is_about_how_it_is_said_too() {
    let content = copy("direction");
    let changed = |from: &str, to: &str| {
        let text = read(&content, Q2);
        assert!(text.contains(from), "{from}");
        fs::write(content.join(Q2), text.replacen(from, to, 1)).expect("our own copy");
        let library = Library::open(Some(content.clone())).expect("good content");
        Lines::read(&content).expect("good entries").problems(&library.content)
    };
    lock(&content, "Q2-112", None).expect("it is there");
    lock(&content, "Q2-310", None).expect("it is there");

    let problems = changed("how = \"softer\"", "how = \"louder\"");
    assert!(matches!(&problems[..], [problem] if problem.contains("Q2-112 is locked")), "{problems:?}");
    assert_eq!(changed("how = \"louder\"", "how = \"softer\""), Vec::<String>::new());

    // One that comes from nowhere.
    let problems =
        changed("says = \"You can have what he leaves.\"", "says = \"You can have what he leaves.\", how = \"kindly\"");
    assert!(matches!(&problems[..], [problem] if problem.contains("Q2-310 is locked")), "{problems:?}");
}

#[test]
fn the_page_and_the_quests_agree() {
    let content = copy("page");
    let problems = || {
        let library = Library::open(Some(content.clone())).expect("good content");
        Prologue::read(&content).expect("the page").problems(&library.content)
    };
    assert_eq!(problems(), Vec::<String>::new());

    let page = content.join("../docs/story/prologue.md");
    let text = fs::read_to_string(&page).expect("the page");
    let right = [
        ("**Mum** · You can have what he leaves.", "**Mum** · You can have what is left."),
        ("`Q2-320` · **Boy**", "`Q2-320` · **Dad**"),
        ("(softer)", "(louder)"),
        ("- `Q2-371` · **Boy** · Next year.\n", ""),
        ("- `Q2-410` ·", "- `Q2-999` · **Dad** · Hm.\n- `Q2-410` ·"),
    ];
    let wrong = right.iter().fold(text, |text, (right, wrong)| {
        assert!(text.contains(right), "{right}");
        text.replacen(right, wrong, 1)
    });
    fs::write(&page, wrong).expect("our own copy");

    let problems = problems();
    let ids: Vec<bool> = ["Q2-112", "Q2-310", "Q2-320", "Q2-371", "Q2-999"]
        .iter()
        .map(|id| problems.iter().any(|problem| problem.contains(id)))
        .collect();
    assert_eq!((ids, problems.len()), (vec![true; 5], 5), "{problems:?}");
}
