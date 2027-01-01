//! A player made of a few rules, to prove that the quests can be finished.
//!
//! It gets the same [`State`] a person sees and answers with the same
//! [`Action`]s a person has. It keeps no memory of its own, so it can take over
//! any scenario at any moment.
//!
//! Shy leaves need patience, so Quest 1 has rules of its own. Everything after
//! that follows from what the story is waiting for: be near this, look at that,
//! hold this down. A new quest made of those needs nothing here.

use std::collections::BTreeSet;

use crate::condition::{Condition, Test};
use crate::geometry::{Shape, settle};
use crate::scene::{Beat, Choice, Hold, Scene};
use crate::verb::Verb;
use crate::{Action, Character, Content, Going, HERO, Heading, Highlight, Pace, State, Vec3, ticks};

const LEAVES: &str = "leaf_patch";
const PATH: &str = "shed_to_spring";
const STEP: &str = "shed_step";

/// How far out of his way something is worth going to, in metres.
const DETOUR: f64 = 5.0;

/// How close he has to pass something to run into it again, in metres, and how
/// long after the last time, in seconds.
const IN_PASSING: f64 = 1.5;
const AGAIN: f64 = 10.0;

/// How far from a wall a straight line has to stay, in metres. A little less
/// than half a body, which slides past the rest.
const ELBOW_ROOM: f64 = 0.25;

/// How it goes about things.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Style {
    /// Walks once he has what he came for, waits for the leaves, and has a look
    /// at whatever there is to see.
    Careful,
    /// As careful as that, and he has to touch everything on the way, once.
    Curious,
    /// Runs at the leaves twice, runs all the way home, lets go of the button
    /// too soon, and notices nothing.
    Hasty,
    /// Runs everywhere, and into everything that gives. Shoves and kicks whatever
    /// he can reach. He notices nothing either, but he does hold on to the button.
    Clumsy,
}

impl Style {
    /// Each of them.
    pub const ALL: [Self; 4] = [Self::Careful, Self::Curious, Self::Hasty, Self::Clumsy];

    /// Whether he runs, and looks at nothing.
    const fn is_in_a_hurry(self) -> bool {
        matches!(self, Self::Hasty | Self::Clumsy)
    }
}

/// Plays the whole story.
#[derive(Clone, Debug)]
pub struct Player {
    /// What to pick, by the ids of the options. The first of them, at a choice
    /// with none of these.
    pub picks: BTreeSet<String>,
    /// Whether to walk or run.
    pub style: Style,
}

impl Player {
    /// Enough players to pick every option there is in every style.
    ///
    /// That is not every way through: the choices don't depend on each other, so
    /// each of them is covered, and not each mixture.
    #[must_use]
    pub fn all(content: &Content) -> Vec<Self> {
        let choices = content.choices();
        let most = choices.iter().map(|(_, options)| options.len()).max().unwrap_or(1);
        // Each choice starts from a different option, so that no player is the
        // one who always picks the first.
        let picks = |turn: usize| {
            let turned =
                choices.iter().enumerate().map(|(index, (_, options))| options[(turn + index) % options.len()]);

            turned.map(str::to_owned).collect::<BTreeSet<_>>()
        };

        (0..most).flat_map(|turn| Style::ALL.map(|style| Self { picks: picks(turn), style })).collect()
    }

    /// Whether there is nothing left to do.
    #[must_use]
    pub fn is_finished(state: &State) -> bool {
        state.quests.get("q2").is_some_and(|step| step == "done") && state.flags.contains("shy_leaf_planted")
    }

    /// What to do this tick. `None` is to carry on as before.
    #[must_use]
    pub fn decide(&self, state: &State, content: &Content) -> Option<Action> {
        self.get_on(state, content).or_else(|| step_aside(state, content))
    }

