//! How people go round one another and what stands in their way, so that nobody
//! walks through anybody or anything.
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

/// Between two bodies that are beside each other there is less than this, in
/// metres: an arm's length. It is more than anybody is wide, so what closes a gap
/// that they are in front of is beside them too.
const AT_HAND: f64 = 0.6;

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

    /// Whether it could touch another by reaching out.
    pub(crate) fn is_beside(self, other: Self) -> bool {
        self.at.distance(other.at) < self.gap(other) + AT_HAND
    }

    /// Whoever it would run into there. The closest, if there are more.
    pub(crate) fn blocker(self, at: Vec3, others: impl Iterator<Item = Self>) -> Option<Self> {
        others
            .filter(|other| self.runs_into(at, *other))
            .min_by(|one, other| self.at.distance(one.at).total_cmp(&self.at.distance(other.at)))
    }

    /// Takes one step of `reach` metres along `direction`, or round whoever is
    /// there. `goal` is the point it has to get to and how near, if somebody else
    /// could stand on it. `settle` keeps it out of walls; `is_clear_of_walls`
    /// tests whether a flank point is free of non-goal walls.
    pub(crate) fn step(
        self,
        direction: Vec3,
        reach: f64,
        goal: Option<(Vec3, f64)>,
        others: impl Iterator<Item = Self> + Clone,
        settle: impl Fn(Vec3) -> Vec3,
        is_clear_of_walls: impl Fn(Vec3) -> bool,
    ) -> Step {
        let ahead = settle(self.at.along(direction, reach));
        let others: Vec<Self> = others.collect();

        let Some(other) = self.blocker(ahead, others.iter().copied()) else {
            return Step::Taken(ahead);
        };

        // The nearest it can come is on the goal's side of them, for as long as
        // they stay there. Walk round to that side first instead of stopping on the far side.
        if goal.is_some_and(|(goal, near)| {
            let closest = self.gap(other) - other.at.distance(goal);
            !other.is_going && closest > near && self.at.distance(goal) <= closest + reach + SPARE
        }) {
            return Step::Arrives;
        }

        let (right, left) = (Vec3::new(direction.y, -direction.x, 0.0), Vec3::new(-direction.y, direction.x, 0.0));

        // Moving people pass each other individually, straight-ahead on the right.
        if other.is_going {
            let out = self.at.direction_to(other.at).unwrap_or(direction);
            let ways = if out.agrees(right) > 0.0 { [left, right] } else { [right, left] };

            for way in ways {
                let beside = other.at.along(way, self.gap(other) + SPARE);
                let is_open = settle(beside) == beside
                    && others.iter().all(|third| beside.distance(third.at) >= self.gap(*third) || *third == other);
                let round = tangent(out, way == right);
                let to = settle(self.at.along(round, reach));

                if is_open && self.blocker(to, others.iter().copied()).is_none() {
                    return Step::Round(to);
                }
            }

            return Step::Waits;
        }

        // Stationary circles whose gaps are too narrow to pass between form one connected obstacle.
        // Pick the open outer flank of the whole cluster (closer flank first, ties to the right)
        // and follow its outer boundary tangent, hopping across concave notches on the same side.
        let cluster = self.connected_cluster(other, &others);
        let flank = |side: Vec3| {
            let extreme = cluster
                .iter()
                .copied()
                .max_by(|a, b| self.extent(*a, side).total_cmp(&self.extent(*b, side)))
                .unwrap_or(other);
            let extent = self.extent(extreme, side);
            let beside = extreme.at.along(side, self.gap(extreme) + SPARE);
            let forward = Vec3::new(side.x + direction.x, side.y + direction.y, 0.0);
            let past = Vec3::default()
                .direction_to(forward)
                .map_or(beside, |diag| extreme.at.along(diag, self.gap(extreme) + SPARE));
            let clear_of_others = |pt: Vec3| {
                others.iter().all(|third| cluster.contains(third) || pt.distance(third.at) >= self.gap(*third))
            };
            let is_open = is_clear_of_walls(beside)
                && is_clear_of_walls(past)
                && clear_of_others(beside)
                && clear_of_others(past);
            (is_open, extent)
        };
        let (right_open, right_extent) = flank(right);
        let (left_open, left_extent) = flank(left);
        let prefer_left = match (left_open, right_open) {
            (true, false) => true,
            (false, true) => false,
            _ => left_extent < right_extent,
        };
        let sides = if prefer_left {
            [(left, left_open), (right, right_open)]
        } else {
            [(right, right_open), (left, left_open)]
        };

        for (side, is_open) in sides {
            if !is_open {
                continue;
            }
            if let Some(to) = self.follow_contour(other, side == right, direction, reach, &cluster, &others, &settle) {
                return Step::Round(to);
            }
        }

        Step::Waits
    }

    /// How far `body`'s outer edge extends from `self.at` along `side`.
    fn extent(self, body: Self, side: Vec3) -> f64 {
        let offset = Vec3::new(body.at.x - self.at.x, body.at.y - self.at.y, 0.0);
        offset.agrees(side) + self.gap(body)
    }

    /// All stationary bodies reachable from `start` across gaps narrower than `2 * self.radius`.
    fn connected_cluster(self, start: Self, others: &[Self]) -> Vec<Self> {
        let mut cluster = vec![start];
        let mut seen = vec![false; others.len()];
        for (i, other) in others.iter().enumerate() {
            if *other == start {
                seen[i] = true;
            }
        }
        let mut head = 0;
        while head < cluster.len() {
            let cur = cluster[head];
            head += 1;
            for (i, other) in others.iter().enumerate() {
                if seen[i] || other.is_going || (cur.at.z - other.at.z).abs() >= TALL {
                    continue;
                }
                if cur.at.distance(other.at) < cur.radius + other.radius + 2.0 * self.radius {
                    seen[i] = true;
                    cluster.push(*other);
                }
            }
        }
        cluster
    }

    /// Steps along the cluster's outer boundary keeping the cluster on the chosen side.
    /// If the tangent on `current` hits a neighbour at a concave notch, hops onto that neighbour
    /// on the same side so the walker exits the pocket smoothly instead of reversing into it.
    #[expect(clippy::too_many_arguments, reason = "local contour step helper")]
    fn follow_contour(
        self,
        start: Self,
        on_right: bool,
        direction: Vec3,
        reach: f64,
        cluster: &[Self],
        others: &[Self],
        settle: &impl Fn(Vec3) -> Vec3,
    ) -> Option<Vec3> {
        let mut current = start;
        let mut visited = vec![start];
        for _ in 0..=cluster.len() {
            let out = self.at.direction_to(current.at).unwrap_or(direction);
            let round = tangent(out, on_right);
            let to = settle(self.at.along(round, reach));
            match self.blocker(to, others.iter().copied()) {
                None if to.distance(self.at) > 1e-6 => return Some(to),
                Some(hit) if !hit.is_going && !visited.contains(&hit) => {
                    visited.push(hit);
                    current = hit;
                }
                _ => break,
            }
        }
        None
    }
}

/// Unit tangent to a circle whose centre lies along `out`, keeping the circle on the left (`on_right`) or right.
fn tangent(out: Vec3, on_right: bool) -> Vec3 {
    if on_right { Vec3::new(out.y, -out.x, 0.0) } else { Vec3::new(-out.y, out.x, 0.0) }
}
