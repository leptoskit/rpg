//! Shore objects from `out/art/quest-things/shore-01/desktop`:
//! - `stepping_stones`: four stones by the spring, darkened when `wet` / `soaked` and easing back to `dry`
//! - `seed_pod`, `split_pod`, `white_fluff`: silk-cotton pods on the paths (`home_pod`, `shed_pod`, `bend_pod`)
//! - `burnt_stick`: Mum's charcoal stick by `low_wall`, raising its `Worn` key as marks are drawn
//! - `tide_twig` and `planted_leaf`: standing twig and Uyai's planted leaf on the Landing creek mud
//!
//! Each model switches between `lod0`, `lod1`, and `lod2` by the screen-size rule and
//! `[[detail.exception]]` entries in `content/places/village.toml`.

use std::collections::{BTreeMap, HashMap};
use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::{Entity, Mesh3d, Transform3d, World};
use rpg_look::read_model;
use serde::Deserialize;
use serde_json::{Value, json};

use crate::ground::Ground;
use crate::lod::PropDetail;
use crate::map::Map;
use crate::people::{UYAI, put, show};
use crate::play::TICK;
use crate::quest::shapes;
use crate::rules::Rules;

const DIRECTORY: &str = "quest-things/shore-01/desktop";
const LODS: usize = 3;

/// Number of stepped wetness material variants for `stepping_stones` (0 = dry .. 4 = soaked).
const WET_STEPS: usize = 5;

/// Drying duration in `village.toml` (`[[change]] on = "stepping_stones" after = 60`).
const DRY_SECONDS: f32 = 60.0;

/// How long a kicked seed pod skips and rolls before settling and splitting, in seconds.
const KICK_SECONDS: f32 = 0.45;

/// Village coordinates of Mum's burnt stick on the verge/step beside `charcoal_bowl` below `low_wall`.
const BURNT_STICK_VILLAGE: [f64; 2] = [66.24, 116.44];

/// Pod ids in `content/places/village.toml`.
const PODS: [&str; 3] = ["shed_pod", "bend_pod", "home_pod"];

#[derive(Deserialize)]
struct WetFactors {
    base_colour: f64,
    roughness: f64,
}

#[derive(Deserialize)]
struct SteppingStonesSpec {
    wet: BTreeMap<String, WetFactors>,
}

#[derive(Deserialize)]
struct ShoreCatalog {
    stepping_stones: SteppingStonesSpec,
}

struct PodState {
    id: &'static str,
    whole_entity: Entity,
    split_entity: Entity,
    fluff_entity: Entity,
    whole_lod: u8,
    split_lod: u8,
    fluff_lod: u8,
    yaw: f32,
    at: Vec3,
    from: Vec3,
    split_at: Vec3,
    travel: f32,
    roll: f32,
    split_shown: bool,
}

pub(crate) struct Shore {
    // Stepping stones: `[lod][wet_step]` sharing one set of `.ktx2` textures.
    stones_assets: [[Arc<Asset>; WET_STEPS]; LODS],
    stones_entity: Entity,
    stones_detail: PropDetail,
    stones_lod: u8,
    stones_wet_step: usize,
    stones_wetness: f32,
    stones_last_state: String,
    stones_pos: Vec3,

    // Silk-cotton pods (`shed_pod`, `bend_pod`, `home_pod`).
    seed_pod_assets: [Arc<Asset>; LODS],
    split_pod_assets: [Arc<Asset>; LODS],
    white_fluff_assets: [Arc<Asset>; LODS],
    seed_pod_detail: PropDetail,
    split_pod_detail: PropDetail,
    white_fluff_detail: PropDetail,
    pods: [PodState; 3],

    // Mum's burnt charcoal stick beside `low_wall`.
    stick_assets: [Arc<Asset>; LODS],
    stick_entity: Entity,
    stick_detail: PropDetail,
    stick_lod: u8,
    stick_worn: f32,
    stick_pos: Vec3,

    // Tide twig & Uyai's planted leaf at the Landing bank.
    twig_assets: [Arc<Asset>; LODS],
    twig_entity: Entity,
    twig_detail: PropDetail,
    twig_lod: u8,
    twig_pos: Vec3,

    leaf_assets: [Arc<Asset>; LODS],
    leaf_entity: Entity,
    leaf_detail: PropDetail,
    leaf_lod: u8,
    leaf_pos: Vec3,
}

