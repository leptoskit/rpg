//! What the place is made of, for feet and for the camera: how high the ground
//! is, and what the camera cannot go through.
//!
//! The rules know nothing of either. They keep people out of posts and water on
//! a flat map.

use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{Asset, AssetId, NodeId, Op, SceneLimits, World};
use leptoskit_game::{Collider, Transform3d};

/// What every part of the ground is called, at the start of its name.
const GROUND: &str = "landing_ground";

/// Parts that a camera brushes through, or that are too small to stop it, by the start of their names.
const SOFT: [&str; 18] = [
    "crumbs",
    "wrack",
    "twigs",
    "palm verge",
    "eave fringe",
    "adze curls",
    "fallen leaves",
    "gable spray",
    "mangrove",
    "oil palm",
    "low ",
    "overhanging",
    "painter_",
    "rack_a_nets",
    "rack_b_nets",
    "spear",
    "canoe_dad_net",
    "trap",
];

/// Which of them are nets, by what is in their names. A camera can look through one, but not from close by.
const NET: &str = "_net";

/// How far down and up from the model's own zero the ground can be, in metres.
const DEEP: f32 = 6.0;
const HIGH: f32 = 4.0;

/// The place, in a world of its own that is never drawn: the game's world gives
/// nothing to cast a ray at.
pub(crate) struct Ground {
    world: World,
    /// How high it is at the corners of the tiles that were asked for.
    corners: RefCell<BTreeMap<Tile, Option<f32>>>,
    /// Whether there is a net in the cells that were asked for.
    nets: RefCell<BTreeMap<Cell, bool>>,
    /// The tiles that feet can stand on already.
    laid: BTreeSet<Tile>,
}

/// A square of the ground, by how many of them it is right and back from the model's zero.
type Tile = (i32, i32);

/// A cube of the place, as long as a tile each way, by how many of them it is from the model's zero.
type Cell = (i32, i32, i32);

/// How many threads of a net are looked for along a cell's side. A hole in one is a few centimetres wide.
const THREADS: u8 = 5;

/// How long a tile's side is, and how thick it is, in metres. A foot is shorter than a tile, and clods of mud are smaller.
const SIDE: f32 = 0.25;
const THICK: f32 = 0.2;

/// How many tiles are laid each way around somebody. A long step ends within them.
const AROUND: i32 = 5;

impl Ground {
    pub(crate) fn new(model: &Arc<Asset>) -> Self {
        let mut world = World::with_limits(SceneLimits { nodes: usize::MAX, assets: usize::MAX });
        let (asset, node) = (AssetId(1), NodeId(1));
        world.apply([Op::LoadAsset { asset, path: "place.glb".to_owned() }]);
        let _ = world.take_loads();
        world.asset_loaded(asset, Ok(Arc::clone(model)));
        world.apply([Op::Spawn { node, asset: Some(asset), parent: None }]);
        world.advance(0.0);
        Self { world, corners: RefCell::default(), nets: RefCell::default(), laid: BTreeSet::new() }
    }

    /// How high the ground is there. `None` where the model has none.
    ///
    /// Looks from below: a ray stops at 64 parts, and there can be more leaves than that overhead. It gives one
    /// point for each part, and the ground is a sheet, so that is its top.
    pub(crate) fn height(&self, at: Vec3) -> Option<f32> {
        let hits = self.world.raycast([at.x, -DEEP, at.z], [0.0, 1.0, 0.0], DEEP + HIGH);
        hits.iter().filter(|hit| hit.part.starts_with(GROUND)).map(|hit| hit.point[1]).reduce(f32::max)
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
        let (right, back) = tile(at);
        let (across, along) = (at.x / SIDE - right as f32, at.z / SIDE - back as f32);
        let side = |back| {
            let (left, right) = (self.corner((right, back))?, self.corner((right + 1, back))?);
            Some(left + (right - left) * across)
        };
        let (near, far) = (side(back)?, side(back + 1)?);
        Some(near + (far - near) * along)
    }

