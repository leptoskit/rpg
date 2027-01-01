//! A way round everything that is in between.
//!
//! On their way somebody only goes round what is right in front of them, and the
//! story only sends people along paths where that is enough. Somebody who goes to
//! a thing wherever it lies has to look for a way first. It is the shortest over
//! squares of twenty centimetres, with every corner cut that can be.

use std::cmp::Reverse;
use std::collections::BinaryHeap;

use crate::bodies::Body;
use crate::geometry::{BODY_RADIUS, Shape, settle};
use crate::near::{Apart, Near};
use crate::{Content, State, Vec3};

/// From the middle of one square to the next, in metres.
const A_SQUARE: f64 = 0.2;

/// As far as one step goes, aslant, in metres, and a little for rounding.
pub(crate) const A_STEP: f64 = 0.283;

/// How many squares they look at on each side of where they stand. It is thirteen
/// metres.
const FAR: i32 = 65;

/// The same, in metres.
pub(crate) const AS_FAR: f64 = FAR as f64 * A_SQUARE;

/// How many squares there are in a row.
const ROW: i32 = 2 * FAR + 1;

/// What a step costs, straight and aslant.
const STRAIGHT: u32 = 10;
const ASLANT: u32 = 14;

/// How much room they leave, in metres, so that rounding never closes a way.
const SPARE: f64 = 0.02;

/// How far apart the points are at which they look whether a line is open, in metres.
const LOOKS: f64 = 0.1;

/// Less than this is rounding, in metres.
pub(crate) const A_HAIR: f64 = 1e-6;

/// Further than anybody looks, in metres.
const ANY_DISTANCE: f64 = f64::INFINITY;

/// What is in the way of somebody.
pub(crate) struct Ground<'a> {
    /// What they could get through, and keep clear of all the same.
    cloth: Near<&'a Shape>,
    bodies: Near<Body>,
    walls: Near<&'a Shape>,
    size: [f64; 2],
    /// From their middle to their edge.
    body: f64,
}

impl Ground<'_> {
    /// Whether they can be there, coming from here. Nothing can be closer than it
    /// has to be, unless they are in it already and this is further out.
    fn lets_by(&self, from: Vec3, at: Vec3) -> bool {
        let is_clear_of = |other: &Body| {
            let apart = at.distance(other.at);

            apart >= other.radius + self.body + SPARE || apart >= from.distance(other.at)
        };

        // Walls push people out, so nobody is ever in one. Right beside it, rounding
        // could say so.
        let is_out_of = |cloth: &&Shape| {
            let apart = cloth.apart(at);

            apart >= self.body || apart >= cloth.apart(from)
        };

        self.bodies.to(at).iter().all(is_clear_of)
            && self.cloth.to(at).iter().all(is_out_of)
            && settle(at, self.walls.to(at).iter().copied(), self.size).distance(at) < A_HAIR
    }

    /// Whether they can walk there in a straight line: every bit of it, to the end.
    pub(crate) fn is_open_to(&self, from: Vec3, to: Vec3) -> bool {
        let Some(way) = from.direction_to(to) else {
            return true;
        };
        let far = from.distance(to);
        let is_on_the_map = (0.0..=self.size[0]).contains(&to.x) && (0.0..=self.size[1]).contains(&to.y);

        // Most of the ground is open, and there is nothing to ask for a step there.
        let is_open_ground =
            || self.bodies.to(from).is_empty() && self.walls.to(from).is_empty() && self.cloth.to(from).is_empty();

        if far <= A_STEP && is_on_the_map && is_open_ground() {
            return true;
        }

        let on_the_way = (1..).map(|nth| f64::from(nth) * LOOKS).take_while(|gone| *gone < far);
        let mut last = from;

        on_the_way.map(|gone| from.along(way, gone)).chain([to]).all(|at| {
            let is_open = self.lets_by(last, at);
            last = at;

            is_open
        })
    }
}

/// The square that is this far east and north, if they look that far.
fn square(east: i32, north: i32) -> Option<usize> {
    let is_near = (-FAR..=FAR).contains(&east) && (-FAR..=FAR).contains(&north);

    is_near.then(|| usize::try_from((east + FAR) * ROW + north + FAR).ok()).flatten()
}

/// The points to go to, one after the other, to be somewhere that will do. `to` is
/// about where that is. `None` when there is no way, or none that is about this short,
/// in metres.
pub(crate) fn search(
    from: Vec3,
    (to, no_further): (Vec3, f64),
    will_do: impl Fn(Vec3) -> bool,
    is_open: impl Fn(Vec3, Vec3) -> bool,
) -> Option<Vec<Vec3>> {
    let at = |(east, north): (i32, i32)| {
        Vec3::new(from.x + f64::from(east) * A_SQUARE, from.y + f64::from(north) * A_SQUARE, from.z)
    };
    let squares_to = |metres: f64| (-FAR..FAR).find(|far| f64::from(*far) * A_SQUARE >= metres).unwrap_or(FAR);
    let goal = (squares_to(to.x - from.x), squares_to(to.y - from.y));
    // Along the squares it is up to a twelfth longer than straight there.
    let most = (no_further + A_SQUARE) / A_SQUARE * f64::from(STRAIGHT) * 1.1;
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

            return Some(cut_corners(&way, &is_open));
        }

        for (east, north) in [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)] {
            let there = (here.0 + east, here.1 + north);
            let Some(index) = square(there.0, there.1) else { continue };
            let costs_now = cost + if east == 0 || north == 0 { STRAIGHT } else { ASLANT };

            if costs_now >= costs[index] || f64::from(costs_now) > most || !is_open(at(here), at(there)) {
                continue;
            }

            costs[index] = costs_now;
            came_from[index] = Some(here);
            next.push(Reverse((costs_now + still_costs(there, goal), costs_now, there)));
        }
    }

    None
}

