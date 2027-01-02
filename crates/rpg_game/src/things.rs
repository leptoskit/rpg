//! Things the rules move: small ones with a model of their own, and parts of the
//! place.
//!
//! The rules say where a thing ends up. How it gets there is drawn here.

use std::collections::BTreeMap;
use std::path::Path;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::{Entity, Mesh3d, Part3d, Parts3d, Touch, Transform3d, World};
use rpg_core::{Content, Shown, State};
use rpg_look::read_model;

use crate::ground::Ground;
use crate::map::Map;
use crate::people::{People, put};
use crate::rules::Rules;

/// Where the small models are, in the art folder.
const FOLDER: &str = "props";

/// The things whose parts of the place move. The others say so in the panel.
pub(crate) const MOVES: [&str; 2] = ["gift", "loose_log"];

/// How far above its place a net is let go, in metres, and how fast it falls and is lifted, in metres a second.
const DROP: f32 = 0.55;
const FALLS: f32 = 1.6;
const SHIFTS: f32 = 0.2;

/// Something with a model of its own.
struct Loose {
    id: String,
    entity: Entity,
    /// How far its middle is from the ground when it lies there, how wide his fingers close round it, and how far his palm
    /// is off it, in metres.
    low: f32,
    grip: f32,
    above: f32,
    turned: Quat,
    at: Vec3,
    from: Vec3,
    /// How far it has got on its way, from 0 to 1.
    gone: f32,
    /// How long that takes, in seconds.
    takes: f32,
}

#[derive(Default)]
pub(crate) struct Things {
    pub(crate) furniture: Vec<crate::furniture::Furniture>,
    loose: Vec<Loose>,
    /// The place, and what its parts are on their way to.
    scenery: Option<Entity>,
    parts: BTreeMap<String, Part3d>,
    /// Precomputed node names per movable thing id so [`Self::shift`] allocates nothing per frame.
    movable_nodes: Vec<(&'static str, Vec<String>)>,
}

impl Things {
    /// Reads the models from the art folder.
    pub(crate) fn new(
        world: &mut World,
        art: &Path,
        (content, state): (&Content, &State),
        scenery: Entity,
    ) -> Result<Self, String> {
        let mut models = BTreeMap::new();
        let mut loose = Vec::new();

        for (id, thing) in &content.place(state).things {
            let Some(prop) = &thing.prop else { continue };
            let path = art.join(FOLDER).join(format!("{}.glb", prop.model));

            if !models.contains_key(&prop.model) {
                models.insert(&prop.model, read_model(&path)?);
            }

            let model = &models[&prop.model];
            let names: Vec<&str> = model.node_names().collect();

            if !names.contains(&prop.node.as_str()) {
                return Err(format!("{}: there is no {}. It has {names:?}", path.display(), prop.node));
            }

            let others = names.iter().filter(|name| **name != prop.node);
            let parts = others.fold(Parts3d::default(), |parts, name| parts.with(name, Part3d::HIDDEN));
            let entity = world.spawn((Transform3d::IDENTITY, Mesh3d::new(std::sync::Arc::clone(model)), parts));
            // Each lies its own way round, and always the same.
            let turn = id.bytes().fold(0.0, |turn, byte| turn + f32::from(byte)) * 1.7;
            let is_flat = prop.model == "beach_stone";
            let tipped = if is_flat { Quat::IDENTITY } else { Quat::from_rotation_z(1.4) };
            loose.push(Loose {
                id: id.clone(),
                entity,
                low: metres(prop.high / 2.0),
                grip: metres(prop.grip.unwrap_or(prop.high / 2.0)),
                above: metres(prop.above),
                turned: Quat::from_rotation_y(turn) * tipped,
                at: Vec3::NAN,
                from: Vec3::NAN,
                gone: 1.0,
                takes: 1.0,
            });
        }

        let place_things = &content.place(state).things;
        let mut movable_nodes = Vec::with_capacity(MOVES.len());
        for id in MOVES {
            if id == "loose_log" {
                continue;
            }
            let Some(thing) = place_things.get(id) else { continue };
            let own = || thing.node.clone();
            let nodes: std::collections::BTreeSet<String> =
                thing.shows.values().flatten().filter_map(|shown| shown.node.clone().or_else(own)).collect();
            movable_nodes.push((id, nodes.into_iter().collect()));
        }

        let mut parts = Parts3d::default();
        if let Some(mesh) = world.get_component::<Mesh3d>(scenery) {
            for name in mesh.asset.node_names().filter(|name| crate::home::PREVIEW.contains(name)) {
                *parts.part(name) = Part3d::HIDDEN;
            }
        }
        world.insert_component(scenery, parts);
        Ok(Self { loose, scenery: Some(scenery), movable_nodes, ..Self::default() })
    }

