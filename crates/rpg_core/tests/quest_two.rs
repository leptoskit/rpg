//! Quest 2, from Mum's wall to the Landing and back, and everything a player
//! can do wrong on the way.

mod common;

use common::{act, content, is, lines, play_until, player, reload, scenario, wait, wait_until};
use rpg_core::autoplay::Style;
use rpg_core::{Content, Event, Happened, Scenario, TimeOfDay};

const CAREFUL: Style = Style::Careful;
const HASTY: Style = Style::Hasty;

/// What he said to a list, by walking through the scene that offers it.
fn choose(game: &mut Scenario, content: &Content, number: usize) {
    act(game, content, &format!("choose {number}"));
    act(game, content, "use");
}

fn refusal(events: &[Event]) -> &str {
    match events.first() {
        Some(Event::Refused { why, .. }) => why,
        _ => panic!("it was allowed: {events:?}"),
    }
}

// ---------------------------------------------------------------- Mum's wall

#[test]
fn a_finished_first_quest_leads_straight_into_the_second() {
    let content = content();
    let mut game = scenario("quest1-start", &content);
    assert_eq!(game.state.time_of_day, TimeOfDay::Afternoon);

    play_until(&mut game, &content, &player(HASTY, &[]), "quest q1 done");
    assert!(is(&game, &content, "quest q2 home"));
    assert_eq!(game.state.time_of_day, TimeOfDay::GoldenHour);

    play_until(&mut game, &content, &player(HASTY, &[]), "quest q2 done");
    assert_eq!(game.state.time_of_day, TimeOfDay::Night);
    assert_eq!(lines(&game).last(), Some(&"Q2-980"));
}

#[test]
fn a_list_can_be_walked_through_or_pointed_at() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    play_until(&mut game, &content, &player(HASTY, &[]), "at Q2-100");
    act(&mut game, &content, "look at mum");
    wait_until(&mut game, &content, "at q2_which_mark");

    let lit = |game: &Scenario| {
        let options = game.state.view(&content).scene.expect("a choice").options;
        let mut current = options.into_iter().filter(|option| option.current);
        let lit = current.next().expect("one line is lit").id;

        assert_eq!(current.next(), None, "only one line is lit");

        lit
    };

    assert_eq!(lit(&game), "ask_is_it_me");
    act(&mut game, &content, "choose down");
    assert_eq!(lit(&game), "ask_is_it_the_creek");
    act(&mut game, &content, "choose up");
    act(&mut game, &content, "choose up");
    assert_eq!(lit(&game), "ask_to_do_one");
    act(&mut game, &content, "choose down");
    assert_eq!(lit(&game), "ask_is_it_me");

    let too_far = act(&mut game, &content, "choose 4");
    assert_eq!(refusal(&too_far), "there is no option 4. There are 3");
    assert_eq!(lit(&reload(&game, &content)), "ask_is_it_me");

    choose(&mut game, &content, 2);
    assert_eq!(lines(&game).last(), Some(&"Q2-120"));

    let no_list = act(&mut game, &content, "choose down");
    assert_eq!(refusal(&no_list), "there is no list to choose from");
}

/// "Let looking at one be a second way to pick a question."
#[test]
fn looking_at_a_mark_asks_about_it() {
    let content = content();
    let mut at_the_wall = scenario("quest2-wall", &content);
    play_until(&mut at_the_wall, &content, &player(HASTY, &[]), "at Q2-100");
    act(&mut at_the_wall, &content, "look at mum");
    wait_until(&mut at_the_wall, &content, "at q2_which_mark");

    for (mark, asked) in [("mark_with_ears", "Q2-110"), ("mark_that_wanders", "Q2-120"), ("bare_wall", "Q2-130")] {
        let mut game = at_the_wall.clone();
        act(&mut game, &content, &format!("look at {mark}"));
        act(&mut game, &content, "use");
        assert_eq!(lines(&game).last(), Some(&asked));
    }

    // He can look at one and still step to another.
    let mut game = at_the_wall;
    act(&mut game, &content, "look at mark_with_ears");
    act(&mut game, &content, "choose down");
    wait(&mut game, &content, 1.0);
    act(&mut game, &content, "use");
    assert_eq!(lines(&game).last(), Some(&"Q2-120"));
}