/// The points to walk to, one after the other, to be right there.
fn way_over(ground: &Ground<'_>, from: Vec3, to: Vec3, no_further: f64) -> Option<Vec<Vec3>> {
    let is_open = |from: Vec3, to: Vec3| ground.is_open_to(from, to);

    let mut way = search(from, (to, no_further), |at| at.distance(to) < A_SQUARE && is_open(at, to), is_open)?;
    way.push(to);

    Some(way)
}

impl State {
    /// The points to walk to, one after the other, to be right there.
    pub(crate) fn way_to(&self, content: &Content, who: &str, to: Vec3) -> Option<Vec<Vec3>> {
        way_over(&self.ground_for(content, who, false)?, self.cast.get(who)?.at, to, ANY_DISTANCE)
    }

    /// The same, if it is no further than this, in metres. It doesn't lead through
    /// cloth or anybody, or close past what people otherwise squeeze by.
    pub(crate) fn way_up_to(&self, content: &Content, who: &str, to: Vec3, no_further: f64) -> Option<Vec<Vec3>> {
        let (ground, from) = (self.ground_for(content, who, true)?, self.cast.get(who)?.at);
        let mut way = way_over(&ground, from, to, no_further)?;

        // The last square is no reason to turn aside.
        while let Some(before) = way.len().checked_sub(2)
            && ground.is_open_to(before.checked_sub(1).map_or(from, |nth| way[nth]), to)
        {
            way.remove(before);
        }

        Some(way)
    }

    /// Whether somebody can stand there, with nothing and nobody else in that place.
    pub(crate) fn has_room_at(&self, content: &Content, who: &str, at: Vec3) -> bool {
        let Some(person) = self.cast.get(who) else {
            return false;
        };
        let place = content.place(self);
        let body = content.cast.get(who).map_or(0.0, |entry| entry.body);
        let is_clear_of = |other: Body| at.distance(other.at) >= other.radius + body + SPARE;
        let (posts, walls): (Vec<_>, Vec<_>) = place
            .obstacles
            .iter()
            .filter(|obstacle| obstacle.is_in_the_way_of(person))
            .partition(|obstacle| obstacle.circle().is_some());

        self.furniture_bodies(content)
            .into_iter()
            .chain(self.solid_bodies(content))
            .chain(posts.into_iter().filter_map(crate::Obstacle::circle))
            .chain(self.people_beside(content, who))
            .all(is_clear_of)
            && place.barriers.iter().all(|cloth| cloth.apart(at) >= body)
            && settle(at, walls.iter().map(|obstacle| &obstacle.shape), place.size).distance(at) < A_HAIR
    }

    /// The points to walk to, one after the other, to be somewhere that will do.
    /// `to` is about where that is. `None` when there is no way.
    pub(crate) fn find_way(
        &self,
        content: &Content,
        who: &str,
        to: Vec3,
        will_do: impl Fn(Vec3) -> bool,
    ) -> Option<Vec<Vec3>> {
        let ground = self.ground_for(content, who, false)?;

        search(self.cast.get(who)?.at, (to, ANY_DISTANCE), will_do, |from, to| ground.is_open_to(from, to))
    }

    /// Everybody else who stands on the ground.
    fn people_beside(&self, content: &Content, who: &str) -> impl Iterator<Item = Body> {
        let others = self.cast.iter().filter(move |(other, person)| other.as_str() != who && person.at.z <= 0.0);

        others.map(|(other, person)| {
            let radius = content.cast.get(other).map_or(0.0, |entry| entry.body);

            Body { at: person.at, radius, is_going: false }
        })
    }

    /// What is in the way of somebody around where they are. People move, so a long way
    /// round them makes no sense. Whoever `is_careful` keeps clear of them as they stand
    /// now all the same, and of cloth.
    pub(crate) fn ground_for<'a>(&self, content: &'a Content, who: &str, is_careful: bool) -> Option<Ground<'a>> {
        let person = self.cast.get(who)?;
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

        let people = self.people_beside(content, who).filter(|_| is_careful);

        let bodies =
            self.furniture_bodies(content).into_iter().chain(self.solid_bodies(content)).chain(posts).chain(people);
        let walls = walls.into_iter().map(|obstacle| &obstacle.shape);
        let body = content.cast.get(who).map_or(0.0, |entry| entry.body);

        let cloth = place.barriers.iter().filter(|_| is_careful);

        Some(Ground {
            cloth: Near::new(cloth.collect(), body + A_STEP, person.at, AS_FAR),
            bodies: Near::new(bodies.collect(), body + SPARE + A_STEP, person.at, AS_FAR),
            walls: Near::new(walls.collect(), BODY_RADIUS + A_STEP, person.at, AS_FAR),
            size: place.size,
            body,
        })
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

/// The same way with as few points as will do, without the first.
fn cut_corners(way: &[Vec3], is_open: impl Fn(Vec3, Vec3) -> bool) -> Vec<Vec3> {
    let mut points = Vec::new();
    let mut here = 0;

    while here + 1 < way.len() {
        let ahead = (here + 2..way.len()).rev().find(|ahead| is_open(way[here], way[*ahead]));

        here = ahead.unwrap_or(here + 1);
        points.push(way[here]);
    }

    points
}
