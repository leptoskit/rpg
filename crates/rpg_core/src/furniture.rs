//! Things that stand in the way, and give.
//!
//! Anything with a `make` is solid. Everybody walks round it, as they walk round
//! each other, and only the boy can be steered straight into it. That is a push
//! like any other: it slides, or it goes over and lies there, and falls on
//! whatever stood next to it.
//!
//! A thing that is `solid` is in the way too, and doesn't give: see `solid.rs`.
//! Nothing comes to rest in a wall or in one of those, or goes through it to get
//! where it stops. Rather than that, it stops sooner, or stays on its feet.
//!
//! The rules settle all of that on the tick of the push. The fall itself is for
//! whoever draws it, and only the tick it lands on is kept, because what it comes
//! down on is pushed then. So a game can be saved in the middle of a fall.

use serde::{Deserialize, Serialize};

use crate::action::COMPASS;
use crate::bodies::Body;
use crate::geometry::{BODY_RADIUS, Shape, settle_with};
use crate::make::Make;
use crate::near::{Apart, Near};
use crate::way::{A_HAIR, A_STEP, AS_FAR, search};
use crate::{Content, Event, Going, HERO, Heading, Pace, State, TICKS_PER_SECOND, Vec3, ticks};

/// How much of somebody's weight and speed goes into what they walk into, when
/// they feel it and check their step, and when they run.
const PUTS_IN: [f64; 2] = [0.1, 0.25];

/// The most that fall one on top of the other from one push.
const DEEPEST: u8 = 3;

/// Less than this is not a move, in metres.
const STIRS: f64 = 0.001;

/// For how long it has to have been still before it is a new scrape, in seconds.
const ONE_SCRAPE: f64 = 0.5;

/// How long somebody stands in front of a thing before they move it, in seconds.
const PATIENCE: f64 = 2.0;

/// How far off somebody moves a thing, or the rules look for a better place for
/// one, in metres, and in how many steps.
const ASIDE: f64 = 2.0;
const STEPS: u8 = 20;

/// How far somebody moves a thing in one pull, in metres.
const A_PULL: f64 = 1.0;
const TENTHS: u8 = 10;

/// How far from the rules' own answer the engine may say that something stopped,
/// in metres.
const NEAR_ENOUGH: f64 = 1.0;

/// How far into a wall the engine can have put it, in metres. Its legs are not a
/// circle.
const ROUGHLY: f64 = 0.01;

/// How much room is left between what was pushed and what stopped it, in metres. Bark
/// isn't smooth.
const CLEAR: f64 = 0.005;

/// How much shorter the next place is where it could come down, in metres, and how
/// many of those there are.
const A_STOP: f64 = 0.01;
const MOST_STOPS: u8 = 200;

/// How much room people need to get past, in metres.
const TO_PASS: f64 = 2.0 * BODY_RADIUS;

/// A spot of this radius is a place to stand, in metres. In a wider one there is
/// room beside anything.
pub(crate) const A_PLACE_TO_STAND: f64 = 0.5;

/// One thing on the map that has a make.
#[derive(Clone, Debug)]
pub(crate) struct Furniture {
    pub(crate) id: String,
    pub(crate) make: Make,
    /// Where it is at first.
    pub(crate) at: Vec3,
    /// The word for it when it lies on its side.
    pub(crate) over: String,
}

/// Something is on its way down, or along the ground.
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Falling {
    /// Where it stood.
    pub from: Vec3,
    /// The tick it lands on. Whatever it comes down on is pushed then.
    pub lands: u64,
    /// How many have fallen before it, one on top of the other.
    #[serde(default, skip_serializing_if = "is_the_first")]
    pub after: u8,
}

#[expect(clippy::trivially_copy_pass_by_ref, reason = "serde asks for a reference")]
fn is_the_first(after: &u8) -> bool {
    *after == 0
}

/// A push, just under the rim.
#[derive(Clone, Copy)]
struct Push<'a> {
    /// The way it goes, one metre long.
    way: Vec3,
    /// Newton seconds.
    hard: f64,
    /// Who or what gave it.
    by: Option<&'a str>,
    /// How many have fallen before it.
    after: u8,
}

/// What one thing could come up against.
pub(crate) struct Room<'a> {
    walls: Vec<&'a Shape>,
    /// What doesn't give and is not a wall.
    solid: Vec<Shape>,
    /// People, and everything else that is solid and can move.
    others: Vec<Shape>,
    size: [f64; 2],
}

