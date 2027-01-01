//! A moment of the game in a file. A saved game is one of these too.

use std::collections::BTreeSet;

use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::content::{Problem, Problems};
use crate::geometry::settle;
use crate::{Action, Content, Event, HERO, Happened, Heading, Plants, State, Vec3};

/// The version of the format this crate reads and writes. Raise it when an old
/// file would be misread, and teach [`Scenario::parse`] to bring old ones up.
///
/// In version 1 the Landing was laid out for an older model, with its shore, its
/// log and its canoes in other places. In version 2 nothing could lie on its side,
/// and what was tipped out only said so.
pub const VERSION: u32 = 3;

/// What is in a scenario file.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Scenario {
    /// The version of the format.
    pub version: u32,
    /// A few words for a list.
    pub title: String,
    /// What it is good for.
    #[serde(default)]
    pub about: String,
    /// The moment itself.
    pub state: State,
    /// How it got here since it was started. Not part of the state's hash.
    #[serde(default)]
    pub history: History,
}

/// What was done and what came of it, since a scenario was started.
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct History {
    /// What the player did.
    pub actions: Vec<Recorded>,
    /// What happened.
    pub events: Vec<Happened>,
}

/// An action, and the tick it was done on.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Recorded {
    /// The tick.
    pub tick: u64,
    /// The action.
    #[serde(rename = "do")]
    pub action: Action,
}

/// Enough to do it all again: play this from the same scenario and you get the
/// same state.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Recording {
    /// The tick to stop at.
    pub until_tick: u64,
    /// What to do, in order.
    pub actions: Vec<Recorded>,
}

impl Scenario {
    /// Reads and checks a scenario.
    ///
    /// `file` is only used in error messages.
    ///
    /// # Errors
    ///
    /// Every problem found, each with the file and the id it is about.
    pub fn parse(file: &str, text: &str, content: &Content) -> Result<Self, Problems> {
        let problem =
            |at: Option<&str>, problem: String| Problem { file: file.to_owned(), at: at.map(str::to_owned), problem };
        let one = |text: String| Problems(vec![problem(None, text)]);

        let mut json: Value = serde_json::from_str(text).map_err(|error| one(error.to_string()))?;
        let version = json.get("version").and_then(Value::as_u64);

        if version.is_none_or(|version| !(1..=u64::from(VERSION)).contains(&version)) {
            let found = version.map_or("has no version".to_owned(), |found| format!("is version {found}"));

            return Err(one(format!("this file {found}, and this build reads version 1 to {VERSION}")));
        }

        find_named_spots(&mut json, content).map_err(|(who, text)| Problems(vec![problem(Some(&who), text)]))?;

        let mut scenario: Self = serde_json::from_value(json).map_err(|error| one(error.to_string()))?;

        if version == Some(1) {
            scenario.state.move_to_the_new_landing(content);
        }

        scenario.version = VERSION;

        let problems: Vec<Problem> =
            scenario.state.check(content).into_iter().map(|(at, text)| problem(Some(&at), text)).collect();

        if !problems.is_empty() {
            return Err(Problems(problems));
        }

        scenario.state.fill_in(content);

        Ok(scenario)
    }

    /// The file for this moment.
    ///
    /// # Panics
    ///
    /// Never: a scenario is plain data, and plain data always has a JSON form.
    #[must_use]
    pub fn to_json(&self) -> String {
        serde_json::to_string_pretty(self).expect("a scenario is plain data")
    }

    /// Moves on by one tick, and writes down what was done and what happened.
    pub fn step(&mut self, content: &Content, action: Option<&Action>) -> Vec<Event> {
        let tick = self.state.tick;
        let events = self.state.step(content, action.map_or(&[], std::slice::from_ref));

        self.history.actions.extend(action.map(|action| Recorded { tick, action: action.clone() }));
        self.history.events.extend(events.iter().map(|event| Happened { tick, event: event.clone() }));

        events
    }

    /// Does something. If it was to hurry past a line, runs on to the end of it.
    pub fn act(&mut self, content: &Content, action: &Action) -> Vec<Event> {
        let mut events = self.step(content, Some(action));

        while self.state.is_hurrying() {
            events.extend(self.step(content, None));
        }

        events
    }

