//! What the place is made of, for feet and for the camera: how high the ground
//! is, and what the camera cannot go through.
//!
//! The rules know nothing of either. They keep people out of posts and water on
//! a flat map.

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{Asset, Piece};
use leptoskit_game::{MeshCollider, Transform3d, TriangleMesh, World, physics_raycast, physics_sphere_cast};

/// What the parts of the ground are called, at the start of their names: the Landing's own, and what goes on around it.
const GROUND: [&str; 2] = ["landing_ground", "clay beyond"];

/// Material substrings for foliage and grass tall enough to cross the lens if within 0.6 m,
/// without blocking distant line-of-sight rays.
const BRUSH_MATERIALS: [&str; 6] = [
    "backlit leaves",
    "gable leaves",
    "wax leaf",
    "creek leaves",
    "creek crowns",
    "tree profiles",
];

/// Material substrings for small ground litter, fruit, cords and movable props that should not
/// stop the camera or trigger lens clearance.
const DEBRIS_MATERIALS: [&str; 14] = [
    "spent leaves",
    "clods",
    "petioles",
    "new fibres",
    "creek shelf",
    "deep green",
    "inland clay",
    "mango skin",
    "oil fruit",
    "palm cord",
    "twisted raffia",
    "spear wood",
    "split cane",
    "movable",
];

/// Which of them are nets, by what is in their names. A camera can look through one, but not from close by.
const NET: &str = "_net";

/// The layers that each kind of thing is on.
pub(crate) const FEET: u32 = 1;
const HARD: u32 = 2;
const NETS: u32 = 4;
const BRUSH: u32 = 8;

/// How far down and up from the model's own zero the ground can be, in metres.
const DEEP: f32 = 6.0;
const HIGH: f32 = 4.0;

/// The place as something solid, in a world of its own: rays are asked for where the game's world is not at hand.
pub(crate) struct Ground {
    world: World,
    /// What feet stand on.
    floors: Vec<(Transform3d, Arc<TriangleMesh>)>,
    /// How high it is at the corners of the tiles that were asked for.
    corners: RefCell<BTreeMap<Tile, Option<f32>>>,
    /// Whether there is a net in the cells that were asked for.
    nets: RefCell<BTreeMap<Cell, bool>>,
}

/// A square of the ground, by how many of them it is right and back from the model's zero.
type Tile = (i32, i32);

/// A cube of the place, as long as a tile each way, by how many of them it is from the model's zero.
type Cell = (i32, i32, i32);

/// How many threads of a net are looked for along a cell's side. A hole in one is a few centimetres wide.
const THREADS: u8 = 5;

/// How long a tile's side is, in metres. A foot is shorter than a tile, and clods of mud are smaller.
const SIDE: f32 = 0.25;

