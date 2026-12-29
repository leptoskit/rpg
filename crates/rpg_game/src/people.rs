//! Puts models where the rules say people are.

use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::{
    Body, Character, Component, Cue, Entity, GameApp, Gaze, Mesh3d, Motion, Motions, Transform3d, World,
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
    /// The file `walk` is in, if it is not the model's own.
    walk_from: Option<&'static str>,
}

/// A clip, and which seconds of it. All of it without them.
#[derive(Clone, Copy)]
struct Clip(&'static str, Option<(f32, f32)>);

/// The movements that everyone of a size shares: clips without a model, beside the art folder.
const CHILD: &str = "../motion/child.glb";

const WALKERS: [Walks; 2] = [
    Walks {
        who: HERO,
        file: "boy-real/fit07/boy_L0.glb",
        stand: Clip("Stand", None),
        walk: Clip("walk", None),
        walk_from: Some(CHILD),
    },
    // His one clip is a whole take: he walks, stops and turns. He stands with his feet together as it starts, and later
    // goes two steps straight ahead.
    Walks {
        who: DAD,
        file: "dad-real/dad_L0.glb",
        stand: Clip("Walk", Some((0.0, 0.3))),
        walk: Clip("Walk", Some((5.1667, 6.3667))),
        walk_from: None,
    },
];

/// Dad, carving, and the hand that has the knife.
const SITTER: &str = "dad-real/dad_seated_L0.glb";
const KNIFE_HAND: &str = "hand_r";

/// The spot where Dad sits, the node his seated model hangs from, and how close to the spot he is when he is on it.
const SEAT: &str = "dad_seat";
const SEAT_NODE: &str = "seat_dad";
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
        let failed = |error: &dyn std::fmt::Display| format!("{SITTER}: {error}");
        let body = Arc::new(Body::new(&seated).map_err(|error| failed(&error))?);
        let carve = Motion::new("carve").clip("Carve");
        let motions = Arc::new(Motions::new().with(&body, &carve).map_err(|error| failed(&error))?);
        let carver = Character::new(&body, &motions).playing("carve");
        let (_, turn, at) = place.node(SEAT_NODE)?.to_scale_rotation_translation();
        let mut seat = Transform3d::from_translation(at);
        seat.rotation = turn;
        let seated = world.spawn((seat, Mesh3d::new(seated), carver));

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

    /// Whoever is drawn as `who` now.
    pub(crate) fn drawn(&self, who: &str) -> Option<Entity> {
        let on_feet = || self.walkers.iter().find(|walker| walker.who == who).map(|walker| walker.entity);
        self.seated.filter(|_| who == DAD && self.is_seated).or_else(on_feet)
    }

    /// Has somebody look at something, or wherever they like. Dad's hands stay with the paddle he carves.
    pub(crate) fn look(&self, world: &mut World, who: &str, gaze: Option<Gaze>) {
        let holds_on = who == DAD && self.is_seated;
        let Some(entity) = self.drawn(who) else { return };

        if let Some(character) = world.get_component_mut::<Character>(entity) {
            match gaze {
                Some(gaze) if holds_on => character.look_at(gaze.chest(0.0)),
                Some(gaze) => character.look_at(gaze),
                None => character.look_freely(),
            }
        }
    }

    /// What Dad does with his knife.
    pub(crate) fn work(&self) -> Option<Gaze> {
        self.seated.filter(|_| self.is_seated).map(|dad| Gaze::at_bone(dad, KNIFE_HAND))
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
    fn read(&self, art: &Path) -> Result<Read, String> {
        let walk = self.walk_from.is_none().then_some(self.walk.0);
        let (model, body) = labelled(&art.join(self.file), walk)?;
        let from = self.walk_from.map(|file| labelled(&art.join(file), Some(self.walk.0))).transpose()?;
        let walker = from.as_ref().map_or(&body, |(_, body)| body);
        let mut motions = Motions::new();

        for (name, Clip(clip, part), body) in [("stand", self.stand, &body), ("walk", self.walk, walker)] {
            let motion = Motion::new(name).clip(clip);
            let motion = if let Some((from, to)) = part { motion.between(from, to) } else { motion };
            motions = motions.with(body, &motion).map_err(|error| format!("{}: {name}: {error}", self.file))?;
        }

        Ok((model, body, Arc::new(motions)))
    }
}

/// A model and its bones. When the feet are on the ground in `walk` is worked out here if the file doesn't say.
fn labelled(path: &Path, walk: Option<&str>) -> Result<(Arc<Asset>, Arc<Body>), String> {
    let failed = |error: &dyn std::fmt::Display| format!("{}: {error}", path.display());
    let file = std::fs::read(path).map_err(|error| failed(&error))?;
    let read = |file: &[u8]| {
        let model = Arc::new(Asset::from_slice(file).map_err(|error| failed(&error))?);
        let body = Arc::new(Body::new(&model).map_err(|error| failed(&error))?);
        Ok::<_, String>((model, body))
    };
    let (model, body) = read(&file)?;

    match walk.filter(|walk| model.clip_labels(walk).is_empty()) {
        Some(walk) => {
            let contacts = body.find_contacts(walk).map_err(|error| failed(&error))?;
            read(&Asset::label_clip(&file, walk, &contacts).map_err(|error| failed(&error))?)
        }
        None => Ok((model, body)),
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
