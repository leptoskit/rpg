//! The Landing as its model has it: what there is to touch, how each thing looks
//! afterwards, and what the water is told.

mod common;

use common::{
    act, content, files, finish, is, lines, on_the_way, play_until, player, put, read, reload, scenario, touch, wait,
    wait_until,
};
use rpg_core::autoplay::Style;
use rpg_core::{Content, Event, HERO, Scenario, Shape, TimeOfDay, VERSION, Vec3};
use serde_json::json;

const VILLAGE: &str = "places/village.toml";

/// Beside Dad, who has said that it is only a net, with Uyai one step behind.
fn beside(content: &Content, x: f64, y: f64) -> Scenario {
    let mut game = scenario("quest2-parcel", content);
    put(&mut game, HERO, x, y);
    put(&mut game, "uyai", x + 1.2, y);

    game
}

/// Whether this is over water, or no more than a step from it.
fn is_at_the_water(content: &Content, at: Vec3) -> bool {
    const STEP: f64 = 0.4;

    [(0.0, 0.0), (STEP, 0.0), (-STEP, 0.0), (0.0, STEP), (0.0, -STEP)].into_iter().any(|(east, north)| {
        let near = Vec3::new(at.x + east, at.y + north, 0.0);

        content.places["village"].obstacles.iter().any(|obstacle| obstacle.water && obstacle.shape.contains(near))
    })
}

/// Every touch on the water in these events: where, how fast, which way it is
/// dragged, and when.
fn ripples(events: &[Event]) -> Vec<(Vec3, f64, [f64; 2], f64)> {
    events
        .iter()
        .filter_map(|event| match event {
            Event::Rippled { at, speed, velocity, seconds, .. } => Some((*at, *speed, *velocity, *seconds)),
            _ => None,
        })
        .collect()
}

// ---------------------------------------------------------------- What there is to touch

/// The thing, where he stands, the verb and its id, how the thing is after that,
/// and what is said about it at the Landing.
type Deed = (&'static str, (f64, f64), &'static str, &'static str, &'static str, &'static [&'static str]);

const DEEDS: [Deed; 8] = [
    ("long_rope", (38.7, 97.6), "pull", "pull_the_long_canoe", "slack", &["Q2-445", "Q2-446"]),
    ("tide_twig", (37.5, 93.8), "stand", "stand_a_twig_up", "standing", &["Q2-449"]),
    ("crab_basket", (38.4, 92.3), "tip", "tip_out_the_crabs", "tipped", &["Q2-447", "Q2-448"]),
    ("loose_log", (42.6, 94.4), "roll", "roll_the_log", "rolled", &["Q2-441"]),
    ("paddle", (41.2, 93.9), "sight", "sight_along_the_paddle", "other_side_up", &["Q2-442"]),
    ("wood_curls", (42.1, 94.7), "toss", "toss_the_curls", "everywhere", &[]),
    ("hanging_net", (42.6, 92.9), "hide", "hide_in_the_net", "tangled", &["Q2-443"]),
    ("mended_canoe", (44.3, 91.0), "slide", "slide_down_the_canoe", "polished", &["Q2-444"]),
];

#[test]
fn everything_round_dads_stump_is_noticed_and_copied() {
    let content = content();

    for (thing, (x, y), verb, id, is_now, said) in DEEDS {
        let mut game = beside(&content, x, y);
        touch(&mut game, &content, verb, thing);
        assert!(is(&game, &content, &format!("is {thing} {is_now}")), "{id}");

        wait_until(&mut game, &content, &format!("did uyai {id} 1"));
        wait(&mut game, &content, 45.0);
        assert_eq!(lines(&game), said, "{id}");

        // It is mentioned once, and the story goes on.
        assert!(finish(&mut game, &content, &player(Style::Careful, &[])), "{id}");
        let again = lines(&game).iter().filter(|line| said.contains(line)).count();
        assert_eq!(again, said.len(), "{id}");
    }
}

