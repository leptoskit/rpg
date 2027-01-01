//! Somebody walks over to what he left lying there, puts it right, and goes back.

mod common;

use common::{act, content, files, is, put, reload, scenario, tap, wait};
use rpg_core::{Content, Event, HERO, Heading, Leg, Pace, Pose, Scenario, Vec3, ticks};

/// Where the rules let somebody take hold of a thing from, in metres.
const IN_REACH: f64 = 0.9;

/// What he can do in a tick at a walk, in metres, and a little for rounding.
const A_STRIDE: f64 = 1.2 / 60.0 + 1e-9;

/// The boy is at home, and Dad carves by the net, three and a half metres from the stool.
fn at_work(content: &Content) -> Scenario {
    scenario("quest2-wall", content)
}

fn dad(game: &Scenario) -> &rpg_core::Character {
    &game.state.cast["dad"]
}

/// It lies here, and has done since just now.
fn lies(game: &mut Scenario, at: Vec3) {
    let tick = game.state.tick;
    let stool = game.state.things.entry("stool".to_owned()).or_default();

    stool.is = Some("over".to_owned());
    stool.over = Some(Vec3::new(1.0, 0.0, 0.0));
    stool.at = Some(at);
    stool.since = tick;
}

fn left_askew(game: &mut Scenario, at: Vec3) {
    let tick = game.state.tick;
    let basket = game.state.things.entry("basket_path".to_owned()).or_default();

    basket.is = Some("askew".to_owned());
    basket.at = Some(at);
    basket.since = tick;
}

fn home_of(content: &Content, thing: &str) -> Vec3 {
    content.places["village"].things[thing].at
}

fn now_at(game: &Scenario, thing: &str) -> Vec3 {
    game.state.things[thing].at.expect("it has been moved")
}

/// A tick, and what came of it.
fn tick(game: &mut Scenario, content: &Content) -> Vec<Event> {
    let before = game.history.events.len();
    game.step(content, None);

    game.history.events[before..].iter().map(|happened| happened.event.clone()).collect()
}

/// Until he sets off. Returns whether he did, within this many seconds.
fn sets_off(game: &mut Scenario, content: &Content, seconds: f64) -> bool {
    (0..ticks(seconds)).any(|_| {
        game.step(content, None);
        dad(game).mending.is_some()
    })
}

/// Until he is done with it, for two minutes at most.
fn until_he_is_back(game: &mut Scenario, content: &Content) -> Vec<Event> {
    let mut events = Vec::new();

    for _ in 0..ticks(120.0) {
        if dad(game).mending.as_ref().is_none_or(|mending| mending.leg == Leg::Rests) {
            return events;
        }

        events.extend(tick(game, content));
    }

    panic!("he never comes back: {:?}", dad(game));
}

fn is_about(event: &Event, id: &str) -> bool {
    match event {
        Event::StoodUp { thing, .. } | Event::Slid { thing, .. } | Event::WentOver { thing, .. } => thing == id,
        Event::Became { on, .. } => on == id,
        _ => false,
    }
}

// ---------------------------------------------------------------- He goes there

#[test]
fn he_walks_all_the_way_before_anything_moves() {
    let content = content();
    let stool = home_of(&content, "stool");
    let mut game = at_work(&content);
    // On the path to the Landing, as far off as he cares about it.
    put(&mut game, "dad", stool.x + 9.0, stool.y + 7.0);
    lies(&mut game, stool);

    assert!(!sets_off(&mut game, &content, 44.9), "he has better things to do for a while");
    assert!(sets_off(&mut game, &content, 0.2));

    let (from, order) = (dad(&game).at, dad(&game).order.clone());
    assert!(from.distance(stool) > 11.0);
    let mut was = from;
    let mut set_off = 0;

    let stood_up = loop {
        let events = tick(&mut game, &content);
        let now = dad(&game).at;
        assert!(now.distance(was) <= A_STRIDE, "he went {} m in a tick", now.distance(was));
        was = now;
        set_off += 1;

        if let Some(event) = events.into_iter().find(|event| is_about(event, "stool")) {
            break event;
        }

        assert!(is(&game, &content, "is stool over") && now_at(&game, "stool") == stool);
        assert!(set_off < ticks(20.0), "he never gets there: {was:?}");
    };

    assert!(matches!(stood_up, Event::Became { .. }), "{stood_up:?}");
    assert!(was.distance(stool) <= IN_REACH, "he did it from {} m", was.distance(stool));
    assert!(f64::from(set_off) / 60.0 > 8.0, "it is eleven metres, and he took {set_off} ticks");
    assert!(is(&game, &content, "is stool standing"));
    let by_dad = Event::StoodUp { thing: "stool".to_owned(), at: stool, by: Some("dad".to_owned()) };
    assert!(game.history.events.iter().any(|happened| happened.event == by_dad));

    // What he was told to do stands all the while, for whoever draws him.
    assert_eq!(dad(&game).order, order);
    until_he_is_back(&mut game, &content);
    assert!(dad(&game).at.distance(from) < 0.02);
}