/// He has the paint, and she is the one who moves.
#[test]
fn her_brush_runs_dry_unless_he_keeps_up_with_her() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    play_until(&mut game, &content, &player(HASTY, &[]), "at Q2-070");
    act(&mut game, &content, "stop");

    wait_until(&mut game, &content, "near mum door_end_of_the_wall 0.2");
    assert!(game.state.is_away());
    wait(&mut game, &content, 30.0);
    assert!(is(&game, &content, "not at q2_which_mark"));
    assert!(is(&game, &content, "has hero paint_bowl"));

    play_until(&mut game, &content, &player(HASTY, &[]), "at q2_which_mark");
    assert!(lines(&game).ends_with(&["Q2-070", "Q2-080", "Q2-090", "Q2-100"]));
}

#[test]
fn letting_go_too_soon_only_starts_the_hold_again() {
    let content = content();
    let mut game = scenario("quest2-palm", &content);
    let told_off = |game: &Scenario| lines(game).into_iter().filter(|line| ["Q2-181", "Q2-182"].contains(line)).count();

    let tapped = act(&mut game, &content, "use");
    assert!(refusal(&tapped).contains("has to be held"), "{tapped:?}");

    for (time, said) in [(1, "Q2-181"), (2, "Q2-182"), (3, "Q2-182"), (4, "Q2-182")] {
        act(&mut game, &content, "hold");
        assert!(is(&game, &content, "is wall_clay pressed"));
        wait(&mut game, &content, 2.0);
        // It is held in a saved game, too.
        game = reload(&game, &content);

        let events = act(&mut game, &content, "release");
        assert!(events.contains(&Event::LetGo { verb: "press".to_owned(), on: "wall_clay".to_owned() }));
        assert!(is(&game, &content, "is wall_clay wet"));

        wait_until(&mut game, &content, &format!("at {said}"));
        game = reload(&game, &content);
        wait_until(&mut game, &content, "at q2_print");
        assert_eq!(told_off(&game), time);
    }

    // She waits for as long as it takes, and does not go on about it.
    wait(&mut game, &content, 60.0);
    assert!(is(&game, &content, "at q2_print"));
    assert!(told_off(&game) <= 4 + 3);

    // Two seconds and two seconds are not four.
    act(&mut game, &content, "hold");
    wait(&mut game, &content, 3.0);
    assert!(is(&game, &content, "is wall_clay pressed"));
    wait(&mut game, &content, 0.5);
    assert!(is(&game, &content, "is wall_clay printed"));
    assert_eq!(lines(&game).last(), Some(&"Q2-190"));

    // And Uyai's.
    wait_until(&mut game, &content, "is wall_clay two_prints");
    assert!(lines(&game).ends_with(&["Q2-212", "Q2-214"]));
}

#[test]
fn nobody_is_told_off_for_holding_on() {
    let content = content();
    let mut game = scenario("quest2-palm", &content);
    act(&mut game, &content, "hold");
    wait_until(&mut game, &content, "at Q2-190");

    assert_eq!(lines(&game), ["Q2-170", "Q2-180", "Q2-190"]);
}

#[test]
fn there_is_no_goat_for_somebody_who_looks_up_first() {
    let content = content();
    let hears_about_it = |look: &[(&str, &str)]| {
        let mut game = scenario("quest2-wall", &content);

        for (when, at) in look {
            play_until(&mut game, &content, &player(HASTY, &[]), when);
            act(&mut game, &content, &format!("look at {at}"));
        }

        play_until(&mut game, &content, &player(HASTY, &[]), "quest q2 carry");

        lines(&game).contains(&"Q2-280")
    };

    assert!(hears_about_it(&[("at Q2-010", "home_roof")]));
    // He says it. The player has a moment, and looks.
    assert!(hears_about_it(&[("at Q2-260", "home_roof")]));

    assert!(!hears_about_it(&[]));
    // The wall and the trees are not the roof, however long he looks.
    assert!(!hears_about_it(&[("at Q2-010", "painted_wall"), ("at Q2-250", "south_trees"), ("at Q2-260", "east")]));
    // Too late: she has moved on to the parcel.
    assert!(!hears_about_it(&[("at Q2-290", "home_roof")]));
}

#[test]
fn mum_waits_for_a_boy_who_wanders_off() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    play_until(&mut game, &content, &player(HASTY, &[]), "at q2_to_the_wall");

    act(&mut game, &content, "run south");
    wait_until(&mut game, &content, "not near hero mum 10");
    act(&mut game, &content, "stop");
    wait(&mut game, &content, 120.0);
    assert!(is(&game, &content, "quest q2 palm"));

    play_until(&mut game, &content, &player(HASTY, &[]), "quest q2 carry");

    for line in ["Q2-140", "Q2-150", "Q2-160"] {
        assert_eq!(lines(&game).iter().filter(|said| **said == line).count(), 1, "{line}");
    }
}

