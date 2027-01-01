//! Uyai, four: sits against the wall, walks, runs (entering `run` at `walk`'s
//! cycle boundary with her pelvis grounded), leans, points, takes/eats fruit,
//! and pinches the edge of her brother's wrapper when he stands still beside her.

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::{Character, Cue, Entity, Transform3d, World};
use rpg_core::{HERO, Pace, Pose};

use crate::boy::{Boy, has_room, turned};
use crate::camera::{turn_between, yaw_of};
use crate::ground::Ground;
use crate::map::Map;
use crate::people::{STANDS, TURNS, UYAI, put, stand};
use crate::rules::Rules;

/// Match the 200 ms transitions audited in `art/blender/people/uyai_contact.py`.
const BLEND: f32 = 0.20;

/// Speeds from `docs/uyai.md` and `content/cast.toml` (1.1 m/s walk, 2.6 m/s run).
const WALK_SPEED: f32 = 1.1;
const RUN_SPEED: f32 = 2.6;
const RUN_THRESHOLD: f32 = 1.85;

/// How far to her brother's left Uyai stands for `pinch` (putting her brother 408 mm to her `-X` right).
pub(crate) const PINCH_OFFSET_M: f32 = 0.408;

/// Rest heights of Uyai's ball and ankle bones in `uyai_L0.glb`, for grounding her pelvis during blends.
const BALL_REST_Y: f32 = 0.0118;
const FOOT_REST_Y: f32 = 0.0412;

/// Standing and seated heights to the top of Uyai's head/puffs, in metres.
pub(crate) const STANDS_TALL: f32 = 1.02;
pub(crate) const SEATED_TALL: f32 = 0.70;

/// How long her brother stands still before she steps up to tug his wrapper, in ticks (2.5 s).
const PINCH_STILL_TICKS: u32 = 150;
/// Cooldown between wrapper pinches, in seconds.
const PINCH_COOLDOWN_S: f32 = 18.0;

/// Maximum time Uyai holds a one-shot gesture arm (`point`, `look_hand`) before lowering it to her side
/// and looking at whoever is speaking. She raises it again if she speaks while the pose still holds.
const GESTURE_HOLD_S: f32 = 3.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Stage {
    Free,
    SittingDown,
    Seated,
    GettingUp,
    PinchStep,
    Pinching,
}

pub(crate) struct Uyai {
    stage: Stage,
    last_walk_phase: f32,
    grounding: f32,
    pinch_cooldown: f32,
    pinch_target: Vec3,
    pinch_yaw: f32,
    is_busy: bool,
    held_pose: Option<Pose>,
    held_for: f32,
    was_speaking: bool,
}

impl Default for Uyai {
    fn default() -> Self {
        Self {
            stage: Stage::Free,
            last_walk_phase: 0.0,
            grounding: 0.0,
            pinch_cooldown: 1.5,
            pinch_target: Vec3::NAN,
            pinch_yaw: 0.0,
            is_busy: false,
            held_pose: None,
            held_for: 0.0,
            was_speaking: false,
        }
    }
}

impl Uyai {
    pub(crate) const fn is_pinching(&self) -> bool {
        matches!(self.stage, Stage::Pinching)
    }

    pub(crate) const fn is_seated(&self) -> bool {
        matches!(self.stage, Stage::SittingDown | Stage::Seated | Stage::GettingUp)
    }

    /// Suppress external gaze overrides while a clip authors her head turn (`point`, `pinch`, `eat`, `take`, `look_hand`).
    pub(crate) const fn is_busy(&self) -> bool {
        self.is_busy
    }