impl Shore {
    pub(crate) fn new(
        world: &mut World,
        art: &Path,
        rules: &Rules,
        map: &Map,
        ground: &Ground,
    ) -> Result<Self, String> {
        let folder = art.join(DIRECTORY);
        let catalog_path = folder.join("shore_things.json");
        let catalog_bytes = std::fs::read(&catalog_path).map_err(|e| format!("{}: {e}", catalog_path.display()))?;
        let catalog: ShoreCatalog =
            serde_json::from_slice(&catalog_bytes).map_err(|e| format!("{}: {e}", catalog_path.display()))?;

        let place = rules.content.place(&rules.scenario.state);
        let detail = &place.detail;

        // 1. Stepping stones (`lod0..2`, 5 stepped wet material variants per LOD).
        let dry = catalog.stepping_stones.wet.get("dry").ok_or("missing dry wet factors")?;
        let wet = catalog.stepping_stones.wet.get("wet").ok_or("missing wet factors")?;
        let soaked = catalog.stepping_stones.wet.get("soaked").ok_or("missing soaked factors")?;
        let ramps = [
            (dry.base_colour, dry.roughness),
            (0.5 * (dry.base_colour + wet.base_colour), 0.5 * (dry.roughness + wet.roughness)),
            (wet.base_colour, wet.roughness),
            (0.5 * (wet.base_colour + soaked.base_colour), 0.5 * (wet.roughness + soaked.roughness)),
            (soaked.base_colour, soaked.roughness),
        ];
        let stones_assets = [
            load_stone_variants(&folder, "stepping_stones_lod0.glb", ramps)?,
            load_stone_variants(&folder, "stepping_stones_lod1.glb", ramps)?,
            load_stone_variants(&folder, "stepping_stones_lod2.glb", ramps)?,
        ];
        let stones_village =
            place.things.get("stepping_stones").map_or(rpg_core::Vec3::new(144.6, 152.6, 0.0), |t| t.at);
        let stones_raw = map.point(stones_village);
        let stones_pos = stones_raw.with_y(ground.floor(stones_raw).unwrap_or(0.0));
        // Stones run along local -Z from the first stone toward the shy leaves.
        let across = map.direction(rpg_core::Vec3::new(3.7, 1.6, 0.0)).with_y(0.0).normalize_or(Vec3::NEG_Z);
        let stones_rot = Quat::from_rotation_y((-across.x).atan2(-across.z));
        let stones_entity = world.spawn((
            Transform3d { translation: stones_pos, rotation: stones_rot, ..Transform3d::IDENTITY },
            Mesh3d::new(Arc::clone(&stones_assets[0][0])),
        ));

        // 2. Silk-cotton pods (`seed_pod`, `split_pod`, `white_fluff`).
        let seed_pod_assets = load_lods(&folder, "seed_pod")?;
        let split_pod_assets = load_lods(&folder, "split_pod")?;
        let white_fluff_assets = load_lods(&folder, "white_fluff")?;
        let east_rot = east_rotation(map);

        let mut pod_list = Vec::with_capacity(PODS.len());
        for (idx, id) in PODS.into_iter().enumerate() {
            let whole_entity = world.spawn((Transform3d::IDENTITY, Mesh3d::new(Arc::clone(&seed_pod_assets[0]))));
            let split_entity = world.spawn((Transform3d::IDENTITY, Mesh3d::new(Arc::clone(&split_pod_assets[0]))));
            let fluff_entity = world.spawn((Transform3d::IDENTITY, Mesh3d::new(Arc::clone(&white_fluff_assets[0]))));
            show(world, split_entity, false);
            show(world, fluff_entity, false);
            let yaw = [0.35_f32, -0.45, 0.22][idx];
            pod_list.push(PodState {
                id,
                whole_entity,
                split_entity,
                fluff_entity,
                whole_lod: 0,
                split_lod: 0,
                fluff_lod: 0,
                yaw,
                at: Vec3::NAN,
                from: Vec3::NAN,
                split_at: Vec3::NAN,
                travel: 1.0,
                roll: 0.0,
                split_shown: false,
            });
        }
        let [p0, p1, p2]: [PodState; 3] = pod_list.try_into().map_err(|_| "expected three pods".to_owned())?;

        // 3. Burnt charcoal stick beside `charcoal_bowl` below `low_wall` (`Worn` morph 0..1).
        let stick_assets = [
            shapes::read(&folder, "burnt_stick_lod0.glb")?,
            shapes::read(&folder, "burnt_stick_lod1.glb")?,
            shapes::read(&folder, "burnt_stick_lod2.glb")?,
        ];
        let stick_raw = map.point(rpg_core::Vec3::new(BURNT_STICK_VILLAGE[0], BURNT_STICK_VILLAGE[1], 0.0));
        let stick_pos = stick_raw.with_y(ground.floor(stick_raw).unwrap_or(1.45) + 0.009);
        // Point burnt `+X` end slightly north-east toward `low_wall`.
        let stick_rot = east_rot * Quat::from_rotation_y(0.28);
        let stick_entity = world.spawn((
            Transform3d { translation: stick_pos, rotation: stick_rot, ..Transform3d::IDENTITY },
            Mesh3d::new(Arc::clone(&stick_assets[0])),
            shapes::pose("burnt_stick", 0.0),
        ));

        // 4. Tide twig and Uyai's planted leaf at the Landing water's edge.
        let twig_assets = load_lods(&folder, "tide_twig")?;
        let leaf_assets = load_lods(&folder, "planted_leaf")?;
        let twig_village = place.things.get("tide_twig").map_or(rpg_core::Vec3::new(36.72, 94.2, 0.0), |t| t.at);
        let twig_raw = map.point(rpg_core::Vec3::new(twig_village.x, twig_village.y, 0.0));
        let twig_pos = twig_raw.with_y(ground.floor(twig_raw).unwrap_or(-0.76));
        let twig_entity = world.spawn((
            Transform3d {
                translation: twig_pos,
                rotation: east_rot * Quat::from_rotation_y(0.2),
                ..Transform3d::IDENTITY
            },
            Mesh3d::new(Arc::clone(&twig_assets[0])),
        ));
        show(world, twig_entity, false);

        let leaf_raw = map.point(rpg_core::Vec3::new(twig_village.x + 0.09, twig_village.y - 0.05, 0.0));
        let leaf_pos = leaf_raw.with_y(ground.floor(leaf_raw).unwrap_or(twig_pos.y));
        let leaf_entity = world.spawn((
            Transform3d {
                translation: leaf_pos,
                rotation: east_rot * Quat::from_rotation_y(-0.35),
                ..Transform3d::IDENTITY
            },
            Mesh3d::new(Arc::clone(&leaf_assets[0])),
        ));
        show(world, leaf_entity, false);

        Ok(Self {
            stones_assets,
            stones_entity,
            stones_detail: PropDetail::for_node(detail, "stepping_stones", 0.34),
            stones_lod: 0,
            stones_wet_step: 0,
            stones_wetness: 0.0,
            stones_last_state: String::new(),
            stones_pos,
            seed_pod_assets,
            split_pod_assets,
            white_fluff_assets,
            seed_pod_detail: PropDetail::for_node(detail, "seed_pod", 0.17),
            split_pod_detail: PropDetail::for_node(detail, "split_pod", 0.17),
            white_fluff_detail: PropDetail::for_node(detail, "white_fluff", 0.17),
            pods: [p0, p1, p2],
            stick_assets,
            stick_entity,
            stick_detail: PropDetail::for_node(detail, "burnt_stick", 0.17),
            stick_lod: 0,
            stick_worn: 0.0,
            stick_pos,
            twig_assets,
            twig_entity,
            twig_detail: PropDetail::for_node(detail, "tide_twig", 0.17),
            twig_lod: 0,
            twig_pos,
            leaf_assets,
            leaf_entity,
            leaf_detail: PropDetail::for_node(detail, "planted_leaf", 0.17),
            leaf_lod: 0,
            leaf_pos,
        })
    }

    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        rules: &Rules,
        map: &Map,
        ground: &Ground,
        eye: Vec3,
        fov_y: f32,
    ) {
        self.follow_stones(world, rules, eye, fov_y);
        self.follow_pods(world, rules, map, ground, eye, fov_y);
        self.follow_stick(world, rules, eye, fov_y);
        self.follow_twig_and_leaf(world, rules, eye, fov_y);
    }

    fn follow_stones(&mut self, world: &mut World, rules: &Rules, eye: Vec3, fov_y: f32) {
        let state = &rules.scenario.state;
        let status = state.things.get("stepping_stones").and_then(|t| t.is.as_deref()).unwrap_or("dry");
        if status != self.stones_last_state {
            self.stones_last_state.clear();
            self.stones_last_state.push_str(status);
            match status {
                "soaked" => self.stones_wetness = 1.0,
                "wet" => self.stones_wetness = self.stones_wetness.max(0.55),
                _ => {}
            }
        }
        // Ease wetness smoothly back toward dry over the 60 s drying window.
        let floor_wet = match status {
            "soaked" => 0.55,
            "wet" => 0.15,
            _ => 0.0,
        };
        let drain = if status == "dry" { TICK * 0.25 } else { TICK / DRY_SECONDS };
        self.stones_wetness = (self.stones_wetness - drain).max(floor_wet);

        let next_lod = self.stones_detail.choose(eye.distance(self.stones_pos), fov_y, self.stones_lod);
        #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "0..=4 bucket")]
        let next_step = ((self.stones_wetness * (WET_STEPS - 1) as f32).round() as usize).min(WET_STEPS - 1);
        if next_lod != self.stones_lod || next_step != self.stones_wet_step {
            self.stones_lod = next_lod;
            self.stones_wet_step = next_step;
            if let Some(mesh) = world.get_component_mut::<Mesh3d>(self.stones_entity) {
                mesh.asset = Arc::clone(&self.stones_assets[usize::from(next_lod)][next_step]);
            }
        }
    }

    fn follow_pods(&mut self, world: &mut World, rules: &Rules, map: &Map, ground: &Ground, eye: Vec3, fov_y: f32) {
        let state = &rules.scenario.state;
        let place = rules.content.place(state);
        let east_rot = east_rotation(map);

        for pod in &mut self.pods {
            let Some(def) = place.things.get(pod.id) else { continue };
            let changed = state.things.get(pod.id);
            let status = changed.and_then(|t| t.is.as_deref()).or(def.state.as_deref()).unwrap_or("whole");
            let village_at = changed.and_then(|t| t.at).unwrap_or(def.at);
            let raw = map.point(rpg_core::Vec3::new(village_at.x, village_at.y, 0.0));
            let floor_y = ground.floor(raw).unwrap_or(0.0);
            let target = raw.with_y(floor_y);

            if !pod.at.is_finite() {
                pod.at = target;
                pod.from = target;
                pod.split_at = target;
                pod.travel = 1.0;
                pod.split_shown = status == "split";
            } else if pod.at.with_y(0.0).distance(target.with_y(0.0)) > 0.05 {
                pod.from = pod.at;
                pod.at = target;
                pod.travel = 0.0;
                pod.split_shown = false;
                let dir = (target - pod.from).with_y(0.0).normalize_or(Vec3::X);
                // Orient rolling axis (+X) perpendicular to travel so the pod rolls forward along the path.
                pod.yaw = (-dir.z).atan2(dir.x) + std::f32::consts::FRAC_PI_2;
            }

            if pod.travel < 1.0 {
                pod.travel = (pod.travel + TICK / KICK_SECONDS).min(1.0);
                pod.roll += TICK * 14.0;
                if pod.travel >= 1.0 && status == "split" {
                    pod.split_at = pod.at;
                    pod.split_shown = true;
                }
            } else if status == "split" && !pod.split_shown {
                pod.split_at = pod.at;
                pod.split_shown = true;
            }

            let is_split = status == "split" && pod.split_shown;
            show(world, pod.whole_entity, !is_split);
            show(world, pod.split_entity, is_split);
            show(world, pod.fluff_entity, is_split);

            if !is_split {
                let hop = pod.from.distance(pod.at) * 0.14 * pod.travel * (1.0 - pod.travel);
                let pos = pod.from.lerp(pod.at, pod.travel) + Vec3::Y * (0.026 + hop);
                let rot = east_rot * Quat::from_rotation_y(pod.yaw) * Quat::from_rotation_x(pod.roll);
                put(world, pod.whole_entity, Transform3d { translation: pos, rotation: rot, ..Transform3d::IDENTITY });
                update_prop_lod(
                    world,
                    pod.whole_entity,
                    &self.seed_pod_assets,
                    self.seed_pod_detail,
                    &mut pod.whole_lod,
                    eye.distance(pos),
                    fov_y,
                );
            } else {
                let split_pos = pod.split_at + Vec3::Y * 0.030;
                let split_rot = east_rot * Quat::from_rotation_y(pod.yaw);
                put(
                    world,
                    pod.split_entity,
                    Transform3d { translation: split_pos, rotation: split_rot, ..Transform3d::IDENTITY },
                );
                let fluff_origin = pod.split_at + split_rot * Vec3::new(0.056, 0.0, 0.041);
                let fluff_mid = fluff_origin + split_rot * Vec3::new(0.10, 0.0, -0.11);
                let fluff_far = fluff_origin + split_rot * Vec3::new(0.20, 0.0, -0.21);
                let fluff_y = [fluff_origin, fluff_mid, fluff_far]
                    .into_iter()
                    .filter_map(|p| ground.floor(p))
                    .fold(pod.split_at.y, f32::max);
                let fluff_pos = fluff_origin.with_y(fluff_y + 0.005);
                put(
                    world,
                    pod.fluff_entity,
                    Transform3d { translation: fluff_pos, rotation: split_rot, ..Transform3d::IDENTITY },
                );
                let dist = eye.distance(split_pos);
                update_prop_lod(
                    world,
                    pod.split_entity,
                    &self.split_pod_assets,
                    self.split_pod_detail,
                    &mut pod.split_lod,
                    dist,
                    fov_y,
                );
                update_prop_lod(
                    world,
                    pod.fluff_entity,
                    &self.white_fluff_assets,
                    self.white_fluff_detail,
                    &mut pod.fluff_lod,
                    dist,
                    fov_y,
                );
            }
        }
    }

    fn follow_stick(&mut self, world: &mut World, rules: &Rules, eye: Vec3, fov_y: f32) {
        let low_wall = rules.scenario.state.things.get("low_wall").and_then(|t| t.is.as_deref()).unwrap_or("bare");
        let target_worn = match low_wall {
            "bare" => 0.0_f32,
            "marked" => 0.65_f32,
            _ => 1.0_f32,
        };
        let next_lod = self.stick_detail.choose(eye.distance(self.stick_pos), fov_y, self.stick_lod);
        let lod_changed = next_lod != self.stick_lod;
        if lod_changed {
            self.stick_lod = next_lod;
            if let Some(mesh) = world.get_component_mut::<Mesh3d>(self.stick_entity) {
                mesh.asset = Arc::clone(&self.stick_assets[usize::from(next_lod)]);
            }
        }
        if lod_changed || (target_worn - self.stick_worn).abs() > 1e-4 {
            self.stick_worn = target_worn;
            put(world, self.stick_entity, shapes::pose("burnt_stick", self.stick_worn));
        }
    }

    fn follow_twig_and_leaf(&mut self, world: &mut World, rules: &Rules, eye: Vec3, fov_y: f32) {
        let state = &rules.scenario.state;
        let status = state.things.get("tide_twig").and_then(|t| t.is.as_deref()).unwrap_or("lying");
        let twig_standing = matches!(status, "standing" | "high_and_dry");
        show(world, self.twig_entity, twig_standing);
        if twig_standing {
            update_prop_lod(
                world,
                self.twig_entity,
                &self.twig_assets,
                self.twig_detail,
                &mut self.twig_lod,
                eye.distance(self.twig_pos),
                fov_y,
            );
        }

        let uyai_planted = state.cast.get(UYAI).is_some_and(|u| u.did.get("stand_a_twig_up").copied().unwrap_or(0) > 0);
        let leaf_visible = uyai_planted && status != "carried_off";
        show(world, self.leaf_entity, leaf_visible);
        if leaf_visible {
            update_prop_lod(
                world,
                self.leaf_entity,
                &self.leaf_assets,
                self.leaf_detail,
                &mut self.leaf_lod,
                eye.distance(self.leaf_pos),
                fov_y,
            );
        }
    }

    #[cfg(test)]
    pub(crate) fn pod_position(&self, id: &str) -> Option<Vec3> {
        self.pods.iter().find(|p| p.id == id).map(|p| p.at)
    }

    #[cfg(test)]
    pub(crate) fn stick_position(&self) -> Vec3 {
        self.stick_pos
    }

    #[cfg(test)]
    pub(crate) fn twig_position(&self) -> Vec3 {
        self.twig_pos
    }
}