/// She holds on to it until he has stopped arguing, and calls the rest after him.
#[test]
fn he_can_be_on_his_way_as_soon_as_he_has_the_parcel() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    play_until(&mut game, &content, &player(HASTY, &[]), "at Q2-290");
    assert!(is(&game, &content, "not has hero parcel"));

    play_until(&mut game, &content, &player(HASTY, &[]), "has hero parcel");
    play_until(&mut game, &content, &player(HASTY, &[]), "at Q2-400");
    let last = lines(&game)[lines(&game).len() - 4..].to_vec();
    assert_eq!(last, ["Q2-340", "Q2-350", "Q2-360", "Q2-400"], "the voices don't tread on each other");
}

// ---------------------------------------------------------------- The Landing

/// He gives Dad the parcel after running with it for this long.
fn runs_with_it_for(seconds: f64, content: &Content) -> Scenario {
    let mut game = scenario("quest2-wall", content);
    play_until(&mut game, content, &player(CAREFUL, &[]), "has hero parcel");

    act(&mut game, content, "run to path_home");
    wait(&mut game, content, seconds - 0.1);
    act(&mut game, content, "stop");
    // Shaking it on the spot does nothing to it.
    play_until(&mut game, content, &player(CAREFUL, &[]), "at Q2-460");

    game
}

/// It is a joke, and not a way to fail.
#[test]
fn a_fish_is_only_a_fish_if_he_walks() {
    let content = content();

    let walked = runs_with_it_for(2.0, &content);
    assert!(!lines(&walked).contains(&"Q2-455"));
    assert!(is(&walked, &content, "not flag fish_in_pieces"));

    let mut ran = runs_with_it_for(5.0, &content);
    assert!(lines(&ran).ends_with(&["Q2-455", "Q2-460"]), "he opens it before anything else");
    assert!(is(&ran, &content, "flag fish_in_pieces"));

    play_until(&mut ran, &content, &player(CAREFUL, &[]), "quest q2 done");
    assert!(is(&ran, &content, "flag fish_in_pieces"), "it is remembered");
}

/// He can keep Dad waiting, go home, play with Uyai and come back.
#[test]
fn the_parcel_waits_until_he_gives_it() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);

    act(&mut game, &content, "run to mum");
    wait_until(&mut game, &content, "near hero mum 2");
    act(&mut game, &content, "look at mum");
    assert_eq!(game.state.prompt(&content), None, "Mum doesn't want it");
    wait(&mut game, &content, 60.0);
    assert!(is(&game, &content, "quest q2 carry"));
    assert_eq!(lines(&game), Vec::<&str>::new());

    play_until(&mut game, &content, &player(HASTY, &[]), "quest q2 log");
    act(&mut game, &content, "run to square");
    wait(&mut game, &content, 60.0);
    assert!(is(&game, &content, "quest q2 log"), "Dad sits and waits");

    play_until(&mut game, &content, &player(HASTY, &[]), "quest q2 done");
}

#[test]
fn a_sharp_player_can_look_under_the_net() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);
    assert_eq!(game.state.prompt(&content).map(|prompt| prompt.id), Some("give_the_parcel".to_owned()));

    act(&mut game, &content, "look at gift");
    assert_eq!(game.state.prompt(&content).map(|prompt| prompt.text), Some("Look closer.".to_owned()));
    act(&mut game, &content, "use");
    assert!(is(&game, &content, "is gift noticed"));
    assert_eq!(game.state.prompt(&content), None, "once is enough");

    // It is still noticed when everything is over.
    play_until(&mut game, &content, &player(HASTY, &[]), "quest q2 done");
    assert!(is(&reload(&game, &content), &content, "is gift noticed"));
}

