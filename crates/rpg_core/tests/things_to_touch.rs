//! Everything the boy can do that nobody asked him to: what it leaves behind,
//! who notices, and what Uyai makes of it.

mod common;

use common::{
    act, content, finish, has_done, is, lines, on_the_way, player, put, reload, scenario, touch, wait, wait_until,
};
use rpg_core::autoplay::{Player, Style};
use rpg_core::{Content, Event, HERO, Scenario, TimeOfDay, Vec3, ticks};

// ---------------------------------------------------------------- The general pieces

#[test]
fn a_stone_can_be_carried_off_and_put_down_somewhere_else() {
    let content = content();
    let mut game = scenario("quest1-spring", &content);
    put(&mut game, HERO, 126.6, 147.6);

    let events = touch(&mut game, &content, "carry", "path_stone");
    assert!(events.contains(&Event::Gained { item: "path_stone".to_owned() }));
    assert_eq!(game.state.in_hand(HERO), Some("path_stone"));
    assert!(is(&game, &content, "has hero path_stone"));
    assert_eq!(game.state.view_person(&content, HERO).expect("the boy").carrying, ["path_stone"]);

    act(&mut game, &content, "walk east");
    wait(&mut game, &content, 5.0);
    assert!(is(&game, &content, "near hero path_stone 0.1"), "it goes where he goes");
    game = reload(&game, &content);

    // It won't be on top of him, or under his feet.
    act(&mut game, &content, "put down");
    let (stone, boy) = (game.state.locate(&content, "path_stone").expect("a stone"), game.state.hero().at);
    assert_eq!(game.state.in_hand(HERO), None);
    assert!((0.4..=0.8).contains(&stone.distance(boy)), "{stone:?} {boy:?}");
    assert!(stone.x > 132.0);

    let empty = act(&mut game, &content, "put down");
    assert!(format!("{empty:?}").contains("he has not picked anything up"), "{empty:?}");
}

#[test]
fn a_stone_in_his_hand_is_nothing_to_do_by_itself() {
    let content = content();
    let mut game = scenario("quest1-spring", &content);
    put(&mut game, HERO, 126.6, 147.6);
    assert!(game.state.has_something_to_do(&content), "there is a stone at his feet");

    touch(&mut game, &content, "carry", "path_stone");
    put(&mut game, HERO, 60.0, 40.0);
    assert_eq!(game.state.prompts(&content), []);
    assert!(!game.state.has_something_to_do(&content), "he already has the stone");

    act(&mut game, &content, "put down");
    assert!(game.state.has_something_to_do(&content), "now he can pick it up again");
}

#[test]
fn there_is_never_more_than_one_thing_in_his_hand() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);
    put(&mut game, HERO, 38.0, 93.4);

    touch(&mut game, &content, "carry", "beach_stone");
    touch(&mut game, &content, "carry", "better_stone");
    assert_eq!(game.state.in_hand(HERO), Some("better_stone"));
    assert!(is(&game, &content, "near hero beach_stone 0.8"), "the first is at his feet");

    // A leaf takes both hands.
    let mut game = scenario("quest1-spring", &content);
    put(&mut game, HERO, 126.6, 147.6);
    touch(&mut game, &content, "carry", "path_stone");
    common::play_until(&mut game, &content, &player(Style::Careful, &[]), "has hero shy_leaf");
    assert_eq!(game.state.in_hand(HERO), None);
    assert!(is(&game, &content, "near hero path_stone 1"), "it is at his feet, by the leaves");
}

/// The words by the button, with the thing in his hand last.
fn offered(game: &Scenario, content: &Content) -> Vec<(String, String)> {
    game.state.prompts(content).into_iter().map(|prompt| (prompt.verb, prompt.target)).collect()
}

