//! Dad keeps the same body on and off the log. The work plays to its end before he can leave.

use std::path::Path;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::{Character, Cue, Entity, GameApp, Gaze, Mesh3d, Stage, Transform3d, World};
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
pub(crate) fn sit(character: &mut Character, wanted: bool) -> bool {
    let done = character.is_finished();
    let cue = match character.motion() {
        Some("sit_down") if done => Cue::new(if wanted { "carve" } else { "get_up" }),
        Some("carve") if done => Cue::new("get_up"),
        Some("carve") if wanted && (END - EPSILON..END + EPSILON).contains(&time(character)) => {
            Cue::new("carve").again().from(START / LENGTH)
        }
        Some("get_up") if done => return false,
        Some("sit_down" | "carve" | "get_up") => return true,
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

impl Grip {
    fn at(&self, character: &Character) -> Option<Transform3d> {
        let seconds = time(character);
        if (START - EPSILON..END - EPSILON).contains(&seconds) {
            let wrist = character.bone(&self.hand)?;
            return Some(Transform3d {
                translation: wrist.translation + wrist.rotation * Vec3::from(self.offset),
                rotation: wrist.rotation,
                ..Transform3d::IDENTITY
            });
        }
        let rest = if seconds < START { &self.take } else { &self.release };
        Some(Transform3d {
            translation: rest.translation.into(),
            rotation: Quat::from_array(rest.rotation),
            ..Transform3d::IDENTITY
        })
    }
}

/// Sample the *current* wrists after the character system. The renderer interpolates the tools and hands together.
pub(crate) fn tools(app: &mut GameApp, folder: &Path, dad: Entity) -> Result<(), String> {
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
        let mut mesh = Mesh3d::new(read_model(&folder.join(format!("{name}.glb")))?);
        mesh.visible = false;
        tools.push((app.world_mut().spawn((Transform3d::IDENTITY, mesh)), grip));
    }
    app.add_fn(Stage::FixedPostUpdate, "carving tools", move |world: &mut World| {
        let Some(&place) = world.get_component::<Transform3d>(dad) else { return };
        for (entity, grip) in &tools {
            let at =
                world.get_component::<Character>(dad).filter(|c| c.motion() == Some("carve")).and_then(|c| grip.at(c));
            crate::people::show(world, *entity, at.is_some());
            if let Some(at) = at {
                put(
                    world,
                    *entity,
                    Transform3d {
                        translation: place.translation + place.rotation * at.translation,
                        rotation: place.rotation * at.rotation,
                        ..Transform3d::IDENTITY
                    },
                );
            }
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
        let mut last = 0.0;
        let mut loops = 0;
        let mut motions = Vec::new();
        for _ in 0..1500 {
            let actor = app.world_mut().get_component_mut::<Character>(dad).expect("one actor");
            if !sit(actor, loops < 1) {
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
        }
        assert_eq!(loops, 1);
        assert!(last > LENGTH - 0.02);
        assert_eq!(motions, ["sit_down", "carve", "get_up"]);
    }
}
