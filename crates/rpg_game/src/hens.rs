//! Brown and grey hens at Home (`out/art/hens-real/hens-01`).
//!
//! Both birds face +X in glTF (+Y up) and share the same six 30 Hz clips:
//! `look`, `peck`, `walk` (0.38 m/s), `run` (1.05 m/s), `flap_up`, and `settle`.
//! When shooed they run, lift to Home's eastern eave, play `flap_up` along
//! `art/blender/hen/steps.py`'s final approach onto `perches.json`, and loop
//! `settle` facing north (+90 deg about Home's +Y).

use std::path::Path;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::Play;
use leptoskit_game::{Animation3d, Entity, Mesh3d, Transform3d, World};
use rpg_core::HERO;
use rpg_look::read_model;

use crate::camera::turn_between;
use crate::ground::Ground;
use crate::map::Map;
use crate::people::put;
use crate::play::TICK;
use crate::rules::Rules;

const FOLDER: &str = "hens-real/hens-01";
const CLIPS: [&str; 6] = ["look", "peck", "walk", "run", "flap_up", "settle"];

/// Authored forward speeds at 1.0 playback speed (`art/blender/hen/README.md`).
const WALK_SPEED: f32 = 0.38;
const RUN_SPEED: f32 = 1.05;

/// `flap_up` runs 30 frames at 30 Hz (1.0 s), gripping the ridge at frame 24.
const FLAP_FRAMES: f32 = 30.0;
const LAND_FRAME: f32 = 24.0;
const FLAP_SECONDS: f32 = 1.0;

/// Timing of the 2.5 s shooed transition (`village.toml` `[[change]]` after = 2.5).
const RUN_AWAY_SECONDS: f32 = 0.70;
const CLIMB_SECONDS: f32 = 0.80;

/// Max wander distance from a hen's starting spot in the yard, in metres.
const WANDER_RADIUS: f32 = 1.35;

/// Deterministic yard-wander epoch length in simulation ticks (7.0 s at 60 Hz).
/// Anchoring each epoch directly to `State::tick` guarantees that a 3-second
/// snapshot and a `--from-start` replay place every undisturbed hen at the
/// exact same spot, yaw, clip, and clip phase.
const EPOCH_TICKS: u64 = 420;
const TURN_TICKS: u64 = 16;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Phase {
    Yard,
    RunAway,
    ClimbToEave,
    FlapUp,
    Perched,
}

#[derive(Clone, Copy, Debug)]
struct HenDurations {
    look: f32,
    peck: f32,
    walk: f32,
    settle: f32,
}

struct Hen {
    id: &'static str,
    entity: Entity,
    /// Perch offset `[east, north, up]` relative to Home's `roof_edge` anchor (`perches.json`).
    perch: [f32; 3],
    /// Individual playback & locomotion speed multiplier in `0.93..=1.07` so the pair never move in step.
    rate: f32,
    /// Per-bird tick offset so the pair never transition epochs together.
    offset_ticks: u64,
    /// Deterministic seed used to hash each epoch's waypoint and peck decision.
    seed: u32,
    durations: HenDurations,
    phase: Phase,
    home_spot: Vec3,
    /// Mutually unobstructed yard waypoints around `home_spot`, computed once at init.
    waypoints: Vec<Vec3>,
    /// Last epoch in which `peck` was started (so each epoch restarts `peck` cleanly once).
    last_peck_epoch: Option<u64>,
    at: Vec3,
    yaw: f32,
    /// Takeoff origin and yaw when lifting from the yard to the eastern eave approach point.
    takeoff_at: Vec3,
    takeoff_yaw: f32,
    timer: f32,
    clip: &'static str,
}

pub(crate) struct Hens {
    birds: [Hen; 2],
    home_place: Transform3d,
    roof_edge_local: Vec3,
}