/// There is one seat for visitors, and he is on it until he sets off.
#[test]
fn he_sits_on_the_stool_until_he_sets_off() {
    let content = content();
    let mut game = beside(&content, 43.6, 94.3);
    touch(&mut game, &content, "sit", "stool");
    let hero = game.state.hero();
    assert_eq!(hero.sits_on.as_deref(), Some("stool"));
    assert!(hero.at.distance(Vec3::new(43.05, 93.64, 0.0)) < 0.01, "{:?}", hero.at);
    wait_until(&mut game, &content, "did uyai sit_on_the_stool 1");
    wait(&mut game, &content, 10.0);
    assert_eq!(lines(&game), ["Q2-435", "Q2-436"]);
    assert_eq!(game.state.hero().sits_on.as_deref(), Some("stool"));

    act(&mut game, &content, "walk to by_the_net");
    assert_eq!(game.state.hero().sits_on, None);
    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
}

/// He looks out over the creek from the far end of the beach. Then he walks to
/// the log, with the water beside him most of the way.
#[test]
fn he_faces_the_creek_and_walks_along_it() {
    const BESIDE: f64 = 3.0;
    let content = content();
    let careful = player(Style::Careful, &[]);
    let mut game = scenario("quest2-creek", &content);
    play_until(&mut game, &content, &careful, "looking hero kingfisher");
    let (start, facing) = (game.state.hero().at, game.state.hero().facing);
    let ahead = |far: f64| Vec3::new(start.x + facing.x * far, start.y + facing.y * far, 0.0);
    assert!((2..10).all(|far| is_at_the_water(&content, ahead(f64::from(far)))), "he looks at land: {facing:?}");

    let (mut beside_it, mut ticks) = (0, 0);

    while game.state.hero().sits_on.is_none() {
        assert!(ticks < 60 * 60, "he never sat down: {:?}", game.state.hero().at);
        common::play(&mut game, &content, &careful);
        let at = game.state.hero().at;
        let near = [(1.0, 0.0), (0.7, 0.7), (0.0, 1.0), (-0.7, 0.7), (-1.0, 0.0)].into_iter().any(|(east, north)| {
            is_at_the_water(&content, Vec3::new(at.x + east * BESIDE, at.y + north * BESIDE, 0.0))
        });
        ticks += 1;
        beside_it += u32::from(near);
    }

    assert!(game.state.hero().at.distance(start) > 8.0);
    assert!(beside_it * 10 > ticks * 6, "{beside_it} of {ticks} ticks");
}

/// Mum sees everything that comes home on somebody.
#[test]
fn there_is_wood_in_her_hair() {
    let content = content();
    let mut game = beside(&content, 42.1, 94.7);
    touch(&mut game, &content, "toss", "wood_curls");
    wait_until(&mut game, &content, "did uyai toss_the_curls 1");
    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));

    let said = lines(&game);
    let hair = said.iter().position(|line| *line == "Q2-895").expect("wood in her hair");
    assert_eq!(said[hair + 1], "Q2-896");

    // She never went near it.
    let mut game = beside(&content, 42.1, 94.7);
    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
    assert!(!lines(&game).contains(&"Q2-895"));
}

/// Once they are home there is a goat on the roof, and nobody thinks of baskets.
#[test]
fn nobody_talks_about_the_landing_at_home() {
    let content = content();
    let careful = player(Style::Careful, &[]);
    let mut game = scenario("quest2-parcel", &content);
    play_until(&mut game, &content, &careful, "quest q2 back");
    act(&mut game, &content, "stop");
    put(&mut game, HERO, 37.5, 93.8);
    touch(&mut game, &content, "stand", "tide_twig");

    // They have done all of it, and not a word has been said yet.
    for (who, x) in [(HERO, 58.0), ("uyai", 57.0)] {
        put(&mut game, who, x, 121.0);
        let did = &mut game.state.cast.get_mut(who).expect(who).did;
        did.extend(DEEDS.map(|(_, _, _, id, ..)| (id.to_owned(), 1)));
    }

    wait_until(&mut game, &content, "is tide_twig high_and_dry");
    assert!(finish(&mut game, &content, &careful));
    let said = lines(&game);
    assert!(said.contains(&"Q2-895"), "that is about home");
    assert!(!DEEDS.iter().flat_map(|deed| deed.5).any(|line| said.contains(line)), "{said:?}");
}