#[test]
fn how_he_carries_the_message_is_remembered() {
    let content = content();
    let ways = [
        (1, "message_style_exact", "Q2-470"),
        (2, "message_style_kind", "Q2-480 Q2-481 Q2-482"),
        (3, "message_style_asked", "Q2-490 Q2-491 Q2-492 Q2-493 Q2-494"),
    ];

    for (number, flag, said) in ways {
        let mut game = scenario("quest2-parcel", &content);
        act(&mut game, &content, "use give");
        wait_until(&mut game, &content, "at q2_message_style");
        choose(&mut game, &content, number);
        wait_until(&mut game, &content, "at Q2-500");

        assert_eq!(lines(&game)[1..].join(" "), format!("{said} Q2-500"));

        for (_, other, _) in ways {
            assert_eq!(is(&game, &content, &format!("flag {other}")), other == flag);
        }
    }
}

/// "The scene moves on when the player faces the low sound", and not before.
#[test]
fn nothing_happens_on_the_log_until_he_turns_to_the_low_sound() {
    let content = content();
    let mut game = scenario("quest2-listen", &content);
    wait_until(&mut game, &content, "at q2_the_low_sound");
    assert_eq!(sounds(&game), ["kingfisher", "efiong", "the_sea"]);

    for elsewhere in ["kingfisher", "efiong", "dad", "north", "west", "southwest"] {
        act(&mut game, &content, &format!("look at {elsewhere}"));
        wait(&mut game, &content, 5.0);
        assert_eq!(lines(&game), Vec::<&str>::new(), "{elsewhere} is not the sea");
    }

    // A glance in passing is not listening.
    wait_until(&mut game, &content, "at q2_the_low_sound");
    act(&mut game, &content, "look south");
    wait(&mut game, &content, 0.3);
    act(&mut game, &content, "look at dad");
    wait(&mut game, &content, 5.0);
    assert_eq!(lines(&game), Vec::<&str>::new());

    act(&mut game, &content, "look south");
    wait(&mut game, &content, 2.5);
    assert_eq!(lines(&game), ["Q2-560"]);
}

/// It keeps on, and Dad gives it away. With the sound off, there are the birds.
#[test]
fn the_low_sound_can_be_found_without_hearing_it() {
    let content = content();
    let mut game = scenario("quest2-listen", &content);
    let birds = |game: &Scenario| {
        let seen = |happened: &&Happened| matches!(&happened.event, Event::Seen { at, .. } if at == "mangrove_edge");

        game.history.events.iter().filter(seen).count()
    };

    wait_until(&mut game, &content, "at q2_the_low_sound");
    assert_eq!(birds(&game), 1);
    wait_until(&mut game, &content, "looking dad the_sea");
    assert_eq!(birds(&game), 2);
    wait_until(&mut game, &content, "looking dad hero");

    // Every eight seconds or so, for as long as it takes.
    wait(&mut game, &content, 40.0);
    assert!((6..=8).contains(&birds(&game)), "{}", birds(&game));
    assert_eq!(
        birds(&game),
        sounds(&game).len() - 2,
        "each time there is something to hear, there is something to see"
    );

    // Turning to the birds is turning to the sound.
    act(&mut game, &content, "look at mangrove_edge");
    wait(&mut game, &content, 2.5);
    assert_eq!(lines(&game), ["Q2-560"]);
}

/// Where each sound so far came from.
fn sounds(game: &Scenario) -> Vec<&str> {
    let from = game.history.events.iter().filter_map(|happened| match &happened.event {
        Event::Heard { from, .. } => Some(from.as_str()),
        _ => None,
    });

    from.collect()
}

#[test]
fn the_fourth_name_is_only_known_at_once_by_somebody_who_knows_it() {
    let content = content();
    let names = [
        (1, "Q2-730 Q2-732 Q2-733 Q2-740", false),
        (2, "Q2-720 Q2-740", true),
        (3, "Q2-731 Q2-732 Q2-733 Q2-740", false),
    ];

    for (number, said, is_known) in names {
        let mut game = scenario("quest2-listen", &content);
        play_until(&mut game, &content, &player(HASTY, &[]), "at q2_fourth_name");
        let before = lines(&game).len();
        choose(&mut game, &content, number);

        // Going off in the middle of it doesn't get him out of being wrong.
        act(&mut game, &content, "run north");
        wait(&mut game, &content, 20.0);
        assert!(is(&game, &content, "not near hero dad 20"));
        act(&mut game, &content, "run to dad");
        wait_until(&mut game, &content, "at Q2-740");

        assert_eq!(lines(&game)[before..].join(" "), said);
        assert_eq!(is(&game, &content, "flag fourth_name_first_try"), is_known);
    }
}

// ---------------------------------------------------------------- Uyai

