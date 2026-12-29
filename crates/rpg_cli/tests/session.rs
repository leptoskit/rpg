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

fn rpg(desk: &Path, arguments: &[&str]) -> Output {
    let content = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content");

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

    let commands: [&[&str]; 13] = [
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
