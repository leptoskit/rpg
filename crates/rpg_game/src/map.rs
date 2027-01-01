//! Between the village's map and the model of a place in it.
//!
//! The map is in metres: `x` east, `y` north, `z` up. The model is as glTF has
//! it: `x` right, `y` up, `z` back. The content says where the two meet.

use leptoskit_game::glam::Vec3;
use rpg_core::Place;

/// Where a model lies on the map.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Map {
    origin: rpg_core::Vec3,
    sin: f64,
    cos: f64,
}

impl Map {
    /// How the model called `name` lies in `place`.
    pub(crate) fn new(place: &Place, name: &str) -> Result<Self, String> {
        let model = place.models.get(name).ok_or_else(|| format!("{} has no [model.{name}]", place.name))?;
        let origin = place.spots.get(&model.origin).ok_or_else(|| format!("no spot \"{}\"", model.origin))?.at;
        let (sin, cos) = model.bearing.to_radians().sin_cos();
        Ok(Self { origin, sin, cos })
    }

    /// Put a second model in this one's frame, including its own bearing.
    pub(crate) fn placement(&self, local: &Self, elevation: f64) -> leptoskit_game::Transform3d {
        self.at(local.origin, local.heading(Vec3::X), elevation)
    }

    pub(crate) fn at(
        &self,
        origin: rpg_core::Vec3,
        right: rpg_core::Vec3,
        elevation: f64,
    ) -> leptoskit_game::Transform3d {
        let x = self.direction(right);
        leptoskit_game::Transform3d {
            translation: self.point(rpg_core::Vec3::new(origin.x, origin.y, elevation)),
            rotation: leptoskit_game::glam::Quat::from_rotation_y((-x.z).atan2(x.x)),
            ..leptoskit_game::Transform3d::IDENTITY
        }
    }

    /// A point on the map, in the model. Its height is above the ground, not the model's own zero.
    pub(crate) fn point(&self, at: rpg_core::Vec3) -> Vec3 {
        self.direction(rpg_core::Vec3::new(at.x - self.origin.x, at.y - self.origin.y, at.z))
    }

    /// A direction on the map, in the model.
    #[expect(clippy::cast_possible_truncation, reason = "a village is small enough for an `f32`")]
    pub(crate) fn direction(&self, to: rpg_core::Vec3) -> Vec3 {
        let (sin, cos) = (self.sin, self.cos);
        Vec3::new((to.x * cos - to.y * sin) as f32, to.z as f32, (-to.x * sin - to.y * cos) as f32)
    }

    /// A direction in the model, on the map.
    pub(crate) fn heading(&self, to: Vec3) -> rpg_core::Vec3 {
        let (sin, cos) = (self.sin, self.cos);
        let (right, back) = (f64::from(to.x), f64::from(to.z));
        rpg_core::Vec3::new(right * cos - back * sin, -right * sin - back * cos, f64::from(to.y))
    }

    /// A point in the model, on the map. Its height is above the ground, matching [`Self::point`].
    pub(crate) fn on_map(&self, at: Vec3) -> rpg_core::Vec3 {
        let offset = self.heading(at);
        rpg_core::Vec3::new(self.origin.x + offset.x, self.origin.y + offset.y, offset.z)
    }

    /// Converts a map-metre point (`[east, north, height_above_ground]`) into model coordinates,
    /// adding the local ground elevation (or `fallback_floor` if outside ground geometry).
    pub(crate) fn point_on_ground(
        &self,
        ground: &crate::ground::Ground,
        pt: [f64; 3],
        fallback_floor: f32,
    ) -> Vec3 {
        let model = self.point(rpg_core::Vec3::new(pt[0], pt[1], pt[2]));
        let floor = ground.floor(model).or_else(|| ground.height(model)).unwrap_or(fallback_floor);
        model.with_y(floor + model.y)
    }

    /// Converts a model-space point back to map metres (`[east, north, height_above_ground]`),
    /// subtracting the local ground elevation (or `fallback_floor` if outside ground geometry).
    pub(crate) fn point_to_map(
        &self,
        ground: &crate::ground::Ground,
        pt: Vec3,
        fallback_floor: f32,
    ) -> [f64; 3] {
        let floor = ground.floor(pt).or_else(|| ground.height(pt)).unwrap_or(fallback_floor);
        let map = self.on_map(pt.with_y(pt.y - floor));
        [map.x, map.y, map.z]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::files::tests::content;

    fn landing() -> (rpg_core::Content, Map) {
        let content = content();
        let map = Map::new(content.places.values().next().expect("there is a village"), "landing");
        let map = map.expect("the landing has a model");
        (content, map)
    }

    /// Both ends of this are written down in `docs/places.md`, by hand.
    #[test]
    fn dad_sits_where_his_seat_is_in_the_model() {
        let (content, map) = landing();
        let seat = content.places.values().next().expect("there is a village").spots["dad_seat"].at;
        let origin = map.point(map.origin);
        assert!(origin.length() < 1e-6, "{origin}");
        let seat = map.point(seat);
        // Left of where he comes in, and ahead.
        assert!(seat.x < 0.0 && seat.z < -5.0, "{seat}");
    }

    #[test]
    fn a_direction_comes_back_as_it_was() {
        let (_, map) = landing();

        for to in [Vec3::X, Vec3::NEG_Z, Vec3::new(0.6, 0.0, 0.8), Vec3::Y] {
            let back = map.direction(map.heading(to));
            assert!(back.abs_diff_eq(to, 1e-6), "{to} came back as {back}");
        }
    }

    #[test]
    fn a_point_comes_back_as_it_was() {
        let (content, map) = landing();
        let spots = &content.places.values().next().expect("there is a village").spots;
        let samples = [
            map.origin,
            spots["dad_seat"].at,
            rpg_core::Vec3::new(64.1, 113.9, 1.35),
            rpg_core::Vec3::new(52.8, 101.5, 4.0),
            rpg_core::Vec3::new(41.2, 90.8, 1.5),
        ];

        for at in samples {
            let model = map.point(at);
            let back = map.on_map(model);
            assert!(
                (back.x - at.x).abs() < 1e-4 && (back.y - at.y).abs() < 1e-4 && (back.z - at.z).abs() < 1e-4,
                "{at:?} -> {model:?} -> {back:?}"
            );
        }
    }
}
