//! He goes up to a thing, stands where he can do it, and only then does it happen.

mod common;

use common::{act, content, files, is, put, reload, scenario, tap, touch, wait, wait_until};
use rpg_core::{Approach, Content, Event, HERO, Scenario, Vec3, ticks};

/// The clay in front of the board game, with nothing near it.
const OPEN: Vec3 = Vec3::new(120.0, 80.0, 0.0);

/// How long he stands there before his hands are on it, in ticks, measured on the animation.
const SHOVES: u32 = 36;
const SETS_UP: u32 = 37;

/// What he can do in a tick at a walk, in metres, and a little for rounding.
const A_STRIDE: f64 = 1.4 / 60.0 + 1e-9;

fn at(x: f64, y: f64) -> Vec3 {
    Vec3::new(x, y, 0.0)
}

/// So far that way from there, and so far to the left of it.
fn on(from: Vec3, way: Vec3, [far, aside]: [f64; 2]) -> Vec3 {
    at(from.x + way.x * far - way.y * aside, from.y + way.y * far + way.x * aside)
}

fn boy(game: &Scenario) -> Vec3 {
    game.state.cast[HERO].at
}

fn approach(game: &Scenario) -> &Approach {
    game.state.pressing.as_ref().and_then(|pressing| pressing.approach.as_ref()).expect("he is on his way")
}

fn is_waiting(game: &Scenario) -> bool {
    game.state.pressing.is_some()
}

/// Nobody is near, the stool is out in the open, and he looks at it from there.
fn in_the_open(content: &Content, hero: Vec3) -> Scenario {
    let mut game = scenario("quest2-wall", content);

    for other in game.state.cast.keys().cloned().collect::<Vec<_>>() {
        put(&mut game, &other, 150.0, 80.0);
        game.state.cast.get_mut(&other).expect("somebody").order = None;
    }

    game.state.things.entry("stool".to_owned()).or_default().at = Some(OPEN);
    put(&mut game, HERO, hero.x, hero.y);
    act(&mut game, content, "look at stool");

    game
}

/// The same, and it lies there with its top to the east.
fn lying(content: &Content, hero: Vec3) -> Scenario {
    let mut game = in_the_open(content, hero);
    let stool = game.state.things.get_mut("stool").expect("the stool");
    stool.is = Some("over".to_owned());
    stool.over = Some(at(1.0, 0.0));
    game.step(content, None);

    game
}

fn since(game: &Scenario, before: usize) -> Vec<Event> {
    game.history.events[before..].iter().map(|happened| happened.event.clone()).collect()
}

fn let_go(events: &[Event]) -> bool {
    events.iter().any(|event| matches!(event, Event::LetGo { on, .. } if on == "stool"))
}

fn has_changed(events: &[Event]) -> bool {
    events.iter().any(|event| {
        matches!(
            event,
            Event::WentOver { .. }
                | Event::Slid { .. }
                | Event::StoodUp { .. }
                | Event::Did { .. }
                | Event::Became { .. }
        )
    })
}

/// Lets it happen. Returns the ticks he walked, and those he stood there.
fn until_it_is_done(game: &mut Scenario, content: &Content) -> (u32, u32) {
    let (mut walked, mut stood) = (0, 0);

    while is_waiting(game) {
        let (was, is_there) = (boy(game), approach(game).route.is_empty());
        game.step(content, None);
        assert!(boy(game).distance(was) <= A_STRIDE, "he walks");

        if is_there {
            assert_eq!(boy(game), was, "he stands still");
            assert!(!is_waiting(game) || game.state.cast[HERO].facing == approach(game).way, "he faces it");
            stood += 1;
        } else {
            walked += 1;
        }

        assert!(walked + stood < 300, "he never got there");
    }

    (walked, stood)
}

// ---------------------------------------------------------------- Going there

