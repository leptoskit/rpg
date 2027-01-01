//! Slice 1 of docs/physical-world.md: a stool goes over, is in the way, falls on
//! things, and is set up again.

mod common;

use common::{act, content, files, finish, folder, is, put, reload, scenario, tap, touch, wait, wait_until};
use rpg_core::autoplay::{Player, Style};
use rpg_core::{Content, Event, HERO, Scenario, Vec3, ticks};

/// The clay in front of the board game, with nothing near it.
const OPEN: Vec3 = Vec3::new(120.0, 80.0, 0.0);

/// The eight directions, as the command line spells them, one metre long.
const SIDES: [&str; 8] = ["1,0", "0.6,0.8", "0,1", "-0.6,0.8", "-1,0", "-0.6,-0.8", "0,-1", "0.6,-0.8"];

fn point(text: &str) -> Vec3 {
    let (x, y) = text.split_once(',').expect(text);

    Vec3::new(x.parse().expect(x), y.parse().expect(y), 0.0)
}

fn on(from: Vec3, way: Vec3, far: f64) -> Vec3 {
    Vec3::new(from.x + way.x * far, from.y + way.y * far, 0.0)
}

/// How far one of them goes the way of the other.
fn along(one: Vec3, other: Vec3) -> f64 {
    one.x * other.x + one.y * other.y
}

fn place(game: &mut Scenario, thing: &str, at: Vec3) {
    game.state.things.entry(thing.to_owned()).or_default().at = Some(at);
}

/// Everybody is somewhere else, and the stool is out in the open.
fn in_the_open(content: &Content) -> Scenario {
    let mut game = scenario("quest2-wall", content);
    place(&mut game, "stool", OPEN);

    game
}

fn went_over(events: &[Event]) -> Option<(Vec3, Option<&str>)> {
    events.iter().find_map(|event| match event {
        Event::WentOver { way, by, .. } => Some((*way, by.as_deref())),
        _ => None,
    })
}

fn happened(game: &Scenario) -> Vec<Event> {
    game.history.events.iter().map(|happened| happened.event.clone()).collect()
}

/// He goes this way, from a metre in front of it, with his middle passing this far
/// to the side of its middle.
fn walk_into(content: &Content, pace: &str, way: &str, aside: f64) -> Scenario {
    let mut game = in_the_open(content);
    let to = point(way);
    let start = on(on(OPEN, to, -1.0), Vec3::new(-to.y, to.x, 0.0), aside);
    put(&mut game, HERO, start.x, start.y);
    act(&mut game, content, &format!("{pace} dir:{way}"));
    wait(&mut game, content, 1.5);

    game
}

// ---------------------------------------------------------------- 1. It goes over

#[test]
fn at_a_run_it_goes_over_away_from_him_from_every_side() {
    let content = content();

    for side in SIDES {
        let game = walk_into(&content, "run", side, 0.0);
        let events = happened(&game);
        let (way, by) = went_over(&events).unwrap_or_else(|| panic!("{side}: {events:?}"));

        assert!(along(way, point(side)) > 0.999, "{side}: it went {way:?}");
        assert_eq!(by, Some(HERO));
        assert!(is(&game, &content, "is stool over"));

        let lies = game.state.things["stool"].clone();
        let went = lies.at.expect("it moved");
        assert!(along(Vec3::new(went.x - OPEN.x, went.y - OPEN.y, 0.0), point(side)) > 0.2, "{side}: {went:?}");
        assert_eq!(lies.over, Some(way));
    }
}

#[test]
fn at_a_walk_it_goes_over_straight_on_and_scrapes_when_he_brushes_past() {
    let content = content();
    // How far apart their middles are when they touch.
    let touching = content.cast[HERO].body + 0.17;

    for side in SIDES {
        let straight = walk_into(&content, "walk", side, 0.0);
        assert!(went_over(&happened(&straight)).is_some(), "{side}: {:?}", happened(&straight));

        // The line to its middle is this far off the way he goes, in degrees.
        for (degrees, sine) in [(60, 0.866_025_5), (70, 0.939_692_7), (80, 0.984_807_8)] {
            for hand in [-1.0, 1.0] {
                let aside = touching * sine * hand;
                let game = walk_into(&content, "walk", side, aside);
                let events = happened(&game);

                assert_eq!(went_over(&events), None, "{side} at {degrees}: {events:?}");
                assert!(
                    events.iter().any(|event| matches!(event, Event::Slid { .. })),
                    "{side} at {degrees}: {events:?}"
                );
                assert!(!is(&game, &content, "is stool over"));
            }
        }
    }
}

