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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Phase {
    Yard,
    RunAway,
    ClimbToEave,
    FlapUp,
    Perched,
}

#[derive(Clone, Copy, Debug)]
enum YardAct {
    Look { left: f32 },
    Peck { left: f32 },
    Walk { goal: Vec3, left: f32 },
}

struct Hen {
    id: &'static str,
    entity: Entity,
    /// Perch offset `[east, north, up]` relative to Home's `roof_edge` anchor (`perches.json`).
    perch: [f32; 3],
    /// Individual playback & locomotion speed multiplier in `0.93..=1.07` so the pair never move in step.
    rate: f32,
    phase: Phase,
    yard: YardAct,
    home_spot: Vec3,
    at: Vec3,
    yaw: f32,
    /// Takeoff origin and yaw when lifting from the yard to the eastern eave approach point.
    takeoff_at: Vec3,
    takeoff_yaw: f32,
    timer: f32,
    clip: &'static str,
    dice: u32,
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
        // Distinct rates in `0.93..1.07` and staggered initial phases prevent synchronized steps.
        let specs = [
            ("brown_hen", "brown_hen.bc7.glb", perches[0], 0.96_f32, 0.15_f32, 0.55_f32, 0x517C_C1B7_u32),
            ("grey_hen", "grey_hen.bc7.glb", perches[1], 1.05_f32, 0.62_f32, 1.35_f32, 0x9E37_79B9_u32),
        ];

