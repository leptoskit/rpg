//! Somebody goes over to a thing and puts it right.
//!
//! A `[[change]]` with a `by` is done by a person, and a person has to be there
//! to do it. Once it is due, they look for a way to the thing, walk there, put it
//! right when they can reach it, and go back to where they were. Their order
//! stands all the while: this is what somebody does between two things that the
//! story asks of them, and the story always comes first.

use serde::{Deserialize, Serialize};

use crate::change::Change;
use crate::geometry::BODY_RADIUS;
use crate::step::BESIDE;
use crate::{Character, Content, Event, Going, HERO, Heading, Obstacle, Pace, Pose, State, Vec3, ticks};

/// How long they have stood still before they look about them, in seconds.
const SETTLES: f64 = 3.0;

/// How long somebody tries to get to it before they give up, in seconds.
const TRIES: f64 = 30.0;

/// How often they look for a better way, in seconds. Something may have got into
/// the one they know.
const LOOKS_AGAIN: f64 = 5.0;

/// How long they are at it before it moves, or moves again, in seconds.
const BENDS: f64 = 1.0;

/// How long they stay to see whether it stands, in seconds.
const STAYS: f64 = 1.5;

/// How long they leave it alone after it came to nothing, in seconds.
const RESTS: f64 = 30.0;

/// How much closer than they have to be they try to stand, in metres.
const CLOSER: f64 = 0.1;

/// How close to a point they look for a way to, in metres. The rest is one step.
const BESIDE_IT: f64 = 0.3;

/// Somebody is putting something right.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Mending {
    /// The thing.
    pub on: String,
    /// Where they stood before, and go back to.
    pub from: Vec3,
    /// The points they still have to walk to, in order.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub route: Vec<Vec3>,
    /// How far they have got.
    pub leg: Leg,
    /// For how long they have been at this part of it.
    #[serde(default)]
    pub ticks: u32,
}

/// The parts of putting something right.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Leg {
    /// On the way to it, or bending down to it.
    There,
    /// It is done, or it came to nothing. They stay for a moment, and go back.
    Back,
    /// It came to nothing, and they are back, or there is no way to it. They don't
    /// try again yet.
    Rests,
}

impl State {
    /// It is time that somebody did this. They set off if they have nothing else to do.
    pub(crate) fn send_to_mend(&mut self, content: &Content, who: &str, change: &Change) {
        let is_ready = |person: &Character| person.mending.is_none() && person.still_ticks >= ticks(SETTLES);

        if !self.cast.get(who).is_some_and(is_ready) || !self.is_free_to_mend(content, who) {
            return;
        }

        let way = self.way_to_reach(content, who, &change.on);
        let leg = if way.is_some() { Leg::There } else { Leg::Rests };

        if let Some(person) = self.cast.get_mut(who) {
            let (on, from, route) = (change.on.clone(), person.at, way.unwrap_or_default());

            person.mending = Some(Mending { on, from, route, leg, ticks: 0 });
        }
    }

    /// Whether somebody has their hands free, and is not needed where they are.
    fn is_free_to_mend(&self, content: &Content, who: &str) -> bool {
        let Some(person) = self.cast.get(who) else {
            return false;
        };
        let is_idle = person.order.as_ref().is_none_or(|order| {
            // He can put down what he is carving. He can't get up from a meal.
            let can_stop = matches!(order.pose, None | Some(Pose::Carve));

            can_stop && order.route.is_empty() && order.follow.is_none() && order.carries.is_none()
        });
        let has_free_hands = person.carrying.is_empty() && self.in_hand(who).is_none();
        let mut seats = content.place(self).obstacles.iter().filter(|obstacle| !obstacle.seats.is_empty());
        let is_seated =
            person.sits_on.is_some() || seats.any(|seat| seat.shape.is_between(person.at, person.at, BODY_RADIUS));

        who != HERO && self.scene.is_none() && is_idle && has_free_hands && !is_seated && person.at.z <= 0.0
    }

    /// What somebody is on their way to put right.
    pub(crate) fn is_off_to(&self, who: &str) -> Option<&str> {
        let mending = self.cast.get(who)?.mending.as_ref()?;

        (mending.leg == Leg::There).then_some(mending.on.as_str())
    }

