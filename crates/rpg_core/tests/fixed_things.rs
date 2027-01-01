//! What goes over by Dad's shelter, or slides there, stops at what never gives: the
//! stump, the basket behind it, the net on its rack, the log and the posts.

mod common;

use common::{act, content, files, is, put, reload, scenario, tap, touch, wait, wait_until};
use rpg_core::{Content, Event, HERO, Scenario, Vec3, ticks};

/// From one end to the other of its middle, and how far it reaches from there. These
/// are measured on the models, apart from what the content says.
struct Measured {
    name: &'static str,
    ends: [Vec3; 2],
    radius: f64,
}

const fn at(x: f64, y: f64) -> Vec3 {
    Vec3::new(x, y, 0.0)
}

const fn round(name: &'static str, middle: Vec3, radius: f64) -> Measured {
    Measured { name, ends: [middle, middle], radius }
}

/// Without the log, which is not always in the same place.
const FIXED: [Measured; 8] = [
    round("the stump", at(41.641_835_55, 93.340_093_21), 0.259_680_66),
    round("the basket under the shelter", at(41.264_957_26, 91.407_443_73), 0.287_366_84),
    Measured {
        name: "the net",
        ends: [at(43.611_420_41, 91.954_943_39), at(42.901_148_93, 93.114_001_11)],
        radius: 0.092_346_19,
    },
    round("a pole of the rack", at(43.75, 91.88), 0.05),
    round("a pole of the rack", at(42.89, 93.27), 0.05),
    round("a post", at(41.71, 92.26), 0.06),
    round("a post", at(40.96, 93.48), 0.07),
    round("a post", at(40.54, 94.17), 0.05),
];

/// The log is round at both ends here, and those are as far in as it is thick.
const LOG: [Vec3; 2] = [at(42.893, 93.246), at(42.398, 93.399)];
const LOG_RADIUS: f64 = 0.178;
const ROLLS: Vec3 = at(0.16, 0.51);

/// How far into something the rules let it lie, and two millimetres for what the
/// content rounds off.
const A_CENTIMETRE: f64 = 0.012;

/// How high and how wide they are.
const STOOL: [f64; 2] = [0.34, 0.34];
const BASKET: [f64; 2] = [0.36, 0.45];

const SIDES: [(f64, f64); 8] =
    [(1.0, 0.0), (0.6, 0.8), (0.0, 1.0), (-0.6, 0.8), (-1.0, 0.0), (-0.6, -0.8), (0.0, -1.0), (0.6, -0.8)];

fn on(from: Vec3, way: Vec3, far: f64) -> Vec3 {
    at(from.x + way.x * far, from.y + way.y * far)
}

fn by(from: Vec3, far: Vec3) -> Vec3 {
    on(from, far, 1.0)
}

fn log(is_rolled: bool) -> Measured {
    let ends = if is_rolled { LOG.map(|end| by(end, ROLLS)) } else { LOG };

    Measured { name: "the log", ends, radius: LOG_RADIUS }
}

/// The log's ends are flat, and nothing may lie on a corner of them either: at rest
/// there is no tolerance at all.
fn is_off_the_log(said: &str, middle: Vec3, over: Option<Vec3>, size: [f64; 2], is_rolled: bool) {
    let ends = [at(43.063, 93.193), at(42.228, 93.452)].map(|end| if is_rolled { by(end, ROLLS) } else { end });
    let way = ends[0].direction_to(ends[1]).expect("it is long");

    for side in [-1.0, -0.5, 0.0, 0.5, 1.0] {
        let [one, other] = ends.map(|end| on(end, at(-way.y, way.x), side * LOG_RADIUS));
        let left = room(&Measured { name: "the log", ends: [one, other], radius: 0.0 }, middle, over, size);
        assert!(if over.is_some() { left > 0.0 } else { left > -1e-6 }, "{said}: {middle:?} is {left} m from the log");
    }
}

/// How much room there is between one of them and something that stands, or lies this way.
fn room(it: &Measured, middle: Vec3, over: Option<Vec3>, [high, wide]: [f64; 2]) -> f64 {
    let [one, other] = it.ends;

    (0..=200)
        .map(|part| {
            let point = on(one, at(other.x - one.x, other.y - one.y), f64::from(part) / 200.0);
            let (x, y) = (point.x - middle.x, point.y - middle.y);

            over.map_or((x * x + y * y).sqrt() - wide / 2.0, |way| {
                let along = ((x * way.x + y * way.y).abs() - high / 2.0).max(0.0);
                let across = ((y * way.x - x * way.y).abs() - wide / 2.0).max(0.0);

                (along * along + across * across).sqrt()
            }) - it.radius
        })
        .fold(f64::INFINITY, f64::min)
}