impl Room<'_> {
    /// The same, but with this in it that doesn't give.
    pub(crate) fn with_solid(self, solid: Vec<Shape>) -> Self {
        Self { solid, ..self }
    }

    /// What never gives.
    fn fixed(&self) -> impl Iterator<Item = &Shape> + Clone {
        self.walls.iter().copied().chain(&self.solid)
    }

    /// Whether any of it would be in something that never gives. A circle has no
    /// corners, and what lies on its side does.
    fn is_buried(&self, make: &Make, at: Vec3, over: Option<Vec3>) -> bool {
        let footprint = make.footprint(at, over);

        footprint.iter().any(|ground| match ground {
            Shape::Circle { radius, .. } => self.fixed().any(|it| it.is_between(at, at, radius - ROUGHLY)),
            _ => self.fixed().any(|it| it.overlaps(ground, ROUGHLY)),
        })
    }

    /// Whether it would have to go through something that never gives, to get from
    /// here to there in a straight line. What it is in already it may leave.
    pub(crate) fn is_walled(&self, make: &Make, from: Vec3, to: Vec3) -> bool {
        let room = make.radius() - ROUGHLY;

        self.fixed().any(|it| it.is_between(from, to, room) && !it.is_between(from, from, room))
    }

    /// Whether it would strike something that never gives, on its way down to there or
    /// where it lies. What it stood in already it may leave.
    fn is_struck(&self, make: &Make, (from, at): (Vec3, Vec3), over: Option<Vec3>) -> bool {
        let footprint = make.footprint(at, over);

        self.is_walled(make, from, at)
            || footprint.iter().any(|ground| self.fixed().any(|it| it.overlaps(ground, -CLEAR)))
    }

    /// Whether something would stop it on its way along the ground to there. What it is
    /// in or up against already it may leave, and not go further into.
    fn is_stopped(&self, make: &Make, (from, at): (Vec3, Vec3), over: Option<Vec3>) -> bool {
        let room = make.radius() - A_HAIR;
        let (before, after) = (make.footprint(from, over), make.footprint(at, over));
        let leaves = |it: &Shape| it.apart(at) >= it.apart(from) - A_HAIR;
        let is_hit = |it: &Shape| it.is_between(from, at, room) && !(it.is_between(from, from, room) && leaves(it));
        let is_in = |it: &Shape, footprint: &[Shape]| footprint.iter().any(|ground| it.overlaps(ground, -CLEAR));

        self.fixed().chain(&self.others).any(is_hit)
            || self.fixed().any(|it| is_in(it, &after) && !(is_in(it, &before) && leaves(it)))
    }

    /// Where it ends up when it tries to be there.
    fn settle(&self, make: &Make, at: Vec3, over: Option<Vec3>) -> Vec3 {
        let shapes = || self.fixed().chain(&self.others);
        let mut settled = at;

        for nth in 0..make.circles(at, over).count() {
            let Some(middle) = make.circles(settled, over).nth(nth) else { continue };
            let to = settle_with(middle, make.radius(), shapes(), self.size);

            settled = Vec3::new(settled.x + (to.x - middle.x), settled.y + (to.y - middle.y), settled.z);
        }

        settled
    }

    /// Whether it closes a way through: there are two walls that people can get
    /// between, and not enough room is left at either.
    fn is_narrow(&self, make: &Make, at: Vec3, over: Option<Vec3>) -> bool {
        make.circles(at, over).any(|middle| {
            let is_close = |wall: &&&Shape| middle.distance(wall.nearest_to(middle)) - make.radius() < TO_PASS;
            let close: Vec<&&Shape> = self.walls.iter().filter(is_close).collect();
            // From one to the other and back finds where they are closest. In a corner
            // they meet, and nobody was going through there.
            let is_a_way = |one: &Shape, other: &Shape| {
                let here = one.nearest_to(other.nearest_to(one.nearest_to(middle)));

                here.distance(other.nearest_to(here)) >= TO_PASS
            };

            close.iter().enumerate().any(|(index, one)| close[index + 1..].iter().any(|other| is_a_way(one, other)))
        })
    }
}