#[test]
fn he_goes_back_to_what_he_was_doing() {
    let content = content();
    let mut game = at_work(&content);
    let before = dad(&game).clone();
    lies(&mut game, home_of(&content, "stool"));
    assert!(sets_off(&mut game, &content, 46.0));

    let said = game.state.view_person(&content, "dad").expect("dad").doing;
    assert_eq!(said, "going over to put the stool by Dad's shelter right");
    until_he_is_back(&mut game, &content);

    assert!(is(&game, &content, "is stool standing"));
    let after = dad(&game);
    assert!(after.at.distance(before.at) < 0.02, "{:?}", after.at);
    assert_eq!((&after.order, &after.look, &after.mending), (&before.order, &before.look, &None));
    assert_eq!(after.order.as_ref().and_then(|order| order.pose), Some(Pose::Carve));

    // And stays there.
    wait(&mut game, &content, 60.0);
    assert!(dad(&game).mending.is_none() && dad(&game).going.is_none());
}

#[test]
fn a_basket_comes_home_under_his_hands() {
    let content = content();
    let home = home_of(&content, "basket_path");

    for (east, north, at_least) in [(-0.5, 0.0, 1), (0.2, -1.6, 2), (1.1, 0.0, 2), (4.0, 3.0, 5)] {
        let mut game = at_work(&content);
        left_askew(&mut game, Vec3::new(home.x + east, home.y + north, home.z));
        assert!(sets_off(&mut game, &content, 46.0));
        let mut pulls = 0;

        while is(&game, &content, "is basket_path askew") {
            let was = now_at(&game, "basket_path");
            let events = tick(&mut game, &content);
            let now = now_at(&game, "basket_path");
            assert!(game.state.tick < u64::from(ticks(180.0)), "{now:?} {:?}", dad(&game));
            let slid = events.iter().find(|event| is_about(event, "basket_path"));

            if now == was {
                assert_eq!(slid, None);
                continue;
            }

            // There is no jump, only a pull and a little to the side to keep the way free.
            pulls += 1;
            assert!(dad(&game).at.distance(was) <= IN_REACH, "from {} m", dad(&game).at.distance(was));
            assert!(now.distance(was) <= 1.25, "{} m in one go", now.distance(was));
            assert_eq!(
                slid,
                Some(&Event::Slid { thing: "basket_path".to_owned(), from: was, at: now, by: Some("dad".to_owned()) })
            );
        }

        // It is never put down on his own feet, and he may be standing there.
        assert!(now_at(&game, "basket_path").distance(home) < 0.45, "{:?}", now_at(&game, "basket_path"));
        assert!(pulls >= at_least, "{pulls}");
        until_he_is_back(&mut game, &content);
    }
}

/// Places all about where he works, two metres apart, and as far off as he cares about.
fn all_about(content: &Content, from: Vec3) -> Vec<Vec3> {
    let is_in_a_wall = |at: &Vec3| content.places["village"].obstacles.iter().any(|wall| wall.shape.contains(*at));

    (-5..=5)
        .flat_map(|east| (-5..=5).map(move |north| (2.0 * f64::from(east), 2.0 * f64::from(north))))
        .map(|(east, north)| Vec3::new(from.x + east, from.y + north, 0.32))
        .filter(|at| from.distance(*at) < 11.5 && !is_in_a_wall(at))
        .collect()
}

/// Does this for each of them, several at a time. They have nothing to do with each other.
fn for_each_place(places: &[Vec3], does: impl Fn(Vec3) + Sync) {
    std::thread::scope(|threads| {
        for some in places.chunks(places.len().div_ceil(4)) {
            let does = &does;
            let _ = threads.spawn(move || some.iter().for_each(|at| does(*at)));
        }
    });
}