/// Neither where it is, nor anywhere between there and where it came from.
fn is_clear(said: &str, from: Vec3, to: Vec3, over: Option<Vec3>, size: [f64; 2], is_rolled: bool) {
    for it in FIXED.iter().chain([&log(is_rolled)]) {
        let left = room(it, to, over, size);
        assert!(left > -A_CENTIMETRE, "{said}: {to:?} is {left} m from {}", it.name);

        // If it stood in it to begin with, it may leave.
        for part in 0..=100 {
            let middle = on(from, at(to.x - from.x, to.y - from.y), f64::from(part) / 100.0);
            let left = room(it, middle, None, size);
            assert!(left > -A_CENTIMETRE, "{said}: on its way from {from:?} to {to:?} it is {left} m from {}", it.name);
        }
    }
}

/// Everything that moved did so without going through anything.
fn all_is_clear(said: &str, game: &Scenario) {
    let is_rolled = game.state.things.get("loose_log").and_then(|log| log.is.as_deref()) == Some("rolled");

    for happened in &game.history.events {
        match &happened.event {
            Event::WentOver { thing, from, at, way, .. } if thing == "stool" => {
                is_clear(said, *from, *at, Some(*way), STOOL, is_rolled);
            }
            // What the log takes along was where the log is now.
            Event::Slid { thing, from, at, by }
                if (thing == "stool" || thing == "basket_path") && by.as_deref() != Some("loose_log") =>
            {
                let over = game.state.things[thing].over;
                is_clear(said, *from, *at, over, if thing == "stool" { STOOL } else { BASKET }, is_rolled);
            }
            _ => {}
        }
    }

    // And where they are in the end, however they got there.
    for (thing, size) in [("stool", STOOL), ("basket_path", BASKET)] {
        if let Some(now) = game.state.things.get(thing)
            && let Some(to) = now.at
        {
            is_clear(said, to, to, now.over, size, is_rolled);
            is_off_the_log(said, to, now.over, size, is_rolled);
        }
    }

    // Nor does one of them end up in the other.
    if let Some(stool) = game.state.things.get("stool").filter(|stool| stool.falling.is_none())
        && let Some(middle) = stool.at
    {
        let basket = game.state.things.get("basket_path").and_then(|basket| basket.at);
        let basket = round("the basket", basket.unwrap_or(at(42.66, 92.82)), BASKET[1] / 2.0);
        let left = room(&basket, middle, stool.over, STOOL);
        assert!(left > -A_CENTIMETRE, "{said}: {middle:?} is {left} m from the basket by the shelter");
    }
}

/// The same start as the film of it: everything is where it always is, and only the boy is here.
fn on_film(content: &Content, hero: Vec3, look: &str) -> Scenario {
    let text = format!(
        r#"{{"version":2,"title":"The stool","about":"By the shelter","state":{{"place":"village","day":1,
        "time_of_day":"golden_hour","seed":1612,"cast":{{"hero":{{"at":[{},{},0],"look":"{look}"}}}}}}}}"#,
        hero.x, hero.y
    );

    Scenario::parse("film.json", &text, content).unwrap_or_else(|problems| panic!("{problems}"))
}

/// He runs into the stool where it stands, from a metre away.
fn runs_into_the_stool(content: &Content, (x, y): (f64, f64)) -> Scenario {
    let stool = content.places["village"].things["stool"].at;
    let mut game = on_film(content, on(stool, at(x, y), -1.0), "stool");
    act(&mut game, content, &format!("run dir:{x},{y}"));

    while game.state.tick < 29 {
        game.step(content, None);
    }

    act(&mut game, content, "stop");

    game
}

fn is_close(one: Vec3, x: f64, y: f64) -> bool {
    at(one.x, one.y).distance(at(x, y)) < 0.002
}

// ---------------------------------------------------------------- The places on the film

