//! The real content, and a few ways to push a game along.

#![allow(dead_code, reason = "each test file uses some of these")]

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use rpg_core::autoplay::{Player, Style};
use rpg_core::{Action, Condition, Content, Event, HERO, History, Scenario, Vec3, ticks};

/// The content folder of the repository.
pub(crate) fn folder() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content")
}

#[expect(clippy::disallowed_methods, reason = "a test may read files. The simulation may not")]
pub(crate) fn read(path: &str) -> String {
    std::fs::read_to_string(folder().join(path)).expect(path)
}

/// The text of every content file.
pub(crate) fn files() -> BTreeMap<String, String> {
    const FILES: [&str; 5] = [
        "cast.toml",
        "items.toml",
        "places/village.toml",
        "quests/q1_the_shy_leaf.toml",
        "quests/q2_the_goat_on_the_roof.toml",
    ];

    FILES.map(|path| (path.to_owned(), read(path))).into()
}

pub(crate) fn content() -> Content {
    Content::load(&files()).unwrap_or_else(|problems| panic!("{problems}"))
}

pub(crate) fn scenario(name: &str, content: &Content) -> Scenario {
    let path = format!("scenarios/{name}.json");

    Scenario::parse(&path, &read(&path), content).unwrap_or_else(|problems| panic!("{problems}"))
}

/// Does what a person would type.
pub(crate) fn act(game: &mut Scenario, content: &Content, action: &str) -> Vec<Event> {
    let action: Action = action.parse().expect(action);

    game.act(content, &action)
}

pub(crate) fn wait(game: &mut Scenario, content: &Content, seconds: f64) {
    for _ in 0..ticks(seconds) {
        game.step(content, None);
    }
}

pub(crate) fn is(game: &Scenario, content: &Content, condition: &str) -> bool {
    let condition: Condition = condition.parse().expect(condition);
    condition.check(content).expect("a condition that makes sense");

    condition.holds(&game.state, content)
}

/// Lets time pass until something is true, or fails after two minutes.
pub(crate) fn wait_until(game: &mut Scenario, content: &Content, condition: &str) {
    for _ in 0..ticks(120.0) {
        if is(game, content, condition) {
            return;
        }

        game.step(content, None);
    }

    panic!("never happened: {condition}");
}

/// An automatic player who picks these, and the first of everything else.
pub(crate) fn player(style: Style, picks: &[&str]) -> Player {
    Player { picks: picks.iter().map(|pick| (*pick).to_owned()).collect(), style }
}

/// One tick of the automatic player, who must never ask for the impossible.
pub(crate) fn play(game: &mut Scenario, content: &Content, player: &Player) {
    let action = player.decide(&game.state, content);
    let events = game.step(content, action.as_ref());
    let refused = events.iter().find(|event| matches!(event, Event::Refused { .. }));

    assert_eq!(refused, None, "a person could not have done that either");
}

/// Lets the automatic player finish the story. Returns whether it did.
pub(crate) fn finish(game: &mut Scenario, content: &Content, player: &Player) -> bool {
    for _ in 0..ticks(1800.0) {
        if Player::is_finished(&game.state) {
            return true;
        }

        play(game, content, player);
    }

    false
}

/// Lets the automatic player go on until something is true, or fails.
pub(crate) fn play_until(game: &mut Scenario, content: &Content, player: &Player, condition: &str) {
    for _ in 0..ticks(1800.0) {
        if is(game, content, condition) {
            return;
        }

        play(game, content, player);
    }

    panic!("{player:?} never got to: {condition}");
}

/// Saves it, and loads what was saved.
pub(crate) fn reload(game: &Scenario, content: &Content) -> Scenario {
    let loaded =
        Scenario::parse("saved.json", &game.to_json(), content).unwrap_or_else(|problems| panic!("{problems}"));
    assert_eq!(loaded, *game);

    loaded
}

/// Every line said so far, in order.
pub(crate) fn lines(game: &Scenario) -> Vec<&str> {
    game.history
        .events
        .iter()
        .filter_map(|happened| match &happened.event {
            Event::Said { line, .. } => Some(line.as_str()),
            _ => None,
        })
        .collect()
}

/// Puts somebody down somewhere, with nothing on their mind.
pub(crate) fn put(game: &mut Scenario, who: &str, x: f64, y: f64) {
    let person = game.state.cast.get_mut(who).expect(who);

    person.at = Vec3::new(x, y, 0.0);
    person.going = None;
    person.sits_on = None;
}

/// Looks at something and does it, for as long as it takes.
pub(crate) fn touch(game: &mut Scenario, content: &Content, verb: &str, on: &str) -> Vec<Event> {
    act(game, content, &format!("look at {on}"));

    let prompts = game.state.prompts(content);
    let prompt = prompts.iter().find(|prompt| prompt.verb == verb);
    let hold = prompt.unwrap_or_else(|| panic!("nobody offers to {verb} {on}: {prompts:?}")).hold_ticks;

    if hold == 0 {
        return tap(game, content, &format!("use {verb}"));
    }

    let before = game.history.events.len();
    act(game, content, &format!("hold {verb}"));

    for _ in 0..hold {
        game.step(content, None);
    }

    game.history.events[before..].iter().map(|happened| happened.event.clone()).collect()
}

/// Taps the button, and waits while he goes up to it and until his hands are on it.
/// Returns what happened up to then.
pub(crate) fn tap(game: &mut Scenario, content: &Content, action: &str) -> Vec<Event> {
    let before = game.history.events.len();
    act(game, content, action);

    for _ in 0..ticks(5.0) {
        if game.state.pressing.is_none() {
            break;
        }

        game.step(content, None);
    }

    assert_eq!(game.state.pressing, None, "he never got there");

    game.history.events[before..].iter().map(|happened| happened.event.clone()).collect()
}

/// Whether anybody has done this to this.
pub(crate) fn has_done(game: &Scenario, by: &str, verb: &str, thing: &str) -> bool {
    game.history.events.iter().any(|happened| {
        matches!(&happened.event, Event::Did { who, verb: word, on, .. } if who == by && word == verb && on == thing)
    })
}

/// On the way to the Landing with the parcel, and Uyai three steps behind.
pub(crate) fn on_the_way(content: &Content, x: f64, y: f64) -> Scenario {
    let mut game = scenario("quest2-palm", content);
    play_until(&mut game, content, &player(Style::Careful, &[]), "done q2_the_parcel");
    act(&mut game, content, "stop");
    game.history = History::default();
    put(&mut game, HERO, x, y);
    put(&mut game, "uyai", x + 1.6, y);

    game
}