/// Wherever it lies, he gets there and back, round whatever is in between.
#[test]
fn he_is_never_lost_on_the_way() {
    let content = content();
    let from = dad(&at_work(&content)).at;
    let places = all_about(&content, from);
    let left = std::sync::Mutex::new(Vec::new());
    assert!(places.len() > 60, "{}", places.len());

    for_each_place(&places, |at| {
        let mut game = at_work(&content);
        lies(&mut game, at);
        assert!(sets_off(&mut game, &content, 46.0), "{at:?}");
        until_he_is_back(&mut game, &content);
        assert!(dad(&game).at.distance(from) < 0.02, "{at:?}: he is at {:?}", dad(&game).at);

        if !is(&game, &content, "is stool standing") {
            left.lock().expect("nobody has failed").push(at);
        }
    });

    let left = left.into_inner().expect("nobody has failed");
    assert!(left.is_empty(), "of {} he left {left:?}", places.len());
}

/// The story sends him somewhere while he is furthest off, and he gets there.
#[test]
fn the_story_can_send_him_on_from_anywhere() {
    let content = content();
    let places = all_about(&content, dad(&at_work(&content)).at);

    for (route, pace) in
        [(&["end_of_the_rack", "dad_seat"][..], Pace::Walk), (&["path_home", "past_the_rack"][..], Pace::Run)]
    {
        for_each_place(&places, |at| {
            let mut game = at_work(&content);
            lies(&mut game, at);
            assert!(sets_off(&mut game, &content, 46.0), "{at:?}");

            while dad(&game).mending.as_ref().is_some_and(|mending| mending.leg == Leg::There) {
                game.step(&content, None);
            }

            let order = game.state.cast.get_mut("dad").expect("dad").order.as_mut().expect("he carves");
            order.route = route.iter().map(|spot| (*spot).to_owned()).collect();
            order.pace = pace;
            order.carries = Some("parcel".to_owned());
            let goal = format!("near dad {} 0.5", route[1]);
            let set_off = game.state.tick;

            while !is(&game, &content, &goal) {
                game.step(&content, None);
                assert!(game.state.tick - set_off < u64::from(ticks(60.0)), "{at:?}, {route:?}: {:?}", dad(&game));
            }

            wait(&mut game, &content, 1.0);
            assert_eq!((&dad(&game).going, &dad(&game).mending), (&None, &None), "{at:?}");
        });
    }
}

// ---------------------------------------------------------------- Or he doesn't

/// Four walls with no door in them, about the stool.
fn walled_in(content_files: &mut std::collections::BTreeMap<String, String>, at: Vec3, far: f64) {
    let (west, east) = (at.x - far, at.x + far);
    let (south, north) = (at.y - far, at.y + far);
    let walls = [
        [west, south, east, south + 0.1],
        [west, north - 0.1, east, north],
        [west, south, west + 0.1, north],
        [east - 0.1, south, east, north],
    ];
    let village = content_files.get_mut("places/village.toml").expect("the village");

    for [west, south, east, north] in walls {
        village.push_str(&format!(
            "\n[[obstacle]]\nname = \"a new wall\"\noutline = [[{west}, {south}], [{east}, {south}], [{east}, {north}], [{west}, {north}]]\n"
        ));
    }
}

#[test]
fn what_he_cannot_reach_stays_as_it_is() {
    let at = Vec3::new(46.0, 97.0, 0.32);

    // In the wide one he can't get near. Through the wall of the narrow one he would be near enough.
    for far in [1.6, 0.5] {
        let mut files = files();
        walled_in(&mut files, at, far);
        let content = Content::load(&files).unwrap_or_else(|problems| panic!("{problems}"));

        // He sees that there is no way, and stays at work.
        let mut game = at_work(&content);
        let from = dad(&game).at;
        lies(&mut game, at);

        for _ in 0..ticks(120.0) {
            let events = tick(&mut game, &content);
            assert!(!events.iter().any(|event| is_about(event, "stool")), "{events:?}");
            assert_eq!(dad(&game).at, from);
        }

        assert!(is(&game, &content, "is stool over") && now_at(&game, "stool") == at);

        // It gets in there while he is on his way, and he finds out.
        let mut game = at_work(&content);
        lies(&mut game, Vec3::new(at.x - far - 1.0, at.y, 0.32));
        assert!(sets_off(&mut game, &content, 46.0));
        wait(&mut game, &content, 1.0);
        assert!(dad(&game).at.distance(from) > 0.5, "he is on his way");
        game.state.things.get_mut("stool").expect("the stool").at = Some(at);
        let events = until_he_is_back(&mut game, &content);
        assert!(!events.iter().any(|event| is_about(event, "stool")), "{events:?}");
        assert!(is(&game, &content, "is stool over") && now_at(&game, "stool") == at);
        assert!(dad(&game).at.distance(from) < 0.02, "he goes back to work");
    }
}

