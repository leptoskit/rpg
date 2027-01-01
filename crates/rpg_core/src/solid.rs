//! What is solid, and doesn't give, such as a log.
//!
//! It takes up a row of circles between its two ends. Where it can be in more
//! than one place, it is the state that says which, and the loader holds that to
//! what `shows` does to the model. When it rolls, it takes what stands in front
//! of it along. When that can't go anywhere, or somebody stands there, it stays.

use crate::bodies::Body;
use crate::furniture::Furniture;
use crate::geometry::Shape;
use crate::{Content, Event, Solid, State, Vec3};

/// How far apart the circles are, compared with how thick it is. At this, its side
/// is straight to a centimetre or so.
const IN_A_ROW: f64 = 0.75;

/// How far something is taken along at most, in metres, and in how many steps.
const ALONG: f64 = 1.0;
const STEPS: u8 = 50;

/// Something that has to go from here to there.
pub(crate) struct Shift {
    id: String,
    from: Vec3,
    to: Vec3,
}

impl Solid {
    /// The middles of its two ends when it is like this.
    fn ends(&self, is: Option<&str>) -> [Vec3; 2] {
        let [east, north] = is.and_then(|is| self.moved.get(is)).copied().unwrap_or_default();

        self.ends.map(|[x, y]| Vec3::new(x + east, y + north, 0.0))
    }

    /// All the ground under it when it is like this. People slip past the corners of
    /// its ends, which are flat. What lies on the ground would show there.
    fn footprint(&self, is: Option<&str>) -> Shape {
        let [from, to] = self.ends(is);
        let way = from.direction_to(to).unwrap_or_default();
        let aside = Vec3::new(-way.y, way.x, 0.0);
        let corners = [(from, -1.0), (to, -1.0), (to, 1.0), (from, 1.0)].map(|(end, side)| {
            let corner = end.along(aside, side * self.radius);

            [corner.x, corner.y]
        });

        Shape::outline(corners.to_vec())
    }

    /// The circles that it fills when it is like this, from one end to the other.
    fn bodies(&self, is: Option<&str>) -> impl Iterator<Item = Body> + use<> {
        let [from, to] = self.ends(is);
        let radius = self.radius;
        // The first and the last just reach its ends.
        let long = from.distance(to) - 2.0 * radius;
        let way = from.direction_to(to).unwrap_or_default();
        let gaps = (1..u8::MAX).find(|gaps| long / f64::from(*gaps) <= radius * IN_A_ROW).unwrap_or(u8::MAX);

        (0..=gaps).map(move |nth| {
            let far = radius + long * f64::from(nth) / f64::from(gaps);

            Body { at: from.along(way, far), radius, is_going: false }
        })
    }
}

fn circle(body: Body) -> Shape {
    Shape::Circle { centre: [body.at.x, body.at.y], radius: body.radius }
}

impl State {
    /// Everything that stops people and doesn't give, where it is now. Whoever is in
    /// one of them, because it came to them, can walk out and not further in.
    pub(crate) fn solid_bodies(&self, content: &Content) -> Vec<Body> {
        let things = content.place(self).things.iter();
        let solid = things.filter_map(|(id, thing)| Some((self.how_is(content, id), thing.solid.as_ref()?)));

        solid.flat_map(|(is, solid)| solid.bodies(is)).collect()
    }

    /// Everything but walls that stops things, as it is now or as it would be with one of them
    /// in another state.
    pub(crate) fn solid_shapes(&self, content: &Content, but: Option<(&str, &str)>) -> Vec<Shape> {
        let things = content.place(self).things.iter();
        let solid = things.filter_map(|(id, thing)| {
            let is = but.filter(|(other, _)| other == id).map(|(_, is)| is);

            Some((is.or_else(|| self.how_is(content, id)), thing.solid.as_ref()?))
        });

        let solid = solid.map(|(is, solid)| solid.footprint(is));

        content.place(self).barriers.iter().cloned().chain(solid).collect()
    }

    /// What has to go, and where to, before something can be like this. `None` when it
    /// can't be, because there is no room.
    fn shifts_for(&self, content: &Content, id: &str, is: &str) -> Option<Vec<Shift>> {
        let place = content.place(self);
        let Some(solid) = place.things.get(id).and_then(|thing| thing.solid.as_ref()) else {
            return Some(Vec::new());
        };
        let goes: Vec<(Body, Body)> = solid.bodies(self.how_is(content, id)).zip(solid.bodies(Some(is))).collect();
        let Some(way) = goes.first().and_then(|(from, to)| from.at.direction_to(to.at)) else {
            return Some(Vec::new());
        };
        let passes = |shape: &Shape| goes.iter().any(|(from, to)| shape.is_between(from.at, to.at, from.radius));
        // It goes away from whoever stands behind it with a foot on it.
        let is_ahead = |at: Vec3| {
            let to_it = |body: &Body| Vec3::new(at.x - body.at.x, at.y - body.at.y, 0.0).agrees(way);

            goes.iter().any(|(from, _)| to_it(from) > 0.0)
        };
        let mut people = self.cast.iter().filter(|(_, person)| person.at.z <= 0.0);
        let is_on_somebody = people.any(|(who, person)| {
            let radius = content.cast.get(who).map_or(0.0, |entry| entry.body);

            is_ahead(person.at) && passes(&circle(Body { at: person.at, radius, is_going: false }))
        });

        if is_on_somebody {
            return None;
        }

        let in_front = place.furniture.iter().filter_map(|furniture| {
            let (at, over) = self.stands(furniture)?;
            let footprint = furniture.make.footprint(at, over);
            let is_hit = footprint.iter().any(|it| passes(it) || solid.footprint(Some(is)).overlaps(it, 0.0));

            is_hit.then_some((furniture, at, over))
        });

        in_front
            .map(|(furniture, from, over)| {
                let to = self.taken_along(content, (id, is), furniture, (from, over), way)?;

                Some(Shift { id: furniture.id.clone(), from, to })
            })
            .collect()
    }

    /// Where something ends up that is pushed along until it is out of the way.
    fn taken_along(
        &self,
        content: &Content,
        by: (&str, &str),
        furniture: &Furniture,
        (from, over): (Vec3, Option<Vec3>),
        way: Vec3,
    ) -> Option<Vec3> {
        let is_falling = self.things.get(&furniture.id).is_some_and(|thing| thing.falling.is_some());

        if is_falling || self.is_sat_on(&furniture.id) {
            return None;
        }

        let room = self.room_for(content, &furniture.id, None, true).with_solid(self.solid_shapes(content, Some(by)));

        (1..=STEPS).map(|step| from.along(way, ALONG * f64::from(step) / f64::from(STEPS))).find(|to| {
            self.is_good_place(content, furniture, (*to, over), &room) && !room.is_walled(&furniture.make, from, *to)
        })
    }

    /// Whether there is room for something to be like this, once what gives has been
    /// pushed along.
    pub(crate) fn has_room_to_be(&self, content: &Content, id: &str, is: Option<&str>) -> bool {
        is.is_none_or(|is| self.shifts_for(content, id, is).is_some())
    }

    /// It is about to be like this. What stands where it goes is pushed along.
    pub(crate) fn push_along(&mut self, content: &Content, id: &str, is: &str, events: &mut Vec<Event>) {
        for Shift { id: thing, from, to } in self.shifts_for(content, id, is).unwrap_or_default() {
            self.slide_to(&thing, (from, to), Some(id), events);
        }
    }
}
