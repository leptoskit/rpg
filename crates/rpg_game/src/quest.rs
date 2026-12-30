//! Things the story puts in hands. The rules own the items and the quest steps.
//! The picture can take a little longer to get from one person's hands to another's.

pub(crate) mod arms;
mod shapes;

use crate::people::{DAD, MUM, People, put, show};
use crate::play::TICK;
use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::{Character, Entity, Mesh3d, Transform3d, World};
use rpg_core::{HERO, State};
use serde::Deserialize;
use std::path::Path;

const DIRECTORY: &str = "quest-things/quest-01/desktop";

#[derive(Deserialize)]
struct Grip {
    joint: String,
    translation: [f32; 3],
    rotation_xyzw: [f32; 4],
}

#[derive(Deserialize)]
struct Grips {
    boy: Boy,
    dad: Dad,
    mum: Mum,
}
#[derive(Deserialize)]
struct Boy {
    parcel: [Grip; 2],
    fish: [Grip; 1],
    shy_leaf: [Grip; 2],
    fallen_leaf: [Grip; 2],
}
#[derive(Deserialize)]
struct Dad {
    parcel: [Grip; 1],
    fish: [Grip; 1],
}
#[derive(Deserialize)]
struct Mum {
    parcel: [Grip; 2],
}
#[derive(Deserialize)]
struct Catalog {
    grips: Grips,
}

impl Catalog {
    fn read(art: &Path) -> Result<Self, String> {
        let path = art.join(DIRECTORY).join("quest_things.json");
        let bytes = std::fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let mut catalog: Self = serde_json::from_slice(&bytes).map_err(|e| format!("{}: {e}", path.display()))?;
        for grip in &mut catalog.grips.boy.parcel {
            grip.cup();
        }
        Ok(catalog)
    }
}
impl Grip {
    // The supplied flat rest pose leaves the parcel on the heel of each
    // hand. Bring it forward onto the fingers and lift the heel beneath it.
    fn cup(&mut self) {
        let turn = Quat::from_rotation_x(0.115) * Quat::from_array(self.rotation_xyzw).inverse();
        let mut at = Quat::from_array(self.rotation_xyzw).inverse() * -Vec3::from(self.translation);
        at.z += 0.020;
        at.y += 0.018;
        self.rotation_xyzw = turn.inverse().to_array();
        self.translation = (turn.inverse() * -at).to_array();
    }

    fn held(&self, world: &World, person: Entity) -> Option<Transform3d> {
        let at = world.get_component::<Transform3d>(person)?;
        let wrist = world.get_component::<Character>(person)?.bone(&self.joint)?;
        Some(Transform3d {
            translation: at.translation
                + at.rotation * (wrist.translation + wrist.rotation * Vec3::from(self.translation)),
            rotation: at.rotation * wrist.rotation * Quat::from_array(self.rotation_xyzw),
            ..Transform3d::IDENTITY
        })
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Carrier {
    Mother,
    Boy,
    Father,
}

impl Carrier {
    fn who(self) -> &'static str {
        match self {
            Self::Mother => MUM,
            Self::Boy => HERO,
            Self::Father => DAD,
        }
    }
    fn cradle(self, world: &World, people: &People) -> Option<Transform3d> {
        let at = world.get_component::<Transform3d>(people.drawn(self.who())?)?;
        let offset = match self {
            Self::Mother => Vec3::new(0., 1.04, 0.34),
            Self::Boy => Vec3::new(0., 0.94, 0.38),
            Self::Father => Vec3::new(-0.16, 1.06, 0.34),
        };
        Some(Transform3d {
            translation: at.translation + at.rotation * offset,
            rotation: at.rotation * Quat::from_rotation_x(-0.20) * Quat::from_rotation_y(std::f32::consts::PI),
            ..Transform3d::IDENTITY
        })
    }
}

pub(crate) struct Objects {
    grips: Grips,
    meal: Entity,
    owner: Option<Carrier>,
    passed: f32,
}

impl Objects {
    pub(crate) fn new(world: &mut World, art: &Path) -> Result<Self, String> {
        let folder = art.join(DIRECTORY);
        let Catalog { grips } = Catalog::read(art)?;
        let model = shapes::read(&folder, "parcel_lod0.glb")?;
        let meal = world.spawn((Transform3d::IDENTITY, Mesh3d::new(model), shapes::pose("parcel", 0.)));
        Ok(Self { grips, meal, owner: None, passed: 0. })
    }

    fn parcel(&self, owner: Carrier) -> &[Grip] {
        match owner {
            Carrier::Boy => &self.grips.boy.parcel,
            Carrier::Mother => &self.grips.mum.parcel,
            Carrier::Father => &self.grips.dad.parcel,
        }
    }

    pub(crate) fn follow(&mut self, world: &mut World, people: &People, state: &State) {
        let owner = if state.hero().carrying.iter().any(|c| c.item == "parcel") {
            Some(Carrier::Boy)
        } else if matches!(state.quests.get("q2").map(String::as_str), Some("word" | "log" | "listen" | "back")) {
            Some(Carrier::Father)
        } else if state.scene.as_ref().is_some_and(|scene| scene.scene == "q2_the_parcel") {
            Some(Carrier::Mother)
        } else {
            None
        };
        if let Some(previous) = self.owner.filter(|last| Some(*last) != owner) {
            if let Some(person) = people.drawn(previous.who()).and_then(|e| world.get_component_mut::<Character>(e)) {
                person.set_layer(arms::MEAL, 0., 0.25);
            }
            self.passed = 0.;
        }
        self.owner = owner;
        self.passed += TICK;
        show(world, self.meal, owner.is_some());
        let Some(owner) = owner else { return };
        let Some(mut at) = owner.cradle(world, people) else { return };
        if people.is_seated && owner == Carrier::Father {
            at.translation = people.feet_of(DAD).unwrap_or(at.translation) + at.rotation * Vec3::new(-0.53, 0.465, 0.);
            put(world, self.meal, at);
            return;
        }
        if let Some(person) = people.drawn(owner.who()).and_then(|e| world.get_component_mut::<Character>(e)) {
            person.set_layer(arms::MEAL, 1., 0.25);
        }
    }

    pub(crate) fn settle(&self, world: &mut World, people: &People) {
        let Some(owner) = self.owner else { return };
        if people.is_seated && owner == Carrier::Father {
            return;
        }
        let Some(entity) = people.drawn(owner.who()) else { return };
        if let Some(at) = self.parcel(owner)[0].held(world, entity) {
            put(world, self.meal, at);
        }
    }
}
