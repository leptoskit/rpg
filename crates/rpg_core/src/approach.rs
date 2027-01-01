//! He goes up to a thing before he puts his hands on it.
//!
//! A verb that says where he `stands` for it is a tap like any other. But nothing
//! about the thing changes until he is there and his hands are on it. The press
//! picks the place and the way he faces, and both are kept, so whoever draws him
//! has nothing to work out. He walks there himself, and that is where he is
//! afterwards. Whatever comes in between before his hands are on it, the thing is
//! as it was.

use serde::{Deserialize, Serialize};

use crate::verb::Verb;
use crate::way::search;
use crate::{Content, Event, Going, HERO, Heading, Pace, State, TICKS_PER_SECOND, Vec3, ticks};

/// How far he walks for it at most, in metres.
const NO_FURTHER: f64 = 2.0;

/// How much longer than it should take he keeps trying to get there, in seconds.
/// Somebody may be in the way.
const PATIENCE: f64 = 1.0;

/// This close to where he should be is there, in metres.
const THERE: f64 = 0.02;

/// Where he can stand to do something, as the content says.
#[derive(Clone, Debug)]
pub(crate) struct Stances {
    /// From the middle of the thing, in metres: how far along, and how far to the
    /// left. Along is the way he pushes it, or the way it lies.
    pub(crate) places: Vec<[f64; 2]>,
    /// How long he stands there before his hands are on it, in ticks.
    pub(crate) brace: u32,
}

/// He is on his way to where he can do it, or stands there and bends down to it.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Approach {
    /// Where he stands to do it.
    pub at: Vec3,
    /// The way he faces there, one metre long. If he pushes, it is the way he pushes.
    pub way: Vec3,
    /// Where the thing was when he set off.
    pub thing_at: Vec3,
    /// The points he still has to walk to, in order. The last is `at`. Empty, he is there.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub route: Vec<Vec3>,
    /// The ticks by which he gives up if he isn't there.
    pub patience: u32,
    /// How many more ticks he has to stand there before his hands are on it.
    pub brace: u32,
}

impl State {
    /// Every place that would do if there were room, for somebody who comes from there,
    /// and the way he would face.
    fn stances(&self, content: &Content, verb: &Verb, from: Vec3) -> Vec<(Vec3, Vec3)> {
        let furniture = content.place(self).furniture(&verb.on);
        let Some((stances, (middle, over))) =
            verb.stances.as_ref().zip(furniture.and_then(|furniture| self.stands(furniture)))
        else {
            return Vec::new();
        };
        let along = over.or_else(|| from.direction_to(middle)).unwrap_or(Vec3::new(0.0, 1.0, 0.0));
        let left = Vec3::new(-along.y, along.x, 0.0);

        let stand = |[far, aside]: &[f64; 2]| {
            let at = middle.along(along, *far).along(left, *aside);
            // He pushes it from behind. What lies there he takes hold of from the side.
            let way = if over.is_none() { along } else { Vec3::default().along(left, -aside.signum()) };

            (Vec3 { z: from.z, ..at }, way)
        };

        stances.places.iter().map(stand).collect()
    }

    /// Whether there is room for him to stand where he would have to. Whether he can
    /// get there is not asked until he wants to.
    pub(crate) fn has_a_stance(&self, content: &Content, verb: &Verb) -> bool {
        let here = self.hero().at;
        let mut stances = self.stances(content, verb, here).into_iter();

        verb.stances.is_none() || (here.z <= 0.0 && stances.any(|(at, _)| self.has_room_at(content, HERO, at)))
    }

    /// The closest place to do it from, and how he gets there.
    pub(crate) fn approach_to(&self, content: &Content, verb: &Verb) -> Option<Approach> {
        let hero = self.hero();
        let stances = verb.stances.as_ref().filter(|_| hero.at.z <= 0.0)?;
        let thing_at = self.locate(content, &verb.on)?;
        let open =
            self.stances(content, verb, hero.at).into_iter().filter(|(at, _)| self.has_room_at(content, HERO, *at));
        let ways = open.filter_map(|(at, way)| {
            let route =
                if hero.at.distance(at) < THERE { Vec::new() } else { self.way_up_to(content, HERO, at, NO_FURTHER)? };
            let far = route.iter().fold((0.0, hero.at), |(far, from), to| (far + from.distance(*to), *to)).0;

            (far <= NO_FURTHER).then_some((far, at, way, route))
        });
        let (far, at, way, route) = ways.min_by(|(one, ..), (other, ..)| one.total_cmp(other))?;
        let speed = content.cast.get(HERO)?.speed(Pace::Walk);

        Some(Approach { at, way, thing_at, route, patience: ticks(far / speed + PATIENCE), brace: stances.brace })
    }

