//! What disturbs the water, in metres and seconds.
//!
//! The simulation has no waves. A verb, a scene or the tide says where the water
//! was touched, how wide, and how fast it was pushed, and whoever draws the water
//! makes the rings. Nothing here changes the state, so it cannot make a replay
//! differ.

use serde::Serialize;

use crate::{Content, Event, HERO, State, Vec3};

/// One touch on the water.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Ripple {
    /// The thing, spot or person it is at.
    pub at: String,
    /// How far it reaches from there, in metres.
    pub radius: f64,
    /// How fast the water is pushed, in metres a second. Up is more than 0, so a
    /// stone going in is less.
    pub speed: f64,
    /// How fast it is dragged along, away from the boy, in metres a second. Less
    /// than 0 is towards him.
    pub away: f64,
    /// How far short of that place it is, on the side the boy is on, in metres. A
    /// stone that skips touches the water before it gets there.
    pub short: f64,
    /// How long after everything else, in seconds. A stone has to fall first.
    pub after: f64,
}

impl State {
    /// Where that is just now, for whoever draws it.
    pub(crate) fn ripple(&self, content: &Content, ripple: &Ripple) -> Option<Event> {
        let to = self.locate(content, &ripple.at)?;
        let from = self.cast.get(HERO)?.at;
        let away = from.direction_to(to).unwrap_or_default();
        let short = ripple.short.min(from.distance(to));

        Some(Event::Rippled {
            at: Vec3::new(to.x - away.x * short, to.y - away.y * short, to.z),
            radius: ripple.radius,
            speed: ripple.speed,
            velocity: [away.x * ripple.away, away.y * ripple.away],
            seconds: ripple.after,
        })
    }
}