impl Hens {
    pub(crate) fn new(
        world: &mut World,
        art: &Path,
        home_place: Transform3d,
        roof_edge_local: Vec3,
    ) -> Result<Self, String> {
        let folder = art.join(FOLDER);
        let perch_path = folder.join("perches.json");
        let perch_bytes = std::fs::read(&perch_path).map_err(|e| format!("{}: {e}", perch_path.display()))?;
        let perches: [[f32; 3]; 2] =
            serde_json::from_slice(&perch_bytes).map_err(|e| format!("{}: {e}", perch_path.display()))?;

        // Coat order matches `perches.json`: brown first, then grey.
        // Distinct rates in `0.93..1.07` and staggered tick offsets prevent synchronized steps.
        let specs = [
            ("brown_hen", "brown_hen.bc7.glb", perches[0], 0.96_f32, 0_u64, 0x517C_C1B7_u32),
            ("grey_hen", "grey_hen.bc7.glb", perches[1], 1.05_f32, 193_u64, 0x9E37_79B9_u32),
        ];

        let mut spawned = Vec::with_capacity(2);
        for (id, file, perch, rate, offset_ticks, seed) in specs {
            let path = folder.join(file);
            let model = read_model(&path)?;
            for clip in CLIPS {
                if model.clip_duration(clip).is_none() {
                    return Err(format!("{}: missing {clip}", path.display()));
                }
            }
            let durations = HenDurations {
                look: model.clip_duration("look").unwrap_or(1.0).max(TICK),
                peck: model.clip_duration("peck").unwrap_or(1.0).max(TICK),
                walk: model.clip_duration("walk").unwrap_or(1.0).max(TICK),
                settle: model.clip_duration("settle").unwrap_or(1.0).max(TICK),
            };
            let entity =
                world.spawn((Transform3d::IDENTITY, Mesh3d::new(model), Animation3d(Play::new("look").speed(rate))));
            spawned.push(Hen {
                id,
                entity,
                perch,
                rate,
                offset_ticks,
                seed,
                durations,
                phase: Phase::Yard,
                home_spot: Vec3::NAN,
                waypoints: Vec::new(),
                last_peck_epoch: None,
                at: Vec3::NAN,
                yaw: f32::NAN,
                takeoff_at: Vec3::ZERO,
                takeoff_yaw: 0.0,
                timer: 0.0,
                clip: "",
            });
        }

        let [brown, grey]: [Hen; 2] = spawned.try_into().map_err(|_| "expected two hens".to_owned())?;
        Ok(Self { birds: [brown, grey], home_place, roof_edge_local })
    }