    /// What he would do if nobody had to get past him.
    fn get_on(&self, state: &State, content: &Content) -> Option<Action> {
        if let Some(choice) = state.choice(content) {
            return self.pick(state, content, choice);
        }

        let beat = state.now_playing(content).map(|(scene, at)| &scene.beats[at]);
        let (nudges, patience) = state.scene.as_ref().map_or((0, None), |playing| (playing.nudges, playing.patience));

        if state.is_approaching() {
            return None;
        }

        if let Some(pressing) = &state.pressing {
            // He lets go while they are still telling him to hold it, and again
            // until he has heard everything they have to say about that.
            let is_bored = self.style == Style::Hasty && pressing.ticks > ticks(1.0);
            let could_be_told = match beat {
                Some(Beat::Line(_)) => true,
                Some(Beat::Wait(wait)) => wait.nudge.as_ref().is_some_and(|nudge| nudge.turns.len() > nudges),
                _ => false,
            };

            return (is_bored && could_be_told).then_some(Action::Release);
        }

        // They have stopped talking, and are looking after him.
        if let (true, Hold::Near { who, .. }) = (state.is_away(), state.hold(content)) {
            return self.travel(state, content, who);
        }

        if self.style == Style::Curious {
            // He wants to see her do it too.
            if state.copying.is_some() {
                return stand_still(state);
            }

            if let Some(verb) = toy(state, content, |_| true) {
                return self.play_with(state, content, verb);
            }
        }

        if self.style == Style::Clumsy && !state.is_held(content) {
            if let Some(verb) = toy(state, content, |verb| verb.pushes > 0.0 || verb.sends > 0.0) {
                return self.play_with(state, content, verb);
            }

            let now = match &state.hero().going {
                Some(Going { heading: Heading::Direction(way), .. }) => Some(*way),
                _ => None,
            };

            match (way_into_something(state, content), now) {
                // A degree or two is no reason to turn.
                (Some(way), Some(now)) if now.agrees(way) > 0.999 => return None,
                (Some(way), _) => return set_off(state, Going { heading: Heading::Direction(way), pace: Pace::Run }),
                // Nobody runs on for ever because there was a stool.
                (None, Some(_)) => return Some(Action::Stop),
                (None, None) => {}
            }
        }

        if let Some(Beat::Wait(wait)) = beat {
            // Somebody is about to tell him off. He may as well hear it.
            if patience.is_some_and(|patience| patience <= ticks(0.5)) {
                return None;
            }

            let unmet = wait.until.iter().find(|condition| !condition.holds(state, content));

            return unmet.and_then(|condition| self.work_on(state, content, condition));
        }

        if !self.style.is_in_a_hurry()
            && let Some(look) = self.look_about(state, content)
        {
            return Some(look);
        }

        // It would be rude to leave in the middle of it.
        if state.hold(content) != &Hold::Free {
            return None;
        }

        match state.quests.get("q1").map(String::as_str) {
            Some("fetch") => self.fetch(state, content),
            Some("carry") => self.carry(state, content),
            _ => self.go_on(state, content),
        }
    }

    fn pick(&self, state: &State, content: &Content, choice: &Choice) -> Option<Action> {
        let wanted = choice.ids().find(|id| self.picks.contains(*id)).or_else(|| choice.ids().next())?;
        let option = choice.options.iter().position(|option| option.ids.iter().any(|id| id == wanted))?;

        if state.prompt(content).is_some_and(|prompt| prompt.id == wanted) {
            return Some(Action::Use(None));
        }

        if !choice.is_a_list() {
            return look(state, wanted);
        }

        // One of them looks at what he means, or steps through the list. The
        // other goes straight there.
        match (self.style, choice.options[option].looks.first()) {
            (Style::Hasty | Style::Clumsy, _) => Some(Action::Choose(Highlight::Number(option + 1))),
            (_, Some(mark)) => look(state, mark),
            (_, None) => Some(Action::Choose(Highlight::Down)),
        }
    }

    /// Quest 1, up to a leaf in his hands.
    fn fetch(&self, state: &State, content: &Content) -> Option<Action> {
        let frights = state.plants.get(LEAVES)?.startled.get(HERO).copied().unwrap_or(0);
        let is_open = state.plants.get(LEAVES)?.any_open();
        let distance = state.distance(content, HERO, LEAVES)?;
        let is_clumsy = self.style.is_in_a_hurry() && frights < 2;

        if !is_clumsy && state.prompts(content).iter().any(|prompt| prompt.target == LEAVES) {
            return Some(Action::Use(Some("take".to_owned())));
        }

        // The end of the path is a little closer than this, and just too far
        // away to frighten a leaf.
        if distance > 6.0 {
            return follow(state, content, PATH, false, Pace::Run);
        }

        match (is_open, is_clumsy) {
            // Nothing opens while anyone is moving.
            (false, _) => stand_still(state),
            (true, false) => go(state, Pace::Walk, LEAVES),
            (true, true) => go(state, Pace::Run, LEAVES),
        }
    }

