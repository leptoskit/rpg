//! How people go round one another, so that nobody walks through anybody.
//!
//! Each body is a circle on the ground. A step that would end closer to
//! somebody than both bodies allow goes round them instead, on the side they
//! are not on. If there is no way past on either side, whoever is walking waits.

use crate::Vec3;

/// Higher or lower than this, in metres, and somebody is not in the way: they
/// are up on a roof, or down on the ground under it.
const TALL: f64 = 1.0;

/// How much room to leave when looking for a way past, in metres.
const SPARE: f64 = 0.01;

/// Somebody's body, where they stand.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Body {
    pub(crate) at: Vec3,
    /// From its middle to its edge, in metres.
    pub(crate) radius: f64,
    /// Whether it is on its way somewhere, and so about to make room.
    pub(crate) is_going: bool,
}

/// How a step ended.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum Step {
    /// Where it was meant to.
    Taken(Vec3),
    /// Beside somebody who was in the way.
    Round(Vec3),
    /// Nowhere, because there is no way past.
    Waits,
    /// Nowhere, because somebody has stopped where it was going. Beside them is as close as it gets.
    Arrives,
}

impl Body {
    /// How close the middles of two bodies can come.
    fn gap(self, other: Self) -> f64 {
        self.radius + other.radius
    }

    /// Whether standing at `at` would put it further into another than it is
    /// already. Two who begin in the same place can always walk apart.
    fn runs_into(self, at: Vec3, other: Self) -> bool {
        let apart = at.distance(other.at);

        (at.z - other.at.z).abs() < TALL && apart < self.gap(other) && apart < self.at.distance(other.at)
    }

    /// Whoever it would run into there. The closest, if there are more.
    fn blocker(self, at: Vec3, others: impl Iterator<Item = Self>) -> Option<Self> {
        others
            .filter(|other| self.runs_into(at, *other))
            .min_by(|one, other| self.at.distance(one.at).total_cmp(&self.at.distance(other.at)))
    }

    /// Takes one step of `reach` metres along `direction`, or round whoever is
    /// there. `goal` is the point it has to get to and how near, if somebody else
    /// could stand on it. `settle` keeps it out of walls.
    pub(crate) fn step(
        self,
        direction: Vec3,
        reach: f64,
        goal: Option<(Vec3, f64)>,
        others: impl Iterator<Item = Self> + Clone,
        settle: impl Fn(Vec3) -> Vec3,
    ) -> Step {
        let ahead = settle(self.at.along(direction, reach));

        let Some(other) = self.blocker(ahead, others.clone()) else {
            return Step::Taken(ahead);
        };

        // The nearest it can come is on the goal's side of them, for as long as
        // they stay there.
        if goal.is_some_and(|(goal, near)| !other.is_going && self.gap(other) - other.at.distance(goal) > near) {
            return Step::Arrives;
        }

        let (right, left) = (Vec3::new(direction.y, -direction.x, 0.0), Vec3::new(-direction.y, direction.x, 0.0));
        let out = self.at.direction_to(other.at).unwrap_or(direction);
        // Whoever is straight ahead is passed on the right. So two who meet go the same way round.
        let ways = if out.agrees(right) > 0.0 { [left, right] } else { [right, left] };

        for way in ways {
            let beside = other.at.along(way, self.gap(other) + SPARE);
            let is_open = settle(beside) == beside
                && others.clone().all(|third| beside.distance(third.at) >= self.gap(third) || third == other);
            // Along the edge of the two bodies, to that side of them.
            let round = Vec3::new(out.y, -out.x, 0.0);
            let round = if way == right { round } else { Vec3::new(-round.x, -round.y, 0.0) };
            let to = settle(self.at.along(round, reach));

            if is_open && self.blocker(to, others.clone()).is_none() {
                return Step::Round(to);
            }
        }

        Step::Waits
    }
}