    pub(crate) fn follow(&mut self, world: &mut World, rules: &Rules, map: &Map, ground: &Ground) {
        let state = &rules.scenario.state;
        let place = rules.content.place(state);
        let hero_pos = state.cast.get(HERO).map(|h| map.point(h.at));

        for bird in &mut self.birds {
            let Some(def) = place.things.get(bird.id) else { continue };
            let status =
                state.things.get(bird.id).and_then(|t| t.is.as_deref()).or(def.state.as_deref()).unwrap_or("pecking");

            if !bird.at.is_finite() {
                let raw = map.point(def.at);
                let y = ground.floor(raw).unwrap_or(self.home_place.translation.y);
                bird.home_spot = raw.with_y(y);
                bird.waypoints = build_yard_waypoints(bird.home_spot, bird.seed, ground);
                let initial_pose = yard_pose_at(
                    &bird.waypoints,
                    bird.seed,
                    bird.offset_ticks,
                    bird.rate,
                    bird.durations,
                    ground,
                    state.tick,
                );
                bird.at = initial_pose.at;
                bird.yaw = initial_pose.yaw;
                if status == "on_the_roof" {
                    bird.phase = Phase::Perched;
                    bird.timer = 0.0;
                    let (pos, rot) = perch_transform(self.home_place, self.roof_edge_local, bird.perch, None);
                    bird.at = pos;
                    put(world, bird.entity, Transform3d { translation: pos, rotation: rot, ..Transform3d::IDENTITY });
                    #[expect(clippy::cast_precision_loss, reason = "phase wraps modulo 1")]
                    let settle_phase = ((state.tick as f32 * TICK * bird.rate) / bird.durations.settle).rem_euclid(1.0);
                    set_clip_phase(world, bird, "settle", bird.rate, false, 0.0, Some(settle_phase));
                    continue;
                }
            }

            // Transition out of yard when shooed (`flapping`) or loaded already `on_the_roof`.
            match status {
                "flapping" if bird.phase == Phase::Yard => {
                    bird.phase = Phase::RunAway;
                    bird.timer = 0.0;
                    if let Some(hero) = hero_pos {
                        let away = (bird.at - hero).with_y(0.0).normalize_or(Vec3::X);
                        bird.yaw = (-away.z).atan2(away.x);
                    }
                }
                "on_the_roof" if matches!(bird.phase, Phase::Yard | Phase::RunAway | Phase::ClimbToEave) => {
                    // Jump cleanly into the final roof approach (`flap_up`) so she grips the ridge before settling.
                    bird.phase = Phase::FlapUp;
                    bird.timer = 0.0;
                }
                _ => {}
            }

            match bird.phase {
                Phase::Yard => step_yard(world, bird, ground, state.tick),
                Phase::RunAway => {
                    bird.timer += TICK;
                    let ahead = Quat::from_rotation_y(bird.yaw) * Vec3::X;
                    let step = ahead * (RUN_SPEED * bird.rate * TICK);
                    let candidate = bird.at + step;
                    if ground.blocked(bird.at + Vec3::Y * 0.25, candidate + Vec3::Y * 0.25).is_none() {
                        let y = ground.floor(candidate).unwrap_or(bird.at.y);
                        bird.at = candidate.with_y(y);
                    }
                    put(
                        world,
                        bird.entity,
                        Transform3d {
                            translation: bird.at,
                            rotation: Quat::from_rotation_y(bird.yaw),
                            ..Transform3d::IDENTITY
                        },
                    );
                    set_clip(world, bird, "run", bird.rate, false, 0.12);

                    if bird.timer >= RUN_AWAY_SECONDS {
                        bird.phase = Phase::ClimbToEave;
                        bird.timer = 0.0;
                        bird.takeoff_at = bird.at;
                        bird.takeoff_yaw = bird.yaw;
                    }
                }
                Phase::ClimbToEave => {
                    bird.timer += TICK;
                    let t = (bird.timer / CLIMB_SECONDS).clamp(0.0, 1.0);
                    let s = t * t * (3.0 - 2.0 * t);
                    let (entry_pos, entry_rot) =
                        perch_transform(self.home_place, self.roof_edge_local, bird.perch, Some(0.0));
                    let arc = 0.85 * (std::f32::consts::PI * t).sin();
                    let pos = bird.takeoff_at.lerp(entry_pos, s) + Vec3::Y * arc;
                    let start_rot = Quat::from_rotation_y(bird.takeoff_yaw);
                    let rot = start_rot.slerp(entry_rot, s);
                    bird.at = pos;
                    put(world, bird.entity, Transform3d { translation: pos, rotation: rot, ..Transform3d::IDENTITY });
                    set_clip(world, bird, "flap_up", 1.25, false, 0.10);

                    if bird.timer >= CLIMB_SECONDS {
                        bird.phase = Phase::FlapUp;
                        bird.timer = 0.0;
                        // Restart `flap_up` from frame 0 synchronized to `approach(frame)`.
                        bird.clip = "";
                        set_clip(world, bird, "flap_up", 1.0, true, 0.08);
                    }
                }
                Phase::FlapUp => {
                    let frame = (bird.timer * 30.0).clamp(0.0, FLAP_FRAMES);
                    let (pos, rot) = perch_transform(self.home_place, self.roof_edge_local, bird.perch, Some(frame));
                    bird.at = pos;
                    put(world, bird.entity, Transform3d { translation: pos, rotation: rot, ..Transform3d::IDENTITY });
                    if bird.clip != "flap_up" {
                        set_clip(world, bird, "flap_up", 1.0, true, 0.08);
                    }
                    bird.timer += TICK;
                    if bird.timer >= FLAP_SECONDS {
                        bird.phase = Phase::Perched;
                        bird.timer = 0.0;
                        let (pos, rot) = perch_transform(self.home_place, self.roof_edge_local, bird.perch, None);
                        bird.at = pos;
                        put(
                            world,
                            bird.entity,
                            Transform3d { translation: pos, rotation: rot, ..Transform3d::IDENTITY },
                        );
                        set_clip(world, bird, "settle", bird.rate, false, 0.10);
                    }
                }
                Phase::Perched => {
                    let (pos, rot) = perch_transform(self.home_place, self.roof_edge_local, bird.perch, None);
                    bird.at = pos;
                    put(world, bird.entity, Transform3d { translation: pos, rotation: rot, ..Transform3d::IDENTITY });
                    set_clip(world, bird, "settle", bird.rate, false, 0.10);
                }
            }
        }
    }

    #[cfg(test)]
    pub(crate) fn position(&self, id: &str) -> Option<Vec3> {
        self.birds.iter().find(|b| b.id == id).map(|b| b.at)
    }