/// Points further and further off, in eight directions, and then in the eight
/// between those. Beside something long there can be room in one of them only.
fn around(at: Vec3) -> impl Iterator<Item = Vec3> {
    let between = |(nth, (_, x, y)): (usize, &(&str, f64, f64))| {
        let (_, next_x, next_y) = COMPASS[(nth + 1) % COMPASS.len()];

        Vec3::default().direction_to(Vec3::new(x + next_x, y + next_y, 0.0)).unwrap_or_default()
    };
    let eight = COMPASS.iter().map(|(_, x, y)| Vec3::new(*x, *y, 0.0)).collect::<Vec<_>>();
    let others = COMPASS.iter().enumerate().map(between).collect::<Vec<_>>();

    [eight, others].into_iter().flat_map(move |ways| {
        (1..=STEPS).flat_map(move |step| {
            let far = ASIDE * f64::from(step) / f64::from(STEPS);

            ways.clone().into_iter().map(move |way| at.along(way, far))
        })
    })
}

/// Whether anything is in the way from here to there, a step at a time. What it is in
/// already it may leave.
fn is_blocked(make: &Make, from: Vec3, to: Vec3, close: &Near<&Shape>) -> bool {
    let room = make.radius() - ROUGHLY;
    let is_blocked = |from: Vec3, to: Vec3| {
        close.to(from).iter().any(|it| it.is_between(from, to, room) && !it.is_between(from, from, room))
    };
    let Some(way) = from.direction_to(to) else {
        return false;
    };
    let far = from.distance(to);
    let mut last = from;
    let steps = (1..).map(|nth| f64::from(nth) * A_STEP).take_while(|gone| *gone < far);

    steps.map(|gone| from.along(way, gone)).chain([to]).any(|at| is_blocked(std::mem::replace(&mut last, at), at))
}

/// Where something is that has gone this far along a way, or the end of it.
fn gone(from: Vec3, way: &[Vec3], far: f64) -> Vec3 {
    let (mut at, mut left) = (from, far);

    for next in way {
        let long = at.distance(*next);

        if let Some(way) = at.direction_to(*next).filter(|_| long > left) {
            return at.along(way, left);
        }

        (at, left) = (*next, left - long);
    }

    at
}

impl State {
    /// Where something with a make is, if nobody is holding it, and which way it
    /// lies if it is over.
    pub(crate) fn stands(&self, furniture: &Furniture) -> Option<(Vec3, Option<Vec3>)> {
        match self.things.get(&furniture.id) {
            Some(thing) if thing.held_by.is_some() => None,
            Some(thing) => Some((thing.at.unwrap_or(furniture.at), thing.over)),
            None => Some((furniture.at, None)),
        }
    }

    /// The circles that one of them fills, as bodies that stand still.
    fn bodies_of(&self, furniture: &Furniture) -> impl Iterator<Item = Body> + use<> {
        let radius = furniture.make.radius();
        let circles = self.stands(furniture).map(|(at, over)| furniture.make.circles(at, over));

        circles.into_iter().flatten().map(move |at| Body { at: Vec3 { z: 0.0, ..at }, radius, is_going: false })
    }

    /// Everything with a make that is in somebody's way.
    pub(crate) fn furniture_bodies(&self, content: &Content) -> Vec<Body> {
        content.place(self).furniture.iter().flat_map(|furniture| self.bodies_of(furniture)).collect()
    }

    pub(crate) fn is_sat_on(&self, id: &str) -> bool {
        self.cast.values().any(|person| person.sits_on.as_deref() == Some(id))
    }