#[test]
fn the_stool_goes_over_from_every_side_and_lies_in_nothing() {
    let content = content();
    let stool = content.places["village"].things["stool"].at;
    let mut lies = Vec::new();

    // From the other two sides the log and the basket are in front of it.
    for side in SIDES.into_iter().filter(|side| *side != (0.6, 0.8) && *side != (0.0, 1.0)) {
        let mut game = runs_into_the_stool(&content, side);
        wait(&mut game, &content, 2.0);
        let said = format!("{side:?}");
        all_is_clear(&said, &game);

        let thing = game.state.things.get("stool").unwrap_or_else(|| panic!("{said}: nothing happened"));
        assert!(is(&game, &content, "is stool over") && thing.falling.is_none(), "{said}: {thing:?}");
        let (now, over) = (thing.at.expect(&said), thing.over.expect(&said));
        assert!(over.x * side.0 + over.y * side.1 > 0.9, "{said}: it went {over:?}");
        // As far as a fall and the slide after it go, and as far as the rules look for room.
        assert!(now.distance(stool) < 1.3, "{said}: {} m", now.distance(stool));
        it_came_down_on_its_line(&said, &game);
        lies.push(now);
    }

    // The log and the net are right behind it on these, so it comes down short of them.
    assert!(is_close(lies[2], 42.960, 93.640), "west: {:?}", lies[2]);
    assert!(is_close(lies[3], 42.979, 93.638), "southwest: {:?}", lies[3]);
    assert!(is_close(lies[4], 43.050, 93.620), "south: {:?}", lies[4]);
    assert!(is_close(lies[5], 43.050, 93.640), "southeast: {:?}", lies[5]);
    // And on these there is nothing in its way.
    assert!(is_close(lies[0], 44.246, 93.212), "east: {:?}", lies[0]);
    assert!(is_close(lies[1], 42.288, 94.656), "northwest: {:?}", lies[1]);
}

/// What stops it on its way down stops it there, with room to spare. It never skates to
/// the side along the face of the log. Once it lies there he may run on into it, and
/// that is a push of its own.
fn it_came_down_on_its_line(said: &str, game: &Scenario) {
    let mut fell = None;

    for happened in &game.history.events {
        match &happened.event {
            Event::WentOver { thing, from, at, way, .. } if thing == "stool" => {
                let (x, y) = (at.x - from.x, at.y - from.y);
                let (along, aside) = (x * way.x + y * way.y, y * way.x - x * way.y);
                assert!(aside.abs() < 0.001, "{said}: it went {aside} m to the side");
                assert!(along >= 0.0, "{said}: it went {along} m toward him");
                let left = room(&log(false), *at, Some(*way), STOOL);
                assert!(left > 0.004, "{said}: it is {left} m from the log");
                fell = Some(*at);
            }
            Event::CameToRest { thing, at } if thing == "stool" => {
                assert_eq!(Some(*at), fell, "{said}: it moved as it fell");
            }
            _ => {}
        }
    }

    let (fell, now) = (fell.expect("it went over"), game.state.things["stool"].at.expect("it lies there"));
    assert!(now.distance(fell) < 0.08, "{said}: he pushed it {} m after that", now.distance(fell));
}

/// The log is right behind it. It still goes over, and lies up against the log.
#[test]
fn a_shove_toward_the_log_puts_it_over() {
    let content = content();
    let stool = content.places["village"].things["stool"].at;
    let mut game = on_film(&content, on(stool, at(-0.6, -0.8), -0.5), "stool");
    tap(&mut game, &content, "use shove");
    wait(&mut game, &content, 1.0);
    all_is_clear("a shove", &game);
    assert!(is(&game, &content, "is stool over"), "{:?}", game.history.events);
}

#[test]
fn the_basket_slides_as_far_as_the_net() {
    let content = content();
    let basket = content.places["village"].things["basket_path"].at;
    let mut game = on_film(&content, on(basket, at(1.0, 0.0), -0.6), "basket_path");
    wait(&mut game, &content, 20.0 / 60.0);
    tap(&mut game, &content, "use shove");
    wait(&mut game, &content, 1.0);
    all_is_clear("a shove", &game);

    let now = game.state.things["basket_path"].at.expect("it slid");
    assert!(is_close(now, 42.697, 92.820), "{now:?}");

    // However often he does it, and from wherever he stands.
    for side in SIDES {
        let mut game = on_film(&content, on(basket, at(side.0, side.1), -0.6), "basket_path");

        for _ in 0..6 {
            tap(&mut game, &content, "use shove");
            wait(&mut game, &content, 0.6);
            act(&mut game, &content, &format!("run dir:{},{}", side.0, side.1));
            wait(&mut game, &content, 0.6);
            act(&mut game, &content, "stop");
            all_is_clear(&format!("{side:?}"), &game);
        }
    }
}

