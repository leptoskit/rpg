//! Points on the ground, and what gets in the way.

use serde::{Deserialize, Serialize};

/// How close a body comes to a wall, from its middle, in metres. Everybody keeps the same.
pub(crate) const BODY_RADIUS: f64 = 0.3;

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
#[derive(Clone, Debug, PartialEq)]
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
    /// Anything else with straight sides, such as a shore.
    Outline {
        /// Its corners, in order. The last one joins the first.
        corners: Vec<[f64; 2]>,
        /// The south-west corner of the box around it. Most people are nowhere
        /// near it, and the box is enough to know.
        min: [f64; 2],
        /// The north-east corner of that box.
        max: [f64; 2],
    },
}

impl Shape {
    /// An outline with these corners.
    #[must_use]
    pub fn outline(corners: Vec<[f64; 2]>) -> Self {
        let (mut min, mut max) = ([f64::INFINITY; 2], [f64::NEG_INFINITY; 2]);

        for corner in &corners {
            for axis in 0..2 {
                min[axis] = min[axis].min(corner[axis]);
                max[axis] = max[axis].max(corner[axis]);
            }
        }

        Self::Outline { corners, min, max }
    }

    /// Whether a point is inside the outline, or on it.
    #[must_use]
    pub fn contains(&self, at: Vec3) -> bool {
        match self {
            Self::Box { min, max } => is_in_box(at, *min, *max, 0.0),
            Self::Circle { centre, radius } => at.distance(Vec3::new(centre[0], centre[1], 0.0)) <= *radius,
            // Going east from inside, there is an odd number of sides to cross.
            Self::Outline { corners, min, max } => {
                is_in_box(at, *min, *max, 0.0)
                    && sides(corners).filter(|(one, other)| is_west_of(at, *one, *other)).count() % 2 == 1
            }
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
            Self::Outline { ref corners, .. } => {
                self.contains(from) || sides(corners).any(|(one, other)| gap(from, to, one, other) <= room)
            }
        }
    }

    /// Whether it overlaps a shape with corners by more than `slack` metres. Less than 0
    /// asks for that much room between them. Two shapes with corners have no slack.
    pub(crate) fn overlaps(&self, other: &Self, slack: f64) -> bool {
        let corners = match self {
            Self::Circle { centre: [x, y], radius } => {
                let middle = Vec3::new(*x, *y, 0.0);

                return *radius > slack && other.is_between(middle, middle, *radius - slack);
            }
            Self::Box { min, max } => vec![*min, [min[0], max[1]], *max, [max[0], min[1]]],
            Self::Outline { corners, .. } => corners.clone(),
        };
        let is_within = match other {
            Self::Outline { corners, .. } => {
                corners.first().is_some_and(|[x, y]| self.contains(Vec3::new(*x, *y, 0.0)))
            }
            _ => false,
        };

        is_within || sides(&corners).any(|(one, other_end)| other.is_between(one, other_end, (-slack).max(0.0)))
    }

    /// Points this far off its corners, straight out from its middle. A circle
    /// has none.
    pub(crate) fn off_its_corners(&self, room: f64) -> Vec<Vec3> {
        let (corners, min, max) = match self {
            Self::Box { min, max } => (vec![*min, [min[0], max[1]], *max, [max[0], min[1]]], min, max),
            Self::Outline { corners, min, max } => (corners.clone(), min, max),
            Self::Circle { .. } => return Vec::new(),
        };
        let middle = Vec3::new(f64::midpoint(min[0], max[0]), f64::midpoint(min[1], max[1]), 0.0);

        corners
            .into_iter()
            .map(|[x, y]| Vec3::new(x, y, 0.0))
            .map(|corner| middle.direction_to(corner).map_or(corner, |out| corner.along(out, room)))
            .collect()
    }

    /// The point on its outline that is closest to somewhere outside it.
    pub(crate) fn nearest_to(&self, at: Vec3) -> Vec3 {
        match *self {
            Self::Box { min, max } => Vec3::new(at.x.clamp(min[0], max[0]), at.y.clamp(min[1], max[1]), at.z),
            Self::Circle { centre, radius } => {
                let middle = Vec3::new(centre[0], centre[1], at.z);

                middle.direction_to(at).map_or(middle, |out| middle.along(out, radius))
            }
            Self::Outline { ref corners, .. } => nearest_on_sides(corners, at).unwrap_or(at),
        }
    }

