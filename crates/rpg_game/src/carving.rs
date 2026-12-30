//! Dad keeps the same body on and off the log. The work plays to its end before he can leave.

use std::path::Path;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::{Character, Cue, Entity, GameApp, Mesh3d, Stage, Transform3d, World};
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