    /// What to replay to get here again.
    #[must_use]
    pub fn recording(&self) -> Recording {
        Recording { until_tick: self.state.tick, actions: self.history.actions.clone() }
    }

    /// Does everything in a recording, each action on its own tick.
    ///
    /// # Errors
    ///
    /// Stops at the first action that is refused, or that is in the past: the
    /// recording was not made from this scenario, or the content has changed.
    pub fn replay(&mut self, content: &Content, recording: &Recording) -> Result<(), String> {
        let mut actions = recording.actions.iter().peekable();

        while self.state.tick < recording.until_tick {
            let tick = self.state.tick;
            let action = actions.next_if(|next| next.tick <= tick);

            if let Some(late) = action.filter(|action| action.tick < tick) {
                return Err(format!("tick {}: \"{}\" should already have been done", late.tick, late.action));
            }

            let events = self.step(content, action.map(|recorded| &recorded.action));

            if let Some(Event::Refused { action, why }) = events.first() {
                return Err(format!("tick {tick}: \"{action}\" was refused: {why}"));
            }
        }

        match actions.next() {
            Some(left) => Err(format!("tick {}: \"{}\" comes after the end of the recording", left.tick, left.action)),
            None => Ok(()),
        }
    }
}

/// Lets a scenario say `"at": "spring_edge"` in place of numbers, so that it
/// still makes sense after a writer moves the spring.
fn find_named_spots(json: &mut Value, content: &Content) -> Result<(), (String, String)> {
    let place = json.pointer("/state/place").and_then(Value::as_str).and_then(|id| content.places.get(id));
    let cast = json.pointer_mut("/state/cast").and_then(Value::as_object_mut);

    let (Some(place), Some(cast)) = (place, cast) else {
        return Ok(());
    };

    for (who, person) in cast {
        let Some(at) = person.get_mut("at") else {
            continue;
        };

        let Some(name) = at.as_str() else {
            continue;
        };

        let Some(spot) = place.spots.get(name) else {
            return Err((who.clone(), format!("there is no spot or landmark called \"{name}\"")));
        };

        *at = serde_json::json!(<[f64; 3]>::from(spot.at));
    }

    Ok(())
}

impl State {
    /// Brings a game up from version 1. Whoever is in the water now steps out of
    /// it, whoever sits on something goes with it, and a thing that was in a state
    /// it no longer has is as it was at first.
    fn move_to_the_new_landing(&mut self, content: &Content) {
        let Some(place) = content.places.get(&self.place) else {
            return;
        };

        self.things.retain(|id, thing| thing.is.as_ref().is_none_or(|how| content.check_how(id, how).is_ok()));

        for person in self.cast.values_mut() {
            let seat = person.sits_on.as_ref().and_then(|seat| place.things.get(seat));

            if let Some(seat) = seat {
                person.at = Vec3::new(seat.at.x, seat.at.y, person.at.z);
            } else if person.at.z <= 0.0 {
                person.at = settle(person.at, place.obstacles.iter().map(|obstacle| &obstacle.shape), place.size);
            }
        }
    }

    /// Adds what a hand-written scenario may leave out.
    fn fill_in(&mut self, content: &Content) {
        for (id, patch) in &content.place(self).patches {
            self.plants.entry(id.clone()).or_insert_with(|| Plants::open(patch.leaves.len()));
        }

        let whole = self.now_playing(content).map_or(0, |(scene, at)| scene.beats[at].ticks());

        if let Some(playing) = self.scene.as_mut().filter(|playing| playing.ticks_left == 0) {
            playing.ticks_left = whole;
        }

        // What is said to be over lies on its side, away from him.
        for furniture in &content.place(self).furniture {
            let at = self.things.get(&furniture.id).and_then(|thing| thing.at).unwrap_or(furniture.at);
            let way = self.away_from(HERO, at);

            if let Some(thing) = self.things.get_mut(&furniture.id)
                && thing.is.as_ref() == Some(&furniture.over)
            {
                thing.over = thing.over.or(Some(way));
            }
        }

        // So that they are already looking where the file says, before the first
        // tick. In a saved game they are, and this changes nothing.
        self.turn_heads(content);
    }