fn update_prop_lod(
    world: &mut World,
    entity: Entity,
    assets: &[Arc<Asset>; LODS],
    detail: PropDetail,
    current: &mut u8,
    distance: f32,
    fov_y: f32,
) {
    let next = detail.choose(distance, fov_y, *current);
    if next != *current {
        *current = next;
        if let Some(mesh) = world.get_component_mut::<Mesh3d>(entity) {
            mesh.asset = Arc::clone(&assets[usize::from(next)]);
        }
    }
}

fn load_lods(folder: &Path, stem: &str) -> Result<[Arc<Asset>; LODS], String> {
    Ok([
        read_model(&folder.join(format!("{stem}_lod0.glb")))?,
        read_model(&folder.join(format!("{stem}_lod1.glb")))?,
        read_model(&folder.join(format!("{stem}_lod2.glb")))?,
    ])
}

/// Builds 5 material-factor variants (`dry` .. `soaked`) of one `stepping_stones_lodN.glb`
/// in memory, sharing its external `.ktx2` textures through the engine's image cache.
fn load_stone_variants(
    folder: &Path,
    file: &str,
    ramps: [(f64, f64); WET_STEPS],
) -> Result<[Arc<Asset>; WET_STEPS], String> {
    let path = folder.join(file);
    let bytes = std::fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    let json_len = match bytes.get(..20) {
        Some([b'g', b'l', b'T', b'F', _, _, _, _, _, _, _, _, a, b, c, d, b'J', b'S', b'O', b'N']) => {
            u32::from_le_bytes([*a, *b, *c, *d]) as usize
        }
        _ => return Err(format!("{file}: expected a binary glTF")),
    };
    let json_end = 20 + json_len;
    let base_doc: Value =
        serde_json::from_slice(bytes.get(20..json_end).ok_or("short JSON")?).map_err(|e| e.to_string())?;
    let bin_header = json_end.next_multiple_of(4);
    let bin_len = match bytes.get(bin_header..bin_header + 8) {
        Some([a, b, c, d, b'B', b'I', b'N', 0]) => u32::from_le_bytes([*a, *b, *c, *d]) as usize,
        _ => return Err(format!("{file}: missing BIN chunk")),
    };
    let bin = bytes.get(bin_header + 8..bin_header + 8 + bin_len).ok_or("short BIN")?;

    let mut out = Vec::with_capacity(WET_STEPS);
    let mut tex_cache: HashMap<String, Vec<u8>> = HashMap::new();
    for (colour, roughness) in ramps {
        let mut doc = base_doc.clone();
        doc["buffers"][0]["uri"] = json!("stones.bin");
        if let Some(materials) = doc["materials"].as_array_mut() {
            for mat in materials {
                let alpha = mat["pbrMetallicRoughness"]["baseColorFactor"]
                    .as_array()
                    .and_then(|arr| arr.get(3))
                    .and_then(Value::as_f64)
                    .unwrap_or(1.0);
                mat["pbrMetallicRoughness"]["baseColorFactor"] = json!([colour, colour, colour, alpha]);
                mat["pbrMetallicRoughness"]["roughnessFactor"] = json!(roughness);
            }
        }
        let json_bytes = serde_json::to_vec(&doc).map_err(|e| e.to_string())?;
        let asset = Asset::from_slice_with(&json_bytes, |name| {
            if name == "stones.bin" {
                return Ok(bin.to_vec());
            }
            if let Some(cached) = tex_cache.get(name) {
                return Ok(cached.clone());
            }
            let p = folder.join(name);
            let bytes = std::fs::read(&p).map_err(|e| format!("{}: {e}", p.display()))?;
            tex_cache.insert(name.to_owned(), bytes.clone());
            Ok(bytes)
        })
        .map_err(|e| format!("{file}: {e}"))?;
        out.push(Arc::new(asset));
    }
    out.try_into().map_err(|_| "expected five stone variants".to_owned())
}

