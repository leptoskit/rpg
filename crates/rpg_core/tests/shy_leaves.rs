//! How shy leaves behave, and what cannot be done with a rushed one.

mod common;

use common::{act, content, is, lines, scenario, wait, wait_until};
use rpg_core::{Content, Leaf, Scenario};

/// At the spring, with nobody else about.
fn alone_at_the_spring(content: &Content) -> Scenario {
    let mut game = scenario("quest1-spring", content);
    game.state.cast.retain(|who, _| who == "hero");

    game
}

fn open_leaves(game: &Scenario) -> usize {
    game.state.plants["leaf_patch"].leaves.iter().filter(|leaf| **leaf == Leaf::Open).count()
}

#[test]
fn running_at_them_shuts_them_all_four_metres_away() {
    let content = content();
    let mut game = alone_at_the_spring(&content);
    act(&mut game, &content, "run to leaf_patch");

    while is(&game, &content, "open leaf_patch") {
        assert_eq!(open_leaves(&game), 6, "one of them shut before the others");
        assert!(game.state.tick < 600, "he ran right up to them and they never shut");
        game.step(&content, None);
    }

    let distance = game.state.distance(&content, "hero", "leaf_patch").expect("a distance");

    assert!((3.9..=4.0).contains(&distance), "they shut at {distance} m");
    assert_eq!(open_leaves(&game), 0);
    assert_eq!(lines(&game), ["Q1-200"]);
}

#[test]
fn walking_up_to_them_leaves_them_open() {
    let content = content();
    let mut game = alone_at_the_spring(&content);
    act(&mut game, &content, "walk to leaf_patch");
    wait_until(&mut game, &content, "prompt");

    assert_eq!(open_leaves(&game), 6);

    act(&mut game, &content, "use");
    assert!(is(&game, &content, "has hero shy_leaf"));
    assert!(is(&game, &content, "open shy_leaf"));
    assert!(is(&game, &content, "quest q1 carry"));
    assert_eq!(open_leaves(&game), 5);
}

#[test]
fn they_open_one_at_a_time_after_six_still_seconds() {
    let content = content();
    let mut game = alone_at_the_spring(&content);
    act(&mut game, &content, "run to leaf_patch");
    wait_until(&mut game, &content, "not open leaf_patch");
    act(&mut game, &content, "stop");

    // The tick that stopped him was the first still one.
    wait(&mut game, &content, 6.0 - 2.0 / 60.0);
    assert_eq!(open_leaves(&game), 0);

    game.step(&content, None);
    assert_eq!(open_leaves(&game), 1);

    wait(&mut game, &content, 0.5);
    assert_eq!(open_leaves(&game), 2);

    wait(&mut game, &content, 2.0);
    assert_eq!(open_leaves(&game), 6);
}

#[test]
fn pacing_up_and_down_beside_them_never_opens_them() {
    let content = content();
    let mut game = alone_at_the_spring(&content);
    act(&mut game, &content, "run to leaf_patch");
    wait_until(&mut game, &content, "not open leaf_patch");

    for _ in 0..10 {
        act(&mut game, &content, "walk east");
        wait(&mut game, &content, 1.0);
        act(&mut game, &content, "walk west");
        wait(&mut game, &content, 1.0);
    }

    assert_eq!(open_leaves(&game), 0);
}

#[test]
fn a_shut_leaf_cannot_be_lifted() {
    let content = content();
    let mut game = alone_at_the_spring(&content);
    act(&mut game, &content, "run to leaf_patch");
    wait_until(&mut game, &content, "not pace hero run");

    let refused = act(&mut game, &content, "use");

    assert!(format!("{refused:?}").contains("Refused"), "{refused:?}");
    assert!(is(&game, &content, "not has hero shy_leaf"));
}

#[test]
fn a_rushed_leaf_cannot_be_handed_over_as_open() {
    let content = content();
    let mut game = scenario("quest1-carrying", &content);

    for spot in ["path_bend", "shed_turn", "shed_corner", "shed_step"] {
        act(&mut game, &content, &format!("run to {spot}"));
        wait_until(&mut game, &content, "not pace hero run");
    }

    // He is standing right in front of them, with his fist full of shut leaf.
    assert!(is(&game, &content, "near hero shed_step 2.5"));
    assert!(is(&game, &content, "not open shy_leaf"));

    wait(&mut game, &content, 5.9);
    assert!(is(&game, &content, "quest q1 carry"));
    assert!(is(&game, &content, "has hero shy_leaf"));
    assert!(!lines(&game).contains(&"Q1-400"), "they looked up at a shut leaf");
    assert!(lines(&game).contains(&"Q1-320"));

    wait_until(&mut game, &content, "at Q1-400");
    assert!(is(&game, &content, "open shy_leaf"));
}

#[test]
fn running_while_he_shows_it_shuts_it_and_the_scene_starts_again() {
    let content = content();
    let mut game = scenario("quest1-carrying", &content);

    for spot in ["path_bend", "shed_turn", "shed_corner", "shed_step"] {
        act(&mut game, &content, &format!("walk to {spot}"));
        wait_until(&mut game, &content, "not pace hero walk");
    }

    wait_until(&mut game, &content, "at q1_show_the_leaf");
    act(&mut game, &content, "run south");
    act(&mut game, &content, "stop");

    assert!(is(&game, &content, "not open shy_leaf"));
    assert!(is(&game, &content, "has hero shy_leaf"));
    assert_eq!(game.state.scene, None);

    wait_until(&mut game, &content, "at q1_show_the_leaf");
    wait_until(&mut game, &content, "at Q1-430");
    assert!(is(&game, &content, "not has hero shy_leaf"));
    assert_eq!(lines(&game).iter().filter(|line| **line == "Q1-400").count(), 2);
}

#[test]
fn nobody_walks_through_a_wall() {
    let content = content();
    let mut game = alone_at_the_spring(&content);
    let shed = &content.places["village"].obstacles.iter().find(|wall| wall.name == "the Meeting Shed");
    let shed = shed.expect("the Shed").shape;
    act(&mut game, &content, "run to by_the_board");

    for _ in 0..3600 {
        assert!(!shed.contains(game.state.hero().at));
        game.step(&content, None);
    }

    assert!(is(&game, &content, "near hero by_the_board 0.5"), "he never slid round it");
}