    /// Nodes on the Landing that must stay on level 0 (hidden preview stand-ins and parts moved by rules).
    pub(crate) fn pinned_nodes(content: &Content, state: &State) -> std::collections::BTreeSet<String> {
        let mut pinned: std::collections::BTreeSet<String> =
            crate::home::PREVIEW.iter().map(|name| (*name).to_owned()).collect();
        let things = &content.place(state).things;
        for id in MOVES.into_iter().chain(crate::furniture::IDS) {
            let Some(thing) = things.get(id) else { continue };
            let own = || thing.node.clone();
            pinned.extend(thing.shows.values().flatten().filter_map(|shown| shown.node.clone().or_else(own)));
            if let Some(node) = own() {
                pinned.insert(node);
            }
        }
        pinned
    }

    /// Where a thing with a model lies, or was before he took it.
    pub(crate) fn lies(&self, id: &str) -> Option<Vec3> {
        self.loose.iter().find(|loose| loose.id == id).map(|loose| loose.at).filter(|at| at.is_finite())
    }

    #[cfg(test)]
    pub(crate) fn with_prop(world: &mut World, id: &str, at: Vec3) -> Self {
        let entity = world.spawn((Transform3d::from_translation(at),));
        Self {
            loose: vec![Loose {
                id: id.to_owned(),
                entity,
                low: 0.05,
                grip: 0.05,
                above: 0.05,
                turned: Quat::IDENTITY,
                at,
                from: at,
                gone: 1.0,
                takes: 1.0,
            }],
            ..Self::default()
        }
    }

    /// Puts everything that nobody holds where the rules have it.
    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        (rules, people): (&Rules, &People),
        (map, ground): (&Map, &Ground),
        seconds: f32,
    ) {
        let state = &rules.scenario.state;

        for loose in &mut self.loose {
            let holder = state.things.get(&loose.id).and_then(|thing| thing.held_by.as_deref());
            let shown = rules.view.things.iter().find(|thing| thing.id == loose.id);
            // Nor is what somebody has who is not drawn.
            let is_hidden = shown.is_none_or(|thing| thing.shows.iter().any(|shown| shown.hidden))
                || holder.is_some_and(|who| !people.shows_in_hand(who, &loose.id));
            show(world, loose.entity, !is_hidden);

            if holder.is_some() || is_hidden {
                // Where it flies from when they let go.
                if holder.is_some()
                    && let Some(place) = world.get_component::<Transform3d>(loose.entity)
                {
                    loose.at = place.translation;
                }

                continue;
            }

            let Some(at) = shown.map(|thing| map.point(thing.at)) else { continue };
            let at = at.with_y(ground.height(at).unwrap_or(0.0) + loose.low);

            if !loose.at.is_finite() {
                (loose.at, loose.from) = (at, at);
            }

            // Out of his hand, or kicked: it flies there, and higher if it is far.
            if loose.at != at {
                let far = loose.at.distance(at);
                (loose.from, loose.at, loose.gone, loose.takes) = (loose.at, at, 0.0, 0.3 + 0.06 * far);
            }

            loose.gone = (loose.gone + seconds / loose.takes).min(1.0);
            let high = loose.from.distance(at) * 0.6 * loose.gone * (1.0 - loose.gone);
            let mut place = Transform3d::from_translation(loose.from.lerp(at, loose.gone) + Vec3::Y * high);
            place.rotation = loose.turned;
            put(world, loose.entity, place);
        }
    }

    /// Its entity, and how his palm comes down on it as it lies there.
    pub(crate) fn touch(&self, id: &str) -> Option<(Entity, Touch)> {
        let loose = self.loose.iter().find(|loose| loose.id == id)?;
        // Along its own axes, and it lies turned.
        let up = loose.turned.inverse() * Vec3::Y;
        Some((loose.entity, Touch::at(loose.entity).facing(up).grip(loose.grip).above(loose.above)))
    }

    /// The same for a palm that comes from the other side, under his.
    pub(crate) fn touch_from_below(&self, id: &str) -> Option<(Entity, Touch)> {
        let loose = self.loose.iter().find(|loose| loose.id == id)?;
        let down = loose.turned.inverse() * Vec3::NEG_Y;
        Some((loose.entity, Touch::at(loose.entity).facing(down).grip(loose.grip).above(loose.above)))
    }

    /// Half of how high something is, in metres.
    pub(crate) fn half(&self, id: Option<&str>) -> f32 {
        self.loose.iter().find(|loose| Some(loose.id.as_str()) == id).map_or(0.0, |loose| loose.low)
    }

