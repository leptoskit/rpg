//! Somebody goes over to a thing and puts it right.
//!
//! A `[[change]]` with a `by` is done by a person, and a person has to be there
//! to do it. Once it is due, they walk to the thing, put it right when they can
//! reach it, and go back the way they came. Their order stands all the while:
//! this is what somebody does between two things that the story asks of them, and
//! the story always comes first.

use serde::{Deserialize, Serialize};

use crate::change::Change;
use crate::geometry::BODY_RADIUS;
use crate::step::BESIDE;
use crate::{Character, Content, Event, Going, HERO, Heading, Obstacle, Pace, Pose, State, Vec3, ticks};

/// How long they have stood still before they look about them, in seconds.
const SETTLES: f64 = 3.0;

/// How long somebody tries to get to it before they give up, in seconds.
const TRIES: f64 = 20.0;

/// How long they are at it before it moves, or moves again, in seconds.
const BENDS: f64 = 1.0;

/// How long they stay to see whether it stands, in seconds.
const STAYS: f64 = 1.5;

/// How long they leave it alone after it came to nothing, in seconds.
const RESTS: f64 = 30.0;

/// How far they go before they remember another point of their way, in metres.
const REMEMBERS: f64 = 1.0;

/// How much room they want on both sides before they cut a corner, in metres. It
/// is a little less than they take up, for somebody who is right beside a wall.
const ROOM: f64 = BODY_RADIUS - 0.01;

/// Somebody is putting something right.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Mending {
    /// The thing.
    pub on: String,
    /// The way they came, from where they stood before. Nobody can lose their way
    /// back to where the story expects them, whatever they have walked round.
    pub way: Vec<Vec3>,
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
    /// It came to nothing, and they are back. They don't try again yet.
    Rests,
}

impl State {
    /// It is time that somebody did this. They set off if they have nothing else to do.
    pub(crate) fn send_to_mend(&mut self, content: &Content, who: &str, change: &Change) {
        let is_ready = |person: &Character| person.mending.is_none() && person.still_ticks >= ticks(SETTLES);

        if !self.cast.get(who).is_some_and(is_ready) || !self.is_free_to_mend(content, who) {
            return;
        }

        if let Some(person) = self.cast.get_mut(who) {
            person.mending = Some(Mending { on: change.on.clone(), way: vec![person.at], leg: Leg::There, ticks: 0 });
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
    pub(crate) fn go_and_mend(&self, content: &Content, who: &str, person: &Character) -> Option<Option<Going>> {
        let mending = person.mending.as_ref().filter(|mending| mending.leg != Leg::Rests)?;
        let is_near = || self.distance(content, who, &mending.on).is_none_or(|distance| distance <= BESIDE);
        let heading = match mending.leg {
            Leg::There if !is_near() => Heading::toward(&mending.on),
            Leg::Back if mending.ticks >= ticks(STAYS) || person.is_sent_away() => Heading::Point(*mending.way.last()?),
            _ => return Some(None),
        };
        let pace = person.order.as_ref().filter(|_| person.is_sent_away()).map_or(Pace::Walk, |order| order.pace);
        let going = Going { heading, pace };

        Some((person.going.as_ref() != Some(&going)).then_some(going))
    }

    /// Another tick of going there, doing it, or going back.
    pub(crate) fn mend(&mut self, content: &Content, events: &mut Vec<Event>) {
        let menders = self.cast.iter().filter_map(|(who, person)| Some((who.clone(), person.mending.clone()?)));

        for (who, mending) in menders.collect::<Vec<_>>() {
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
                    _ => self.turn_back(&who),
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

    /// Does it, if it can be reached from here. What has gone a long way is brought
    /// back a pull at a time.
    fn put_right(&mut self, content: &Content, who: &str, waited: u32, change: &Change, events: &mut Vec<Event>) {
        if let Some(person) = self.cast.get_mut(who) {
            person.look = Some(Heading::toward(&change.on));

            if let Some(mending) = &mut person.mending
                && mending.way.last().is_none_or(|last| last.distance(person.at) >= REMEMBERS)
            {
                mending.way.push(person.at);
            }
        }

        if waited < ticks(BENDS) || !self.is_at_hand(content, who, &change.on) {
            return;
        }

        if let Some(home) = change.at
            && self.is_far_from(content, &change.on, home)
        {
            if self.pull_towards(content, &change.on, home, who, events) {
                // That was one. Then they bend down again.
                self.set_mending(who, Some((Leg::There, 0)));
            } else {
                self.turn_back(who);
            }

            return;
        }

        self.do_change(content, change, events);
        self.turn_back(who);
    }

    /// Whether somebody is close enough to take hold of it, with no wall between.
    fn is_at_hand(&self, content: &Content, who: &str, id: &str) -> bool {
        let (Some(person), Some(at)) = (self.cast.get(who), self.locate(content, id)) else {
            return false;
        };

        person.at.distance(at) <= BESIDE && self.is_clear(content, person.at, at, 0.0)
    }

    /// Whether there is no wall on a straight line, with this much room beside it.
    fn is_clear(&self, content: &Content, from: Vec3, to: Vec3, room: f64) -> bool {
        // Nobody is stopped by a post. They reach and walk round it.
        let is_post = |obstacle: &Obstacle| obstacle.circle().is_some_and(|post| post.radius < BODY_RADIUS);
        let mut walls = content.place(self).obstacles.iter().filter(|obstacle| !is_post(obstacle));

        !walls.any(|wall| wall.shape.is_between(from, to, room))
    }

    /// They stop where they are, and go back in a moment.
    fn turn_back(&mut self, who: &str) {
        if let Some(person) = self.cast.get_mut(who) {
            person.going = None;
        }

        self.set_mending(who, Some((Leg::Back, 0)));
    }

    /// Another step of the way they came, and they take up where they left off.
    fn come_back(&mut self, content: &Content, who: &str, is_still_due: bool) {
        let Some(person) = self.cast.get(who) else {
            return;
        };
        let Some(Mending { mut way, ticks: waited, .. }) = person.mending.clone() else {
            return;
        };
        let (at, is_sent_away) = (person.at, person.is_sent_away());

        if waited < ticks(STAYS) && !is_sent_away {
            return;
        }

        // They have got to the last point of it.
        if person.going.is_none() && waited > 0 {
            way.pop();
        }

        // From here they can see one that they came by earlier.
        if let Some(seen) = way.iter().position(|point| self.is_clear(content, at, *point, ROOM)) {
            way.truncate(seen + 1);
        }

        let is_in_view = way.len() == 1 && self.is_clear(content, at, way[0], ROOM);
        let is_back = way.is_empty() || (is_sent_away && is_in_view);
        let Some(person) = self.cast.get_mut(who) else {
            return;
        };

        if !is_back {
            // They look where they go.
            person.look = None;
            person.mending.iter_mut().for_each(|mending| mending.way.clone_from(&way));

            return;
        }

        person.going = None;
        person.look_when_there();
        self.set_mending(who, (is_still_due && !is_sent_away).then_some((Leg::Rests, 0)));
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
}