#[test]
fn what_he_moves_is_put_right_again() {
    let content = content();
    // How long it takes, and whether he has to be out of the way.
    let cases = [
        ("long_rope", "pull", "taut_again", 10.0, false),
        ("hanging_net", "hide", "straight_again", 26.0, false),
        ("crab_basket", "tip", "standing_again", 31.0, true),
        ("loose_log", "roll", "rolled_back", 46.0, true),
    ];

    for (thing, verb, is_now, seconds, has_to_go) in cases {
        let (x, y) = DEEDS.iter().find(|deed| deed.0 == thing).expect(thing).1;
        let mut game = beside(&content, x, y);
        touch(&mut game, &content, verb, thing);
        wait(&mut game, &content, seconds);
        assert_eq!(is(&game, &content, &format!("is {thing} {is_now}")), !has_to_go, "{thing}");

        if has_to_go {
            put(&mut game, HERO, 56.3, 109.0);
            wait(&mut game, &content, 0.1);
            assert!(is(&game, &content, &format!("is {thing} {is_now}")), "{thing}");
        }
    }

    // Or he does it himself, and then he can roll it again.
    let mut game = beside(&content, 42.6, 94.4);
    touch(&mut game, &content, "roll", "loose_log");
    touch(&mut game, &content, "roll", "loose_log");
    assert!(is(&game, &content, "is loose_log rolled_back"));
    touch(&mut game, &content, "roll", "loose_log");
    assert!(is(&game, &content, "is loose_log rolled"));
}

#[test]
fn a_twig_tells_the_tide() {
    let content = content();

    for (light, is_now) in
        [(TimeOfDay::GoldenHour, "high_and_dry"), (TimeOfDay::HotNoon, "standing"), (TimeOfDay::Night, "carried_off")]
    {
        let mut game = beside(&content, 37.5, 93.8);
        game.state.time_of_day = light;
        touch(&mut game, &content, "stand", "tide_twig");
        wait(&mut game, &content, 21.0);
        assert!(is(&game, &content, &format!("is tide_twig {is_now}")), "{light:?}");
    }
}

/// He has to stay in it. Nobody hides for half a second.
#[test]
fn a_net_has_feet_while_he_is_in_it() {
    let content = content();
    let mut game = beside(&content, 42.6, 92.9);
    act(&mut game, &content, "look at hanging_net");
    act(&mut game, &content, "hold hide");
    wait(&mut game, &content, 0.5);
    assert!(is(&reload(&game, &content), &content, "is hanging_net with_feet"));

    act(&mut game, &content, "release");
    assert!(is(&game, &content, "is hanging_net hanging"));
    assert!(is(&game, &content, "not did hero hide_in_the_net 1"));
}

// ---------------------------------------------------------------- How it looks

/// Whoever draws it needs the node and the few things to do to it, and no rule
/// of its own about spears or logs.
#[test]
fn a_view_says_how_a_thing_looks() {
    let content = content();
    let mut game = on_the_way(&content, 42.6, 94.4);
    let looks = |game: &Scenario, thing: &str| {
        let view = game.state.view(&content);
        let thing = view.things.into_iter().find(|seen| seen.id == thing).expect("in sight or not, it is in the view");

        (thing.node, serde_json::to_value(thing.shows).expect("plain data"))
    };

    assert_eq!(looks(&game, "gift"), (Some("spear".to_owned()), json!([{ "node": "spear_net", "hidden": true }])));
    assert_eq!(looks(&game, "loose_log"), (Some("loose_log".to_owned()), json!([])), "as the model has it");

    touch(&mut game, &content, "roll", "loose_log");
    let (_, rolled) = looks(&game, "loose_log");
    assert_eq!(rolled[0], json!({ "moved": [0.16, 0.51, 0.0], "turned": [-172.0, 53.0, 0.0] }));
    assert_eq!(rolled[1]["mark"]["what"], "damp_hollow");

    // He is close enough by now for Dad to have covered it.
    wait_until(&mut game, &content, "is gift covered");
    assert_eq!(looks(&game, "gift").1, json!([]));
    assert_eq!(looks(&game, "log_mud"), (None, json!([])), "it has no model, and nothing on it yet");
}

