//! Nobody walks through anybody, and nobody gets stuck on anybody.

mod common;

use common::{act, content, is, play, put, scenario};
use rpg_core::autoplay::Player;
use rpg_core::{Content, Event, Going, HERO, Heading, Obstacle, Pace, Scenario, Vec3, ticks};

/// How close two of them can come, in metres.
fn gap(content: &Content, one: &str, other: &str) -> f64 {
    content.cast[one].body + content.cast[other].body
}

fn apart(game: &Scenario, one: &str, other: &str) -> f64 {
    game.state.cast[one].at.distance(game.state.cast[other].at)
}

/// Open ground, with nothing on it, and everybody else out of the way.
fn meadow(content: &Content, people: &[(&str, f64, f64)]) -> Scenario {
    let mut game = scenario("quest2-parcel", content);
    game.state.scene = None;
    game.state.cast.retain(|who, _| people.iter().any(|(other, ..)| other == who));

    for (who, east, north) in people {
        put(&mut game, who, 80.0 + east, 60.0 + north);
        game.state.cast.get_mut(*who).expect("just put there").order = None;
    }

    game
}

/// Lets time pass, and wants everybody to stay out of everybody.
fn wait_apart(game: &mut Scenario, content: &Content, seconds: f64) {
    for _ in 0..ticks(seconds) {
        game.step(content, None);
        let people: Vec<&String> = game.state.cast.keys().collect();

        for (index, one) in people.iter().enumerate() {
            for other in &people[index + 1..] {
                let (apart, gap) = (apart(game, one, other), gap(content, one, other));
                assert!(apart >= gap - 1e-9, "{one} and {other} are {apart} m apart at tick {}", game.state.tick);
            }
        }
    }
}

#[test]
fn he_goes_round_somebody_who_stands_in_his_way() {
    let content = content();

    // Straight at him, and a little to either side.
    for aside in [0.0, 0.05, -0.05, 0.3, -0.3] {
        let mut game = meadow(&content, &[(HERO, aside, 0.0), ("dad", 0.0, 2.0)]);
        act(&mut game, &content, "walk north");
        wait_apart(&mut game, &content, 3.5);
        let north = game.state.cast[HERO].at.y - 60.0;
        // It costs him less than half a second.
        assert!(north > 3.0 * content.cast[HERO].walk, "{aside}: he only got {north} m");
    }
}

#[test]
fn two_who_meet_pass_each_other() {
    let content = content();
    let mut game = meadow(&content, &[(HERO, 0.0, 0.0), ("dad", 0.0, 4.0)]);
    let to = Vec3::new(80.0, 58.0, 0.0);
    game.state.cast.get_mut("dad").expect("he is there").going =
        Some(Going { heading: Heading::Point(to), pace: Pace::Walk });
    act(&mut game, &content, "walk north");
    wait_apart(&mut game, &content, 6.0);
    assert!(game.state.cast["dad"].at.distance(to) < 0.05, "{:?}", game.state.cast["dad"].at);
    assert!(game.state.cast[HERO].at.y > 66.0, "{:?}", game.state.cast[HERO].at);
}

#[test]
fn he_is_never_stuck_between_two() {
    let content = content();
    // From too close together to go between, to just far enough.
    for half in [0.26, 0.35, 0.43, 0.44, 0.6] {
        for aside in [0.0, 0.1, -0.2] {
            let people = [(HERO, aside, 0.0), ("dad", -half, 1.5), ("mum", half, 1.5)];
            let mut game = meadow(&content, &people);
            act(&mut game, &content, "walk north");
            wait_apart(&mut game, &content, 5.0);
            let past = game.state.cast[HERO].at;
            assert!(past.y > 64.0, "{half} apart, {aside} to one side: he stopped at {past:?}");
        }
    }
}

#[test]
fn he_can_leave_from_between_two_who_touch_him() {
    let content = content();
    let close = gap(&content, HERO, "dad");

    for way in ["north", "south", "northeast", "east", "west"] {
        let mut game = meadow(&content, &[(HERO, 0.0, 0.0), ("dad", -close, 0.0), ("mum", close, 0.0)]);
        act(&mut game, &content, &format!("walk {way}"));
        wait_apart(&mut game, &content, 3.0);
        assert!(apart(&game, HERO, "dad") > 1.0 && apart(&game, HERO, "mum") > 1.0, "{way}");
    }
}

