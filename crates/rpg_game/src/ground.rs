//! What the place is made of, for feet and for the camera: how high the ground
//! is, and what the camera cannot go through.
//!
//! The rules know nothing of either. They keep people out of posts and water on
//! a flat map.

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::sync::Arc;

use leptoskit_game::glam::Vec3;
use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::{MeshCollider, Transform3d, TriangleMesh, World, physics_raycast};

/// What the parts of the ground are called, at the start of their names: the Landing's own, and what goes on around it.
const GROUND: [&str; 2] = ["landing_ground", "clay beyond"];

/// Parts that a camera brushes through, or that are too small to stop it, by the start of their names.
const SOFT: [&str; 34] = [
    // On the ground.
    "crumb",
    "wrack",
    "twigs",
    "tide litter",
    "path litter",
    "adze curls",
    "fallen leaves",
    // Leaves.
    "palm verge",
    "eave fringe",
    "gable spray",
    "rear spray",
    "mango sprays",
    "mangrove",
    "spit ",
    "creek seedlings",
    "tidal fringe",
    "oil palm",
    "path palm_leaves",
    "path palm_fruit",
    "path ferns",
    "fern banks",
    "tussocks",
    "verge thickets",
    "forest behind",
    "bushes",
    "bush mango canopy",
    "bush_mango",
    "crowns",
    "low ",
    "overhanging",
    // What hangs from something.
    "painter_",
    "spear",
    "trap",
    "verge_basket",
];

/// Which of them are nets, by what is in their names. A camera can look through one, but not from close by.
const NET: &str = "_net";

/// The layers that each kind of thing is on.
pub(crate) const FEET: u32 = 1;
const HARD: u32 = 2;
const NETS: u32 = 4;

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
    /// Leaves, ropes and what else gives way are not in it.
    pub(crate) fn new(model: &Asset) -> Result<Self, String> {
        let solid = |is_in: &dyn Fn(&str) -> bool| {
            TriangleMesh::new(
                model.pieces().filter(|piece| !crate::home::PREVIEW.contains(&piece.node()) && is_in(piece.node())),
            )
            .map_err(|error| error.to_string())
        };
        let floor = Arc::new(solid(&is_ground).map_err(|error| format!("the ground: {error}"))?);
        let mut world = World::new();
        let _ = world.spawn((Transform3d::IDENTITY, MeshCollider::new(Arc::clone(&floor)).on_layers(FEET)));

        // A yard in a test has neither.
        for (layer, is_in) in [(HARD, &is_hard as &dyn Fn(&str) -> bool), (NETS, &is_net)] {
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
        let floor = |name: &str| name.starts_with("home_ground_") || matches!(name, "verge" | "step");
        let solid = |name: &str| {
            matches!(name, "walls" | "painted_wall" | "wall_clay" | "posts" | "home_roof" | "shade_tree")
                || name.ends_with("_stem")
        };
        for (layer, include) in [(FEET, &floor as &dyn Fn(&str) -> bool), (HARD, &solid)] {
            let mesh = Arc::new(
                TriangleMesh::new(model.pieces().filter(|piece| include(piece.node())))
                    .map_err(|e| format!("Home: {e}"))?,
            );
            if layer == FEET {
                self.floors.push((place, Arc::clone(&mesh)));
            }
            let _ = self.world.spawn((place, MeshCollider::new(mesh).on_layers(layer)));
        }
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
}

/// How high a part of a model comes at a point, or right beside it.
pub(crate) fn top(model: &Asset, part: &str, at: Vec3) -> Option<f32> {
    let mesh = TriangleMesh::new(model.pieces().filter(|piece| piece.node() == part)).ok()?;
    let mut world = World::new();
    let _ = world.spawn((Transform3d::IDENTITY, MeshCollider::new(Arc::new(mesh))));
    physics_raycast(&world, at + Vec3::Y * 2.0, Vec3::NEG_Y, 3.0, u32::MAX).map(|hit| hit.point.y)
}

fn is_ground(part: &str) -> bool {
    GROUND.iter().any(|ground| part.starts_with(ground))
}

fn is_net(part: &str) -> bool {
    part.contains(NET)
}

fn is_hard(part: &str) -> bool {
    !is_ground(part) && !is_net(part) && !SOFT.iter().any(|soft| part.starts_with(soft))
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