    /// Where somebody who is putting something right goes now. `None` when they
    /// aren't, and `Some(None)` when they go on with what they are doing.
    pub(crate) fn go_and_mend(person: &Character) -> Option<Option<Going>> {
        let mending = person.mending.as_ref().filter(|mending| mending.leg != Leg::Rests)?;
        let Some(next) = mending.route.first().filter(|_| !person.is_waiting()) else {
            return Some(None);
        };
        let pace = person.order.as_ref().filter(|_| person.is_sent_away()).map_or(Pace::Walk, |order| order.pace);
        let going = Going { heading: Heading::Point(*next), pace };

        Some((person.going.as_ref() != Some(&going)).then_some(going))
    }

    /// Another tick of going there, doing it, or going back.
    pub(crate) fn mend(&mut self, content: &Content, events: &mut Vec<Event>) {
        let menders = self.cast.iter().filter_map(|(who, person)| Some((who.clone(), person.mending.clone()?)));

        for (who, mending) in menders.collect::<Vec<_>>() {
            // They have got to the next point of it.
            if let Some(person) = self.cast.get_mut(&who)
                && person.going.is_none()
                && !person.is_waiting()
                && let Some(mending) = person.mending.as_mut().filter(|mending| !mending.route.is_empty())
            {
                mending.route.remove(0);
            }

            // Another change can wait for the same thing, so it is looked up each time.
            let change = content
                .changes
                .iter()
                .find(|one| one.on == mending.on && one.by.as_ref() == Some(&who) && self.is_due(content, one));

            match mending.leg {
                Leg::There => match change.filter(|_| self.is_free_to_mend(content, &who)) {
                    Some(change) if mending.ticks < ticks(TRIES) => {
                        self.put_right(content, &who, mending.ticks, change, events);
                    }
                    _ => self.turn_back(content, &who),
                },
                Leg::Back => self.come_back(content, &who, change.is_some()),
                Leg::Rests if mending.ticks >= ticks(RESTS) => self.set_mending(&who, None),
                Leg::Rests => {}
            }

            if let Some(now) = self.cast.get_mut(&who).and_then(|person| person.mending.as_mut())
                && now.leg == mending.leg
            {
                now.ticks += 1;
            }
        }
    }

    /// Goes on to it, or does it if that is done. What has gone a long way is brought
    /// back a pull at a time.
    fn put_right(&mut self, content: &Content, who: &str, waited: u32, change: &Change, events: &mut Vec<Event>) {
        let Some(person) = self.cast.get_mut(who) else {
            return;
        };

        person.look = Some(Heading::toward(&change.on));

        let is_there = person.mending.as_ref().is_some_and(|mending| mending.route.is_empty());

        if is_there && self.is_at_hand(content, who, &change.on) {
            if waited >= ticks(BENDS) {
                self.take_hold(content, who, change, events);
            }
        } else if is_there || (waited > 0 && waited.is_multiple_of(ticks(LOOKS_AGAIN))) {
            // It may be somewhere else by now.
            match self.way_to_reach(content, who, &change.on) {
                Some(way) => self.set_route(who, way),
                None => self.turn_back(content, who),
            }
        }
    }

    fn take_hold(&mut self, content: &Content, who: &str, change: &Change, events: &mut Vec<Event>) {
        let Some(home) = change.at.filter(|home| self.is_far_from(content, &change.on, *home)) else {
            self.do_change(content, change, events);
            self.turn_back(content, who);

            return;
        };

        if self.pull_towards(content, &change.on, home, who, events) {
            // That was one. Then they bend down again.
            self.set_mending(who, Some((Leg::There, 0)));
        } else {
            self.turn_back(content, who);
        }
    }

    /// How to get to where they can take hold of it.
    fn way_to_reach(&self, content: &Content, who: &str, id: &str) -> Option<Vec<Vec3>> {
        let it = self.locate(content, id)?;

        self.way_to(content, who, it, |at| at.distance(it) <= BESIDE - CLOSER && self.is_clear(content, at, it))
    }

