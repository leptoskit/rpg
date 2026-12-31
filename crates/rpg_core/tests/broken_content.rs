//! A mistake in the content is refused with the file, the id and the reason.

mod common;

use common::{content, files, read};
use rpg_core::{Content, Scenario};

const QUEST: &str = "quests/q1_the_shy_leaf.toml";
const SECOND: &str = "quests/q2_the_goat_on_the_roof.toml";
const VILLAGE: &str = "places/village.toml";

/// Makes one mistake in the real content, and returns what the loader says.
fn mistake(file: &str, right: &str, wrong: &str) -> String {
    let mut files = files();
    let text = files.get_mut(file).expect(file);

    assert!(text.contains(right), "{file} has no {right:?} to break");
    *text = text.replacen(right, wrong, 1);

    Content::load(&files).expect_err("broken content was accepted").to_string()
}

#[test]
fn a_mistake_names_the_file_the_id_and_the_problem() {
    let cases = [
        (
            QUEST,
            r#""Q1-070", who = "etebom""#,
            r#""Q1-070", who = "etebomm""#,
            r#"quests/q1_the_shy_leaf.toml: Q1-070: nobody in cast.toml is called "etebomm""#,
        ),
        (QUEST, r#""Q1-020""#, r#""Q1-010""#, "quests/q1_the_shy_leaf.toml: Q1-010: this id is used twice"),
        (
            QUEST,
            r#"says = "Which knee?""#,
            r#"says = """#,
            "quests/q1_the_shy_leaf.toml: Q1-100: `says` is missing or empty",
        ),
        (
            QUEST,
            r#"look = ["pit_big"]"#,
            r#"look = ["pit_bigg"]"#,
            r#"quests/q1_the_shy_leaf.toml: q1_first_pit: there is no person, place or thing called "pit_bigg""#,
        ),
        (
            QUEST,
            r#"step = "fetch" }"#,
            r#"step = "fetchh" }"#,
            r#"quests/q1_the_shy_leaf.toml: q1_the_step: quest "q1" has no step called "fetchh""#,
        ),
        (
            QUEST,
            r#"when = ["quest q1 listen"]"#,
            r#"when = ["quest q1 begun yet"]"#,
            r#"quests/q1_the_shy_leaf.toml: q1_the_step: "quest q1 begun yet" is not a condition"#,
        ),
        (
            QUEST,
            r#"route = ["through_the_leaves"]"#,
            r#"route = ["through_the_moon"]"#,
            r#"quests/q1_the_shy_leaf.toml: q1_goat_comes_through: there is no spot or landmark called "through_the_moon""#,
        ),
        (
            QUEST,
            r#"{ order = "goat", route = ["through"#,
            r#"{ order = "hero", route = ["through"#,
            "quests/q1_the_shy_leaf.toml: q1_goat_comes_through: only the player tells the hero what to do",
        ),
        (
            QUEST,
            r#"{ give = "board_seed" }"#,
            r#"{ give = "two_seeds" }"#,
            r#"quests/q1_the_shy_leaf.toml: q1_back_at_the_step: nothing in items.toml is called "two_seeds""#,
        ),
        (
            SECOND,
            r#"["is wall_clay printed"]"#,
            r#"["is wall_clay painted"]"#,
            r#"quests/q2_the_goat_on_the_roof.toml: q2_print: "wall_clay" is never "painted""#,
        ),
        (
            SECOND,
            r#"follow = "hero""#,
            r#"follow = "heroo""#,
            r#"quests/q2_the_goat_on_the_roof.toml: q2_the_parcel: nobody in cast.toml is called "heroo""#,
        ),
        (
            SECOND,
            r#"carries = "parcel""#,
            r#"carries = "parsel""#,
            r#"quests/q2_the_goat_on_the_roof.toml: q2_the_palm: nothing in items.toml is called "parsel""#,
        ),
        (SECOND, r#"pose = "sit""#, r#"pose = "dance""#, "unknown variant `dance`"),
        (
            SECOND,
            r#"{ give = "parcel" }"#,
            r#"{ give = "parcel", carries = "parcel" }"#,
            "quests/q2_the_goat_on_the_roof.toml: q2_the_parcel: `carries` and `pose` are for `order`",
        ),
        (
            SECOND,
            r#"id = "name_umo", words = "Umo""#,
            r#"look = ["the_sea"]"#,
            "quests/q2_the_goat_on_the_roof.toml: q2_fourth_name: the options have to be all things to look at, or all words",
        ),
        (
            SECOND,
            r#"id = "name_umo", words = "Umo""#,
            r#"id = "name_udo", words = "Umo""#,
            "quests/q2_the_goat_on_the_roof.toml: name_udo: this id is used twice",
        ),
        (
            SECOND,
            r#"says = "Udo?" }"#,
            r#"says = "Udo?", until = ["free"] }"#,
            "quests/q2_the_goat_on_the_roof.toml: Q2-730: only a wait has an `until`",
        ),
        (
            SECOND,
            r#"{ holds = "mum 2" }"#,
            r#"{ holds = "mum" }"#,
            "quests/q2_the_goat_on_the_roof.toml: q2_the_wall: `holds` is true, false, or whom to stay near",
        ),
        (
            SECOND,
            r#"{ holds = "mum 2" }"#,
            r#"{ holds = "mun 2" }"#,
            r#"quests/q2_the_goat_on_the_roof.toml: q2_the_wall: there is no person, place or thing called "mun""#,
        ),
        (
            SECOND,
            r#"when = ["is wall_clay wet"], seconds = 0.3"#,
            r#"when = ["is wall_clay wet"], seconds = 0"#,
            "quests/q2_the_goat_on_the_roof.toml: q2_print: a nudge needs `turns`, and `seconds` and `again` from 0.1",
        ),
        (
            SECOND,
            r#"look = ["mark_with_ears"]"#,
            r#"look = ["mark_with_eyes"]"#,
            r#"there is no person, place or thing called "mark_with_eyes""#,
        ),
        (
            SECOND,
            r#""not is open_water still""#,
            r#""did hero kick_a_pot 2""#,
            r#"quests/q2_the_goat_on_the_roof.toml: q2_dad_says_lower: there is no verb called "kick_a_pot""#,
        ),
        (
            VILLAGE,
            r#"when = ["tide falling"]"#,
            r#"when = ["tide leaving"]"#,
            r#"places/village.toml: efiongs_canoe: the tide is never "leaving""#,
        ),
        (
            VILLAGE,
            r#"from = ["scuffed", "scuffed_twice"]"#,
            r#"from = ["scruffy"]"#,
            r#"places/village.toml: nkoyo_clay: "nkoyo_clay" is never "scruffy""#,
        ),
        (
            VILLAGE,
            r#"on = ["shed_pod", "bend_pod", "home_pod"]"#,
            r#"on = ["shed_pod", "hollow_root"]"#,
            r#"places/village.toml: kick_a_pod: "hollow_root" has to be `loose` before it can be moved"#,
        ),
        (
            VILLAGE,
            r#"hands = "She throws nothing at all, very hard, and then waves to the bird.""#,
            r#"then = [{ quest = "q2", step = "done" }]"#,
            "places/village.toml: throw_at_the_kingfisher: `copied` needs `hands`. Say how it goes when she does it",
        ),
        (
            VILLAGE,
            r#"hands = "She throws nothing at all, very hard, and then waves to the bird.""#,
            "hands = \"She waves.\"\nthen = [{ quest = \"q2\", step = \"done\" }]",
            "places/village.toml: throw_at_the_kingfisher: only the boy can move a quest on, so it can't be under `copied`",
        ),
        (
            VILLAGE,
            r#"then = [{ set = "hen_on_the_roof" }]"#,
            r#"then = [{ line = "Q9-010", who = "mum", says = "Again?" }]"#,
            "places/village.toml: brown_hen: `then` is for beats that happen at once",
        ),
        (
            VILLAGE,
            "box = [94, 120, 106, 128]",
            "box = [106, 120, 94, 128]",
            "places/village.toml: the Meeting Shed: needs either box",
        ),
        (
            VILLAGE,
            "outline = [[41.84, 89.97], [46.99, 89.2], [47.1, 89.97], [41.96, 90.74]]",
            "outline = [[41.84, 89.97], [46.99, 89.2]]",
            "places/village.toml: the mended canoe's hull: needs either box",
        ),
        (
            VILLAGE,
            r#"origin = "path_home""#,
            r#"origin = "path_hone""#,
            r#"places/village.toml: landing: there is no spot or landmark called "path_hone""#,
        ),
        (
            VILLAGE,
            "screen = [0.075, 0.04, 0.02]",
            "screen = [0.04, 0.075, 0.02]",
            "places/village.toml: detail: `screen` needs three decreasing numbers above 0",
        ),
        (
            VILLAGE,
            "hysteresis = 0.12",
            "hysteresis = 0.8",
            "places/village.toml: detail: `hysteresis` must be between 0 and 0.5",
        ),
        (
            VILLAGE,
            "nodes = \"mangrove.*\"\nsize = 2.8",
            "nodes = \"mangrove.*\"\nsize = 2.8\ndistances = [10, 20, 40]",
            "places/village.toml: detail.exception \"mangrove.*\": `distances` cannot be combined with `size` or `screen`",
        ),
        (
            VILLAGE,
            "shows.slack = ",
            "shows.slakc = ",
            r#"places/village.toml: long_rope: "long_rope" is never "slakc""#,
        ),
        (VILLAGE, "shows.gone = [{ hidden = true }]", "shows.gone = [{ vanished = true }]", "unknown field `vanished`"),
        (
            VILLAGE,
            r#"{ ripple = "it", radius = 0.12, speed = -0.6 }"#,
            r#"{ ripple = "it", radius = 12, speed = -0.6 }"#,
            "places/village.toml: untie_the_canoe: a ripple needs a `radius` from 0.02 to 5 metres",
        ),
        (
            VILLAGE,
            r#"{ ripple = "it", radius = 0.12, speed = -0.6 }"#,
            r#"{ ripple = "it", radius = 0.12 }"#,
            "places/village.toml: untie_the_canoe: a ripple needs a `radius` from 0.02 to 5 metres",
        ),
        (
            VILLAGE,
            r#"{ ripple = "efiongs_rope", "#,
            r#"{ ripple = "efiongs_robe", "#,
            r#"places/village.toml: efiongs_canoe: there is no person, place or thing called "efiongs_robe""#,
        ),
        (
            VILLAGE,
            r#""by_the_board", "shed_corner""#,
            r#""by_the_board", "shed_cornr""#,
            r#"places/village.toml: shed_to_spring: there is no spot called "shed_cornr""#,
        ),
        (VILLAGE, r#"id = "square""#, r#"id = "shed""#, "places/village.toml: shed: two places have this id"),
        ("cast.toml", "walk = 0.542", "walk = 0", "cast.toml: goat: walk must be more than 0"),
        ("cast.toml", "trot = 1.142\n", "", r#"quests/q1_the_shy_leaf.toml: q1_the_step: "goat" has no `trot`"#),
    ];

    for (file, right, wrong, expected) in cases {
        let said = mistake(file, right, wrong);

        assert!(said.contains(expected), "expected {expected:?}, but it said:\n{said}");
    }
}

#[test]
fn a_misspelt_field_is_shown_where_it_is() {
    let said = mistake(QUEST, r#"says = "Your turn, Etebom.""#, r#"sayz = "Your turn, Etebom.""#);

    assert!(said.starts_with("quests/q1_the_shy_leaf.toml: "), "{said}");
    assert!(said.contains("unknown field `sayz`"), "{said}");
    assert!(said.contains("Q1-010"), "{said}");
}

#[test]
fn every_mistake_is_reported_at_once() {
    let mut files = files();
    let quest = files.get_mut(QUEST).expect("the quest");
    *quest = quest.replace(r#"who = "nkoyo""#, r#"who = "nkoya""#);
    let problems = Content::load(&files).expect_err("nobody is called nkoya").0;

    assert!(problems.len() > 10, "only {} were reported", problems.len());
}

#[test]
fn a_broken_scenario_is_refused() {
    let content = content();
    let text = read("scenarios/quest1-carrying.json");
    let cases = [
        (
            r#""at": "shed_turn""#,
            r#""at": "shed_tern""#,
            r#"x.json: efiong: there is no spot or landmark called "shed_tern""#,
        ),
        (r#""q1": "carry""#, r#""q1": "carried""#, r#"x.json: q1: quest "q1" has no step called "carried""#),
        (
            r#""item": "shy_leaf""#,
            r#""item": "bold_leaf""#,
            r#"x.json: hero: nothing in items.toml is called "bold_leaf""#,
        ),
        (r#""version": 2"#, r#""version": 3"#, "x.json: this file is version 3, and this build reads version 1 to 2"),
        (r#""at": "spring_edge""#, r#""at": [100, 124, 0]"#, "x.json: hero: is standing inside the Meeting Shed"),
        (r#""hero": {"#, r#""efiong_too": {"#, r#"x.json: cast: there is no "hero""#),
        (r#""time_of_day": "afternoon""#, r#""time_of_day": "teatime""#, "x.json: unknown variant `teatime`"),
        (r#""open", "taken","#, r#""open","#, "x.json: leaf_patch: has 5 leaves here, but the map has 6"),
        (r#""seed": 1612"#, r#""seed": 1612, "weather": "rain""#, "x.json: unknown field `weather`"),
        (
            r#""doing": "carrying nets up the spring path""#,
            r#""carries": "bogus_item", "doing": "carrying nets up the spring path""#,
            r#"x.json: efiong: nothing in items.toml is called "bogus_item""#,
        ),
        (
            r#""doing": "carrying nets up the spring path""#,
            r#""pose": "floating", "doing": "carrying nets up the spring path""#,
            "unknown variant `floating`",
        ),
    ];

    for (right, wrong, expected) in cases {
        assert!(text.contains(right), "the scenario has no {right:?} to break");
        let said = Scenario::parse("x.json", &text.replacen(right, wrong, 1), &content)
            .expect_err("a broken scenario was accepted")
            .to_string();

        assert!(said.contains(expected), "expected {expected:?}, but it said:\n{said}");
    }
}