/// From all about each of them, and not only from where the film is.
#[test]
fn nothing_is_pushed_into_what_never_gives() {
    let content = content();
    let mut times = 0;

    for it in FIXED.iter().take(3).chain([&log(false)]) {
        for (nth, (x, y)) in SIDES.into_iter().enumerate() {
            let middle = at(f64::midpoint(it.ends[0].x, it.ends[1].x), f64::midpoint(it.ends[0].y, it.ends[1].y));
            let stool = on(middle, at(x, y), 0.75);
            let is_free = |other: &Measured| room(other, stool, None, STOOL) > 0.0;

            let basket = round("the basket", at(42.66, 92.82), BASKET[1] / 2.0);

            if !FIXED.iter().chain([&log(false), &basket]).all(is_free) {
                continue;
            }

            // Straight at it, and a bit to either side.
            for turn in [7, 0, 1] {
                let way = SIDES[(nth + 4 + turn) % 8];
                let way = at(way.0, way.1);
                let hero = on(stool, way, -0.5);
                let mut game = on_film(&content, at(43.9, 94.6), "stool");
                put(&mut game, HERO, hero.x, hero.y);
                let thing = game.state.things.entry("stool".to_owned()).or_default();
                thing.at = Some(stool);
                act(&mut game, &content, &format!("run dir:{},{}", way.x, way.y));
                wait(&mut game, &content, 1.2);
                all_is_clear(&format!("{} from {stool:?}, {way:?}", it.name), &game);
                times += usize::from(!game.history.events.is_empty());
            }
        }
    }

    assert!(times > 30, "only {times} places had room");
}

/// What the picture says counts only where there is room for it.
#[test]
fn the_engine_can_not_put_it_there_either() {
    let content = content();
    let mut game = runs_into_the_stool(&content, (-1.0, 0.0));
    wait(&mut game, &content, 2.0);
    let ours = game.state.things["stool"].at.expect("it lies");

    // Where it came to lie before, in the bark of the stump.
    act(&mut game, &content, "rest stool 41.807,93.687 over -1,0");
    assert_eq!(game.state.things["stool"].at, Some(ours));

    act(&mut game, &content, &format!("rest stool {},{} over -1,0", ours.x, ours.y + 0.2));
    assert_eq!(game.state.things["stool"].at.expect("it lies").y, ours.y + 0.2);
}

#[test]
fn a_game_saved_on_any_tick_of_it_ends_the_same() {
    let content = content();

    for side in [(-1.0, 0.0), (-0.6, -0.8), (0.0, -1.0)] {
        let mut game = runs_into_the_stool(&content, side);
        let mut saved = Vec::new();

        while game.state.tick < 90 {
            saved.push(reload(&game, &content));
            game.step(&content, None);
        }

        for mut other in saved {
            let saved_on = other.state.tick;

            while other.state.tick < game.state.tick {
                other.step(&content, None);
            }

            assert_eq!(other.state.hash(), game.state.hash(), "{side:?}, saved on tick {saved_on}");
        }
    }
}

// ---------------------------------------------------------------- The log rolls

/// The stool stands where it rolls to. It goes along, and is never under it.
#[test]
fn the_log_takes_the_stool_along() {
    let content = content();
    let stool = content.places["village"].things["stool"].at;
    let mut game = on_film(&content, at(42.45, 92.95), "loose_log");
    touch(&mut game, &content, "roll", "loose_log");
    assert!(is(&game, &content, "is loose_log rolled"));
    all_is_clear("rolled", &game);

    let pushed = game.history.events.iter().find_map(|happened| match &happened.event {
        Event::Slid { thing, from, at, by } if thing == "stool" => Some((*from, *at, by.clone())),
        _ => None,
    });
    let (from, to, by) = pushed.expect("it was in the way");
    assert_eq!((from, by.as_deref()), (stool, Some("loose_log")));
    assert!(from.distance(to) < 0.6, "{} m", from.distance(to));
    assert!(is(&game, &content, "is stool standing"));
    let mut saved = reload(&game, &content);

    for game in [&mut game, &mut saved] {
        put(game, HERO, 65.0, 100.0);
        wait_until(game, &content, "is loose_log rolled_back");
        all_is_clear("rolled back", game);
    }

    assert_eq!(saved.state.hash(), game.state.hash());
}