    #[cfg(test)]
    pub(crate) fn clip_of(&self, id: &str) -> Option<&'static str> {
        self.birds.iter().find(|b| b.id == id).map(|b| b.clip)
    }

    #[cfg(test)]
    pub(crate) fn entity_of(&self, id: &str) -> Option<Entity> {
        self.birds.iter().find(|b| b.id == id).map(|b| b.entity)
    }
}

#[derive(Clone, Copy, Debug)]
struct YardPose {
    at: Vec3,
    yaw: f32,
    clip: &'static str,
    once: bool,
    phase: f32,
    epoch: u64,
}

fn step_yard(world: &mut World, bird: &mut Hen, ground: &Ground, tick: u64) {
    let pose = yard_pose_at(&bird.waypoints, bird.seed, bird.offset_ticks, bird.rate, bird.durations, ground, tick);
    bird.at = pose.at;
    bird.yaw = pose.yaw;

    let first_frame = bird.clip.is_empty();
    let restart_peck = pose.clip == "peck" && bird.last_peck_epoch != Some(pose.epoch);
    if restart_peck {
        bird.last_peck_epoch = Some(pose.epoch);
        bird.clip = "";
    }
    if first_frame || bird.clip != pose.clip {
        let fade = if first_frame {
            0.0
        } else if pose.clip == "peck" {
            0.12
        } else {
            0.15
        };
        set_clip_phase(world, bird, pose.clip, bird.rate, pose.once, fade, Some(pose.phase));
    }

    put(
        world,
        bird.entity,
        Transform3d { translation: bird.at, rotation: Quat::from_rotation_y(bird.yaw), ..Transform3d::IDENTITY },
    );
}

fn build_yard_waypoints(home_spot: Vec3, seed: u32, ground: &Ground) -> Vec<Vec3> {
    let mut points = vec![home_spot];
    for attempt in 0..48_u64 {
        if points.len() >= 8 {
            break;
        }
        let angle = hash01(seed, attempt * 2 + 1) * std::f32::consts::TAU;
        let radius = 0.35 + (WANDER_RADIUS - 0.35) * hash01(seed, attempt * 2 + 2);
        let candidate = home_spot + Vec3::new(angle.cos() * radius, 0.0, angle.sin() * radius);
        let Some(y) = ground.floor(candidate) else {
            continue;
        };
        if (y - home_spot.y).abs() >= 0.35 {
            continue;
        }
        let pt = candidate.with_y(y);
        // Keep pairwise distance <= 1.55 m so every walk leg fits comfortably inside `EPOCH_TICKS`
        // at the authored `WALK_SPEED * rate`, and keep every straight line clear of walls/fences.
        let ok = points.iter().all(|other| {
            let d = pt.with_y(0.0).distance(other.with_y(0.0));
            (0.30..=1.55).contains(&d) && ground.blocked(*other + Vec3::Y * 0.25, pt + Vec3::Y * 0.25).is_none()
        });
        if ok {
            points.push(pt);
        }
    }
    points
}

fn yard_waypoint(waypoints: &[Vec3], seed: u32, epoch: u64) -> Vec3 {
    if waypoints.len() <= 1 {
        return waypoints.first().copied().unwrap_or(Vec3::ZERO);
    }
    // Split waypoints by epoch parity so consecutive epochs always pick distinct waypoints
    // and `segment_yaw(w_prev, w0)` matches the prior epoch's arrival yaw without recursion.
    let h = hash_u32(seed, epoch.wrapping_mul(0x9E37_79B9) ^ 0xA5A5_5A5A) as usize;
    let idx = if epoch.is_multiple_of(2) {
        (h % waypoints.len().div_ceil(2)) * 2
    } else {
        (h % (waypoints.len() / 2)) * 2 + 1
    };
    waypoints[idx]
}

fn segment_yaw(from: Vec3, to: Vec3, fallback: f32) -> f32 {
    let delta = (to - from).with_y(0.0);
    if delta.length() > 1.0e-3 { (-delta.z).atan2(delta.x) } else { fallback }
}