#[test]
fn every_state_of_everything_can_be_drawn() {
    assert_eq!(content().unshown().into_iter().collect::<Vec<_>>(), []);

    let mut files = files();
    let village = files.get_mut(VILLAGE).expect("the village");
    *village = village.replace("shows.slack = ", "shows.taut = ").replace("shows.everywhere = ", "shows.in_a_heap = ");
    let content = Content::load(&files).expect("nothing is wrong with it but that");
    let unshown: Vec<_> = content.unshown().into_iter().collect();

    assert_eq!(unshown, [("long_rope", "slack"), ("wood_curls", "everywhere")]);
}

// ---------------------------------------------------------------- The water

#[test]
fn a_stone_makes_one_ring_and_a_good_one_makes_five() {
    let content = content();
    let mut game = beside(&content, 38.0, 93.4);
    let target = game.state.locate(&content, "open_water").expect("the water");
    let boy = game.state.hero().at;
    touch(&mut game, &content, "carry", "beach_stone");

    let events = touch(&mut game, &content, "throw", "open_water");
    let [(at, speed, _, seconds)] = ripples(&events)[..] else { panic!("{events:?}") };
    assert_eq!(at, target);
    assert!(speed < 0.0 && seconds > 0.5, "it goes in, and only when it has got there");

    wait_until(&mut game, &content, "done q2_dad_says_lower");
    put(&mut game, HERO, 38.0, 93.4);
    touch(&mut game, &content, "carry", "better_stone");
    let events = touch(&mut game, &content, "throw", "open_water");
    let skips = ripples(&events);
    assert_eq!(skips.len(), 5, "{events:?}");
    assert_eq!(skips[4].0, target);

    for pair in skips.windows(2) {
        let [(one, _, velocity, first), (other, _, _, second)] = pair else { unreachable!() };
        assert!(one.distance(boy) < other.distance(boy) && first < second, "each is further out, and later");
        assert!(velocity[0] < 0.0 && velocity[1] > 0.0, "it is going out over the creek, not back");
    }
}

#[test]
fn whatever_touches_the_water_is_at_the_water() {
    let content = content();
    let mut events = Vec::new();

    for (x, y, carries, verb, on) in [
        (36.4, 93.4, None, "splash", "shallows"),
        (38.7, 97.6, None, "pull", "long_rope"),
        (26.6, 84.4, None, "untie", "efiongs_rope"),
        (38.0, 93.4, Some("beach_stone"), "throw", "open_water"),
        (29.9, 85.3, Some("round_stone"), "throw", "kingfisher"),
    ] {
        let mut game = beside(&content, x, y);
        let before = events.len();

        if let Some(stone) = carries {
            touch(&mut game, &content, "carry", stone);
        }

        // Hers count as well, and what the tide does to the canoe.
        touch(&mut game, &content, verb, on);
        wait(&mut game, &content, 25.0);
        events.extend(game.history.events.into_iter().map(|happened| happened.event));
        assert!(!ripples(&events[before..]).is_empty(), "{verb} {on}");
    }

    let ripples = ripples(&events);
    assert!(ripples.len() >= 14, "{ripples:?}");

    for (at, ..) in ripples {
        assert!(is_at_the_water(&content, at), "{at:?}");
    }
}

/// They are for whoever draws the water, and for nobody else.
#[test]
fn ripples_change_nothing() {
    let mut files = files();
    let village = files.get_mut(VILLAGE).expect("the village");
    let from = village.find("  { ripple = \"it\", radius = 0.1, speed = -1.6").expect("the first skip");
    let to = from + village[from..].find('\n').expect("the end of it") + 1;
    village.replace_range(from..to, "");

    let (with, without) = (content(), Content::load(&files).expect("one skip fewer"));
    let hashes = [&with, &without].map(|content| {
        let mut game = beside(content, 38.0, 93.4);
        game.state.scenes_done.insert("q2_dad_says_lower".to_owned());
        touch(&mut game, content, "carry", "beach_stone");
        let events = touch(&mut game, content, "throw", "open_water");
        wait(&mut game, content, 5.0);

        (ripples(&events).len(), game.state.hash())
    });

    assert_eq!((hashes[0].0, hashes[1].0), (5, 4));
    assert_eq!(hashes[0].1, hashes[1].1);
}