/// From every side he walks to the same place behind it, stops there, and is still there afterwards.
#[test]
fn he_goes_behind_it_and_then_pushes_it_the_way_he_meant_to() {
    let content = content();

    for (x, y) in [(1.0, 0.0), (0.6, 0.8), (0.0, 1.0), (-0.6, 0.8), (-1.0, 0.0), (-0.6, -0.8), (0.0, -1.0), (0.6, -0.8)]
    {
        for far in [0.6, 1.1] {
            let (way, from) = (at(x, y), on(OPEN, at(x, y), [-far, 0.0]));
            let mut game = in_the_open(&content, from);
            let before = game.history.events.len();
            act(&mut game, &content, "use shove");

            let first = since(&game, before);
            assert_eq!(first, [Event::Began { verb: "shove".to_owned(), on: "stool".to_owned() }]);
            let plan = approach(&game).clone();
            assert!(plan.at.distance(on(OPEN, way, [-0.52, 0.22])) < 1e-9, "{plan:?}");
            assert!(plan.way.distance(way) < 1e-9 && plan.thing_at == OPEN, "{plan:?}");

            let before = game.history.events.len();
            let (walked, stood) = until_it_is_done(&mut game, &content);
            let least = ticks(from.distance(plan.at) / 1.4);
            assert!((least.saturating_sub(1)..=least + 3).contains(&walked), "{far} m: {walked} ticks, not {least}");
            assert_eq!(stood, SHOVES, "{far} m");

            // All of it on one tick, the way that was picked when he pressed the button. It isn't
            // straight away from where he stands now.
            let events = since(&game, before);
            assert!(matches!(&events[0], Event::Did { verb, .. } if verb == "shove"), "{events:?}");
            let fell = events.iter().find_map(|event| match event {
                Event::WentOver { way, .. } => Some(*way),
                _ => None,
            });
            assert_eq!(fell, Some(plan.way), "{events:?}");
            assert!(boy(&game).distance(plan.at) < 0.02, "{far} m: {:?}, not {:?}", boy(&game), plan.at);

            wait(&mut game, &content, 3.0);
            assert!(boy(&game).distance(plan.at) < 0.02, "he stays where he did it");
        }
    }
}

/// What lies there he takes hold of from the side that is closer.
#[test]
fn he_sets_it_up_from_the_closer_side() {
    let content = content();
    let (along, stances) = (at(1.0, 0.0), [[0.34, 0.55], [-0.16, -0.56]]);

    for (hero, closer) in [([0.4, 1.0], 0), ([-0.9, 0.5], 0), ([-0.3, -1.0], 1), ([0.9, -0.5], 1)] {
        let mut game = lying(&content, on(OPEN, along, hero));
        act(&mut game, &content, "use set_up");
        let plan = approach(&game).clone();
        assert!(plan.at.distance(on(OPEN, along, stances[closer])) < 1e-9, "{hero:?}: {plan:?}");
        // He faces it, straight across.
        assert!(plan.way.distance(at(0.0, if closer == 0 { -1.0 } else { 1.0 })) < 1e-9, "{hero:?}: {plan:?}");

        let (_, stood) = until_it_is_done(&mut game, &content);
        assert_eq!(stood, SETS_UP);
        assert!(is(&game, &content, "is stool standing") && boy(&game).distance(plan.at) < 0.02);

        // Somebody is in the way there, so he goes round to the other.
        let mut game = lying(&content, on(OPEN, along, hero));
        let taken = on(OPEN, along, stances[closer]);
        put(&mut game, "dad", taken.x, taken.y);
        let before = game.history.events.len();
        act(&mut game, &content, "use set_up");

        match &game.state.pressing {
            Some(_) => {
                let other = on(OPEN, along, stances[1 - closer]);
                assert!(approach(&game).at.distance(other) < 1e-9, "{hero:?}");
                until_it_is_done(&mut game, &content);
                assert!(is(&game, &content, "is stool standing"));
            }
            // Or that is too far to go for it, and then he says so at once.
            None => assert!(since(&game, before).iter().any(|event| matches!(event, Event::Refused { .. }))),
        }
    }
}

/// He is there already, so only his hands take time.
#[test]
fn from_the_right_place_he_does_not_walk() {
    let content = content();
    let mut game = lying(&content, on(OPEN, at(1.0, 0.0), [0.34, 0.55]));
    act(&mut game, &content, "use set_up");
    assert!(approach(&game).route.is_empty());
    // The press is the first of them.
    let (walked, stood) = until_it_is_done(&mut game, &content);
    assert_eq!((walked, stood), (0, SETS_UP - 1));
}