#[test]
fn what_is_in_his_hand_can_be_eaten_or_given_away() {
    let content = content();
    let eat = ("eat".to_owned(), "bush_mango_ripe".to_owned());
    let mut game = scenario("quest2-parcel", &content);
    put(&mut game, HERO, 39.6, 95.2);
    put(&mut game, "uyai", 39.0, 95.9);
    act(&mut game, &content, "look at bush_mango_ripe");
    assert!(!offered(&game, &content).contains(&eat), "it is on the ground");

    touch(&mut game, &content, "carry", "bush_mango_ripe");
    assert_eq!(game.state.in_hand(HERO), Some("bush_mango_ripe"));
    let now = offered(&game, &content);
    assert!(now.contains(&eat), "{now:?}");
    assert!(!now.iter().any(|(verb, on)| verb == "carry" && *on == eat.1), "he has it already");

    // Whatever he looks at comes first.
    put(&mut game, HERO, 38.6, 94.6);
    act(&mut game, &content, "look at beach_stone");
    let now = offered(&game, &content);
    assert_eq!(now.first().map(|(_, on)| on.as_str()), Some("beach_stone"), "{now:?}");
    assert!(now.iter().skip(1).any(|one| *one == eat), "{now:?}");

    act(&mut game, &content, "use eat");
    assert_eq!(game.state.in_hand(HERO), None);
    assert!(is(&game, &content, "is bush_mango_ripe eaten"));
    let stone = game.state.locate(&content, "bush_mango_ripe").expect("a stone");
    assert!(stone.distance(Vec3::new(38.6, 94.6, 0.0)) < 0.01, "it is where he stood: {stone:?}");
    let shown = game.state.view(&content).things.into_iter().find(|thing| thing.id == "bush_mango_ripe");
    assert!(shown.expect("a stone").shows.iter().any(|shown| shown.hidden));
    assert!(!offered(&game, &content).iter().any(|(_, on)| *on == eat.1), "nobody picks up a stone with hair on it");
    wait(&mut game, &content, 12.0);
    assert_eq!(lines(&game), ["Q2-451", "Q2-452", "Q2-453"]);

    // The other one is for her.
    let give = ("give".to_owned(), "bush_mango_bruised".to_owned());
    put(&mut game, HERO, 39.2, 93.9);
    touch(&mut game, &content, "carry", "bush_mango_bruised");
    put(&mut game, "uyai", 37.0, 93.9);
    assert!(!offered(&game, &content).contains(&give));
    put(&mut game, "uyai", 38.2, 93.9);
    assert!(offered(&game, &content).contains(&give));
    act(&mut game, &content, "use give");
    assert_eq!(game.state.in_hand(HERO), None);
    assert_eq!(game.state.in_hand("uyai"), Some("bush_mango_bruised"));
    assert!(!offered(&game, &content).iter().any(|(_, on)| *on == give.1), "he can't have it back");
    wait(&mut game, &content, 9.0);
    assert!(is(&reload(&game, &content), &content, "is bush_mango_bruised eaten"));
    assert_eq!(game.state.in_hand("uyai"), None);
    assert_eq!(lines(&game)[3..], ["Q2-465", "Q2-466"]);
    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
}

#[test]
fn a_green_mango_stays_in_his_hand() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);
    put(&mut game, HERO, 38.8, 95.2);
    touch(&mut game, &content, "carry", "bush_mango_green");
    act(&mut game, &content, "use eat");
    assert!(is(&reload(&game, &content), &content, "has hero bush_mango_green"));
    assert!(is(&game, &content, "is bush_mango_green bitten"));
    assert!(!offered(&game, &content).iter().any(|(verb, _)| verb == "eat"), "once is enough");
    wait(&mut game, &content, 4.0);
    assert_eq!(lines(&game), ["Q2-454"]);

    // Dad has a question about it.
    let mut kept = game.clone();
    put(&mut kept, HERO, 40.2, 93.2);
    wait(&mut kept, &content, 1.0);
    act(&mut kept, &content, "use give_dad_the_bitten_mango");
    assert_eq!(kept.state.in_hand("dad"), Some("bush_mango_green"));
    wait(&mut kept, &content, 12.0);
    assert_eq!(lines(&kept)[1..], ["Q2-467", "Q2-468", "Q2-469"]);

    // The goat has no such trouble.
    put(&mut game, "goat", 39.3, 96.0);
    act(&mut game, &content, "use give");
    assert_eq!(game.state.in_hand(HERO), None);
    wait(&mut game, &content, 4.0);
    assert!(is(&game, &content, "is bush_mango_green eaten"));
}

