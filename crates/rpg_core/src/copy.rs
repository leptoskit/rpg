//! Whoever follows him wants to do what he just did.
//!
//! It is one rule for everything. A verb's entry can say how it goes when a
//! follower does it, under `copied`, and nothing else in the content or the code
//! mentions it. She watches him, waits for a moment when nobody is speaking,
//! goes to where he stood and does it her way. By then the hen may have flown,
//! and the pod may have rolled off, and she does it all the same. If he goes
//! away, so does she.

use serde::{Deserialize, Serialize};

use crate::scene::Beat;
use crate::verb::Verb;
use crate::{Content, Event, Going, HERO, Heading, Pace, State, Vec3, ticks};

/// How long she watches before it is her turn, in seconds.
const WATCHES: f64 = 2.0;

/// How long she stays to see what she has done, in seconds.
const ADMIRES: f64 = 1.5;

/// How long she tries before she forgets about it, in seconds.
const TRIES: f64 = 15.0;

/// How close to where he stood is close enough, in metres. He may still be
/// standing there.
const BESIDE: f64 = 1.0;

/// How far off he can get before she would rather be with him, in metres.
const LEFT_BEHIND: f64 = 9.0;

/// How a verb goes when somebody who follows him does it too.
#[derive(Clone, Debug)]
pub(crate) struct Copied {
    /// What her hands do, for whoever animates it.
    pub(crate) hands: String,
    /// How the thing is afterwards.
    pub(crate) becomes: Option<String>,
    /// How far she sends it, in metres.
    pub(crate) sends: f64,
    /// What else changes.
    pub(crate) then: Vec<Beat>,
}

/// Somebody has seen what he did, and is about to do it too.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Copying {
    /// Who.
    pub who: String,
    /// The verb's id.
    pub verb: String,
    /// What he did it to.
    pub on: String,
    /// Where he stood.
    pub at: Vec3,
    /// How long ago that was, or how long ago she did it.
    pub ticks: u32,
    /// Whether she has done it.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub done: bool,
}

impl State {
    /// Shows whoever follows him what he has just done. It takes the place of
    /// anything she was still thinking about.
    pub(crate) fn show_followers(&mut self, verb: &Verb) {
        let who = self.cast.keys().find(|who| self.is_following_him(who));

        if let (Some(who), true) = (who, verb.copied.is_some()) {
            self.copying = Some(Copying {
                who: who.clone(),
                verb: verb.id.clone(),
                on: verb.on.clone(),
                at: self.hero().at,
                ticks: 0,
                done: false,
            });
        }
    }

    fn is_following_him(&self, who: &str) -> bool {
        let order = self.cast.get(who).and_then(|person| person.order.as_ref());

        order.is_some_and(|order| order.follow.as_deref() == Some(HERO) && order.route.is_empty())
    }

    /// Whether somebody has stopped following him to do what he did.
    pub(crate) fn is_copying(&self, who: &str) -> bool {
        self.copying.as_ref().is_some_and(|copying| {
            copying.who == who && (copying.done || copying.ticks >= ticks(WATCHES)) && self.is_following_him(who)
        })
    }

    /// The verb that somebody is copying now, and how it goes for them.
    pub(crate) fn copied<'a>(&self, content: &'a Content, who: &str) -> Option<(&'a Verb, &'a Copied)> {
        let copying = self.copying.as_ref().filter(|_| self.is_copying(who))?;
        let verb = content.verb(&copying.verb, Some(&copying.on))?;

        Some((verb, verb.copied.as_ref()?))
    }

    /// Where she goes to do it, if that is a change of mind. `Some(None)` is to
    /// stop.
    pub(crate) fn go_and_copy(&self, content: &Content, who: &str) -> Option<Option<Going>> {
        self.copied(content, who)?;

        let copying = self.copying.as_ref()?;
        let person = self.cast.get(who)?;
        let going = &person.going;

        if copying.done || person.at.distance(copying.at) <= BESIDE {
            return going.is_some().then_some(None);
        }

        let there = Going { heading: Heading::Point(copying.at), pace: Pace::Run };

        (going.as_ref() != Some(&there)).then_some(Some(there))
    }

    /// Another tick of thinking about it, going there, or having done it.
    pub(crate) fn copy_him(&mut self, content: &Content, events: &mut Vec<Event>) {
        let Some(who) = self.copying.as_ref().map(|copying| copying.who.clone()) else {
            return;
        };

        // Somebody has given her something else to do, or he has gone.
        let is_left_behind = self.distance(content, &who, HERO).is_none_or(|distance| distance > LEFT_BEHIND);

        if is_left_behind || !self.is_following_him(&who) {
            self.stop_copying(&who);
            return;
        }

        let is_done = self.copying.as_ref().is_some_and(|copying| copying.done);
        let turn = self.copied(content, &who).filter(|_| !is_done);

        // She can wait her turn for as long as people talk.
        if turn.is_some() && self.is_anyone_speaking(content) {
            return;
        }

        let Some(copying) = &mut self.copying else {
            return;
        };

        copying.ticks += 1;

        if copying.ticks >= ticks(if is_done { ADMIRES } else { TRIES }) {
            self.stop_copying(&who);
            return;
        }

        let at = copying.at;
        let (Some((verb, copied)), Some(person)) = (turn, self.cast.get_mut(&who)) else {
            return;
        };

        person.look = Some(Heading::toward(&verb.on));

        if person.at.distance(at) > BESIDE {
            return;
        }

        self.note(content, (&who, None), verb, copied.becomes.as_ref(), events);

        if copied.sends > 0.0 {
            self.send(content, &verb.on, &who, copied.sends, events);
        }

        for beat in &copied.then {
            self.do_beat(content, beat, events);
        }

        if let Some(copying) = &mut self.copying {
            copying.done = true;
            copying.ticks = 0;
        }
    }

    fn stop_copying(&mut self, who: &str) {
        self.copying = None;

        if let Some(person) = self.cast.get_mut(who) {
            person.look_when_there();
        }
    }
}
