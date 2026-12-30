//! What can be done to things is content. Everything here is added to the real
//! village as text, with no change to the code.

mod common;

use std::collections::BTreeMap;

use common::{act, files, is, reload, scenario, wait};
use rpg_core::{Content, Event, HERO, Scenario, Vec3};

const STOOL_DOOR_AND_LAMP: &str = r#"
[[thing]]
id = "mums_stool"
name = "Mum's stool"
at = [63.0, 113.7, 0.3]
loose = true

[[verb]]
id = "push_mums_stool"
on = "mums_stool"
verb = "push"
prompt = "Push it."
hands = "He leans on it with both hands."

[[verb]]
id = "sit_on_mums_stool"
on = "mums_stool"
verb = "sit"
prompt = "Sit down."
hands = "He drops onto it."

[[thing]]
id = "door"
name = "the street door"
at = [62.8, 114.5, 0.9]
state = "shut"

[[verb]]
id = "open_the_door"
on = "door"
verb = "open"
prompt = "Open it."
hands = "One flat hand, high up."
when = ["is door shut"]
becomes = "open"

[[verb]]
id = "shut_the_door"
on = "door"
verb = "shut"
prompt = "Shut it."
hands = "His heel, going past."
when = ["is door open"]
becomes = "shut"

[[thing]]
id = "lamp"
name = "the palm-oil lamp"
at = [64.4, 113.6, 0.6]
state = "out"

[[verb]]
id = "light_the_lamp"
on = "lamp"
verb = "light"
prompt = "Hold the flame to it."
hands = "One hand holds the light, and one keeps the wind off."
when = ["is lamp out"]
hold = 2
meanwhile = "catching"
becomes = "lit"
then = [{ give = "board_seed" }]
"#;

fn with(extra: &str) -> BTreeMap<String, String> {
    let mut files = files();
    files.get_mut("places/village.toml").expect("the village").push_str(extra);

    files
}

fn content() -> Content {
    Content::load(&with(STOOL_DOOR_AND_LAMP)).unwrap_or_else(|problems| panic!("{problems}"))
}

fn did(verb: &str, on: &str, is: Option<&str>) -> Event {
    let at = match on {
        "mums_stool" => Vec3::new(63.0, 113.7, 0.3),
        _ => Vec3::new(62.8, 114.5, 0.9),
    };

    Event::Did { who: HERO.to_owned(), verb: verb.to_owned(), on: on.to_owned(), is: is.map(str::to_owned), at }
}

fn verbs(game: &Scenario, content: &Content) -> Vec<String> {
    game.state.prompts(content).into_iter().map(|prompt| prompt.verb).collect()
}

#[test]
fn a_door_opens_and_shuts_and_stays_that_way() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    act(&mut game, &content, "look at door");

    assert_eq!(verbs(&game, &content), ["open"]);
    assert!(act(&mut game, &content, "use").contains(&did("open", "door", Some("open"))));
    assert_eq!(verbs(&game, &content), ["shut"]);
    assert!(is(&reload(&game, &content), &content, "is door open"));

    act(&mut game, &content, "use shut");
    assert!(is(&game, &content, "is door shut"));
}

#[test]
fn a_lamp_has_to_be_held_to_and_can_hand_something_over() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    act(&mut game, &content, "look at lamp");
    act(&mut game, &content, "hold light");
    assert!(is(&game, &content, "is lamp catching"));

    // Pressing twice is no quicker.
    let twice = act(&mut game, &content, "hold light");
    assert!(format!("{twice:?}").contains("the button is already down"), "{twice:?}");

    // He walks off with it still down.
    act(&mut game, &content, "run south");
    wait(&mut game, &content, 1.0);
    assert!(is(&game, &content, "is lamp out"));

    act(&mut game, &content, "walk to lamp");
    wait(&mut game, &content, 5.0);
    act(&mut game, &content, "hold light");
    wait(&mut game, &content, 2.0);
    assert!(is(&game, &content, "is lamp lit"));
    assert_eq!(game.state.hero().carrying.len(), 2);
}