/// He carries it about, and lays it beside him when he sits down.
#[test]
fn dad_keeps_the_mango_he_is_given() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);
    put(&mut game, HERO, 39.6, 95.2);
    touch(&mut game, &content, "carry", "bush_mango_ripe");
    put(&mut game, HERO, 40.2, 93.2);
    put(&mut game, "uyai", 40.6, 94.2);
    wait(&mut game, &content, 1.0);
    let now = offered(&game, &content);
    assert!(now.iter().filter(|(verb, _)| verb == "give").count() > 1, "she would have it too: {now:?}");
    act(&mut game, &content, "use give_dad_a_mango");
    assert_eq!(game.state.in_hand(HERO), None);
    game = reload(&game, &content);
    assert_eq!(game.state.in_hand("dad"), Some("bush_mango_ripe"));
    wait(&mut game, &content, 12.0);
    assert_eq!(lines(&game), ["Q2-467", "Q2-468", "Q2-469"]);

    common::play_until(&mut game, &content, &player(Style::Careful, &[]), "near dad dad_seat 0.3");
    wait(&mut game, &content, 0.1);
    assert!(is(&game, &content, "is bush_mango_ripe put_by"));
    assert_eq!(game.state.in_hand("dad"), None);
    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
}

#[test]
fn the_world_counts() {
    let content = content();
    let mut game = scenario("quest1-spring", &content);

    for times in 1..=3 {
        assert!(!is(&game, &content, &format!("did hero kick_a_pod {times}")));

        let pod = game.state.locate(&content, "bend_pod").expect("a pod");
        put(&mut game, HERO, pod.x - 0.5, pod.y - 0.5);
        touch(&mut game, &content, "kick", "bend_pod");

        assert!(is(&game, &content, &format!("did hero kick_a_pod {times}")));
        assert!(is(&reload(&game, &content), &content, &format!("did hero kick_a_pod {times}")));
        assert!(is(&game, &content, "is bend_pod split"));
        assert!(!is(&game, &content, "near hero bend_pod 4"), "it has rolled off");
    }
}

#[test]
fn a_pod_kicked_at_a_wall_or_a_pool_stops_there() {
    let content = content();
    let mut game = scenario("quest1-start", &content);

    // The first is kicked east at the Shed, and the second north-east at the pool.
    for (pod, at, from) in [("shed_pod", (93.0, 124.8), (92.4, 124.8)), ("bend_pod", (149.0, 155.0), (148.6, 154.6))] {
        game.state.things.entry(pod.to_owned()).or_default().at = Some(Vec3::new(at.0, at.1, 0.0));
        let distance = game.state.locate(&content, pod).expect(pod);
        assert_eq!((distance.x, distance.y), at);

        game.state.scene = None;
        game.state.scenes_done.insert("q1_the_step".to_owned());
        put(&mut game, HERO, from.0, from.1);
        touch(&mut game, &content, "kick", pod);

        let stopped = game.state.locate(&content, pod).expect(pod);
        let inside = content.places["village"].obstacles.iter().find(|obstacle| obstacle.shape.contains(stopped));
        assert_eq!(inside.map(|obstacle| &obstacle.name), None, "{pod} at {stopped:?}");
    }
}

#[test]
fn time_works_on_what_he_leaves_behind() {
    let content = content();
    let mut game = scenario("quest1-spring", &content);
    put(&mut game, HERO, 144.6, 151.6);
    touch(&mut game, &content, "splash", "stepping_stones");
    assert!(is(&game, &content, "is stepping_stones wet"));

    wait(&mut game, &content, 59.0);
    game = reload(&game, &content);
    assert!(is(&game, &content, "is stepping_stones wet"));
    wait(&mut game, &content, 1.1);
    assert!(is(&game, &content, "is stepping_stones dry"));
    assert!(game.history.events.iter().any(|happened| {
        matches!(&happened.event, Event::Became { on, is, at } if on == "stepping_stones" && is == "dry" && at.x > 144.0)
    }));
}