    /// Quest 1, back to the step with it.
    fn carry(&self, state: &State, content: &Content) -> Option<Action> {
        let is_open = state.plant("shy_leaf")?.any_open();
        let is_home = state.distance(content, HERO, STEP)? <= 2.0;

        match self.style {
            Style::Hasty | Style::Clumsy if !is_home => follow(state, content, PATH, true, Pace::Run),
            Style::Careful | Style::Curious if is_open => follow(state, content, PATH, true, Pace::Walk),
            _ => stand_still(state),
        }
    }

    /// Does whatever the story is waiting for: the start of the next scene, or
    /// else something that moves a quest on.
    fn go_on(&self, state: &State, content: &Content) -> Option<Action> {
        let is_playing = |id: &str| state.scene.as_ref().is_some_and(|playing| playing.scene == id);
        // What somebody has to say about what he did can find him. He needn't go
        // and look for it.
        let is_an_answer = |scene: &Scene| {
            scene.when.iter().any(|condition| matches!(condition.question(), (Test::Did { .. }, false)))
        };
        let to_come =
            |scene: &&Scene| !state.scenes_done.contains(&scene.id) && !is_playing(&scene.id) && !is_an_answer(scene);

        for scene in content.scenes.iter().filter(to_come) {
            let mut unmet = scene.when.iter().filter(|condition| !condition.holds(state, content)).peekable();
            let next = unmet.peek().copied();

            if scene.is_instant() || !unmet.all(is_up_to_him) {
                continue;
            }

            return match (next, scene.hold_at(0)) {
                (Some(condition), _) => self.work_on(state, content, condition),
                (None, Hold::Near { who, metres }) if state.distance(content, HERO, who)? > *metres => {
                    self.travel(state, content, who)
                }
                (None, _) => None,
            };
        }

        let moves_on = |verb: &&Verb| verb.then.iter().any(|beat| matches!(beat, Beat::Quest { .. }));
        let verb = content.verbs.iter().filter(moves_on).find(|verb| state.is_wanted(content, verb))?;

        self.use_verb(state, content, verb)
    }

    /// Looks at something the story would notice, or takes a closer look at
    /// something in reach. Nobody asks for either.
    fn look_about(&self, state: &State, content: &Content) -> Option<Action> {
        if state.hero().going.is_some() {
            return None;
        }

        let is_within = |what: &str, metres: f64| state.distance(content, HERO, what).is_some_and(|far| far <= metres);
        let is_news =
            |verb: &Verb| verb.becomes.is_some() && state.how_is(content, &verb.on) != verb.becomes.as_deref();
        let mut closer = content.verbs.iter().filter(|verb| verb.verb == "look" && is_within(&verb.on, verb.reach));

        if let Some(verb) = closer.find(|verb| is_news(verb) && state.is_wanted(content, verb)) {
            return self.use_verb(state, content, verb);
        }

        let things = &content.place(state).things;

        for scene in content.scenes.iter().filter(|scene| scene.is_instant() && !state.scenes_done.contains(&scene.id))
        {
            let mut unmet = scene.when.iter().filter(|condition| !condition.holds(state, content));
            let first = unmet.next().and_then(Condition::test);

            // Looking has to be all that is left to do.
            let (Some(Test::Looking { who, what }), None) = (first, unmet.next()) else { continue };

            if who == HERO && things.get(what).is_some_and(|thing| is_within(what, thing.range)) {
                return look(state, what);
            }
        }

        None
    }

