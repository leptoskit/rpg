//! What the place is made of, for feet and for the camera: how high the ground
//! is, and what the camera cannot go through.
//!
//! The rules know nothing of either. They keep people out of posts and water on
//! a flat map.

use std::cell::RefCell;
use std::collections::{BTreeMap, HashMap};
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{Asset, Piece};
use leptoskit_game::{MeshCollider, Transform3d, TriangleMesh, World, physics_raycast, physics_sphere_cast};
use rpg_look::MaterialKind;

/// What the parts of the ground are called, at the start of their names: the Landing's own, and what goes on around it.
const GROUND: [&str; 2] = ["landing_ground", "clay beyond"];

/// Fallback material substrings for solid structures in older packs that omit `materials` in `look.json`.
const SOLID_MATERIALS: [&str; 19] = [
    "blackened dugout",
    "branch bark",
    "bush mango bark",
    "charcoal and stone",
    "dried palm",
    "earth courses",
    "fired clay",
    "hewn wood",
    "home bark",
    "palm bark",
    "palm stacks",
    "stripped poles",
    "tidal bark",
    "veranda",
    "wall plaster",
    "wall slip",
    "waterlogged stakes",
    "wet paint",
    "working timber",
];

/// Fallback material substrings for foliage, grass and nets in older packs that omit `materials` in `look.json`.
const BRUSH_MATERIALS: [&str; 7] =
    ["backlit leaves", "gable leaves", "wax leaf", "creek leaves", "creek crowns", "tree profiles", "tied meshes"];

/// Fallback material substrings for small ground litter, fruit, cords and movable props in older packs.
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
pub(crate) const HARD: u32 = 2;
const NETS: u32 = 4;
const BRUSH: u32 = 8;
/// Non-walkable `ground` surfaces (banks beyond the modelled clay): the camera stays above them, feet do not walk them.
const TERRAIN: u32 = 16;

/// How far down and up from the model's own zero the ground can be, in metres.
const DEEP: f32 = 6.0;
const HIGH: f32 = 4.0;

/// The place as something solid, in a world of its own: rays are asked for where the game's world is not at hand.
pub(crate) struct Ground {
    world: World,
    /// What feet stand on.
    floors: Vec<(Transform3d, Arc<TriangleMesh>)>,
    /// How high it is at the corners of the tiles that were asked for.
    corners: RefCell<HashMap<Tile, Option<f32>>>,
    /// Whether there is a net in the cells that were asked for.
    nets: RefCell<HashMap<Cell, bool>>,
    /// World-space AABB enclosing all `NETS` geometry (padded by `SIDE`) so queries outside the
    /// shelter/rack nets skip cell marching and voxel raycasts immediately.
    nets_bounds: Option<(Vec3, Vec3)>,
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
    /// Classifies each mesh piece using the pack's `look.json` `nodes` and `materials` maps (falling back to the
    /// built-in tables when a pack omits them). Unknown materials safely default to `HARD`.
    #[cfg(test)]
    pub(crate) fn new(
        model: &Asset,
        materials: &BTreeMap<String, MaterialKind>,
        nodes: &BTreeMap<String, MaterialKind>,
    ) -> Result<Self, String> {
        Self::with_bank(model, materials, nodes, None)
    }

