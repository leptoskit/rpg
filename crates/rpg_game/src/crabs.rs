//! Ghost crabs and their burrows on the Landing's tidal mud (`out/art/crab/crab-01`).
//!
//! All dimensions, clip speeds, and burrow timings come from `crab-01/crab.json`
//! (`art/blender/crab/README.md`). Crabs face `+Z` with left `+X` and move sideways
//! only at the authored walk (`0.12 m/s`), run (`0.72 m/s`), and turn (`120 deg/s`)
//! rates so feet never slide. Both crab levels share the same 43 joints and 15 clips,
//! switching at 4 m (`size = 0.22`, `max_level = 1`) via `[detail]` in `village.toml`.
//!
//! Equal BC7 textures embedded in `crab_burrow_{a..d}.bc7.glb` (and `_far`) are decoded
//! and uploaded to the GPU once through `leptoskit_3d`'s content-addressed image cache
//! (`NamedImage::new` hashes image bytes with `xxh3_128` into `ImageKey::File`, keyed in
//! `TextureStore`). `pinch` and `hang` wait for the boy's real hand and are left unused.

use std::collections::BTreeMap;
use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{Asset, Easing, Play};
use leptoskit_game::{Animation3d, Entity, Mesh3d, Transform3d, World};
use serde::Deserialize;

use crate::camera::turn_between;
use crate::files;
use crate::ground::Ground;
use crate::lod::PropDetail;
use crate::people::{put, show};
use crate::play::TICK;
use crate::rules::Rules;

const FOLDER: &str = "crab/crab-01";

const REQUIRED_CLIPS: [&str; 15] = [
    "idle",
    "turn_left",
    "turn_right",
    "walk_left",
    "walk_right",
    "run_left",
    "run_right",
    "dive_left",
    "dive_right",
    "emerge_left",
    "emerge_right",
    "claws_up",
    "threat",
    "pinch",
    "hang",
];

const BURROW_NAMES: [&str; 4] = ["crab_burrow_a", "crab_burrow_b", "crab_burrow_c", "crab_burrow_d"];

/// Standard blend duration between non-cut clips (`art/blender/crab/README.md`).
const BLEND: f32 = 0.10;

/// Distance and speed thresholds for the boy's presence on the mud.
const THREAT_DIST: f32 = 1.5;
const THREAT_RELEASE_DIST: f32 = 1.85;
const FLEE_WALK_DIST: f32 = 0.8;
const FLEE_RUN_DIST: f32 = 2.0;
const PEEK_RETRACT_DIST: f32 = 1.3;
const EMERGE_CLEAR_DIST: f32 = 3.0;
const BOY_RUN_SPEED: f32 = 1.9;
const BOY_WALK_SPEED: f32 = 0.12;

/// Wandering band around a crab's own burrow, in metres.
const WANDER_MIN: f32 = 0.16;
const WANDER_MAX: f32 = 0.72;

/// Length of one tick-anchored wander epoch (8.0 s at 60 Hz): covers up to a 180° turn (1.5 s),
/// a 0.45 m sideways scurry at 0.12 m/s (3.75 s), and at least 2.75 s of idle.
const WANDER_EPOCH_TICKS: u64 = 480;

/// Maximum pairwise distance between precomputed wander waypoints, in metres.
const WANDER_LEG_MAX: f32 = 0.45;

/// Alignment tolerance (radians) before transitioning from turning to locomotion or threat.
const ALIGN_TOL: f32 = 0.09;

/// Eight burrow sites along the Landing's flat tidal mud in Landing model space:
/// `(x, z, yaw_deg, variant, seed)`. Chosen on `terms-13` `landing_ground` above
/// `water_level = -0.82 m`, clear of canoes, mooring posts, mangrove roots, and `tide_twig`,
/// and right beside the walkable tidal mud edge from `end_of_the_rack` to `by_dads_canoe`.
const COLONIES: [(f32, f32, f32, usize, u32); 8] = [
    (1.00, -11.00, 25.0, 0, 0x3141_5927),
    (0.75, -13.75, -40.0, 1, 0x2718_2819),
    (0.00, -15.25, 115.0, 2, 0x1618_0340),
    (-0.50, -16.75, -120.0, 3, 0x1414_2136),
    (-1.00, -18.50, 60.0, 0, 0x1732_0508),
    (-1.50, -21.00, -15.0, 1, 0x2236_0680),
    (-1.25, -23.25, 155.0, 2, 0x2645_7513),
    (-1.75, -25.00, -85.0, 3, 0x2828_4271),
];

#[derive(Deserialize)]
struct CrabPack {
    files: BTreeMap<String, PackFile>,
    detail: PackDetail,
    clips: BTreeMap<String, ClipSpec>,
    hole: HoleSpec,
}

#[derive(Deserialize)]
struct PackFile {
    game: String,
}

#[derive(Deserialize)]
struct PackDetail {
    size: f32,
}

#[derive(Deserialize)]
struct ClipSpec {
    last_key: u32,
    seconds: f32,
    loops: bool,
    metres_a_second_to_its_left: f32,
    degrees_a_second_to_its_left: f32,
}

#[derive(Deserialize)]
struct HoleSpec {
    stop_short_m: f32,
    watch_keys: [u32; 2],
    burrows: BTreeMap<String, BurrowSpec>,
}

#[derive(Deserialize)]
struct BurrowSpec {
    floor_m: f32,
}

/// Authored kinematic parameters loaded from `crab.json`.
#[derive(Clone, Copy, Debug)]
struct Spec {
    walk_speed: f32,
    run_speed: f32,
    turn_rad_s: f32,
    stop_short_m: f32,
    run_keys: u32,
    dive_keys: u32,
    emerge_keys: u32,
    watch_start: u32,
    watch_end: u32,
    claws_up_keys: u32,
    durations: ClipDurations,
}

#[derive(Clone, Copy, Debug)]
struct ClipDurations {
    idle: f32,
    turn: f32,
    walk: f32,
    run: f32,
    dive: f32,
    emerge: f32,
    claws_up: f32,
    threat: f32,
}

impl ClipDurations {
    fn of(self, clip: &str) -> f32 {
        match clip {
            "idle" => self.idle,
            "turn_left" | "turn_right" => self.turn,
            "walk_left" | "walk_right" => self.walk,
            "run_left" | "run_right" => self.run,
            "dive_left" | "dive_right" => self.dive,
            "emerge_left" | "emerge_right" => self.emerge,
            "claws_up" => self.claws_up,
            "threat" => self.threat,
            _ => self.idle,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Side {
    Left,
    Right,
}

impl Side {
    const fn opposite(self) -> Self {
        match self {
            Self::Left => Self::Right,
            Self::Right => Self::Left,
        }
    }

    const fn walk_clip(self) -> &'static str {
        match self {
            Self::Left => "walk_left",
            Self::Right => "walk_right",
        }
    }

    const fn run_clip(self) -> &'static str {
        match self {
            Self::Left => "run_left",
            Self::Right => "run_right",
        }
    }

    const fn dive_clip(self) -> &'static str {
        match self {
            Self::Left => "dive_left",
            Self::Right => "dive_right",
        }
    }

