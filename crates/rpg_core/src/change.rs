//! What time and the tide do to things, with nobody touching them.
//!
//! These are the `[[change]]` entries in the content files: a boat that nobody
//! tied drifts off, a wet stone dries, and swept ground is swept again.

use crate::condition::Condition;
use crate::scene::Beat;
use crate::{Content, Event, HERO, State, Vec3};

/// One thing that happens to something by itself.
#[derive(Clone, Debug)]
pub(crate) struct Change {
    /// The file it came from, for error messages.
    pub(crate) file: String,
    pub(crate) on: String,
    /// How it has to be: one of these.
    pub(crate) from: Vec<String>,
    /// How long it has to have been like that.
    pub(crate) ticks: u32,
    /// What else has to be true by then. Until it is, nothing happens.
    pub(crate) when: Vec<Condition>,
    pub(crate) becomes: String,
    /// Who does it, if it is somebody and not the tide. They walk there first.
    pub(crate) by: Option<String>,
    /// Where it has got to, if it moves.
    pub(crate) at: Option<Vec3>,
    /// What else changes.
    pub(crate) then: Vec<Beat>,
}

impl State {
    /// Lets time work on everything that somebody has changed, but not on what is in his hands.
    pub(crate) fn pass_time(&mut self, content: &Content, events: &mut Vec<Event>) {
        // Nothing changes by itself until somebody has touched it.
        if self.things.is_empty() {
            return;
        }

        for change in &content.changes {
            if !self.is_due(content, change) {
                continue;
            }

            // A person has to go there first.
            match &change.by {
                Some(who) => self.send_to_mend(content, who, change),
                None => self.do_change(content, change, events),
            }
        }
    }

    /// It happens now.
    pub(crate) fn do_change(&mut self, content: &Content, change: &Change, events: &mut Vec<Event>) {
        self.become_like(content, &change.on, &change.becomes, change.at, change.by.as_deref(), events);

        for beat in &change.then {
            self.do_beat(content, beat, events);
        }
    }

    pub(crate) fn is_due(&self, content: &Content, change: &Change) -> bool {
        self.things.get(&change.on).is_some_and(|thing| {
            thing.is.as_ref().is_some_and(|is| change.from.contains(is))
                && thing.held_by.as_deref() != Some(HERO)
                && self.tick.saturating_sub(thing.since) >= u64::from(change.ticks)
        }) && change.when.iter().all(|condition| condition.holds(self, content))
            && self.has_room_to_be(content, &change.on, Some(&change.becomes))
    }

    /// Something is different now, and nobody has just done it with their hands.
    pub(crate) fn become_like(
        &mut self,
        content: &Content,
        on: &str,
        is: &str,
        moves_to: Option<Vec3>,
        by: Option<&str>,
        events: &mut Vec<Event>,
    ) {
        self.push_along(content, on, is, events);
        self.change(on, Some(is.to_owned()));

        if let Some(at) = moves_to {
            let from = self.locate(content, on).unwrap_or(at);
            self.put_back(content, on, at, by.is_some());

            // Whoever draws it has to know whose hands are on it.
            if let (Some(by), Some(at)) = (by, self.locate(content, on)) {
                events.push(Event::Slid { thing: on.to_owned(), from, at, by: Some(by.to_owned()) });
            }
        }

        let at = self.locate(content, on).unwrap_or_default();

        events.push(Event::Became { on: on.to_owned(), is: is.to_owned(), at });
        self.lie_as_it_says(content, on, (by, None), events);
    }
}