#[test]
fn a_wide_basket_only_slides() {
    let content = content();
    let mut game = in_the_open(&content);
    place(&mut game, "stool", on(OPEN, Vec3::new(0.0, 1.0, 0.0), 20.0));
    place(&mut game, "basket_path", OPEN);
    put(&mut game, HERO, OPEN.x - 1.0, OPEN.y);
    act(&mut game, &content, "run east");
    wait(&mut game, &content, 1.0);

    let events = happened(&game);
    assert_eq!(went_over(&events), None, "{events:?}");
    assert!(events.iter().any(|event| matches!(event, Event::Slid { thing, .. } if thing == "basket_path")));
    assert!(is(&game, &content, "is basket_path standing"));
}

/// One scrape is one event, however long he keeps at it.
#[test]
fn one_long_push_is_one_scrape() {
    let content = content();
    let mut game = in_the_open(&content);
    place(&mut game, "stool", on(OPEN, Vec3::new(0.0, 1.0, 0.0), 20.0));
    place(&mut game, "basket_path", OPEN);
    put(&mut game, HERO, OPEN.x - 1.0, OPEN.y);
    act(&mut game, &content, "walk east");
    wait(&mut game, &content, 4.0);

    let scrapes = happened(&game).iter().filter(|event| matches!(event, Event::Slid { .. })).count();
    assert_eq!(scrapes, 1);
    assert!(game.state.locate(&content, "basket_path").expect("it is there").x > OPEN.x + 2.0);
}

/// Against a wall there is nowhere to go over to.
#[test]
fn it_never_ends_up_in_a_wall() {
    let content = content();
    let village = &content.places["village"];

    // The south wall of the Meeting Shed, from outside, and all the way along.
    for step in 0..20 {
        let x = 95.0 + f64::from(step) * 0.5;

        for gap in [0.2, 0.3, 0.45] {
            let mut game = scenario("quest2-wall", &content);
            let Some(wall) =
                village.obstacles.iter().find(|obstacle| obstacle.shape.contains(Vec3::new(x, 124.0, 0.0)))
            else {
                continue;
            };
            let mut edge = 124.0;

            while wall.shape.contains(Vec3::new(x, edge, 0.0)) {
                edge -= 0.01;
            }

            place(&mut game, "stool", Vec3::new(x, edge - gap, 0.0));
            put(&mut game, HERO, x, edge - gap - 1.0);
            act(&mut game, &content, "run north");
            wait(&mut game, &content, 2.0);
            reload(&game, &content);

            let at = game.state.locate(&content, "stool").expect("it is there");
            let inside = village.obstacles.iter().find(|obstacle| obstacle.shape.contains(at));
            assert_eq!(inside.map(|wall| &wall.name), None, "{x}, {gap}: {at:?}");
        }
    }
}

// ---------------------------------------------------------------- What it falls on

/// Three go over, one after the other, and the fourth stays.
#[test]
fn it_takes_what_it_falls_on_with_it_three_deep() {
    let row = ["row_b", "row_c", "row_d"];
    let mut files = files();
    let village = files.get_mut("places/village.toml").expect("the village");

    for (nth, id) in row.iter().enumerate() {
        let x = OPEN.x + 0.45 * (nth + 1) as f64;
        village.push_str(&format!(
            "\n[[thing]]\nid = \"{id}\"\nname = \"{id}\"\nat = [{x}, {}]\nmake = \"three_legged_stool\"\nstate = \"standing\"\n",
            OPEN.y
        ));
    }

    let content = Content::load(&files).unwrap_or_else(|problems| panic!("{problems}"));
    let mut game = in_the_open(&content);
    put(&mut game, HERO, OPEN.x - 0.6, OPEN.y);
    act(&mut game, &content, "look at stool");
    tap(&mut game, &content, "use shove");
    wait(&mut game, &content, 5.0);

    let fell: Vec<(String, Option<String>)> = happened(&game)
        .into_iter()
        .filter_map(|event| match event {
            Event::WentOver { thing, by, .. } => Some((thing, by)),
            _ => None,
        })
        .collect();
    let by = |thing: &str, by: &str| (thing.to_owned(), Some(by.to_owned()));
    assert_eq!(fell, [by("stool", HERO), by("row_b", "stool"), by("row_c", "row_b")]);
    assert!(is(&game, &content, "is row_d standing"));
}

