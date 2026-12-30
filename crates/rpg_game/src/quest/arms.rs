//! Both palms must agree on one object. A generic reach can put both elbows
//! inside the chest. Bake the two arm chains once, with the elbows outside
//! the wrapper, then let the chest carry them as he turns, runs and breathes.

use std::path::Path;

use leptoskit_game::glam::{Mat4, Quat, Vec3};
use leptoskit_game::{Body, Motion, Motions};
use rpg_core::HERO;

use super::{Catalog, Grip, shapes};
use crate::people::{DAD, MUM};

pub(super) const MEAL: &str = "support_parcel";
pub(super) const OFFER: &str = "offer_parcel";
pub(super) const FISH: &str = "hold_fish";
pub(super) const FISH_SEATED: &str = "offer_fish_seated";
pub(super) const SHY_LEAF: &str = "support_shy_leaf";

pub(crate) fn layers(
    art: &Path,
    file: &str,
    who: &str,
    body: &Body,
    mover: &Body,
    mut motions: Motions,
) -> Result<Motions, String> {
    let grips = Catalog::read(art)?.grips;
    let specs: Vec<(&str, &[Grip], Vec3)> = match who {
        HERO => vec![
            (MEAL, &grips.boy.parcel, Vec3::new(0., 0.81, 0.245)),
            (OFFER, &grips.boy.parcel, Vec3::new(0., 0.84, 0.42)),
            (FISH, &grips.boy.fish, Vec3::new(-0.14, 0.85, 0.27)),
            (SHY_LEAF, &grips.boy.shy_leaf, Vec3::new(0., 0.83, 0.265)),
        ],
        DAD => vec![
            (MEAL, &grips.dad.parcel, Vec3::new(-0.16, 1.09, 0.36)),
            (FISH, &grips.dad.fish, Vec3::new(-0.16, 1.12, 0.46)),
            (FISH_SEATED, &grips.dad.fish, Vec3::new(-0.24, 1.16, 0.48)),
        ],
        MUM => vec![(MEAL, &grips.mum.parcel, Vec3::new(0., 1.05, 0.36))],
        _ => return Ok(motions),
    };
    let mut poses = Vec::with_capacity(specs.len());
    for (name, hold, place) in specs {
        let flat_thumb = who == DAD && name == MEAL;
        poses.push((name.to_owned(), support(body, hold, place, flat_thumb)?));
    }
    let parts: Vec<_> = body.model().parts().collect();
    for (_, turns) in &mut poses {
        for (i, _) in turns {
            let name = parts[*i].name;
            *i = mover.model().parts().position(|p| p.name == name).ok_or_else(|| format!("missing {name}"))?;
        }
    }
    let file = shapes::arms(art, file, &poses)?;
    let actor = Body::new(&file).map_err(|e| e.to_string())?;
    for (name, _) in poses.drain(..) {
        motions = motions.with(&actor, &Motion::new(name)).map_err(|e| e.to_string())?;
    }
    Ok(motions)
}

fn support(body: &Body, grips: &[Grip], place: Vec3, flat_thumb: bool) -> Result<Vec<(usize, Quat)>, String> {
    let model = body.model();
    let parts: Vec<_> = model.parts().collect();
    let bind = model.bind_pose();
    let frame = |index: usize| {
        std::iter::successors(Some(index), |&i| parts[i].parent)
            .fold(Mat4::IDENTITY, |m, i| bind[i].to_matrix() * m)
            .to_scale_rotation_translation()
    };
    let parent = |i: usize| parts[i].parent.ok_or("missing arm joint");
    let mut turns = Vec::new();
    for grip in grips {
        let hand = parts.iter().position(|p| p.name == grip.joint).ok_or("missing wrist")?;
        let lower = parent(hand)?;
        let upper = parent(lower)?;
        let collar = parent(upper)?;
        let (_, base, rest) = frame(upper);
        let (_, base_collar, centre) = frame(collar);
        let forward = Quat::from_rotation_y(-rest.x.signum() * 0.10);
        let shoulder = centre + forward * (rest - centre);
        let clavicle = forward * base_collar;
        let (_, fore, elbow) = frame(lower);
        let (_, _, end) = frame(hand);
        let palm = Quat::from_rotation_y(std::f32::consts::PI) * Quat::from_array(grip.rotation_xyzw).inverse();
        let wrist = place - palm * Vec3::from(grip.translation);
        let (a, b) = (rest.distance(elbow), elbow.distance(end));
        let distance = shoulder.distance(wrist);
        let line = (wrist - shoulder).normalize();
        let out = Vec3::new(shoulder.x.signum() * 0.75, -1., -0.96).reject_from_normalized(line).normalize();
        let along = (a * a - b * b + distance * distance) / (2. * distance);
        let bend = shoulder + line * along + out * (a * a - along * along).max(0.).sqrt();
        let upper_turn = Quat::from_rotation_arc((elbow - rest).normalize(), (bend - shoulder).normalize()) * base;
        let fore_turn = Quat::from_rotation_arc((end - elbow).normalize(), (wrist - bend).normalize()) * fore;
        turns.extend([
            (collar, frame(parent(collar)?).1.inverse() * clavicle),
            (upper, clavicle.inverse() * upper_turn),
            (lower, upper_turn.inverse() * fore_turn),
            (hand, fore_turn.inverse() * palm),
        ]);
        // Keep the fingers close to the fitted, open bind pose even during a fist or a run.
        for (i, part) in parts.iter().enumerate() {
            if std::iter::successors(part.parent, |&p| parts[p].parent).any(|p| p == hand) {
                let local = frame(parent(i)?).1.inverse() * frame(hand).1 * palm.inverse();
                let side = rest.x.signum();
                let (finger, joint) = part.name.split_once('_').unwrap_or(("", ""));
                let (curl, bring) = if finger == "thumb" {
                    if flat_thumb {
                        if joint.starts_with("01") { (-0.42, -0.18) } else { (-0.18, -0.12) }
                    } else if joint.starts_with("01") {
                        (0.14, 0.09)
                    } else {
                        (0.10, -0.24)
                    }
                } else if joint.starts_with("01") {
                    let close = match finger {
                        "index" => 0.04,
                        "middle" => 0.08,
                        "ring" => 0.21,
                        "pinky" => 0.235,
                        _ => 0.,
                    };
                    (0.03, close)
                } else if joint.starts_with("02") {
                    (0.15, 0.)
                } else {
                    (0.27, 0.)
                };
                let turn = Quat::from_rotation_y(side * bring) * Quat::from_rotation_x(-curl);
                turns.push((i, local * turn * local.inverse() * bind[i].rotation));
            }
        }
    }
    Ok(turns)
}