    /// Advances Uyai one fixed tick.
    #[expect(clippy::too_many_arguments, reason = "mirrors People::follow context cleanly")]
    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        entity: Entity,
        at: &mut Vec3,
        yaw: &mut f32,
        is_taking: &mut bool,
        boy: Option<&Boy>,
        rules: &Rules,
        map: &Map,
        ground: &Ground,
        seconds: f32,
    ) {
        let state = &rules.scenario.state;
        let Some(person) = state.cast.get(UYAI) else {
            if matches!(self.stage, Stage::PinchStep | Stage::Pinching) {
                self.stage = Stage::Free;
                self.is_busy = false;
            }
            return;
        };
        let order = person.order.as_ref();
        let pose = order.and_then(|o| o.pose);
        let wants_sit = person.going.is_none() && pose == Some(Pose::Sit);
        let away_from_wall = yaw_of(map.direction(rpg_core::Vec3::new(-1.0, 0.0, 0.0)));
        let target_at = if wants_sit { seated_against_wall(rules, person.at).unwrap_or(person.at) } else { person.at };
        let ruled = stand(map, ground, target_at, at.y, seconds);
        let first_tick = !at.is_finite() || (*at - ruled).with_y(0.0).length() > 4.0;

        self.pinch_cooldown = (self.pinch_cooldown - seconds).max(0.0);
        self.grounding = (self.grounding - seconds).max(0.0);

        if first_tick {
            *at = ruled;
            if wants_sit {
                *yaw = away_from_wall;
                self.stage = Stage::Seated;
                if let Some(character) = world.get_component_mut::<Character>(entity) {
                    *character = character.clone().hold_feet(false);
                    character.play(Cue::new("sit").over(0.0));
                }
                put(world, entity, place_of(*at, *yaw));
                *is_taking = false;
                self.is_busy = false;
                return;
            }
            *yaw = if pose == Some(Pose::Lean) { away_from_wall } else { yaw_of(map.direction(person.facing)) };
            self.stage = Stage::Free;
        }

        // Handle sitting against the painted wall (`sit_down` -> `sit` -> `get_up`), facing away from the wall.
        if self.is_seated() {
            self.step_seated(world, entity, *at, yaw, away_from_wall, wants_sit);
            *is_taking = false;
            self.is_busy = false;
            put(world, entity, place_of(*at, *yaw));
            return;
        }

        // Check if she is being handed a mango by her brother.
        let gift =
            boy.and_then(|b| Some((b.at, b.gives()?))).filter(|(_, (g, _))| g.to == UYAI && person.going.is_none());
        let taken = gift.and_then(|(_, (g, s))| Some((g, s?)));
        *is_taking = gift.is_some();

        // Check pinch state machine when following her brother (`follow = "hero"`).
        if matches!(self.stage, Stage::PinchStep | Stage::Pinching) {
            if !self.step_pinch(world, (entity, at, yaw), boy, (rules, ground), seconds) {
                self.stage = Stage::Free;
                self.pinch_cooldown = PINCH_COOLDOWN_S;
            } else {
                self.is_busy = self.stage == Stage::Pinching;
                put(world, entity, place_of(*at, *yaw));
                return;
            }
        } else if self.can_start_pinch(world, *at, boy, rules, ground) {
            self.stage = Stage::PinchStep;
            self.is_busy = false;
            if self.step_pinch(world, (entity, at, yaw), boy, (rules, ground), seconds) {
                put(world, entity, place_of(*at, *yaw));
                return;
            }
            self.stage = Stage::Free;
        }

        // Move toward `ruled` at her authored gait speed (1.1 m/s walk, 2.6 m/s run).
        let before = *at;
        let current_motion = world.get_component::<Character>(entity).and_then(|c| c.motion().map(str::to_owned));
        let wants_fast = person.going.as_ref().is_some_and(|g| g.pace == Pace::Run) || at.distance(ruled) > 0.65;
        // While waiting for `walk`'s cycle boundary before entering `run`, hold walk travel speed so feet stay planted.
        let cap = if wants_fast && current_motion.as_deref() == Some("run") { RUN_SPEED } else { WALK_SPEED };
        let next = before.move_towards(ruled, cap * seconds);
        let speed = (next - before).with_y(0.0).length() / seconds;
        *at = next;

        // Facing: away from wall for Sit/Lean, along travel while moving, toward giver or `person.facing` otherwise.
        let target_yaw = if let Some((giver, _)) = gift {
            crate::handover::facing(*at, giver)
        } else if speed > STANDS {
            yaw_of((*at - before).with_y(0.0))
        } else if matches!(pose, Some(Pose::Sit | Pose::Lean)) && at.distance(ruled) < 0.05 {
            away_from_wall
        } else {
            yaw_of(map.direction(person.facing))
        };
        let turned_yaw = *yaw + turn_between(*yaw, target_yaw) * (1.0 - (-TURNS * seconds).exp());
        *yaw = if turned_yaw.is_finite() { turned_yaw } else { target_yaw };

        // Start sitting once settled at `under_the_paint` facing away from the wall.
        if wants_sit && at.distance(ruled) < 0.02 && turn_between(*yaw, away_from_wall).abs() < 0.06 {
            *yaw = away_from_wall;
            self.stage = Stage::SittingDown;
            self.is_busy = false;
            if let Some(character) = world.get_component_mut::<Character>(entity) {
                *character = character.clone().hold_feet(false);
                character.play(Cue::new("sit_down").over(BLEND));
            }
            put(world, entity, place_of(*at, *yaw));
            return;
        }

        // Play locomotion or standing gesture clips.
        let has_fruit = state.in_hand(UYAI).is_some();
        let is_speaking = rules.view.scene.as_ref().and_then(|scene| scene.who.as_deref()) == Some(UYAI);
        let started_speaking = is_speaking && !self.was_speaking;
        self.was_speaking = is_speaking;
        if let Some(character) = world.get_component_mut::<Character>(entity) {
            if speed > STANDS {
                self.is_busy = false;
                self.held_pose = None;
                self.held_for = 0.0;
                let motion = character.motion();
                if motion == Some("walk") {
                    let phase = character.phase();
                    let at_boundary = phase < self.last_walk_phase || phase <= 0.04 || phase >= 0.96;
                    self.last_walk_phase = phase;
                    if wants_fast && at_boundary {
                        // Start `run` at `walk`'s cycle boundary and ground her pelvis through the 200 ms blend.
                        character.play(Cue::new("run").from(0.0).over(BLEND));
                        self.grounding = BLEND + 0.05;
                    } else {
                        character.play(Cue::new("walk").over(BLEND));
                    }
                } else if motion == Some("run") {
                    if !wants_fast && speed < RUN_THRESHOLD {
                        let phase = character.phase();
                        character.play(Cue::new("walk").from(phase).over(BLEND));
                        self.last_walk_phase = phase;
                        self.grounding = BLEND + 0.05;
                    } else {
                        character.play(Cue::new("run").over(BLEND));
                    }
                } else {
                    // Enter movement through `walk` first (`idle` -> `walk` -> `run`), matching the audited transitions.
                    character.play(Cue::new("walk").from(0.0).over(BLEND));
                    self.last_walk_phase = 0.0;
                    self.grounding = BLEND + 0.05;
                }
            } else {
                let mut replay_gesture = false;
                let (clip, gesture_active) = if taken.is_some() {
                    self.held_pose = None;
                    self.held_for = 0.0;
                    ("take", true)
                } else if has_fruit {
                    self.held_pose = None;
                    self.held_for = 0.0;
                    let active = character.motion() != Some("eat") || !character.is_finished();
                    ("eat", active)
                } else {
                    match pose {
                        Some(Pose::Lean) => {
                            self.held_pose = None;
                            self.held_for = 0.0;
                            ("lean", false)
                        }
                        Some(p @ (Pose::Point | Pose::LookHand)) => {
                            if self.held_pose != Some(p) || started_speaking {
                                replay_gesture = self.held_pose == Some(p) && started_speaking;
                                self.held_pose = Some(p);
                                self.held_for = 0.0;
                            } else {
                                self.held_for += seconds;
                            }
                            if self.held_for < GESTURE_HOLD_S {
                                let name = if p == Pose::Point { "point" } else { "look_hand" };
                                (name, true)
                            } else {
                                // Lower her arm after ~3 s so she listens naturally and looks at whoever is speaking.
                                ("idle", false)
                            }
                        }
                        _ => {
                            self.held_pose = None;
                            self.held_for = 0.0;
                            ("idle", false)
                        }
                    }
                };
                self.is_busy = gesture_active;
                let cue = if replay_gesture { Cue::new(clip).again().over(BLEND) } else { Cue::new(clip).over(BLEND) };
                character.play(cue);
            }
        }

        put(world, entity, place_of(*at, *yaw));
    }

    /// Runs in `FixedPostUpdate` after `CharacterPlugin` computes bone poses: if a blend
    /// momentarily lowers either sole below ground, lifts her root so her pelvis stays grounded.
    pub(crate) fn ground_pelvis(&self, world: &mut World, entity: Entity) {
        if self.grounding <= 0.0 || self.is_seated() {
            return;
        }
        let dip = {
            let Some(character) = world.get_component::<Character>(entity) else { return };
            let mut min_clearance = 0.0_f32;
            for (bone, rest_y) in
                [("ball_l", BALL_REST_Y), ("ball_r", BALL_REST_Y), ("foot_l", FOOT_REST_Y), ("foot_r", FOOT_REST_Y)]
            {
                if let Some(tf) = character.bone(bone) {
                    min_clearance = min_clearance.min(tf.translation.y - rest_y);
                }
            }
            (-min_clearance).max(0.0)
        };
        if dip > 1e-4
            && let Some(place) = world.get_component_mut::<Transform3d>(entity)
        {
            place.translation.y += dip;
        }
    }

    fn step_seated(
        &mut self,
        world: &mut World,
        entity: Entity,
        _at: Vec3,
        yaw: &mut f32,
        away_from_wall: f32,
        wants_sit: bool,
    ) {
        *yaw = away_from_wall;
        let Some(character) = world.get_component_mut::<Character>(entity) else { return };
        let motion = character.motion();
        let done = character.is_finished();
        match self.stage {
            Stage::SittingDown => {
                if motion == Some("sit_down") && done {
                    if wants_sit {
                        self.stage = Stage::Seated;
                        character.play(Cue::new("sit").over(BLEND));
                    } else {
                        self.stage = Stage::GettingUp;
                        character.play(Cue::new("get_up").over(BLEND));
                    }
                } else if motion != Some("sit_down") {
                    character.play(Cue::new("sit_down").over(BLEND));
                }
            }
            Stage::Seated => {
                if !wants_sit {
                    self.stage = Stage::GettingUp;
                    character.play(Cue::new("get_up").over(BLEND));
                } else {
                    character.play(Cue::new("sit").over(BLEND));
                }
            }
            Stage::GettingUp => {
                if motion == Some("get_up") && done {
                    self.stage = Stage::Free;
                    *character = character.clone().hold_feet(true);
                    character.play(Cue::new("idle").over(BLEND));
                    self.grounding = BLEND + 0.05;
                } else if motion != Some("get_up") {
                    character.play(Cue::new("get_up").over(BLEND));
                }
            }
            _ => {}
        }
    }

    fn can_start_pinch(&mut self, world: &World, at: Vec3, boy: Option<&Boy>, rules: &Rules, ground: &Ground) -> bool {
        if self.pinch_cooldown > 0.0 {
            return false;
        }
        let state = &rules.scenario.state;
        let Some(boy) = boy else { return false };
        let (Some(hero), Some(uyai)) = (state.cast.get(HERO), state.cast.get(UYAI)) else { return false };
        let following = uyai.order.as_ref().is_some_and(|o| o.follow.as_deref() == Some(HERO) && o.route.is_empty());
        let copying = state.copying.as_ref().is_some_and(|c| c.who == UYAI);
        let looked_at = state.looking_at(&rules.content, HERO) == Some(UYAI);
        if !following
            || copying
            || looked_at
            || uyai.going.is_some()
            || state.in_hand(UYAI).is_some()
            || hero.going.is_some()
            || hero.sits_on.is_some()
            || hero.still_ticks < PINCH_STILL_TICKS
            || !boy.free_for_pinch(rules)
            || at.distance(boy.at) > 2.2
        {
            return false;
        }
        // His cloth must stay at rest (`Stand` / `idle`).
        let boy_standing = world
            .get_component::<Character>(boy.entity)
            .is_some_and(|c| matches!(c.motion(), Some("idle" | "Stand" | "flinch")));
        if !boy_standing {
            return false;
        }
        let Some(target) = pinch_spot(boy.at, boy.yaw, ground) else { return false };
        self.pinch_target = target;
        self.pinch_yaw = boy.yaw;
        true
    }

    fn step_pinch(
        &mut self,
        world: &mut World,
        (entity, at, yaw): (Entity, &mut Vec3, &mut f32),
        boy: Option<&Boy>,
        (rules, ground): (&Rules, &Ground),
        seconds: f32,
    ) -> bool {
        let state = &rules.scenario.state;
        let (Some(boy), Some(hero), Some(uyai)) = (boy, state.cast.get(HERO), state.cast.get(UYAI)) else {
            return false;
        };
        let following = uyai.order.as_ref().is_some_and(|o| o.follow.as_deref() == Some(HERO) && o.route.is_empty());
        let boy_standing = world
            .get_component::<Character>(boy.entity)
            .is_some_and(|c| matches!(c.motion(), Some("idle" | "Stand" | "flinch")));
        if !following
            || state.copying.as_ref().is_some_and(|c| c.who == UYAI)
            || hero.going.is_some()
            || hero.sits_on.is_some()
            || !boy.free_for_pinch(rules)
            || !boy_standing
            || turn_between(boy.yaw, self.pinch_yaw).abs() > 0.08
            || boy.at.distance(self.pinch_target) > 0.6
        {
            if let Some(character) = world.get_component_mut::<Character>(entity) {
                character.play(Cue::new("idle").over(BLEND));
            }
            return false;
        }
        let Some(target) = pinch_spot(boy.at, boy.yaw, ground) else {
            return false;
        };
        self.pinch_target = target;
        self.pinch_yaw = boy.yaw;

        match self.stage {
            Stage::PinchStep => {
                let before = *at;
                *at = before.move_towards(target, WALK_SPEED * seconds);
                let speed = (*at - before).with_y(0.0).length() / seconds;
                let aim_yaw = if speed > STANDS { yaw_of((*at - before).with_y(0.0)) } else { self.pinch_yaw };
                *yaw += turn_between(*yaw, aim_yaw) * (1.0 - (-TURNS * seconds).exp());
                if at.distance(target) < 0.01 && turn_between(*yaw, self.pinch_yaw).abs() < 0.04 {
                    *at = target;
                    *yaw = self.pinch_yaw;
                    self.stage = Stage::Pinching;
                    if let Some(character) = world.get_component_mut::<Character>(entity) {
                        character.play(Cue::new("pinch").over(BLEND));
                    }
                } else if let Some(character) = world.get_component_mut::<Character>(entity) {
                    character.play(Cue::new(if speed > STANDS { "walk" } else { "idle" }).over(BLEND));
                }
                true
            }
            Stage::Pinching => {
                *at = target;
                *yaw = self.pinch_yaw;
                let Some(character) = world.get_component_mut::<Character>(entity) else { return false };
                if character.motion() == Some("pinch") && character.is_finished() {
                    character.play(Cue::new("idle").over(BLEND));
                    return false;
                }
                character.play(Cue::new("pinch").over(BLEND));
                true
            }
            _ => false,
        }
    }
}