    /// Makes one thing true, as far as that is up to him.
    fn work_on(&self, state: &State, content: &Content, condition: &Condition) -> Option<Action> {
        match condition.test()? {
            Test::Near { who, what, .. } if who == HERO => self.travel(state, content, what),
            Test::Looking { who, what } if who == HERO => look(state, what),
            Test::Still { who, .. } if who == HERO => stand_still(state),
            Test::Is { what, how } => {
                let makes_it_so = |verb: &&Verb| {
                    verb.on == *what && [&verb.meanwhile, &verb.becomes].into_iter().flatten().any(|is| is == how)
                };
                let verb = content.verbs.iter().filter(makes_it_so).find(|verb| state.is_wanted(content, verb))?;

                self.use_verb(state, content, verb)
            }
            _ => None,
        }
    }

    /// Goes round whatever is in between, to where there is room to stand for it, and
    /// then does it.
    fn play_with(&self, state: &State, content: &Content, verb: &Verb) -> Option<Action> {
        let is_far = state.distance(content, HERO, &verb.on)? > verb.reach;

        if (is_far || (verb.stances.is_some() && state.approach_to(content, verb).is_none()))
            && let Some(way) = state.way_to_do(content, verb, 2.0 * DETOUR)
            && (verb.stances.is_some() || way.len() > 1)
            && let Some(next) = way.first()
        {
            let pace = if self.style.is_in_a_hurry() { Pace::Run } else { Pace::Walk };
            let is_on_his_way = matches!(&state.hero().going, Some(Going { heading: Heading::Point(_), .. }));

            // Two ways can be as long as each other. He keeps to the corner he has picked,
            // unless he gets no further.
            if is_on_his_way && state.hero().still_ticks < ticks(0.5) {
                return None;
            }

            return set_off(state, Going { heading: Heading::Point(*next), pace });
        }

        self.use_verb(state, content, verb)
    }

    /// Walks up to something, looks at it, and presses the button.
    fn use_verb(&self, state: &State, content: &Content, verb: &Verb) -> Option<Action> {
        if state.prompts(content).iter().any(|prompt| prompt.id == verb.id) {
            let id = Some(verb.id.clone());

            return Some(if verb.ticks == 0 { Action::Use(id) } else { Action::Hold(id) });
        }

        if state.distance(content, HERO, &verb.on)? > verb.reach {
            return self.travel(state, content, &verb.on);
        }

        stand_still(state).or_else(|| look(state, &verb.on))
    }

    /// Goes straight there if nothing solid is in the way, and otherwise by the
    /// path that begins and ends closest. Once he is on a path he goes as far as
    /// its next spot. If he turned off whenever the way looked clear, somebody
    /// standing there could send him to and fro for ever.
    fn travel(&self, state: &State, content: &Content, to: &str) -> Option<Action> {
        let place = content.place(state);
        let pace = if self.style.is_in_a_hurry() { Pace::Run } else { Pace::Walk };
        let (here, there) = (state.hero().at, state.locate(content, to)?);

        let is_straight = is_clear(content, state, here, there);

        if is_straight && state.hero().going.is_none() {
            return go(state, pace, to);
        }

        let mut best: Option<(f64, &String, bool)> = None;

        for (path, spots) in &place.paths {
            let spots: Vec<Vec3> = spots.iter().filter_map(|spot| Some(place.spots.get(spot)?.at)).collect();
            let to_it = spots.iter().fold(f64::INFINITY, |nearest, spot| nearest.min(spot.distance(here)));

            for (end, backwards) in [(spots.last(), false), (spots.first(), true)] {
                let detour = to_it + end?.distance(there);

                if best.is_none_or(|(least, ..)| detour < least) {
                    best = Some((detour, path, backwards));
                }
            }
        }

        let next = best.and_then(|(_, path, backwards)| spot_to_follow(state, content, path, backwards));
        let is_on_the_path = next.is_some_and(|next| {
            state.hero().going.as_ref().is_some_and(|going| going.heading == Heading::toward(next))
        });

        // The path only leads to where he is when he is at the end of it. From
        // there he steps round whoever is in the way.
        let is_at_the_end = next.and_then(|next| state.distance(content, HERO, next)).is_none_or(|far| far <= 1.0);

        let to = if is_at_the_end || (is_straight && !is_on_the_path) { to } else { next? };

        // Square on to a wall there is nothing to slide along.
        match round_the_wall(state, content, state.locate(content, to)?) {
            Some(corner) => set_off(state, Going { heading: Heading::Point(corner), pace }),
            None => go(state, pace, to),
        }
    }
}

