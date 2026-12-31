//! Dad keeps the same body on and off the log. The work plays to its end before he can leave.

use std::path::Path;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::{Character, Cue, Entity, GameApp, Gaze, Hand, Mesh3d, Stage, Touch, Transform3d, World};
use rpg_look::{Place, read_model};
use serde::Deserialize;

use crate::people::put;

const START: f32 = 1.5;
const END: f32 = 7.5;
const LENGTH: f32 = 9.0;
const BLEND: f32 = 0.2;
// Allow for adding fixed steps in single precision at each end of the loop.
const EPSILON: f32 = 0.0001;

pub(crate) fn seat(place: &Place) -> Result<Transform3d, String> {
    let (_, rotation, at) = place.node("seat_dad")?.to_scale_rotation_translation();
    Ok(Transform3d { translation: at + rotation * Vec3::NEG_Z * 0.064, rotation, ..Transform3d::IDENTITY })
}

/// Keep the seat until the very last frame of getting up, even when the rules have set off already.
/// When `carve` drops while seated, finish the stroke and release the tools onto the log before sitting free.
pub(crate) fn sit(character: &mut Character, wanted: bool, carve: bool) -> bool {
    let done = character.is_finished();
    let cue = match character.motion() {
        Some("sit_down") if done => Cue::new(if wanted { if carve { "carve" } else { "sit" } } else { "get_up" }),
        Some("carve") if done => Cue::new(if wanted { "sit" } else { "get_up" }),
        Some("carve") if wanted && carve && (END - EPSILON..END + EPSILON).contains(&time(character)) => {
            Cue::new("carve").again().from(START / LENGTH)
        }
        Some("sit") if !wanted => Cue::new("get_up"),
        Some("sit") if carve => Cue::new("carve"),
        Some("get_up") if done => return false,
        Some("sit_down" | "carve" | "sit" | "get_up") => return true,
        _ if wanted => Cue::new("sit_down"),
        _ => return false,
    };
    character.play(cue.over(BLEND));
    true
}

fn time(character: &Character) -> f32 {
    character.phase() * LENGTH
}

/// The pause authored in carve.extras.glance. Give the head time to settle back before the next cut.
pub(crate) fn pauses(actor: &Character) -> bool {
    actor.motion() == Some("carve") && (4.4..5.6).contains(&time(actor))
}

/// Both hands stay on their authored tracks. Only the neck and eyes follow the visitor.
pub(crate) fn look(actor: &mut Character, seat: Transform3d, visitor: Option<Vec3>) {
    let working = actor.motion() == Some("carve");
    let smile = if visitor.is_some() { 1.0 } else { 0.0 };
    let down = if working && visitor.is_none() { 0.34 } else { 0.0 };
    for (left, right, weight) in [
        ("eyeLookDown_L", "eyeLookDown_R", down),
        ("mouthSmile_L", "mouthSmile_R", 0.35 * smile),
        ("cheekSquint_L", "cheekSquint_R", 0.24 * smile),
        ("eyeSquint_L", "eyeSquint_R", 0.16 * smile),
    ] {
        for shape in [left, right] {
            actor.set_face(shape, weight, BLEND);
        }
    }
    actor.set_face("mouthClose", 0.12 * smile, BLEND);
    if let Some(target) = visitor
        && let Some(head) = actor.bone("Head")
    {
        let eyes = head.translation + head.rotation * Vec3::new(0.0, 0.08, 0.066);
        let way = seat.rotation.inverse() * (target - seat.translation) - eyes;
        let turn = way.x.atan2(way.z).clamp(-70_f32.to_radians(), 70_f32.to_radians());
        let pitch = way.y.atan2(way.with_y(0.0).length());
        // The keyed head is down towards the paddle. Limit the upward request relative to that angle.
        let keyed = (Vec3::new(0.0, 0.72, 0.54) - eyes).normalize_or_zero().y.asin() + 17_f32.to_radians();
        let lift = (pitch - keyed).clamp(0.0, 40_f32.to_radians());
        let aim = Quat::from_rotation_y(turn) * Quat::from_rotation_x(-keyed - lift) * Vec3::Z;
        actor.look_at(Gaze::at(seat.translation + seat.rotation * (eyes + aim * way.length())).chest(0.0));
    } else {
        actor.look_freely();
    }
}

#[derive(Deserialize)]
struct Grip {
    hand: String,
    offset: [f32; 3],
    take: Rest,
    release: Rest,
}

#[derive(Deserialize)]
struct Rest {
    translation: [f32; 3],
    rotation: [f32; 4],
}

// In the quiet ends of the clip the hands are empty. Give each tool a place on
// the log to return to, with the long end of the paddle down on the sand.
const PADDLE: Vec3 = Vec3::new(0.35, 0.43, 0.10);
const KNIFE: Vec3 = Vec3::new(-0.37, 0.43, 0.07);