#[test]
fn he_turns_back_when_the_boy_has_done_it() {
    let content = content();
    let stool = home_of(&content, "stool");
    let mut game = at_work(&content);
    let from = dad(&game).at;
    lies(&mut game, stool);
    assert!(sets_off(&mut game, &content, 46.0));
    wait(&mut game, &content, 1.0);
    assert!(dad(&game).at.distance(from) > 0.5, "he is on his way");

    put(&mut game, HERO, stool.x + 0.6, stool.y);
    act(&mut game, &content, "look at stool");
    tap(&mut game, &content, "use set_up");
    assert!(is(&game, &content, "is stool standing"));
    until_he_is_back(&mut game, &content);

    let hands: Vec<Option<String>> = game
        .history
        .events
        .iter()
        .filter_map(|happened| match &happened.event {
            Event::StoodUp { by, .. } => Some(by.clone()),
            _ => None,
        })
        .collect();
    assert_eq!(hands, [Some(HERO.to_owned())]);
    assert!(dad(&game).at.distance(from) < 0.02);
    assert_eq!(dad(&game).mending, None);
}

#[test]
fn he_leaves_it_to_the_boy_when_he_comes_near() {
    let content = content();
    let stool = home_of(&content, "stool");
    let mut game = at_work(&content);
    let (from, home) = (dad(&game).at, game.state.cast[HERO].at);
    lies(&mut game, stool);
    assert!(sets_off(&mut game, &content, 46.0));
    wait(&mut game, &content, 1.0);
    // Nothing is said from up here, so nothing else can stop him.
    put(&mut game, HERO, stool.x + 5.0, stool.y + 5.0);
    until_he_is_back(&mut game, &content);
    assert!(is(&game, &content, "is stool over"));
    assert!(dad(&game).at.distance(from) < 0.02);

    wait(&mut game, &content, 60.0);
    assert!(is(&game, &content, "is stool over"), "the boy is still there");
    put(&mut game, HERO, home.x, home.y);
    assert!(sets_off(&mut game, &content, 31.0));
    until_he_is_back(&mut game, &content);
    assert!(is(&game, &content, "is stool standing"));
}

#[test]
fn he_does_not_leave_what_keeps_him() {
    type Keeps = fn(&mut Scenario);

    let content = content();
    let kept: [(&str, Keeps); 4] = [
        ("a meal", |game| {
            game.state.cast.get_mut("dad").expect("dad").order.as_mut().expect("he carves").pose = Some(Pose::Eat);
        }),
        ("a parcel", |game| {
            game.state.cast.get_mut("dad").expect("dad").order.as_mut().expect("he carves").carries =
                Some("parcel".to_owned());
        }),
        ("a mango", |game| {
            game.state.things.entry("bush_mango_ripe".to_owned()).or_default().held_by = Some("dad".to_owned());
        }),
        ("the log", |game| put(game, "dad", 34.01, 84.42)),
    ];

    for (what, keeps) in kept {
        let mut game = at_work(&content);
        keeps(&mut game);
        let at = Vec3::new(38.0, 88.3, 0.32);
        lies(&mut game, at);
        assert!(!sets_off(&mut game, &content, 120.0), "he left {what}");
        assert!(is(&game, &content, "is stool over"), "{what}");
    }

    // And in the middle of it, he turns round.
    let mut game = at_work(&content);
    let from = dad(&game).at;
    lies(&mut game, home_of(&content, "stool"));
    assert!(sets_off(&mut game, &content, 46.0));
    wait(&mut game, &content, 1.0);
    let order = game.state.cast.get_mut("dad").expect("dad").order.as_mut();
    order.expect("he carves").carries = Some("parcel".to_owned());
    until_he_is_back(&mut game, &content);
    assert!(is(&game, &content, "is stool over"));
    assert!(dad(&game).at.distance(from) < 0.02);
}

