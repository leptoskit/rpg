//! Dad's short log is in the way where it lies, and nowhere else.

mod common;

use common::{act, content, files, is, put, reload, scenario, touch, wait, wait_until};
use rpg_core::{Content, HERO, Scenario, Vec3, ticks};

/// The middles of its ends as it lies at first, and how thick it is, measured on the model.
const ENDS: [Vec3; 2] = [Vec3::new(43.063, 93.193, 0.0), Vec3::new(42.228, 93.452, 0.0)];
const RADIUS: f64 = 0.178;

/// How far rolling it takes it, straight across its length.
const ROLLS: Vec3 = Vec3::new(0.16, 0.51, 0.0);

const SIDES: [&str; 8] = ["1,0", "0.6,0.8", "0,1", "-0.6,0.8", "-1,0", "-0.6,-0.8", "0,-1", "0.6,-0.8"];

fn by(at: Vec3, far: Vec3) -> Vec3 {
    Vec3::new(at.x + far.x, at.y + far.y, 0.0)
}

/// How far somebody's middle is from the line through the middle of the log. Its
/// ends are round, and the last of them is where the model ends.
fn from_the_log(at: Vec3, rolled: bool) -> f64 {
    let [one, other] = ENDS.map(|end| if rolled { by(end, ROLLS) } else { end });
    let way = one.direction_to(other).expect("it is long");
    let long = one.distance(other) - 2.0 * RADIUS;
    let far = (at.x - one.x) * way.x + (at.y - one.y) * way.y;

    one.along(way, RADIUS + (far - RADIUS).clamp(0.0, long)).distance(at)
}

/// Everybody else is somewhere else, and so is the stool.
fn alone(content: &Content, rolled: Option<&str>) -> Scenario {
    let mut game = scenario("quest2-wall", content);
    put(&mut game, "dad", 65.0, 110.0);
    game.state.cast.get_mut("dad").expect("dad").order = None;
    game.state.things.entry("stool".to_owned()).or_default().at = Some(Vec3::new(120.0, 80.0, 0.0));
    game.state.things.entry("loose_log".to_owned()).or_default().is = rolled.map(str::to_owned);

    game
}

fn boy(game: &Scenario) -> Vec3 {
    game.state.cast[HERO].at
}

#[test]
fn it_is_where_the_model_is() {
    let content = content();
    let log = &content.places["village"].things["loose_log"];
    let solid = log.solid.as_ref().expect("it is solid");
    let [one, other] = solid.ends.map(|[x, y]| Vec3::new(x, y, 0.0));
    let middle = Vec3::new(f64::midpoint(one.x, other.x), f64::midpoint(one.y, other.y), 0.0);
    assert!(middle.distance(log.at) < 0.01, "{middle:?}");

    // It turns half round about its own length, and goes straight across it. So it is as long and
    // as thick as before, and lies the same way.
    let rolled = &log.shown(Some("rolled"))[0];
    let (turned, moved) = (rolled.turned.expect("it turns"), rolled.moved.expect("it moves"));
    let way = one.direction_to(other).expect("it is long");
    let degrees = (turned.x * turned.x + turned.y * turned.y + turned.z * turned.z).sqrt();
    assert!((degrees - 180.0).abs() < 0.1);
    assert!(((turned.x * way.x + turned.y * way.y) / degrees).abs() > 0.9999);
    assert!((moved.x * way.x + moved.y * way.y).abs() < 0.01);
    assert!(log.shown(Some("rolled_back")).is_empty(), "then it is back where it was");
}

#[test]
fn nobody_walks_through_it() {
    let content = content();
    let body = content.cast[HERO].body;

    for state in [None, Some("rolled"), Some("rolled_back")] {
        let is_rolled = state == Some("rolled");
        let middle = by(log_middle(), if is_rolled { ROLLS } else { Vec3::default() });

        for side in SIDES {
            let (x, y) = side.split_once(',').expect(side);
            let way = Vec3::new(x.parse().expect(x), y.parse().expect(y), 0.0);

            for pace in ["walk", "run"] {
                let mut game = alone(&content, state);
                // Far enough back to be clear of the rest of the shelter's things.
                let start = middle.along(way, -0.75);
                put(&mut game, HERO, start.x, start.y);
                let mut closest = from_the_log(start, is_rolled);
                act(&mut game, &content, &format!("{pace} dir:{side}"));

                for _ in 0..ticks(2.0) {
                    game.step(&content, None);
                    closest = closest.min(from_the_log(boy(&game), is_rolled));
                }

                // Its side is a row of circles, so he can be a centimetre or so into it.
                let touching = RADIUS + body;
                assert!(closest > touching - 0.015, "{state:?}, {pace} {side}: {closest} of {touching}");
            }
        }
    }
}

fn log_middle() -> Vec3 {
    Vec3::new(f64::midpoint(ENDS[0].x, ENDS[1].x), f64::midpoint(ENDS[0].y, ENDS[1].y), 0.0)
}