    /// Moves the parts of the place, once a frame.
    pub(crate) fn shift(&mut self, world: &mut World, rules: &Rules, map: &Map, seconds: f32) {
        let Some(scenery) = self.scenery else { return };
        let things = &rules.content.place(&rules.scenario.state).things;

        if let Some(thing) = things.get("loose_log")
            && let Some(node) = &thing.node
        {
            let state = &rules.scenario.state;
            let rolled = part(thing.shown(Some("rolled")).first(), map);
            let pose = log_pose(rolled, state.things.get("loose_log"), state.tick);
            if let Some(slot) = self.parts.get_mut(node) {
                *slot = pose;
            } else {
                self.parts.insert(node.clone(), pose);
            }
        }

        for (id, nodes) in &self.movable_nodes {
            let Some(thing) = things.get(*id) else { continue };
            let shows = rules.view.things.iter().find(|view| view.id == *id).map_or(&[][..], |view| &view.shows);
            let own = thing.node.as_deref();

            for node in nodes {
                let shown = shows.iter().find(|shown| shown.node.as_deref().or(own) == Some(node.as_str()));
                let to = part(shown, map);
                if let Some(slot) = self.parts.get_mut(node) {
                    *slot = nearer(*slot, to, seconds);
                } else {
                    self.parts.insert(node.clone(), to);
                }
            }
        }

        let changed = world
            .get_component::<Parts3d>(scenery)
            .is_some_and(|parts| self.parts.iter().any(|(name, part)| parts.0.get(name) != Some(part)));
        if changed && let Some(parts) = world.get_component_mut::<Parts3d>(scenery) {
            for (name, part) in &self.parts {
                *parts.part(name) = *part;
            }
        }
    }
}

/// The node is on the clay. Turn about the line through the centres of the cut ends,
/// 13.5 cm above it. Using the tick of the change also gives the right pose on reload.
fn log_pose(rolled: Part3d, change: Option<&rpg_core::Changed>, tick: u64) -> Part3d {
    let Some(change) = change else { return Part3d::REST };
    let age = tick.saturating_sub(change.since);
    let t = (age as f32 * crate::play::TICK / crate::furniture::SLIDE_SECONDS).min(1.);
    let slide = t * (2. - t);
    let fraction = match change.is.as_deref() {
        Some("rolled") => slide,
        Some("rolled_back") => 1. - slide,
        _ => return Part3d::REST,
    };
    let axis = Vec3::Y * 0.135;
    let rotation = Quat::IDENTITY.slerp(rolled.rotation, fraction);
    Part3d { translation: rolled.translation * fraction + axis - rotation * axis, rotation, visible: true }
}

/// How a part of the place is, in the model.
fn part(shown: Option<&Shown>, map: &Map) -> Part3d {
    let Some(shown) = shown else { return Part3d::REST };
    let turned = shown.turned.map_or(Vec3::ZERO, |by| map.direction(by));
    Part3d {
        translation: shown.moved.map_or(Vec3::ZERO, |by| map.direction(by)),
        rotation: Quat::from_scaled_axis(turned * std::f32::consts::PI / 180.0),
        visible: !shown.hidden,
    }
}

/// A part a little further on its way. One that comes into sight is let go from above.
fn nearer(now: Part3d, to: Part3d, seconds: f32) -> Part3d {
    if !now.visible || !to.visible {
        let above = if to.visible { Vec3::Y * DROP } else { Vec3::ZERO };
        return Part3d { translation: to.translation + above, ..to };
    }

    let speed = if now.translation.y > to.translation.y + 0.05 { FALLS } else { SHIFTS };
    Part3d {
        translation: now.translation.move_towards(to.translation, speed * seconds),
        rotation: now.rotation.rotate_towards(to.rotation, 2.0 * seconds),
        visible: true,
    }
}

fn show(world: &mut World, entity: Entity, is_shown: bool) {
    if world.get_component::<Mesh3d>(entity).is_some_and(|mesh| mesh.visible != is_shown)
        && let Some(mesh) = world.get_component_mut::<Mesh3d>(entity)
    {
        mesh.visible = is_shown;
    }
}

#[expect(clippy::cast_possible_truncation, reason = "it is a few centimetres")]
const fn metres(long: f64) -> f32 {
    long as f32
}

#[cfg(test)]
mod tests {
    use leptoskit_game::leptoskit_3d::AntiAliasing;
    use leptoskit_game::{
        Camera3d, Character, CharacterPlugin, Cue, DirectionalLight3d, GameApp, GameRenderer3d, Hand, Render3dSettings,
    };

    use super::*;
    use crate::boy::HAND_THEN;
    use crate::people::WALKERS;