// ---------------------------------------------------------------- The shore

#[test]
fn an_outline_can_have_a_bay_in_it() {
    // A square with a bite out of its east side.
    let shore = Shape::outline(vec![[0.0, 0.0], [10.0, 0.0], [4.0, 5.0], [10.0, 10.0], [0.0, 10.0]]);
    let is_in = |x: f64, y: f64| shore.contains(Vec3::new(x, y, 0.0));

    assert!(is_in(2.0, 5.0) && is_in(8.0, 1.0) && is_in(8.0, 9.0));
    assert!(!is_in(6.0, 5.0), "that is the bay");
    assert!(!is_in(-1.0, 5.0) && !is_in(11.0, 5.0) && !is_in(5.0, 11.0));
}

/// Whatever he leans on, he slides along the edge of it.
#[test]
fn he_cannot_walk_into_the_creek() {
    let content = content();
    let solid = &content.places["village"].obstacles;
    let from = [(38.6, 98.0), (37.5, 93.8), (34.6, 91.0), (30.5, 85.5), (26.6, 84.4), (25.2, 81.0), (43.0, 91.4)];
    let ways = ["north", "northwest", "west", "southwest", "south", "southeast"];

    for (x, y) in from {
        for way in ways {
            let mut game = beside(&content, x, y);
            act(&mut game, &content, &format!("run {way}"));

            for _ in 0..360 {
                game.step(&content, None);
                let at = game.state.hero().at;
                let inside = solid.iter().find(|obstacle| obstacle.shape.contains(at));
                assert_eq!(inside.map(|obstacle| &obstacle.name), None, "{way} from {x}, {y}: {at:?}");
            }
        }
    }
}

// ---------------------------------------------------------------- Games from before it moved

#[test]
fn a_game_from_the_old_landing_moves_to_the_new_one() {
    let content = content();
    let old = |cast: &str, things: &str| {
        let text = read("scenarios/quest2-listen.json").replace("\"version\": 2", "\"version\": 1");
        let text = text.replace("\"at\": [33.37, 85.17, 0]", cast);
        let text = text.replacen("\"cast\": {", &format!("\"things\": {things}, \"cast\": {{"), 1);

        Scenario::parse("old.json", &text, &content).unwrap_or_else(|problems| panic!("{problems}"))
    };

    // He sat on the log where it was then, and there is a state that has another name now.
    let game =
        old("\"at\": [31.67, 86.1, 0]", r#"{ "efiongs_canoe": { "is": "tied_to_the_trap", "at": [26, 80.6, 0.4] } }"#);
    let log = content.places["village"].things["log"].at;
    assert_eq!((game.state.hero().at.x, game.state.hero().at.y), (log.x, log.y));
    assert!(is(&game, &content, "is efiongs_canoe tied"));
    assert_eq!(
        game.state.locate(&content, "efiongs_canoe"),
        Some(content.places["village"].things["efiongs_canoe"].at)
    );
    assert_eq!(game.version, VERSION);
    reload(&game, &content);

    // Where Dad's net was, there is a creek now. He is beside it, and not in it.
    let mut game = scenario("quest2-parcel", &content);
    put(&mut game, HERO, 32.0, 94.0);
    let text = game.to_json().replacen("\"version\": 3", "\"version\": 1", 1);
    assert!(Scenario::parse("wet.json", &game.to_json(), &content).is_err(), "nobody stands in the creek");
    let moved = Scenario::parse("old.json", &text, &content).unwrap_or_else(|problems| panic!("{problems}"));
    assert!(moved.state.hero().at.distance(Vec3::new(32.0, 94.0, 0.0)) < 4.0);
}