/// Where it lay there is a damp place, and nothing to walk into.
#[test]
fn it_leaves_nothing_behind_when_it_rolls() {
    let content = content();
    // Near its west end, away from the pole of the rack.
    let way = Vec3::new(0.2965, 0.955, 0.0);
    let there = Vec3::new(42.45, 93.383, 0.0);

    for (state, gets_there) in [(None, false), (Some("rolled"), true), (Some("rolled_back"), false)] {
        let mut game = alone(&content, state);
        let start = there.along(way, -0.7);
        put(&mut game, HERO, start.x, start.y);
        act(&mut game, &content, "walk dir:0.2965,0.955");
        let mut closest = f64::INFINITY;

        for _ in 0..ticks(1.0) {
            game.step(&content, None);
            closest = closest.min(boy(&game).distance(there));
        }

        assert_eq!(closest < 0.02, gets_there, "{state:?}: {closest}");
    }
}

/// It can come to rest on somebody's feet. They walk off it, in their own steps, and
/// never further in.
#[test]
fn whoever_it_rolls_onto_can_walk_out() {
    let content = content();
    let body = content.cast[HERO].body;
    let stride = content.cast[HERO].run / 60.0 + 1e-9;
    let way = ENDS[0].direction_to(ENDS[1]).expect("it is long");
    let across = Vec3::new(-way.y, way.x, 0.0);

    for state in [None, Some("rolled")] {
        let is_rolled = state.is_some();
        let middle = by(log_middle(), if is_rolled { ROLLS } else { Vec3::default() });

        for (along, aside) in [(0.0, 0.0), (0.0, 0.1), (0.2, -0.1), (-0.26, 0.05), (0.38, 0.2), (-0.4, -0.3)] {
            let start = middle.along(way, along).along(across, aside);
            let mut ways_out = 0;

            for side in SIDES {
                let mut game = alone(&content, state);
                put(&mut game, HERO, start.x, start.y);
                act(&mut game, &content, &format!("run dir:{side}"));
                let mut was = boy(&game);

                for _ in 0..ticks(1.0) {
                    game.step(&content, None);
                    let now = boy(&game);
                    let (before, after) = (from_the_log(was, is_rolled), from_the_log(now, is_rolled));
                    // Further off, other things are in his way.
                    let is_by_it = before <= RADIUS + body + stride;
                    assert!(!is_by_it || now.distance(was) <= stride, "{start:?} {side}: thrown out");
                    assert!(after >= before.min(RADIUS + body - 0.015) - 1e-9, "{start:?} {side}: {before} to {after}");
                    was = now;
                }

                ways_out += usize::from(from_the_log(was, is_rolled) >= RADIUS + body - 0.015);
            }

            assert!(ways_out >= 2, "{state:?} {start:?}: {ways_out} ways out");
        }
    }
}

/// He rolls it and it rolls back, as before, and a game saved in between is the same.
#[test]
fn rolling_it_is_as_it_was() {
    let content = content();
    let mut game = alone(&content, None);
    put(&mut game, HERO, 42.6, 94.4);
    touch(&mut game, &content, "roll", "loose_log");
    assert!(is(&game, &content, "is loose_log rolled"));
    let mut saved = reload(&game, &content);

    for game in [&mut game, &mut saved] {
        act(game, &content, "walk dir:0,-1");
        wait(game, &content, 2.0);
        assert!(from_the_log(boy(game), true) > RADIUS + content.cast[HERO].body - 0.015);
        act(game, &content, "stop");
        put(game, HERO, 65.0, 100.0);
        wait_until(game, &content, "is loose_log rolled_back");
    }

    assert_eq!(saved.state.hash(), game.state.hash());
}

/// The stool stands just behind it, and where it rolls to.
#[test]
fn dad_still_gets_to_the_stool() {
    let content = content();

    for state in [None, Some("rolled")] {
        let mut game = scenario("quest2-wall", &content);
        let from = game.state.cast["dad"].at;
        let log = game.state.things.entry("loose_log".to_owned()).or_default();
        log.is = state.map(str::to_owned);
        // So that it doesn't roll back in the meantime.
        log.since = 60 * 600;
        let stool = game.state.things.entry("stool".to_owned()).or_default();
        stool.is = Some("over".to_owned());
        stool.over = Some(Vec3::new(1.0, 0.0, 0.0));
        stool.at = Some(Vec3::new(43.349, 93.64, 0.32));
        wait_until(&mut game, &content, "is stool standing");
        wait(&mut game, &content, 15.0);
        assert!(game.state.cast["dad"].at.distance(from) < 0.02, "{state:?}: {:?}", game.state.cast["dad"]);
    }
}

#[test]
fn a_mistake_in_it_is_caught_when_it_loads() {
    for (right, wrong, expected) in [
        ("moved.rolled = [0.16, 0.51] }", "moved.rolled = [0.16, 0.5] }", "have to move it by as much"),
        (", moved.rolled = [0.16, 0.51] }", " }", "have to move it by as much when it is \"rolled\""),
        ("radius = 0.178", "radius = 0.9", "`solid` is for something long"),
        ("state = \"settled\"\n", "state = \"settled\"\nloose = true\n", "can't be `solid` too"),
    ] {
        let mut files = files();
        let text = files.get_mut("places/village.toml").expect("the village");
        assert!(text.contains(right), "{right}");
        *text = text.replacen(right, wrong, 1);
        let said = Content::load(&files).expect_err(wrong).to_string();
        assert!(said.contains("loose_log: ") && said.contains(expected), "{wrong}: {said}");
    }
}