/// "She thinks that if she can't see him, he can't see her."
#[test]
fn uyai_follows_him_until_he_looks() {
    let content = content();
    let mut game = scenario("quest2-parcel", &content);
    let doing = |game: &Scenario| game.state.view_person(&content, "uyai").expect("she is here").doing;

    act(&mut game, &content, "walk to nearly_home");
    wait_until(&mut game, &content, "near hero nearly_home 1");
    wait_until(&mut game, &content, "near uyai hero 1.6");
    assert_eq!(doing(&game), "following him, three steps behind");

    // He runs, so she does. She walks the last of it, because her legs are short.
    act(&mut game, &content, "run to home_west");
    wait(&mut game, &content, 2.0);
    assert!(is(&game, &content, "pace uyai run"));
    act(&mut game, &content, "stop");
    act(&mut game, &content, "look at uyai");
    wait(&mut game, &content, 1.0);
    let hidden_at = game.state.cast["uyai"].at;
    assert_eq!(doing(&game), "hiding behind her hands");

    wait(&mut game, &content, 10.0);
    assert_eq!(game.state.cast["uyai"].at, hidden_at, "she can't move, or he would see her");

    act(&mut game, &content, "look at home_roof");
    wait(&mut game, &content, 5.0);
    assert!(is(&game, &content, "near uyai hero 1.7"), "nobody is looking now");
}

// ---------------------------------------------------------------- The roof

#[test]
fn the_goat_is_not_on_the_roof_until_she_is() {
    let content = content();
    let mut game = scenario("quest2-wall", &content);
    play_until(&mut game, &content, &player(HASTY, &[]), "quest q2 carry");

    // Nobody standing by the wall sees her get up there.
    act(&mut game, &content, "look at home_roof");
    wait(&mut game, &content, 90.0);
    assert!(game.state.cast["goat"].at.z > 5.0);
    act(&mut game, &content, "look at goat");
    assert!(is(&game, &content, "not looking hero goat"), "she is over the ridge, and out of sight");

    let mut game = scenario("quest2-roof", &content);
    act(&mut game, &content, "walk to mum");
    wait_until(&mut game, &content, "at q2_look_up");

    // He has to look up. Looking at the wall under her won't do.
    for elsewhere in ["mum", "east", "painted_wall", "south_trees"] {
        act(&mut game, &content, &format!("look at {elsewhere}"));
        wait(&mut game, &content, 5.0);
        assert!(is(&game, &content, "at q2_look_up"), "{elsewhere} is not the goat");
    }

    act(&mut game, &content, "look at goat");
    wait(&mut game, &content, 1.0);
    assert_eq!(lines(&game).last(), Some(&"Q2-940"));

    // GET OFF MY ROOF. It doesn't.
    wait_until(&mut game, &content, "quest q2 done");
    wait(&mut game, &content, 60.0);
    assert!(is(&game, &content, "near goat roof_edge 0.2"));
    assert!(is(&game, &content, "looking goat south_trees"));
    assert!(is(&game, &content, "looking uyai south_trees"));
    assert!(is(&game, &content, "near dad under_the_roof 0.6"));
}

/// He hears her from the path. A boy who runs all the way does not have to wait
/// for him.
#[test]
fn dad_is_there_as_soon_as_somebody_has_to_pull_a_goat() {
    let content = content();

    for style in [CAREFUL, HASTY] {
        let mut game = scenario("quest2-listen", &content);
        play_until(&mut game, &content, &player(style, &[]), "at Q2-960");
        assert!(is(&game, &content, "not near dad under_the_roof 3"), "nobody has called him yet");

        play_until(&mut game, &content, &player(style, &[]), "not at Q2-960");
        let shouted_at = game.state.tick;
        play_until(&mut game, &content, &player(style, &[]), "at Q2-970");
        assert!(is(&game, &content, "near dad under_the_roof 0.6"));

        let waited = game.state.tick - shouted_at;
        assert!(waited <= u64::from(rpg_core::ticks(3.0)), "{style:?} waited {waited} ticks");
    }
}

/// The boy is not allowed on the roof, whatever he looks at.
#[test]
fn only_the_goat_can_climb() {
    let content = content();
    let mut game = scenario("quest2-roof", &content);

    act(&mut game, &content, "run to roof_back");
    wait(&mut game, &content, 20.0);

    assert_eq!(game.state.hero().at.z, 0.0);
    assert!(is(&game, &content, "not near hero roof_back 3"));
}
