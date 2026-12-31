//! The program itself, used the way a person or an agent would.

use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;

/// A folder of its own for one test, empty at the start.
fn desk(name: &str) -> PathBuf {
    let folder = Path::new(env!("CARGO_TARGET_TMPDIR")).join(name);

    if folder.exists() {
        std::fs::remove_dir_all(&folder).expect("an old folder of ours");
    }

    std::fs::create_dir_all(&folder).expect("a new folder");

    folder
}

/// The content folder of the repository.
fn content() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content")
}

fn rpg(desk: &Path, arguments: &[&str]) -> Output {
    rpg_with(&content(), desk, arguments)
}

fn rpg_with(content: &Path, desk: &Path, arguments: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_rpg"))
        .current_dir(desk)
        .arg("--content")
        .arg(content)
        .args(arguments)
        .output()
        .expect("the program runs")
}

/// Runs a command that should work, and returns what it printed.
fn good(desk: &Path, arguments: &[&str]) -> String {
    let output = rpg(desk, arguments);
    let said = String::from_utf8_lossy(&output.stdout).trim_end().to_owned();

    assert!(output.status.success(), "{arguments:?} said {said} {}", String::from_utf8_lossy(&output.stderr));

    said
}

fn code(desk: &Path, arguments: &[&str]) -> Option<i32> {
    rpg(desk, arguments).status.code()
}

#[test]
fn a_person_can_play_from_the_start_to_the_spring() {
    let desk = desk("play");

    assert!(good(&desk, &["start", "quest1-start", "play.json"]).contains("the game board"));
    assert!(good(&desk, &["step", "play.json", "--until", "at q1_first_pit"]).contains("Your turn, Etebom."));
    assert!(good(&desk, &["act", "play.json", "look", "at", "pit_big"]).contains("[use] Say it."));
    let sent = good(&desk, &["act", "play.json", "use", "--until", "quest q1 fetch"]);
    assert!(sent.contains("at \"fetch\". Etebom has a bad knee."));
    good(&desk, &["act", "play.json", "run", "to", "shed_corner", "--until", "near hero shed_corner 0.6"]);
    good(&desk, &["act", "play.json", "run", "to", "leaf_patch", "--until", "not open leaf_patch"]);
    assert!(good(&desk, &["events", "play.json", "--since", "60"]).contains("Oh! All of you?"));
    assert!(good(&desk, &["map", "play.json", "--around", "hero"]).contains('@'));
    assert!(good(&desk, &["inspect", "play.json", "goat"]).contains("why"));
}

#[test]
fn a_person_can_hold_the_button_and_choose_from_a_list() {
    let desk = desk("hold");

    assert!(good(&desk, &["start", "quest2-palm", "palm.json"]).contains("[hold] Give her your hand."));
    assert_eq!(code(&desk, &["act", "palm.json", "use"]), Some(1), "a tap is not enough");
    assert!(good(&desk, &["act", "palm.json", "hold", "--seconds", "1"]).contains("The button is down: 1.0 of 3.3 s."));
    assert!(good(&desk, &["act", "palm.json", "release"]).contains("LET GO: press"));
    assert!(good(&desk, &["act", "palm.json", "hold", "--until", "is wall_clay printed"]).contains("DONE: press"));

    good(&desk, &["start", "quest2-parcel", "parcel.json"]);
    let asked = good(&desk, &["act", "parcel.json", "use", "give", "--until", "at q2_message_style"]);
    assert!(asked.contains("> 1. Exactly.\n    2. Make it nicer.\n    3. Ask him."), "{asked}");
    assert!(good(&desk, &["act", "parcel.json", "choose", "down"]).contains("> 2. Make it nicer."));
    assert!(good(&desk, &["act", "parcel.json", "use"]).contains("He brings your words with sauce."));
}

#[test]
fn the_automatic_player_picks_what_it_is_told_to() {
    let desk = desk("picks");
    let said = good(&desk, &["autoplay", "quest2-listen", "--pick", "name_umo"]);

    assert!(said.contains("That was his dog."), "{said}");
    assert!(good(&desk, &["autoplay", "quest2-listen", "--pick", "name_nyong"]).contains("He knew the fourth name"));
    assert_eq!(code(&desk, &["autoplay", "--pick", "name_bob"]), Some(2));
}