    /// Everything that could stop one of them, apart from whoever pushes it.
    pub(crate) fn room_for<'a>(&self, content: &'a Content, id: &str, by: Option<&str>, with_things: bool) -> Room<'a> {
        let place = content.place(self);
        let people = self.cast.iter().filter(|(who, person)| Some(who.as_str()) != by && person.at.z <= 0.0);
        let people = people.map(|(who, person)| Shape::Circle {
            centre: [person.at.x, person.at.y],
            radius: content.cast.get(who).map_or(0.0, |entry| entry.body),
        });
        let things = place.furniture.iter().filter(|other| with_things && other.id != id);
        // What lies on its side has corners, and nothing is left on top of those.
        let things = things.filter_map(|other| self.stands(other).map(|(at, over)| other.make.footprint(at, over)));

        Room {
            walls: place.obstacles.iter().map(|obstacle| &obstacle.shape).collect(),
            solid: self.solid_shapes(content, None),
            others: people.chain(things.flatten()).collect(),
            size: place.size,
        }
    }

    /// Whether it is on a spot that a quest needs.
    fn is_on_a_spot(&self, content: &Content, make: &Make, at: Vec3, over: Option<Vec3>) -> bool {
        let spots = &content.place(self).kept_clear;
        let room = make.radius() + BODY_RADIUS;

        make.circles(at, over).any(|middle| spots.iter().any(|spot| spot.distance(middle) < room))
    }

    /// Whether it can be there at all: clear of walls, of people, and of the spots that
    /// a quest needs.
    fn is_free(&self, content: &Content, make: &Make, (at, over): (Vec3, Option<Vec3>), room: &Room<'_>) -> bool {
        at.distance(room.settle(make, at, over)) < STIRS
            && !room.is_buried(make, at, over)
            && !self.is_on_a_spot(content, make, at, over)
    }

    /// Whether it can be left there: clear of walls, of people, of the spots that a
    /// quest needs, and of doorways.
    pub(crate) fn is_good_place(
        &self,
        content: &Content,
        furniture: &Furniture,
        (at, over): (Vec3, Option<Vec3>),
        room: &Room<'_>,
    ) -> bool {
        let make = &furniture.make;

        self.is_free(content, make, (at, over), room) && !room.is_narrow(make, at, over)
    }

    /// The closest it can be to there without being in anybody's way: clear of
    /// walls, of people, of the spots that a quest needs, and of doorways. If that
    /// is nowhere near, there is no answer.
    fn rest_near(
        &self,
        content: &Content,
        furniture: &Furniture,
        (at, over): (Vec3, Option<Vec3>),
        room: &Room<'_>,
        is_wanted: impl Fn(Vec3) -> bool,
    ) -> Option<Vec3> {
        let is_good = |to: Vec3| self.is_good_place(content, furniture, (to, over), room) && is_wanted(to);
        let first = room.settle(&furniture.make, at, over);

        if is_good(first) {
            return Some(first);
        }

        around(at).find(|to| is_good(*to))
    }

    /// As far along its way as it gets, up to there, before it strikes something. It
    /// never slides along what it strikes. By a door, or where somebody has to stand,
    /// there is nothing to strike, and it may come to rest to the side if that will do.
    /// `None` when there is nowhere for it to stop.
    #[expect(clippy::too_many_arguments, reason = "a fall and a slide differ in what stops them")]
    fn stop_short(
        &self,
        content: &Content,
        furniture: &Furniture,
        (from, over): (Vec3, Option<Vec3>),
        (way, far): (Vec3, f64),
        room: &Room<'_>,
        is_open: impl Fn(Vec3) -> bool,
        will_do: impl Fn(Vec3) -> bool,
    ) -> Option<Vec3> {
        let shorter = (0..=MOST_STOPS).map(|nth| far - f64::from(nth) * A_STOP).take_while(|far| *far > 0.0);
        let mut open = shorter.chain([0.0]).map(|far| from.along(way, far)).filter(|at| is_open(*at)).peekable();
        let first = *open.peek()?;
        let good = open.find(|at| self.is_good_place(content, furniture, (*at, over), room));

        good.or_else(|| self.rest_near(content, furniture, (first, over), room, |at| is_open(at) && will_do(at)))
    }

    /// The rules have moved something. What the engine said before is over.
    pub(crate) fn place_at(&mut self, id: &str, at: Vec3) {
        let thing = self.things.entry(id.to_owned()).or_default();

        thing.at = Some(at);
        thing.ours = None;
    }

    /// It is somewhere else now, or as close to there as people and walls leave room.
    /// What somebody does by hand never goes through a wall.
    pub(crate) fn put_back(&mut self, content: &Content, id: &str, at: Vec3, is_by_hand: bool) {
        let furniture = content.place(self).furniture(id);
        let at = furniture.map_or(at, |furniture| {
            let over = self.things.get(id).and_then(|thing| thing.over);
            let room = self.room_for(content, id, None, true);

            let from = self.stands(furniture).filter(|_| is_by_hand).map(|(from, _)| from);
            let is_open = |to: Vec3| from.is_none_or(|from| !room.is_walled(&furniture.make, from, to));

            self.rest_near(content, furniture, (at, over), &room, is_open).unwrap_or(at)
        });

        self.place_at(id, at);
    }

    /// Whether one pull gets it there, with nothing in between that it can't go through.
    pub(crate) fn is_one_pull_from(&self, content: &Content, id: &str, to: Vec3) -> bool {
        let furniture = content.place(self).furniture(id);
        let stands = furniture.and_then(|furniture| Some((&furniture.make, self.stands(furniture)?.0)));

        stands.is_none_or(|(make, at)| {
            at.distance(to) <= A_PULL && !self.room_for(content, id, None, false).is_walled(make, at, to)
        })
    }

    /// Somebody takes hold of it and brings it closer to there, as far as one pull
    /// goes, on the shortest way that never goes through anything. They leave it
    /// where it is in nobody's way. Returns whether it got any closer.
    pub(crate) fn pull_towards(
        &mut self,
        content: &Content,
        id: &str,
        to: Vec3,
        by: &str,
        events: &mut Vec<Event>,
    ) -> bool {
        let Some(furniture) = content.place(self).furniture(id) else {
            return false;
        };
        let Some((from, over)) = self.stands(furniture) else {
            return false;
        };
        let make = &furniture.make;
        let (to_pass, to_stay) = (self.room_for(content, id, Some(by), true), self.room_for(content, id, None, true));
        let close = Near::new(to_pass.fixed().chain(&to_pass.others).collect(), make.radius() + A_STEP, from, AS_FAR);
        let is_open = |from: Vec3, to: Vec3| !is_blocked(make, from, to, &close);
        let is_good = |at: Vec3| self.is_good_place(content, furniture, (at, over), &to_stay);
        // From there the last pull gets it home.
        let will_do = |at: Vec3| at.distance(to) <= A_PULL && !to_pass.is_walled(make, at, to) && is_good(at);
        let way = if is_open(from, to) { Some(vec![to]) } else { search(from, (to, f64::INFINITY), will_do, is_open) };

        // Between two walls it is in the way, but only until the next pull.
        let is_free = |at: Vec3| self.is_free(content, make, (at, over), &to_stay);
        // A little more than one pull gets it past a spot that has to stay clear.
        let stops = way.map_or_else(Vec::new, |way| {
            let pulls = (1..=TENTHS).rev().chain(TENTHS + 1..=TENTHS + 2);

            pulls.map(|tenths| gone(from, &way, A_PULL * f64::from(tenths) / f64::from(TENTHS))).collect()
        });
        let Some(at) = stops.iter().find(|at| is_good(**at)).or_else(|| stops.iter().find(|at| is_free(**at))) else {
            return false;
        };

        self.slide_to(id, (from, *at), Some(by), events);

        true
    }

    /// Somebody, or something that fell, pushes it. It slides, goes over, or stays.
    fn push(&mut self, content: &Content, furniture: &Furniture, push: Push<'_>, events: &mut Vec<Event>) {
        // On its way down it is out of everybody's reach, until it lies there.
        let is_falling = self.things.get(&furniture.id).is_some_and(|thing| thing.falling.is_some());
        let Some((from, over)) = self.stands(furniture).filter(|_| !is_falling && !self.is_sat_on(&furniture.id))
        else {
            return;
        };

        let enough = furniture.make.goes_over_at().filter(|enough| over.is_none() && push.hard >= *enough);

        if enough.is_some_and(|enough| self.go_over(content, furniture, push, enough, events)) {
            return;
        }

        let far = furniture.make.slides(push.hard);

        if far < STIRS {
            return;
        }

        let room = self.room_for(content, &furniture.id, None, true);
        let is_open = |at: Vec3| !room.is_stopped(&furniture.make, (from, at), over);
        let at = self.stop_short(content, furniture, (from, over), (push.way, far), &room, is_open, |_| true);

        if let Some(at) = at.filter(|at| at.distance(from) >= STIRS) {
            self.slide_to(&furniture.id, (from, at), push.by, events);
        }
    }

    /// It is further along now. While it is pushed along, only the start is an event.
    pub(crate) fn slide_to(&mut self, id: &str, (from, at): (Vec3, Vec3), by: Option<&str>, events: &mut Vec<Event>) {
        self.place_at(id, at);

        let tick = self.tick;
        let thing = self.things.entry(id.to_owned()).or_default();
        let is_new = thing.slid.is_none_or(|slid| tick.saturating_sub(slid) >= u64::from(ticks(ONE_SCRAPE)));
        thing.slid = Some(tick);

        if is_new {
            events.push(Event::Slid { thing: id.to_owned(), from, at, by: by.map(str::to_owned) });
        }
    }

    /// It goes over its edge and lies there. Returns whether there was room to.
    fn go_over(
        &mut self,
        content: &Content,
        furniture: &Furniture,
        push: Push<'_>,
        enough: f64,
        events: &mut Vec<Event>,
    ) -> bool {
        let Some((from, _)) = self.stands(furniture) else {
            return false;
        };
        let make = &furniture.make;
        let far = make.reaches() + make.slides(push.hard - enough);
        let over = Some(push.way);
        // Other things are no reason to stop. It comes down on them.
        let room = self.room_for(content, &furniture.id, None, false);
        // What it strikes on its way down stops it there. It comes down short of that,
        // and its feet slip back if they have to.
        let is_open = |at: Vec3| !room.is_struck(make, (from, at), over);
        let is_over = |at: Vec3| Vec3::new(at.x - from.x, at.y - from.y, 0.0).agrees(push.way) > make.stands.edge;
        let Some(at) = self.stop_short(content, furniture, (from, over), (push.way, far), &room, is_open, is_over)
        else {
            return false;
        };

        self.lie_down(furniture, (from, at), push, events);

        true
    }

    fn lie_down(&mut self, furniture: &Furniture, (from, at): (Vec3, Vec3), push: Push<'_>, events: &mut Vec<Event>) {
        let id = &furniture.id;
        let seconds = furniture.make.falls_for(push.hard.max(furniture.make.goes_over_at().unwrap_or(0.0)));
        let lands = self.tick + u64::from(ticks(seconds));

        self.change(id, Some(furniture.over.clone()));
        self.place_at(id, at);
        let thing = self.things.entry(id.clone()).or_default();
        thing.over = Some(push.way);
        thing.slid = None;
        thing.falling = Some(Falling { from, lands, after: push.after });
        events.push(Event::WentOver {
            thing: id.clone(),
            from,
            at,
            way: push.way,
            seconds,
            by: push.by.map(str::to_owned),
        });
    }

    /// The word for how it is has changed. If that is the word for lying on its
    /// side, it does, and if it isn't any longer, somebody has set it up.
    /// It goes over the way that somebody pushed it, or away from them.
    pub(crate) fn lie_as_it_says(
        &mut self,
        content: &Content,
        id: &str,
        (by, way): (Option<&str>, Option<Vec3>),
        events: &mut Vec<Event>,
    ) {
        let Some(furniture) = content.place(self).furniture(id) else {
            return;
        };
        let lies = self.things.get(id).is_some_and(|thing| thing.over.is_some());
        let should = self.how_is(content, id) == Some(furniture.over.as_str());

        if should && !lies {
            let Some((from, _)) = self.stands(furniture) else {
                return;
            };
            let enough = furniture.make.goes_over_at().unwrap_or(0.0);
            let way = way.unwrap_or_else(|| self.away_from(by.unwrap_or(HERO), from));
            let push = Push { way, hard: enough, by, after: 0 };

            if !self.go_over(content, furniture, push, enough, events) {
                let room = self.room_for(content, id, None, true);
                let is_open = |to: Vec3| !room.is_walled(&furniture.make, from, to);
                let near = self.rest_near(content, furniture, (from, Some(push.way)), &room, is_open);

                self.lie_down(furniture, (from, near.unwrap_or(from)), push, events);
            }
        } else if lies && !should {
            let thing = self.things.entry(id.to_owned()).or_default();
            thing.over = None;
            thing.falling = None;
            thing.slid = None;
            let at = self.locate(content, id).unwrap_or_default();

            events.push(Event::StoodUp { thing: id.to_owned(), at, by: by.map(str::to_owned) });
        }
    }

    /// Away from somebody, or north if they are right on top of it or not here.
    pub(crate) fn away_from(&self, who: &str, at: Vec3) -> Vec3 {
        let person = self.cast.get(who);

        person.and_then(|person| person.at.direction_to(at)).unwrap_or(Vec3::new(0.0, 1.0, 0.0))
    }

    /// Somebody pushes it with their hands, this hard, and this way or away from them.
    pub(crate) fn shove(
        &mut self,
        content: &Content,
        id: &str,
        (by, way): (&str, Option<Vec3>),
        hard: f64,
        events: &mut Vec<Event>,
    ) {
        if let Some(furniture) = content.place(self).furniture(id)
            && let Some((at, _)) = self.stands(furniture)
        {
            let way = way.unwrap_or_else(|| self.away_from(by, at));
            let push = Push { way, hard, by: Some(by), after: 0 };

            self.push(content, furniture, push, events);
        }
    }

    /// He is about to walk into something, if he is steered that way. Somebody on
    /// their way to a place looks where they are going, and walks round.
    pub(crate) fn walk_into_things(&mut self, content: &Content, events: &mut Vec<Event>) {
        let place = content.place(self);
        let Some(Going { heading: Heading::Direction(to), pace }) = &self.hero().going else {
            return;
        };
        let (Some(way), Some(entry)) = (Vec3::default().direction_to(*to), content.cast.get(HERO)) else {
            return;
        };

        let speed = entry.speed(*pace);
        let [walking, running] = PUTS_IN;
        let share = if *pace == Pace::Run { running } else { walking };
        let him = Body { at: self.hero().at, radius: entry.body, is_going: true };
        let ahead = him.at.along(way, speed / f64::from(TICKS_PER_SECOND));

        for furniture in &place.furniture {
            let hit = him.blocker(ahead, self.bodies_of(furniture));

            // Only what goes straight into it counts.
            if let Some(straight) = hit.and_then(|hit| him.at.direction_to(hit.at)) {
                let hard = entry.weight * speed * share * way.agrees(straight);

                self.push(content, furniture, Push { way: straight, hard, by: Some(HERO), after: 0 }, events);
            }
        }
    }

    /// Whoever has stood in front of something for too long bends down and moves it
    /// out of their way.
    pub(crate) fn make_way(&mut self, content: &Content, events: &mut Vec<Event>) {
        let has_had_enough = |(_, person): &(&String, &crate::Character)| person.blocked_ticks >= ticks(PATIENCE);
        let Some(who) = self.cast.iter().find(has_had_enough).map(|(who, _)| who.clone()) else {
            return;
        };
        let (Some(person), Some(entry)) = (self.cast.get_mut(&who), content.cast.get(&who)) else {
            return;
        };

        person.blocked_ticks = 0;
        let (from, ahead) = (person.at, person.facing);
        let way = Vec3::default().direction_to(ahead).unwrap_or_default();
        let him = Body { at: from, radius: entry.body, is_going: true };
        let to_it = |furniture: &&Furniture| {
            let near = self.bodies_of(furniture).filter(|body| him.is_beside(*body));

            near.map(|body| from.distance(body.at) - body.radius).min_by(f64::total_cmp)
        };
        let near = content.place(self).furniture.iter().filter(|furniture| !self.is_sat_on(&furniture.id));
        let nearest = near.filter_map(|furniture| Some((to_it(&furniture)?, furniture)));
        let Some((_, furniture)) = nearest.min_by(|(one, _), (other, _)| one.total_cmp(other)) else {
            return;
        };
        let Some((at, over)) = self.stands(furniture) else {
            return;
        };

        // Nothing of it can be left on the line he means to take, or so close to him
        // that he is still up against it.
        let on_his_way = from.along(way, 2.0 * ASIDE);
        let room = self.room_for(content, &furniture.id, None, true);
        let reach = entry.body.max(BODY_RADIUS) + furniture.make.radius();
        let is_aside = |to: Vec3| {
            furniture.make.circles(to, over).all(|middle| {
                let it = Shape::Circle { centre: [middle.x, middle.y], radius: reach };

                let body = Body { at: middle, radius: furniture.make.radius(), is_going: false };

                !it.is_between(from, on_his_way, 0.0) && !him.is_beside(body)
            })
        };
        // In a corridor there may be no good place. Behind him is better than here.
        let anywhere = || {
            around(at).find(|to| {
                to.distance(room.settle(&furniture.make, *to, over)) < STIRS
                    && !room.is_buried(&furniture.make, *to, over)
                    && is_aside(*to)
            })
        };

        // They would rather not lift it over anything.
        let is_open = |to: Vec3| is_aside(to) && !room.is_walled(&furniture.make, at, to);
        let near = self.rest_near(content, furniture, (at, over), &room, is_open);
        let near = near.or_else(|| self.rest_near(content, furniture, (at, over), &room, is_aside));

        if let Some(to) = near.or_else(anywhere) {
            self.slide_to(&furniture.id, (at, to), Some(&who), events);
        }
    }

    /// Whatever has come down by now pushes what it came down on, the nearest first.
    pub(crate) fn land(&mut self, content: &Content, events: &mut Vec<Event>) {
        for furniture in &content.place(self).furniture {
            let Some(thing) = self.things.get_mut(&furniture.id) else { continue };
            let Some(Falling { from, after, .. }) = thing.falling.filter(|falling| falling.lands <= self.tick) else {
                continue;
            };
            let (at, over) = (thing.at.unwrap_or(furniture.at), thing.over);

            thing.falling = None;
            events.push(Event::CameToRest { thing: furniture.id.clone(), at });

            let Some(way) = over.filter(|_| after + 1 < DEEPEST) else { continue };
            let far = at.along(way, furniture.make.stands.high / 2.0);
            let is_under = |body: Body| {
                let it = Shape::Circle { centre: [body.at.x, body.at.y], radius: body.radius };

                it.is_between(from, far, furniture.make.radius()).then(|| from.distance(body.at))
            };
            let others = content.place(self).furniture.iter().filter(|other| other.id != furniture.id);
            let mut under: Vec<(f64, &Furniture)> = others
                .filter_map(|other| Some((self.bodies_of(other).filter_map(is_under).min_by(f64::total_cmp)?, other)))
                .collect();
            under.sort_by(|(one, _), (other, _)| one.total_cmp(other));

            for (_, other) in under {
                let push = Push { way, hard: furniture.make.lands_with(), by: Some(&furniture.id), after: after + 1 };

                self.push(content, other, push, events);
            }
        }
    }

    /// The engine says where something stopped. What happened on the way is its
    /// business. Where it is now is ours, or a replay would differ. So its word
    /// counts as long as it is close to our own answer, and in nobody's way.
    /// Otherwise ours stands, and the picture has to go there.
    pub(crate) fn come_to_rest(
        &mut self,
        content: &Content,
        id: &str,
        at: Vec3,
        over: Option<Vec3>,
        events: &mut Vec<Event>,
    ) -> Result<(), String> {
        let place = content.place(self);
        let thing = place.things.get(id).ok_or_else(|| format!("there is no thing called \"{id}\" here"))?;
        let furniture = place.furniture(id);

        if !thing.loose && furniture.is_none() {
            return Err(format!("{} is not `loose`, so it cannot have moved", thing.name));
        }

        let changed = self.things.get(id);

        if changed.is_some_and(|thing| thing.held_by.is_some()) {
            return Err(format!("{} is in somebody's hands", thing.name));
        }

        let now = self.now_at(id, thing);
        let ours = changed.and_then(|thing| thing.ours).unwrap_or(now);
        // Whether it lies down is for the rules to say. Which way is for the engine.
        let lies = changed.and_then(|thing| thing.over);
        let over = lies.and_then(|lies| Vec3::default().direction_to(over?).or(Some(lies))).or(lies);
        let is_on_the_map = at.x >= 0.0 && at.y >= 0.0 && at.x <= place.size[0] && at.y <= place.size[1];
        // A stone in the creek can lie anywhere in the creek.
        let is_in_something = |wall: &crate::Obstacle| wall.shape.contains(at) && !wall.shape.contains(ours);
        let is_in_the_way = match furniture {
            Some(Furniture { make, .. }) => {
                let room = Room { others: Vec::new(), ..self.room_for(content, id, None, false) };

                room.settle(make, at, over).distance(at) > ROUGHLY
                    || room.is_buried(make, at, over)
                    || self.is_on_a_spot(content, make, at, over)
                    || room.is_narrow(make, at, over)
            }
            None => place.obstacles.iter().any(is_in_something),
        };

        let at = if is_on_the_map && at.distance(ours) <= NEAR_ENOUGH && !is_in_the_way {
            let thing = self.things.entry(id.to_owned()).or_default();
            thing.at = Some(at);
            thing.over = over;
            thing.ours = Some(ours);

            at
        } else {
            now
        };

        events.push(Event::CameToRest { thing: id.to_owned(), at });

        Ok(())
    }
}