/// Steps out of the way of somebody who has to get past. He waits for half a minute
/// first, and most of them have found a way round him by then.
fn step_aside(state: &State, content: &Content) -> Option<Action> {
    /// How close to him they are then, and how far he goes, in metres.
    const IN_THE_WAY: f64 = 0.6;
    const ASIDE: f64 = 1.0;

    let him = state.hero();

    let is_busy = him.going.is_some() || state.pressing.is_some() || state.is_held(content);

    if is_busy || him.still_ticks < ticks(30.0) {
        return None;
    }

    let is_held_up = |(who, person): &(&String, &Character)| {
        who.as_str() != HERO && person.going.is_some() && person.at.distance(him.at) < IN_THE_WAY
    };
    let (_, person) = state.cast.iter().find(is_held_up)?;
    let aside = him.at.along(person.at.direction_to(him.at)?, ASIDE);

    Some(Action::Go(Going { heading: Heading::Point(aside), pace: Pace::Walk }))
}

/// The nearest thing of a kind that he hasn't played with yet, and that nobody is
/// waiting for him to touch.
fn toy<'a>(state: &State, content: &'a Content, is_of_the_kind: impl Fn(&Verb) -> bool) -> Option<&'a Verb> {
    let here = state.hero().at;
    let is_held = state.is_held(content);
    let further = if is_held { 0.0 } else { DETOUR };
    let distance = |verb: &Verb| state.distance(content, HERO, &verb.on).unwrap_or(f64::INFINITY);
    // One stone at a time, or he would never throw any.
    let is_one_more = |verb: &Verb| verb.verb == "carry" && state.in_hand(HERO).is_some();
    // Lifting a leaf takes more care than this.
    let is_a_job = |verb: &Verb| verb.verb == "take" || verb.then.iter().any(|beat| matches!(beat, Beat::Quest { .. }));
    let is_going_round = matches!(&state.hero().going, Some(Going { heading: Heading::Point(_), .. }));
    // They would stop talking and wait for him.
    let is_too_far = |at: Vec3, reach: f64| match state.hold(content) {
        Hold::Near { who, metres } => {
            state.locate(content, who).is_none_or(|who| who.distance(at) > metres + reach - 1.0)
        }
        Hold::Free | Hold::Still => false,
    };

    content
        .verbs
        .iter()
        .filter(|verb| is_of_the_kind(verb))
        .filter(|verb| distance(verb) <= verb.reach + further && (verb.even_held || !is_held))
        .filter(|verb| {
            !is_a_job(verb) && !is_one_more(verb) && is_new(state, content, verb) && state.is_wanted(content, verb)
        })
        .filter(|verb| {
            state.locate(content, &verb.on).is_some_and(|at| {
                let is_by_it = here.distance(at) <= verb.reach;

                // Somewhere there has to be room to stand for it. The way there gets shorter
                // with every step, so he doesn't change his mind about it.
                !is_too_far(at, verb.reach)
                    && if verb.stances.is_some() || (is_going_round && !is_by_it) {
                        state.way_to_do(content, verb, 2.0 * DETOUR).is_some()
                    } else {
                        is_by_it || is_clear(content, state, here, at)
                    }
            })
        })
        .min_by(|one, other| distance(one).total_cmp(&distance(other)))
}

/// Which way to run to have the nearest thing over that gives. He goes out of his
/// way for one that nobody has touched. Into the others he only runs on his way past.
fn way_into_something(state: &State, content: &Content) -> Option<Vec3> {
    let here = state.hero().at;
    let is_going = state.hero().going.is_some();
    // What is stuck against a wall never gives. After a while he thinks of something
    // else, and a while later of this again.
    let is_in_the_mood = (state.tick / u64::from(ticks(AGAIN))).is_multiple_of(2);
    let is_inviting = |id: &str, far: f64| {
        let touched = state.things.get(id).map_or(0, |thing| thing.since.max(thing.slid.unwrap_or(0)));
        let is_forgotten = state.tick >= touched + u64::from(ticks(AGAIN));

        (far <= DETOUR && touched == 0) || (far <= IN_PASSING && is_going && is_forgotten)
    };
    let is_too_far = |at: Vec3| match state.hold(content) {
        Hold::Near { who, metres } => state.locate(content, who).is_none_or(|who| who.distance(at) > *metres),
        Hold::Free | Hold::Still => false,
    };
    let places = content.place(state).furniture.iter().filter_map(|furniture| {
        let at = Vec3 { z: here.z, ..state.locate(content, &furniture.id)? };
        let is_inviting = is_in_the_mood && is_inviting(&furniture.id, here.distance(at)) && !is_too_far(at);

        (is_inviting && is_clear(content, state, here, at)).then_some(at)
    });
    let nearest = places.min_by(|one, other| here.distance(*one).total_cmp(&here.distance(*other)))?;

    here.direction_to(nearest)
}