/// Computes Uyai's exact standing point 408 mm to her brother's left (`+X` in glTF),
/// placing her brother 408 mm to her right (`-X` in her glTF frame) facing the same way.
pub(crate) fn pinch_spot(boy_at: Vec3, boy_yaw: f32, ground: &Ground) -> Option<Vec3> {
    let offset = turned(boy_yaw) * Vec3::new(PINCH_OFFSET_M, 0.0, 0.0);
    let raw = boy_at + offset;
    let y = ground.floor(raw).unwrap_or(boy_at.y);
    if (y - boy_at.y).abs() > 0.15 {
        return None;
    }
    let at = raw.with_y(y);
    if ground.blocked(boy_at + Vec3::Y * 0.5, at + Vec3::Y * 0.5).is_some() || !has_room(at, ground) {
        return None;
    }
    Some(at)
}

fn place_of(at: Vec3, yaw: f32) -> Transform3d {
    Transform3d {
        translation: at,
        rotation: Quat::from_rotation_y(yaw + std::f32::consts::PI),
        ..Transform3d::IDENTITY
    }
}

/// Moves Uyai's seated spot back against the painted west wall (`wall.x - 0.19`) so her back rests
/// close to the mud plaster rather than half a metre out in the middle of the step.
fn seated_against_wall(rules: &Rules, at: rpg_core::Vec3) -> Option<rpg_core::Vec3> {
    let wall = rules.content.place(&rules.scenario.state).things.get("painted_wall")?.at;
    if (0.15..0.85).contains(&(wall.x - at.x)) && (wall.y - at.y).abs() < 4.0 {
        Some(rpg_core::Vec3::new(wall.x - 0.19, at.y, 0.0))
    } else {
        None
    }
}

