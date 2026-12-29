//! Quest 1 can be finished every way there is, and comes out the same each time.

mod common;

use std::collections::BTreeSet;

use common::{act, content, files, finish, is, lines, scenario, wait, wait_until};
use rpg_core::autoplay::{Player, Style};
use rpg_core::{Content, Scenario};

#[test]
fn every_branch_can_be_finished_and_every_line_is_heard() {
    let content = content();
    let mut heard = BTreeSet::new();

    for player in Player::all(&content) {
        let mut game = scenario("quest1-start", &content);

        assert!(finish(&mut game, &content, &player), "{player:?} never finished");
        assert!(is(&game, &content, "quest q1 done"));
        assert!(is(&game, &content, "has hero board_seed"));
        assert!(is(&game, &content, "not has hero shy_leaf"));
        assert!(is(&game, &content, "flag shy_leaf_planted"));

        heard.extend(lines(&game).into_iter().map(str::to_owned));
    }

    let written: BTreeSet<String> = content.lines().map(|line| line.id.clone()).collect();

    assert_eq!(written.len(), 55);
    assert_eq!(heard, written);
}

#[test]
fn a_branch_changes_the_joke_and_then_rejoins() {
    let content = content();
    let line_after_forty = |pit: &str| {
        let mut game = scenario("quest1-start", &content);
        wait_until(&mut game, &content, "at q1_first_pit");
        act(&mut game, &content, &format!("look at {pit}"));
        act(&mut game, &content, "use");
        wait_until(&mut game, &content, "at Q1-070");

        lines(&game)[4..].join(" ")
    };

    assert_eq!(line_after_forty("pit_big"), "Q1-050a Q1-060 Q1-070");
    assert_eq!(line_after_forty("pit_near"), "Q1-050b Q1-060 Q1-070");
    assert_eq!(line_after_forty("pit_far"), "Q1-050b Q1-060 Q1-070");
}

#[test]
fn the_same_actions_give_the_same_state() {
    let content = content();

    for player in Player::all(&content) {
        let mut first = scenario("quest1-start", &content);
        let mut second = scenario("quest1-start", &content);
        let mut replayed = scenario("quest1-start", &content);
        finish(&mut first, &content, &player);
        finish(&mut second, &content, &player);
        replayed.replay(&content, &first.recording()).expect("a recording of the same scenario");

        assert_eq!(first.state.hash(), second.state.hash());
        assert_eq!(first.state, replayed.state);
        assert_eq!(first.history, replayed.history);
    }
}

#[test]
fn a_different_seed_is_a_different_afternoon() {
    let content = content();
    let player = Player { pit: "pit_big".to_owned(), style: Style::Careful };
    let goats: BTreeSet<String> = (0..20)
        .map(|seed| {
            let mut game = scenario("quest1-start", &content);
            game.state.seed = seed;

            assert!(finish(&mut game, &content, &player), "never finished with seed {seed}");
            assert!(lines(&game).contains(&"Q1-220"), "the goat stayed away with seed {seed}");

            format!("{:?}", game.state.cast["goat"].at)
        })
        .collect();

    assert!(goats.len() > 10, "the goat only ever ended up in {} places", goats.len());
}

#[test]
fn saving_and_reloading_in_the_middle_gives_the_same_ending() {
    let content = content();

    for player in Player::all(&content) {
        let mut whole = scenario("quest1-start", &content);
        let mut broken_up = whole.clone();
        finish(&mut whole, &content, &player);

        while !Player::is_finished(&broken_up.state) {
            let action = player.decide(&broken_up.state, &content);
            broken_up.step(&content, action.as_ref());

            // A prime, so that it lands in the middle of everything sooner or later.
            if broken_up.state.tick.is_multiple_of(97) {
                broken_up = reload(&broken_up, &content);
            }
        }

        assert_eq!(whole.state.hash(), broken_up.state.hash());
    }
}

fn reload(game: &Scenario, content: &Content) -> Scenario {
    let loaded = Scenario::parse("saved.json", &game.to_json(), content).expect("a saved game");
    assert_eq!(loaded, *game);

    loaded
}

#[test]
fn every_scenario_that_ships_can_be_finished() {
    let content = content();

    for name in ["quest1-start", "quest1-spring", "quest1-carrying"] {
        for player in Player::all(&content) {
            let mut game = scenario(name, &content);

            assert!(finish(&mut game, &content, &player), "{name} was never finished by {player:?}");
        }
    }
}