/// The rope is off either way. What takes a canoe is the tide.
#[test]
fn a_canoe_only_leaves_on_a_falling_tide() {
    let content = content();

    for (light, tide, leaves) in [(TimeOfDay::HotNoon, "high", false), (TimeOfDay::GoldenHour, "falling", true)] {
        let mut game = on_the_way(&content, 26.6, 84.4);
        game.state.time_of_day = light;
        assert!(is(&game, &content, &format!("tide {tide}")));

        touch(&mut game, &content, "untie", "efiongs_rope");
        assert!(is(&game, &content, "is efiongs_canoe untied"));
        wait(&mut game, &content, 4.0);
        assert_eq!(is(&game, &content, "is efiongs_canoe adrift"), leaves, "at {tide} tide");
        assert_eq!(game.state.locate(&content, "efiongs_canoe").expect("a canoe").x < 24.0, leaves);
    }
}

#[test]
fn he_stands_on_what_he_climbs_until_he_goes() {
    let content = content();
    let mut game = on_the_way(&content, 54.2, 106.0);
    let ground = game.state.hero().at;

    touch(&mut game, &content, "climb", "hollow_root");
    assert_eq!(game.state.hero().at, Vec3::new(53.4, 106.0, 1.1));
    assert!(is(&game, &content, "is hollow_root scraped"));
    wait(&mut game, &content, 2.0);
    game = reload(&game, &content);
    assert!(game.state.hero().at.z > 1.0, "he stays up there");

    let events = act(&mut game, &content, "walk east");
    assert!(events.contains(&Event::JumpedDown { who: HERO.to_owned(), from: "hollow_root".to_owned() }), "{events:?}");
    assert_eq!(game.state.hero().at.z, ground.z);
    wait(&mut game, &content, 1.0);
    assert!(is(&game, &content, "not near hero hollow_root 1"));

    // It lasts, because moss is slow.
    wait(&mut game, &content, 120.0);
    assert!(is(&game, &content, "is hollow_root scraped"));
}

// ---------------------------------------------------------------- Who notices

#[test]
fn etebom_loses_count() {
    let content = content();
    let mut game = scenario("quest1-start", &content);

    // He can drum while they talk, when he can do nothing else.
    wait(&mut game, &content, 1.0);
    assert!(game.state.is_held(&content));
    touch(&mut game, &content, "drum", "hollow_step");
    assert!(is(&game, &content, "is hollow_step printed"));

    common::play_until(&mut game, &content, &player(Style::Careful, &[]), "quest q1 fetch");
    wait(&mut game, &content, 5.0);
    assert_eq!(lines(&game).last(), Some(&"Q1-185"));
    let etebom = game.state.view_person(&content, "etebom").expect("Etebom");
    assert_eq!(etebom.doing, "counting his seeds again, from the beginning");
}

#[test]
fn the_clay_is_swept_again_and_mentioned_all_the_same() {
    let content = content();
    let mut game = scenario("quest1-carrying", &content);
    put(&mut game, HERO, 112.0, 136.4);
    touch(&mut game, &content, "scuff", "nkoyo_clay");

    // Not while he is looking.
    wait(&mut game, &content, 30.0);
    assert!(is(&game, &content, "is nkoyo_clay scuffed"));
    common::play_until(&mut game, &content, &player(Style::Careful, &[]), "at Q1-400");
    assert!(is(&game, &content, "is nkoyo_clay swept_again"));
    assert!(lines(&game).contains(&"Q1-330"));

    // Mum can read.
    let mut game = scenario("quest2-wall", &content);
    put(&mut game, HERO, 64.6, 112.0);
    touch(&mut game, &content, "scuff", "home_clay");
    common::play_until(&mut game, &content, &player(Style::Careful, &[]), "quest q2 carry");
    assert!(lines(&game).contains(&"Q2-286"));
}

#[test]
fn a_pod_kicked_twice_is_mentioned() {
    let content = content();
    let mut game = scenario("quest1-spring", &content);
    let from = |pod: Vec3| (pod.x - 0.6, pod.y);

    for times in 1..=2 {
        let (x, y) = from(game.state.locate(&content, "bend_pod").expect("a pod"));
        put(&mut game, HERO, x, y);
        assert_eq!(lines(&game).len(), 0, "after {}", times - 1);
        touch(&mut game, &content, "kick", "bend_pod");
    }

    put(&mut game, HERO, 91.9, 124.0);
    wait(&mut game, &content, 1.0);
    assert_eq!(lines(&game), ["Q1-187"]);
}