    /// Whether somebody is close enough to take hold of it, with no wall between.
    fn is_at_hand(&self, content: &Content, who: &str, id: &str) -> bool {
        let (Some(person), Some(at)) = (self.cast.get(who), self.locate(content, id)) else {
            return false;
        };

        person.at.distance(at) <= BESIDE && self.is_clear(content, person.at, at)
    }

    /// Whether there is no wall between two points.
    fn is_clear(&self, content: &Content, from: Vec3, to: Vec3) -> bool {
        // Nobody is stopped from reaching round a post.
        let is_post = |obstacle: &Obstacle| obstacle.circle().is_some_and(|post| post.radius < BODY_RADIUS);
        let mut walls = content.place(self).obstacles.iter().filter(|obstacle| !is_post(obstacle));

        !walls.any(|wall| wall.shape.is_between(from, to, 0.0))
    }

    /// They stop where they are, and go back in a moment.
    fn turn_back(&mut self, content: &Content, who: &str) {
        let way = self.way_back(content, who);

        if let Some(person) = self.cast.get_mut(who) {
            person.going = None;
        }

        self.set_mending(who, Some((Leg::Back, 0)));
        self.set_route(who, way);
    }

    /// Somebody has just been told something else. If they are off to put something
    /// right, they go to where that has to be done, or back to where they stood.
    pub(crate) fn hear_while_mending(&mut self, content: &Content, who: &str) {
        let mending = self.cast.get(who).and_then(|person| person.mending.as_ref());

        if mending.is_some_and(|mending| mending.leg != Leg::Rests) {
            self.turn_back(content, who);
        }
    }

    /// The way to where they stood, or to where the story wants them by now.
    fn way_back(&self, content: &Content, who: &str) -> Vec<Vec3> {
        let Some(person) = self.cast.get(who) else {
            return Vec::new();
        };
        let from = person.mending.as_ref().map_or(person.at, |mending| mending.from);
        let next = person.order.as_ref().and_then(|order| content.place(self).spots.get(order.route.first()?));
        let way_to = |to: Vec3| {
            let mut way = self.way_to(content, who, to, |at| at.distance(to) <= BESIDE_IT)?;
            way.push(to);

            Some(way)
        };

        // Something may stand where they stood. They get as close to it as they can.
        next.and_then(|next| way_to(next.at)).or_else(|| way_to(from)).unwrap_or_else(|| vec![from])
    }

    /// Goes on back, and takes up where they left off once they are there.
    fn come_back(&mut self, content: &Content, who: &str, is_still_due: bool) {
        let Some(person) = self.cast.get_mut(who) else {
            return;
        };
        let Some(mending) = person.mending.as_ref().filter(|_| !person.is_waiting()) else {
            return;
        };

        if mending.route.is_empty() {
            let rests = is_still_due && !person.is_sent_away();

            person.look_when_there();
            self.set_mending(who, rests.then_some((Leg::Rests, 0)));

            return;
        }

        let looks_again = mending.ticks > 0 && mending.ticks.is_multiple_of(ticks(LOOKS_AGAIN));
        // They look where they go.
        person.look = None;

        if looks_again {
            let way = self.way_back(content, who);
            self.set_route(who, way);
        }
    }

    fn set_route(&mut self, who: &str, route: Vec<Vec3>) {
        if let Some(mending) = self.cast.get_mut(who).and_then(|person| person.mending.as_mut()) {
            mending.route = route;
        }
    }

    fn set_mending(&mut self, who: &str, to: Option<(Leg, u32)>) {
        if let Some(person) = self.cast.get_mut(who) {
            person.mending = person.mending.take().zip(to).map(|(now, (leg, ticks))| Mending { leg, ticks, ..now });
        }
    }
}

impl Character {
    /// Whether their order is to be somewhere else.
    fn is_sent_away(&self) -> bool {
        self.order.as_ref().is_some_and(|order| !order.route.is_empty() || order.follow.is_some())
    }

    /// Whether they stay for a moment before they go back. The story doesn't wait for that.
    fn is_waiting(&self) -> bool {
        let stays = |mending: &Mending| mending.leg == Leg::Back && mending.ticks < ticks(STAYS);

        self.mending.as_ref().is_some_and(stays) && !self.is_sent_away()
    }
}