    #[test]
    fn the_log_turns_about_its_middle_as_it_pushes_the_stool_and_rolls_back() {
        let content = crate::files::tests::content();
        let village = &content.places["village"];
        let map = Map::new(village, "landing").expect("Landing");
        let rolled = part(village.things["loose_log"].shown(Some("rolled")).first(), &map);
        let mut change = rpg_core::Changed { is: Some("rolled".into()), since: 100, ..Default::default() };
        let axis = Vec3::Y * 0.135;
        let middle = |p: Part3d| p.translation + p.rotation * axis;
        let halfway = log_pose(rolled, Some(&change), 108);
        assert!((middle(halfway).y - axis.y).abs() < 1e-6);
        assert!((middle(halfway).distance(axis) - 0.388).abs() < 0.001);
        let end = log_pose(rolled, Some(&change), 117);
        assert!(middle(end).distance(axis + rolled.translation) < 1e-6);
        assert!(end.rotation.abs_diff_eq(rolled.rotation, 1e-6));
        change.is = Some("rolled_back".into());
        assert_eq!(log_pose(rolled, Some(&change), 100), end);
        assert_eq!(log_pose(rolled, Some(&change), 117), Part3d::REST);
    }

    /// Draws each small thing in his hand as it closes, from three sides, for somebody to look at. Whether it floats or
    /// goes into a finger shows nowhere else.
    #[test]
    #[ignore = "it needs the models in out/art, a GPU, and RPG_OUT to write to"]
    fn what_he_holds_is_in_his_hand() {
        const SIZE: u32 = 640;
        let out = std::env::var_os("RPG_OUT").expect("RPG_OUT is a folder");
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let art: std::path::PathBuf = art.expect("there is an art folder");
        let content = crate::files::tests::content();
        let village =
            content.place(&crate::files::tests::library().scenario("quest2-parcel").expect("it is there").state);
        let mut done = Vec::new();

        for thing in village.things.values() {
            let Some(prop) = &thing.prop else { continue };

            if done.contains(&&prop.node) {
                continue;
            }

            done.push(&prop.node);
            let (model, body, motions) = WALKERS[0].read(&art).expect("he can move");
            let mut app = GameApp::new();
            app.add_plugin(CharacterPlugin);
            let world = app.world_mut();
            let settings = world.get_or_insert_default::<Render3dSettings>();
            settings.post_process.hdr = true;
            settings.post_process.anti_aliasing = AntiAliasing::OverTime;
            let _ = world.spawn((DirectionalLight3d::default(),));
            let character = Character::new(&body, &motions).playing(Cue::new("pick_up"));
            let boy = world.spawn((Transform3d::IDENTITY, Mesh3d::new(model), character));
            let small = read_model(&art.join(FOLDER).join(format!("{}.glb", prop.model))).expect("it is there");
            let others = small.node_names().filter(|name| *name != prop.node);
            let parts = others.fold(Parts3d::default(), |parts, name| parts.with(name, Part3d::HIDDEN));
            // It lies where his hand comes down, a little to the side, as things do.
            let low = metres(prop.high / 2.0);
            let at = Transform3d::from_translation(HAND_THEN.with_y(low) + Vec3::new(0.05, 0.0, 0.04));
            let held = world.spawn((at, Mesh3d::new(std::sync::Arc::clone(&small)), parts));
            let eye = world.spawn((Transform3d::IDENTITY, Camera3d { fov_y: 0.2, ..Camera3d::default() }));
            let touch = Touch::at(held).facing(Vec3::Y).grip(metres(prop.grip.unwrap_or(prop.high / 2.0)));
            let touch = touch.above(metres(prop.above));

            for step in 0..102_u8 {
                let character = app.world_mut().get_component_mut::<Character>(boy).expect("he is there");

                match step {
                    0..54 => {}
                    54..87 => character.reach_for(Hand::Right, touch.clone().over(0.55)),
                    _ if character.held(Hand::Right).is_none() => character.hold(Hand::Right, touch.clone()),
                    _ => {}
                }

                app.step_fixed();
            }

            let middle = app.world().get_component::<Transform3d>(held).expect("it is there").translation;
            let mut renderer = GameRenderer3d::new().expect("there is a GPU");

            for (side, from) in [
                ("front", Vec3::new(-0.3, 0.35, 1.0)),
                ("side", Vec3::new(-1.0, 0.3, 0.1)),
                ("back", Vec3::new(0.7, 0.3, -0.6)),
            ] {
                let from = middle + from.normalize() * 1.0;
                put(app.world_mut(), eye, Transform3d::from_translation(from).looking_at(middle, Vec3::Y));
                let picture = renderer.render_frame(app.world_mut(), None, SIZE, SIZE).expect("it draws");
                let picture = image::RgbaImage::from_raw(SIZE, SIZE, picture).expect("it is whole");
                let name = format!("engine_grip_{}_{side}.png", prop.node);
                picture.save(std::path::Path::new(&out).join(name)).expect("it can be written");
            }

            println!("{}: {middle}", prop.node);
        }
    }
}