#[test]
fn two_in_the_same_place_can_walk_apart() {
    let content = content();
    let mut game = meadow(&content, &[(HERO, 0.0, 0.0), ("dad", 0.0, 0.1)]);

    for way in ["north", "south"] {
        put(&mut game, HERO, 80.0, 60.0);
        act(&mut game, &content, &format!("walk {way}"));
        (0..ticks(2.0)).for_each(|_| drop(game.step(&content, None)));
        assert!(apart(&game, HERO, "dad") > 1.0, "{way}: {}", apart(&game, HERO, "dad"));
    }
}

#[test]
fn two_can_swap_places_at_the_wall() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);
    let [mums, his] = ["west_wall", "wall_beside_mum"].map(|id| game.state.locate(&content, id).expect("a spot"));
    put(&mut game, HERO, mums.x, mums.y);
    put(&mut game, "mum", his.x, his.y);

    for (who, to) in [(HERO, "wall_beside_mum"), ("mum", "west_wall")] {
        game.state.cast.get_mut(who).expect(who).going = Some(Going { heading: Heading::toward(to), pace: Pace::Walk });
    }

    (0..ticks(5.0)).for_each(|_| drop(game.step(&content, None)));
    assert!(is(&game, &content, "near hero wall_beside_mum 0.4"), "{:?}", game.state.cast[HERO].at);
    assert!(is(&game, &content, "near mum west_wall 0.5"), "{:?}", game.state.cast["mum"].at);
}

#[test]
fn beside_whoever_has_his_place_is_close_enough() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);
    let seat = game.state.locate(&content, "dad_seat").expect("it is on the map");
    put(&mut game, "mum", seat.x, seat.y);
    put(&mut game, "dad", seat.x + 3.0, seat.y);
    let events: Vec<Event> = {
        game.state.cast.get_mut("dad").expect("he is there").going =
            Some(Going { heading: Heading::toward("dad_seat"), pace: Pace::Walk });
        (0..ticks(5.0)).flat_map(|_| game.step(&content, None)).collect()
    };
    assert!(events.iter().any(|event| matches!(event, Event::Arrived { who, at } if who == "dad" && at == "dad_seat")));
    assert!((apart(&game, "dad", "mum") - gap(&content, "dad", "mum")).abs() < 0.05);
}

/// The log at the Landing, and the way across it from the water's side.
fn log(content: &Content) -> (&Obstacle, Vec3) {
    let log = content.places["village"].obstacles.iter().find(|solid| solid.name == "the log");

    (log.expect("it is on the map"), Vec3::new(0.763, 0.646, 0.0))
}

#[test]
fn the_log_stops_everybody_who_is_not_going_to_sit_on_it() {
    let content = content();
    let (log, across) = log(&content);
    let mut game = scenario("quest2-parcel", &content);
    // In front of the middle of it.
    put(&mut game, HERO, 33.67 - across.x * 1.2, 84.82 - across.y * 1.2);
    act(&mut game, &content, &format!("walk dir:{},{}", across.x, across.y));

    for _ in 0..ticks(3.0) {
        game.step(&content, None);
        assert!(!log.shape.contains(game.state.cast[HERO].at), "{:?}", game.state.cast[HERO].at);
    }

    // Dad comes from the net, round the rack, and sits.
    game.state.cast.get_mut("dad").expect("he is there").going =
        Some(Going { heading: Heading::toward("dad_seat"), pace: Pace::Walk });
    put(&mut game, HERO, 40.0, 95.0);
    let dad = game.state.cast.get_mut("dad").expect("he is there");
    dad.at = Vec3::new(37.1, 93.2, 0.0);
    (0..ticks(12.0)).for_each(|_| drop(game.step(&content, None)));
    assert!(is(&game, &content, "near dad dad_seat 0.3"), "{:?}", game.state.cast["dad"].at);
}

#[test]
fn he_gets_up_from_the_log_whichever_way_he_likes() {
    let content = content();

    for way in ["north", "east", "south", "west", "northeast", "southwest"] {
        let mut game = scenario("quest2-parcel", &content);
        put(&mut game, HERO, 33.37, 85.17);
        game.state.cast.get_mut(HERO).expect("he is there").sits_on = Some("log".to_owned());
        act(&mut game, &content, &format!("walk {way}"));
        let from = game.state.cast[HERO].at;
        let mut before = from;

        for _ in 0..ticks(2.0) {
            game.step(&content, None);
            let at = game.state.cast[HERO].at;
            // He walks. He isn't thrown out of it.
            assert!(at.distance(before) < 0.35, "{way}: {before:?} to {at:?}");
            before = at;
        }

        assert!(before.distance(from) > 1.0, "{way}: he only got from {from:?} to {before:?}");
    }
}