    /// Lays the ground around somebody, for their feet: the engine holds feet to boxes and planes, and not to a model.
    /// A tile stays where it is once it is there.
    pub(crate) fn lay(&mut self, world: &mut leptoskit_game::World, around: Vec3) {
        let (right, back) = tile(around);

        for tile in (-AROUND..=AROUND).flat_map(|x| (-AROUND..=AROUND).map(move |z| (right + x, back + z))) {
            if !self.laid.insert(tile) {
                continue;
            }

            let corners = [(0, 0), (1, 0), (0, 1), (1, 1)].map(|(x, z)| self.corner((tile.0 + x, tile.1 + z)));
            let [Some(a), Some(b), Some(c), Some(d)] = corners else { continue };
            // The plane closest to its four corners.
            let (across, along) = ((b + d - a - c) / 2.0, (c + d - a - b) / 2.0);
            let up = Vec3::new(-across, SIDE, -along).normalize();
            let middle = Vec3::new((tile.0 as f32 + 0.5) * SIDE, (a + b + c + d) / 4.0, (tile.1 as f32 + 0.5) * SIDE);
            let mut place = Transform3d::from_translation(middle - up * THICK / 2.0);
            place.rotation = Quat::from_rotation_arc(Vec3::Y, up);
            // A tile that leans covers less ground.
            let _ = world.spawn((place, Collider::cuboid(Vec3::new(SIDE / up.y, THICK, SIDE / up.y) / 2.0)));
        }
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
            let is_net = (0..THREADS).flat_map(|a| (0..THREADS).map(move |b| (along(a), along(b)))).any(|(a, b)| {
                let is_hit = |from: Vec3, way: Vec3| {
                    let hits = self.world.raycast((corner + from).to_array(), way.to_array(), SIDE);
                    hits.iter().any(|hit| hit.part.contains(NET))
                };
                is_hit(Vec3::new(0.0, a, b), Vec3::X) || is_hit(Vec3::new(a, b, 0.0), Vec3::Z)
            });
            self.nets.borrow_mut().insert(cell, is_net);
            is_net
        })
    }

    /// How high a part of the place comes, there.
    pub(crate) fn top(&self, part: &str, at: Vec3) -> Option<f32> {
        let hits = self.world.raycast([at.x, at.y + 2.0, at.z], [0.0, -1.0, 0.0], 3.0);
        hits.iter().find(|hit| hit.part == part).map(|hit| hit.point[1])
    }

    /// How far it is from one point to the first solid thing on the way to another. `None` if nothing is in the way.
    pub(crate) fn blocked(&self, from: Vec3, to: Vec3) -> Option<f32> {
        let way = to - from;
        let hits = self.world.raycast(from.to_array(), way.to_array(), way.length());
        let is_solid = |part: &str| !SOFT.iter().any(|soft| part.starts_with(soft));
        hits.iter().find(|hit| is_solid(&hit.part)).map(|hit| hit.distance)
    }
}

fn tile(at: Vec3) -> Tile {
    let (right, _, back) = cell(at);
    (right, back)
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
    fn there_is_ground_under_somebody_and_it_is_laid_once() {
        let mut ground = yard(None);
        let mut world = leptoskit_game::World::new();
        assert!(ground.floor(Vec3::new(3.1, 0.0, -2.2)).expect("there is ground").abs() < 2e-3);
        ground.lay(&mut world, Vec3::ZERO);
        let laid = world.entity_count();
        assert_eq!(laid, 121);
        ground.lay(&mut world, Vec3::new(0.1, 0.0, 0.1));
        assert_eq!(world.entity_count(), laid);
        // The yard ends 450 m out.
        assert_eq!(ground.floor(Vec3::new(600.0, 0.0, 0.0)), None);
    }

    #[test]
    #[ignore = "it needs the models in out/art"]
    fn a_net_is_there_though_a_ray_goes_through_it() {
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let place = art.expect("there is an art folder").join("landing-real/terms-03/shared/landing_lod0.glb");
        let ground = Ground::new(&rpg_look::read_model(&place).expect("it is a model"));
        // Across the nets on the second rack, and beside them.
        let across = |x: f32, y: f32| (Vec3::new(x, y, -10.6), Vec3::new(x, y, -9.4));
        let ways: Vec<_> = (0..20_u8).map(|step| across(-2.9 + f32::from(step) * 0.04, 0.8)).collect();
        assert!(ways.iter().all(|(from, to)| ground.has_net(*from, *to)));
        let is_missed = |(from, to): &&(Vec3, Vec3)| {
            let hits = ground.world.raycast(from.to_array(), (*to - *from).to_array(), from.distance(*to));
            !hits.iter().any(|hit| hit.part.contains(NET))
        };
        println!("a ray misses it {} times in {}", ways.iter().filter(is_missed).count(), ways.len());
        let (from, to) = across(-0.6, 0.8);
        assert!(!ground.has_net(from, to));
    }
}