#[test]
fn a_person_can_carry_a_stone_and_throw_it() {
    let desk = desk("stone");
    good(&desk, &["start", "quest2-parcel", "beach.json"]);
    good(&desk, &["act", "beach.json", "walk", "to", "beach_stone", "--until", "near hero beach_stone 1"]);
    good(&desk, &["act", "beach.json", "look", "at", "beach_stone"]);

    let has_it = good(&desk, &["act", "beach.json", "use", "carry"]);
    assert!(has_it.contains("He has a flat stone in his hand."), "{has_it}");
    let put_down = good(&desk, &["act", "beach.json", "put", "down", "--out", "dropped.json"]);
    assert!(put_down.contains("A flat stone comes to rest at"), "{put_down}");

    good(&desk, &["act", "beach.json", "walk", "to", "31,92", "--until", "near hero open_water 13"]);
    good(&desk, &["act", "beach.json", "look", "at", "open_water"]);
    let thrown = good(&desk, &["act", "beach.json", "use", "throw", "--until", "did uyai throw_a_stone 1"]);
    assert!(thrown.contains("DONE: throw, the open water, now ringed."), "{thrown}");
    assert!(thrown.contains("Uyai DOES IT TOO: throw, the open water."), "{thrown}");
}

/// A copy of the content and of the pages it is compared with, with some mistakes.
fn content_with(desk: &Path, mistakes: &[(&str, &str, &str)]) -> PathBuf {
    let from = content().join("..");

    for folder in ["content/places", "content/quests", "content/scenarios", "docs/story"] {
        std::fs::create_dir_all(desk.join(folder)).expect("a folder");
    }

    for path in [
        "content/cast.toml",
        "content/items.toml",
        "content/places/village.toml",
        "content/quests/q1_the_shy_leaf.toml",
        "content/quests/q2_the_goat_on_the_roof.toml",
        "content/scenarios/quest1-start.json",
        "docs/places.md",
        "docs/story/prologue.md",
    ] {
        let mut text = std::fs::read_to_string(from.join(path)).expect(path);

        for (_, right, wrong) in mistakes.iter().filter(|(file, ..)| *file == path) {
            assert!(text.contains(right), "{path} has no {right:?} to break");
            text = text.replacen(right, wrong, 1);
        }

        std::fs::write(desk.join(path), text).expect(path);
    }

    desk.join("content")
}