fn east_rotation(map: &Map) -> Quat {
    let x = map.direction(rpg_core::Vec3::new(1.0, 0.0, 0.0)).with_y(0.0).normalize_or(Vec3::X);
    Quat::from_rotation_y((-x.z).atan2(x.x))
}

#[cfg(test)]
mod tests {
    use std::path::Path;

    use leptoskit_game::leptoskit_3d::AntiAliasing;
    use leptoskit_game::{Camera3d, GameRenderer3d};
    use rpg_core::Action;

    use super::*;
    use crate::files::tests::library;
    use crate::play::{Finish, Game, app};
    use crate::rules::{Rules, Who};

    #[test]
    #[ignore = "needs sealed shore-01 pack"]
    fn shore_things_load_switch_lods_and_mirror_rules() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let rules = Rules::new(lib.content.clone(), scenario, Who::Hands);
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut game_app = app(rules, &place, &art, false, finish).expect("game");

        let fov = 40.2_f32.to_radians();
        // Verify detail.exception thresholds from village.toml (`0.34` stones, `0.17` small things, max_level = 2).
        {
            let game = game_app.world().get::<Game>().expect("game");
            let shore = game.shore.as_ref().expect("shore");
            // Stepping stones: LOD0 < 6.2 m, LOD1 ~6.2..11.6 m, LOD2 > 11.6 m (never LOD3).
            assert_eq!(shore.stones_detail.choose(2.0, fov, 0), 0);
            assert_eq!(shore.stones_detail.choose(8.0, fov, 0), 1);
            assert_eq!(shore.stones_detail.choose(15.0, fov, 0), 2);
            assert_eq!(shore.stones_detail.choose(80.0, fov, 0), 2);
            // Small things: LOD0 < 3.1 m, LOD1 ~3.1..5.8 m, LOD2 > 5.8 m (never LOD3).
            for detail in [
                shore.seed_pod_detail,
                shore.split_pod_detail,
                shore.white_fluff_detail,
                shore.stick_detail,
                shore.twig_detail,
                shore.leaf_detail,
            ] {
                assert_eq!(detail.choose(1.5, fov, 0), 0);
                assert_eq!(detail.choose(4.2, fov, 0), 1);
                assert_eq!(detail.choose(8.0, fov, 0), 2);
                assert_eq!(detail.choose(80.0, fov, 0), 2);
            }
        }

