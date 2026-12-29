//! The real content, and a few ways to push a game along.

#![allow(dead_code, reason = "each test file uses some of these")]

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use rpg_core::autoplay::Player;
use rpg_core::{Action, Condition, Content, Event, Scenario, ticks};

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
    ["cast.toml", "items.toml", "places/village.toml", "quests/q1_the_shy_leaf.toml"]
        .map(|path| (path.to_owned(), read(path)))
        .into()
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

    game.step(content, Some(&action))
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

/// Lets the automatic player finish. Returns whether it did.
pub(crate) fn finish(game: &mut Scenario, content: &Content, player: &Player) -> bool {
    for _ in 0..ticks(900.0) {
        if Player::is_finished(&game.state) {
            return true;
        }

        let action = player.decide(&game.state, content);
        let events = game.step(content, action.as_ref());
        let refused = events.iter().find(|event| matches!(event, Event::Refused { .. }));

        assert_eq!(refused, None, "a person could not have done that either");
    }

    false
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