/// Nobody can roll it onto somebody's feet, or start to and have them walk into it.
#[test]
fn the_log_does_not_roll_onto_anybody() {
    let content = content();
    let behind = at(42.45, 92.95);
    let ahead = at(42.55, 93.95);
    let with = |dad: Vec3| {
        let mut game = scenario("quest2-wall", &content);
        put(&mut game, "dad", dad.x, dad.y);
        game.state.cast.get_mut("dad").expect("dad").order = None;
        game.state.things.entry("stool".to_owned()).or_default().at = Some(Vec3::new(120.0, 80.0, 0.0));
        put(&mut game, HERO, behind.x, behind.y);
        act(&mut game, &content, "look at loose_log");

        game
    };

    let mut game = with(ahead);
    let events = act(&mut game, &content, "use roll");
    assert!(events.iter().any(|event| matches!(event, Event::Refused { .. })), "{events:?}");

    // He starts, and Dad is there before it goes.
    let mut game = with(at(60.0, 100.0));
    act(&mut game, &content, "use roll");
    wait(&mut game, &content, 0.3);
    put(&mut game, "dad", ahead.x, ahead.y);
    wait(&mut game, &content, 1.0);
    assert!(!is(&game, &content, "is loose_log rolled"));

    // Once he has gone, it rolls.
    put(&mut game, "dad", 60.0, 100.0);
    touch(&mut game, &content, "roll", "loose_log");
    assert!(is(&game, &content, "is loose_log rolled"));
}

// ---------------------------------------------------------------- People

/// What stops a basket is no wall to a boy. He squeezes in between, and hides in the net.
#[test]
fn people_still_get_by() {
    let content = content();
    let mut game = on_film(&content, at(41.25, 93.9), "stool");
    act(&mut game, &content, "walk dir:0,-1");
    wait(&mut game, &content, 1.5);
    assert!(game.state.cast[HERO].at.y < 93.0, "{:?}", game.state.cast[HERO].at);

    let mut game = on_film(&content, at(43.9, 92.85), "hanging_net");
    act(&mut game, &content, "hold hide");
    wait(&mut game, &content, 1.0);
    assert!(is(&game, &content, "is hanging_net with_feet"), "{:?}", game.history.events);
}

/// The log has come to rest on Dad's foot. The way that he looks for leads out of it,
/// and no bit of it leads further in, however short it is.
#[test]
fn no_way_leads_further_into_anything() {
    let content = content();
    let body = content.cast["dad"].body;

    for (x, y) in [(0.0, 0.25), (0.1, 0.3), (-0.1, -0.28), (0.3, 0.2), (-0.35, 0.1), (0.0, 0.36)] {
        let middle = at(42.65 + x, 93.32 + y);
        let apart = |at: Vec3| room(&log(false), at, None, [0.0, 2.0 * body]);

        for to in [at(44.5, 93.9), at(40.3, 91.6), at(42.0, 95.5), at(42.9, 90.6)] {
            let mut game = scenario("quest2-wall", &content);
            put(&mut game, "dad", middle.x, middle.y);
            let start = game.state.cast["dad"].at;
            let tick = game.state.tick;
            let stool = game.state.things.entry("stool".to_owned()).or_default();
            stool.is = Some("over".to_owned());
            stool.over = Some(Vec3::new(1.0, 0.0, 0.0));
            stool.at = Some(to);
            stool.since = tick;

            while game.state.cast["dad"].mending.is_none() {
                game.step(&content, None);
                assert!(game.state.tick < tick + u64::from(ticks(60.0)), "{start:?} to {to:?}");
            }

            let dad = &game.state.cast["dad"];
            let (mut was, mut closest) = (dad.at, apart(dad.at));

            for next in &dad.mending.as_ref().expect("he sets off").route {
                for part in 0..=200 {
                    let now = on(was, at(next.x - was.x, next.y - was.y), f64::from(part) / 200.0);
                    assert!(apart(now) >= closest.min(0.0) - A_CENTIMETRE, "{start:?} to {to:?}: {now:?}");
                    closest = closest.max(apart(now));
                }

                was = *next;
            }
        }
    }
}

// ---------------------------------------------------------------- The content

#[test]
fn a_mistake_in_it_is_caught_when_it_loads() {
    for wrong in ["lets_people_by = true\nwater = true", "lets_people_by = true\nseats = [\"stool\"]"] {
        let mut files = files();
        let text = files.get_mut("places/village.toml").expect("the village");
        *text = text.replacen("lets_people_by = true", wrong, 1);
        let said = Content::load(&files).expect_err(wrong).to_string();
        assert!(said.contains("Dad's stump, as wide as it is: what lets people by is no `water`"), "{said}");
    }
}