        // 1. Kick `home_pod` -> skips/rolls and swaps to `split_pod` + `white_fluff`.
        {
            let pod_at =
                lib.content.place(&game_app.world().get::<Game>().expect("g").rules.scenario.state).things["home_pod"]
                    .at;
            let game = game_app.world_mut().get_mut::<Game>().expect("g");
            let hero = game.rules.scenario.state.cast.get_mut(rpg_core::HERO).expect("hero");
            hero.at = rpg_core::Vec3::new(pod_at.x - 0.6, pod_at.y - 0.4, 0.0);
            let _ = game
                .rules
                .scenario
                .step(&game.rules.content, Some(&Action::Look(rpg_core::Heading::toward("home_pod"))));
            let ev = game.rules.scenario.step(&game.rules.content, Some(&Action::Use(Some("kick_a_pod".into()))));
            assert!(ev.iter().all(|e| !matches!(e, rpg_core::Event::Refused { .. })), "kick refused: {ev:?}");
        }
        for _ in 0..45 {
            game_app.step_fixed();
        }
        {
            let world = game_app.world();
            let shore = world.get::<Game>().expect("g").shore.as_ref().expect("shore");
            assert!(!world.get_component::<Mesh3d>(shore.pods[2].whole_entity).expect("m").visible);
            assert!(world.get_component::<Mesh3d>(shore.pods[2].split_entity).expect("m").visible);
            assert!(world.get_component::<Mesh3d>(shore.pods[2].fluff_entity).expect("m").visible);
        }