#[cfg(test)]
mod tests {
    use std::path::Path;

    use leptoskit_game::leptoskit_3d::AntiAliasing;
    use leptoskit_game::{Camera3d, GameRenderer3d, Render3dSettings};
    use rpg_core::autoplay::{Player, Style};

    use super::*;
    use crate::files::tests::library;
    use crate::people::put;
    use crate::play::{Finish, Game, app};
    use crate::rules::{Rules, Who};

    /// Verifies Uyai's wall seating (facing away from the wall), cycle-boundary walk->run transition
    /// with pelvis grounded, leaning, pointing, and 408 mm wrapper pinch alignment.
    #[test]
    #[ignore = "needs Uyai's sealed model and clips"]
    fn uyai_sits_walks_runs_points_and_pinches_cleanly() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();

        // 1. At Mum's wall in `quest2-palm`: starts seated facing away from the wall, then stands, runs, holds hand, points.
        let scenario = lib.scenario("quest2-palm").expect("palm");
        let careful = Player { picks: std::collections::BTreeSet::new(), style: Style::Careful };
        let rules = Rules::new(lib.content.clone(), scenario, Who::Player(careful));
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut game_app = app(rules, &place, &art, false, finish).expect("game");

        let uyai_entity = game_app.world().get::<Game>().expect("game").people.drawn(UYAI).expect("Uyai drawn");
        let away_from_wall = {
            let game = game_app.world().get::<Game>().expect("game");
            game.map_direction(rpg_core::Vec3::new(-1.0, 0.0, 0.0)).with_y(0.0).normalize()
        };
        let initial_tf = *game_app.world().get_component::<Transform3d>(uyai_entity).expect("tf");
        let initial_forward = (initial_tf.rotation * Vec3::Z).with_y(0.0).normalize();
        assert!(
            initial_forward.dot(away_from_wall) > 0.99,
            "Uyai should sit facing away from the wall: forward={initial_forward:?}, away={away_from_wall:?}"
        );
        game_app.step_fixed();
        {
            let actor = game_app.world().get_component::<Character>(uyai_entity).expect("uyai");
            println!(
                "Uyai seated at {:?}: motion={:?}, pelvis={:?}, head={:?}",
                game_app.world().get_component::<Transform3d>(uyai_entity).map(|t| t.translation),
                actor.motion(),
                actor.bone("pelvis").map(|b| b.translation),
                actor.bone("Head").map(|b| b.translation),
            );
        }

