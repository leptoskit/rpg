//! What a thing is built like, and what a push does to it.
//!
//! These are the `[[make]]` entries in the content files. Things that are built
//! alike share one, and a thing without one can't be pushed. Everything here is
//! sums with `+ - * /` and a square root, so the same push does the same on
//! every machine. The numbers and where they come from are in section 3 of
//! docs/physical-world.md.

use serde::Deserialize;

use crate::Vec3;
use crate::geometry::Shape;

/// Metres a second, every second.
const GRAVITY: f64 = 9.81;

/// How hard it is to make something slide on clay, compared with lifting it.
const FRICTION: f64 = 0.5;

/// How high a push lands, as a part of how high the thing is: just under its
/// rim, which is where a shin, a thigh or a hand meets it.
const JUST_UNDER_THE_RIM: f64 = 0.9;

/// The furthest that one push sends anything, in metres.
const FURTHEST: f64 = 1.0;

/// The longest and the shortest that a fall can take, in seconds.
const FALLS: [f64; 2] = [0.15, 1.0];

/// How one kind of thing is built.
#[derive(Clone, Debug, PartialEq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Make {
    pub(crate) id: String,
    /// Kilograms.
    pub mass: f64,
    /// How it stands.
    pub stands: Stands,
}

/// How something stands on the ground, in metres.
#[derive(Clone, Copy, Debug, PartialEq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Stands {
    /// From its middle to the nearest line between two of its feet. It turns over
    /// that line when it goes.
    pub edge: f64,
    /// How high its weight is.
    pub middle: f64,
    /// How high it is, and so how long when it lies down.
    pub high: f64,
    /// How wide it is.
    pub wide: f64,
}

impl Make {
    /// Whether the numbers could be a thing that stands.
    pub(crate) fn check(&self) -> Result<(), String> {
        let Stands { edge, middle, high, wide } = self.stands;
        let is_size = |metres: f64| metres > 0.0 && metres <= 3.0;

        if !(self.mass > 0.0 && self.mass <= 1000.0) {
            return Err("`mass` must be more than 0, and no more than 1000 kg".to_owned());
        }

        if ![edge, middle, high, wide].into_iter().all(is_size) || middle >= high || edge > wide / 2.0 {
            return Err("`stands` is in metres, more than 0 and no more than 3. Its `middle` is lower than it is \
                        `high`, and its `edge` no further out than half of how `wide` it is"
                .to_owned());
        }

        Ok(())
    }

    /// From the middle to the edge of the room it takes up, in metres.
    pub(crate) fn radius(&self) -> f64 {
        self.stands.wide / 2.0
    }

    /// The circles that it fills. Standing it is one. Lying down, a long thing is
    /// two or three in a row, the way it lies.
    pub(crate) fn circles(&self, at: Vec3, over: Option<Vec3>) -> impl Iterator<Item = Vec3> + use<> {
        let Stands { high, wide, .. } = self.stands;
        let spare = (high - wide).max(0.0);
        let count: u8 = match over {
            Some(_) if spare > wide => 3,
            Some(_) if spare > 0.0 => 2,
            _ => 1,
        };

        (0..count).map(move |nth| {
            let part = if count > 1 { f64::from(nth) / f64::from(count - 1) - 0.5 } else { 0.0 };

            over.map_or(at, |way| at.along(way, spare * part))
        })
    }

    /// The ground that it covers. Standing it is round. On its side it is as long as it
    /// was high, and has corners.
    pub(crate) fn footprint(&self, at: Vec3, over: Option<Vec3>) -> Vec<Shape> {
        let Stands { high, wide, .. } = self.stands;
        let round = || vec![Shape::Circle { centre: [at.x, at.y], radius: self.radius() }];

        over.map_or_else(round, |way| {
            let aside = Vec3::new(-way.y, way.x, 0.0);
            let corner = |along: f64, across: f64| at.along(way, along * high / 2.0).along(aside, across * wide / 2.0);
            let corners = [corner(-1.0, -1.0), corner(1.0, -1.0), corner(1.0, 1.0), corner(-1.0, 1.0)];

            vec![Shape::outline(corners.map(|corner| [corner.x, corner.y]).to_vec())]
        })
    }

    /// How hard it is to turn about its edge, in kilograms and metres squared. It
    /// counts as a box that is full to the corners.
    fn turning_weight(&self) -> f64 {
        let Stands { edge, middle, high, wide } = self.stands;

        self.mass * (edge * edge + middle * middle + (wide * wide + high * high) / 12.0)
    }

    /// How high its weight is when it balances on its edge, in metres.
    fn balances_at(&self) -> f64 {
        let Stands { edge, middle, .. } = self.stands;

        (edge * edge + middle * middle).sqrt()
    }

    /// The push that is just enough to put it over, in newton seconds. `None` when
    /// it only ever slides: there isn't enough lever to lift a foot.
    pub(crate) fn goes_over_at(&self) -> Option<f64> {
        let Stands { edge, middle, high, .. } = self.stands;
        let lands = high * JUST_UNDER_THE_RIM;
        let lift = self.mass * GRAVITY * (self.balances_at() - middle);

        (lands > edge / FRICTION).then(|| (2.0 * self.turning_weight() * lift).sqrt() / lands)
    }

    /// How far a push sends it along the ground, in metres.
    pub(crate) fn slides(&self, push: f64) -> f64 {
        let speed = push.max(0.0) / self.mass;

        (speed * speed / (2.0 * FRICTION * GRAVITY)).min(FURTHEST)
    }

    /// From where it stood to the middle of it as it lies there, in metres. It
    /// turns over its edge and comes down on its side.
    pub(crate) fn reaches(&self) -> f64 {
        self.stands.edge + self.stands.high / 2.0
    }

    /// How long it takes to come down after a push, in seconds. It is a quarter of
    /// a turn, at the mean of how fast it is going when it balances and when it lands.
    pub(crate) fn falls_for(&self, push: f64) -> f64 {
        let Stands { middle, high, wide, .. } = self.stands;
        let weight = self.turning_weight();
        let start = push * high * JUST_UNDER_THE_RIM / weight;
        let speed = |drop: f64| (start * start + 2.0 * self.mass * GRAVITY * drop / weight).max(0.0).sqrt();
        let mean = f64::midpoint(speed(middle - self.balances_at()), speed(middle - wide / 2.0));
        let [shortest, longest] = FALLS;

        if mean > 0.0 { (std::f64::consts::FRAC_PI_2 / mean).clamp(shortest, longest) } else { longest }
    }

    /// The push it gives whatever it comes down on, in newton seconds.
    pub(crate) fn lands_with(&self) -> f64 {
        let drop = (self.balances_at() - self.stands.wide / 2.0).max(0.0);

        self.mass * (2.0 * GRAVITY * drop).sqrt()
    }
}