    pub(crate) fn with_bank(
        model: &Asset,
        materials: &BTreeMap<String, MaterialKind>,
        nodes: &BTreeMap<String, MaterialKind>,
        bank: Option<&Asset>,
    ) -> Result<Self, String> {
        let solid = |is_in: &dyn Fn(&Piece<'_>) -> bool| {
            TriangleMesh::new(
                model
                    .pieces()
                    .filter(|p| bank.is_none() || !crate::seam::BANK.contains(&p.node()))
                    .chain(bank.into_iter().flat_map(Asset::pieces))
                    .filter(|piece| !crate::home::PREVIEW.contains(&piece.node()) && is_in(piece)),
            )
            .map_err(|error| error.to_string())
        };
        let floor = Arc::new(solid(&is_ground).map_err(|error| format!("the ground: {error}"))?);
        let mut world = World::new();
        let _ = world.spawn((Transform3d::IDENTITY, MeshCollider::new(Arc::clone(&floor)).on_layers(FEET)));

        let hard = |piece: &Piece<'_>| piece_layer(piece, materials, nodes, is_ground(piece)) == HARD;
        let net = |piece: &Piece<'_>| piece_layer(piece, materials, nodes, is_ground(piece)) == NETS;
        let brush = |piece: &Piece<'_>| piece_layer(piece, materials, nodes, is_ground(piece)) == BRUSH;
        let terrain = |piece: &Piece<'_>| piece_layer(piece, materials, nodes, is_ground(piece)) == TERRAIN;

        let mut nets_min = Vec3::splat(f32::INFINITY);
        let mut nets_max = Vec3::splat(f32::NEG_INFINITY);
        for piece in model.pieces().filter(|piece| !crate::home::PREVIEW.contains(&piece.node()) && net(piece)) {
            for tri in piece.triangles() {
                for corner in tri {
                    nets_min = nets_min.min(corner);
                    nets_max = nets_max.max(corner);
                }
            }
        }
        let nets_bounds = nets_min.is_finite().then_some((nets_min - Vec3::splat(SIDE), nets_max + Vec3::splat(SIDE)));

        // A yard in a test has none of some layers.
        for (layer, is_in) in
            [(HARD, &hard as &dyn Fn(&Piece<'_>) -> bool), (NETS, &net), (BRUSH, &brush), (TERRAIN, &terrain)]
        {
            if let Ok(mesh) = solid(is_in) {
                let _ = world.spawn((Transform3d::IDENTITY, MeshCollider::new(Arc::new(mesh)).on_layers(layer)));
            }
        }

        Ok(Self {
            world,
            floors: vec![(Transform3d::IDENTITY, floor)],
            corners: RefCell::default(),
            nets: RefCell::default(),
            nets_bounds,
        })
    }

    /// Both ray casts and the engine's foot solver need the same translated and rotated tiles.
    pub(crate) fn add_place(
        &mut self,
        model: &Asset,
        place: Transform3d,
        materials: &BTreeMap<String, MaterialKind>,
        nodes: &BTreeMap<String, MaterialKind>,
        is_floor: fn(&Piece<'_>) -> bool,
    ) -> Result<(), String> {
        let hard = |piece: &Piece<'_>| piece_layer(piece, materials, nodes, is_floor(piece)) == HARD;
        let brush = |piece: &Piece<'_>| piece_layer(piece, materials, nodes, is_floor(piece)) == BRUSH;
        let terrain = |piece: &Piece<'_>| piece_layer(piece, materials, nodes, is_floor(piece)) == TERRAIN;

        let floor_mesh =
            Arc::new(TriangleMesh::new(model.pieces().filter(is_floor)).map_err(|e| format!("place floor: {e}"))?);
        self.corners.get_mut().clear();
        self.floors.push((place, Arc::clone(&floor_mesh)));
        let _ = self.world.spawn((place, MeshCollider::new(floor_mesh).on_layers(FEET)));

        for (layer, include) in [(HARD, &hard as &dyn Fn(&Piece<'_>) -> bool), (BRUSH, &brush), (TERRAIN, &terrain)] {
            // Home's shade tree and its eastern backdrop trunks share a mesh. Keep the tree
            // in the yard, but stop its hidden backdrop at the verge (84 m east, 75 m origin).
            let mut clipped = Vec::new();
            let mut whole = Vec::new();
            for piece in model.pieces().filter(include) {
                if matches!(piece.node(), "shade_tree" | "forest") {
                    clipped.push(crate::place::collision_patch(piece, Transform3d::IDENTITY, |p| p.x <= 9.)?);
                } else {
                    whole.push(piece);
                }
            }
            let pieces = whole.into_iter().chain(clipped.iter().flat_map(Asset::pieces));
            if let Ok(mesh) = TriangleMesh::new(pieces) {
                let _ = self.world.spawn((place, MeshCollider::new(Arc::new(mesh)).on_layers(layer)));
            }
        }
        Ok(())
    }

    /// Keep each loose collider independent in the camera's query world too.
    pub(crate) fn add_loose(&mut self, at: Transform3d, shape: MeshCollider) {
        let _ = self.world.spawn((at, shape));
    }

    /// Adds a standalone solid mesh (such as the hollow silk-cotton root and its trunk) to `HARD`.
    pub(crate) fn add_solid(&mut self, model: &Asset, place: Transform3d) -> Result<(), String> {
        let mesh = TriangleMesh::new(model.pieces()).map_err(|e| format!("solid collider: {e}"))?;
        let _ = self.world.spawn((place, MeshCollider::new(Arc::new(mesh)).on_layers(HARD)));
        Ok(())
    }

    /// Puts the ground in the game's world, for the feet of whoever is in it.
    pub(crate) fn lay(&mut self, world: &mut World) {
        for (place, floor) in self.floors.drain(..) {
            let _ = world.spawn((place, MeshCollider::new(floor).on_layers(FEET)));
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
        let Some((min, max)) = self.nets_bounds else {
            return false;
        };
        if from.max(to).cmplt(min).any() || from.min(to).cmpgt(max).any() {
            return false;
        }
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
        let hit = physics_raycast(&self.world, from, way.try_normalize()?, way.length(), FEET | TERRAIN | HARD);
        hit.map(|hit| hit.distance)
    }

    /// How far a sphere of `radius` travels from `from` toward `to` before touching solid geometry
    /// (`FEET | TERRAIN | HARD`). Prevents thin rays from slipping between open fence rails or grazing trunk edges.
    /// If `from` itself grazes a side doorway jamb while `to` moves away into open space, steps past the jamb first.
    pub(crate) fn swept_blocked(&self, from: Vec3, to: Vec3, radius: f32) -> Option<f32> {
        let way = to - from;
        let len = way.length();
        let dir = way.try_normalize()?;
        let layers = FEET | TERRAIN | HARD;
        let ray = physics_raycast(&self.world, from, dir, len, layers).map(|hit| hit.distance);
        let limit = ray.unwrap_or(len);
        if let Some(hit) = physics_sphere_cast(&self.world, from, radius, dir, limit, layers) {
            if hit.distance > 1.0e-3 || self.blocked(from, from + dir * radius).is_some() {
                return Some(hit.distance);
            }
            let step = (radius * 2.5).min(limit);
            let start = from + dir * step;
            let rest = (limit - step).max(0.0);
            if rest > 1.0e-3 && physics_sphere_cast(&self.world, from, radius * 0.35, dir, step, layers).is_none() {
                match physics_sphere_cast(&self.world, start, radius, dir, rest, layers) {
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
    /// Whether tall grass or foliage (`BRUSH`) fills the lower third of the frame within `range` metres.
    /// Requires at least two lower-third rays to hit so a single stray blade does not trigger avoidance.
    pub(crate) fn lower_brush_near(&self, eye: Vec3, rotation: Quat, range: f32) -> bool {
        const LOWER: [[f32; 2]; 10] = [
            [-0.55, -0.20],
            [-0.28, -0.20],
            [0.0, -0.20],
            [0.28, -0.20],
            [0.55, -0.20],
            [-0.55, -0.34],
            [-0.28, -0.34],
            [0.0, -0.34],
            [0.28, -0.34],
            [0.55, -0.34],
        ];
        let mut hits = 0_u8;
        for [x, y] in LOWER {
            let dir = (rotation * Vec3::new(x, y, -1.0)).normalize();
            if physics_raycast(&self.world, eye, dir, range, BRUSH).is_some() {
                hits += 1;
                if hits >= 2 {
                    return true;
                }
            }
        }
        false
    }

    /// Fraction (`0.0..=1.0`) of the 16:9 frame covered by solid obstacles (`HARD`, such as thin posts)
    /// within `range` metres of the lens, or hung fishing nets (`NETS`) within `range.max(1.5)` metres.
    pub(crate) fn foreground_coverage(&self, eye: Vec3, rotation: Quat, range: f32) -> f32 {
        const HALF_H: f32 = 0.366;
        const HALF_W: f32 = HALF_H * (16.0 / 9.0);
        const COLS: [f32; 5] = [-0.80, -0.40, 0.0, 0.40, 0.80];
        const ROWS: [f32; 4] = [-0.66, -0.22, 0.22, 0.66];
        let net_range = range.max(1.5);
        let near_net = self.nets_bounds.is_some_and(|(min, max)| {
            (eye + Vec3::splat(net_range)).cmpge(min).all() && (eye - Vec3::splat(net_range)).cmple(max).all()
        });
        let mut hits = 0_u32;
        for x in COLS {
            for y in ROWS {
                let dir = (rotation * Vec3::new(x * HALF_W, y * HALF_H, -1.0)).normalize();
                if physics_raycast(&self.world, eye, dir, range, HARD).is_some()
                    || (near_net && self.has_net(eye, eye + dir * net_range))
                {
                    hits += 1;
                }
            }
        }
        hits as f32 / (COLS.len() * ROWS.len()) as f32
    }

    /// Fast early-exiting version of [`Self::foreground_coverage`] for `coverage > max_fraction` checks.
    pub(crate) fn foreground_exceeds(&self, eye: Vec3, rotation: Quat, range: f32, max_fraction: f32) -> bool {
        const HALF_H: f32 = 0.366;
        const HALF_W: f32 = HALF_H * (16.0 / 9.0);
        const COLS: [f32; 5] = [0.0, -0.40, 0.40, -0.80, 0.80];
        const ROWS: [f32; 4] = [-0.22, 0.22, -0.66, 0.66];
        const TOTAL: usize = COLS.len() * ROWS.len();
        #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "small bounded grid count")]
        let limit = (max_fraction * 20.0).floor() as usize;
        let net_range = range.max(1.5);
        let near_net = self.nets_bounds.is_some_and(|(min, max)| {
            (eye + Vec3::splat(net_range)).cmpge(min).all() && (eye - Vec3::splat(net_range)).cmple(max).all()
        });
        let mut hits = 0_usize;
        let mut seen = 0_usize;
        for x in COLS {
            for y in ROWS {
                seen += 1;
                let dir = (rotation * Vec3::new(x * HALF_W, y * HALF_H, -1.0)).normalize();
                if physics_raycast(&self.world, eye, dir, range, HARD).is_some()
                    || (near_net && self.has_net(eye, eye + dir * net_range))
                {
                    hits += 1;
                    if hits > limit {
                        return true;
                    }
                }
                if hits + (TOTAL - seen) <= limit {
                    return false;
                }
            }
        }
        false
    }

    /// Scores how much near solid geometry (`HARD`, such as a shelter post filling the right eighth)
    /// intrudes inside the camera frustum closer than the subjects.
    pub(crate) fn near_frame_penalty(&self, eye: Vec3, rotation: Quat, subject_dist: f32) -> f32 {
        const HALF_H: f32 = 0.366;
        const HALF_W: f32 = HALF_H * (16.0 / 9.0);
        const COLS: [f32; 6] = [-0.88, -0.68, -0.42, 0.42, 0.68, 0.88];
        const ROWS: [f32; 3] = [-0.26, 0.0, 0.26];
        let range = (subject_dist * 0.90).clamp(0.85, 2.1);
        let mut total = 0.0_f32;

        for x_ndc in COLS {
            let mut col_hits = 0_u8;
            for y_ndc in ROWS {
                let dir = (rotation * Vec3::new(x_ndc * HALF_W, y_ndc * HALF_H, -1.0)).normalize();
                if let Some(hit) = physics_raycast(&self.world, eye, dir, range, HARD) {
                    col_hits += 1;
                    total += (1.0 - hit.distance / range) * 8.0;
                }
            }
            // A vertical post spanning multiple rows in one edge column is a heavy foreground intrusion.
            if col_hits >= 2 {
                total += 10.0;
            }
        }
        // Cap below face-occlusion penalties so avoiding an edge post never sacrifices speaker visibility.
        total.min(22.0)
    }
}

/// Returns every non-preview material name in `model` that is neither listed in `materials` (when the pack
/// supplies `materials` in `look.json`) nor covered by the built-in fallback tables for older packs.
#[cfg(test)]
pub(crate) fn unclassified_materials(model: &Asset, materials: &BTreeMap<String, MaterialKind>) -> Vec<String> {
    let mut missing = std::collections::BTreeSet::new();
    for piece in model.pieces() {
        if crate::home::PREVIEW.contains(&piece.node()) {
            continue;
        }
        let mat = piece.material();
        if mat.is_empty() {
            continue;
        }
        let known =
            if materials.is_empty() { fallback_material_kind(mat).is_some() } else { materials.contains_key(mat) };
        if !known {
            missing.insert(mat.to_owned());
        }
    }
    missing.into_iter().collect()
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

fn fallback_material_kind(mat: &str) -> Option<MaterialKind> {
    if mat.starts_with("landing_ground_") || mat.starts_with("home_ground_") || mat == "landing_ground_normal" {
        return Some(MaterialKind::Solid);
    }
    if DEBRIS_MATERIALS.iter().any(|m| mat.contains(m)) {
        return Some(MaterialKind::Debris);
    }
    if BRUSH_MATERIALS.iter().any(|m| mat.contains(m)) {
        return Some(MaterialKind::Brush);
    }
    if SOLID_MATERIALS.iter().any(|m| mat.contains(m)) {
        return Some(MaterialKind::Solid);
    }
    None
}

fn piece_layer(
    piece: &Piece<'_>,
    materials: &BTreeMap<String, MaterialKind>,
    nodes: &BTreeMap<String, MaterialKind>,
    is_floor: bool,
) -> u32 {
    if is_floor {
        return FEET;
    }
    let node = piece.node();
    let mat = piece.material();
    // When `look.json` supplies `nodes`, `nodes` + `materials` are complete and need no legacy name heuristics
    // (in particular, `basket_net` wears `hewn wood` and stays `Solid`, not a net).
    let kind = if !nodes.is_empty() {
        nodes.get(node).copied().or_else(|| materials.get(mat).copied()).unwrap_or(MaterialKind::Solid)
    } else {
        if node.contains(NET) {
            return NETS;
        }
        // Loose hanging thatch/palm fringes share the roof's `dried palm` material, and small verge baskets sit underfoot.
        if node.starts_with("eave fringe")
            || node.starts_with("palm verge")
            || node.starts_with("palm undersides")
            || node.starts_with("overhanging forks")
            || node.contains("spray")
        {
            return BRUSH;
        }
        if node.starts_with("verge_basket") {
            return 0;
        }
        materials
            .get(mat)
            .copied()
            .or_else(|| materials.is_empty().then(|| fallback_material_kind(mat)).flatten())
            .unwrap_or(MaterialKind::Solid)
    };
    match kind {
        MaterialKind::Ground => TERRAIN,
        MaterialKind::Solid => HARD,
        MaterialKind::Brush if mat.contains("tied meshes") => NETS,
        MaterialKind::Brush => BRUSH,
        MaterialKind::Net => NETS,
        MaterialKind::Debris => 0,
    }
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
    fn look_json_material_map_classifies_new_materials_and_flags_unknowns() {
        let mut bytes = Vec::with_capacity(168);
        for [x, y, z] in [
            [-0.5_f32, -0.5, -0.5],
            [0.5, -0.5, -0.5],
            [0.5, 0.5, -0.5],
            [-0.5, 0.5, -0.5],
            [-0.5, -0.5, 0.5],
            [0.5, -0.5, 0.5],
            [0.5, 0.5, 0.5],
            [-0.5, 0.5, 0.5],
        ] {
            bytes.extend_from_slice(&x.to_le_bytes());
            bytes.extend_from_slice(&y.to_le_bytes());
            bytes.extend_from_slice(&z.to_le_bytes());
        }
        for i in [
            0_u16, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6, 0, 4, 5, 0, 5, 1, 3, 2, 6, 3, 6, 7, 1, 5, 6, 1, 6, 2, 0, 3, 7, 0,
            7, 4,
        ] {
            bytes.extend_from_slice(&i.to_le_bytes());
        }
        let gltf = r#"{
            "asset": {"version": "2.0"},
            "scene": 0,
            "scenes": [{"nodes": [0, 1]}],
            "nodes": [
                {"name": "landing_ground_0_0", "mesh": 0, "translation": [0, -0.5, 0], "scale": [20, 1, 20]},
                {"name": "canopy", "mesh": 1, "translation": [0, 1.0, -2.0], "scale": [2, 2, 2]}
            ],
            "materials": [
                {"name": "landing_ground_0_0_normal"},
                {"name": "new terms13 leaf PBR"}
            ],
            "meshes": [
                {"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]},
                {"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 1}]}
            ],
            "accessors": [
                {"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3", "min": [-0.5, -0.5, -0.5], "max": [0.5, 0.5, 0.5]},
                {"bufferView": 1, "componentType": 5123, "count": 36, "type": "SCALAR"}
            ],
            "bufferViews": [
                {"buffer": 0, "byteOffset": 0, "byteLength": 96},
                {"buffer": 0, "byteOffset": 96, "byteLength": 72}
            ],
            "buffers": [{"uri": "box.bin", "byteLength": 168}]
        }"#;
        let model = Asset::from_slice_with(gltf.as_bytes(), |_| Ok::<_, String>(bytes.clone())).expect("model");

        // Without a materials map, unknown material is flagged and safely defaults to HARD.
        let empty = BTreeMap::new();
        assert_eq!(unclassified_materials(&model, &empty), vec!["new terms13 leaf PBR"]);
        let fallback_ground = Ground::new(&model, &empty, &empty).expect("fallback ground");
        assert!(fallback_ground.blocked(Vec3::new(0.0, 1.0, 0.0), Vec3::new(0.0, 1.0, -4.0)).is_some());

        // With look.json's materials map declaring it `brush`, distant rays pass right through it and nothing is missing.
        let map = BTreeMap::from([
            ("landing_ground_0_0_normal".to_owned(), MaterialKind::Ground),
            ("new terms13 leaf PBR".to_owned(), MaterialKind::Brush),
        ]);
        assert!(unclassified_materials(&model, &map).is_empty());
        let pack_ground = Ground::new(&model, &map, &empty).expect("pack ground");
        assert!(pack_ground.blocked(Vec3::new(0.0, 1.0, 0.0), Vec3::new(0.0, 1.0, -4.0)).is_none());
        assert!(pack_ground.brush_near_lens(Vec3::new(0.0, 1.0, -0.7), Quat::IDENTITY, 0.65));
    }

    #[test]
    fn pack_nodes_override_material_and_keep_basket_net_solid() {
        let mut bytes = Vec::with_capacity(168);
        for [x, y, z] in [
            [-0.5_f32, -0.5, -0.5],
            [0.5, -0.5, -0.5],
            [0.5, 0.5, -0.5],
            [-0.5, 0.5, -0.5],
            [-0.5, -0.5, 0.5],
            [0.5, -0.5, 0.5],
            [0.5, 0.5, 0.5],
            [-0.5, 0.5, 0.5],
        ] {
            bytes.extend_from_slice(&x.to_le_bytes());
            bytes.extend_from_slice(&y.to_le_bytes());
            bytes.extend_from_slice(&z.to_le_bytes());
        }
        for i in [
            0_u16, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6, 0, 4, 5, 0, 5, 1, 3, 2, 6, 3, 6, 7, 1, 5, 6, 1, 6, 2, 0, 3, 7, 0,
            7, 4,
        ] {
            bytes.extend_from_slice(&i.to_le_bytes());
        }
        let gltf = r#"{
            "asset": {"version": "2.0"},
            "scene": 0,
            "scenes": [{"nodes": [0, 1, 2, 3, 4, 5]}],
            "nodes": [
                {"name": "landing_ground_0_0", "mesh": 0, "translation": [0, -0.5, 0], "scale": [10, 1, 10]},
                {"name": "basket_net", "mesh": 1, "translation": [-4, 1.0, -2], "scale": [1, 1, 1]},
                {"name": "rack_b_nets", "mesh": 2, "translation": [0, 1.0, -2], "scale": [1, 1, 1]},
                {"name": "eave fringe", "mesh": 1, "translation": [4, 1.0, -2], "scale": [1, 1, 1]},
                {"name": "verge_basket_path", "mesh": 1, "translation": [8, 1.0, -2], "scale": [1, 1, 1]},
                {"name": "bank_beyond", "mesh": 3, "translation": [12, 0.0, -2], "scale": [2, 1, 2]}
            ],
            "materials": [
                {"name": "landing_ground_0_0_normal"},
                {"name": "hewn wood PBR"},
                {"name": "tied meshes PBR"},
                {"name": "inland clay PBR"}
            ],
            "meshes": [
                {"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]},
                {"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 1}]},
                {"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 2}]},
                {"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 3}]}
            ],
            "accessors": [
                {"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3", "min": [-0.5, -0.5, -0.5], "max": [0.5, 0.5, 0.5]},
                {"bufferView": 1, "componentType": 5123, "count": 36, "type": "SCALAR"}
            ],
            "bufferViews": [
                {"buffer": 0, "byteOffset": 0, "byteLength": 96},
                {"buffer": 0, "byteOffset": 96, "byteLength": 72}
            ],
            "buffers": [{"uri": "box.bin", "byteLength": 168}]
        }"#;
        let model = Asset::from_slice_with(gltf.as_bytes(), |_| Ok::<_, String>(bytes.clone())).expect("model");
        let materials = BTreeMap::from([
            ("landing_ground_0_0_normal".to_owned(), MaterialKind::Ground),
            ("hewn wood PBR".to_owned(), MaterialKind::Solid),
            ("tied meshes PBR".to_owned(), MaterialKind::Net),
            ("inland clay PBR".to_owned(), MaterialKind::Ground),
        ]);
        let nodes = BTreeMap::from([
            ("eave fringe".to_owned(), MaterialKind::Brush),
            ("verge_basket_path".to_owned(), MaterialKind::Debris),
        ]);
        let g = Ground::new(&model, &materials, &nodes).expect("ground");

        // `basket_net` is solid (HARD), NOT a net!
        assert!(g.blocked(Vec3::new(-4.0, 1.0, 0.0), Vec3::new(-4.0, 1.0, -4.0)).is_some());
        assert!(!g.has_net(Vec3::new(-4.0, 1.0, 0.0), Vec3::new(-4.0, 1.0, -4.0)));
        // `rack_b_nets` wears `tied meshes PBR` (`Net`): distant rays pass through, `has_net` catches it.
        assert!(g.blocked(Vec3::new(0.0, 1.0, 0.0), Vec3::new(0.0, 1.0, -4.0)).is_none());
        assert!(g.has_net(Vec3::new(0.0, 1.0, 0.0), Vec3::new(0.0, 1.0, -4.0)));
        // `eave fringe` is overridden from Solid -> Brush.
        assert!(g.blocked(Vec3::new(4.0, 1.0, 0.0), Vec3::new(4.0, 1.0, -4.0)).is_none());
        assert!(g.brush_near_lens(Vec3::new(4.0, 1.0, -1.2), Quat::IDENTITY, 0.65));
        // `verge_basket_path` is overridden from Solid -> Debris (ignored by camera).
        assert!(g.blocked(Vec3::new(8.0, 1.0, 0.0), Vec3::new(8.0, 1.0, -4.0)).is_none());
        assert!(!g.brush_near_lens(Vec3::new(8.0, 1.0, -1.2), Quat::IDENTITY, 0.65));
        // `bank_beyond` (`Ground`) blocks camera rays (TERRAIN) without becoming walkable `floor` or `HARD`.
        assert!(g.blocked(Vec3::new(12.0, 2.0, -2.0), Vec3::new(12.0, -1.0, -2.0)).is_some());
        assert_eq!(g.floor(Vec3::new(12.0, 0.0, -2.0)), None);
        assert!(!g.touches_hard(Vec3::new(12.0, 0.5, -2.0), 0.3));
    }

    #[test]
    #[ignore = "it needs the models in out/art"]
    fn every_material_in_landing_and_home_is_classified() {
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let art = art.expect("there is an art folder");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("landing place");
        let landing_missing = unclassified_materials(place.model(), place.materials());
        assert!(landing_missing.is_empty(), "unclassified Landing materials: {landing_missing:?}");
        assert!(!place.nodes().is_empty(), "terms-14 must declare node overrides");
        let mesh_nodes: std::collections::BTreeSet<String> =
            place.model().pieces().map(|piece| piece.node().to_owned()).collect();
        for node in place.nodes().keys() {
            assert!(mesh_nodes.contains(node), "look.json nodes lists unknown mesh node '{node}'");
        }
        // Check on the real terms-14 model that `basket_net` is solid and NOT a net, and terms-13 still loads.
        let ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("terms-14 ground");
        let basket = Vec3::new(-2.870, 0.35, -9.270);
        assert!(
            ground.blocked(basket + Vec3::Z * 0.6, basket - Vec3::Z * 0.6).is_some(),
            "basket_net must block camera rays"
        );
        assert!(
            !ground.has_net(basket + Vec3::Z * 0.2, basket - Vec3::Z * 0.2),
            "basket_net must not be classified as a net"
        );

        let terms13 = rpg_look::Place::read("landing-real/terms-13/shared", Some(&art)).expect("terms-13 still loads");
        assert!(unclassified_materials(terms13.model(), terms13.materials()).is_empty());
        let _ = Ground::new(terms13.model(), terms13.materials(), terms13.nodes()).expect("terms-13 ground");

        let home_path = art.join("home-real/home-03/shared/home_lod0.glb");
        let home = rpg_look::read_model(&home_path).expect("home model");
        let home_missing = unclassified_materials(&home, &BTreeMap::new());
        assert!(home_missing.is_empty(), "unclassified Home materials: {home_missing:?}");
    }

    #[test]
    #[ignore = "it needs the sealed Landing terms-13 pack"]
    fn village_trunks_match_look_json_and_leave_seat_and_canoe_clear() {
        use rpg_core::Shape;

        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let art = art.expect("art folder");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("landing place");
        assert!(!place.trunks().is_empty(), "terms-13 look.json must declare trunks");

        let lib = crate::files::tests::library();
        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let village = lib.content.place(&scenario.state);
        let map = crate::map::Map::new(village, "landing").expect("map");
        let circles: Vec<([f64; 2], f64)> = village
            .obstacles
            .iter()
            .filter_map(|o| match o.shape {
                Shape::Circle { centre, radius } => Some((centre, radius)),
                _ => None,
            })
            .collect();

        for trunk in place.trunks() {
            let local = Vec3::from(trunk.at);
            let delta = map.heading(local);
            let origin = village.spots["path_home"].at;
            let expected = [origin.x + delta.x, origin.y + delta.y];
            let found = circles.iter().any(|&(c, r)| {
                (c[0] - expected[0]).hypot(c[1] - expected[1]) <= 0.025 && (r - f64::from(trunk.roots)).abs() <= 0.015
            });
            assert!(
                found,
                "village.toml missing or drifted trunk '{}' expected [{:.2}, {:.2}] roots={:.2}",
                trunk.node, expected[0], expected[1], trunk.roots
            );
        }

        // Verify `dad_seat` is clear of every non-seat obstacle (`BODY_RADIUS = 0.30 m`).
        let seat = village.spots["dad_seat"].at;
        for obs in &village.obstacles {
            if obs.seats.iter().any(|s| s == "dad_seat") {
                continue;
            }
            if let Shape::Circle { centre, radius } = obs.shape {
                let d = (centre[0] - seat.x).hypot(centre[1] - seat.y);
                assert!(d > radius + 0.30, "dad_seat collides with '{}' (d={d:.2}, r={radius:.2})", obs.name);
            }
        }

        // Verify `mended_canoe` has clear standing points within `slide_down_the_canoe`'s reach (`1.8 m`, `BODY_RADIUS = 0.30 m`).
        let canoe = village.things["mended_canoe"].at;
        let reach = 1.8_f64;
        let blocked = |x: f64, y: f64| {
            village.obstacles.iter().any(|obs| match &obs.shape {
                Shape::Circle { centre, radius } => (x - centre[0]).hypot(y - centre[1]) < radius + 0.30,
                Shape::Box { min, max } => {
                    x > min[0] - 0.30 && x < max[0] + 0.30 && y > min[1] - 0.30 && y < max[1] + 0.30
                }
                Shape::Outline { corners: pts, .. } => {
                    let mut inside = false;
                    let mut j = pts.len() - 1;
                    for (i, p) in pts.iter().enumerate() {
                        let q = pts[j];
                        if ((p[1] > y) != (q[1] > y)) && (x < (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]) + p[0]) {
                            inside = !inside;
                        }
                        j = i;
                    }
                    inside
                }
            })
        };
        let has_canoe_spot = (0..72_u32).any(|step| {
            let angle = f64::from(step) * std::f64::consts::TAU / 72.0;
            let (sin, cos) = angle.sin_cos();
            [1.1, 1.4, reach - 0.05].into_iter().any(|r| !blocked(canoe.x + r * cos, canoe.y + r * sin))
        });
        assert!(has_canoe_spot, "mended_canoe is completely enclosed by widened trunk obstacles");
    }

    #[test]
    #[ignore = "it needs the models in out/art"]
    fn a_net_is_there_though_a_ray_goes_through_it() {
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let art = art.expect("there is an art folder");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("it is a place");
        let ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("it has ground");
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
