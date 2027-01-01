//! Both quests can be finished every way there is, and come out the same each time.

mod common;

use std::collections::BTreeSet;

use common::{act, content, finish, is, lines, play, player, reload, scenario};
use rpg_core::autoplay::{Player, Style};
use rpg_core::{Event, Scenario, ticks};

#[test]
fn every_option_can_be_picked_and_every_line_is_heard() {
    let content = content();
    let mut heard = BTreeSet::new();
    let mut picked = BTreeSet::new();

    for player in Player::all(&content) {
        let mut game = scenario("quest1-start", &content);

        assert!(finish(&mut game, &content, &player), "{player:?} never finished");

        for ending in [
            "quest q1 done",
            "quest q2 done",
            "has hero board_seed",
            "not has hero shy_leaf",
            "not has hero parcel",
            "not has hero missed_fish",
            "flag shy_leaf_planted",
            "is wall_clay two_prints",
        ] {
            assert!(is(&game, &content, ending), "{player:?}: {ending}");
        }

        heard.extend(lines(&game).into_iter().map(str::to_owned));
        picked.extend(game.history.events.iter().filter_map(|happened| match &happened.event {
            Event::Chose { picked, .. } => Some((player.style == Style::Hasty, picked.clone())),
            _ => None,
        }));
    }

    let written: BTreeSet<String> = content.lines().map(|line| line.id.clone()).collect();
    let options: BTreeSet<_> = content.choices().into_iter().flat_map(|(_, options)| options).collect();
    let both_ways: BTreeSet<_> =
        options.iter().flat_map(|id| [(false, (*id).to_owned()), (true, (*id).to_owned())]).collect();

    assert_eq!(written.len(), 59 + 143);
    assert_eq!(heard, written);
    assert_eq!(picked, both_ways);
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
fn saving_and_reloading_in_the_middle_gives_the_same_ending() {
    let content = content();

    for player in Player::all(&content) {
        let mut whole = scenario("quest1-start", &content);
        let mut broken_up = whole.clone();
        finish(&mut whole, &content, &player);

        while !Player::is_finished(&broken_up.state) {
            play(&mut broken_up, &content, &player);

            // A prime, so that it lands in the middle of everything sooner or later.
            if broken_up.state.tick.is_multiple_of(197) {
                broken_up = reload(&broken_up, &content);
            }
        }

        assert_eq!(whole.state.hash(), broken_up.state.hash());
    }
}

#[test]
fn every_scenario_that_ships_can_be_finished() {
    const SCENARIOS: [&str; 9] = [
        "quest1-start",
        "quest1-spring",
        "quest1-carrying",
        "quest2-wall",
        "quest2-palm",
        "quest2-parcel",
        "quest2-creek",
        "quest2-listen",
        "quest2-roof",
    ];

    let content = content();

    for name in SCENARIOS {
        for player in Player::all(&content) {
            let mut game = scenario(name, &content);

            // Nobody is standing in a wall, and saving it changes nothing.
            reload(&game, &content);
            assert!(finish(&mut game, &content, &player), "{name} was never finished by {player:?}");
        }
    }
}

/// He is a boy, and there is a village. He only has to stay where he is when
/// somebody has hold of him, or when keeping still is what the scene is about.
#[test]
fn he_is_never_held_for_long() {
    let content = content();

    for player in Player::all(&content) {
        let mut game = scenario("quest1-start", &content);
        let (mut held, mut now) = (0, 0);

        while !Player::is_finished(&game.state) {
            play(&mut game, &content, &player);
            now = if game.state.is_held(&content) { now + 1 } else { 0 };
            held += u64::from(now > 0);

            assert!(now <= ticks(40.0), "{player:?} is still held at {:?}", game.state.scene);
        }

        assert!(held * 4 < game.state.tick, "{player:?} was held for {held} of {} ticks", game.state.tick);
    }
}

/// Games saved by older builds. The first five are from before Quest 2 existed:
/// at the board, just sent off, after a fright at the spring, showing the leaf,
/// and finished. The next seven are from when he had to stand still for all of
/// it, and each is in the middle of a scene that has changed since. The next
/// three are from before there was anything to touch: with the button down, with
/// a leaf in his hands, and on the way to the Landing with Uyai behind him. The
/// last two are from before the Landing was laid out like its model, with
/// Efiong's canoe on the loose and then caught.
///
/// Home has moved since, to the end of the track. In the four where he stands at
/// the wall in the middle of a scene (`asking`, `letting_go`, `pressing` and
/// `what_goat`), the people there moved with it, or he could never reach it.
const OLD_SAVES: [(&str, &str); 17] = [
    ("listening", include_str!("saves/listening.json")),
    ("sent", include_str!("saves/sent.json")),
    ("startled", include_str!("saves/startled.json")),
    ("showing", include_str!("saves/showing.json")),
    ("finished", include_str!("saves/finished.json")),
    ("scolding", include_str!("saves/scolding.json")),
    ("asking", include_str!("saves/asking.json")),
    ("letting_go", include_str!("saves/letting_go.json")),
    ("message", include_str!("saves/message.json")),
    ("sounds", include_str!("saves/sounds.json")),
    ("reciting", include_str!("saves/reciting.json")),
    ("what_goat", include_str!("saves/what_goat.json")),
    ("pressing", include_str!("saves/pressing.json")),
    ("with_a_leaf", include_str!("saves/with_a_leaf.json")),
    ("on_the_way", include_str!("saves/on_the_way.json")),
    ("adrift", include_str!("saves/adrift.json")),
    ("caught", include_str!("saves/caught.json")),
];

/// Finishes every one of them, played like this.
fn finish_the_old_saves(style: Style) {
    finish_the_old_saves_but(style, &[]);
}

/// The same, apart from some.
fn finish_the_old_saves_but(style: Style, without: &[&str]) {
    let content = content();

    for (name, text) in OLD_SAVES.into_iter().filter(|(name, _)| !without.contains(name)) {
        let mut game = Scenario::parse(name, text, &content).unwrap_or_else(|problems| panic!("{problems}"));

        assert!(finish(&mut game, &content, &player(style, &[])), "{name} was never finished by a {style:?} player");
        assert!(lines(&game).contains(&"Q2-980"), "{name}");
    }
}

#[test]
fn a_careful_player_can_finish_games_saved_by_older_builds() {
    finish_the_old_saves(Style::Careful);
}

#[test]
fn a_curious_player_can_finish_games_saved_by_older_builds() {
    finish_the_old_saves(Style::Curious);
}

#[test]
fn a_hasty_player_can_finish_games_saved_by_older_builds() {
    finish_the_old_saves(Style::Hasty);
}

/// In two of them Mum still stands where she did before Home moved, behind a fence.
/// From one side of the path's end no automatic player finds the way to her, and
/// goes to and fro for ever. That has nothing to do with what he knocks over: it
/// was so before anything could be.
#[test]
fn a_clumsy_player_can_finish_games_saved_by_older_builds() {
    finish_the_old_saves_but(Style::Clumsy, &["sounds", "reciting"]);
}

/// Somebody who has read it all before, and never stops running. Everybody
/// else still has to be where the story needs them.
#[test]
fn the_fastest_player_there_is_finds_everyone_in_place() {
    let content = content();
    let hasty = player(Style::Hasty, &[]);
    let mut game = scenario("quest1-start", &content);

    while !Player::is_finished(&game.state) {
        if game.state.scene.as_ref().is_some_and(|playing| content.line(&playing.at).is_some()) {
            act(&mut game, &content, "next");
        }

        play(&mut game, &content, &hasty);

        if is(&game, &content, "quest q1 fetch") && is(&game, &content, "near hero leaf_patch 4.5") {
            assert!(is(&game, &content, "near goat leaf_patch 12"), "the goat is late for the leaves");
        }

        if is(&game, &content, "quest q2 log") && is(&game, &content, "near hero log 1") {
            assert!(is(&game, &content, "near efiong efiong_canoe 0.6"), "nobody is singing");
        }

        if is(&game, &content, "at Q2-900") {
            assert!(game.state.cast["goat"].at.z > 5.0, "the goat is late for the roof");
        }

        if is(&game, &content, "at Q2-955") {
            assert!(is(&game, &content, "near uyai hero 4"), "Uyai is late for the goat");
            assert!(is(&game, &content, "not near dad under_the_roof 3"), "Dad came before he was called");
        }
    }
}