// ---------------------------------------------------------------- 2. It is in the way

/// Nobody is ever inside it, whichever way it stands and wherever they come from.
#[test]
fn nobody_walks_through_it() {
    let content = content();

    for over in [None, Some(Vec3::new(1.0, 0.0, 0.0)), Some(Vec3::new(0.6, 0.8, 0.0))] {
        for who in ["dad", "mum", "goat", "uyai", "efiong"] {
            for side in SIDES {
                let mut game = in_the_open(&content);
                let way = point(side);
                let start = on(OPEN, way, -2.0);
                let to = on(OPEN, way, 2.0);
                put(&mut game, who, start.x, start.y);
                put(&mut game, HERO, 150.0, 80.0);

                if over.is_some() {
                    let stool = game.state.things.get_mut("stool").expect("it is there");
                    stool.is = Some("over".to_owned());
                    stool.over = over;
                }

                let person = game.state.cast.get_mut(who).expect(who);
                person.order = None;
                person.grazes_at = None;
                person.going =
                    Some(rpg_core::Going { heading: rpg_core::Heading::Point(to), pace: rpg_core::Pace::Walk });
                let body = content.cast[who].body;

                for _ in 0..ticks(15.0) {
                    game.step(&content, None);
                    let at = game.state.cast[who].at;
                    let stool = &game.state.things["stool"];
                    let middle = stool.at.expect("it is there");

                    assert!(
                        at.distance(Vec3 { z: 0.0, ..middle }) > body + 0.17 - 0.005,
                        "{who} from {side} is in it, {over:?}: {at:?}"
                    );

                    if game.state.cast[who].going.is_none() {
                        break;
                    }
                }

                assert!(game.state.cast[who].at.distance(to) < 0.6, "{who} never got past it from {side}, {over:?}");
                assert_eq!(game.state.things["stool"].at, Some(OPEN), "there was room to walk round it");
            }
        }
    }
}

/// He can't be steered through it either: he pushes it along.
#[test]
fn he_does_not_walk_through_it() {
    let content = content();

    for pace in ["walk", "run"] {
        for side in SIDES {
            let mut game = in_the_open(&content);
            let start = on(OPEN, point(side), -1.0);
            put(&mut game, HERO, start.x, start.y);
            act(&mut game, &content, &format!("{pace} dir:{side}"));

            for _ in 0..ticks(3.0) {
                game.step(&content, None);
                let at = Vec3 { z: 0.0, ..game.state.locate(&content, "stool").expect("it is there") };
                let apart = game.state.hero().at.distance(at);
                assert!(apart > content.cast[HERO].body + 0.17 - 0.005, "{pace} {side}: {apart}");
            }
        }
    }
}

/// It lies right in the middle of Home's door, and everybody still gets in.
#[test]
fn a_stool_in_homes_door_keeps_nobody_out() {
    let content = content();
    let door = Vec3::new(67.07, 112.49, 0.0);

    for over in [None, Some(Vec3::new(0.0, 1.0, 0.0)), Some(Vec3::new(1.0, 0.0, 0.0))] {
        for who in ["dad", "mum", "goat", "uyai", "nkoyo", HERO] {
            for (from, to) in [(68.5, 65.7), (65.7, 68.5)] {
                let mut game = scenario("quest2-wall", &content);

                for other in game.state.cast.keys().cloned().collect::<Vec<_>>() {
                    put(&mut game, &other, 150.0, 80.0);
                }

                place(&mut game, "stool", door);

                if over.is_some() {
                    let stool = game.state.things.get_mut("stool").expect("it is there");
                    stool.is = Some("over".to_owned());
                    stool.over = over;
                }

                put(&mut game, who, from, door.y);
                let person = game.state.cast.get_mut(who).expect(who);
                person.order = None;
                person.grazes_at = None;
                person.going = Some(rpg_core::Going {
                    heading: rpg_core::Heading::Point(Vec3::new(to, door.y, 0.0)),
                    pace: rpg_core::Pace::Walk,
                });
                wait(&mut game, &content, 20.0);

                let at = game.state.cast[who].at;
                assert!((at.x - to).abs() < 0.6, "{who} from {from}, {over:?}: still at {at:?}");
            }
        }
    }
}