impl Ground {
    /// Classifies each mesh piece by its material so trunks, posts, walls and fences are solid
    /// (`HARD`), foliage and grass are on `BRUSH` for close-lens clearance, and ground litter is ignored.
    pub(crate) fn new(model: &Asset) -> Result<Self, String> {
        let solid = |is_in: &dyn Fn(&Piece<'_>) -> bool| {
            TriangleMesh::new(
                model.pieces().filter(|piece| !crate::home::PREVIEW.contains(&piece.node()) && is_in(piece)),
            )
            .map_err(|error| error.to_string())
        };
        let floor = Arc::new(solid(&is_ground).map_err(|error| format!("the ground: {error}"))?);
        let mut world = World::new();
        let _ = world.spawn((Transform3d::IDENTITY, MeshCollider::new(Arc::clone(&floor)).on_layers(FEET)));

        // A yard in a test has none of some layers.
        for (layer, is_in) in [
            (HARD, &is_hard as &dyn Fn(&Piece<'_>) -> bool),
            (NETS, &is_net),
            (BRUSH, &is_brush),
        ] {
            if let Ok(mesh) = solid(is_in) {
                let _ = world.spawn((Transform3d::IDENTITY, MeshCollider::new(Arc::new(mesh)).on_layers(layer)));
            }
        }

        Ok(Self {
            world,
            floors: vec![(Transform3d::IDENTITY, floor)],
            corners: RefCell::default(),
            nets: RefCell::default(),
        })
    }

    /// Both ray casts and the engine's foot solver need the same translated and rotated tiles.
    pub(crate) fn add_home(&mut self, model: &Asset, place: Transform3d) -> Result<(), String> {
        let floor = |piece: &Piece<'_>| {
            let name = piece.node();
            name.starts_with("home_ground_") || matches!(name, "verge" | "step")
        };
        let hard = |piece: &Piece<'_>| !floor(piece) && is_hard(piece);
        let brush = |piece: &Piece<'_>| !floor(piece) && is_brush(piece);

        let floor_mesh = Arc::new(
            TriangleMesh::new(model.pieces().filter(floor)).map_err(|e| format!("Home floor: {e}"))?,
        );
        self.floors.push((place, Arc::clone(&floor_mesh)));
        let _ = self.world.spawn((place, MeshCollider::new(floor_mesh).on_layers(FEET)));

        for (layer, include) in [(HARD, &hard as &dyn Fn(&Piece<'_>) -> bool), (BRUSH, &brush)] {
            if let Ok(mesh) = TriangleMesh::new(model.pieces().filter(include)) {
                let _ = self.world.spawn((place, MeshCollider::new(Arc::new(mesh)).on_layers(layer)));
            }
        }
        Ok(())
    }

    /// Adds a standalone solid mesh (such as the hollow silk-cotton root and its trunk) to `HARD`.
    pub(crate) fn add_solid(&mut self, model: &Asset, place: Transform3d) -> Result<(), String> {
        let mesh = TriangleMesh::new(model.pieces()).map_err(|e| format!("solid collider: {e}"))?;
        let _ = self.world.spawn((place, MeshCollider::new(Arc::new(mesh)).on_layers(HARD)));
        Ok(())
    }

    /// Puts the ground in the game's world, for the feet of whoever is in it.
    pub(crate) fn lay(&self, world: &mut World) {
        for (place, floor) in &self.floors {
            let _ = world.spawn((*place, MeshCollider::new(Arc::clone(floor)).on_layers(FEET)));
        }
    }

    /// How high the ground is there. `None` where the model has none.
    pub(crate) fn height(&self, at: Vec3) -> Option<f32> {
        physics_raycast(&self.world, at.with_y(HIGH), Vec3::NEG_Y, HIGH + DEEP, FEET).map(|hit| hit.point.y)
    }

    fn corner(&self, (right, back): Tile) -> Option<f32> {
        let known = self.corners.borrow().get(&(right, back)).copied();
        known.unwrap_or_else(|| {
            let height = self.height(Vec3::new(right as f32 * SIDE, 0.0, back as f32 * SIDE));
            self.corners.borrow_mut().insert((right, back), height);
            height
        })
    }

    /// How high somebody stands there: the ground without its clods, so that he doesn't shake as he walks.
    pub(crate) fn floor(&self, at: Vec3) -> Option<f32> {
        let (right, _, back) = cell(at);
        let (across, along) = (at.x / SIDE - right as f32, at.z / SIDE - back as f32);
        let side = |back| {
            let (left, right) = (self.corner((right, back))?, self.corner((right + 1, back))?);
            Some(left + (right - left) * across)
        };
        let (near, far) = (side(back)?, side(back + 1)?);
        Some(near + (far - near) * along)
    }

    /// Whether there is a net between two points. A ray alone goes through its holes.
    pub(crate) fn has_net(&self, from: Vec3, to: Vec3) -> bool {
        let all = from.distance(to);
        std::iter::successors(Some(0.0), |gone| (*gone < all).then_some(gone + SIDE / 2.0))
            .any(|gone| self.is_net(cell(from.move_towards(to, gone))))
    }

    /// Whether a net goes through a cell.
    fn is_net(&self, cell: Cell) -> bool {
        let known = self.nets.borrow().get(&cell).copied();
        known.unwrap_or_else(|| {
            let corner = Vec3::new(cell.0 as f32, cell.1 as f32, cell.2 as f32) * SIDE;
            let along = |thread: u8| (f32::from(thread) + 0.5) / f32::from(THREADS) * SIDE;
            let is_hit = |from: Vec3, way: Vec3| physics_raycast(&self.world, corner + from, way, SIDE, NETS).is_some();
            let is_net = (0..THREADS)
                .flat_map(|a| (0..THREADS).map(move |b| (along(a), along(b))))
                .any(|(a, b)| is_hit(Vec3::new(0.0, a, b), Vec3::X) || is_hit(Vec3::new(a, b, 0.0), Vec3::Z));
            self.nets.borrow_mut().insert(cell, is_net);
            is_net
        })
    }

    /// How far it is from one point to the first solid thing on the way to another. `None` if nothing is in the way.
    pub(crate) fn blocked(&self, from: Vec3, to: Vec3) -> Option<f32> {
        let way = to - from;
        let hit = physics_raycast(&self.world, from, way.try_normalize()?, way.length(), FEET | HARD);
        hit.map(|hit| hit.distance)
    }

    /// How far a sphere of `radius` travels from `from` toward `to` before touching solid geometry (`FEET | HARD`).
    /// Prevents thin rays from slipping between open fence rails or grazing trunk edges.
    /// If `from` itself grazes a side doorway jamb while `to` moves away into open space, steps past the jamb first.
    pub(crate) fn swept_blocked(&self, from: Vec3, to: Vec3, radius: f32) -> Option<f32> {
        let way = to - from;
        let len = way.length();
        let dir = way.try_normalize()?;
        let ray = physics_raycast(&self.world, from, dir, len, FEET | HARD).map(|hit| hit.distance);
        let limit = ray.unwrap_or(len);
        if let Some(hit) = physics_sphere_cast(&self.world, from, radius, dir, limit, FEET | HARD) {
            if hit.distance > 1.0e-3 || self.blocked(from, from + dir * radius).is_some() {
                return Some(hit.distance);
            }
            let step = (radius * 2.5).min(limit);
            let start = from + dir * step;
            let rest = (limit - step).max(0.0);
            if rest > 1.0e-3
                && physics_sphere_cast(&self.world, from, radius * 0.35, dir, step, FEET | HARD).is_none()
            {
                match physics_sphere_cast(&self.world, start, radius, dir, rest, FEET | HARD) {
                    None => return ray.map(|d| (d - radius).max(0.0)),
                    Some(hit2) if hit2.distance > 1.0e-3 => return Some(step + hit2.distance),
                    Some(_) => {}
                }
            }
            return Some(0.0);
        }
        ray.map(|d| (d - radius).max(0.0))
    }

    /// Whether any solid structure (`HARD`) lies within `radius` metres of `point`.
    pub(crate) fn touches_hard(&self, point: Vec3, radius: f32) -> bool {
        self.hard_normal(point, radius).is_some()
    }

    /// Outward surface normal if any solid structure (`HARD`) lies within `radius` metres of `point`.
    pub(crate) fn hard_normal(&self, point: Vec3, radius: f32) -> Option<Vec3> {
        physics_sphere_cast(&self.world, point, radius, Vec3::Y, 1.0e-4, HARD).map(|hit| hit.normal)
    }

    /// Fast forward-cone check (`HARD | BRUSH`) used inside `way_round` angle scoring.
    pub(crate) fn near_lens_cone(&self, eye: Vec3, rotation: Quat, clear: f32, body_clear: f32) -> bool {
        if self.touches_hard(eye, body_clear) {
            return true;
        }
        let ahead = rotation * Vec3::NEG_Z;
        let ball_center = eye + ahead * (clear * 0.52);
        let ball_radius = clear * 0.48;
        if physics_sphere_cast(&self.world, ball_center, ball_radius, Vec3::Y, 1.0e-4, HARD | BRUSH).is_some() {
            return true;
        }
        // Catch low waist-high fence rails passing right underneath/in front of the lens (HARD only, never ground).
        let low_hard = eye + rotation * Vec3::new(0.0, -0.22, -clear * 0.72);
        if physics_sphere_cast(&self.world, low_hard, clear * 0.56, Vec3::Y, 1.0e-4, HARD).is_some() {
            return true;
        }
        // Catch tall grass blades entering the lower foreground right under the lens center.
        let low = (rotation * Vec3::new(0.0, -0.34, -1.0)).normalize();
        physics_raycast(&self.world, eye, low, clear * 1.25, HARD | BRUSH).is_some()
    }

    /// Whether any solid or foliage (`HARD | BRUSH`) lies within `clear` metres in front of the lens
    /// (such as fence rails, posts, trunks, or waist-high grass blades crossing the frame).
    pub(crate) fn near_lens(&self, eye: Vec3, rotation: Quat, clear: f32, body_clear: f32) -> bool {
        if self.near_lens_cone(eye, rotation, clear, body_clear) {
            return true;
        }
        // Frustum corner and lower-edge rays out to `clear` metres (extended slightly for solid fence rails below center).
        const RAYS: [[f32; 3]; 6] = [
            [-0.58, -0.36, 1.20],
            [0.58, -0.36, 1.20],
            [-0.30, -0.36, 1.25],
            [0.30, -0.36, 1.25],
            [-0.58, 0.34, 1.00],
            [0.58, 0.34, 1.00],
        ];
        RAYS.into_iter().any(|[x, y, scale]| {
            let dir = (rotation * Vec3::new(x, y, -1.0)).normalize();
            let dist = clear * scale;
            physics_raycast(&self.world, eye, dir, dist, HARD | BRUSH).is_some()
        })
    }

    /// Whether only `BRUSH` (foliage/grass) lies within `clear` metres in front of the lens.
    pub(crate) fn brush_near_lens(&self, eye: Vec3, rotation: Quat, clear: f32) -> bool {
        let ahead = rotation * Vec3::NEG_Z;
        let ball_center = eye + ahead * (clear * 0.52);
        let ball_radius = clear * 0.48;
        if physics_sphere_cast(&self.world, ball_center, ball_radius, Vec3::Y, 1.0e-4, BRUSH).is_some() {
            return true;
        }
        const RAYS: [[f32; 3]; 7] = [
            [0.0, -0.34, 1.25],
            [-0.58, -0.36, 1.20],
            [0.58, -0.36, 1.20],
            [-0.30, -0.36, 1.25],
            [0.30, -0.36, 1.25],
            [-0.58, 0.34, 1.00],
            [0.58, 0.34, 1.00],
        ];
        RAYS.into_iter().any(|[x, y, scale]| {
            let dir = (rotation * Vec3::new(x, y, -1.0)).normalize();
            physics_raycast(&self.world, eye, dir, clear * scale, BRUSH).is_some()
        })
    }
}

/// How high a part of a model comes at a point, or right beside it.
pub(crate) fn top(model: &Asset, part: &str, at: Vec3) -> Option<f32> {
    let mesh = TriangleMesh::new(model.pieces().filter(|piece| piece.node() == part)).ok()?;
    let mut world = World::new();
    let _ = world.spawn((Transform3d::IDENTITY, MeshCollider::new(Arc::new(mesh))));
    physics_raycast(&world, at + Vec3::Y * 2.0, Vec3::NEG_Y, 3.0, u32::MAX).map(|hit| hit.point.y)
}

fn is_ground(piece: &Piece<'_>) -> bool {
    let part = piece.node();
    GROUND.iter().any(|ground| part.starts_with(ground))
}

fn is_net(piece: &Piece<'_>) -> bool {
    piece.node().contains(NET) || piece.material().contains("tied meshes")
}

fn is_brush(piece: &Piece<'_>) -> bool {
    let node = piece.node();
    let mat = piece.material();
    BRUSH_MATERIALS.iter().any(|m| mat.contains(m))
        || node.starts_with("eave fringe")
        || node.starts_with("palm verge")
        || node.starts_with("palm undersides")
        || node.contains("spray")
}

fn is_debris(piece: &Piece<'_>) -> bool {
    let node = piece.node();
    let mat = piece.material();
    DEBRIS_MATERIALS.iter().any(|m| mat.contains(m)) || node.starts_with("verge_basket")
}

fn is_hard(piece: &Piece<'_>) -> bool {
    !is_ground(piece) && !is_net(piece) && !is_brush(piece) && !is_debris(piece)
}

#[expect(clippy::cast_possible_truncation, reason = "the place is a few hundred metres wide")]
fn cell(at: Vec3) -> Cell {
    let at = (at / SIDE).floor();
    (at.x as i32, at.y as i32, at.z as i32)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::play::tests::yard;

    #[test]
    fn there_is_ground_under_somebody_and_it_ends() {
        let ground = yard(None);
        assert!(ground.floor(Vec3::new(3.1, 0.0, -2.2)).expect("there is ground").abs() < 2e-3);
        // The yard ends 450 m out.
        assert_eq!(ground.floor(Vec3::new(600.0, 0.0, 0.0)), None);
    }

    #[test]
    #[ignore = "it needs the models in out/art"]
    fn a_net_is_there_though_a_ray_goes_through_it() {
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let place = art.expect("there is an art folder").join(crate::LANDING).join("landing_lod0.glb");
        let model = rpg_look::read_model(&place).expect("it is a model");
        let ground = Ground::new(&model).expect("it has ground");
        // Across the nets on the second rack, and beside them.
        let across = |x: f32, y: f32| (Vec3::new(x, y, -10.6), Vec3::new(x, y, -9.4));
        let ways: Vec<_> = (0..20_u8).map(|step| across(-2.9 + f32::from(step) * 0.04, 0.8)).collect();
        assert!(ways.iter().all(|(from, to)| ground.has_net(*from, *to)));
        let is_missed = |(from, to): &&(Vec3, Vec3)| {
            let way = *to - *from;
            physics_raycast(&ground.world, *from, way.normalize(), way.length(), NETS).is_none()
        };
        println!("a ray misses it {} times in {}", ways.iter().filter(is_missed).count(), ways.len());
        let (from, to) = across(-0.6, 0.8);
        assert!(!ground.has_net(from, to));
    }
}