        let mut spawned = Vec::with_capacity(2);
        for (id, file, perch, rate, start_phase, wait, dice) in specs {
            let path = folder.join(file);
            let model = read_model(&path)?;
            for clip in CLIPS {
                if model.clip_duration(clip).is_none() {
                    return Err(format!("{}: missing {clip}", path.display()));
                }
            }
            let entity = world.spawn((
                Transform3d::IDENTITY,
                Mesh3d::new(model),
                Animation3d(Play::new("look").speed(rate).phase(start_phase)),
            ));
            spawned.push(Hen {
                id,
                entity,
                perch,
                rate,
                phase: Phase::Yard,
                yard: YardAct::Look { left: wait },
                home_spot: Vec3::NAN,
                at: Vec3::NAN,
                yaw: f32::NAN,
                takeoff_at: Vec3::ZERO,
                takeoff_yaw: 0.0,
                timer: 0.0,
                clip: "look",
                dice,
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
            let status = state
                .things
                .get(bird.id)
                .and_then(|t| t.is.as_deref())
                .or(def.state.as_deref())
                .unwrap_or("pecking");

            if !bird.at.is_finite() {
                let raw = map.point(def.at);
                let y = ground.floor(raw).unwrap_or(self.home_place.translation.y);
                bird.home_spot = raw.with_y(y);
                bird.at = bird.home_spot;
                bird.yaw = if bird.id == "brown_hen" { 0.4 } else { -1.1 };
                if status == "on_the_roof" {
                    bird.phase = Phase::Perched;
                    bird.timer = 0.0;
                    let (pos, rot) = perch_transform(self.home_place, self.roof_edge_local, bird.perch, None);
                    bird.at = pos;
                    put(world, bird.entity, Transform3d { translation: pos, rotation: rot, ..Transform3d::IDENTITY });
                    set_clip(world, bird, "settle", bird.rate, false, 0.0);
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
                Phase::Yard => step_yard(world, bird, ground),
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

fn step_yard(world: &mut World, bird: &mut Hen, ground: &Ground) {
    match bird.yard {
        YardAct::Look { mut left } => {
            left -= TICK;
            set_clip(world, bird, "look", bird.rate, false, 0.15);
            bird.yard = if left <= 0.0 { pick_next_yard_act(bird, ground) } else { YardAct::Look { left } };
        }
        YardAct::Peck { mut left } => {
            left -= TICK;
            set_clip(world, bird, "peck", bird.rate, true, 0.12);
            bird.yard = if left <= 0.0 {
                YardAct::Look { left: 1.0 + 1.2 * roll01(&mut bird.dice) }
            } else {
                YardAct::Peck { left }
            };
        }
        YardAct::Walk { goal, mut left } => {
            let to = (goal - bird.at).with_y(0.0);
            let dist = to.length();
            let step = WALK_SPEED * bird.rate * TICK;
            left -= TICK;
            if dist <= step || left <= 0.0 {
                bird.yard = if roll_u32(&mut bird.dice, 3) != 0 {
                    // Restart `peck` cleanly from frame 0.
                    bird.clip = "";
                    YardAct::Peck { left: 1.0 / bird.rate }
                } else {
                    YardAct::Look { left: 1.1 + 1.4 * roll01(&mut bird.dice) }
                };
            } else {
                let dir = to / dist;
                let target_yaw = (-dir.z).atan2(dir.x);
                bird.yaw += turn_between(bird.yaw, target_yaw) * (1.0 - (-8.0 * TICK).exp());
                let ahead = Quat::from_rotation_y(bird.yaw) * Vec3::X;
                let next = bird.at + ahead * step;
                if ground.blocked(bird.at + Vec3::Y * 0.25, next + Vec3::Y * 0.25).is_none()
                    && let Some(y) = ground.floor(next)
                    && (y - bird.at.y).abs() < 0.25
                {
                    bird.at = next.with_y(y);
                } else {
                    left = 0.0;
                }
                set_clip(world, bird, "walk", bird.rate, false, 0.15);
                bird.yard = YardAct::Walk { goal, left };
            }
        }
    }
    put(
        world,
        bird.entity,
        Transform3d { translation: bird.at, rotation: Quat::from_rotation_y(bird.yaw), ..Transform3d::IDENTITY },
    );
}

fn pick_next_yard_act(bird: &mut Hen, ground: &Ground) -> YardAct {
    if roll_u32(&mut bird.dice, 3) == 0 {
        bird.clip = "";
        return YardAct::Peck { left: 1.0 / bird.rate };
    }
    for _ in 0..8 {
        let angle = roll01(&mut bird.dice) * std::f32::consts::TAU;
        let radius = 0.35 + (WANDER_RADIUS - 0.35) * roll01(&mut bird.dice);
        let candidate = bird.home_spot + Vec3::new(angle.cos() * radius, 0.0, angle.sin() * radius);
        if let Some(y) = ground.floor(candidate)
            && (y - bird.home_spot.y).abs() < 0.35
            && ground.blocked(bird.at + Vec3::Y * 0.25, candidate.with_y(y) + Vec3::Y * 0.25).is_none()
        {
            let goal = candidate.with_y(y);
            let travel_s = (goal.distance(bird.at) / (WALK_SPEED * bird.rate)).clamp(0.6, 4.5);
            return YardAct::Walk { goal, left: travel_s + 0.4 };
        }
    }
    YardAct::Look { left: 1.2 }
}

fn set_clip(world: &mut World, bird: &mut Hen, clip: &'static str, speed: f32, once: bool, fade: f32) {
    if bird.clip == clip {
        return;
    }
    bird.clip = clip;
    let play = Play::new(clip).speed(speed).fade(fade);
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

fn roll_u32(dice: &mut u32, sides: u32) -> u32 {
    *dice ^= *dice << 13;
    *dice ^= *dice >> 17;
    *dice ^= *dice << 5;
    *dice % sides
}

fn roll01(dice: &mut u32) -> f32 {
    #[expect(clippy::cast_precision_loss, reason = "small uniform bucket")]
    let frac = roll_u32(dice, 10_000) as f32 / 10_000.0;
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
                let _ = game.rules.scenario.step(&game.rules.content, Some(&Action::Look(rpg_core::Heading::toward(id))));
                let events = game.rules.scenario.step(&game.rules.content, Some(&Action::Use(Some("shoo_a_hen".into()))));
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
            assert!(
                tf.rotation.angle_between(expected_rot) < 1e-3,
                "{id} perch rot mismatch"
            );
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
            shoot(&mut renderer, app.world_mut(), eye_e, target + dir * 1.65 + Vec3::Y * 0.35, target, 38.0, "engine_hens_yard.png");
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
            shoot(&mut renderer, app.world_mut(), eye_e, mid + dir * 1.45 + Vec3::Y * 0.16, mid, 40.0, "engine_hens_roof.png");
        }
    }
}