    const fn emerge_clip(self) -> &'static str {
        match self {
            Self::Left => "emerge_left",
            Self::Right => "emerge_right",
        }
    }

    /// World horizontal direction of this side given the crab's yaw (crab faces `+Z`, left `+X`).
    fn direction(self, yaw: f32) -> Vec3 {
        let left = Quat::from_rotation_y(yaw) * Vec3::X;
        match self {
            Self::Left => left,
            Self::Right => -left,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum State {
    /// Tick-anchored ambient wander around the burrow so snapshots and from-start replays match.
    Wander {
        synced: bool,
    },
    Idle {
        left: f32,
    },
    TurnToWalk {
        target_yaw: f32,
        side: Side,
        goal: Vec3,
    },
    Walk {
        side: Side,
        goal: Vec3,
        left: f32,
    },
    TurnToThreat {
        target_yaw: f32,
    },
    ClawsUp {
        key: u32,
    },
    Threat {
        calm_s: f32,
    },
    ClawsDown {
        key: u32,
    },
    TurnToFlee {
        target_yaw: f32,
        side: Side,
        stop_at: Vec3,
    },
    RunToHole {
        side: Side,
        stop_at: Vec3,
        run_key: u32,
        ticks_left: u32,
    },
    Dive {
        side: Side,
        key: u32,
    },
    Hidden {
        dive_side: Side,
        calm_s: f32,
        wait_s: f32,
    },
    Emerge {
        side: Side,
        key: u32,
        watch_loops_left: u8,
    },
    Retract {
        side: Side,
        key: u32,
    },
}

#[derive(Clone, Copy, Debug)]
struct WanderPose {
    at: Vec3,
    yaw: f32,
    clip: &'static str,
    phase: f32,
}

#[derive(Clone, Copy, Debug)]
struct AnimState {
    clip: &'static str,
    speed: f32,
    once: bool,
    /// Normalized clip phase (`0.0..=1.0`) tracked deterministically so LOD swaps stay seamless.
    phase: f32,
    easing_flip: bool,
}

struct Crab {
    burrow_entity: Entity,
    burrow_variant: usize,
    burrow_at: Vec3,
    burrow_tilt: Quat,
    burrow_lod: u8,

    entity: Entity,
    lod: u8,
    visible: bool,
    at: Vec3,
    yaw: f32,
    state: State,
    anim: AnimState,
    seed: u32,
    offset_ticks: u64,
    waypoints: Vec<Vec3>,
}

pub(crate) struct Crabs {
    spec: Spec,
    crab_assets: [Arc<Asset>; 2],
    burrow_assets: [[Arc<Asset>; 2]; 4],
    crab_detail: PropDetail,
    burrow_detail: PropDetail,
    water_level: f32,
    prev_hero: Option<Vec3>,
    crabs: Vec<Crab>,
}

#[cfg(test)]
#[derive(Debug, PartialEq)]
pub(crate) struct CrabSnapshot {
    pub(crate) at: Vec3,
    pub(crate) yaw: f32,
    pub(crate) clip: &'static str,
    pub(crate) visible: bool,
    pub(crate) lod: u8,
    pub(crate) burrow_lod: u8,
}

impl Crabs {
    pub(crate) fn new(
        world: &mut World,
        art: &Path,
        rules: &Rules,
        ground: &Ground,
        water_level: Option<f32>,
    ) -> Result<Self, String> {
        let folder = art.join(FOLDER);
        let pack_path = folder.join("crab.json");
        let pack_bytes = files::read_verified(&pack_path, None)?;
        let pack: CrabPack =
            serde_json::from_slice(&pack_bytes).map_err(|e| format!("{}: {e}", pack_path.display()))?;

        let spec = parse_spec(&pack)?;
        let load_glb = |key: &str| -> Result<Arc<Asset>, String> {
            let file = pack.files.get(key).ok_or_else(|| format!("crab.json missing file `{key}`"))?;
            let path = folder.join(&file.game);
            files::verify(&path, None)?;
            let reload_path = path.clone();
            let asset = Asset::reloadable(move || Asset::from_file_with_reloadable_images(&reload_path))
                .map_err(|e| format!("{}: {e}", path.display()))?;
            Ok(Arc::new(asset))
        };

        let crab_near = load_glb("ghost_crab")?;
        let crab_far = load_glb("ghost_crab_far")?;
        for (label, asset) in [("ghost_crab", &crab_near), ("ghost_crab_far", &crab_far)] {
            for clip in REQUIRED_CLIPS {
                if asset.clip_duration(clip).is_none() {
                    return Err(format!("{label}: missing clip `{clip}`"));
                }
            }
        }
        let crab_assets = [crab_near, crab_far];

        let mut burrow_vec = Vec::with_capacity(BURROW_NAMES.len());
        for name in BURROW_NAMES {
            let near = load_glb(name)?;
            let far = load_glb(&format!("{name}_far"))?;
            burrow_vec.push([near, far]);
        }
        let burrow_assets: [[Arc<Asset>; 2]; 4] =
            burrow_vec.try_into().map_err(|_| "expected four burrow variants".to_owned())?;

        let detail = &rules.content.place(&rules.scenario.state).detail;
        let crab_detail = PropDetail::for_node(detail, "ghost_crab", pack.detail.size);
        let burrow_detail = PropDetail::for_node(detail, "crab_burrow_a", pack.detail.size);
        let water_level = water_level.unwrap_or(-0.82);

        let mut crabs = Vec::with_capacity(COLONIES.len());
        for &(x, z, yaw_deg, variant, seed) in &COLONIES {
            let variant = variant % BURROW_NAMES.len();
            let raw = Vec3::new(x, 0.0, z);
            let Some(center_y) = ground.height(raw) else {
                continue;
            };
            if center_y <= water_level + 0.005 {
                continue;
            }
            let floor_m = pack.hole.burrows.get(BURROW_NAMES[variant]).map_or(0.002, |b| b.floor_m);
            let (burrow_at, burrow_tilt) = fit_burrow_to_mud(ground, raw, center_y, floor_m);
            let burrow_rot = burrow_tilt * Quat::from_rotation_y(yaw_deg.to_radians());
            let burrow_entity = world.spawn((
                Transform3d { translation: burrow_at, rotation: burrow_rot, ..Transform3d::IDENTITY },
                Mesh3d::new(Arc::clone(&burrow_assets[variant][0])),
            ));

            let waypoints = build_crab_waypoints(burrow_at, yaw_deg, seed, ground, water_level, spec.stop_short_m);
            let offset_ticks = u64::from(seed) % WANDER_EPOCH_TICKS;
            let initial = wander_pose_at(&waypoints, seed, offset_ticks, spec, ground, 0);
            let entity = world.spawn((
                Transform3d {
                    translation: initial.at,
                    rotation: Quat::from_rotation_y(initial.yaw),
                    ..Transform3d::IDENTITY
                },
                Mesh3d::new(Arc::clone(&crab_assets[0])),
                Animation3d(Play::new(initial.clip).phase(initial.phase)),
            ));

            crabs.push(Crab {
                burrow_entity,
                burrow_variant: variant,
                burrow_at,
                burrow_tilt,
                burrow_lod: 0,
                entity,
                lod: 0,
                visible: true,
                at: initial.at,
                yaw: initial.yaw,
                state: State::Wander { synced: false },
                anim: AnimState {
                    clip: initial.clip,
                    speed: 1.0,
                    once: false,
                    phase: initial.phase,
                    easing_flip: false,
                },
                seed,
                offset_ticks,
                waypoints,
            });
        }

        Ok(Self { spec, crab_assets, burrow_assets, crab_detail, burrow_detail, water_level, prev_hero: None, crabs })
    }

    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        tick: u64,
        hero_at: Vec3,
        ground: &Ground,
        eye: Vec3,
        fov_y: f32,
    ) {
        let hero_speed = self.prev_hero.map_or(0.0, |prev| {
            let speed = (hero_at - prev).with_y(0.0).length() / TICK;
            // Ignore single-tick teleports (scenario load / seat snaps) so they don't spoof a sprint.
            if speed > 6.0 { 0.0 } else { speed }
        });
        self.prev_hero = Some(hero_at);
        let hero_running = hero_speed >= BOY_RUN_SPEED;
        let hero_walking = hero_speed >= BOY_WALK_SPEED && !hero_running;

        let spec = self.spec;
        let water_level = self.water_level;
        for crab in &mut self.crabs {
            // 1. Update burrow LOD (near <-> far at 4 m).
            let next_burrow_lod =
                self.burrow_detail.choose(eye.distance(crab.burrow_at), fov_y, crab.burrow_lod).min(1);
            if next_burrow_lod != crab.burrow_lod {
                crab.burrow_lod = next_burrow_lod;
                if let Some(mesh) = world.get_component_mut::<Mesh3d>(crab.burrow_entity) {
                    mesh.asset = Arc::clone(&self.burrow_assets[crab.burrow_variant][usize::from(next_burrow_lod)]);
                }
            }

            // 2. Step deterministic crab behaviour.
            step_crab(world, crab, tick, spec, ground, water_level, hero_at, hero_walking, hero_running);

            // 3. Advance local animation clock and update crab LOD (preserving clip phase across swaps).
            advance_anim_clock(&mut crab.anim, spec.durations);
            if crab.visible {
                let next_lod = self.crab_detail.choose(eye.distance(crab.at), fov_y, crab.lod).min(1);
                if next_lod != crab.lod {
                    crab.lod = next_lod;
                    if let Some(mesh) = world.get_component_mut::<Mesh3d>(crab.entity) {
                        mesh.asset = Arc::clone(&self.crab_assets[usize::from(next_lod)]);
                    }
                    sync_anim_phase_on_lod_swap(world, crab);
                }
            }
        }
    }

    #[cfg(test)]
    pub(crate) fn count(&self) -> usize {
        self.crabs.len()
    }

    #[cfg(test)]
    pub(crate) fn burrow_positions(&self) -> Vec<(Vec3, Quat)> {
        self.crabs.iter().map(|c| (c.burrow_at, c.burrow_tilt)).collect()
    }

    #[cfg(test)]
    pub(crate) fn crab_snapshot(&self, index: usize) -> Option<CrabSnapshot> {
        self.crabs.get(index).map(|c| CrabSnapshot {
            at: c.at,
            yaw: c.yaw,
            clip: c.anim.clip,
            visible: c.visible,
            lod: c.lod,
            burrow_lod: c.burrow_lod,
        })
    }
}

#[expect(clippy::too_many_arguments, reason = "self-contained crab state machine step")]
fn step_crab(
    world: &mut World,
    crab: &mut Crab,
    tick: u64,
    spec: Spec,
    ground: &Ground,
    water_level: f32,
    hero_at: Vec3,
    hero_walking: bool,
    hero_running: bool,
) {
    // Evaluate tick-anchored position first when unsynced so threat/flee distances on a snapshot's
    // first frame match a from-start replay.
    if let State::Wander { synced: false } = crab.state {
        let pose = wander_pose_at(&crab.waypoints, crab.seed, crab.offset_ticks, spec, ground, tick);
        crab.at = pose.at;
        crab.yaw = pose.yaw;
    }

    let dist_to_hero = (hero_at - crab.at).with_y(0.0).length();
    let hole_dist_to_hero = (hero_at - crab.burrow_at).with_y(0.0).length();

    let should_flee = dist_to_hero <= FLEE_WALK_DIST || (hero_running && dist_to_hero <= FLEE_RUN_DIST);
    let should_threat = !should_flee && hero_walking && dist_to_hero <= THREAT_DIST;

    match crab.state {
        State::Wander { .. } | State::Idle { .. } | State::TurnToWalk { .. } | State::Walk { .. } => {
            if should_flee {
                begin_flee(world, crab, spec, ground);
                return;
            }
            if should_threat {
                let target_yaw = yaw_facing(crab.at, hero_at);
                if turn_between(crab.yaw, target_yaw).abs() <= ALIGN_TOL {
                    crab.yaw = target_yaw;
                    crab.state = State::ClawsUp { key: 0 };
                    play_clip(world, crab, "claws_up", 1.0, true, BLEND, None);
                    sync_transform(world, crab, false);
                } else {
                    crab.state = State::TurnToThreat { target_yaw };
                }
                return;
            }
        }
        State::TurnToThreat { .. } | State::ClawsUp { .. } | State::Threat { .. } | State::ClawsDown { .. } => {
            if should_flee {
                begin_flee(world, crab, spec, ground);
                return;
            }
        }
        State::TurnToFlee { .. }
        | State::RunToHole { .. }
        | State::Dive { .. }
        | State::Hidden { .. }
        | State::Emerge { .. }
        | State::Retract { .. } => {}
    }

    match crab.state {
        State::Wander { synced } => {
            let pose = wander_pose_at(&crab.waypoints, crab.seed, crab.offset_ticks, spec, ground, tick);
            crab.at = pose.at;
            crab.yaw = pose.yaw;
            if !synced {
                crab.state = State::Wander { synced: true };
                play_clip(world, crab, pose.clip, 1.0, false, 0.0, Some(pose.phase));
            } else if crab.anim.clip != pose.clip {
                play_clip(world, crab, pose.clip, 1.0, false, BLEND, Some(pose.phase));
            }
            sync_transform(world, crab, false);
        }
        State::Idle { mut left } => {
            left -= TICK;
            if crab.anim.clip != "idle" {
                play_clip(world, crab, "idle", 1.0, false, BLEND, None);
            }
            if left <= 0.0 {
                if let Some(goal) = pick_wander_goal(crab, tick, ground, water_level) {
                    let (target_yaw, side) = best_side_move(crab.yaw, crab.at, goal);
                    if turn_between(crab.yaw, target_yaw).abs() <= ALIGN_TOL {
                        crab.yaw = target_yaw;
                        let travel = (goal.with_y(0.0).distance(crab.at.with_y(0.0)) / spec.walk_speed).max(0.3);
                        crab.state = State::Walk { side, goal, left: travel + 0.25 };
                        play_clip(world, crab, side.walk_clip(), 1.0, false, BLEND, None);
                    } else {
                        crab.state = State::TurnToWalk { target_yaw, side, goal };
                    }
                } else {
                    crab.state = State::Idle { left: 1.5 + 1.5 * hash01(crab.seed, tick ^ 0x1D1E_0001) };
                }
            } else {
                crab.state = State::Idle { left };
            }
            sync_transform(world, crab, false);
        }
        State::TurnToWalk { target_yaw, side, goal } => {
            if step_turn(world, crab, target_yaw, spec.turn_rad_s) {
                let travel = (goal.with_y(0.0).distance(crab.at.with_y(0.0)) / spec.walk_speed).max(0.3);
                crab.state = State::Walk { side, goal, left: travel + 0.25 };
                play_clip(world, crab, side.walk_clip(), 1.0, false, BLEND, None);
            }
            sync_transform(world, crab, false);
        }
        State::Walk { side, goal, mut left } => {
            let step = spec.walk_speed * TICK;
            let to = (goal - crab.at).with_y(0.0);
            let dist = to.length();
            left -= TICK;
            if dist <= step || left <= 0.0 {
                crab.state = State::Idle { left: 1.2 + 2.6 * hash01(crab.seed, tick ^ 0x1D1E_0002) };
                play_clip(world, crab, "idle", 1.0, false, BLEND, None);
            } else {
                let next = crab.at + side.direction(crab.yaw) * step;
                if can_step_to(ground, water_level, crab.burrow_at, crab.at, next)
                    && let Some(y) = ground.height(next)
                {
                    crab.at = next.with_y(y);
                    crab.state = State::Walk { side, goal, left };
                    if crab.anim.clip != side.walk_clip() {
                        play_clip(world, crab, side.walk_clip(), 1.0, false, BLEND, None);
                    }
                } else {
                    crab.state = State::Idle { left: 1.0 + 1.8 * hash01(crab.seed, tick ^ 0x1D1E_0003) };
                    play_clip(world, crab, "idle", 1.0, false, BLEND, None);
                }
            }
            sync_transform(world, crab, false);
        }
        State::TurnToThreat { .. } => {
            let target_yaw = yaw_facing(crab.at, hero_at);
            if dist_to_hero > THREAT_RELEASE_DIST {
                crab.state = State::Idle { left: 1.0 + 1.5 * hash01(crab.seed, tick ^ 0x1D1E_0004) };
                play_clip(world, crab, "idle", 1.0, false, BLEND, None);
            } else if step_turn(world, crab, target_yaw, spec.turn_rad_s) {
                crab.state = State::ClawsUp { key: 0 };
                play_clip(world, crab, "claws_up", 1.0, true, BLEND, None);
            } else {
                crab.state = State::TurnToThreat { target_yaw };
            }
            sync_transform(world, crab, false);
        }
        State::ClawsUp { mut key } => {
            key += 1;
            if key >= spec.claws_up_keys {
                crab.state = State::Threat { calm_s: 0.0 };
                // `claws_up` last key equals `threat` first key -> exact cut.
                play_clip(world, crab, "threat", 1.0, false, 0.0, Some(0.0));
            } else {
                crab.state = State::ClawsUp { key };
            }
            sync_transform(world, crab, false);
        }
        State::Threat { mut calm_s } => {
            if dist_to_hero > THREAT_RELEASE_DIST {
                calm_s += TICK;
                if calm_s >= 0.55 {
                    crab.state = State::ClawsDown { key: 0 };
                    // No clip lowers the claws: play `claws_up` backwards.
                    play_clip(world, crab, "claws_up", -1.0, true, BLEND, None);
                } else {
                    crab.state = State::Threat { calm_s };
                }
            } else {
                crab.state = State::Threat { calm_s: 0.0 };
            }
            sync_transform(world, crab, false);
        }
        State::ClawsDown { mut key } => {
            key += 1;
            if key >= spec.claws_up_keys {
                crab.state = State::Idle { left: 1.2 + 1.8 * hash01(crab.seed, tick ^ 0x1D1E_0005) };
                play_clip(world, crab, "idle", 1.0, false, BLEND, None);
            } else {
                crab.state = State::ClawsDown { key };
            }
            sync_transform(world, crab, false);
        }
        State::TurnToFlee { target_yaw, side, stop_at } => {
            if step_turn(world, crab, target_yaw, spec.turn_rad_s) {
                enter_run_or_dive(world, crab, spec, side, stop_at, true);
            }
            sync_transform(world, crab, false);
        }
        State::RunToHole { side, stop_at, mut run_key, mut ticks_left } => {
            let step = spec.run_speed * TICK;
            let to = (stop_at - crab.at).with_y(0.0);
            let dist = to.length();
            if ticks_left <= 1 || dist <= step * 0.6 {
                crab.at = stop_at;
                run_key = (run_key + 1) % spec.run_keys;
                // Wait for key 0 of `run_` before cutting to `dive_` (`crab.json`: at_key 0).
                if run_key == 0 {
                    crab.state = State::Dive { side, key: 0 };
                    play_clip(world, crab, side.dive_clip(), 1.0, true, 0.0, Some(0.0));
                    sync_transform(world, crab, true);
                    return;
                }
                crab.state = State::RunToHole { side, stop_at, run_key, ticks_left: 1 };
            } else {
                let next = crab.at + side.direction(crab.yaw) * step;
                let y = ground.height(next).unwrap_or(crab.burrow_at.y);
                crab.at = next.with_y(y);
                run_key = (run_key + 1) % spec.run_keys;
                ticks_left -= 1;
                crab.state = State::RunToHole { side, stop_at, run_key, ticks_left };
            }
            sync_transform(world, crab, false);
        }
        State::Dive { side, mut key } => {
            key += 1;
            if key >= spec.dive_keys {
                crab.visible = false;
                show(world, crab.entity, false);
                let wait_s = 3.2 + 2.4 * hash01(crab.seed, tick ^ 0xD1AE_0001);
                crab.state = State::Hidden { dive_side: side, calm_s: 0.0, wait_s };
            } else {
                crab.state = State::Dive { side, key };
            }
        }
        State::Hidden { dive_side, mut calm_s, wait_s } => {
            if hole_dist_to_hero >= EMERGE_CLEAR_DIST {
                calm_s += TICK;
                if calm_s >= wait_s {
                    let emerge_side = dive_side.opposite();
                    crab.visible = true;
                    show(world, crab.entity, true);
                    sync_transform(world, crab, true);
                    let watch_loops = 1 + u8::try_from(hash_u32(crab.seed, tick ^ 0xE3E4_0001) % 2).unwrap_or(0);
                    crab.state = State::Emerge { side: emerge_side, key: 0, watch_loops_left: watch_loops };
                    play_clip(world, crab, emerge_side.emerge_clip(), 1.0, true, 0.0, Some(0.0));
                } else {
                    crab.state = State::Hidden { dive_side, calm_s, wait_s };
                }
            } else {
                crab.state = State::Hidden { dive_side, calm_s: 0.0, wait_s };
            }
        }
        State::Emerge { side, mut key, mut watch_loops_left } => {
            let spooked_while_peeking =
                hole_dist_to_hero <= PEEK_RETRACT_DIST || (hero_running && hole_dist_to_hero <= FLEE_RUN_DIST);
            if key <= spec.watch_end && spooked_while_peeking {
                if key == 0 {
                    crab.visible = false;
                    show(world, crab.entity, false);
                    let wait_s = 3.2 + 2.0 * hash01(crab.seed, tick ^ 0xD1AE_0002);
                    crab.state = State::Hidden { dive_side: side.opposite(), calm_s: 0.0, wait_s };
                } else {
                    #[expect(clippy::cast_precision_loss, reason = "clip key <= 112")]
                    let phase = key as f32 / spec.emerge_keys as f32;
                    crab.state = State::Retract { side, key };
                    play_clip(world, crab, side.emerge_clip(), -1.0, true, 0.0, Some(phase));
                }
                return;
            }

            key += 1;
            if key == spec.watch_end && (watch_loops_left > 0 || hole_dist_to_hero < EMERGE_CLEAR_DIST) {
                watch_loops_left = watch_loops_left.saturating_sub(1);
                key = spec.watch_start;
                crab.state = State::Emerge { side, key, watch_loops_left };
                #[expect(clippy::cast_precision_loss, reason = "clip key <= 112")]
                let phase = spec.watch_start as f32 / spec.emerge_keys as f32;
                // Keys 22 and 66 are identical poses; alternate easing with fade=0 so scene_sync restarts cleanly.
                crab.anim.easing_flip = !crab.anim.easing_flip;
                play_clip(world, crab, side.emerge_clip(), 1.0, true, 0.0, Some(phase));
            } else if key >= spec.emerge_keys {
                crab.state = State::Idle { left: 1.0 + 2.0 * hash01(crab.seed, tick ^ 0x1D1E_0006) };
                // `emerge_` last key cuts directly to `idle` (`crab.json`).
                play_clip(world, crab, "idle", 1.0, false, 0.0, Some(0.0));
                sync_transform(world, crab, false);
            } else {
                crab.state = State::Emerge { side, key, watch_loops_left };
            }
        }
        State::Retract { side, mut key } => {
            key = key.saturating_sub(1);
            if key == 0 {
                crab.visible = false;
                show(world, crab.entity, false);
                let wait_s = 3.2 + 2.2 * hash01(crab.seed, tick ^ 0xD1AE_0003);
                crab.state = State::Hidden { dive_side: side.opposite(), calm_s: 0.0, wait_s };
            } else {
                crab.state = State::Retract { side, key };
            }
        }
    }
}

fn begin_flee(world: &mut World, crab: &mut Crab, spec: Spec, ground: &Ground) {
    let from_hole = (crab.at - crab.burrow_at).with_y(0.0);
    let approach_dir =
        if from_hole.length() > 1.0e-3 { from_hole.normalize() } else { Quat::from_rotation_y(crab.yaw) * Vec3::X };
    let stop_xz = crab.burrow_at + approach_dir * spec.stop_short_m;
    // Align dive stop point onto the burrow's tangent plane so the 7.5 cm dive hits the exact mouth.
    let stop_local = crab.burrow_tilt * (approach_dir * spec.stop_short_m);
    let stop_y = (crab.burrow_at.y + stop_local.y).max(ground.height(stop_xz).unwrap_or(crab.burrow_at.y) - 0.002);
    let stop_at = stop_xz.with_y(stop_y);
    let run_dir = -approach_dir;
    let (target_yaw, side) = best_side_for_dir(crab.yaw, run_dir);

    if turn_between(crab.yaw, target_yaw).abs() <= ALIGN_TOL {
        crab.yaw = target_yaw;
        enter_run_or_dive(world, crab, spec, side, stop_at, false);
    } else {
        crab.state = State::TurnToFlee { target_yaw, side, stop_at };
    }
    sync_transform(world, crab, matches!(crab.state, State::Dive { .. }));
}

fn enter_run_or_dive(world: &mut World, crab: &mut Crab, spec: Spec, side: Side, stop_at: Vec3, from_turn: bool) {
    let dist = (stop_at - crab.at).with_y(0.0).length();
    let step = spec.run_speed * TICK;
    if dist <= step * 1.25 {
        crab.at = stop_at;
        crab.state = State::Dive { side, key: 0 };
        let fade = if from_turn { 0.08 } else { BLEND };
        play_clip(world, crab, side.dive_clip(), 1.0, true, fade, Some(0.0));
        return;
    }

    #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "short burrow sprint")]
    let ticks_left = (dist / step).round().max(1.0) as u32;
    // Choose starting run phase so the crab reaches `stop_at` exactly on key 0 of `run_`.
    let start_key = (spec.run_keys - (ticks_left % spec.run_keys)) % spec.run_keys;
    #[expect(clippy::cast_precision_loss, reason = "run_keys == 10")]
    let start_phase = start_key as f32 / spec.run_keys as f32;
    crab.state = State::RunToHole { side, stop_at, run_key: start_key, ticks_left };
    play_clip(world, crab, side.run_clip(), 1.0, false, BLEND, Some(start_phase));
}

/// Steps `crab.yaw` toward `target_yaw` at the authored `120 deg/s` turn rate. Returns `true` when aligned.
fn step_turn(world: &mut World, crab: &mut Crab, target_yaw: f32, turn_rad_s: f32) -> bool {
    let delta = turn_between(crab.yaw, target_yaw);
    let step = turn_rad_s * TICK;
    if delta.abs() <= step.max(ALIGN_TOL * 0.5) {
        crab.yaw = target_yaw;
        true
    } else {
        let clip = if delta > 0.0 { "turn_left" } else { "turn_right" };
        crab.yaw = wrap_angle(crab.yaw + delta.signum() * step);
        if crab.anim.clip != clip {
            play_clip(world, crab, clip, 1.0, false, BLEND, None);
        }
        false
    }
}

fn best_side_move(current_yaw: f32, from: Vec3, to: Vec3) -> (f32, Side) {
    let dir = (to - from).with_y(0.0).normalize_or(Vec3::X);
    best_side_for_dir(current_yaw, dir)
}

/// Chooses the `(yaw, Side)` requiring the smaller turn (`<= 90 deg`) so sideways travel aligns with `dir`.
fn best_side_for_dir(current_yaw: f32, dir: Vec3) -> (f32, Side) {
    let yaw_left = (-dir.z).atan2(dir.x);
    let yaw_right = wrap_angle(yaw_left + std::f32::consts::PI);
    if turn_between(current_yaw, yaw_left).abs() <= turn_between(current_yaw, yaw_right).abs() {
        (yaw_left, Side::Left)
    } else {
        (yaw_right, Side::Right)
    }
}

/// Yaw that points the crab's `+Z` face toward `target`.
fn yaw_facing(from: Vec3, target: Vec3) -> f32 {
    let to = (target - from).with_y(0.0);
    to.x.atan2(to.z)
}

fn wrap_angle(angle: f32) -> f32 {
    (angle + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI
}

fn build_crab_waypoints(
    burrow_at: Vec3,
    yaw_deg: f32,
    seed: u32,
    ground: &Ground,
    water_level: f32,
    stop_short_m: f32,
) -> Vec<Vec3> {
    let mut points = Vec::new();
    for attempt in 0..24_u64 {
        let ang = hash01(seed, attempt * 2 + 1) * std::f32::consts::TAU;
        let r = 0.22 + 0.24 * hash01(seed, attempt * 2 + 2);
        let candidate = burrow_at + Vec3::new(ang.cos() * r, 0.0, ang.sin() * r);
        if let Some(y) = ground.height(candidate)
            && y > water_level + 0.015
            && (y - burrow_at.y).abs() <= 0.22
            && ground.blocked(burrow_at + Vec3::Y * 0.05, candidate.with_y(y) + Vec3::Y * 0.05).is_none()
        {
            points.push(candidate.with_y(y));
            break;
        }
    }
    if points.is_empty() {
        let mut fallback =
            burrow_at + Quat::from_rotation_y(yaw_deg.to_radians()) * Vec3::new(stop_short_m + 0.12, 0.0, 0.0);
        fallback.y = ground.height(fallback).unwrap_or(burrow_at.y);
        points.push(fallback);
    }

    for attempt in 0..96_u64 {
        if points.len() >= 8 {
            break;
        }
        let ang = hash01(seed, 100 + attempt * 2) * std::f32::consts::TAU;
        let r = WANDER_MIN + (WANDER_MAX - WANDER_MIN) * hash01(seed, 101 + attempt * 2);
        let candidate = burrow_at + Vec3::new(ang.cos() * r, 0.0, ang.sin() * r);
        let Some(y) = ground.height(candidate) else {
            continue;
        };
        if y <= water_level + 0.015 || (y - burrow_at.y).abs() > 0.22 {
            continue;
        }
        let pt = candidate.with_y(y);
        let ok = points.iter().all(|&other| {
            let d = pt.with_y(0.0).distance(other.with_y(0.0));
            (0.16..=WANDER_LEG_MAX).contains(&d) && segment_clear_for_crab(ground, water_level, burrow_at, other, pt)
        });
        if ok {
            points.push(pt);
        }
    }
    points
}

fn segment_clear_for_crab(ground: &Ground, water_level: f32, burrow: Vec3, from: Vec3, to: Vec3) -> bool {
    if !can_step_to(ground, water_level, burrow, from, to) {
        return false;
    }
    for frac in [0.25_f32, 0.50, 0.75] {
        let mid = from.lerp(to, frac);
        if mid.with_y(0.0).distance(burrow.with_y(0.0)) < 0.12 {
            return false;
        }
        let Some(y) = ground.height(mid) else {
            return false;
        };
        if y <= water_level + 0.015 || (y - burrow.y).abs() > 0.22 {
            return false;
        }
    }
    true
}

fn crab_waypoint(waypoints: &[Vec3], seed: u32, epoch: u64) -> Vec3 {
    if waypoints.len() <= 1 {
        return waypoints.first().copied().unwrap_or(Vec3::ZERO);
    }
    // Split waypoints by epoch parity so consecutive epochs always pick distinct waypoints.
    let h = hash_u32(seed, epoch.wrapping_mul(0x9E37_79B9) ^ 0xA5A5_5A5A) as usize;
    let idx = if epoch.is_multiple_of(2) {
        (h % waypoints.len().div_ceil(2)) * 2
    } else {
        (h % (waypoints.len() / 2)) * 2 + 1
    };
    waypoints[idx]
}

fn epoch_move(waypoints: &[Vec3], seed: u32, epoch: u64) -> (Vec3, Vec3, f32, Side) {
    let from = crab_waypoint(waypoints, seed, epoch);
    let to = crab_waypoint(waypoints, seed, epoch + 1);
    let delta = (to - from).with_y(0.0);
    let side = if hash_u32(seed, epoch ^ 0x51DE_0001).is_multiple_of(2) { Side::Left } else { Side::Right };
    if delta.length() <= 1.0e-3 {
        let yaw = hash01(seed, 0xBA5E) * std::f32::consts::TAU - std::f32::consts::PI;
        return (from, to, yaw, side);
    }
    let dir = delta.normalize();
    let yaw_left = (-dir.z).atan2(dir.x);
    let yaw = match side {
        Side::Left => yaw_left,
        Side::Right => wrap_angle(yaw_left + std::f32::consts::PI),
    };
    (from, to, yaw, side)
}

fn wander_pose_at(
    waypoints: &[Vec3],
    seed: u32,
    offset_ticks: u64,
    spec: Spec,
    ground: &Ground,
    tick: u64,
) -> WanderPose {
    let t = tick.saturating_add(offset_ticks).saturating_add(WANDER_EPOCH_TICKS);
    let epoch = t / WANDER_EPOCH_TICKS;
    let in_epoch = t % WANDER_EPOCH_TICKS;

    let (_, _, prev_yaw, _) = epoch_move(waypoints, seed, epoch - 1);
    let (w0, w1, target_yaw, side) = epoch_move(waypoints, seed, epoch);

    let delta_yaw = turn_between(prev_yaw, target_yaw);
    #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "turn <= 1.5 s")]
    let turn_ticks = if delta_yaw.abs() <= ALIGN_TOL {
        0
    } else {
        ((delta_yaw.abs() / spec.turn_rad_s) / TICK).round().max(1.0) as u64
    };
    let dist = (w1 - w0).with_y(0.0).length();
    #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "leg <= 3.75 s")]
    let walk_ticks = if dist < 0.02 { 0 } else { ((dist / spec.walk_speed) / TICK).round().max(1.0) as u64 };

    if in_epoch < turn_ticks {
        #[expect(clippy::cast_precision_loss, reason = "in_epoch < turn_ticks <= 90")]
        let frac = in_epoch as f32 / turn_ticks as f32;
        let yaw = wrap_angle(prev_yaw + delta_yaw * frac);
        let clip = if delta_yaw > 0.0 { "turn_left" } else { "turn_right" };
        #[expect(clippy::cast_precision_loss, reason = "small tick count")]
        let phase = ((in_epoch as f32 * TICK) / spec.durations.turn).rem_euclid(1.0);
        return WanderPose { at: w0, yaw, clip, phase };
    }

    if in_epoch < turn_ticks + walk_ticks {
        let walk_i = in_epoch - turn_ticks;
        #[expect(clippy::cast_precision_loss, reason = "walk_i < walk_ticks <= 225")]
        let frac = walk_i as f32 / walk_ticks as f32;
        let raw = w0.lerp(w1, frac);
        let y = ground.height(raw).unwrap_or(raw.y);
        #[expect(clippy::cast_precision_loss, reason = "small tick count")]
        let phase = ((walk_i as f32 * TICK) / spec.durations.walk).rem_euclid(1.0);
        return WanderPose { at: raw.with_y(y), yaw: target_yaw, clip: side.walk_clip(), phase };
    }

    #[expect(clippy::cast_precision_loss, reason = "phase wraps modulo 1")]
    let phase = ((t as f32 * TICK) / spec.durations.idle).rem_euclid(1.0);
    WanderPose { at: w1, yaw: target_yaw, clip: "idle", phase }
}

fn pick_wander_goal(crab: &Crab, tick: u64, ground: &Ground, water_level: f32) -> Option<Vec3> {
    for attempt in 0..10_u64 {
        let ang = hash01(crab.seed, tick.wrapping_mul(31) + attempt * 2) * std::f32::consts::TAU;
        let radius =
            WANDER_MIN + (WANDER_MAX - WANDER_MIN) * hash01(crab.seed, tick.wrapping_mul(31) + attempt * 2 + 1);
        let candidate = crab.burrow_at + Vec3::new(ang.cos() * radius, 0.0, ang.sin() * radius);
        if candidate.with_y(0.0).distance(crab.at.with_y(0.0)) < 0.14 {
            continue;
        }
        if can_step_to(ground, water_level, crab.burrow_at, crab.at, candidate)
            && let Some(y) = ground.height(candidate)
        {
            return Some(candidate.with_y(y));
        }
    }
    None
}

fn can_step_to(ground: &Ground, water_level: f32, burrow: Vec3, from: Vec3, to: Vec3) -> bool {
    let Some(y) = ground.height(to) else {
        return false;
    };
    if y <= water_level + 0.015 || (y - burrow.y).abs() > 0.22 {
        return false;
    }
    if to.with_y(0.0).distance(burrow.with_y(0.0)) < 0.12 {
        return false;
    }
    ground.blocked(from + Vec3::Y * 0.06, to.with_y(y) + Vec3::Y * 0.06).is_none()
}

fn sync_transform(world: &mut World, crab: &Crab, align_to_burrow: bool) {
    let yaw_rot = Quat::from_rotation_y(crab.yaw);
    let rotation = if align_to_burrow { crab.burrow_tilt * yaw_rot } else { yaw_rot };
    put(world, crab.entity, Transform3d { translation: crab.at, rotation, ..Transform3d::IDENTITY });
}

fn play_clip(
    world: &mut World,
    crab: &mut Crab,
    clip: &'static str,
    speed: f32,
    once: bool,
    fade: f32,
    phase: Option<f32>,
) {
    let mut play = Play::new(clip).speed(speed).fade(fade);
    if once {
        play = play.once();
    }
    if let Some(p) = phase {
        play = play.phase(p);
    }
    if crab.anim.easing_flip {
        play = play.fade_easing(Easing::Smooth);
    }
    put(world, crab.entity, Animation3d(play));
    crab.anim.clip = clip;
    crab.anim.speed = speed;
    crab.anim.once = once;
    crab.anim.phase = phase.unwrap_or(if speed < 0.0 && once { 1.0 } else { 0.0 });
}

fn advance_anim_clock(anim: &mut AnimState, durations: ClipDurations) {
    let dur = durations.of(anim.clip).max(TICK);
    let delta = (TICK * anim.speed) / dur;
    anim.phase = if anim.once { (anim.phase + delta).clamp(0.0, 1.0) } else { (anim.phase + delta).rem_euclid(1.0) };
}

fn sync_anim_phase_on_lod_swap(world: &mut World, crab: &mut Crab) {
    let mut play = Play::new(crab.anim.clip).speed(crab.anim.speed).fade(0.0).phase(crab.anim.phase);
    if crab.anim.once {
        play = play.once();
    }
    crab.anim.easing_flip = !crab.anim.easing_flip;
    if crab.anim.easing_flip {
        play = play.fade_easing(Easing::Smooth);
    }
    put(world, crab.entity, Animation3d(play));
}

/// Fits a burrow's origin and gentle tilt (`<= 6 deg`) to the local tidal mud plane so the 30 cm heap
/// hugs the silt without floating edges and the ground under the 5.5 cm mouth stays below `floor_m` (2 mm).
fn fit_burrow_to_mud(ground: &Ground, raw: Vec3, center_y: f32, floor_m: f32) -> (Vec3, Quat) {
    let r = 0.14_f32;
    let h_px = ground.height(raw + Vec3::new(r, 0.0, 0.0)).unwrap_or(center_y);
    let h_nx = ground.height(raw + Vec3::new(-r, 0.0, 0.0)).unwrap_or(center_y);
    let h_pz = ground.height(raw + Vec3::new(0.0, 0.0, r)).unwrap_or(center_y);
    let h_nz = ground.height(raw + Vec3::new(0.0, 0.0, -r)).unwrap_or(center_y);

    let dx = (h_px - h_nx) / (2.0 * r);
    let dz = (h_pz - h_nz) / (2.0 * r);
    let normal = Vec3::new(-dx, 1.0, -dz).normalize_or(Vec3::Y);
    let tilt = Quat::from_rotation_arc(Vec3::Y, normal);

    // Ensure no point within the 3 cm mouth rises above the burrow's floor plane (`floor_m - 0.5 mm`).
    let mut max_rise = 0.0_f32;
    for k in 0..8 {
        #[expect(clippy::cast_precision_loss, reason = "0..8")]
        let ang = k as f32 * std::f32::consts::FRAC_PI_4;
        let ox = ang.cos() * 0.03;
        let oz = ang.sin() * 0.03;
        if let Some(y) = ground.height(raw + Vec3::new(ox, 0.0, oz)) {
            let plane_y = center_y + dx * ox + dz * oz;
            max_rise = max_rise.max(y - plane_y);
        }
    }
    let lift = (max_rise - (floor_m - 0.0005)).max(0.0);
    (Vec3::new(raw.x, center_y + lift, raw.z), tilt)
}

fn parse_spec(pack: &CrabPack) -> Result<Spec, String> {
    let clip = |name: &str| pack.clips.get(name).ok_or_else(|| format!("crab.json missing clip `{name}`"));
    let idle = clip("idle")?;
    let turn = clip("turn_left")?;
    let walk = clip("walk_left")?;
    let run = clip("run_left")?;
    let dive = clip("dive_left")?;
    let emerge = clip("emerge_left")?;
    let claws_up = clip("claws_up")?;
    let threat = clip("threat")?;

    if !idle.loops || !walk.loops || !run.loops || !threat.loops {
        return Err("crab.json loop flags disagree with expected clips".into());
    }
    Ok(Spec {
        walk_speed: walk.metres_a_second_to_its_left.abs(),
        run_speed: run.metres_a_second_to_its_left.abs(),
        turn_rad_s: turn.degrees_a_second_to_its_left.abs().to_radians(),
        stop_short_m: pack.hole.stop_short_m,
        run_keys: run.last_key,
        dive_keys: dive.last_key,
        emerge_keys: emerge.last_key,
        watch_start: pack.hole.watch_keys[0],
        watch_end: pack.hole.watch_keys[1],
        claws_up_keys: claws_up.last_key,
        durations: ClipDurations {
            idle: idle.seconds,
            turn: turn.seconds,
            walk: walk.seconds,
            run: run.seconds,
            dive: dive.seconds,
            emerge: emerge.seconds,
            claws_up: claws_up.seconds,
            threat: threat.seconds,
        },
    })
}

fn hash_u32(seed: u32, key: u64) -> u32 {
    let mut x = u64::from(seed) ^ key.wrapping_mul(0x9E37_79B9_7F4A_7C15);
    x ^= x >> 30;
    x = x.wrapping_mul(0xBF58_476D_1CE4_E5B9);
    x ^= x >> 27;
    x = x.wrapping_mul(0x94D0_49BB_1331_11EB);
    x ^= x >> 31;
    #[expect(clippy::cast_possible_truncation, reason = "intentional low 32 bits of mix")]
    let out = x as u32;
    out
}

fn hash01(seed: u32, key: u64) -> f32 {
    #[expect(clippy::cast_precision_loss, reason = "small uniform bucket")]
    let frac = (hash_u32(seed, key) % 10_000) as f32 / 10_000.0;
    frac
}

#[cfg(test)]
mod tests {
    use std::collections::BTreeSet;
    use std::path::Path;

    use leptoskit_game::leptoskit_3d::AntiAliasing;
    use leptoskit_game::{Camera3d, GameRenderer3d};
    use rpg_core::HERO;

    use super::*;
    use crate::files::tests::library;
    use crate::play::{Finish, Game, app};
    use crate::rules::{Rules, Who};

    #[test]
    fn side_directions_and_yaw_match_gltf_axes() {
        let (yaw_l, side_l) = best_side_for_dir(0.0, Vec3::X);
        assert_eq!(side_l, Side::Left);
        assert!(yaw_l.abs() < 1e-5);
        assert!((side_l.direction(yaw_l) - Vec3::X).length() < 1e-5);

        let (yaw_r, side_r) = best_side_for_dir(0.0, Vec3::NEG_X);
        assert_eq!(side_r, Side::Right);
        assert!(yaw_r.abs() < 1e-5);
        assert!((side_r.direction(yaw_r) - Vec3::NEG_X).length() < 1e-5);

        let (yaw_z, side_z) = best_side_for_dir(0.0, Vec3::Z);
        assert!(turn_between(0.0, yaw_z).abs() <= std::f32::consts::FRAC_PI_2 + 1e-4);
        assert!((side_z.direction(yaw_z) - Vec3::Z).length() < 1e-4);

        let face_x = yaw_facing(Vec3::ZERO, Vec3::X);
        let fwd = Quat::from_rotation_y(face_x) * Vec3::Z;
        assert!((fwd - Vec3::X).length() < 1e-5);
    }

    #[test]
    fn crab_wander_matches_between_from_start_and_snapshot() {
        let ground = crate::play::tests::yard(None);
        let burrow = Vec3::ZERO;
        let seed = COLONIES[0].4;
        let offset_ticks = u64::from(seed) % WANDER_EPOCH_TICKS;
        let spec = Spec {
            walk_speed: 0.12,
            run_speed: 0.72,
            turn_rad_s: 120.0_f32.to_radians(),
            stop_short_m: 0.075,
            run_keys: 10,
            dive_keys: 24,
            emerge_keys: 112,
            watch_start: 22,
            watch_end: 66,
            claws_up_keys: 18,
            durations: ClipDurations {
                idle: 2.0,
                turn: 0.8,
                walk: 0.6,
                run: 0.1667,
                dive: 0.4,
                emerge: 1.8667,
                claws_up: 0.3,
                threat: 1.0,
            },
        };
        let waypoints = build_crab_waypoints(burrow, 25.0, seed, &ground, -0.82, spec.stop_short_m);
        assert!(waypoints.len() >= 2, "flat mud should yield multiple wander waypoints");

        // Verify yaw and position continuity across an epoch boundary, and exact equality
        // between a tick reached from 0 and a snapshot starting at tick `target - 180`.
        let target: u64 = 1_800;
        let snap_tick = target - 180;
        let mut from_start = None;
        let mut prev_pose: Option<WanderPose> = None;
        for tick in 0..=target {
            let pose = wander_pose_at(&waypoints, seed, offset_ticks, spec, &ground, tick);
            if let Some(prev) = prev_pose {
                assert!(
                    (pose.at - prev.at).length() <= spec.walk_speed * TICK * 1.15 + 1e-4,
                    "crab jumped at tick {tick}: {:.4} m",
                    (pose.at - prev.at).length()
                );
                assert!(
                    turn_between(prev.yaw, pose.yaw).abs() <= spec.turn_rad_s * TICK * 1.15 + 1e-4,
                    "crab yaw jumped at tick {tick}: {:.4} rad",
                    turn_between(prev.yaw, pose.yaw).abs()
                );
            }
            prev_pose = Some(pose);
            if tick == target {
                from_start = Some(pose);
            }
        }
        let mut from_snap = None;
        for tick in snap_tick..=target {
            let pose = wander_pose_at(&waypoints, seed, offset_ticks, spec, &ground, tick);
            if tick == target {
                from_snap = Some(pose);
            }
        }
        let a = from_start.expect("from_start");
        let b = from_snap.expect("from_snap");
        assert_eq!(a.at, b.at);
        assert_eq!(a.yaw, b.yaw);
        assert_eq!(a.clip, b.clip);
        assert_eq!(a.phase, b.phase);
    }

    #[test]
    #[ignore = "needs sealed terms-13 and crab-01"]
    fn crabs_verify_sites_lods_and_full_lifecycle() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let rules = Rules::new(lib.content.clone(), scenario.clone(), Who::Hands);
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut game_app = app(rules, &place, &art, false, finish).expect("game");

        let water_level = place.water_level().unwrap_or(-0.82);
        let ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");

        // 1. Verify 6..=10 colonies, all above water, level on their fitted plane, and well spaced.
        let burrows = {
            let g = game_app.world().get::<Game>().expect("g");
            let c = g.crabs.as_ref().expect("crabs");
            assert_eq!(c.count(), 8);
            c.burrow_positions()
        };
        for (i, &(pos, tilt)) in burrows.iter().enumerate() {
            assert!(pos.y > water_level + 0.005, "burrow {i} under water: y={}", pos.y);
            let tilt_deg = tilt.angle_between(Quat::IDENTITY).to_degrees();
            assert!(tilt_deg < 7.0, "burrow {i} tilt too steep: {tilt_deg:.2} deg at {pos:?}");
            // Check residual deviation across the 3 cm mouth relative to fitted burrow plane.
            let up = tilt * Vec3::Y;
            let mut max_mouth_pen = 0.0_f32;
            let mut max_rim_err = 0.0_f32;
            for r in [0.03_f32, 0.14] {
                for k in 0..8 {
                    let a = k as f32 * std::f32::consts::FRAC_PI_4;
                    let ox = a.cos() * r;
                    let oz = a.sin() * r;
                    let y = ground.height(pos + Vec3::new(ox, 0.0, oz)).expect("mud under burrow");
                    let plane_y = pos.y - (up.x * ox + up.z * oz) / up.y;
                    let err = y - plane_y;
                    if r < 0.05 {
                        max_mouth_pen = max_mouth_pen.max(err);
                    } else {
                        max_rim_err = max_rim_err.max(err.abs());
                    }
                }
            }
            println!(
                "burrow {i}: at=({:.2},{:.3},{:.2}) tilt={tilt_deg:.2}deg mouth_pen={:.2}mm rim_err={:.2}mm",
                pos.x,
                pos.y,
                pos.z,
                max_mouth_pen * 1000.0,
                max_rim_err * 1000.0
            );
            assert!(max_mouth_pen <= 0.0018, "burrow {i} mud pokes through mouth: {:.2} mm", max_mouth_pen * 1000.0);
            assert!(max_rim_err <= 0.012, "burrow {i} rim gap too large: {:.2} mm", max_rim_err * 1000.0);
            for (j, &(other, _)) in burrows.iter().enumerate() {
                if i != j {
                    assert!(pos.with_y(0.0).distance(other.with_y(0.0)) >= 1.2, "burrows {i} and {j} too close");
                }
            }
        }

        // 2. Verify all 4 near burrows (and all 4 far burrows) share identical embedded KTX2 textures
        //    (so `leptoskit_3d`'s `ImageKey::File(xxh3_128)` cache decodes and uploads them once).
        {
            let folder = art.join(FOLDER);
            let extract_image_slices = |file: &str| -> Vec<Vec<u8>> {
                let bytes = std::fs::read(folder.join(file)).expect("read burrow glb");
                let jlen = u32::from_le_bytes([bytes[12], bytes[13], bytes[14], bytes[15]]) as usize;
                let doc: serde_json::Value = serde_json::from_slice(&bytes[20..20 + jlen]).expect("glb json");
                let bin_off = (20 + jlen).next_multiple_of(4) + 8;
                let bvs = doc["bufferViews"].as_array().expect("bufferViews");
                doc["images"]
                    .as_array()
                    .expect("images")
                    .iter()
                    .map(|img| {
                        let bv = &bvs[usize::try_from(img["bufferView"].as_u64().expect("bv")).expect("idx")];
                        let off = usize::try_from(bv["byteOffset"].as_u64().unwrap_or(0)).expect("off");
                        let len = usize::try_from(bv["byteLength"].as_u64().expect("len")).expect("len");
                        bytes[bin_off + off..bin_off + off + len].to_vec()
                    })
                    .collect()
            };
            let base_near = extract_image_slices("crab_burrow_a.bc7.glb");
            let base_far = extract_image_slices("crab_burrow_a_far.bc7.glb");
            assert_eq!(base_near.len(), 3);
            assert_eq!(base_far.len(), 3);
            for name in &BURROW_NAMES[1..] {
                assert_eq!(extract_image_slices(&format!("{name}.bc7.glb")), base_near, "{name} near textures differ");
                assert_eq!(
                    extract_image_slices(&format!("{name}_far.bc7.glb")),
                    base_far,
                    "{name}_far textures differ"
                );
            }
        }

        // 3. Verify LOD switch at 4 m (`size = 0.22`, `max_level = 1`).
        let fov = 40.2_f32.to_radians();
        {
            let g = game_app.world().get::<Game>().expect("g");
            let c = g.crabs.as_ref().expect("crabs");
            assert_eq!(c.crab_detail.choose(2.0, fov, 0), 0);
            assert_eq!(c.crab_detail.choose(3.6, fov, 0), 0);
            assert_eq!(c.crab_detail.choose(4.5, fov, 0), 1);
            assert_eq!(c.crab_detail.choose(30.0, fov, 0), 1);
        }

        // 3. Drive crab 2 through the full lifecycle directly:
        //    wander -> walk near (1.2 m) => claws_up -> threat -> back away => claws_up backwards -> idle
        //    -> close approach (0.6 m) => run_* (0.72 m/s, stops 7.5 cm short on key 0) -> dive_* -> hidden
        //    -> boy > 3 m away => emerge_<opposite> (with watch loop 22..66) -> idle.
        let hole = burrows[2].0;
        let mut seen = BTreeSet::new();
        let mut saw_threat = false;
        let mut saw_claws_down = false;
        let mut saw_run = false;
        let mut saw_dive = false;
        let mut saw_hidden = false;
        let mut saw_watch_loop = false;
        let mut saw_emerge = false;
        let mut dive_stop_dist = f32::NAN;

        // Place boy far away first and let crab 2 idle/wander.
        {
            let mut world = std::mem::take(game_app.world_mut());
            let mut game = world.remove_resource::<Game>().expect("g");
            let crabs = game.crabs.as_mut().expect("crabs");
            for (i, crab) in crabs.crabs.iter().enumerate() {
                assert!(crab.waypoints.len() >= 2, "colony {i} should have >= 2 wander waypoints");
            }
            let far = hole + Vec3::new(0.0, 0.0, 12.0);
            let mut tick = 0_u64;
            for _ in 0..240 {
                crabs.follow(&mut world, tick, far, &ground, hole + Vec3::new(0.0, 1.0, 2.0), fov);
                tick += 1;
                let snap = crabs.crab_snapshot(2).expect("c2");
                assert_eq!(snap.lod, 0);
                assert_eq!(snap.burrow_lod, 0);
                seen.insert(snap.clip);
            }
            // Test LOD switch to far at 6 m.
            crabs.follow(&mut world, tick, far, &ground, hole + Vec3::new(0.0, 1.0, 6.0), fov);
            tick += 1;
            let far_snap = crabs.crab_snapshot(2).expect("c2");
            assert_eq!(far_snap.lod, 1, "crab should switch to far LOD beyond 4 m");
            assert_eq!(far_snap.burrow_lod, 1, "burrow should switch to far LOD beyond 4 m");

            // Walk the boy slowly at ~1.2 m (within 1.5 m, outside 0.8 m) so crab raises claws -> threat.
            let eye = hole + Vec3::new(0.0, 1.0, 2.0);
            let mut boy = crabs.crabs[2].at + Vec3::new(-1.20, 0.0, 0.0);
            crabs.prev_hero = Some(boy);
            for step in 1..=120 {
                // Walk smoothly at ~0.9 m/s along an arc 1.20 m from the crab.
                let ang = (step as f32) * 0.0125;
                boy = crabs.crabs[2].at + Vec3::new(-1.20 * ang.cos(), 0.0, 1.20 * ang.sin());
                crabs.follow(&mut world, tick, boy, &ground, eye, fov);
                tick += 1;
                let c = &crabs.crabs[2];
                seen.insert(c.anim.clip);
                if matches!(c.state, State::Threat { .. }) {
                    saw_threat = true;
                }
            }
            assert!(saw_threat, "crab should reach threat when boy walks at 1.2 m; seen={seen:?}");

            // Back boy away > 2.2 m so crab plays `claws_up` backwards and returns to `idle`.
            let away = hole + Vec3::new(-4.0, 0.0, 0.0);
            for _ in 0..90 {
                crabs.follow(&mut world, tick, away, &ground, eye, fov);
                tick += 1;
                let c = &crabs.crabs[2];
                if matches!(c.state, State::ClawsDown { .. }) {
                    assert!(c.anim.speed < 0.0, "claws down must play backwards");
                    saw_claws_down = true;
                }
            }
            assert!(saw_claws_down, "crab should lower claws with reversed claws_up");

            // Move crab 0.45 m from hole so we test run -> stop 7.5 cm short -> cut on key 0 -> dive.
            crabs.crabs[2].at = hole + Vec3::new(0.45, 0.0, 0.0);
            crabs.crabs[2].at.y = ground.height(crabs.crabs[2].at).unwrap_or(hole.y);
            crabs.crabs[2].state = State::Idle { left: 2.0 };
            let close = crabs.crabs[2].at + Vec3::new(-0.55, 0.0, 0.0);
            for _ in 0..140 {
                crabs.follow(&mut world, tick, close, &ground, eye, fov);
                tick += 1;
                let c = &crabs.crabs[2];
                seen.insert(c.anim.clip);
                if matches!(c.state, State::RunToHole { .. }) {
                    saw_run = true;
                }
                if matches!(c.state, State::Dive { .. }) {
                    if !saw_dive {
                        dive_stop_dist = c.at.with_y(0.0).distance(hole.with_y(0.0));
                    }
                    saw_dive = true;
                }
                if matches!(c.state, State::Hidden { .. }) && !c.visible {
                    saw_hidden = true;
                    break;
                }
            }
            assert!(saw_run && saw_dive && saw_hidden, "expected run->dive->hidden; seen={seen:?}");
            assert!(
                (dive_stop_dist - 0.075).abs() < 0.005,
                "dive must stop 7.5 cm short of hole, got {:.1} mm",
                dive_stop_dist * 1000.0
            );

            // Keep boy > 3 m away so crab emerges with watch loop 22..66 and returns to idle.
            let mut prev_emerge_key = 0_u32;
            for _ in 0..600 {
                crabs.follow(&mut world, tick, away, &ground, eye, fov);
                tick += 1;
                let c = &crabs.crabs[2];
                seen.insert(c.anim.clip);
                if let State::Emerge { key, .. } = c.state {
                    saw_emerge = true;
                    if key < prev_emerge_key && key == crabs.spec.watch_start {
                        saw_watch_loop = true;
                    }
                    prev_emerge_key = key;
                } else if saw_emerge && matches!(c.state, State::Idle { .. }) {
                    break;
                }
            }
            assert!(saw_emerge && saw_watch_loop, "expected emerge with 22..66 watch loop; seen={seen:?}");
            assert!(matches!(crabs.crabs[2].state, State::Idle { .. }), "crab should return to idle after emerge");

            // Also verify running within 2.0 m spooks a crab, and approaching while peeking triggers Retract.
            crabs.crabs[3].at = burrows[3].0 + Vec3::new(-0.35, 0.0, 0.0);
            crabs.crabs[3].at.y = ground.height(crabs.crabs[3].at).unwrap_or(burrows[3].0.y);
            crabs.crabs[3].state = State::Idle { left: 5.0 };
            let mut sprinter = crabs.crabs[3].at + Vec3::new(-1.85, 0.0, 0.0);
            crabs.prev_hero = Some(sprinter);
            let mut saw_run_flee = false;
            for _ in 0..80 {
                sprinter.x += 2.5 * TICK;
                crabs.follow(&mut world, tick, sprinter, &ground, eye, fov);
                tick += 1;
                if matches!(
                    crabs.crabs[3].state,
                    State::TurnToFlee { .. } | State::RunToHole { .. } | State::Dive { .. }
                ) {
                    saw_run_flee = true;
                    break;
                }
            }
            assert!(saw_run_flee, "running within 2.0 m should make a crab flee");

            // Spooking a peeking crab during `emerge_` watch window triggers `Retract` -> `Hidden`.
            crabs.crabs[3].state = State::Emerge { side: Side::Left, key: 35, watch_loops_left: 1 };
            crabs.crabs[3].visible = true;
            let mut saw_retract = false;
            let mut retracted_hidden = false;
            let near_hole = burrows[3].0 + Vec3::new(-0.9, 0.0, 0.0);
            crabs.prev_hero = Some(near_hole);
            for _ in 0..50 {
                crabs.follow(&mut world, tick, near_hole, &ground, eye, fov);
                tick += 1;
                if matches!(crabs.crabs[3].state, State::Retract { .. }) {
                    saw_retract = true;
                }
                if saw_retract && matches!(crabs.crabs[3].state, State::Hidden { .. }) && !crabs.crabs[3].visible {
                    retracted_hidden = true;
                    break;
                }
            }
            assert!(saw_retract && retracted_hidden, "spooking a peeking crab should retract it back into the hole");

            world.insert(game);
            *game_app.world_mut() = world;
        }

        // Check determinism cleanly using two fresh `Crabs` instances on the same `ground`.
        let run_once = || {
            let mut w = World::new();
            let r = Rules::new(lib.content.clone(), scenario.clone(), Who::Hands);
            let mut c = Crabs::new(&mut w, &art, &r, &ground, Some(water_level)).expect("crabs");
            let eye = burrows[2].0 + Vec3::new(0.0, 1.0, 2.0);
            let mut hero = burrows[2].0 + Vec3::new(-4.0, 0.0, 0.0);
            for step in 0..240_u64 {
                hero.x += if step < 120 { 0.8 * TICK } else { -0.8 * TICK };
                c.follow(&mut w, step, hero, &ground, eye, fov);
            }
            (0..c.count()).map(|i| c.crab_snapshot(i).expect("snap")).collect::<Vec<_>>()
        };
        assert_eq!(run_once(), run_once(), "crabs must be deterministic");
        println!("verified clips exercised: {seen:?}, dive stop = {:.1} mm", dive_stop_dist * 1000.0);
    }

    #[test]
    #[ignore = "needs sealed terms-13, crab-01, GPU, and RPG_OUT"]
    fn crabs_stills_close_and_mudflat() {
        let out = std::env::var_os("RPG_OUT").expect("RPG_OUT is a folder");
        let out = Path::new(&out);
        std::fs::create_dir_all(out).expect("mkdir");
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();

        let (w, h) = (1920_u32, 1080_u32);
        let mut renderer = GameRenderer3d::new().expect("GPU");
        let shoot = |renderer: &mut GameRenderer3d,
                     world: &mut World,
                     eye_entity: Entity,
                     from: Vec3,
                     at: Vec3,
                     fov_deg: f32,
                     file: &str| {
            put(world, eye_entity, Transform3d::from_translation(from).looking_at(at, Vec3::Y));
            if let Some(cam) = world.get_component::<Camera3d>(eye_entity) {
                put(world, eye_entity, Camera3d { fov_y: fov_deg.to_radians(), ..*cam });
            }
            if let Some(game) = world.get_mut::<Game>() {
                game.camera.is_free = true;
                game.camera.look_from(from, at);
            }
            let mut rgba = Vec::new();
            for _ in 0..12 {
                rgba = renderer.render_frame(world, None, w, h).expect("render");
            }
            image::RgbaImage::from_raw(w, h, rgba).expect("rgba").save(out.join(file)).expect("save");
            println!("wrote {}", out.join(file).display());
        };

        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let rules = Rules::new(lib.content, scenario, Who::Hands);
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut game_app = app(rules, &place, &art, false, finish).expect("app");
        for _ in 0..30 {
            game_app.step_fixed();
        }
        let ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");
        // Shot 1: Close-up of a ghost crab in threat pose right beside its burrow on the tidal mud.
        let (eye_e, hole, crab_pos) = {
            let mut world = std::mem::take(game_app.world_mut());
            let mut game = world.remove_resource::<Game>().expect("g");
            let crabs = game.crabs.as_mut().expect("crabs");
            let hole = crabs.crabs[2].burrow_at;
            crabs.crabs[2].at = hole + Vec3::new(-0.18, 0.0, 0.06);
            crabs.crabs[2].at.y = ground.height(crabs.crabs[2].at).unwrap_or(hole.y);
            crabs.crabs[2].yaw = yaw_facing(crabs.crabs[2].at, hole + Vec3::new(-0.6, 0.0, 0.5));
            crabs.crabs[2].state = State::Threat { calm_s: 0.0 };
            play_clip(&mut world, &mut crabs.crabs[2], "threat", 1.0, false, 0.0, Some(0.28));
            sync_transform(&mut world, &crabs.crabs[2], false);
            let cp = crabs.crabs[2].at;
            let eye_e = game.eye_entity();
            // Move boy out of the close-up shot.
            if let Some(hero) = game.rules.scenario.state.cast.get_mut(HERO) {
                hero.at = rpg_core::Vec3::new(39.88, 92.20, 0.0);
            }
            world.insert(game);
            *game_app.world_mut() = world;
            (eye_e, hole, cp)
        };
        let mid = hole.lerp(crab_pos, 0.5) + Vec3::Y * 0.025;
        shoot(
            &mut renderer,
            game_app.world_mut(),
            eye_e,
            mid + Vec3::new(-0.42, 0.20, 0.36),
            mid,
            35.0,
            "engine_crab_close.png",
        );

        // Shot 2: Close-up of a crab peeking over its burrow rim (`emerge_left` at key 40, watch loop).
        let peek_hole = {
            let mut world = std::mem::take(game_app.world_mut());
            let mut game = world.remove_resource::<Game>().expect("g");
            let crabs = game.crabs.as_mut().expect("crabs");
            let h = crabs.crabs[3].burrow_at;
            let approach = Vec3::new(-1.0, 0.0, 0.0);
            let stop_local = crabs.crabs[3].burrow_tilt * (approach * crabs.spec.stop_short_m);
            let stop_xz = h + approach * crabs.spec.stop_short_m;
            crabs.crabs[3].at = stop_xz.with_y(h.y + stop_local.y);
            // Hole is on crab's right (`-X`), so `emerge_left` rises from the mouth onto `stop_xz`.
            crabs.crabs[3].yaw = (-Vec3::NEG_X.z).atan2(Vec3::NEG_X.x);
            crabs.crabs[3].visible = true;
            show(&mut world, crabs.crabs[3].entity, true);
            play_clip(&mut world, &mut crabs.crabs[3], "emerge_left", 0.0, true, 0.0, Some(40.0 / 112.0));
            sync_transform(&mut world, &crabs.crabs[3], true);
            world.insert(game);
            *game_app.world_mut() = world;
            h
        };
        shoot(
            &mut renderer,
            game_app.world_mut(),
            eye_e,
            peek_hole + Vec3::new(-0.32, 0.14, 0.26),
            peek_hole + Vec3::Y * 0.015,
            34.0,
            "engine_crab_emerge.png",
        );

        // Shot 3: Game-height view looking down the Landing tidal mudflat across several burrows & crabs.
        let view_target = {
            let g = game_app.world().get::<Game>().expect("g");
            g.crabs.as_ref().expect("crabs").crabs[2].burrow_at
        };
        shoot(
            &mut renderer,
            game_app.world_mut(),
            eye_e,
            view_target + Vec3::new(-1.35, 0.95, 2.15),
            view_target + Vec3::new(-0.15, 0.0, -0.65),
            40.2,
            "engine_crab_mudflat.png",
        );
    }
}