/// "A goat wanders through once and shuts everything, so nobody gets it
/// perfect first time." Not even somebody who skips the talking and runs.
#[test]
fn the_goat_beats_the_fastest_player_there_is() {
    let content = content();

    for seed in 0..20 {
        let mut game = scenario("quest1-start", &content);
        game.state.seed = seed;
        wait_until(&mut game, &content, "at q1_first_pit");
        act(&mut game, &content, "look at pit_big");
        act(&mut game, &content, "use");

        while is(&game, &content, "not free") {
            act(&mut game, &content, "next");
        }

        act(&mut game, &content, "run to shed_corner");
        wait_until(&mut game, &content, "near hero shed_corner 0.6");
        act(&mut game, &content, "run to leaf_patch");
        wait_until(&mut game, &content, "near hero leaf_patch 4.2");
        act(&mut game, &content, "walk to leaf_patch");
        wait_until(&mut game, &content, "not pace hero walk");

        assert!(is(&game, &content, "startled goat leaf_patch 1"), "seed {seed}");
        assert!(is(&game, &content, "not startled hero leaf_patch 1"), "seed {seed}");
        assert!(is(&game, &content, "not open leaf_patch"), "seed {seed}");
        assert!(is(&game, &content, "not prompt"), "seed {seed}");
    }
}

#[test]
fn the_boy_can_look_but_not_walk_while_the_old_people_talk() {
    let content = content();
    let mut game = scenario("quest1-start", &content);
    wait(&mut game, &content, 1.0);
    let before = game.state.hero().at;

    let refused = act(&mut game, &content, "run to spring");

    assert!(format!("{refused:?}").contains("he has to stay for this scene"), "{refused:?}");
    wait(&mut game, &content, 1.0);
    assert_eq!(game.state.hero().at, before);

    act(&mut game, &content, "look at goat");
    assert!(is(&game, &content, "looking hero goat"));
}

#[test]
fn a_choice_waits_for_as_long_as_it_takes() {
    let content = content();
    let mut game = scenario("quest1-start", &content);
    wait_until(&mut game, &content, "at q1_first_pit");

    act(&mut game, &content, "look at board");
    assert!(is(&game, &content, "not prompt"), "the board is not one of the options");
    let refused = act(&mut game, &content, "use");
    assert!(format!("{refused:?}").contains("nothing to use"), "{refused:?}");

    wait(&mut game, &content, 60.0);
    assert!(is(&game, &content, "at q1_first_pit"));
}

#[test]
fn efiong_only_teases_a_boy_who_is_walking() {
    let content = content();
    let said = |style: Style| {
        let mut game = scenario("quest1-start", &content);
        finish(&mut game, &content, &Player { pit: "pit_big".to_owned(), style });

        lines(&game).contains(&"Q1-300")
    };

    assert!(said(Style::Careful));
    assert!(!said(Style::Hasty));
}

#[test]
fn a_scenario_can_start_in_the_middle_of_a_scene() {
    let content = content();
    let text = common::read("scenarios/quest1-start.json")
        .replace(r#""quests": {"#, r#""scene": { "scene": "q1_the_step", "at": "Q1-130" }, "quests": {"#);
    let mut game = Scenario::parse("middle.json", &text, &content).unwrap_or_else(|problems| panic!("{problems}"));

    assert!(is(&game, &content, "not free"));
    wait(&mut game, &content, 1.0);
    assert!(is(&game, &content, "at Q1-130"), "the line was cut short");

    wait_until(&mut game, &content, "free");
    assert_eq!(lines(&game).first(), Some(&"Q1-140"));
    assert!(is(&game, &content, "quest q1 fetch"));
}

#[test]
fn a_scenario_only_needs_a_place_a_time_a_seed_and_a_hero() {
    let content = content();
    let text = r#"{ "version": 1, "title": "Alone", "state": { "place": "village", "day": 2,
        "time_of_day": "night", "seed": 7, "cast": { "hero": { "at": [40, 60, 0] } } } }"#;
    let mut game = Scenario::parse("alone.json", text, &content).unwrap_or_else(|problems| panic!("{problems}"));

    act(&mut game, &content, "walk to landing");
    wait_until(&mut game, &content, "still hero 0");

    assert!(is(&game, &content, "near hero landing 8"));
    assert_eq!(lines(&game), Vec::<&str>::new());
}

/// The rule is that a writer can move a landmark without touching the code.
#[test]
fn moving_a_landmark_moves_the_quest_with_it() {
    let mut files = files();
    let map = files.get_mut("places/village.toml").expect("the village");
    *map = map.replace("at = [93, 124]\n", "at = [93, 123.4]\n").replace("at = [128, 147]", "at = [126, 150]");

    let content = Content::load(&files).unwrap_or_else(|problems| panic!("{problems}"));
    let mut game = scenario("quest1-start", &content);

    assert!(finish(&mut game, &content, &Player { pit: "pit_big".to_owned(), style: Style::Careful }));
}