        let mut seen = Vec::new();
        let mut walk_to_run_phase = None;
        let mut prev_motion = String::new();
        let mut prev_phase = 0.0_f32;
        let mut min_ball_walk = f32::INFINITY;
        let mut min_ball_run = f32::INFINITY;
        let mut blend_ticks_left = 0_u32;
        let mut min_world_sole_blend = f32::INFINITY;

        for _ in 0..5000 {
            game_app.step_fixed();
            let world = game_app.world();
            let actor = world.get_component::<Character>(uyai_entity).expect("uyai actor");
            let tf = world.get_component::<Transform3d>(uyai_entity).expect("uyai tf");
            let motion = actor.motion().unwrap_or("").to_owned();
            let phase = actor.phase();
            if seen.last() != Some(&motion) {
                if prev_motion == "walk" && motion == "run" {
                    walk_to_run_phase = Some(prev_phase);
                    blend_ticks_left = 14;
                }
                seen.push(motion.clone());
            }
            if matches!(motion.as_str(), "walk" | "run") {
                let floor = world.get::<Game>().expect("game").ground_floor(tf.translation).unwrap_or(tf.translation.y);
                let lowest = ["ball_l", "ball_r"]
                    .into_iter()
                    .filter_map(|b| actor.bone(b).map(|t| t.translation.y - BALL_REST_Y))
                    .fold(f32::INFINITY, f32::min);
                if motion == "walk" {
                    min_ball_walk = min_ball_walk.min(lowest);
                } else {
                    min_ball_run = min_ball_run.min(lowest);
                }
                if blend_ticks_left > 0 {
                    blend_ticks_left -= 1;
                    min_world_sole_blend = min_world_sole_blend.min(tf.translation.y + lowest - floor);
                }
                assert!(tf.translation.y.is_finite());
            }
            prev_motion = motion;
            prev_phase = phase;
            if world.get::<Game>().expect("game").rules.scenario.state.quests.get("q2").map(String::as_str)
                == Some("carry")
            {
                break;
            }
        }
        println!(
            "Uyai palm motions: {seen:?}, walk->run phase={walk_to_run_phase:?}, min_ball_walk={min_ball_walk:.4}m, min_ball_run={min_ball_run:.4}m, min_world_sole_blend={min_world_sole_blend:.4}m"
        );
        for needed in ["sit", "get_up", "walk", "run", "look_hand", "point"] {
            assert!(seen.iter().any(|m| m == needed), "missing {needed} in {seen:?}");
        }
        // After ~3 s holding `point` while others talk, she lowers her arm back to `idle`.
        assert!(
            seen.windows(2).any(|w| w == ["point", "idle"]),
            "Uyai should lower her pointing arm to idle after ~3 s: {seen:?}"
        );
        if let Some(p) = walk_to_run_phase {
            assert!(p <= 0.06 || p >= 0.94, "walk->run must happen at cycle boundary, got phase={p:.3}");
        }

        // 2. Verify `lean` and `point` in `quest2-roof`.
        let roof = lib.scenario("quest2-roof").expect("roof");
        let curious = Player { picks: std::collections::BTreeSet::new(), style: Style::Curious };
        let rules = Rules::new(lib.content.clone(), roof, Who::Player(curious));
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut roof_app = app(rules, &place, &art, false, finish).expect("roof game");
        let roof_uyai = roof_app.world().get::<Game>().expect("game").people.drawn(UYAI).expect("Uyai");
        let mut roof_motions = Vec::new();
        for _ in 0..4800 {
            roof_app.step_fixed();
            let world = roof_app.world();
            let m = world.get_component::<Character>(roof_uyai).expect("uyai").motion().unwrap_or("").to_owned();
            if roof_motions.last() != Some(&m) {
                roof_motions.push(m);
            }
            if world.get::<Game>().expect("game").rules.is_over() {
                break;
            }
        }
        println!("Uyai roof motions: {roof_motions:?}");
        assert!(roof_motions.iter().any(|m| m == "lean"), "missing lean in {roof_motions:?}");
        assert!(roof_motions.iter().any(|m| m == "point"), "missing point in {roof_motions:?}");

