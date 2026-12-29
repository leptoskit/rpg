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

/// Skips all the talking, then runs for the leaves by the shortest way there is.
fn sprint_to_the_spring(content: &Content, seed: u64) -> Scenario {
    let mut game = scenario("quest1-start", content);
    game.state.seed = seed;

    while is(&game, content, "not at q1_first_pit") {
        act(&mut game, content, "next");
    }

    act(&mut game, content, "look at pit_big");
    act(&mut game, content, "use");

    while is(&game, content, "not free") {
        act(&mut game, content, "next");
    }

    act(&mut game, content, "run to 93.6,128.4");
    wait_until(&mut game, content, "not pace hero run");
    act(&mut game, content, "run to leaf_patch");

    game
}

/// Presses the button on every tick until he has a leaf. Whatever he did on the
/// way, the goat must have been through first.
fn grab_the_first_leaf(game: &mut Scenario, content: &Content, how: &str) {
    for _ in 0..rpg_core::ticks(60.0) {
        if is(game, content, "has hero shy_leaf") {
            break;
        }

        act(game, content, "use");
    }

    assert!(is(game, content, "has hero shy_leaf"), "{how}: he never got one");
    assert!(is(game, content, "done q1_the_goat_did_it"), "{how}: he missed the goat");
    assert_eq!(lines(game).iter().filter(|line| **line == "Q1-220").count(), 1, "{how}");
}

/// "A goat wanders through once and shuts everything, so nobody gets it
/// perfect first time." Not even somebody who skips the talking and runs.
#[test]
fn nobody_lifts_a_leaf_before_the_goat_has_been_through() {
    let content = content();

    for seed in 0..12 {
        let arrived = sprint_to_the_spring(&content, seed);

        // He runs until it would frighten them, and walks the rest.
        for metres in ["4.05", "4.4", "6"] {
            let mut game = arrived.clone();
            wait_until(&mut game, &content, &format!("near hero leaf_patch {metres}"));
            act(&mut game, &content, "walk to leaf_patch");
            grab_the_first_leaf(&mut game, &content, &format!("seed {seed}, walking from {metres} m"));

            assert!(is(&game, &content, "startled goat leaf_patch 1"), "seed {seed}");
            assert!(is(&game, &content, "not startled hero leaf_patch 1"), "seed {seed}");
        }

        // He runs right in among them, and waits for the first to open.
        let mut game = arrived.clone();
        grab_the_first_leaf(&mut game, &content, &format!("seed {seed}, running all the way"));

        // He frightens them from the edge, and stops there.
        let mut game = arrived.clone();
        wait_until(&mut game, &content, "not open leaf_patch");
        act(&mut game, &content, "stop");
        wait_until(&mut game, &content, "open leaf_patch");
        act(&mut game, &content, "walk to leaf_patch");
        grab_the_first_leaf(&mut game, &content, &format!("seed {seed}, stopping at the edge"));

        // He frightens them, and walks round and round outside until they open.
        let mut game = arrived.clone();
        wait_until(&mut game, &content, "not open leaf_patch");
        act(&mut game, &content, "walk to 143,154");

        for corner in ["143,155", "143,154", "143,155", "143,154"].iter().cycle() {
            if is(&game, &content, "open leaf_patch") {
                break;
            }

            act(&mut game, &content, &format!("walk to {corner}"));
            wait(&mut game, &content, 0.5);
        }

        act(&mut game, &content, "walk to leaf_patch");
        grab_the_first_leaf(&mut game, &content, &format!("seed {seed}, pacing outside"));
    }
}

/// From any side, not only from the path.
#[test]
fn the_goat_beats_him_from_every_side() {
    let content = content();
    let sides = ["143,152", "143,157", "145,149", "149,148.5", "153,150", "154.5,153", "149,160.5", "146,159.5"];

    for side in sides {
        let text = common::read("scenarios/quest1-spring.json").replace(
            r#""hero": { "at": "spring_edge""#,
            &format!(r#""hero": {{ "at": [{}, 0]"#, side.replace(',', ", ")),
        );
        let mut game = Scenario::parse("side.json", &text, &content).unwrap_or_else(|problems| panic!("{problems}"));
        act(&mut game, &content, "walk to leaf_patch");

        grab_the_first_leaf(&mut game, &content, side);
        assert!(is(&game, &content, "startled goat leaf_patch 1"), "{side}");
    }
}

/// The story says she strolls. Her hooves only match the ground at these speeds.
#[test]
fn the_goat_never_runs() {
    let content = content();

    for player in Player::all(&content) {
        let mut game = scenario("quest1-start", &content);
        let mut touched_at = None;

        while !Player::is_finished(&game.state) {
            let action = player.decide(&game.state, &content);
            game.step(&content, action.as_ref());

            assert!(is(&game, &content, "not pace goat run"), "{player:?}");

            if touched_at.is_none() && is(&game, &content, "near goat leaf_patch 0.35") {
                touched_at = Some(game.state.tick);
                assert!(is(&game, &content, "pace goat walk"), "{player:?}");
            }
        }

        assert!(touched_at.is_some(), "{player:?} never met her");
    }
}

/// Skipping is for people who read faster than the voices speak. It must not
/// change what happens.
#[test]
fn skipping_every_line_of_a_held_scene_changes_nothing() {
    let content = content();
    let mut heard = scenario("quest1-start", &content);
    wait_until(&mut heard, &content, "at Q1-010");
    let mut skipped = heard.clone();
    wait_until(&mut heard, &content, "at q1_first_pit");

    while is(&skipped, &content, "not at q1_first_pit") {
        act(&mut skipped, &content, "next");
    }

    assert_eq!(heard.state, skipped.state);
    assert_eq!(heard.history.events, skipped.history.events);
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