/// Whether he has never done it, or not to this one.
fn is_new(state: &State, content: &Content, verb: &Verb) -> bool {
    let times = state.hero().did.get(&verb.id).map_or(0, |times| *times as usize);
    let of_these = content.verbs.iter().filter(|other| other.id == verb.id).count();

    times == 0 || (times < of_these && !state.things.contains_key(&verb.on))
}

/// Whether he could make this true himself, once everything else is.
fn is_up_to_him(condition: &Condition) -> bool {
    condition.test().is_some_and(|test| match test {
        Test::Near { who, .. } | Test::Looking { who, .. } | Test::Still { who, .. } => who == HERO,
        _ => false,
    })
}

/// Asks to go somewhere, unless he is already on his way.
fn go(state: &State, pace: Pace, to: &str) -> Option<Action> {
    set_off(state, Going { heading: Heading::toward(to), pace })
}

fn set_off(state: &State, going: Going) -> Option<Action> {
    (state.hero().going.as_ref() != Some(&going)).then_some(Action::Go(going))
}

/// The corner to make for when he is up against a wall on his way somewhere: the
/// one that is the least out of his way.
fn round_the_wall(state: &State, content: &Content, to: Vec3) -> Option<Vec3> {
    /// How far off a wall is close enough to be in the way, how far from a
    /// corner to go round it, and how far one step goes, in metres.
    const AHEAD: f64 = 0.5;
    const ROOM: f64 = 0.45;
    const STEP: f64 = 0.1;

    let here = state.hero().at;
    let ahead = here.along(here.direction_to(to)?, AHEAD.min(here.distance(to)));
    let walls = || {
        let obstacles = content.place(state).obstacles.iter();
        obstacles.filter(|obstacle| obstacle.post().is_none() && obstacle.is_in_the_way_of(state.hero()))
    };
    let wall = walls().find(|wall| !wall.water && wall.shape.is_between(here, ahead, 0.0))?;
    let far = |corner: &Vec3| here.distance(*corner) + corner.distance(to);
    let corners = wall.shape.off_its_corners(ROOM).into_iter();
    // Between the wall and somebody beside him there is only one way out.
    let is_hemmed_in = |corner: &Vec3| {
        let shapes = content.place(state).obstacles.iter().map(|obstacle| &obstacle.shape);
        let next = here.direction_to(*corner).map_or(here, |way| here.along(way, STEP));
        let next = settle(next, shapes, content.place(state).size);
        let body = |who: &str| content.cast.get(who).map_or(0.0, |entry| entry.body);

        state.cast.iter().any(|(who, person)| {
            let apart = next.distance(person.at);

            who != HERO && apart < body(who) + body(HERO) && apart < here.distance(person.at)
        })
    };

    corners
        .filter(|corner| !walls().any(|wall| wall.shape.is_between(here, *corner, 0.0)))
        .filter(|corner| !is_hemmed_in(corner))
        .min_by(|one, other| far(one).total_cmp(&far(other)))
}

/// Looks at something, unless he already is.
fn look(state: &State, at: &str) -> Option<Action> {
    let look = Heading::toward(at);

    (state.hero().look.as_ref() != Some(&look)).then_some(Action::Look(look))
}

fn stand_still(state: &State) -> Option<Action> {
    state.hero().going.is_some().then_some(Action::Stop)
}

fn follow(state: &State, content: &Content, path: &str, backwards: bool, pace: Pace) -> Option<Action> {
    go(state, pace, spot_to_follow(state, content, path, backwards)?)
}