/// Nothing that is pushed stops in the door, where the next person would have to
/// move it.
#[test]
fn nothing_comes_to_rest_in_a_door() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);

    for other in game.state.cast.keys().cloned().collect::<Vec<_>>() {
        put(&mut game, &other, 150.0, 80.0);
    }

    for start in [68.0, 67.8, 67.6] {
        place(&mut game, "stool", Vec3::new(start, 112.49, 0.0));
        put(&mut game, HERO, start + 0.6, 112.49);
        act(&mut game, &content, "look at stool");
        tap(&mut game, &content, "use shove");
        act(&mut game, &content, "rest stool 67.07,112.49 over -1,0");

        let at = game.state.locate(&content, "stool").expect("it is there");
        // The wall is from 67 to 67.14, and the door from 111.98 to 113. Somebody has to
        // get past on one side or the other.
        let to_the_jamb = |y: f64| at.distance(Vec3::new(at.x.clamp(67.0, 67.14), y, at.z)) - 0.17;
        let room = to_the_jamb(111.98).max(to_the_jamb(113.0));
        assert!(room >= 0.6, "from {start}: {at:?} leaves {room}");
        game.state.things.get_mut("stool").expect("it is there").clone_from(&rpg_core::Changed::default());
    }
}

/// Dad goes home between two posts of his shelter. A basket that somebody left there
/// once kept him at the Landing for ever.
#[test]
fn nothing_stops_between_two_posts_and_dad_gets_through_if_it_is_there() {
    let content = content();
    let between = Vec3::new(37.93, 92.42, 0.0);

    for at in [between, Vec3::new(37.86, 92.05, 0.0), Vec3::new(37.53, 92.18, 0.0)] {
        let mut game = scenario("quest2-wall", &content);
        put(&mut game, HERO, 150.0, 80.0);
        put(&mut game, "dad", 37.3, 91.2);
        place(&mut game, "crab_basket", at);
        let dad = game.state.cast.get_mut("dad").expect("dad");
        dad.order = None;
        dad.going =
            Some(rpg_core::Going { heading: rpg_core::Heading::toward("under_the_roof"), pace: rpg_core::Pace::Walk });
        wait(&mut game, &content, 15.0);

        let dad = game.state.cast["dad"].at;
        assert!(dad.distance(between) > 5.0, "the basket was at {at:?}, and he is still at {dad:?}");
    }

    let mut game = scenario("quest2-wall", &content);
    place(&mut game, "crab_basket", Vec3::new(37.5, 92.0, 0.0));
    act(&mut game, &content, "rest crab_basket 37.86,92.05");
    assert_eq!(game.state.locate(&content, "crab_basket"), Some(Vec3::new(37.5, 92.0, 0.0)));
}

// ---------------------------------------------------------------- 3. Saved in the middle of a fall

#[test]
fn a_game_saved_on_any_tick_of_a_fall_ends_the_same() {
    let content = content();
    let mut game = in_the_open(&content);
    // So that it has something to fall on.
    place(&mut game, "crab_basket", Vec3::new(OPEN.x + 0.5, OPEN.y + 0.12, 0.0));
    put(&mut game, HERO, OPEN.x - 0.6, OPEN.y);
    act(&mut game, &content, "look at stool");
    tap(&mut game, &content, "use shove");
    assert!(game.state.things["stool"].falling.is_some(), "{:?}", game.history.events);

    let mut saved = Vec::new();

    while game.state.things.values().any(|thing| thing.falling.is_some()) {
        saved.push(reload(&game, &content));
        game.step(&content, None);
    }

    assert!(saved.len() > 20, "a fall takes longer than {} ticks", saved.len());
    assert!(is(&game, &content, "is crab_basket tipped"), "it fell on the basket");
    wait(&mut game, &content, 60.0);

    for mut other in saved {
        let tick = other.state.tick;
        wait(&mut other, &content, (game.state.tick - tick) as f64 / 60.0);
        assert_eq!(other.state.tick, game.state.tick);
        assert_eq!(other.state.hash(), game.state.hash(), "saved on tick {tick}");
    }
}

// ---------------------------------------------------------------- 4. Where the engine says it is