        // 3. Verify `pinch` triggers cleanly when hero stands still beside her while she follows him.
        let parcel = lib.scenario("quest2-parcel").expect("parcel");
        let rules = Rules::new(lib.content, parcel, Who::Hands);
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut pinch_app = app(rules, &place, &art, false, finish).expect("pinch game");
        {
            let game = pinch_app.world_mut().get_mut::<Game>().expect("game");
            // Stand hero and Uyai 1.0 m apart on the open yard near Home.
            let hero_pos = rpg_core::Vec3::new(63.8, 114.5, 0.0);
            let uyai_pos = rpg_core::Vec3::new(64.5, 113.8, 0.0);
            game.rules.scenario.state.cast.get_mut(HERO).expect("hero").at = hero_pos;
            game.rules.scenario.state.cast.get_mut(HERO).expect("hero").still_ticks = 180;
            game.rules.scenario.state.cast.get_mut(UYAI).expect("uyai").at = uyai_pos;
            // Clear parcel so hero stands purely in `idle`.
            game.rules.scenario.state.cast.get_mut(HERO).expect("hero").carrying.clear();
        }
        let boy_e = pinch_app.world().get::<Game>().expect("game").people.drawn(HERO).expect("boy");
        let uyai_e = pinch_app.world().get::<Game>().expect("game").people.drawn(UYAI).expect("uyai");
        let mut pinched = false;
        let mut flinched = false;
        let mut pinch_finished = false;
        let mut min_pelvis_x = f32::INFINITY;
        let mut base_pelvis_x = None;
        for _ in 0..560 {
            pinch_app.step_fixed();
            let world = pinch_app.world();
            let uyai_char = world.get_component::<Character>(uyai_e).expect("uyai");
            let boy_char = world.get_component::<Character>(boy_e).expect("boy");
            if uyai_char.motion() == Some("pinch") {
                if !pinched {
                    let boy_tf = *world.get_component::<Transform3d>(boy_e).expect("boy tf");
                    let uyai_tf = *world.get_component::<Transform3d>(uyai_e).expect("uyai tf");
                    let boy_in_uyai = uyai_tf.rotation.inverse() * (boy_tf.translation - uyai_tf.translation);
                    assert!(
                        (boy_in_uyai.x + PINCH_OFFSET_M).abs() < 0.015 && boy_in_uyai.z.abs() < 0.015,
                        "brother must be 408 mm to Uyai's right (-X): got {boy_in_uyai:?}"
                    );
                    assert!(
                        uyai_tf.rotation.angle_between(boy_tf.rotation) < 0.02,
                        "brother and Uyai must face the same way"
                    );
                    base_pelvis_x = boy_char.bone("pelvis").map(|b| b.translation.x);
                    pinched = true;
                }
                if boy_char.motion() == Some("flinch") {
                    flinched = true;
                    if let Some(pelvis) = boy_char.bone("pelvis") {
                        min_pelvis_x = min_pelvis_x.min(pelvis.translation.x);
                    }
                }
                if uyai_char.is_finished() {
                    pinch_finished = true;
                    break;
                }
            } else if pinched {
                // Returned to idle after completing `pinch` (didn't abort early on `flinch`).
                pinch_finished = true;
                break;
            }
        }
        assert!(pinched, "Uyai never entered pinch while her brother stood still beside her");
        assert!(flinched, "Boy never played flinch when Uyai's fingers closed");
        assert!(pinch_finished, "Uyai must complete pinch without stopping when boy flinches");
        if let Some(base_x) = base_pelvis_x {
            let shift_right = base_x - min_pelvis_x;
            println!("Boy flinch pelvis shift away from Uyai (-X): {:.1} mm", shift_right * 1000.0);
            assert!(
                shift_right > 0.015,
                "expected boy hips to jump away from Uyai (-X), got {:.1} mm",
                shift_right * 1000.0
            );
        }
        // Let the first look fade on its own, then walk away during the next one.
        for _ in 0..30 {
            pinch_app.step_fixed();
        }
        assert!(!pinch_app.world().get::<Game>().expect("game").people.boy.as_ref().expect("boy").looks_at_uyai());
        for _ in 0..1500 {
            pinch_app.step_fixed();
            let game = pinch_app.world().get::<Game>().expect("game");
            if game.people.is_uyai_pinching() && game.people.boy.as_ref().expect("boy").looks_at_uyai() {
                walk_away(&mut pinch_app, boy_e);
                return;
            }
        }
        panic!("missing second pinch after cooldown");
    }

    fn walk_away(app: &mut leptoskit_game::GameApp, boy_e: Entity) {
        use leptoskit_game::winit::keyboard::KeyCode;
        let game = app.world_mut().get_mut::<Game>().expect("game");
        game.camera.is_free = false;
        game.hands.press(KeyCode::KeyW, true);
        for _ in 0..3 {
            app.step_fixed();
        }
        let world = app.world();
        let people = &world.get::<Game>().expect("game").people;
        assert!(!people.is_uyai_pinching());
        assert!(!people.boy.as_ref().expect("boy").looks_at_uyai());
        assert_eq!(world.get_component::<Character>(boy_e).expect("boy").motion(), Some("walk"));
    }

    /// Captures full-size 1920x1080 engine stills of Uyai beside her brother at Mum's wall
    /// and through the pinch, recoil and turn in the yard.
    #[test]
    #[ignore = "needs sealed art, GPU, and RPG_OUT"]
    fn uyai_stills_at_wall_and_pinch() {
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
            // Settle TAA frames so edges and thin hairs converge cleanly.
            let start = std::time::Instant::now();
            let mut rgba = Vec::new();
            for _ in 0..12 {
                rgba = renderer.render_frame(world, None, w, h).expect("render");
            }
            println!("{file} mean render and readback {:.1} ms/frame", start.elapsed().as_secs_f64() * 1000.0 / 12.0);
            let img = image::RgbaImage::from_raw(w, h, rgba).expect("rgba");
            img.save(out.join(file)).expect("save");
            println!("wrote {}", out.join(file).display());
        };

        // Shot 1: Uyai seated against Mum's wall, beside her brother & Mum (`quest2-wall`).
        {
            let scenario = lib.scenario("quest2-wall").expect("wall");
            let rules = Rules::new(lib.content.clone(), scenario, Who::Hands);
            let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
            let mut app = app(rules, &place, &art, false, finish).expect("wall app");
            if let Some(settings) = app.world_mut().get_mut::<Render3dSettings>() {
                settings.post_process.anti_aliasing = AntiAliasing::OverTime;
            }
            // Stand her brother beside her (north-west of `under_the_paint`) so all three are clear side-by-side.
            {
                let game = app.world_mut().get_mut::<Game>().expect("game");
                let hero = game.rules.scenario.state.cast.get_mut(HERO).expect("hero");
                hero.at = rpg_core::Vec3::new(65.9, 116.25, 0.0);
                hero.look = Some(rpg_core::Heading::toward(UYAI));
            }
            for _ in 0..20 {
                app.step_fixed();
            }
            let (eye_e, uyai_pos, boy_pos, cam_dir) = {
                let g = app.world().get::<Game>().expect("game");
                let u = g.people.feet_of(UYAI).expect("uyai");
                let b = g.people.boy.as_ref().expect("boy").at;
                let dir = g.map_direction(rpg_core::Vec3::new(-1.0, -0.25, 0.0)).with_y(0.0).normalize();
                (g.eye_entity(), u, b, dir)
            };
            let mid = uyai_pos.lerp(boy_pos, 0.45) + Vec3::Y * 0.56;
            let from = mid + cam_dir * 2.55 + Vec3::Y * 0.24;
            shoot(&mut renderer, app.world_mut(), eye_e, from, mid, 40.2, "engine_uyai_wall_sit.png");
        }

        // Shot 2: Uyai standing & pointing beside her brother at Mum's painted wall (`quest2-palm` progressed to point).
        {
            let scenario = lib.scenario("quest2-palm").expect("palm");
            let careful = Player { picks: std::collections::BTreeSet::new(), style: Style::Careful };
            let rules = Rules::new(lib.content.clone(), scenario, Who::Player(careful));
            let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
            let mut app = app(rules, &place, &art, false, finish).expect("palm app");
            let uyai_e = app.world().get::<Game>().expect("game").people.drawn(UYAI).expect("uyai");
            let mut pointed = 0_u32;
            for _ in 0..4500 {
                app.step_fixed();
                if app.world().get_component::<Character>(uyai_e).expect("uyai").motion() == Some("point") {
                    pointed += 1;
                    // Capture ~1.2 s into `point` (arm extended, head looking back at her brother).
                    if pointed == 72 {
                        break;
                    }
                }
            }
            assert!(pointed >= 72, "Uyai never reached point in quest2-palm");
            let (eye_e, uyai_pos, boy_pos, cam_dir) = {
                let g = app.world().get::<Game>().expect("game");
                let u = g.people.feet_of(UYAI).expect("uyai");
                let b = g.people.boy.as_ref().expect("boy").at;
                let dir = g.map_direction(rpg_core::Vec3::new(-1.0, -0.18, 0.0)).with_y(0.0).normalize();
                (g.eye_entity(), u, b, dir)
            };
            let mid = uyai_pos.lerp(boy_pos, 0.5) + Vec3::Y * 0.72;
            let from = mid + cam_dir * 2.55 + Vec3::Y * 0.22;
            shoot(&mut renderer, app.world_mut(), eye_e, from, mid, 40.2, "engine_uyai_wall.png");
        }

        // Shot 3: Uyai pinching her brother's wrapper in Home's yard (`Stand` 408 mm to her `-X` right).
        {
            let scenario = lib.scenario("quest2-parcel").expect("parcel");
            let rules = Rules::new(lib.content, scenario, Who::Hands);
            let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
            let mut app = app(rules, &place, &art, false, finish).expect("pinch app");
            {
                let game = app.world_mut().get_mut::<Game>().expect("game");
                let hero_pos = rpg_core::Vec3::new(63.8, 114.5, 0.0);
                let uyai_pos = rpg_core::Vec3::new(64.4, 114.0, 0.0);
                let hero = game.rules.scenario.state.cast.get_mut(HERO).expect("hero");
                hero.at = hero_pos;
                hero.facing = rpg_core::Vec3::new(-1.0, 0.0, 0.0);
                hero.look = None;
                hero.still_ticks = 180;
                hero.carrying.clear();
                let uyai = game.rules.scenario.state.cast.get_mut(UYAI).expect("uyai");
                uyai.at = uyai_pos;
            }
            let uyai_e = app.world().get::<Game>().expect("game").people.drawn(UYAI).expect("uyai");
            let boy_e = app.world().get::<Game>().expect("game").people.drawn(HERO).expect("boy");
            let eye_e = app.world().get::<Game>().expect("game").eye_entity();
            let mut rest = None;
            let mut release = 0;
            let mut pinch_at = None;
            let mut blinked = false;
            // Keep the original review phases, then watch her leave from the same camera.
            let mut shots = [
                (0.30, "1_before"),
                (crate::boy::PINCH_CLOSES_PHASE, "closure"),
                (0.14, "peak"),
                (0.18, "2_flinch"),
                (0.37, "3_glance"),
                (0.51, "rebound"),
                (0.80, "settled"),
                (0.0, "post_release"),
            ]
            .into_iter()
            .peekable();
            for _ in 0..540 {
                app.step_fixed();
                let w = app.world();
                let uc = w.get_component::<Character>(uyai_e).expect("uyai");
                let bc = w.get_component::<Character>(boy_e).expect("boy");
                let uyai_tf = *w.get_component::<Transform3d>(uyai_e).expect("uyai tf");
                let boy_tf = *w.get_component::<Transform3d>(boy_e).expect("boy tf");
                if uc.motion() == Some("pinch") {
                    pinch_at = Some(uyai_tf.translation);
                    let wrist = |actor: &Character, tf: Transform3d, bone: &str| {
                        tf.translation + tf.rotation * actor.bone(bone).expect("wrist").translation
                    };
                    let gap = wrist(bc, boy_tf, "hand_l").distance(wrist(uc, uyai_tf, "hand_r"));
                    assert!(gap > 0.05, "wrists crossed at phase {} ({gap} m apart)", uc.phase());
                    if (crate::boy::PINCH_CLOSES_PHASE..0.50).contains(&uc.phase()) {
                        blinked |= bc.face("eyeBlink_L").expect("eyelid") > 0.6;
                    }
                } else if pinch_at.is_some() {
                    release += 1;
                } else {
                    continue;
                }
                if release > 0 || uc.phase() >= 0.50 {
                    for lid in ["eyeBlink_L", "eyeBlink_R"] {
                        assert!(bc.face(lid).expect("eyelid") < 0.05, "second blink during the glance");
                    }
                }
                let Some(&(phase, name)) = shots.peek() else { break };
                let ready = match name {
                    "post_release" => release == 12,
                    "1_before" | "closure" => uc.phase() >= phase,
                    _ => bc.motion() == Some("flinch") && bc.phase() >= phase,
                };
                if !ready {
                    continue;
                }
                shots.next();
                // Compare model-space head directions to his own Stand pose, including the live gaze.
                let head = bc.bone("Head").expect("head").rotation;
                let face = head * rest.get_or_insert(head).inverse() * Vec3::Z;
                let yaw = face.x.atan2(face.z).to_degrees();
                let pitch = face.y.asin().to_degrees();
                println!(
                    "pinch {name} uyai={:.3} boy={:?}@{:.3} head yaw={yaw:.1} pitch={pitch:.1}",
                    uc.phase(),
                    bc.motion(),
                    bc.phase()
                );
                match name {
                    "closure" => assert_eq!(bc.motion(), Some("Stand")),
                    "peak" | "2_flinch" => {
                        assert!(yaw.abs() < 10.0 && pitch > 5.0, "he should startle before turning");
                        let left = bc.bone("hand_l").expect("left wrist").translation;
                        let right = bc.bone("hand_r").expect("right wrist").translation;
                        assert!(left.y > right.y + 0.05, "only the left hand reaches up");
                    }
                    "3_glance" => assert!(yaw > 20.0 && pitch > -15.0, "he should turn without bowing"),
                    "post_release" => {
                        assert!(w.get::<Game>().expect("game").people.boy.as_ref().expect("boy").looks_at_uyai());
                        assert!(yaw > 60.0, "the glance should outlast her clip");
                    }
                    "settled" => assert!((60.0..90.0).contains(&yaw) && pitch < -10.0, "he should face his sister"),
                    _ => {}
                }
                let forward = (boy_tf.rotation * Vec3::Z).with_y(0.0).normalize();
                let left = (boy_tf.rotation * Vec3::X).with_y(0.0).normalize();
                let mid = pinch_at.expect("pinch position").lerp(boy_tf.translation, 0.5) + Vec3::Y * 0.68;
                let from = mid + forward * 2.05 + left * 0.32 + Vec3::Y * 0.14;
                shoot(&mut renderer, app.world_mut(), eye_e, from, mid, 38.0, &format!("engine_uyai_pinch_{name}.png"));
                if matches!(name, "closure" | "2_flinch") {
                    let grip = uyai_tf.translation.lerp(boy_tf.translation, 0.55) + Vec3::Y * 0.62;
                    let close_from = grip + forward * 0.82 + left * 0.18 + Vec3::Y * 0.06;
                    let file = if name == "closure" {
                        "engine_uyai_pinch_close.png"
                    } else {
                        "engine_uyai_pinch_close_late.png"
                    };
                    shoot(&mut renderer, app.world_mut(), eye_e, close_from, grip, 32.0, file);
                }
            }
            assert!(shots.peek().is_none(), "missing pinch shot {:?}", shots.peek());
            assert!(blinked, "missing startle blink");

            // Walking away must immediately break the lingering look.
            walk_away(&mut app, boy_e);
        }
    }
}