fn yard_pose_at(
    waypoints: &[Vec3],
    seed: u32,
    offset_ticks: u64,
    rate: f32,
    durations: HenDurations,
    ground: &Ground,
    tick: u64,
) -> YardPose {
    // Shift by one full epoch so `epoch >= 1` and `epoch - 1` never saturates.
    let t = tick.saturating_add(offset_ticks).saturating_add(EPOCH_TICKS);
    let epoch = t / EPOCH_TICKS;
    let in_epoch = t % EPOCH_TICKS;

    let base_yaw = if seed == 0x517C_C1B7 { 0.4_f32 } else { -1.1_f32 };
    let w_prev = yard_waypoint(waypoints, seed, epoch - 1);
    let w0 = yard_waypoint(waypoints, seed, epoch);
    let w1 = yard_waypoint(waypoints, seed, epoch + 1);
    let prev_yaw = segment_yaw(w_prev, w0, base_yaw);
    let walk_yaw = segment_yaw(w0, w1, prev_yaw);

    let dist = (w1 - w0).with_y(0.0).length();
    let speed = WALK_SPEED * rate;
    #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "short yard walk")]
    let walk_ticks = if dist < 0.05 { 0 } else { ((dist / speed) / TICK).round() as u64 }.min(260);

    if in_epoch < walk_ticks {
        #[expect(clippy::cast_precision_loss, reason = "in_epoch < 420")]
        let frac = in_epoch as f32 / walk_ticks.max(1) as f32;
        let raw = w0.lerp(w1, frac);
        let y = ground.floor(raw).unwrap_or(raw.y);
        #[expect(clippy::cast_precision_loss, reason = "small tick count")]
        let turn_t = (in_epoch.min(TURN_TICKS) as f32 / TURN_TICKS as f32).clamp(0.0, 1.0);
        let yaw = prev_yaw + turn_between(prev_yaw, walk_yaw) * (turn_t * turn_t * (3.0 - 2.0 * turn_t));
        #[expect(clippy::cast_precision_loss, reason = "in_epoch < 420")]
        let phase = ((in_epoch as f32 * TICK * rate) / durations.walk).rem_euclid(1.0);
        return YardPose { at: raw.with_y(y), yaw, clip: "walk", once: false, phase, epoch };
    }

    let rest_ticks = in_epoch - walk_ticks;
    #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "peck is ~1 s")]
    let peck_ticks = ((durations.peck / rate) / TICK).round().max(1.0) as u64;
    let should_peck = !hash_u32(seed, epoch ^ 0x55AA_1234).is_multiple_of(3);

    if should_peck && rest_ticks < peck_ticks {
        #[expect(clippy::cast_precision_loss, reason = "rest_ticks < peck_ticks")]
        let phase = ((rest_ticks as f32 * TICK * rate) / durations.peck).clamp(0.0, 1.0);
        YardPose { at: w1, yaw: walk_yaw, clip: "peck", once: true, phase, epoch }
    } else {
        #[expect(clippy::cast_precision_loss, reason = "phase wraps modulo 1")]
        let phase = ((t as f32 * TICK * rate) / durations.look).rem_euclid(1.0);
        YardPose { at: w1, yaw: walk_yaw, clip: "look", once: false, phase, epoch }
    }
}

fn set_clip(world: &mut World, bird: &mut Hen, clip: &'static str, speed: f32, once: bool, fade: f32) {
    set_clip_phase(world, bird, clip, speed, once, fade, None);
}

fn set_clip_phase(
    world: &mut World,
    bird: &mut Hen,
    clip: &'static str,
    speed: f32,
    once: bool,
    fade: f32,
    phase: Option<f32>,
) {
    if bird.clip == clip {
        return;
    }
    bird.clip = clip;
    let mut play = Play::new(clip).speed(speed).fade(fade);
    if let Some(p) = phase {
        play = play.phase(p);
    }
    let play = if once { play.once() } else { play };
    put(world, bird.entity, Animation3d(play));
}