#[test]
fn a_hen_goes_up_on_the_roof_and_mum_sees_it() {
    let content = content();

    for (style, line) in [(Style::Careful, true), (Style::Hasty, true)] {
        let mut game = on_the_way(&content, 59.0, 109.2);
        touch(&mut game, &content, "shoo", "grey_hen");
        assert!(is(&game, &content, "is grey_hen flapping"));
        wait(&mut game, &content, 3.0);
        assert!(is(&game, &content, "is grey_hen on_the_roof"));
        assert!(is(&game, &content, "flag hen_on_the_roof"));
        assert!(game.state.locate(&content, "grey_hen").expect("a hen").z > 5.0);

        assert!(finish(&mut game, &content, &player(style, &[])));
        let said = lines(&game);
        let roof = said.iter().position(|line| *line == "Q2-960").expect("GET OFF MY ROOF!");
        assert_eq!(said[roof + 1] == "Q2-965", line, "{style:?}: {:?}", &said[roof..]);
    }

    // Nobody chased anything.
    let mut game = scenario("quest2-roof", &content);
    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
    assert!(!lines(&game).contains(&"Q2-965"));
}

#[test]
fn the_shy_leaves_feel_a_splash() {
    let content = content();
    let mut game = scenario("quest1-spring", &content);
    put(&mut game, HERO, 144.6, 151.6);
    wait_until(&mut game, &content, "open leaf_patch");

    let events = touch(&mut game, &content, "splash", "stepping_stones");
    assert!(events.contains(&Event::LeavesShut { plant: "leaf_patch".to_owned(), by: HERO.to_owned() }), "{events:?}");
    assert!(is(&game, &content, "startled hero leaf_patch 1"));

    // So does the one in his hands, and it feels a kick as well.
    for (verb, thing, x, y) in [("splash", "stepping_stones", 144.6, 151.6), ("kick", "bend_pod", 129.0, 147.0)] {
        let mut game = scenario("quest1-carrying", &content);
        put(&mut game, HERO, x, y);
        wait_until(&mut game, &content, "open shy_leaf");
        touch(&mut game, &content, verb, thing);
        assert!(!is(&game, &content, "open shy_leaf"), "after a {verb}");
        assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
    }
}

#[test]
fn a_leaf_crosses_the_pool_and_the_goat_eats_it() {
    let content = content();
    let mut game = scenario("quest1-spring", &content);
    let careful = player(Style::Careful, &[]);
    common::play_until(&mut game, &content, &careful, "done q1_the_goat_did_it");

    act(&mut game, &content, "stop");
    put(&mut game, HERO, 149.4, 155.4);
    touch(&mut game, &content, "float", "fallen_leaf");
    wait_until(&mut game, &content, "is fallen_leaf sailing");
    wait_until(&mut game, &content, "is fallen_leaf ashore");
    wait_until(&mut game, &content, "is fallen_leaf eaten");
    wait(&mut game, &content, 1.0);
    assert_eq!(lines(&game).last(), Some(&"Q1-235"));
    assert!(finish(&mut game, &content, &careful));
}

#[test]
fn a_root_answers() {
    let content = content();
    let mut game = on_the_way(&content, 54.2, 106.0);
    touch(&mut game, &content, "knock", "hollow_root");
    wait(&mut game, &content, 2.0);

    let sounds: Vec<&str> = game
        .history
        .events
        .iter()
        .filter_map(|happened| match &happened.event {
            Event::Heard { from, .. } => Some(from.as_str()),
            _ => None,
        })
        .collect();
    assert_eq!(sounds, ["hollow_root", "dad"]);
    assert!(is(&game, &content, "is gift covered"), "he has been warned");
    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));

    // Nobody up there would see a net if he had only climbed it.
    let mut game = on_the_way(&content, 54.2, 106.0);
    touch(&mut game, &content, "climb", "hollow_root");
    wait(&mut game, &content, 0.1);
    assert!(is(&game, &content, "is gift bare"));
    assert!(
        game.history.events.iter().any(|happened| matches!(&happened.event, Event::Seen { at, .. } if at == "dad"))
    );
}