    /// Everything here that the content does not know, with what it is about.
    fn check(&self, content: &Content) -> Vec<(String, String)> {
        let mut problems = Vec::new();
        let mut check = |at: &str, result: Result<(), String>| {
            problems.extend(result.err().map(|problem| (at.to_owned(), problem)));
        };

        let Some(place) = content.places.get(&self.place) else {
            check("place", Err(format!("there is no map called \"{}\"", self.place)));
            return problems;
        };

        if !self.cast.contains_key(HERO) {
            check("cast", Err(format!("there is no \"{HERO}\", so there is nobody to play")));
        }

        for (who, person) in &self.cast {
            check(who, content.check_person(who));

            let headings = [person.look.as_ref(), person.going.as_ref().map(|going| &going.heading)];

            for heading in headings.into_iter().flatten() {
                if let Heading::Toward(id) = heading {
                    check(who, content.check_findable(id));
                }
            }

            for carried in &person.carrying {
                check(who, content.check_item(&carried.item));
            }

            check(who, person.order.as_ref().map_or(Ok(()), |order| content.check_order(order)));
            check(who, person.sits_on.as_ref().map_or(Ok(()), |seat| content.check_findable(seat)));

            check(who, person.mending.as_ref().map_or(Ok(()), |mending| content.check_findable(&mending.on)));

            let route = person.order.iter().flat_map(|order| &order.route);

            for spot in route.chain(&person.grazes_at) {
                check(who, content.check_spot(spot));
            }

            let is_in = |obstacle: &&crate::Obstacle| {
                person.at.z <= 0.0 && obstacle.is_in_the_way_of(person) && obstacle.shape.contains(person.at)
            };

            if let Some(wall) = place.obstacles.iter().find(is_in) {
                check(who, Err(format!("is standing inside {}", wall.name)));
            }
        }

        for (id, plants) in &self.plants {
            let growing = place.patches.get(id).map(|patch| patch.leaves.len());

            if growing != Some(plants.leaves.len()) {
                let grows = growing.map_or("there is no such patch".to_owned(), |count| format!("the map has {count}"));
                check(id, Err(format!("has {} leaves here, but {grows}", plants.leaves.len())));
            }
        }

        for (id, thing) in &self.things {
            check(id, content.check_findable(id));
            check(id, thing.is.as_ref().map_or(Ok(()), |how| content.check_how(id, how)));
            check(id, thing.held_by.as_ref().map_or(Ok(()), |who| content.check_person(who)));

            let is_over = place.furniture(id).is_some_and(|furniture| thing.is.as_ref() == Some(&furniture.over));

            if (thing.over.is_some() || thing.falling.is_some()) && !is_over {
                check(id, Err("lies on its side, and isn't in the state that says so".to_owned()));
            }
        }

        for (quest, step) in &self.quests {
            check(quest, content.check_step(quest, step));
        }

        if let Some(pressing) = &self.pressing {
            let verb = content.verb(&pressing.verb, pressing.on.as_deref());

            check("pressing", content.check_verb_id(&pressing.verb));
            check("pressing", pressing.approach.as_ref().map_or(Ok(()), |approach| approach.check(verb)));
        }

        if let Some(copying) = &self.copying {
            check("copying", content.check_person(&copying.who));
            check("copying", content.check_verb_id(&copying.verb));
        }

        check_all(&self.flags, |flag| content.check_flag(flag), &mut check);
        check_all(&self.scenes_done, |scene| content.check_scene(scene), &mut check);

        if let Some(playing) = &self.scene {
            let is_lost = content.scene(&playing.scene).is_some_and(|scene| scene.find(&playing.at).is_none());

            check(&playing.scene, content.check_scene(&playing.scene));

            if is_lost {
                check(&playing.scene, Err(format!("has no line or choice called \"{}\"", playing.at)));
            }
        }

        problems
    }
}

fn check_all(
    ids: &BTreeSet<String>,
    is_known: impl Fn(&str) -> Result<(), String>,
    check: &mut impl FnMut(&str, Result<(), String>),
) {
    for id in ids {
        check(id, is_known(id));
    }
}