        // 2. Mark `low_wall` -> raises `burnt_stick` Worn morph key.
        {
            let game = game_app.world_mut().get_mut::<Game>().expect("g");
            game.rules.scenario.state.things.insert(
                "low_wall".into(),
                rpg_core::Changed { is: Some("marked".into()), ..rpg_core::Changed::default() },
            );
        }
        game_app.step_fixed();
        assert!(game_app.world().get::<Game>().expect("g").shore.as_ref().expect("s").stick_worn > 0.5);

        // 3. Stand `tide_twig` up and let Uyai copy -> shows both `tide_twig` and `planted_leaf`.
        {
            let game = game_app.world_mut().get_mut::<Game>().expect("g");
            game.rules.scenario.state.things.insert(
                "tide_twig".into(),
                rpg_core::Changed { is: Some("standing".into()), ..rpg_core::Changed::default() },
            );
            game.rules.scenario.state.cast.get_mut(UYAI).expect("uyai").did.insert("stand_a_twig_up".into(), 1);
        }
        game_app.step_fixed();
        {
            let world = game_app.world();
            let shore = world.get::<Game>().expect("g").shore.as_ref().expect("shore");
            assert!(world.get_component::<Mesh3d>(shore.twig_entity).expect("twig").visible);
            assert!(world.get_component::<Mesh3d>(shore.leaf_entity).expect("leaf").visible);
        }