/// Wherever it ends up by the shelter, he can set it up again.
#[test]
fn he_gets_at_it_wherever_it_fell_by_the_shelter() {
    let content = content();
    let stool = at(43.05, 93.64);

    for (x, y) in [(1.0, 0.0), (-0.6, 0.8), (-1.0, 0.0), (-0.6, -0.8), (0.0, -1.0), (0.6, -0.8)] {
        let mut game = in_the_open(&content, on(stool, at(x, y), [-1.0, 0.0]));
        game.state.things.remove("stool");
        act(&mut game, &content, &format!("run dir:{x},{y}"));
        wait(&mut game, &content, 28.0 / 60.0);
        act(&mut game, &content, "stop");
        wait(&mut game, &content, 2.0);
        assert!(is(&game, &content, "is stool over"), "{x},{y}");

        // From where he stands, or after a step or two round it.
        let lies = game.state.things["stool"].at.expect("it fell");
        let here = boy(&game);
        let round = (0..16).map(|nth| {
            let side = [(1.0, 0.0), (0.924, 0.383), (0.707, 0.707), (0.383, 0.924)][nth % 4];
            let turned = [(side.0, side.1), (-side.1, side.0), (-side.0, -side.1), (side.1, -side.0)][nth / 4];
            on(lies, at(turned.0, turned.1), [0.85, 0.0])
        });
        let gets_there = [here].into_iter().chain(round).any(|from| {
            let mut game = game.clone();
            put(&mut game, HERO, from.x, from.y);
            act(&mut game, &content, "look at stool");
            act(&mut game, &content, "use set_up");

            is_waiting(&game) && {
                until_it_is_done(&mut game, &content);
                is(&game, &content, "is stool standing")
            }
        });
        assert!(gets_there, "{x},{y}: nobody can set it up at {lies:?}");
    }
}

// ---------------------------------------------------------------- What comes in between

/// Until his hands are on it nothing has happened to it, and he is where he got to.
fn nothing_came_of_it(said: &str, game: &mut Scenario, content: &Content, before: usize, stool: Option<Vec3>) {
    let events = since(game, before);
    assert!(let_go(&events) && !has_changed(&events), "{said}: {events:?}");
    assert_eq!(game.state.pressing, None, "{said}");
    assert_eq!(game.state.things["stool"].at, stool, "{said}");
    assert!(is(game, content, "is stool standing"), "{said}");
}

/// On every tick, from the press until the last one before it gives.
#[test]
fn walking_off_calls_it_off_on_any_tick() {
    let content = content();
    let mut game = in_the_open(&content, at(OPEN.x - 1.1, OPEN.y));
    act(&mut game, &content, "use shove");
    let mut times = 0;

    while is_waiting(&game) {
        let mut other = game.clone();
        let (before, was) = (other.history.events.len(), boy(&other));
        act(&mut other, &content, "walk dir:-1,0");
        nothing_came_of_it("walking off", &mut other, &content, before, Some(OPEN));
        assert!(boy(&other).x < was.x, "he goes where he is steered");
        times += 1;
        game.step(&content, None);
    }

    assert!(times > 40, "{times}");
    assert!(is(&game, &content, "is stool over"));
}

/// The button is up, and nobody steers. That is how a tap is, and no reason to stop.
#[test]
fn letting_go_of_the_button_does_not() {
    let content = content();
    let start = || in_the_open(&content, at(OPEN.x - 1.1, OPEN.y));
    let (mut plain, mut other) = (start(), start());
    act(&mut plain, &content, "use shove");
    act(&mut other, &content, "use shove");
    let mut nth = 0;

    while is_waiting(&other) {
        plain.step(&content, None);
        act(&mut other, &content, ["release", "stop"][nth % 2]);
        nth += 1;
        assert_eq!(plain.state.hash(), other.state.hash(), "after {nth} ticks");
    }

    assert!(is(&other, &content, "is stool over"));
}

#[test]
fn he_lets_it_be_if_it_moves_or_changes_or_somebody_takes_his_time() {
    let content = content();

    // While he walks, and while he bends down to it.
    for after in [3, 50] {
        let start = || {
            let mut game = in_the_open(&content, at(OPEN.x - 1.1, OPEN.y));
            act(&mut game, &content, "use shove");

            for _ in 0..after {
                game.step(&content, None);
            }

            assert_eq!(approach(&game).route.is_empty(), after == 50);
            let before = game.history.events.len();

            (game, before)
        };

        let (mut game, before) = start();
        let there = at(OPEN.x + 0.3, OPEN.y);
        game.state.things.get_mut("stool").expect("the stool").at = Some(there);
        game.step(&content, None);
        nothing_came_of_it("it is somewhere else", &mut game, &content, before, Some(there));
        let stays = boy(&game);
        wait(&mut game, &content, 1.0);
        assert_eq!(boy(&game), stays, "he stops there");

        // Somebody else was faster.
        let (mut game, before) = start();
        let stool = game.state.things.get_mut("stool").expect("the stool");
        stool.is = Some("over".to_owned());
        stool.over = Some(at(1.0, 0.0));
        game.step(&content, None);
        let events = since(&game, before);
        assert!(let_go(&events) && !has_changed(&events) && !is_waiting(&game), "{events:?}");

        // He has his hands full.
        let (mut game, before) = start();
        game.state.cast.get_mut(HERO).expect("he is here").carrying =
            scenario("quest1-carrying", &content).state.cast[HERO].carrying.clone();
        game.step(&content, None);
        nothing_came_of_it("his hands are full", &mut game, &content, before, Some(OPEN));
    }
}