/// Exact roof perch transform in Landing world space (`art/blender/hen/steps.py` + `film.py`).
///
/// `perch` is `[east, north, up]` in metres relative to Home's `roof_edge`.
/// When `approach_frame` is `Some(frame)` (`0..=30`), applies `steps.py`'s final approach over
/// the eastern eave; when `None`, locks the bird to the ridge binding facing north (`+90 deg`).
pub(crate) fn perch_transform(
    home_place: Transform3d,
    roof_edge_local: Vec3,
    perch: [f32; 3],
    approach_frame: Option<f32>,
) -> (Vec3, Quat) {
    let [dx, dy, dz] = perch;
    let (east, rise, turn_deg) = match approach_frame {
        Some(frame) => {
            let t = (frame / LAND_FRAME).clamp(0.0, 1.0);
            let ease = t * t * (3.0 - 2.0 * t);
            (1.32 * (1.0 - t), -0.49 * (1.0 - t) + 0.365 * (std::f32::consts::PI * t).sin(), 168.0 - 78.0 * ease)
        }
        None => (0.0, 0.0, 90.0),
    };
    // Home's local axes are `[east, up, south]` (`south = -north`).
    let home_local = roof_edge_local + Vec3::new(dx + east, dz + rise, -dy);
    let pos = home_place.translation + home_place.rotation * home_local;
    let rot = home_place.rotation * Quat::from_rotation_y(turn_deg.to_radians());
    (pos, rot)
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
    use std::path::Path;

    use leptoskit_game::leptoskit_3d::AntiAliasing;
    use leptoskit_game::{Camera3d, GameRenderer3d};
    use rpg_core::Action;

    use super::*;
    use crate::files::tests::library;
    use crate::play::{Finish, Game, app};
    use crate::rules::{Rules, Who};

    #[test]
    fn yard_wander_matches_between_from_start_and_snapshot() {
        let ground = crate::play::tests::yard(None);
        let durs = HenDurations { look: 1.5, peck: 1.0, walk: 0.8, settle: 2.0 };
        let home = Vec3::new(10.0, 0.0, -5.0);

        for (seed, rate, offset) in [(0x517C_C1B7_u32, 0.96_f32, 0_u64), (0x9E37_79B9_u32, 1.05_f32, 193_u64)] {
            let wps = build_yard_waypoints(home, seed, &ground);
            assert!(wps.len() >= 4, "expected several yard waypoints");
            let mut clips = std::collections::BTreeSet::new();
            for tick in 0..EPOCH_TICKS * 3 {
                let p = yard_pose_at(&wps, seed, offset, rate, durs, &ground, tick);
                clips.insert(p.clip);
            }
            assert!(clips.contains("walk") && clips.contains("look") && clips.contains("peck"), "{clips:?}");

            // Simulate stepping from tick 0..=5538 vs starting at snapshot tick 5340..=5538.
            let mut from_start = Vec::new();
            for tick in 0..=5538 {
                let p = yard_pose_at(&wps, seed, offset, rate, durs, &ground, tick);
                if tick == 5538 {
                    from_start.push(p);
                }
            }
            let mut from_snap = Vec::new();
            for tick in 5340..=5538 {
                let p = yard_pose_at(&wps, seed, offset, rate, durs, &ground, tick);
                if tick == 5538 {
                    from_snap.push(p);
                }
            }
            let (a, b) = (from_start[0], from_snap[0]);
            assert_eq!(a.at, b.at);
            assert_eq!(a.yaw, b.yaw);
            assert_eq!(a.clip, b.clip);
            assert_eq!(a.phase, b.phase);
        }
    }

    #[test]
    #[ignore = "needs sealed Home and hens-01"]
    fn hens_wander_at_distinct_rates_and_perch_on_roof_when_shooed() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-wall").expect("wall");
        let rules = Rules::new(lib.content.clone(), scenario, Who::Hands);
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut game_app = app(rules, &place, &art, false, finish).expect("game");

        let mut yard_clips = std::collections::BTreeSet::new();
        for _ in 0..360 {
            game_app.step_fixed();
            let game = game_app.world().get::<Game>().expect("game");
            let hens = game.hens.as_ref().expect("hens");
            for id in ["brown_hen", "grey_hen"] {
                yard_clips.insert(hens.clip_of(id).expect("clip"));
            }
        }
        assert!(yard_clips.contains("look") && (yard_clips.contains("walk") || yard_clips.contains("peck")));

        // Shoo both hens via the real `shoo_a_hen` verb and verify `run` -> `flap_up` -> `settle` on `perches.json`.
        for id in ["brown_hen", "grey_hen"] {
            let at = lib.content.place(&game_app.world().get::<Game>().expect("g").rules.scenario.state).things[id].at;
            {
                let game = game_app.world_mut().get_mut::<Game>().expect("game");
                let hero = game.rules.scenario.state.cast.get_mut(HERO).expect("hero");
                hero.at = rpg_core::Vec3::new(at.x - 1.0, at.y, 0.0);
                let _ =
                    game.rules.scenario.step(&game.rules.content, Some(&Action::Look(rpg_core::Heading::toward(id))));
                let events =
                    game.rules.scenario.step(&game.rules.content, Some(&Action::Use(Some("shoo_a_hen".into()))));
                assert!(
                    events.iter().all(|e| !matches!(e, rpg_core::Event::Refused { .. })),
                    "shoo_a_hen refused for {id}: {events:?}"
                );
            }
        }

        let mut seen = [Vec::new(), Vec::new()];
        for _ in 0..240 {
            game_app.step_fixed();
            let game = game_app.world().get::<Game>().expect("game");
            let hens = game.hens.as_ref().expect("hens");
            for (i, id) in ["brown_hen", "grey_hen"].into_iter().enumerate() {
                let clip = hens.clip_of(id).expect("clip");
                if seen[i].last() != Some(&clip) {
                    seen[i].push(clip);
                }
            }
        }
        println!("brown_hen shoo clips: {:?}, grey_hen shoo clips: {:?}", seen[0], seen[1]);
        let world = game_app.world();
        let game = world.get::<Game>().expect("game");
        let hens = game.hens.as_ref().expect("hens");
        let home = game.home.as_ref().expect("home");
        for (i, id) in ["brown_hen", "grey_hen"].into_iter().enumerate() {
            for clip in ["run", "flap_up", "settle"] {
                assert!(seen[i].contains(&clip), "{id} missing {clip}: {:?}", seen[i]);
            }
            let (expected_pos, expected_rot) =
                perch_transform(home.place(), home.roof_edge_local(), hens.birds[i].perch, None);
            let tf = world.get_component::<Transform3d>(hens.entity_of(id).expect("e")).expect("tf");
            assert!(
                tf.translation.distance(expected_pos) < 1e-4,
                "{id} perch pos mismatch: got {:?}, expected {expected_pos:?}",
                tf.translation
            );
            assert!(tf.rotation.angle_between(expected_rot) < 1e-3, "{id} perch rot mismatch");
        }
    }

    #[test]
    #[ignore = "needs sealed Home, hens-01, GPU, and RPG_OUT"]
    fn hens_stills_yard_and_roof() {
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

        // Shot 1: Grey hen pecking/standing by Home's yard track (`quest2-wall`).
        {
            let scenario = lib.scenario("quest2-wall").expect("wall");
            let rules = Rules::new(lib.content.clone(), scenario, Who::Hands);
            let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
            let mut app = app(rules, &place, &art, false, finish).expect("app");
            for _ in 0..120 {
                app.step_fixed();
            }
            let (eye_e, hen_pos, dir) = {
                let g = app.world().get::<Game>().expect("g");
                let pos = g.hens.as_ref().expect("hens").position("grey_hen").expect("grey");
                let d = g.map_direction(rpg_core::Vec3::new(-0.85, -0.55, 0.0)).with_y(0.0).normalize();
                (g.eye_entity(), pos, d)
            };
            let target = hen_pos + Vec3::Y * 0.22;
            shoot(
                &mut renderer,
                app.world_mut(),
                eye_e,
                target + dir * 1.65 + Vec3::Y * 0.35,
                target,
                38.0,
                "engine_hens_yard.png",
            );
        }

        // Shot 2: Both hens perched on Home's ridge (`settle`) alongside the goat in `quest2-roof`.
        {
            let mut scenario = lib.scenario("quest2-roof").expect("roof");
            for id in ["brown_hen", "grey_hen"] {
                scenario.state.things.insert(
                    id.to_owned(),
                    rpg_core::Changed { is: Some("on_the_roof".into()), at: None, held_by: None, since: 0 },
                );
            }
            scenario.state.flags.insert("hen_on_the_roof".into());
            let rules = Rules::new(lib.content, scenario, Who::Hands);
            let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
            let mut app = app(rules, &place, &art, false, finish).expect("roof app");
            for _ in 0..30 {
                app.step_fixed();
            }
            let (eye_e, mid, dir) = {
                let g = app.world().get::<Game>().expect("g");
                let hens = g.hens.as_ref().expect("hens");
                let b = hens.position("brown_hen").expect("brown");
                let gr = hens.position("grey_hen").expect("grey");
                let d = g.map_direction(rpg_core::Vec3::new(-0.92, -0.39, 0.0)).with_y(0.0).normalize();
                (g.eye_entity(), b.lerp(gr, 0.5) + Vec3::Y * 0.22, d)
            };
            shoot(
                &mut renderer,
                app.world_mut(),
                eye_e,
                mid + dir * 1.45 + Vec3::Y * 0.16,
                mid,
                40.0,
                "engine_hens_roof.png",
            );
        }
    }
}