/// The advice changes what he can do.
#[test]
fn dad_says_lower() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);
    put(&mut game, "uyai", 39.4, 93.4);

    for (stone, prompt, is_now) in
        [("beach_stone", "Throw it.", "ringed"), ("better_stone", "Throw it low.", "skipped")]
    {
        put(&mut game, HERO, 38.0, 93.4);
        touch(&mut game, &content, "carry", stone);
        act(&mut game, &content, "look at open_water");
        assert_eq!(game.state.prompt(&content).map(|offered| offered.text).as_deref(), Some(prompt));

        touch(&mut game, &content, "throw", "open_water");
        assert!(is(&game, &content, &format!("is open_water {is_now}")));
        assert_eq!(game.state.in_hand(HERO), None);
        wait_until(&mut game, &content, "did uyai throw_a_stone 1");
        wait_until(&mut game, &content, "is open_water settled");
        assert!(lines(&game).contains(&"Q2-456"));
    }

    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
}

#[test]
fn a_kingfisher_comes_back() {
    let content = content();
    let mut game = on_the_way(&content, 38.0, 93.4);
    touch(&mut game, &content, "carry", "beach_stone");
    put(&mut game, HERO, 30.5, 85.5);
    touch(&mut game, &content, "throw", "kingfisher");
    assert!(is(&game, &content, "is kingfisher gone"));
    wait(&mut game, &content, 31.0);
    assert!(is(&game, &content, "is kingfisher perched"));
}

#[test]
fn efiong_goes_after_his_canoe() {
    let content = content();

    // Whether or not anybody stays to hear what he has to say about it.
    for stays in [true, false] {
        let mut game = on_the_way(&content, 26.6, 84.4);
        touch(&mut game, &content, "untie", "efiongs_rope");

        if !stays {
            put(&mut game, HERO, 56.3, 109.0);
        }

        wait_until(&mut game, &content, "is efiongs_canoe tied_to_dads_canoe");
        assert_eq!(lines(&game).contains(&"Q2-459"), stays);
        assert!(is(&game, &content, "near efiong by_dads_canoe 1"));
        assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
    }
}

/// She is holding one of his hands, and wiping it. He has two.
#[test]
fn mum_saw_what_the_other_hand_did() {
    let content = content();
    let mut game = scenario("quest2-palm", &content);
    let careful = player(Style::Careful, &[]);
    common::play_until(&mut game, &content, &careful, "at q2_one_finger_at_a_time");
    assert!(game.state.is_held(&content));

    touch(&mut game, &content, "mark", "low_wall");
    assert!(is(&game, &content, "is low_wall marked"));
    common::play_until(&mut game, &content, &careful, "quest q2 carry");
    assert!(lines(&game).contains(&"Q2-284"));
    assert!(finish(&mut game, &content, &careful));
    assert!(is(&game, &content, "is low_wall kept"), "she painted round it");
}

/// Mum has his hand, and her back to him.
#[test]
fn mum_can_hear_a_face() {
    let content = content();
    let mut game = scenario("quest2-palm", &content);
    let careful = player(Style::Careful, &[]);
    common::play_until(&mut game, &content, &careful, "at q2_one_finger_at_a_time");

    let events = touch(&mut game, &content, "face", "uyai");
    assert!(events.iter().any(|event| matches!(event, Event::Seen { at, .. } if at == "uyai")), "she pulls one back");
    common::play_until(&mut game, &content, &careful, "quest q2 carry");
    assert!(lines(&game).contains(&"Q2-283"));
}

#[test]
fn a_drawing_gets_a_tail_and_the_tide_takes_it() {
    let content = content();
    let mut game = scenario("quest2-listen", &content);
    touch(&mut game, &content, "draw", "log_mud");
    assert!(is(&game, &content, "is log_mud a_fish"));

    let careful = player(Style::Careful, &[]);
    common::play_until(&mut game, &content, &careful, "is log_mud a_fish_with_a_tail");
    assert!(finish(&mut game, &content, &careful));
    wait(&mut game, &content, 21.0);
    assert!(is(&game, &content, "is log_mud washed"));
}

#[test]
fn dad_asks_who_is_wet() {
    let content = content();
    let mut game = on_the_way(&content, 36.4, 93.4);
    touch(&mut game, &content, "splash", "shallows");
    wait_until(&mut game, &content, "is shallows muddier");
    common::play_until(&mut game, &content, &player(Style::Careful, &[]), "done q2_which_of_you_is_wet");
    assert!(finish(&mut game, &content, &player(Style::Careful, &[])));
}

