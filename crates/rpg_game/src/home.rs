//! Home shares the Landing's sky, light and village map. Only the slip on one square of wall changes.

use std::collections::BTreeMap;
use std::fs;
use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::{Character, Entity, Mesh3d, Part3d, Parts3d, Transform3d, World};
use rpg_core::{HERO, Pose};
use serde::Deserialize;
use serde_json::{Value, json};

use crate::ground::Ground;
use crate::map::Map;
use crate::people::{MUM, People};
use crate::rules::Rules;

const HOME: &str = "home-real/home-03/shared";
const WALL: &str = "wall_clay";
pub(crate) const BOWL: &str = "paint_bowl";
pub(crate) const PREVIEW: [&str; 7] = [
    "clay beyond home preview",
    "tussocks home preview",
    "forest behind home preview",
    "forest trunks home preview",
    "compound_walls",
    "compound_veranda",
    "compound_thatch",
];

#[derive(Deserialize)]
struct Placement {
    origin_xy: [f64; 2],
    height_above_landing_m: f64,
    anchors: BTreeMap<String, [f32; 3]>,
    thing_nodes: BTreeMap<String, String>,
    wall_materials: BTreeMap<String, Maps>,
    #[serde(default)]
    materials: BTreeMap<String, rpg_look::MaterialKind>,
    #[serde(default)]
    nodes: BTreeMap<String, rpg_look::MaterialKind>,
}

#[derive(Deserialize)]
struct Maps {
    color: String,
    normal: String,
    orm: String,
}

pub(crate) struct Home {
    entity: Entity,
    place: Transform3d,
    roof_edge: Vec3,
    bowl: String,
    base: Vec3,
    brush: Vec3,
    walls: BTreeMap<String, String>,
}

impl Home {
    pub(crate) fn new(world: &mut World, art: &Path, map: &Map, ground: &mut Ground) -> Result<Self, String> {
        let folder = art.join(HOME);
        let read = |file: &str| {
            let path = folder.join(file);
            fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))
        };
        let placement: Placement = serde_json::from_slice(&read("placement.json")?).map_err(|e| e.to_string())?;
        let [east, north] = placement.origin_xy;
        let translation = map.point(rpg_core::Vec3::new(east, north, placement.height_above_landing_m));
        let x = map.direction(rpg_core::Vec3::new(1.0, 0.0, 0.0));
        let rotation = Quat::from_rotation_y((-x.z).atan2(x.x));
        let place = Transform3d { translation, rotation, ..Transform3d::IDENTITY };
        let bytes = read("home_lod0.glb")?;
        let (model, walls) = model(&bytes, &placement.wall_materials, &read)?;
        let bowl = placement.thing_nodes.get(BOWL).ok_or("no paint bowl in placement.json")?.clone();
        let base = model.parts().find(|part| part.name == bowl).ok_or("missing white bowl")?.rest.translation;
        let brush = model.parts().find(|part| part.name == "brush").ok_or("missing brush")?.rest.translation;
        ground.add_home(&model, place, &placement.materials, &placement.nodes)?;
        let mut parts = Parts3d::default();
        for node in walls.values().filter(|node| *node != WALL) {
            *parts.part(node) = Part3d::HIDDEN;
        }
        let roof_edge = Vec3::from(*placement.anchors.get("roof_edge").ok_or("no roof_edge in placement.json")?);
        let entity = world.spawn((place, Mesh3d::new(Arc::new(model)), parts));
        Ok(Self { entity, place, roof_edge, bowl, base, brush, walls })
    }

    pub(crate) fn roof_edge_local(&self) -> Vec3 {
        self.roof_edge
    }

    pub(crate) fn elevation(&self) -> f32 {
        self.place.translation.y
    }

    pub(crate) fn entity(&self) -> Entity {
        self.entity
    }

    pub(crate) fn place(&self) -> Transform3d {
        self.place
    }

    pub(crate) fn asset(&self, world: &World) -> Option<Arc<Asset>> {
        world.get_component::<Mesh3d>(self.entity).map(|mesh| Arc::clone(&mesh.asset))
    }

    pub(crate) fn model_path(art: &Path) -> std::path::PathBuf {
        art.join(HOME).join("home_lod0.glb")
    }

    /// Nodes whose state or transform is driven directly on level 0.
    pub(crate) fn pinned(&self) -> std::collections::BTreeSet<String> {
        let mut pinned: std::collections::BTreeSet<String> = self.walls.values().cloned().collect();
        pinned.insert(self.bowl.clone());
        pinned.insert("brush".to_owned());
        pinned
    }

    pub(crate) fn shift(&self, world: &mut World, rules: &Rules, people: &People) {
        let state = rules
            .view
            .things
            .iter()
            .find(|thing| thing.id == WALL)
            .and_then(|thing| thing.is.as_deref())
            .unwrap_or("dry");
        let held = people.boy.as_ref().filter(|boy| boy.holds.as_deref() == Some(BOWL));
        let palm = held.and_then(|boy| {
            let actor = world.get_component::<Character>(boy.entity)?;
            let hand = actor.bone("middle_01_r")?;
            let at = boy.at + crate::boy::turned(boy.yaw) * hand.translation;
            // The origin is the base. Keep the paint level as his wrist turns.
            Some(self.place.rotation.inverse() * (at + Vec3::Y * 0.015 - self.place.translation) - self.base)
        });
        let offset = palm.unwrap_or_default();
        let brush = people
            .drawn(MUM)
            .and_then(|mum| {
                let actor = world.get_component::<Character>(mum)?;
                let place = world.get_component::<Transform3d>(mum)?;
                let hand = actor.bone("middle_01_r")?;
                let at = place.translation + place.rotation * hand.translation;
                let local = self.place.rotation.inverse() * (at - self.place.translation);
                let working = working_at(rules).is_some();
                if !working && !holds_bowl(&rules.scenario.state) {
                    return None;
                }
                // The bristles point along (0.012, -0.035, 0.096) from the grip in Home.
                let tip = Vec3::new(0.012, -0.035, 0.096).normalize();
                let way = if working { Vec3::X } else { Vec3::NEG_Y };
                Some(Part3d {
                    translation: local - self.brush,
                    rotation: Quat::from_rotation_arc(tip, way),
                    visible: true,
                })
            })
            .unwrap_or_default();
        let Some(parts) = world.get_component::<Parts3d>(self.entity) else { return };
        let changed =
            self.walls.iter().any(|(key, node)| parts.0.get(node).is_none_or(|part| part.visible != (key == state)));
        if !changed
            && parts.0.get("brush") == Some(&brush)
            && parts.0.get(&self.bowl).is_some_and(|part| part.translation == offset)
        {
            return;
        }
        if let Some(parts) = world.get_component_mut::<Parts3d>(self.entity) {
            for (key, node) in &self.walls {
                parts.part(node).visible = key == state;
            }
            parts.part(&self.bowl).translation = offset;
            *parts.part("brush") = brush;
        }
    }
}