#[test]
fn nobody_walks_into_anybody_in_the_whole_story() {
    let content = content();

    for player in Player::all(&content).into_iter().take(3) {
        let mut game = scenario("quest1-start", &content);
        let obstacles = &content.places["village"].obstacles;

        while !Player::is_finished(&game.state) {
            let before = game.state.clone();
            play(&mut game, &content, &player);
            assert!(game.state.tick < u64::from(ticks(1800.0)), "{player:?} never finished");

            for (who, person) in game.state.cast.iter().filter(|(_, person)| person.at.z <= 0.0) {
                let solid = obstacles.iter().find(|solid| solid.seats.is_empty() && solid.shape.contains(person.at));
                assert!(
                    solid.is_none(),
                    "{who} is in {} at {}",
                    solid.map_or("", |solid| &solid.name),
                    game.state.tick
                );
            }

            for (index, one) in before.cast.keys().enumerate() {
                for other in before.cast.keys().skip(index + 1) {
                    let (was, now) = (before.cast[one].at, before.cast[other].at);
                    let is_level = (game.state.cast[one].at.z - game.state.cast[other].at.z).abs() < 1.0;
                    let far = apart(&game, one, other);
                    let is_apart = far >= gap(&content, one, other) - 1e-9 || far >= was.distance(now) - 1e-9;
                    // Hopping up beside somebody is not walking.
                    let sits = game.state.cast.values().any(|person| person.sits_on.is_some());
                    assert!(is_apart || !is_level || sits, "{one} and {other}, {far} m, at {}", game.state.tick);
                }
            }
        }

        assert!(is(&game, &content, "quest q2 done"));
    }
}

/// A person walking straight must get round wide trunks (> 0.5 m) and must not be trapped in a pocket
/// between two overlapping or narrow-gap circles of 1.5–3 m, deterministically.
#[test]
fn he_goes_round_wide_trunks_and_overlapping_pockets() {
    struct Case<'a> {
        label: &'a str,
        circles: &'a [([f64; 2], f64)],
        start: [f64; 2],
        command: &'a str,
        want_north: f64,
    }

    let base = content();
    let cases = [
        Case {
            label: "single 2.8m trunk",
            circles: &[([80.0, 66.0], 2.8)],
            start: [80.0, 60.0],
            command: "walk to 80,75",
            want_north: 74.8,
        },
        Case {
            label: "symmetric 2.2m overlapping pocket",
            circles: &[([78.2, 66.0], 2.2), ([81.8, 66.0], 2.2)],
            start: [80.0, 60.0],
            command: "walk to 80,76",
            want_north: 75.8,
        },
        Case {
            label: "unequal 1.6m + 2.9m overlapping pocket",
            circles: &[([78.4, 65.5], 1.6), ([82.1, 66.8], 2.9)],
            start: [80.2, 60.0],
            command: "walk to 80,76",
            want_north: 75.8,
        },
        Case {
            label: "staggered V-pocket 2.0m + 2.4m (narrow 0.2m gap)",
            circles: &[([78.0, 65.0], 2.0), ([81.9, 67.3], 2.4)],
            start: [80.0, 60.0],
            command: "walk to 80,76",
            want_north: 75.8,
        },
        Case {
            label: "three-circle mangrove pocket 1.5m + 2.5m + 1.8m",
            circles: &[([77.8, 66.0], 1.5), ([80.0, 68.2], 2.5), ([82.4, 66.2], 1.8)],
            start: [80.0, 61.0],
            command: "walk north",
            want_north: 74.0,
        },
    ];

    for Case { label, circles, start, command, want_north } in cases {
        let mut custom = base.clone();
        let village = custom.places.get_mut("village").expect("village");
        for (centre, radius) in circles {
            village.obstacles.push(Obstacle {
                name: format!("test trunk {label}"),
                shape: rpg_core::Shape::Circle { centre: *centre, radius: *radius },
                water: false,
                seats: Vec::new(),
            });
        }
        let run = || {
            let mut game = meadow(&custom, &[(HERO, start[0] - 80.0, start[1] - 60.0)]);
            act(&mut game, &custom, command);
            for _ in 0..ticks(35.0) {
                game.step(&custom, None);
                let at = game.state.cast[HERO].at;
                for (centre, radius) in circles {
                    let dist = at.distance(Vec3::new(centre[0], centre[1], 0.0));
                    assert!(dist > *radius, "{label}: walked inside trunk at {at:?} (dist={dist:.3}, r={radius})");
                }
            }
            (game.state.cast[HERO].at, game.state.cast[HERO].going.is_none())
        };

        let first = run();
        let second = run();
        assert_eq!(first, second, "{label}: steering must be deterministic");
        assert!(first.0.y >= want_north, "{label}: stuck in pocket at {:?} (wanted north >= {want_north})", first.0);
    }
}