#[test]
fn somebody_or_something_notices_all_of_it() {
    assert_eq!(content().unnoticed(), Vec::<&str>::new());
}

// ---------------------------------------------------------------- Uyai does it too

#[test]
fn she_does_what_he_did_a_little_later_and_worse() {
    let content = content();
    let mut game = on_the_way(&content, 64.6, 112.0);
    touch(&mut game, &content, "scuff", "home_clay");

    wait(&mut game, &content, 1.9);
    assert!(!has_done(&game, "uyai", "scuff", "home_clay"), "she is still watching");
    wait_until(&mut game, &content, "did uyai scuff_the_clay 1");
    assert!(is(&game, &content, "is home_clay scuffed_twice"));

    let view = game.state.view_person(&content, "uyai").expect("Uyai");
    assert!(view.doing.starts_with("She puts both hands behind her back"), "{}", view.doing);
    assert_eq!(view.why, "He did it first.");

    // Then she is three steps behind him again, and does it once and not for ever.
    wait(&mut game, &content, 30.0);
    assert!(is(&game, &content, "not did uyai scuff_the_clay 2"));
    assert_eq!(game.state.copying, None);
}

/// A leaf on the ground beside the one he came for, and he can have either.
#[test]
fn what_he_cannot_use_is_never_in_the_way() {
    let content = content();
    let mut game = scenario("quest1-spring", &content);
    put(&mut game, HERO, 149.1, 155.0);
    wait_until(&mut game, &content, "open leaf_patch");

    // The pool is straight ahead of him, and there is nothing to do with it.
    act(&mut game, &content, "look at pool_water");
    assert_eq!(game.state.looking_at(&content, HERO), Some("pool_water"));
    let offered: Vec<String> = game.state.prompts(&content).into_iter().map(|prompt| prompt.target).collect();
    assert_eq!(offered, ["fallen_leaf"]);
}

/// The pod has rolled five metres. She kicks at where it was.
#[test]
fn she_goes_to_where_he_stood() {
    let content = content();
    let mut game = on_the_way(&content, 56.5, 107.8);
    touch(&mut game, &content, "kick", "home_pod");
    let pod = game.state.locate(&content, "home_pod");
    wait_until(&mut game, &content, "did uyai kick_a_pod 1");

    assert_eq!(game.state.locate(&content, "home_pod"), pod, "she missed");
    assert!(game.state.cast["uyai"].at.distance(Vec3::new(56.5, 107.8, 0.0)) <= 1.0);
}

/// The automatic player no longer has her do these two. Somebody at the keyboard
/// does: he goes up to the thing on his own feet, does it, and waits to see.
fn walks_up_and_waits(at: (f64, f64), word: &str, thing: &str, her_turn: &str) {
    let content = content();
    let mut game = on_the_way(&content, at.0, at.1);
    act(&mut game, &content, &format!("walk to {thing}"));
    wait_until(&mut game, &content, &format!("near hero {thing} 1.1"));
    act(&mut game, &content, "stop");
    touch(&mut game, &content, word, thing);
    wait_until(&mut game, &content, her_turn);
    assert_eq!(game.state.copying.as_ref().map(|copying| copying.done), Some(true));
}

#[test]
fn she_kicks_a_pod_after_somebody_at_the_keyboard_does() {
    walks_up_and_waits((53.5, 103.9), "kick", "home_pod", "did uyai kick_a_pod 1");
}

#[test]
fn she_shoos_a_hen_after_somebody_at_the_keyboard_does() {
    walks_up_and_waits((56.3, 109.0), "shoo", "grey_hen", "did uyai shoo_a_hen 1");
}