fn lying(content: &Content) -> Scenario {
    let mut game = in_the_open(content);
    put(&mut game, HERO, OPEN.x - 0.6, OPEN.y);
    act(&mut game, content, "look at stool");
    tap(&mut game, content, "use shove");
    wait(&mut game, content, 2.0);

    game
}

#[test]
fn the_engine_may_say_where_it_lies_within_a_metre() {
    let content = content();
    let start = lying(&content);
    let ours = start.state.locate(&content, "stool").expect("it is there");

    let mut game = start.clone();
    let there = on(ours, Vec3::new(0.0, 1.0, 0.0), 0.9);
    act(&mut game, &content, &format!("rest stool {},{} over 0.3,0.4", there.x, there.y));
    let lies = &game.state.things["stool"];
    assert_eq!(lies.at, Some(there));
    let over = lies.over.expect("it lies");
    assert!((over.x - 0.6).abs() < 1e-12 && (over.y - 0.8).abs() < 1e-12, "{over:?}");
    reload(&game, &content);

    // Ten times nine tenths of a metre is not nine metres.
    for _ in 0..10 {
        let at = game.state.locate(&content, "stool").expect("it is there");
        act(&mut game, &content, &format!("rest stool {},{}", at.x, at.y + 0.9));
    }
    assert!(game.state.locate(&content, "stool").expect("it is there").distance(ours) <= 1.0);

    // Too far, or off the map. Ours stands, and a recording of it still plays.
    for to in [on(ours, Vec3::new(1.0, 0.0, 0.0), 1.1), Vec3::new(400.0, 10.0, 0.0)] {
        let mut game = start.clone();
        let events = act(&mut game, &content, &format!("rest stool {},{} over 0,1", to.x, to.y));
        assert!(events.contains(&Event::CameToRest { thing: "stool".to_owned(), at: ours }), "{events:?}");
        assert_eq!(game.state.hash(), {
            let mut same = start.clone();
            same.step(&content, None);
            same.state.hash()
        });
    }
}

#[test]
fn what_stands_does_not_lie_down_because_the_engine_says_so() {
    let content = content();
    let mut game = in_the_open(&content);
    act(&mut game, &content, "rest stool 120.2,80 over 1,0");
    assert_eq!(game.state.things["stool"].over, None);
    assert!(format!("{:?}", "rest stool 120,80 over 0,0".parse::<rpg_core::Action>()).contains("does not point"));
}

/// Dad has to be able to sit down on his stump.
#[test]
fn nothing_lies_on_a_spot_that_a_quest_needs() {
    let content = content();
    let seat = content.places["village"].spots["dad_seat"].at;
    let mut game = in_the_open(&content);

    for who in ["dad", "uyai"] {
        put(&mut game, who, 150.0, 80.0);
    }

    for side in SIDES {
        let start = on(seat, point(side), -0.7);
        place(&mut game, "stool", start);
        let before = game.state.locate(&content, "stool");
        act(&mut game, &content, &format!("rest stool {},{}", seat.x, seat.y));
        assert_eq!(game.state.locate(&content, "stool"), before, "{side}");
    }
}

// ---------------------------------------------------------------- Somebody sets it up

#[test]
fn he_can_set_it_up_again() {
    let content = content();
    let mut game = lying(&content);
    act(&mut game, &content, "walk to stool");
    wait(&mut game, &content, 2.0);
    let events = touch(&mut game, &content, "set_up", "stool");
    let at = game.state.locate(&content, "stool").expect("it is there");

    assert!(
        events.contains(&Event::StoodUp { thing: "stool".to_owned(), at, by: Some(HERO.to_owned()) }),
        "{events:?}"
    );
    assert!(is(&game, &content, "is stool standing"));
    assert_eq!(game.state.things["stool"].over, None);
    touch(&mut game, &content, "sit", "stool");
}

#[test]
fn nobody_sits_on_it_while_it_lies_there() {
    let content = content();
    let mut game = lying(&content);
    act(&mut game, &content, "walk to stool");
    wait(&mut game, &content, 2.0);
    act(&mut game, &content, "look at stool");
    assert!(game.state.prompts(&content).iter().all(|prompt| prompt.verb != "sit"));
}