/// A scene that holds him comes first.
#[test]
fn a_scene_that_wants_him_comes_first() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    let mut held = scenario("quest2-listen", &content);
    while !held.state.is_held(&content) {
        held.step(&content, None);
        assert!(held.state.tick < 3600, "nothing held him");
    }

    game.state.things.entry("stool".to_owned()).or_default().at = Some(OPEN);
    put(&mut game, HERO, OPEN.x - 1.1, OPEN.y);
    act(&mut game, &content, "look at stool");
    act(&mut game, &content, "use shove");
    wait(&mut game, &content, 0.1);
    let before = game.history.events.len();
    game.state.scene = held.state.scene.clone();
    game.step(&content, None);
    nothing_came_of_it("a scene", &mut game, &content, before, Some(OPEN));
}

/// Somebody steps into the place, or stands on the way to it. He gives up within a second or so.
#[test]
fn he_gives_up_when_somebody_is_in_the_way() {
    let content = content();

    for (x, y) in [(-0.52, 0.22), (-0.8, 0.1)] {
        let mut game = in_the_open(&content, at(OPEN.x - 1.15, OPEN.y));
        act(&mut game, &content, "use shove");
        let (patience, before) = (approach(&game).patience, game.history.events.len());
        put(&mut game, "dad", OPEN.x + x, OPEN.y + y);
        let mut waited = 0;

        while is_waiting(&game) {
            game.step(&content, None);
            waited += 1;
            assert!(waited <= patience, "{waited} ticks of {patience}");
        }

        nothing_came_of_it("somebody is there", &mut game, &content, before, Some(OPEN));
        assert_eq!(game.state.cast[HERO].going, None);
        assert_eq!(game.state.cast["dad"].at, at(OPEN.x + x, OPEN.y + y), "nobody is pushed aside");
    }
}

/// Uyai is never far behind him. Whoever stands in between already, he goes round.
#[test]
fn he_goes_round_whoever_stands_there_already() {
    let content = content();
    let here = at(OPEN.x - 0.8, OPEN.y + 0.85);

    let mut game = lying(&content, here);
    act(&mut game, &content, "use set_up");
    assert_eq!(approach(&game).route, [approach(&game).at], "straight there");

    let mut game = lying(&content, here);
    put(&mut game, "dad", OPEN.x - 0.25, OPEN.y + 0.75);
    // And somebody is on the other side of it.
    put(&mut game, "efiong", OPEN.x - 0.16, OPEN.y - 0.56);
    act(&mut game, &content, "use set_up");
    assert!(approach(&game).route.len() > 1, "{:?}", approach(&game));
    until_it_is_done(&mut game, &content);
    assert!(is(&game, &content, "is stool standing"));
}

// ---------------------------------------------------------------- When there is no room

/// The net is where he would have to stand, or the log is. He isn't offered it at all.
#[test]
fn where_he_can_not_stand_it_is_not_offered() {
    let content = content();
    let mut game = in_the_open(&content, at(OPEN.x - 0.9, OPEN.y));
    let is_offered = |game: &Scenario| game.state.prompts(&content).iter().any(|prompt| prompt.verb == "shove");
    assert!(is_offered(&game));

    put(&mut game, "dad", OPEN.x - 0.52, OPEN.y + 0.22);
    assert!(!is_offered(&game));
    let before = game.history.events.len();
    act(&mut game, &content, "use shove");
    let events = since(&game, before);
    assert!(matches!(&events[..], [Event::Refused { .. }]), "{events:?}");
    assert_eq!(game.state.pressing, None);
    assert_eq!(game.state.things["stool"].at, Some(OPEN));
}