/// Every name in it is right, and it is still not good enough.
#[test]
fn check_finds_a_dull_stretch_and_a_deed_that_nobody_notices() {
    let desk = desk("dull");
    // The swept clay is nowhere near the path, and Mum has stopped listening.
    let content = content_with(
        &desk,
        &[
            (MAP, "at = [112, 137.4]", "at = [4, 4]"),
            ("content/quests/q2_the_goat_on_the_roof.toml", r#""did hero pull_a_face 1", "#, ""),
        ],
    );

    let checked = rpg_with(&content, &desk, &["check"]);
    let said = String::from_utf8_lossy(&checked.stdout);

    assert_eq!(checked.status.code(), Some(1), "{said}");
    assert!(said.contains("a careful player has nothing in reach for "), "{said}");
    assert!(said.contains("nothing ever notices pull_a_face."), "{said}");
    // It is about the whole story, so it isn't in the way of one scenario.
    assert_eq!(rpg_with(&content, &desk, &["check", "quest1-start"]).status.code(), Some(0));
}

const MAP: &str = "content/places/village.toml";
const PAGE: &str = "docs/places.md";

/// The models are not in the repository. The table of what is in them is.
#[test]
fn check_holds_the_things_to_the_table_of_models() {
    let desk = desk("models");
    let content = content_with(
        &desk,
        &[
            // Two names that are not in the table.
            (MAP, "node = \"spear\"\n", "node = \"speer\"\n"),
            (MAP, r#"node = "canoe_long""#, r#"node = "canoe_lung""#),
            // One thing has moved on the map, and one in the model.
            (MAP, "at = [42.65, 93.32, 0.17]", "at = [42.65, 94.02, 0.17]"),
            (PAGE, "(−0.780, −0.254, −9.700)", "(−0.780, −0.254, −10.900)"),
            // One is nowhere in particular, and nobody knows what another looks like.
            (PAGE, "Scene. Middle (−3.180, 1.000, −4.700)", "Scene"),
            (MAP, "shows.polished = ", "shows.dusty = "),
        ],
    );

    let checked = rpg_with(&content, &desk, &["check"]);
    let said = String::from_utf8_lossy(&checked.stdout);
    assert_eq!(checked.status.code(), Some(1), "{said}");

    for expected in [
        r#"gift: the table in docs/places.md has no "speer""#,
        r#"long_rope: the table in docs/places.md has no "canoe_lung""#,
        r#"loose_log is 0.70 m from its model, "loose_log", which is at [42.65, 93.32]. 0.5 m is the most"#,
        r#"crab_basket is 1.20 m from its model, "basket_creek""#,
        r#"hanging_net: the table in docs/places.md doesn't say where "rack_a_nets" is"#,
        r#"nobody can draw mended_canoe when it is "polished". Say what that looks like under its `shows`"#,
    ] {
        assert!(said.contains(expected), "expected {expected:?}, but it said:\n{said}");
    }
}

/// It can't tell, and that is not the same as all being well.
#[test]
fn check_needs_the_table() {
    let desk = desk("no_table");
    let content = content_with(&desk, &[(PAGE, "### What moves at the Landing", "### What is left of it")]);
    let checked = rpg_with(&content, &desk, &["check"]);
    let said = String::from_utf8_lossy(&checked.stdout);

    assert_eq!(checked.status.code(), Some(1), "{said}");
    assert!(said.contains("docs/places.md has no \"### What moves at the Landing\""), "{said}");
}

#[test]
fn check_needs_the_page_that_the_table_is_on() {
    let desk = desk("no_page");
    let content = content_with(&desk, &[]);
    std::fs::remove_file(desk.join(PAGE)).expect("our own copy");
    let checked = rpg_with(&content, &desk, &["check"]);
    let said = String::from_utf8_lossy(&checked.stdout);

    assert_eq!(checked.status.code(), Some(1), "{said}");
    assert!(said.contains("places.md"), "{said}");
}

/// Every command about a script, and what `check` makes of what they did.
#[test]
fn a_line_can_be_changed_and_locked() {
    const SCRIPT: &str = "content/quests/q2_the_goat_on_the_roof.toml";
    const PROLOGUE: &str = "docs/story/prologue.md";

    let desk = desk("script");
    let content = content_with(&desk, &[]);
    let read = |path: &str| std::fs::read_to_string(desk.join(path)).expect(path);
    let run = |arguments: &[&str]| {
        let output = rpg_with(&content, &desk, arguments);

        (output.status.code(), String::from_utf8_lossy(&output.stdout).into_owned())
    };
    let set = |more: &[&str]| run(&[&["script", "set", "Q2-310", "--by", "owner"], more].concat());

    let (code, said) = run(&["script", "show", "q2"]);
    assert_eq!(code, Some(0));
    assert!(said.contains("Q2-310  Mum: You can have what he leaves.\n"), "{said}");
    assert!(said.contains("    [He is given a warm leaf parcel.]\n"), "{said}");
    assert!(!said.contains("Q1-010"), "that is another quest");
    assert_eq!(run(&["script", "show", "q9"]).0, Some(2));

    // The page has to be told too, and it says how.
    let (code, said) = set(&["--says", "You can have whatever he leaves."]);
    assert_eq!(code, Some(0), "{said}");
    assert!(said.contains("Until the page says so too"), "{said}");
    let checked = run(&["check"]);
    assert_eq!(checked.0, Some(1));
    assert!(checked.1.contains("prologue.md:"), "{}", checked.1);
    assert!(checked.1.contains("In the quests it is Mum: You can have whatever he leaves."), "{}", checked.1);
    std::fs::write(desk.join(PROLOGUE), read(PROLOGUE).replace("what he leaves", "whatever he leaves"))
        .expect("a page");

    assert_eq!(run(&["script", "lock", "Q2-310"]).0, Some(0));
    let (code, said) = set(&["--says", "None of it."]);
    assert_eq!((code, said.contains("Q2-310 is locked")), (Some(1), true), "{said}");
    assert_eq!(run(&["check"]).0, Some(0), "a locked line that hasn't changed is good");

    // Behind its back.
    std::fs::write(desk.join(SCRIPT), read(SCRIPT).replace("whatever he leaves", "what he leaves")).expect("a quest");
    std::fs::write(desk.join(PROLOGUE), read(PROLOGUE).replace("whatever he leaves", "what he leaves"))
        .expect("a page");
    let checked = run(&["check"]);
    assert_eq!(checked.0, Some(1));
    assert!(checked.1.contains("Q2-310 is locked, and its words have changed"), "{}", checked.1);

    // Unlocked, it is only worth a mention.
    assert_eq!(run(&["script", "unlock", "Q2-310"]).0, Some(0));
    let checked = run(&["check"]);
    assert_eq!(checked.0, Some(0), "{}", checked.1);
    assert!(checked.1.contains("Note: lines.toml: the words of Q2-310 have changed"), "{}", checked.1);

    // It has to be a change, and somebody's.
    assert_eq!(set(&[]).0, Some(2));
    assert_eq!(run(&["script", "set", "Q2-310", "--says", "Hm."]).0, Some(2));
}

#[test]
fn a_game_can_branch_and_go_back() {
    let desk = desk("branch");
    good(&desk, &["start", "quest1-spring", "here.json"]);
    let before = good(&desk, &["hash", "here.json"]);

    good(&desk, &["act", "here.json", "run", "to", "leaf_patch", "--seconds", "2", "--out", "ran.json"]);
    good(&desk, &["act", "here.json", "walk", "to", "leaf_patch", "--seconds", "2", "--out", "walked.json"]);

    assert_eq!(good(&desk, &["hash", "here.json"]), before);
    assert_eq!(code(&desk, &["assert", "ran.json", "startled hero leaf_patch 1"]), Some(0));
    assert_eq!(code(&desk, &["assert", "walked.json", "startled hero leaf_patch 1"]), Some(1));
}

#[test]
fn a_game_can_be_recorded_and_replayed() {
    let desk = desk("replay");
    good(&desk, &["autoplay", "--hasty", "--out", "done.json"]);
    std::fs::write(desk.join("steps.json"), good(&desk, &["record", "done.json"])).expect("a recording");
    good(&desk, &["replay", "quest1-start", "steps.json", "--out", "again.json"]);

    assert_eq!(good(&desk, &["hash", "done.json"]), good(&desk, &["hash", "again.json"]));
    // From the wrong place, the first thing he did makes no sense.
    assert_eq!(code(&desk, &["replay", "quest1-spring", "steps.json"]), Some(1));
}

#[test]
fn every_command_can_answer_in_json() {
    let desk = desk("json");
    good(&desk, &["start", "quest1-start", "play.json"]);
    std::fs::write(desk.join("steps.json"), good(&desk, &["record", "play.json"])).expect("a recording");

    let commands: [&[&str]; 15] = [
        &["list"],
        &["check"],
        &["start", "quest1-start", "play.json"],
        &["step", "play.json", "--ticks", "1"],
        &["act", "play.json", "look", "at", "goat"],
        &["inspect", "play.json"],
        &["inspect", "play.json", "nkoyo"],
        &["events", "play.json"],
        &["map", "play.json"],
        &["record", "play.json"],
        &["replay", "quest1-start", "steps.json"],
        &["assert", "play.json", "looking hero goat"],
        &["hash", "play.json"],
        &["verbs"],
        &["script", "show", "q2"],
    ];

    for command in commands {
        let said = good(&desk, &[&["--json"], command].concat());
        let json: Result<Value, _> = serde_json::from_str(&said);

        assert!(json.is_ok(), "{command:?} said {said}");
    }

    let wrong = rpg(&desk, &["--json", "inspect", "nowhere.json"]);
    let json: Value = serde_json::from_slice(&wrong.stdout).expect("errors are JSON too");

    assert_eq!(wrong.status.code(), Some(2));
    assert!(json["error"].as_str().is_some_and(|error| error.contains("nowhere.json")));
}

#[test]
fn the_exit_code_says_what_went_wrong() {
    let desk = desk("codes");
    good(&desk, &["start", "quest1-start", "play.json"]);
    good(&desk, &["step", "play.json", "--ticks", "1"]);
    let before = good(&desk, &["hash", "play.json"]);

    // No: he may not walk yet, and refusing him changes nothing.
    assert_eq!(code(&desk, &["act", "play.json", "walk", "north"]), Some(1));
    assert_eq!(good(&desk, &["hash", "play.json"]), before);

    // No: it did not happen in time.
    assert_eq!(code(&desk, &["step", "play.json", "--until", "quest q1 done", "--limit", "1"]), Some(1));

    // These make no sense, which is not the same as no.
    assert_eq!(code(&desk, &["assert", "play.json", "quest q9 done"]), Some(2));
    assert_eq!(code(&desk, &["assert", "play.json", "is it raining"]), Some(2));
    assert_eq!(code(&desk, &["act", "play.json", "dance"]), Some(2));
    assert_eq!(code(&desk, &["step", "play.json"]), Some(2));
}