        // 4. Soak `stepping_stones` -> switches to dark/glossy variant and eases downward.
        {
            let game = game_app.world_mut().get_mut::<Game>().expect("g");
            game.rules.scenario.state.things.insert(
                "stepping_stones".into(),
                rpg_core::Changed { is: Some("soaked".into()), ..rpg_core::Changed::default() },
            );
        }
        game_app.step_fixed();
        assert_eq!(game_app.world().get::<Game>().expect("g").shore.as_ref().expect("s").stones_wet_step, 4);
    }

    #[test]
    #[ignore = "needs sealed shore-01, GPU, and RPG_OUT"]
    fn shore_stills_on_modelled_ground() {
        let out = std::env::var_os("RPG_OUT").expect("RPG_OUT is a folder");
        let out = Path::new(&out);
        std::fs::create_dir_all(out).expect("mkdir");
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();

        let (w, h) = (1920_u32, 1080_u32);
        let mut renderer = GameRenderer3d::new().expect("GPU");
        let shoot = |renderer: &mut GameRenderer3d,
                     world: &mut World,
                     eye_entity: Entity,
                     from: Vec3,
                     at: Vec3,
                     fov_deg: f32,
                     file: &str| {
            put(world, eye_entity, Transform3d::from_translation(from).looking_at(at, Vec3::Y));
            if let Some(cam) = world.get_component::<Camera3d>(eye_entity) {
                put(world, eye_entity, Camera3d { fov_y: fov_deg.to_radians(), ..*cam });
            }
            if let Some(game) = world.get_mut::<Game>() {
                game.camera.is_free = true;
                game.camera.look_from(from, at);
            }
            let mut rgba = Vec::new();
            for _ in 0..12 {
                rgba = renderer.render_frame(world, None, w, h).expect("render");
            }
            image::RgbaImage::from_raw(w, h, rgba).expect("rgba").save(out.join(file)).expect("save");
            println!("wrote {}", out.join(file).display());
        };

        let mut scenario = lib.scenario("quest2-wall").expect("wall");
        // Show `home_pod` split + fluff on the path home, `burnt_stick` worn by `low_wall`,
        // and `tide_twig` + Uyai's `planted_leaf` on the Landing mud bank.
        scenario
            .state
            .things
            .insert("home_pod".into(), rpg_core::Changed { is: Some("split".into()), ..rpg_core::Changed::default() });
        scenario
            .state
            .things
            .insert("low_wall".into(), rpg_core::Changed { is: Some("marked".into()), ..rpg_core::Changed::default() });
        scenario.state.things.insert(
            "tide_twig".into(),
            rpg_core::Changed { is: Some("standing".into()), ..rpg_core::Changed::default() },
        );
        scenario.state.cast.get_mut(UYAI).expect("uyai").did.insert("stand_a_twig_up".into(), 1);

        let rules = Rules::new(lib.content, scenario, Who::Hands);
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut app = app(rules, &place, &art, false, finish).expect("app");
        for _ in 0..10 {
            app.step_fixed();
        }
        let (eye_e, pod_pos, stick_pos, twig_pos, dir_west, dir_sw) = {
            let g = app.world().get::<Game>().expect("g");
            let s = g.shore.as_ref().expect("shore");
            (
                g.eye_entity(),
                s.pod_position("home_pod").expect("home_pod"),
                s.stick_position(),
                s.twig_position(),
                g.map_direction(rpg_core::Vec3::new(-1.0, -0.3, 0.0)).with_y(0.0).normalize(),
                g.map_direction(rpg_core::Vec3::new(-0.7, -0.7, 0.0)).with_y(0.0).normalize(),
            )
        };
        shoot(
            &mut renderer,
            app.world_mut(),
            eye_e,
            pod_pos + dir_sw * 0.65 + Vec3::Y * 0.42,
            pod_pos + Vec3::Y * 0.03,
            36.0,
            "engine_shore_pod.png",
        );
        shoot(
            &mut renderer,
            app.world_mut(),
            eye_e,
            stick_pos + dir_west * 0.55 + Vec3::Y * 0.32,
            stick_pos + Vec3::Y * 0.02,
            32.0,
            "engine_shore_stick.png",
        );
        shoot(
            &mut renderer,
            app.world_mut(),
            eye_e,
            twig_pos + dir_west * 0.62 + Vec3::Y * 0.34,
            twig_pos + Vec3::Y * 0.10,
            36.0,
            "engine_shore_twig.png",
        );
    }
}