#[test]
fn she_never_talks_over_anybody_and_never_gets_in_the_way() {
    let content = content();
    let styles = [Style::Curious];

    for player in Player::all(&content).into_iter().filter(|player| styles.contains(&player.style)) {
        let mut game = scenario("quest2-parcel", &content);

        while !Player::is_finished(&game.state) {
            let is_speaking = game.state.scene.as_ref().is_some_and(|playing| content.line(&playing.at).is_some());
            let before = game.history.events.len();
            common::play(&mut game, &content, &player);
            let is_hers = |event: &Event| matches!(event, Event::Did { who, .. } if who != HERO);

            assert!(
                !is_speaking || !game.history.events[before..].iter().any(|happened| is_hers(&happened.event)),
                "she did something at {:?}",
                game.state.scene
            );
        }

        let hers = &game.state.cast["uyai"].did;
        assert!(hers.len() >= 7, "{player:?}: {hers:?}");
    }
}

#[test]
fn she_would_rather_be_with_him() {
    let content = content();
    let mut game = on_the_way(&content, 64.6, 112.0);
    touch(&mut game, &content, "scuff", "home_clay");
    act(&mut game, &content, "run to landing");
    wait(&mut game, &content, 20.0);
    assert!(is(&game, &content, "not did uyai scuff_the_clay 1"));
    assert_eq!(game.state.copying, None);
    assert!(is(&game, &content, "near uyai hero 12"), "she is on her way after him");

    // Somebody else has asked her for something.
    let mut game = on_the_way(&content, 64.6, 112.0);
    touch(&mut game, &content, "scuff", "home_clay");
    game.state.cast.get_mut("uyai").expect("Uyai").order = None;
    wait(&mut game, &content, 10.0);
    assert_eq!(game.state.copying, None);
    assert!(is(&game, &content, "not did uyai scuff_the_clay 1"));
}

/// Before she follows him, she has better things to do.
#[test]
fn nobody_copies_him_in_quest_one() {
    let content = content();
    let mut game = scenario("quest1-start", &content);
    common::play_until(&mut game, &content, &player(Style::Curious, &[]), "quest q2 carry");
    assert!(game.state.cast.iter().all(|(who, person)| who == HERO || person.did.is_empty()));
}

/// She can be saved in the middle of an idea.
#[test]
fn a_save_remembers_what_she_was_about_to_do() {
    let content = content();
    let mut game = on_the_way(&content, 64.6, 112.0);
    touch(&mut game, &content, "scuff", "home_clay");

    for _ in 0..ticks(6.0) {
        game = reload(&game, &content);
        game.step(&content, None);
    }

    assert!(is(&game, &content, "did uyai scuff_the_clay 1"));
}

// ---------------------------------------------------------------- None of it stops the story

/// Somebody with a pad and no patience: looks at anything, presses anything,
/// and lets go of anything, all the way through both quests.
#[test]
fn a_child_with_a_controller_still_gets_to_the_end() {
    let content = content();
    let things: Vec<&String> = content.places["village"].things.keys().collect();
    let players = Player::all(&content);

    for seed in 0..12_u64 {
        let player = &players[usize::try_from(seed).expect("small") % players.len()];
        let mut game = scenario("quest1-start", &content);
        let mut dice = seed * 2 + 1;
        let mut roll = |sides: usize| {
            dice = dice.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1_442_695_040_888_963_407);

            usize::try_from(dice >> 33).expect("31 bits") % sides
        };

        while !Player::is_finished(&game.state) {
            assert!(
                game.state.tick < 60 * 1800,
                "seed {seed} ({player:?}) is stuck at {:?}, {:?}, with {:?}",
                game.state.scene,
                game.state.quests,
                game.state.hero()
            );

            // A second of that, and then a while of getting on with it.
            if game.state.tick.is_multiple_of(480) {
                let near: Vec<&&String> =
                    things.iter().filter(|id| is(&game, &content, &format!("near hero {id} 4"))).collect();

                for _ in 0..4 {
                    if !near.is_empty() {
                        act(&mut game, &content, &format!("look at {}", near[roll(near.len())]));
                    }

                    let presses = ["use", "hold", "release", "put down", "stop", "use", "use carry", "use throw"];
                    act(&mut game, &content, presses[roll(presses.len())]);
                    wait(&mut game, &content, 0.25);
                }

                act(&mut game, &content, "release");
            } else {
                let action = player.decide(&game.state, &content);
                game.step(&content, action.as_ref());
            }
        }

        assert!(is(&game, &content, "is wall_clay two_prints"), "seed {seed}");
    }
}