#[test]
fn dad_sets_it_up_if_he_does_not() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    let stool = content.places["village"].things["stool"].at;
    put(&mut game, "dad", stool.x + 2.0, stool.y + 2.0);
    game.state.cast.get_mut("dad").expect("dad").order = None;
    put(&mut game, HERO, stool.x + 0.6, stool.y);
    act(&mut game, &content, "look at stool");
    tap(&mut game, &content, "use shove");
    assert!(is(&game, &content, "is stool over"));
    put(&mut game, HERO, 65.0, 110.0);
    wait(&mut game, &content, 44.0);
    assert!(is(&game, &content, "is stool over"));
    wait_until(&mut game, &content, "is stool standing");

    let set_up =
        |event: &Event| matches!(event, Event::StoodUp { thing, by: Some(by), .. } if thing == "stool" && by == "dad");
    assert!(happened(&game).iter().any(set_up));
}

/// What was tipped out in an old game lies on its side in this one.
#[test]
fn a_basket_that_was_tipped_in_an_old_game_lies_down() {
    let content = content();
    let text = common::read("scenarios/quest2-listen.json").replacen(
        "\"things\": {",
        "\"things\": { \"crab_basket\": { \"is\": \"tipped\" },",
        1,
    );
    let game = Scenario::parse("old.json", &text, &content).unwrap_or_else(|problems| panic!("{problems}"));
    assert!(game.state.things["crab_basket"].over.is_some());
    reload(&game, &content);

    let broken = text.replace("\"is\": \"tipped\"", "\"is\": \"full\", \"over\": [1, 0, 0]");
    let said = Scenario::parse("old.json", &broken, &content).expect_err("it stands and lies").to_string();
    assert!(said.contains("crab_basket: lies on its side"), "{said}");
}

// ---------------------------------------------------------------- 6. Clumsy

#[test]
fn a_clumsy_player_finishes_with_every_option_and_knocks_things_over() {
    let content = content();
    let players: Vec<Player> = Player::all(&content).into_iter().filter(|one| one.style == Style::Clumsy).collect();
    assert!(players.len() > 1);

    // The games have nothing to do with each other.
    std::thread::scope(|threads| {
        for player in &players {
            let content = &content;
            let _ = threads.spawn(move || {
                let mut game = scenario("quest1-start", content);
                assert!(finish(&mut game, content, player), "{player:?}");
                let events = happened(&game);
                let fell = events.iter().filter(|event| matches!(event, Event::WentOver { .. })).count();
                assert!(fell > 0, "{player:?} left everything standing");
                let mut again = scenario("quest1-start", content);
                again.replay(content, &game.recording()).expect("a recording of the same scenario");
                assert_eq!(again.state.hash(), game.state.hash());
            });
        }
    });
}

// ---------------------------------------------------------------- Mistakes in the content

#[test]
fn a_mistake_in_a_make_is_caught_when_it_loads() {
    let village = "places/village.toml: ";
    assert!(folder().exists());

    for (right, wrong, expected) in [
        (
            "make = \"wide_basket\"",
            "make = \"wild_basket\"",
            "basket_path: there is no [[make]] called \"wild_basket\"",
        ),
        ("mass = 4.4", "mass = 0", "three_legged_stool: `mass` must be"),
        ("edge = 0.10, middle = 0.24", "edge = 0.20, middle = 0.24", "three_legged_stool: `stands` is in metres"),
        ("id = \"wide_basket\"", "id = \"deep_basket\"", "deep_basket: two makes have this id"),
        (
            "state = \"full\"\nover = \"tipped\"",
            "state = \"tipped\"\nover = \"tipped\"",
            "crab_basket: a thing with a `make` needs a `state`",
        ),
        (
            "on = \"basket_path\"\nverb = \"shove\"",
            "on = \"paddle\"\nverb = \"shove\"",
            "\"paddle\" has to have a `make`",
        ),
        ("by = \"dad\"\nat", "by = \"dab\"\nat", "basket_path: "),
        ("by = \"dad\"\nat", "by = \"hero\"\nat", "basket_path: `by` is for the others"),
    ] {
        let mut files = files();
        let text = files.get_mut("places/village.toml").expect("the village");
        assert!(text.contains(right), "{right}");
        *text = text.replacen(right, wrong, 1);
        let said = Content::load(&files).expect_err(wrong).to_string();
        assert!(said.contains(village) && said.contains(expected), "{wrong}: {said}");
    }
}