/// There is room, but somebody stands on every way to it that is short enough.
#[test]
fn where_he_can_not_get_it_is_refused_at_once() {
    let content = content();
    let mut game = lying(&content, at(OPEN.x + 0.34, OPEN.y + 1.1));

    // The baskets and the log stand all about him. He can't squeeze through between them.
    let here = boy(&game);

    for (thing, x, y) in [("basket_path", 0.0, -0.42), ("crab_basket", 0.38, 0.1)] {
        game.state.things.entry(thing.to_owned()).or_default().at = Some(at(here.x + x, here.y + y));
    }

    let people: Vec<String> = game.state.cast.keys().filter(|who| *who != HERO).cloned().collect();
    let beside = [(-0.38, 0.1), (-0.2, 0.4), (0.25, 0.42)];
    assert!(people.len() >= beside.len());

    for (who, (x, y)) in people.iter().zip(beside) {
        put(&mut game, who, here.x + x, here.y + y);
    }

    let is_offered = game.state.prompts(&content).iter().any(|prompt| prompt.verb == "set_up");
    assert!(is_offered, "there is room to do it");
    let before = game.history.events.len();
    act(&mut game, &content, "use set_up");
    let events = since(&game, before);
    let why = events.iter().find_map(|event| match event {
        Event::Refused { why, .. } => Some(why.as_str()),
        _ => None,
    });
    assert_eq!(why, Some("he can't get at it from here"), "{events:?}");
    assert!(!is_waiting(&game) && is(&game, &content, "is stool over"));
}

// ---------------------------------------------------------------- Saved on the way

#[test]
fn saved_on_any_tick_it_ends_the_same() {
    let content = content();
    let mut game = in_the_open(&content, at(OPEN.x - 1.1, OPEN.y + 0.3));
    act(&mut game, &content, "use shove");
    let mut saved = Vec::new();

    while is_waiting(&game) {
        saved.push(reload(&game, &content));
        game.step(&content, None);
    }

    assert!(saved.len() > 40);
    wait(&mut game, &content, 2.0);

    for mut other in saved {
        let tick = other.state.tick;

        while other.state.tick < game.state.tick {
            other.step(&content, None);
        }

        assert_eq!(other.state.hash(), game.state.hash(), "saved on tick {tick}");
    }
}

/// A game from before this has no such thing in it, and what he was holding then goes on.
#[test]
fn a_hold_is_as_it_was_and_so_is_an_old_game() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    put(&mut game, "dad", 65.0, 110.0);
    game.state.cast.get_mut("dad").expect("dad").order = None;
    put(&mut game, HERO, 42.6, 94.4);
    act(&mut game, &content, "look at loose_log");
    act(&mut game, &content, "hold roll");
    let text = game.to_json();
    assert!(text.contains("\"pressing\"") && !text.contains("approach"), "an old game reads the same");

    let mut other = reload(&game, &content);
    act(&mut other, &content, "release");
    assert!(!is(&other, &content, "is loose_log rolled") && !is_waiting(&other));

    let here = boy(&game);
    wait_until(&mut game, &content, "is loose_log rolled");
    assert_eq!(boy(&game), here, "he doesn't go anywhere for it");
}

#[test]
fn a_game_that_makes_no_sense_is_refused() {
    let content = content();
    let mut game = in_the_open(&content, at(OPEN.x - 1.1, OPEN.y));
    act(&mut game, &content, "use shove");
    let wrong = |change: fn(&mut Approach)| {
        let mut game = game.clone();
        change(game.state.pressing.as_mut().and_then(|pressing| pressing.approach.as_mut()).expect("he is on his way"));

        Scenario::parse("saved.json", &game.to_json(), &content).expect_err("it was accepted").to_string()
    };

    assert!(wrong(|approach| approach.way = at(2.0, 0.0)).contains("one metre long"));
    assert!(wrong(|approach| approach.at = at(1.0, 1.0)).contains("`route` ends `at`"));
    assert!(wrong(|approach| approach.brace = 1_000_000).contains("nobody takes that long"));

    let mut game = game.clone();
    game.state.pressing.as_mut().expect("he is on his way").verb = "sit_on_the_stool".to_owned();
    let problem = Scenario::parse("saved.json", &game.to_json(), &content).expect_err("it was accepted").to_string();
    assert!(problem.contains("he doesn't have to go anywhere for that"), "{problem}");
}