#[test]
fn one_thing_can_have_several_verbs() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    act(&mut game, &content, "look at mums_stool");
    assert_eq!(verbs(&game, &content), ["push", "sit"]);

    let wrong = act(&mut game, &content, "use open");
    assert!(format!("{wrong:?}").contains("there is nothing to open here"), "{wrong:?}");

    act(&mut game, &content, "use sit");
    assert_eq!(game.state.hero().sits_on.as_deref(), Some("mums_stool"));
    act(&mut game, &content, "walk south");
    assert_eq!(game.state.hero().sits_on, None);
}

/// The core says that it was pushed. The engine rolls it, and says where it
/// stopped. That is an action, so a replay has it, and a save remembers it.
#[test]
fn a_moved_stool_stays_moved() {
    let content = content();
    let start = scenario("quest2-wall", &content);
    let mut game = start.clone();
    act(&mut game, &content, "look at mums_stool");
    assert!(act(&mut game, &content, "use push").contains(&did("push", "mums_stool", None)));

    let rest = act(&mut game, &content, "rest mums_stool 56.25,130.5");
    let at = Vec3::new(56.25, 130.5, 0.0);
    assert!(rest.contains(&Event::CameToRest { thing: "mums_stool".to_owned(), at }));
    assert_eq!(game.state.locate(&content, "mums_stool"), Some(at));
    assert_eq!(verbs(&game, &content), Vec::<String>::new(), "it is out of reach now");

    let loaded = reload(&game, &content);
    assert_eq!(loaded.state.locate(&content, "mums_stool"), Some(at));

    let mut replayed = start;
    replayed.replay(&content, &game.recording()).expect("a recording of the same scenario");
    assert_eq!(replayed.state.hash(), game.state.hash());
}

#[test]
fn a_thing_that_is_fixed_cannot_have_moved() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);

    for (action, why) in [
        ("rest door 60,110", "the street door is not `loose`"),
        ("rest mums_stool 300,10", "that is off the map"),
        ("rest moon 60,110", "there is no thing called \"moon\" here"),
    ] {
        let events = act(&mut game, &content, action);
        assert!(format!("{events:?}").replace('\\', "").contains(why), "{action}: {events:?}");
    }

    assert!(game.state.things.is_empty(), "nothing that was refused is remembered");
}

#[test]
fn a_mistake_in_a_verb_is_caught_when_it_loads() {
    let village = "places/village.toml: ";
    let cases = [
        (r#"on = "lamp""#, r#"on = "lampe""#, r#"light_the_lamp: there is no person, place or thing called "lampe""#),
        (r#"["is door open"]"#, r#"["is door opened"]"#, r#"shut_the_door: "door" is never "opened""#),
        (r#"["is door open"]"#, r#"["prompt"]"#, "shut_the_door: a verb cannot wait for `prompt`"),
        (
            r#"hands = "One flat hand, high up.""#,
            "",
            "open_the_door: `hands` is missing. Say what his hands do, for whoever animates it",
        ),
        ("hold = 2\n", "", "light_the_lamp: `meanwhile` is for a verb with a `hold`"),
        (r#"verb = "light""#, r#"verb = "set light to""#, "light_the_lamp: `verb` is one word"),
        (
            r#"{ give = "board_seed" }"#,
            r#"{ line = "X-1", who = "mum", says = "Careful." }"#,
            "light_the_lamp: `then` is for beats that happen at once",
        ),
        (
            r#"{ give = "board_seed" }"#,
            "{ seconds = 2 }",
            "light_the_lamp: a beat is exactly one of: line, choice, wait",
        ),
    ];

    for (right, wrong, expected) in cases {
        assert!(STOOL_DOOR_AND_LAMP.contains(right), "there is no {right:?} to break");
        let said = Content::load(&with(&STOOL_DOOR_AND_LAMP.replacen(right, wrong, 1)))
            .expect_err("a broken verb was accepted")
            .to_string();

        assert!(said.contains(&format!("{village}{expected}")), "expected {expected:?}, but it said:\n{said}");
    }
}