/// The spot to walk to now, to get along a path from wherever he is.
fn spot_to_follow<'a>(state: &State, content: &'a Content, path: &str, backwards: bool) -> Option<&'a str> {
    let next = next_on_path(state, content, path, backwards)?;

    Some(way_to(state, content, next).unwrap_or(next))
}

/// The spot to go by when something solid is between him and the one he wants:
/// next to it on any path, with nothing in the way before it or after it.
fn way_to<'a>(state: &State, content: &'a Content, to: &str) -> Option<&'a str> {
    let place = content.place(state);
    let (here, there) = (state.hero().at, place.spots.get(to)?.at);

    if is_clear(content, state, here, there) {
        return None;
    }

    let beside = place.paths.values().flat_map(|spots| spots.windows(2)).filter_map(|pair| match pair {
        [one, other] if one == to => Some(other),
        [one, other] if other == to => Some(one),
        _ => None,
    });
    let on_the_way = beside.filter_map(|id| {
        let at = place.spots.get(id)?.at;
        let is_open = is_clear(content, state, here, at) && is_clear(content, state, at, there);

        is_open.then(|| (here.distance(at) + at.distance(there), id.as_str()))
    });

    on_the_way.min_by(|one, other| one.0.total_cmp(&other.0)).map(|(_, id)| id)
}

/// The next spot along a path, from wherever he is.
fn next_on_path<'a>(state: &State, content: &'a Content, path: &str, backwards: bool) -> Option<&'a str> {
    let mut spots: Vec<&str> = content.place(state).paths.get(path)?.iter().map(String::as_str).collect();

    if backwards {
        spots.reverse();
    }

    let distance = |spot: &str| state.distance(content, HERO, spot).unwrap_or(f64::INFINITY);
    let nearest = (0..spots.len()).min_by(|one, other| distance(spots[*one]).total_cmp(&distance(spots[*other])))?;
    let Some(next) = spots.get(nearest + 1) else {
        return Some(spots[nearest]);
    };

    // On to the next once he is as good as at this one, or already past it:
    // closer to the next than the two spots are to each other, with nothing in
    // between.
    let at = |spot: &str| content.place(state).spots.get(spot).map(|spot| spot.at);
    let gap = at(spots[nearest])?.distance(at(next)?);
    let is_past_it = distance(next) <= gap && is_clear(content, state, state.hero().at, at(next)?);
    let is_done_here = distance(spots[nearest]) <= 1.0 || is_past_it;

    Some(if is_done_here { next } else { spots[nearest] })
}

/// Whether he could walk from here to there in a straight line. The last metre
/// doesn't count: what he is walking to may well be on a wall.
fn is_clear(content: &Content, state: &State, from: Vec3, to: Vec3) -> bool {
    let Some(direction) = from.direction_to(to) else {
        return true;
    };

    let nearly = from.along(direction, (from.distance(to) - 1.0).max(0.0));
    // Going round somebody moves the line. He doesn't change his mind for that,
    // as long as nothing cuts it: he slides round the corner of a wall.
    let is_on_his_way = match &state.hero().going {
        Some(Going { heading: Heading::Toward(id), .. }) => state.locate(content, id) == Some(to),
        _ => false,
    };
    let room = if is_on_his_way { 0.0 } else { ELBOW_ROOM };

    // He goes round a post without having to think about it.
    let is_walled = content.place(state).obstacles.iter().any(|obstacle| {
        obstacle.post().is_none()
            && obstacle.is_in_the_way_of(state.hero())
            && obstacle.shape.is_between(from, nearly, room)
            // What he is going to is not in the way of itself, however long it is.
            && !obstacle.shape.is_between(to, to, 0.0)
    });
    // Somebody who stands between two posts leaves no way through.
    let is_in_the_way = |(who, person): (&String, &Character)| {
        who != HERO
            && person.going.is_none()
            && person.at.z == from.z
            && person.at != to
            && content.cast.get(who).is_some_and(|entry| {
                let body = Shape::Circle { centre: [person.at.x, person.at.y], radius: entry.body };

                body.is_between(from, nearly, room)
            })
    };

    !is_walled && !state.cast.iter().any(is_in_the_way)
}