fn lift(seconds: f32) -> f32 {
    let t = ((seconds.min(LENGTH - seconds) - 0.4) / (START - 0.4)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

fn raised(log: Vec3, lap: Vec3, t: f32) -> Vec3 {
    log.lerp(lap, t) + Vec3::Y * (0.40 * t * (1.0 - t))
}

impl Grip {
    fn at(&self, character: &Character) -> Option<Transform3d> {
        let seconds = if character.motion() == Some("carve") { time(character) } else { 0.0 };
        if (START - EPSILON..END - EPSILON).contains(&seconds) {
            let wrist = character.bone(&self.hand)?;
            return Some(Transform3d {
                translation: wrist.translation + wrist.rotation * Vec3::from(self.offset),
                rotation: wrist.rotation,
                ..Transform3d::IDENTITY
            });
        }
        let rest = if seconds < START { &self.take } else { &self.release };
        let (log, turn) = if self.hand == "hand_l" {
            (PADDLE, Quat::from_rotation_x(0.29) * Quat::from_rotation_y(1.67))
        } else {
            (KNIFE, Quat::from_rotation_z(0.28))
        };
        let t = lift(seconds);
        Some(Transform3d {
            translation: raised(log, rest.translation.into(), t),
            rotation: turn.slerp(Quat::IDENTITY, t) * Quat::from_array(rest.rotation),
            ..Transform3d::IDENTITY
        })
    }
}

/// Sample the *current* wrists after the character system. The renderer interpolates the tools and hands together.
pub(crate) fn tools(app: &mut GameApp, folder: &Path, dad: Entity, seat: Transform3d) -> Result<(), String> {
    #[derive(Deserialize)]
    struct Grips {
        paddle: Grip,
        knife: Grip,
    }
    let path = folder.join("grips.json");
    let bytes = std::fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    let grips: Grips = serde_json::from_slice(&bytes).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut tools = Vec::new();
    for (name, grip) in [("paddle", grips.paddle), ("knife", grips.knife)] {
        if app.world().get_component::<Character>(dad).and_then(|c| c.bone(&grip.hand)).is_none() {
            return Err(format!("{name}: no bone {}", grip.hand));
        }
        let mesh = Mesh3d::new(read_model(&folder.join(format!("{name}.glb")))?);
        tools.push((app.world_mut().spawn((Transform3d::IDENTITY, mesh)), grip));
    }
    app.add_fn(Stage::FixedPostUpdate, "carving tools", move |world: &mut World| {
        for (entity, grip) in &tools {
            let Some(actor) = world.get_component_mut::<Character>(dad) else { return };
            let Some(at) = grip.at(actor) else { continue };
            let translation = seat.translation + seat.rotation * at.translation;
            // The grip on the log is a point in space. Reach for it until the
            // keyed wrist takes over, and let the same arm ease back on release.
            if actor.motion() == Some("carve") {
                let hand = if grip.hand == "hand_l" { Hand::Left } else { Hand::Right };
                let seconds = time(actor);
                if seconds.min(LENGTH - seconds) < 1.05 && seconds < LENGTH - 0.35 {
                    actor.reach_for(hand, Touch::at(translation).grip(0.015).over(0.33));
                } else {
                    actor.let_go(hand);
                }
            }
            let rotation = seat.rotation * at.rotation;
            put(world, *entity, Transform3d { translation, rotation, ..Transform3d::IDENTITY });
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::people::WALKERS;

    #[test]
    #[ignore = "needs Dad's shipping model and clips"]
    fn he_finishes_the_stroke_and_releases_before_getting_up() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let (model, body, motions) = WALKERS[1].read(&art).expect("Dad");
        let mut app = GameApp::new();
        app.add_plugin(leptoskit_game::CharacterPlugin);
        let dad = app.world_mut().spawn((
            Transform3d::IDENTITY,
            Mesh3d::new(model),
            Character::new(&body, &motions).playing("idle"),
        ));
        let folder = art.join(crate::people::ADULT_CARVE);
        tools(&mut app, folder.parent().expect("folder"), dad, Transform3d::IDENTITY).expect("tools");
        let mut positions = std::collections::HashMap::<Entity, Transform3d>::new();
        let mut last = 0.0;
        let mut loops = 0;
        let mut motions = Vec::new();
        for _ in 0..1500 {
            let actor = app.world_mut().get_component_mut::<Character>(dad).expect("one actor");
            if !sit(actor, loops < 1, true) {
                break;
            }
            let motion = actor.motion().expect("playing");
            if motions.last().map(String::as_str) != Some(motion) {
                motions.push(motion.to_owned());
            }
            if motion == "carve" {
                let now = time(actor);
                if now < last {
                    assert!((now - START).abs() < EPSILON);
                    assert!((last + 1.0 / 60.0 - END).abs() < EPSILON);
                    loops += 1;
                }
                last = now;
            }
            app.step_fixed();
            app.world().for_each_read::<(Entity, &Transform3d, &Mesh3d)>(|(id, at, mesh)| {
                if id == dad {
                    return;
                }
                assert!(mesh.visible);
                if let Some(old) = positions.insert(id, *at) {
                    let distance = at.translation.distance(old.translation);
                    let angle = at.rotation.angle_between(old.rotation);
                    assert!(distance < 0.04 && angle < 0.12, "tool jumped {distance} m, {angle} rad at {last}");
                }
            });
        }
        assert_eq!(positions.len(), 2);
        assert_eq!(loops, 1);
        assert!(last > LENGTH - 0.02);
        assert_eq!(motions, ["sit_down", "carve", "get_up"]);
    }
}
