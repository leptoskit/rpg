//! Loose things: picked up, carried, put down, thrown and kicked along.
//!
//! The core always says where a thing ends up, so that the game is the same
//! with no graphics at all. The engine draws how it gets there. When its
//! physics stops a thing somewhere else, it says so with
//! [`crate::Action::Rest`], and the core takes its word for it.

use crate::geometry::settle;
use crate::{Content, Event, HERO, State, Vec3};

/// How far in front of him he puts a thing down, in metres.
const IN_FRONT: f64 = 0.6;

/// How often a rolling thing feels for a wall, in metres.
const ROLL: f64 = 0.25;

impl State {
    /// The loose thing in somebody's hands. There is never more than one.
    #[must_use]
    pub fn in_hand(&self, who: &str) -> Option<&str> {
        let mut things = self.things.iter();

        things.find(|(_, thing)| thing.held_by.as_deref() == Some(who)).map(|(id, _)| id.as_str())
    }

    pub(crate) fn pick_up(&mut self, content: &Content, id: &str, events: &mut Vec<Event>) {
        self.empty_his_hands(content, events);
        self.things.entry(id.to_owned()).or_default().held_by = Some(HERO.to_owned());
        events.push(Event::Gained { item: id.to_owned() });
    }

    /// Puts down whatever he picked up. What he was given stays with him.
    pub(crate) fn put_down(&mut self, content: &Content, events: &mut Vec<Event>) -> Result<(), String> {
        let id = self.in_hand(HERO).ok_or("he has not picked anything up")?.to_owned();
        let (at, facing) = (self.hero().at, self.hero().facing);
        let place = content.place(self);
        let ahead = Vec3::default().direction_to(facing).map_or(at, |ahead| at.along(ahead, IN_FRONT));
        let at = settle(ahead, place.obstacles.iter().map(|obstacle| &obstacle.shape), place.size);

        self.leave_at(&id, Vec3::new(at.x, at.y, 0.0), events);

        Ok(())
    }

    /// It leaves the hands it is in, for somebody else's or for good. What is gone for good shows its state where they
    /// stood.
    pub(crate) fn take_away(&mut self, id: &str, to: Option<&str>, events: &mut Vec<Event>) {
        self.hero_mut().carrying.retain(|carried| carried.item != id);
        let holder = self.things.get(id).and_then(|thing| thing.held_by.clone());
        let at = holder.as_ref().and_then(|who| self.cast.get(who)).map(|person| person.at);

        if let (Some(at), Some(thing)) = (at, self.things.get_mut(id)) {
            thing.held_by = to.map(str::to_owned);
            thing.at = Some(Vec3::new(at.x, at.y, 0.0));
        }

        if holder.is_none_or(|who| who == HERO) {
            events.push(Event::Lost { item: id.to_owned() });
        }
    }

    /// Something else needs his hands.
    pub(crate) fn empty_his_hands(&mut self, content: &Content, events: &mut Vec<Event>) {
        // He may not have picked anything up, and that is fine.
        let _ = self.put_down(content, events);
    }

    /// Throws what is in his hands at something. He doesn't miss.
    pub(crate) fn throw_at(&mut self, content: &Content, target: &str, events: &mut Vec<Event>) {
        if let (Some(id), Some(at)) = (self.in_hand(HERO).map(str::to_owned), self.locate(content, target)) {
            self.leave_at(&id, at, events);
        }
    }

    fn leave_at(&mut self, id: &str, at: Vec3, events: &mut Vec<Event>) {
        let thing = self.things.entry(id.to_owned()).or_default();

        thing.held_by = None;
        thing.at = Some(at);
        events.push(Event::Lost { item: id.to_owned() });
        events.push(Event::CameToRest { thing: id.to_owned(), at });
    }

    /// Sends something rolling away from somebody. It slides along walls, and
    /// stops at the edge of water.
    pub(crate) fn send(&mut self, content: &Content, id: &str, by: &str, metres: f64, events: &mut Vec<Event>) {
        let place = content.place(self);
        let (Some(mut at), Some(person)) = (self.locate(content, id), self.cast.get(by)) else {
            return;
        };
        let Some(way) = person.at.direction_to(at).or_else(|| Vec3::default().direction_to(person.facing)) else {
            return;
        };

        let walls = place.obstacles.iter().map(|obstacle| &obstacle.shape);
        let mut left = metres;

        while left > 0.0 {
            at = settle(at.along(way, left.min(ROLL)), walls.clone(), place.size);
            left -= ROLL;
        }

        self.things.entry(id.to_owned()).or_default().at = Some(at);
        events.push(Event::CameToRest { thing: id.to_owned(), at });
    }

    /// The engine says where something stopped. What happened on the way is its
    /// business. Where it is now is ours, or a replay would differ.
    pub(crate) fn come_to_rest(
        &mut self,
        content: &Content,
        id: &str,
        at: Vec3,
        events: &mut Vec<Event>,
    ) -> Result<(), String> {
        let place = content.place(self);
        let thing = place.things.get(id).ok_or_else(|| format!("there is no thing called \"{id}\" here"))?;

        if !thing.loose {
            return Err(format!("{} is not `loose`, so it cannot have moved", thing.name));
        }

        if self.things.get(id).is_some_and(|thing| thing.held_by.is_some()) {
            return Err(format!("{} is in somebody's hands", thing.name));
        }

        if at.x < 0.0 || at.y < 0.0 || at.x > place.size[0] || at.y > place.size[1] {
            return Err("that is off the map".to_owned());
        }

        self.things.entry(id.to_owned()).or_default().at = Some(at);
        events.push(Event::CameToRest { thing: id.to_owned(), at });

        Ok(())
    }
}