    /// Moves a body that reaches this far from its middle to the nearest place
    /// where it no longer overlaps. Because it only ever moves straight out, a
    /// body pushed into a wall slides along it.
    fn push_out(&self, at: Vec3, room: f64) -> Vec3 {
        let (nearest, gap) = match *self {
            Self::Outline { min, max, .. } if !is_in_box(at, min, max, room) => return at,
            Self::Outline { ref corners, .. } => {
                let Some(shore) = nearest_on_sides(corners, at) else {
                    return at;
                };

                if self.contains(at) {
                    return at.direction_to(shore).map_or(at, |out| shore.along(out, room));
                }

                (shore, room)
            }
            Self::Box { min, max } if self.contains(at) => return leave_box(at, min, max, room),
            Self::Box { min, max } => (Vec3::new(at.x.clamp(min[0], max[0]), at.y.clamp(min[1], max[1]), at.z), room),
            Self::Circle { centre, radius } => (Vec3::new(centre[0], centre[1], at.z), radius + room),
        };

        if nearest.distance(at) >= gap {
            return at;
        }

        let out = nearest.direction_to(at).unwrap_or(Vec3::new(1.0, 0.0, 0.0));

        nearest.along(out, gap)
    }
}

/// Whether a point is in a box, or no further from it than `room`.
fn is_in_box(at: Vec3, min: [f64; 2], max: [f64; 2], room: f64) -> bool {
    at.x >= min[0] - room && at.x <= max[0] + room && at.y >= min[1] - room && at.y <= max[1] + room
}

/// Each side of an outline, from corner to corner.
fn sides(corners: &[[f64; 2]]) -> impl Iterator<Item = (Vec3, Vec3)> {
    let point = |[x, y]: &[f64; 2]| Vec3::new(*x, *y, 0.0);

    corners.iter().zip(corners.iter().cycle().skip(1)).map(move |(one, other)| (point(one), point(other)))
}

/// Whether somebody going due east from here would cross a side.
fn is_west_of(at: Vec3, one: Vec3, other: Vec3) -> bool {
    (one.y > at.y) != (other.y > at.y) && at.x < one.x + (at.y - one.y) / (other.y - one.y) * (other.x - one.x)
}

/// The point on a side that is closest to here.
fn nearest_on(at: Vec3, one: Vec3, other: Vec3) -> Vec3 {
    let side = Vec3::new(other.x - one.x, other.y - one.y, 0.0);
    let length = side.agrees(side);
    let part = if length > 0.0 { Vec3::new(at.x - one.x, at.y - one.y, 0.0).agrees(side) / length } else { 0.0 };

    Vec3::new(one.x + side.x * part.clamp(0.0, 1.0), one.y + side.y * part.clamp(0.0, 1.0), at.z)
}

fn nearest_on_sides(corners: &[[f64; 2]], at: Vec3) -> Option<Vec3> {
    let far = |to: Vec3| (to.x - at.x) * (to.x - at.x) + (to.y - at.y) * (to.y - at.y);

    sides(corners).map(|(one, other)| nearest_on(at, one, other)).min_by(|one, other| far(*one).total_cmp(&far(*other)))
}

/// How far apart two straight lines are at their closest. 0 if they cross.
fn gap(from: Vec3, to: Vec3, one: Vec3, other: Vec3) -> f64 {
    // Which side of a line a point is on: more or less than 0.
    let side = |a: Vec3, b: Vec3, at: Vec3| (b.x - a.x) * (at.y - a.y) - (b.y - a.y) * (at.x - a.x);
    let is_split = |a: Vec3, b: Vec3, c: Vec3, d: Vec3| side(a, b, c) * side(a, b, d) < 0.0;

    if is_split(from, to, one, other) && is_split(one, other, from, to) {
        return 0.0;
    }

    let ends = [(from, one, other), (to, one, other), (one, from, to), (other, from, to)];

    ends.into_iter().map(|(at, a, b)| at.distance(nearest_on(at, a, b))).fold(f64::INFINITY, f64::min)
}

/// Takes a body whose middle is inside a box out through the closest side.
fn leave_box(at: Vec3, min: [f64; 2], max: [f64; 2], room: f64) -> Vec3 {
    let west = Vec3::new(min[0] - room, at.y, at.z);
    let east = Vec3::new(max[0] + room, at.y, at.z);
    let south = Vec3::new(at.x, min[1] - room, at.z);
    let north = Vec3::new(at.x, max[1] + room, at.z);

    [east, south, north]
        .into_iter()
        .fold(west, |best, side| if at.distance(side) < at.distance(best) { side } else { best })
}

/// Where a body ends up when it tries to stand at `at`: outside every shape,
/// and inside the map.
pub(crate) fn settle<'a>(at: Vec3, shapes: impl Iterator<Item = &'a Shape> + Clone, size: [f64; 2]) -> Vec3 {
    settle_with(at, BODY_RADIUS, shapes, size)
}

/// The same, for something that reaches this far from its middle.
pub(crate) fn settle_with<'a>(
    at: Vec3,
    room: f64,
    shapes: impl Iterator<Item = &'a Shape> + Clone,
    size: [f64; 2],
) -> Vec3 {
    let push_out = |from: Vec3| shapes.clone().fold(from, |at, shape| shape.push_out(at, room));
    let mut settled = push_out(at);

    // Again, because leaving one wall of a corner can push into the other. If
    // nothing was in the way, nothing is now.
    if settled != at {
        settled = push_out(settled);
    }

    Vec3::new(settled.x.clamp(0.0, size[0]), settled.y.clamp(0.0, size[1]), settled.z)
}