/// Step close enough to work, just to the north of the bowl on the step.
pub(crate) fn working_at(rules: &Rules) -> Option<rpg_core::Vec3> {
    let state = &rules.scenario.state;
    let mum = state.cast.get(MUM)?;
    let painting = mum.order.as_ref().is_some_and(|order| order.pose == Some(Pose::Paint));
    if mum.going.is_some() || state.in_hand(MUM).is_some() || !painting {
        return None;
    }
    let wall = rules.content.place(state).things.get(WALL)?.at;
    if !(0.3..1.0).contains(&(wall.x - mum.at.x)) || (wall.y - mum.at.y).abs() > 6.0 {
        return None;
    }
    Some(rpg_core::Vec3::new(wall.x - 0.61, mum.at.y + 0.15, 0.0))
}

/// Mum has no painting clip. Guide her hand along the wall only while the rules have her working there.
pub(crate) fn stroke(rules: &Rules, map: &Map, at: Vec3) -> Option<Vec3> {
    let state = &rules.scenario.state;
    let feet = working_at(rules)?;
    let seconds = f64::from(u16::try_from(state.tick % 240).ok()?) / 60.0;
    let swing = (seconds * std::f64::consts::PI).sin();
    let point = rpg_core::Vec3::new(feet.x + 0.49, feet.y - 0.16 + 0.10 * swing, 1.20 + 0.08 * swing);
    Some(map.point(point) + Vec3::Y * at.y)
}

pub(crate) fn holds_bowl(state: &rpg_core::State) -> bool {
    state.cast.get(HERO).is_some_and(|boy| boy.carrying.iter().any(|item| item.item == BOWL))
}

fn append(list: &mut Value, item: Value) -> Result<usize, String> {
    let array = list.as_array_mut().ok_or("missing glTF array")?;
    array.push(item);
    Ok(array.len() - 1)
}

