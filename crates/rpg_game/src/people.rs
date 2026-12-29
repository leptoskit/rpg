//! Puts models where the rules say people are.

use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{Asset, Play};
use leptoskit_game::{
    Animation3d, Body, Character, Component, Cue, Entity, GameApp, Mesh3d, Motion, Motions, Transform3d, World,
};
use rpg_core::HERO;
use rpg_look::{Place, read_model};

use crate::camera::{turn_between, yaw_of};
use crate::ground::Ground;
use crate::map::Map;
use crate::rules::Rules;

pub(crate) const DAD: &str = "dad";

/// A model of somebody on their feet, and the clips in it.
struct Walks {
    who: &'static str,
    /// In the art folder. The next export is a new name here.
    file: &'static str,
    stand: Clip,
    walk: Clip,
}

/// A clip, and which seconds of it. All of it without them.
#[derive(Clone, Copy)]
struct Clip(&'static str, Option<(f32, f32)>);

const WALKERS: [Walks; 2] = [
    Walks {
        who: HERO,
        file: "boy-real/fit03/boy_contacts_L0.glb",
        stand: Clip("Stand", None),
        walk: Clip("Walk", None),
    },
    // His one clip is a whole take: he walks, stops and turns. He stands with his feet together as it starts, and later
    // goes two steps straight ahead.
    Walks {
        who: DAD,
        file: "dad-real/dad_L0.glb",
        stand: Clip("Walk", Some((0.0, 0.3))),
        walk: Clip("Walk", Some((5.1667, 6.3667))),
    },
];

/// Dad, carving.
const SITTER: &str = "dad-real/dad_seated_L0.glb";

/// The spot where Dad sits, the node his seated model hangs from, and how close to the spot he is when he is on it.
const SEAT: &str = "dad_seat";
const SEAT_NODE: &str = "dad_carve";
const ON_SEAT: f64 = 0.3;

/// How high Dad's hair is, on his feet and on his seat, in metres.
const STANDS_TALL: f32 = 1.85;
const SEATED: f32 = 1.4;

/// Slower than this, in metres a second, he is standing.
const STANDS: f32 = 0.15;

/// How quickly a person turns to face another way, and how quickly their feet take a bump in the ground.
const TURNS: f32 = 9.0;
const RISES: f32 = 30.0;

/// Somebody on their feet.
struct Walker {
    who: &'static str,
    entity: Entity,
    at: Vec3,
    yaw: f32,
}

pub(crate) struct People {
    walkers: Vec<Walker>,
    /// Dad, carving.
    seated: Option<Entity>,
    /// Whether he is.
    pub(crate) is_seated: bool,
}

impl People {
    /// Nobody to draw.
    #[cfg(test)]
    pub(crate) fn none() -> Self {
        Self { walkers: Vec::new(), seated: None, is_seated: false }
    }

    /// Reads the models from the art folder, and stands everyone where they are.
    pub(crate) fn new(
        app: &mut GameApp,
        art: &Path,
        place: &Place,
        rules: &Rules,
        map: &Map,
        ground: &mut Ground,
    ) -> Result<Self, String> {
        let mut walkers = Vec::new();

        for walks in &WALKERS {
            let (model, body, motions) = walks.read(art)?;
            let character = Character::new(&body, &motions).playing("stand");
            let entity = app.world_mut().spawn((Transform3d::IDENTITY, Mesh3d::new(model), character));
            walkers.push(Walker { who: walks.who, entity, at: Vec3::NAN, yaw: f32::NAN });
        }

        let world = app.world_mut();
        let seated = read_model(&art.join(SITTER))?;
        let (_, turn, at) = place.node(SEAT_NODE)?.to_scale_rotation_translation();
        let mut seat = Transform3d::from_translation(at);
        seat.rotation = turn;
        let seated = world.spawn((seat, Mesh3d::new(seated), Animation3d(Play::new("Carve"))));

        let mut people = Self { walkers, seated: Some(seated), is_seated: false };
        people.follow(world, rules, map, ground, 1.0);
        Ok(people)
    }

    /// Moves everyone to where the rules have them now.
    pub(crate) fn follow(&mut self, world: &mut World, rules: &Rules, map: &Map, ground: &mut Ground, seconds: f32) {
        self.is_seated = self.seated.is_some() && sits(rules);

        for walker in &mut self.walkers {
            let Some(person) = rules.scenario.state.cast.get(walker.who) else { continue };
            let before = walker.at;
            walker.at = stand(map, ground, person.at, before.y, seconds);
            ground.lay(world, walker.at);
            let yaw = yaw_of(map.direction(person.facing));
            let turned = walker.yaw + turn_between(walker.yaw, yaw) * (1.0 - (-TURNS * seconds).exp());
            walker.yaw = if turned.is_finite() { turned } else { yaw };

            let mut place = Transform3d::from_translation(walker.at);
            // A model faces the other way from a camera.
            place.rotation = Quat::from_rotation_y(walker.yaw + std::f32::consts::PI);
            put(world, walker.entity, place);

            let speed = (walker.at - before).with_y(0.0).length() / seconds;

            if let Some(character) = world.get_component_mut::<Character>(walker.entity) {
                character.play(Cue::new(if speed > STANDS { "walk" } else { "stand" }).over(0.25));
            }

            if walker.who == DAD {
                show(world, walker.entity, !self.is_seated);
            }
        }

        if let Some(seated) = self.seated {
            show(world, seated, self.is_seated);
        }
    }

    /// Where everyone but the boy is, for the camera to keep out of.
    pub(crate) fn others(&self) -> impl Iterator<Item = Vec3> {
        self.walkers.iter().filter(|walker| walker.who != HERO).map(|walker| walker.at)
    }

    /// The top of somebody's head.
    pub(crate) fn head_of(&self, who: &str) -> Option<Vec3> {
        let walker = self.walkers.iter().find(|walker| walker.who == who)?;
        let high = if who == DAD && self.is_seated { SEATED } else { STANDS_TALL };
        Some(walker.at + Vec3::Y * high)
    }

    /// How far each foot that stands has slid, left then right, in metres, for everyone on their feet.
    pub(crate) fn slides(&self, world: &World) -> Vec<(&'static str, [f32; 2])> {
        let slide = |walker: &Walker| {
            let feet = world.get_component::<Character>(walker.entity)?.feet()?;
            Some((walker.who, feet.map(|foot| foot.slide)))
        };
        self.walkers.iter().filter_map(slide).collect()
    }

    /// Hides the boy when the camera is where his head is.
    pub(crate) fn show_boy(&self, world: &mut World, is_shown: bool) {
        if let Some(boy) = self.walkers.iter().find(|walker| walker.who == HERO) {
            show(world, boy.entity, is_shown);
        }
    }
}

/// A person's file, read: the model, its bones, and how it moves.
type Read = (Arc<Asset>, Arc<Body>, Arc<Motions>);

impl Walks {
    /// When its feet are on the ground is worked out here if the file doesn't say.
    fn read(&self, art: &Path) -> Result<Read, String> {
        let path = art.join(self.file);
        let failed = |error: &dyn std::fmt::Display| format!("{}: {error}", path.display());
        let file = std::fs::read(&path).map_err(|error| failed(&error))?;
        let plain = Arc::new(Asset::from_slice(&file).map_err(|error| failed(&error))?);
        let body = Body::new(&plain).map_err(|error| failed(&error))?;
        let bare = plain.clip_labels(self.walk.0).is_empty();
        let (model, body) = if bare {
            let contacts = body.find_contacts(self.walk.0).map_err(|error| failed(&error))?;
            let file = Asset::label_clip(&file, self.walk.0, &contacts).map_err(|error| failed(&error))?;
            let model = Arc::new(Asset::from_slice(&file).map_err(|error| failed(&error))?);
            let body = Body::new(&model).map_err(|error| failed(&error))?;
            (model, body)
        } else {
            (plain, body)
        };
        let body = Arc::new(body);
        let mut motions = Motions::new();

        for (name, Clip(clip, part)) in [("stand", self.stand), ("walk", self.walk)] {
            let motion = Motion::new(name).clip(clip);
            let motion = if let Some((from, to)) = part { motion.between(from, to) } else { motion };
            motions = motions.with(&body, &motion).map_err(|error| failed(&error))?;
        }

        Ok((model, body, Arc::new(motions)))
    }
}

/// Whether Dad is on his seat, and not on his way from it.
fn sits(rules: &Rules) -> bool {
    let seat = rules.content.place(&rules.scenario.state).spots.get(SEAT);
    let dad = rules.scenario.state.cast.get(DAD);
    seat.zip(dad).is_some_and(|(seat, dad)| dad.going.is_none() && dad.at.distance(seat.at) <= ON_SEAT)
}

fn show(world: &mut World, entity: Entity, is_shown: bool) {
    let is_new = world.get_component::<Mesh3d>(entity).is_some_and(|mesh| mesh.visible != is_shown);

    if is_new && let Some(mesh) = world.get_component_mut::<Mesh3d>(entity) {
        mesh.visible = is_shown;
    }
}

/// Changes a component only if it is another: the engine draws again what was written to, even with the same.
pub(crate) fn put<T: Component + PartialEq>(world: &mut World, entity: Entity, new: T) {
    if world.get_component::<T>(entity).is_some_and(|old| *old != new)
        && let Some(old) = world.get_component_mut(entity)
    {
        *old = new;
    }
}

/// Where somebody at a point on the map has their feet. The map is flat, so the height comes from the model, and
/// where the model ends they go on at the height they had.
pub(crate) fn stand(map: &Map, ground: &Ground, at: rpg_core::Vec3, height: f32, seconds: f32) -> Vec3 {
    let at = map.point(at);
    let height = if height.is_finite() { height } else { ground.floor(at).unwrap_or(0.0) + at.y };
    let floor = ground.floor(at).map_or(height, |floor| floor + at.y);
    at.with_y(floor + (height - floor) * (-RISES * seconds).exp())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// In Dad's take he walks toward one side of the model. The engine has to turn that to the way the model faces, or he
    /// would go sideways.
    #[test]
    #[ignore = "it needs the models in out/art"]
    fn two_steps_go_straight_ahead_at_a_walk() {
        const PARTS: u16 = 120;
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let art = art.expect("there is an art folder");

        for walks in &WALKERS {
            let (_, body, motions) = walks.read(&art).expect("it can walk");
            let long = motions.duration("walk").expect("it is there");
            let (mut gone, mut turned) = (Vec3::ZERO, 0.0);

            for part in 0..PARTS {
                let cue = Cue::new("walk").from(f32::from(part) / f32::from(PARTS));
                let stride = Character::new(&body, &motions).playing(cue).stride(long / f32::from(PARTS));
                gone += stride.travel;
                turned += stride.turn;
            }

            println!("{}: {gone} m and {:.1} degrees in {long} s", walks.who, turned.to_degrees());
            assert!(gone.normalize().z > 0.99, "{gone}");
            assert!((0.6..1.6).contains(&(gone.z / long)), "{} m/s", gone.z / long);
            assert!(turned.abs() < 0.1, "{turned}");
        }
    }
}