/// A scene may need him where he was, so he is back before it gets to that.
#[test]
fn a_scene_comes_first() {
    let content = content_with("beats = [{ wait = \"q2_a_test_wait\", seconds = 60 }]");
    let mut game = at_work(&content);
    let from = dad(&game).at;
    lies(&mut game, home_of(&content, "stool"));
    assert!(sets_off(&mut game, &content, 46.0));
    let events = until_he_is_back(&mut game, &content);
    assert!(events.iter().any(|event| matches!(event, Event::SceneStarted { .. })), "{events:?}");
    assert!(game.state.scene.is_some() && is(&game, &content, "is stool over"));
    assert!(dad(&game).at.distance(from) < 0.02);

    // And for as long as it goes on, he stays there.
    wait(&mut game, &content, 40.0);
    assert!(game.state.scene.is_some() && dad(&game).at.distance(from) < 0.02);
}

/// With a scene that begins as soon as he is nearly at the stool.
fn content_with(beats: &str) -> Content {
    let mut files = files();
    let scene = format!("\n[[scene]]\nid = \"q2_a_test\"\nwhen = [\"near dad stool 2\"]\n{beats}\n");
    files.get_mut("quests/q2_the_goat_on_the_roof.toml").expect("the quest").push_str(&scene);

    Content::load(&files).unwrap_or_else(|problems| panic!("{problems}"))
}

/// The story has something for him to do, and it can't wait.
#[test]
fn an_order_comes_first() {
    let told = |order: &str| {
        content_with(&format!(
            "beats = [{{ order = \"dad\", {order}, doing = \"as he is told\", why = \"It is a test.\" }}]"
        ))
    };

    // To go somewhere: he goes there from where he is.
    let content = told("route = [\"path_home\"], look = \"home\"");
    let mut game = at_work(&content);
    lies(&mut game, home_of(&content, "stool"));
    assert!(sets_off(&mut game, &content, 46.0));
    let mut events = Vec::new();

    while !is(&game, &content, "near dad path_home 0.5") {
        events.extend(tick(&mut game, &content));
        assert!(game.state.tick < u64::from(ticks(90.0)), "{:?}", dad(&game));
    }

    assert!(events.iter().any(|event| matches!(event, Event::Ordered { who, .. } if who == "dad")));
    assert!(!events.iter().any(|event| is_about(event, "stool")), "{events:?}");
    wait(&mut game, &content, 0.5);
    assert_eq!(dad(&game).look, Some(Heading::Toward("home".to_owned())));

    // To look at something: whoever wrote that thinks he is at his place.
    let content = told("look = \"path_home\", carries = \"parcel\"");
    let mut game = at_work(&content);
    let from = dad(&game).at;
    lies(&mut game, home_of(&content, "stool"));
    assert!(sets_off(&mut game, &content, 46.0));
    let events = until_he_is_back(&mut game, &content);
    assert!(events.iter().any(|event| matches!(event, Event::Ordered { who, .. } if who == "dad")));
    assert!(!events.iter().any(|event| is_about(event, "stool")), "{events:?}");
    assert!(dad(&game).at.distance(from) < 0.02);
    assert_eq!(dad(&game).look, Some(Heading::Toward("path_home".to_owned())));
}

// ---------------------------------------------------------------- Saves

#[test]
fn a_game_saved_on_the_way_ends_the_same() {
    let content = content();
    let mut game = at_work(&content);
    let home = home_of(&content, "basket_path");
    lies(&mut game, home_of(&content, "stool"));
    left_askew(&mut game, Vec3::new(home.x + 0.2, home.y - 1.6, home.z));
    assert!(sets_off(&mut game, &content, 46.0));
    let mut saved = Vec::new();
    let mut legs = std::collections::BTreeSet::new();

    // All of it, for both of them.
    while !is(&game, &content, "is stool standing")
        || !is(&game, &content, "is basket_path standing")
        || dad(&game).mending.is_some()
    {
        if let Some(mending) = &dad(&game).mending {
            legs.insert(format!("{} {:?}", mending.on, mending.leg));
        }

        if game.state.tick.is_multiple_of(7) {
            saved.push(reload(&game, &content));
        }

        game.step(&content, None);
        assert!(game.state.tick < u64::from(ticks(180.0)), "{:?}", dad(&game));
    }

    assert_eq!(legs.len(), 4, "{legs:?}");
    assert!(saved.len() > 50, "{}", saved.len());

    for mut other in saved {
        let saved_on = other.state.tick;

        while other.state.tick < game.state.tick {
            other.step(&content, None);
        }

        assert_eq!(other.state.hash(), game.state.hash(), "saved on tick {saved_on}");
    }
}