/// The locked renderer can show a part but cannot replace its texture bindings. Give only the patch
/// alternate materials in memory, sharing its original geometry, so a press never reloads the house.
fn model(
    bytes: &[u8],
    maps: &BTreeMap<String, Maps>,
    read: &impl Fn(&str) -> Result<Vec<u8>, String>,
) -> Result<(Asset, BTreeMap<String, String>), String> {
    let length = match bytes.get(..20) {
        Some([b'g', b'l', b'T', b'F', _, _, _, _, _, _, _, _, a, b, c, d, b'J', b'S', b'O', b'N']) => {
            u32::from_le_bytes([*a, *b, *c, *d]) as usize
        }
        _ => return Err("Home needs a binary glTF".into()),
    };
    let mut doc: Value =
        serde_json::from_slice(bytes.get(20..20 + length).ok_or("short Home JSON")?).map_err(|e| e.to_string())?;
    let bin = bytes.get(28 + length..).ok_or("short Home geometry")?;
    doc["buffers"][0]["uri"] = json!("home.bin");
    let node = doc["nodes"]
        .as_array()
        .and_then(|nodes| nodes.iter().find(|node| node["name"] == WALL))
        .ok_or("missing wall_clay")?
        .clone();
    let index = |v: &Value| v.as_u64().and_then(|i| usize::try_from(i).ok()).ok_or("missing wall index");
    let mesh = doc["meshes"][index(&node["mesh"])?].clone();
    let material = doc["materials"][index(&mesh["primitives"][0]["material"])?].clone();
    let mut walls = BTreeMap::from([("dry".to_owned(), WALL.to_owned())]);
    for (state, files) in maps.iter().filter(|(state, _)| *state != "dry") {
        let name = format!("{WALL}_{state}");
        let (mut node, mut mesh, mut material) = (node.clone(), mesh.clone(), material.clone());
        let mut texture = |uri: &str| {
            let image = append(&mut doc["images"], json!({"uri":uri}))?;
            append(&mut doc["textures"], json!({"sampler":0,"extensions":{"KHR_texture_basisu":{"source":image}}}))
        };
        let orm = texture(&files.orm)?;
        material["pbrMetallicRoughness"]["baseColorTexture"]["index"] = json!(texture(&files.color)?);
        material["normalTexture"]["index"] = json!(texture(&files.normal)?);
        material["pbrMetallicRoughness"]["metallicRoughnessTexture"]["index"] = json!(orm);
        material["occlusionTexture"]["index"] = json!(orm);
        mesh["primitives"][0]["material"] = json!(append(&mut doc["materials"], material)?);
        node["mesh"] = json!(append(&mut doc["meshes"], mesh)?);
        node["name"] = json!(name);
        let n = append(&mut doc["nodes"], node)?;
        append(&mut doc["scenes"][0]["nodes"], json!(n))?;
        walls.insert(state.clone(), name);
    }
    let json = serde_json::to_vec(&doc).map_err(|e| e.to_string())?;
    let model = Asset::from_slice_with(&json, |name| {
        if name == "home.bin" {
            return Ok(bin.to_vec());
        }
        read(name)
    })
    .map_err(|e| format!("Home: {e}"))?;
    Ok((model, walls))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::files::tests::library;
    use crate::rules::Who;

    #[test]
    fn no_boy_means_nobody_is_carrying_the_bowl() {
        let mut state = library().scenario("quest2-wall").expect("wall").state;
        state.cast.remove(HERO);
        assert!(!holds_bowl(&state));
    }

    #[test]
    #[ignore = "needs the sealed Landing and Home"]
    fn the_track_meets_the_yard_and_only_one_patch_shows() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let lib = library();
        let scenario = lib.scenario("quest2-wall").expect("wall");
        let map = Map::new(lib.content.place(&scenario.state), "landing").expect("map");
        let mut rules = Rules::new(lib.content, scenario, Who::Hands);
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("Landing");
        let mut ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");
        let mut world = World::new();
        let home = Home::new(&mut world, &art, &map, &mut ground).expect("Home");
        let height = |x, y| ground.height(map.point(rpg_core::Vec3::new(x, y, 0.0))).expect("floor");
        let mut last = height(61.8, 111.2);
        for i in 0..36 {
            let current = height(61.9 + f64::from(i) * 0.1, 111.2);
            assert!((current - last).abs() < 0.08, "{i} {last} to {current}");
            last = current;
        }
        let (yard, step) = (height(64.6, 113.0), height(66.2, 117.1));
        println!("yard {yard}, step {step}");
        assert!((yard - 1.30).abs() < 0.04 && (step - 1.45).abs() < 0.02);
        let wall = map.point(rpg_core::Vec3::new(67.0, 118.0, 2.2));
        assert!((home.place.translation + home.place.rotation * Vec3::new(-8.0, 0.9, -1.0)).distance(wall) < 0.001);
        for state in ["dry", "wet", "pressed", "printed", "two_prints", "dry"] {
            rules.view.things.iter_mut().find(|thing| thing.id == WALL).expect("wall").is = Some(state.into());
            home.shift(&mut world, &rules, &People::none());
            let parts = world.get_component::<Parts3d>(home.entity).expect("parts");
            let visible: Vec<_> = home.walls.values().filter(|name| parts.0[*name].visible).collect();
            assert_eq!(visible, vec![&home.walls[state]]);
        }
    }

    #[test]
    #[ignore = "needs the game art"]
    fn mum_can_reach_the_paint() {
        use crate::play::{self, Finish, Game};
        use leptoskit_game::{Hand, Reach, leptoskit_3d::AntiAliasing};
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-parcel").expect("scenario");
        let rules = Rules::new(lib.content, scenario, Who::Hands);
        let mut app = play::app(
            rules,
            &place,
            &art,
            false,
            Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true },
        )
        .expect("game");
        let mum = app.world().get::<Game>().expect("game").people.drawn(MUM).expect("Mum");
        let mut reaches = 0;
        for _ in 0..240 {
            app.update(1.0 / 60.0);
            let actor = app.world().get_component::<Character>(mum).expect("actor");
            if actor.hand(Hand::Right) == Reach::There {
                reaches += 1;
            }
        }
        assert!(reaches > 175, "{reaches} ticks at wall");
    }
}
