//! Points on the ground, and what gets in the way.

use serde::{Deserialize, Serialize};

/// How wide a body is, from its middle to its edge, in metres.
const BODY_RADIUS: f64 = 0.3;

/// How high the eyes are, in metres. They are the boy's.
const EYES: f64 = 1.1;

/// A point or a direction, in metres. `x` runs east, `y` runs north, `z` runs up.
///
/// Distances are measured along the ground, whatever the height: somebody under
/// a roof is as close to it as they can walk.
#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(from = "[f64; 3]", into = "[f64; 3]")]
pub struct Vec3 {
    /// Metres east.
    pub x: f64,
    /// Metres north.
    pub y: f64,
    /// Metres up.
    pub z: f64,
}

impl Vec3 {
    /// A point from its three parts.
    #[must_use]
    pub const fn new(x: f64, y: f64, z: f64) -> Self {
        Self { x, y, z }
    }

    /// How far apart two points are on the ground.
    #[must_use]
    pub fn distance(self, other: Self) -> f64 {
        let (dx, dy) = (other.x - self.x, other.y - self.y);

        (dx * dx + dy * dy).sqrt()
    }

    /// The way from here to there on the ground, one metre long. `None` when
    /// the two are on the same spot, because then there is no way to point.
    #[must_use]
    pub fn direction_to(self, other: Self) -> Option<Self> {
        let distance = self.distance(other);

        if distance < 1e-9 {
            return None;
        }

        Some(Self::new((other.x - self.x) / distance, (other.y - self.y) / distance, 0.0))
    }

    /// The way from the eyes of somebody standing here to something, one metre
    /// long.
    ///
    /// Only looking up counts. A boy walking to a leaf is looking at the leaf,
    /// though his nose is level. A roof is over his head, and he has to mean it.
    #[must_use]
    pub fn look_to(self, other: Self) -> Option<Self> {
        let (dx, dy) = (other.x - self.x, other.y - self.y);
        let dz = (other.z - self.z - EYES).max(0.0);
        let distance = (dx * dx + dy * dy + dz * dz).sqrt();

        (distance >= 1e-9).then(|| Self::new(dx / distance, dy / distance, dz / distance))
    }

    /// How much two directions agree: 1 when they are the same, and 0 when they
    /// are square to each other.
    #[must_use]
    pub(crate) fn agrees(self, other: Self) -> f64 {
        self.x * other.x + self.y * other.y + self.z * other.z
    }

    /// The point reached by going `metres` in a direction.
    #[must_use]
    pub fn along(self, direction: Self, metres: f64) -> Self {
        Self::new(self.x + direction.x * metres, self.y + direction.y * metres, self.z)
    }
}

impl From<[f64; 3]> for Vec3 {
    fn from([x, y, z]: [f64; 3]) -> Self {
        Self::new(x, y, z)
    }
}

impl From<Vec3> for [f64; 3] {
    fn from(at: Vec3) -> Self {
        [at.x, at.y, at.z]
    }
}

/// The outline of something solid, seen from above.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Shape {
    /// A rectangle that lines up with the compass.
    Box {
        /// The south-west corner.
        min: [f64; 2],
        /// The north-east corner.
        max: [f64; 2],
    },
    /// A circle.
    Circle {
        /// The middle.
        centre: [f64; 2],
        /// From the middle to the edge.
        radius: f64,
    },
}

impl Shape {
    /// Whether a point is inside the outline, or on it.
    #[must_use]
    pub fn contains(&self, at: Vec3) -> bool {
        match *self {
            Self::Box { min, max } => at.x >= min[0] && at.x <= max[0] && at.y >= min[1] && at.y <= max[1],
            Self::Circle { centre, radius } => at.distance(Vec3::new(centre[0], centre[1], 0.0)) <= radius,
        }
    }

    /// Whether a straight line from here to there comes closer to it than `room`.
    /// Corners count as a little bigger than they are.
    pub(crate) fn is_between(&self, from: Vec3, to: Vec3, room: f64) -> bool {
        let way = Vec3::new(to.x - from.x, to.y - from.y, 0.0);

        match *self {
            Self::Box { min, max } => {
                // The parts of the line that are between its two walls, first
                // east to west and then south to north. It is hit if they overlap.
                let (mut enters, mut leaves) = (0.0_f64, 1.0_f64);

                for (start, step, low, high) in
                    [(from.x, way.x, min[0] - room, max[0] + room), (from.y, way.y, min[1] - room, max[1] + room)]
                {
                    if step == 0.0 {
                        if start < low || start > high {
                            return false;
                        }

                        continue;
                    }

                    let (one, other) = ((low - start) / step, (high - start) / step);
                    enters = enters.max(one.min(other));
                    leaves = leaves.min(one.max(other));
                }

                enters <= leaves
            }
            Self::Circle { centre, radius } => {
                let middle = Vec3::new(centre[0], centre[1], 0.0);
                let length = way.agrees(way);
                let offset = Vec3::new(middle.x - from.x, middle.y - from.y, 0.0);
                let part = if length > 0.0 { (offset.agrees(way) / length).clamp(0.0, 1.0) } else { 0.0 };

                middle.distance(from.along(way, part)) <= radius + room
            }
        }
    }

    /// Moves a body to the nearest place where it no longer overlaps. Because
    /// it only ever moves straight out, a body pushed into a wall slides along it.
    fn push_out(&self, at: Vec3) -> Vec3 {
        let (nearest, gap) = match *self {
            Self::Box { min, max } if self.contains(at) => return leave_box(at, min, max),
            Self::Box { min, max } => {
                (Vec3::new(at.x.clamp(min[0], max[0]), at.y.clamp(min[1], max[1]), at.z), BODY_RADIUS)
            }
            Self::Circle { centre, radius } => (Vec3::new(centre[0], centre[1], at.z), radius + BODY_RADIUS),
        };

        if nearest.distance(at) >= gap {
            return at;
        }

        let out = nearest.direction_to(at).unwrap_or(Vec3::new(1.0, 0.0, 0.0));

        nearest.along(out, gap)
    }
}

/// Takes a body whose middle is inside a box out through the closest side.
fn leave_box(at: Vec3, min: [f64; 2], max: [f64; 2]) -> Vec3 {
    let west = Vec3::new(min[0] - BODY_RADIUS, at.y, at.z);
    let east = Vec3::new(max[0] + BODY_RADIUS, at.y, at.z);
    let south = Vec3::new(at.x, min[1] - BODY_RADIUS, at.z);
    let north = Vec3::new(at.x, max[1] + BODY_RADIUS, at.z);

    [east, south, north]
        .into_iter()
        .fold(west, |best, side| if at.distance(side) < at.distance(best) { side } else { best })
}

/// Where a body ends up when it tries to stand at `at`: outside every shape,
/// and inside the map.
pub(crate) fn settle<'a>(at: Vec3, shapes: impl Iterator<Item = &'a Shape> + Clone, size: [f64; 2]) -> Vec3 {
    let mut settled = at;

    // Twice, because leaving one wall of a corner can push into the other.
    for _ in 0..2 {
        for shape in shapes.clone() {
            settled = shape.push_out(settled);
        }
    }

    Vec3::new(settled.x.clamp(0.0, size[0]), settled.y.clamp(0.0, size[1]), settled.z)
}