#[test]
fn a_mistake_in_where_he_stands_is_caught_when_it_loads() {
    let wrong = |right: &str, wrong: &str| {
        let mut files = files();
        let village = files.get_mut("places/village.toml").expect("the village");
        assert!(village.contains(right), "{right}");
        *village = village.replacen(right, wrong, 1);

        Content::load(&files).expect_err("it was accepted").to_string()
    };

    let stands = "stands = [[-0.52, 0.22]]\nbraces = 0.6\n";
    assert!(wrong(stands, "stands = [[-0.1, 0.1]]\nbraces = 0.6\n").contains("within his `reach`"));
    assert!(wrong(stands, "stands = [[-3.0, 0.1]]\nbraces = 0.6\n").contains("within his `reach`"));
    assert!(wrong(stands, "stands = [[-0.52, 0.22]]\n").contains("go together"));
    assert!(wrong(stands, "braces = 0.6\n").contains("go together"));
    assert!(wrong(stands, "stands = [[-0.52, 0.22]]\nbraces = 0.6\nhold = 1\n").contains("is for a tap"));
}

// ---------------------------------------------------------------- Everybody else

/// Running into it, or Dad setting it up, has nothing to do with where the boy stands for it.
#[test]
fn running_into_it_and_dad_are_as_they_were() {
    let content = content();
    let mut game = in_the_open(&content, at(OPEN.x - 1.0, OPEN.y));
    act(&mut game, &content, "run dir:1,0");

    while !is(&game, &content, "is stool over") {
        assert_eq!(game.state.pressing, None);
        game.step(&content, None);
        assert!(game.state.cast[HERO].at.x < OPEN.x, "he ran past it");
    }

    act(&mut game, &content, "stop");
    wait(&mut game, &content, 1.0);
    put(&mut game, HERO, 65.0, 110.0);
    put(&mut game, "dad", OPEN.x + 2.0, OPEN.y + 2.0);
    wait_until(&mut game, &content, "is stool standing");
    let by_dad = |event: &Event| matches!(event, Event::StoodUp { by: Some(by), .. } if by == "dad");
    assert!(game.history.events.iter().any(|happened| by_dad(&happened.event)));
    assert!(!game.history.events.iter().any(|happened| matches!(happened.event, Event::Began { .. })));
}

/// The two baskets, which are done the same way.
#[test]
fn the_baskets_are_done_the_same_way() {
    let content = content();

    for (thing, verb, brace) in [("crab_basket", "tip", 32), ("basket_path", "shove", 32)] {
        let mut game = in_the_open(&content, at(OPEN.x - 1.0, OPEN.y + 3.0));
        game.state.things.entry(thing.to_owned()).or_default().at = Some(at(OPEN.x, OPEN.y + 3.0));
        act(&mut game, &content, &format!("look at {thing}"));
        act(&mut game, &content, &format!("use {verb}"));
        let way = approach(&game).way;
        let (_, stood) = until_it_is_done(&mut game, &content);
        assert_eq!(stood, brace, "{thing}");

        match thing {
            "crab_basket" => {
                assert_eq!(game.state.things[thing].over, Some(way));
                wait(&mut game, &content, 1.0);
                touch(&mut game, &content, "set_up", thing);
                assert!(is(&game, &content, "is crab_basket standing_again"));
            }
            _ => assert!(game.state.things[thing].at.expect("it slid").x > OPEN.x + 0.1),
        }
    }
}

/// She does it after him, when his hands have been on it, and not when he only set off.
#[test]
fn nobody_copies_what_he_only_meant_to_do() {
    let content = content();
    let mut game = common::on_the_way(&content, 118.9, 80.0);
    game.state.things.entry("stool".to_owned()).or_default().at = Some(OPEN);
    act(&mut game, &content, "look at stool");
    act(&mut game, &content, "use shove");
    wait(&mut game, &content, 0.2);
    assert_eq!(game.state.copying, None);
    act(&mut game, &content, "walk dir:-1,0");
    act(&mut game, &content, "stop");
    wait(&mut game, &content, 1.0);
    assert!(let_go(&since(&game, 0)));
    assert!(game.state.copying.is_none() && is(&game, &content, "is stool standing"));
    act(&mut game, &content, "look at stool");
    tap(&mut game, &content, "use shove");
    assert!(is(&game, &content, "is stool over"), "{:?}", game.history.events);
    assert!(common::has_done(&game, HERO, "shove", "stool"));
}
