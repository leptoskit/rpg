//! A way round everything that is in between.
//!
//! On their way somebody only goes round what is right in front of them, and the
//! story only sends people along paths where that is enough. Somebody who goes to
//! a thing wherever it lies has to look for a way first. It is the shortest over
//! squares of twenty centimetres, with every corner cut that can be.

use std::cmp::Reverse;
use std::collections::BinaryHeap;

use crate::bodies::Body;
use crate::geometry::{Shape, settle};
use crate::{Character, Content, State, Vec3};

/// From the middle of one square to the next, in metres.
const A_SQUARE: f64 = 0.2;

/// How many squares they look at on each side of where they stand. It is thirteen
/// metres.
const FAR: i32 = 65;

/// How many squares there are in a row.
const ROW: i32 = 2 * FAR + 1;

/// What a step costs, straight and aslant.
const STRAIGHT: u32 = 10;
const ASLANT: u32 = 14;

/// How much room they leave, in metres, so that rounding never closes a way.
const SPARE: f64 = 0.02;

/// What is in the way of somebody.
struct Ground<'a> {
    bodies: Vec<Body>,
    walls: Vec<&'a Shape>,
    size: [f64; 2],
    /// From their middle to their edge.
    body: f64,
}

impl Ground<'_> {
    fn is_open(&self, at: Vec3) -> bool {
        self.bodies.iter().all(|other| at.distance(other.at) >= other.radius + self.body + SPARE)
            && settle(at, self.walls.iter().copied(), self.size) == at
    }

    /// Whether they can walk there in a straight line.
    fn is_open_to(&self, from: Vec3, to: Vec3) -> bool {
        let Some(way) = from.direction_to(to) else {
            return true;
        };
        let far = from.distance(to);

        (1..).map(|nth| f64::from(nth) * A_SQUARE / 2.0).take_while(|gone| *gone < far).all(|gone| {
            // They may begin right beside something. Then the first step is away from it.
            gone < A_SQUARE || self.is_open(from.along(way, gone))
        })
    }
}

/// The square that is this far east and north, if they look that far.
fn square(east: i32, north: i32) -> Option<usize> {
    let is_near = (-FAR..=FAR).contains(&east) && (-FAR..=FAR).contains(&north);

    is_near.then(|| usize::try_from((east + FAR) * ROW + north + FAR).ok()).flatten()
}

impl State {
    /// The points to walk to, one after the other, to be somewhere that will do.
    /// `to` is about where that is. `None` when there is no way.
    pub(crate) fn way_to(
        &self,
        content: &Content,
        who: &str,
        to: Vec3,
        will_do: impl Fn(Vec3) -> bool,
    ) -> Option<Vec<Vec3>> {
        let person = self.cast.get(who)?;
        let from = person.at;
        let ground = self.ground_for(content, who, person);
        let at = |(east, north): (i32, i32)| {
            Vec3::new(from.x + f64::from(east) * A_SQUARE, from.y + f64::from(north) * A_SQUARE, from.z)
        };
        let squares_to = |metres: f64| (-FAR..FAR).find(|far| f64::from(*far) * A_SQUARE >= metres).unwrap_or(FAR);
        let goal = (squares_to(to.x - from.x), squares_to(to.y - from.y));
        let squares = usize::try_from(ROW * ROW).ok()?;
        let mut costs = vec![u32::MAX; squares];
        let mut came_from: Vec<Option<(i32, i32)>> = vec![None; squares];
        let mut next = BinaryHeap::from([Reverse((0, 0, (0, 0)))]);
        costs[square(0, 0)?] = 0;

        while let Some(Reverse((_, cost, here))) = next.pop() {
            if cost > costs[square(here.0, here.1)?] {
                continue;
            }

            if will_do(at(here)) {
                let mut way = vec![at(here)];
                let mut back = here;

                while let Some(before) = square(back.0, back.1).and_then(|index| came_from[index]) {
                    way.push(at(before));
                    back = before;
                }

                way.reverse();

                return Some(ground.cut_corners(&way));
            }

            for (east, north) in [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)] {
                let there = (here.0 + east, here.1 + north);
                let Some(index) = square(there.0, there.1) else { continue };
                let costs_now = cost + if east == 0 || north == 0 { STRAIGHT } else { ASLANT };

                if costs_now >= costs[index] || !ground.is_open(at(there)) {
                    continue;
                }

                costs[index] = costs_now;
                came_from[index] = Some(here);
                next.push(Reverse((costs_now + still_costs(there, goal), costs_now, there)));
            }
        }

        None
    }

    fn ground_for<'a>(&self, content: &'a Content, who: &str, person: &Character) -> Ground<'a> {
        let place = content.place(self);
        // To the corner of the furthest square, and a wall can be as thick as it likes.
        let furthest = f64::from(FAR) * A_SQUARE * 1.5;
        let is_near = |at: Vec3| person.at.distance(at) <= furthest;
        let walls = place.obstacles.iter().filter(|obstacle| {
            obstacle.is_in_the_way_of(person)
                && (is_near(obstacle.shape.nearest_to(person.at)) || obstacle.shape.contains(person.at))
        });
        let (posts, walls): (Vec<_>, Vec<_>) = walls.partition(|obstacle| obstacle.circle().is_some());
        let posts = posts.into_iter().filter_map(crate::Obstacle::circle);

        Ground {
            bodies: self.furniture_bodies(content).into_iter().chain(self.solid_bodies(content)).chain(posts).collect(),
            walls: walls.into_iter().map(|obstacle| &obstacle.shape).collect(),
            size: place.size,
            body: content.cast.get(who).map_or(0.0, |entry| entry.body),
        }
    }
}

/// The least that the rest of the way can cost, as if nothing were in between. It
/// is less by as far as anybody can reach, because near is enough.
fn still_costs(here: (i32, i32), goal: (i32, i32)) -> u32 {
    /// As many squares, aslant.
    const REACH: u32 = 5 * ASLANT;

    let (east, north) = (goal.0.abs_diff(here.0), goal.1.abs_diff(here.1));
    let (long, short) = (east.max(north), east.min(north));

    (STRAIGHT * (long - short) + ASLANT * short).saturating_sub(REACH)
}

impl Ground<'_> {
    /// The same way with as few points as will do, without the first.
    fn cut_corners(&self, way: &[Vec3]) -> Vec<Vec3> {
        let mut points = Vec::new();
        let mut here = 0;

        while here + 1 < way.len() {
            let ahead = (here + 2..way.len()).rev().find(|ahead| self.is_open_to(way[here], way[*ahead]));

            here = ahead.unwrap_or(here + 1);
            points.push(way[here]);
        }

        points
    }
}
