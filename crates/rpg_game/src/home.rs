//! Home shares the Landing's sky, light and village map. Only the slip on one square of wall changes.

use std::collections::BTreeMap;
use std::fs;
use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::{Character, Entity, Mesh3d, Part3d, Parts3d, Transform3d, World};
use rpg_core::HERO;
use serde::Deserialize;
use serde_json::{Value, json};

use crate::ground::Ground;
use crate::map::Map;
use crate::people::People;
use crate::rules::Rules;

const HOME: &str = "home-real/home-01/shared";
const PAINT: &str = "home-real/home-01a";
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
    thing_nodes: BTreeMap<String, String>,
    wall_materials: BTreeMap<String, Maps>,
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
    bowl: String,
    base: Vec3,
    walls: BTreeMap<String, String>,
}

impl Home {
    pub(crate) fn new(world: &mut World, art: &Path, map: &Map, ground: &mut Ground) -> Result<Self, String> {
        let folder = art.join(HOME);
        let read = |file: &str| fs::read(folder.join(file)).map_err(|e| format!("{HOME}/{file}: {e}"));
        let placement: Placement = serde_json::from_slice(&read("placement.json")?).map_err(|e| e.to_string())?;
        let [east, north] = placement.origin_xy;
        let translation = map.point(rpg_core::Vec3::new(east, north, placement.height_above_landing_m));
        let x = map.direction(rpg_core::Vec3::new(1.0, 0.0, 0.0));
        let rotation = Quat::from_rotation_y((-x.z).atan2(x.x));
        let place = Transform3d { translation, rotation, ..Transform3d::IDENTITY };
        let bytes = read("home_lod0.glb")?;
        let (model, walls) = model(&bytes, &placement.wall_materials, &folder, &art.join(PAINT))?;
        let bowl = placement.thing_nodes.get(BOWL).ok_or("no paint bowl in placement.json")?.clone();
        let base = model.parts().find(|part| part.name == bowl).ok_or("missing white bowl")?.rest.translation;
        ground.add_home(&model, place)?;
        let mut parts = Parts3d::default();
        for node in walls.values().filter(|node| *node != WALL) {
            *parts.part(node) = Part3d::HIDDEN;
        }
        let entity = world.spawn((place, Mesh3d::new(Arc::new(model)), parts));
        Ok(Self { entity, place, bowl, base, walls })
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
        let Some(parts) = world.get_component::<Parts3d>(self.entity) else { return };
        let changed =
            self.walls.iter().any(|(key, node)| parts.0.get(node).is_none_or(|part| part.visible != (key == state)));
        if !changed && parts.0.get(&self.bowl).is_some_and(|part| part.translation == offset) {
            return;
        }
        if let Some(parts) = world.get_component_mut::<Parts3d>(self.entity) {
            for (key, node) in &self.walls {
                parts.part(node).visible = key == state;
            }
            parts.part(&self.bowl).translation = offset;
        }
    }
}

pub(crate) fn holds_bowl(state: &rpg_core::State) -> bool {
    state.cast[HERO].carrying.iter().any(|item| item.item == BOWL)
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
    folder: &Path,
    paint: &Path,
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
        let file = paint.join(name);
        let file = if file.is_file() { file } else { folder.join(name) };
        fs::read(&file).map_err(|e| format!("{}: {e}", file.display()))
    })
    .map_err(|e| format!("Home: {e}"))?;
    Ok((model, walls))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::files::tests::library;
    use crate::rules::Who;
    use rpg_look::read_model;

    #[test]
    #[ignore = "needs the sealed Landing and Home"]
    fn the_track_meets_the_yard_and_only_one_patch_shows() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let lib = library();
        let scenario = lib.scenario("quest2-wall").expect("wall");
        let map = Map::new(lib.content.place(&scenario.state), "landing").expect("map");
        let mut rules = Rules::new(lib.content, scenario, Who::Hands);
        let landing = read_model(&art.join(crate::LANDING).join("landing_lod0.glb")).expect("Landing");
        let mut ground = Ground::new(&landing).expect("ground");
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
}