    /// The points to walk to, one after the other, to be where he can do it, or can set
    /// off for it with nothing in between. A person sees where that is. The automatic
    /// player asks.
    pub(crate) fn way_to_do(&self, content: &Content, verb: &Verb, no_further: f64) -> Option<Vec<Vec3>> {
        let (here, thing_at) = (self.hero().at, self.locate(content, &verb.on)?);

        if here.distance(thing_at) > no_further + verb.reach {
            return None;
        }

        let ground = self.ground_for(content, HERO, true)?;
        let is_open = |from: Vec3, to: Vec3| ground.is_open_to(from, to);
        let will_do = |from: Vec3| {
            let can_stand = |(at, _): &(Vec3, Vec3)| is_open(from, *at) && self.has_room_at(content, HERO, *at);

            from.distance(thing_at) <= verb.reach - THERE
                && (verb.stances.is_none() || self.stances(content, verb, from).iter().any(can_stand))
        };

        search(here, (thing_at, no_further), will_do, is_open)
    }

    /// Whether he can still do what he set out to.
    fn is_still_open(&self, content: &Content, verb: &Verb, approach: &Approach) -> bool {
        (verb.even_held || !self.is_held(content))
            && self.locate(content, &verb.on) == Some(approach.thing_at)
            && self.is_wanted(content, verb)
    }

    /// He walks on to where he can do it. He lets it be if he can't any longer.
    pub(crate) fn go_up_to_it(&mut self, content: &Content, events: &mut Vec<Event>) {
        let Some((pressing, approach)) =
            self.pressing.as_ref().and_then(|pressing| Some((pressing, pressing.approach.as_ref()?)))
        else {
            return;
        };
        let verb = content.verb(&pressing.verb, pressing.on.as_deref());

        if !verb.is_some_and(|verb| self.is_still_open(content, verb, approach)) {
            self.let_go(content, events);
            return;
        }

        let next = approach.route.first().map(|next| Going { heading: Heading::Point(*next), pace: Pace::Walk });
        let hero = self.hero_mut();

        hero.going = next;
        // It is for him to give up, and not to move what is in his way.
        hero.blocked_ticks = 0;
    }

    /// Another tick of getting there, or of bending down to it. Returns whether his
    /// hands are on it now.
    pub(crate) fn has_his_hands_on_it(&mut self, content: &Content, verb: &Verb, events: &mut Vec<Event>) -> bool {
        let (him, has_stopped) = (self.hero().at, self.hero().going.is_none());
        let Some(pressing) = &mut self.pressing else {
            return false;
        };
        let Some(approach) = &mut pressing.approach else {
            return false;
        };

        pressing.ticks += 1;

        if let Some(next) = approach.route.first() {
            // Somebody can stand where he was going.
            let is_stuck = has_stopped && him.distance(*next) > THERE;

            if has_stopped && !is_stuck {
                approach.route.remove(0);
            }

            if is_stuck || (!approach.route.is_empty() && pressing.ticks >= approach.patience) {
                self.let_go(content, events);
            }

            return false;
        }

        approach.brace = approach.brace.saturating_sub(1);

        if approach.brace > 0 {
            return false;
        }

        // A lot can have happened since he set off.
        let approach = approach.clone();
        let is_his = him.distance(approach.at) <= THERE
            && self.can_reach(content, verb, 0.0)
            && self.is_still_open(content, verb, &approach);

        if !is_his {
            self.let_go(content, events);
        }

        is_his
    }
}

impl Approach {
    /// Whether it makes sense, for a save that somebody has written by hand.
    pub(crate) fn check(&self, verb: Option<&Verb>) -> Result<(), String> {
        let is_one_long = (self.way.agrees(self.way) - 1.0).abs() < 1e-6;

        if verb.is_some_and(|verb| verb.stances.is_none()) {
            return Err("he doesn't have to go anywhere for that".to_owned());
        }

        if !is_one_long || self.route.last().is_some_and(|last| *last != self.at) {
            return Err("`way` is one metre long, and `route` ends `at` the place where he stands".to_owned());
        }

        if self.patience > 60 * TICKS_PER_SECOND || self.brace > 60 * TICKS_PER_SECOND {
            return Err("nobody takes that long over it".to_owned());
        }

        Ok(())
    }
}
