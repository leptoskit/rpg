//! A village pack shares one transform between the picture, feet, camera and all detail levels.
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError};

use leptoskit_game::glam::{Quat, Vec2, Vec3};
use leptoskit_game::leptoskit_3d::gltf::LoadError;
use leptoskit_game::leptoskit_3d::{Asset, Piece, ProceduralMaterial};
use leptoskit_game::{Entity, Mesh3d, MeshCollider, Parts3d, Transform3d, TriangleMesh, World};
use rpg_core::{Detail, Place};
use rpg_look::MaterialKind;
use serde::Deserialize;
use serde_json::{Value, json};

use crate::ground::Ground;
use crate::lod::{self, LevelSet};
use crate::map::Map;
use crate::seam::{self, APRON, Fit};

pub(crate) struct PlaceModel {
    path: PathBuf,
    loose: BTreeMap<String, Loose>,
    pub(crate) asset: Arc<Asset>,
    pub(crate) place: Transform3d,
}

struct Loose {
    at: Transform3d,
    asset: Arc<Asset>,
    shape: MeshCollider,
}

impl PlaceModel {
    /// Apply pack-specific changes only to the in-memory glTF document.
    pub(crate) fn load<T>(
        path: PathBuf,
        place: Transform3d,
        movable: &BTreeSet<String>,
        fit: Option<Fit<'_>>,
        prepare: impl FnOnce(&mut Value) -> Result<T, String>,
    ) -> Result<(Self, T), String> {
        let failed = |e| format!("{}: {e}", path.display());
        let (mut doc, start, end) = lod::read_glb_json(&path).map_err(failed)?;
        let data = prepare(&mut doc).map_err(failed)?;
        let folder = path.parent().ok_or("no model directory")?;
        // Leave each anchor in the hierarchy so a seed inherits both its pit and board.
        // Only the geometry is detached. Static collision and detail levels never own it.
        let mut detached = BTreeMap::new();
        for node in doc["nodes"].as_array_mut().ok_or("missing place nodes")? {
            if let Some(name) = node["name"].as_str().filter(|name| movable.contains(*name)) {
                let mesh = node["mesh"]
                    .as_u64()
                    .and_then(|i| usize::try_from(i).ok())
                    .ok_or_else(|| failed(format!("no mesh for {name}")))?;
                detached.insert(name.to_owned(), mesh);
                node.as_object_mut().expect("named node").remove("mesh");
            }
        }
        let mut bin = lod::read_glb_bin(&path, start, end).map_err(failed)?;
        let has_fit = fit.is_some();
        let square_rim = match fit {
            Some(Fit::Square(rim)) => Some(rim),
            _ => None,
        };
        let pre_fit_json = if square_rim.is_some() {
            Some(serde_json::to_vec(&doc).map_err(|e| failed(e.to_string()))?)
        } else {
            None
        };
        if let Some(fit) = fit {
            seam::fit(&mut doc, &mut bin, fit).map_err(failed)?;
        }
        let tex_cache = lod::TexCache::default();
        let asset = if let Some(rim) = square_rim {
            let pre_fit_json = pre_fit_json.expect("pre-fit JSON saved for Square");
            doc["buffers"][0]["uri"] = json!("lod.bin");
            let fitted_json = serde_json::to_vec(&doc).map_err(|e| failed(e.to_string()))?;
            let initial = Mutex::new(Some((fitted_json, bin.clone())));
            let reload_path = path.clone();
            let reload_folder = folder.to_path_buf();
            let cache_weak = tex_cache.weak();
            Arc::new(
                Asset::reloadable(move || {
                    if let Some((json_bytes, first_bin)) = initial.lock().unwrap_or_else(PoisonError::into_inner).take()
                    {
                        return lod::load_json_bytes_owned(&json_bytes, first_bin, &reload_folder, cache_weak.clone())
                            .map_err(LoadError::Resource);
                    }
                    let mut reload_doc: Value =
                        serde_json::from_slice(&pre_fit_json).map_err(|e| LoadError::Resource(e.to_string()))?;
                    let mut reload_bin = lod::read_glb_bin(&reload_path, start, end).map_err(LoadError::Resource)?;
                    seam::fit(&mut reload_doc, &mut reload_bin, Fit::Square(rim)).map_err(LoadError::Resource)?;
                    lod::load_model_owned_weak(&mut reload_doc, reload_bin, &reload_folder, cache_weak.clone())
                        .map_err(LoadError::Resource)
                })
                .map_err(|e| failed(e.to_string()))?,
            )
        } else if !has_fit {
            doc["buffers"][0]["uri"] = json!("lod.bin");
            let doc_json = serde_json::to_vec(&doc).map_err(|e| failed(e.to_string()))?;
            let initial_bin = Mutex::new(Some(if movable.is_empty() { std::mem::take(&mut bin) } else { bin.clone() }));
            let reload_path = path.clone();
            let reload_folder = folder.to_path_buf();
            let cache_weak = tex_cache.weak();
            Arc::new(
                Asset::reloadable(move || {
                    let reload_bin = match initial_bin.lock().unwrap_or_else(PoisonError::into_inner).take() {
                        Some(first_bin) => first_bin,
                        None => lod::read_glb_bin(&reload_path, start, end).map_err(LoadError::Resource)?,
                    };
                    lod::load_json_bytes_owned(&doc_json, reload_bin, &reload_folder, cache_weak.clone())
                        .map_err(LoadError::Resource)
                })
                .map_err(|e| failed(e.to_string()))?,
            )
        } else {
            Arc::new(lod::load_model_cached(&mut doc, &bin, folder, &tex_cache).map_err(failed)?)
        };
        let mut loose = BTreeMap::new();
        if !movable.is_empty() {
            let parts: Vec<_> = asset.parts().collect();
            let meshes = doc["meshes"].take();
            doc["scenes"] = json!([{"nodes":[0]}]);
            doc["scene"] = json!(0);
            doc["nodes"] = json!([{"mesh":0}]);
            // Repeated seeds, windfalls and fruit share geometry, never a transform.
            let mut shapes = BTreeMap::new();
            for name in movable {
                let mesh = *detached.get(name).ok_or_else(|| failed(format!("missing movable {name}")))?;
                let part =
                    parts.iter().find(|p| p.name == name).ok_or_else(|| failed(format!("missing anchor {name}")))?;
                let mut matrix = part.rest.to_matrix();
                let mut parent = part.parent;
                while let Some(i) = parent {
                    matrix = parts[i].rest.to_matrix() * matrix;
                    parent = parts[i].parent;
                }
                let (scale, rotation, translation) = (place.to_matrix() * matrix).to_scale_rotation_translation();
                let at = Transform3d { scale, rotation, translation };
                if let std::collections::btree_map::Entry::Vacant(entry) = shapes.entry(mesh) {
                    let mut prop_doc = doc.clone();
                    prop_doc["meshes"] = json!([meshes[mesh]]);
                    lod::prune_unused_materials(&mut prop_doc);
                    prop_doc["buffers"][0]["uri"] = json!("lod.bin");
                    let prop_json = serde_json::to_vec(&prop_doc).map_err(|e| failed(e.to_string()))?;
                    let initial_bin = Mutex::new(Some(bin.clone()));
                    let reload_path = path.clone();
                    let reload_folder = folder.to_path_buf();
                    let cache_weak = tex_cache.weak();
                    let item = Arc::new(
                        Asset::reloadable(move || {
                            let reload_bin = match initial_bin.lock().unwrap_or_else(PoisonError::into_inner).take() {
                                Some(first_bin) => first_bin,
                                None => lod::read_glb_bin(&reload_path, start, end).map_err(LoadError::Resource)?,
                            };
                            lod::load_json_bytes_owned(&prop_json, reload_bin, &reload_folder, cache_weak.clone())
                                .map_err(LoadError::Resource)
                        })
                        .map_err(|e| failed(e.to_string()))?,
                    );
                    let shape = TriangleMesh::new(item.pieces()).map_err(|e| failed(format!("{name}: {e}")))?;
                    entry.insert((item, MeshCollider::new(Arc::new(shape)).on_layers(crate::ground::HARD)));
                }
                let (item, shape) = shapes[&mesh].clone();
                loose.insert(name.clone(), Loose { at, asset: item, shape });
            }
        }
        Ok((Self { path, asset, place, loose }, data))
    }

    pub(crate) fn spawn(&self, world: &mut World, parts: Parts3d) -> Entity {
        world.spawn((self.place, Mesh3d::new(Arc::clone(&self.asset)), parts))
    }

    pub(crate) fn levels(
        &self,
        world: &mut World,
        entity: Entity,
        detail: &Detail,
        pinned: &BTreeSet<String>,
    ) -> Result<Option<LevelSet>, String> {
        LevelSet::new(world, entity, &self.asset, &self.path, self.place, detail, pinned)
    }
}

// Viewed from the Square, the original bank and tree cards stand in front of the Shed.
pub(crate) const BACKDROP: &[&str] = &[
    "forest behind the path",
    "forest trunks",
    "crowns on the bend.002",
    "crowns on the bend.003",
    "turning bank.002",
    "turning bank.003",
    seam::BANK[0],
    seam::BANK[1],
];

pub(crate) fn bank(landing: &rpg_look::Place, map: &Map) -> Result<Asset, String> {
    let path = landing.model_path();
    let (mut doc, start, end) = lod::read_glb_json(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut bin = lod::read_glb_bin(&path, start, end).map_err(|e| format!("{}: {e}", path.display()))?;
    seam::fit(&mut doc, &mut bin, Fit::Bank(map))?;
    let keep = seam::BANK.map(str::to_owned).into();
    let tex_cache = lod::TexCache::default();
    lod::load_pruned_owned(bin, &mut doc, &keep, path.parent().ok_or("no bank folder")?, &tex_cache)
}

const SQUARE: &str = "square-real/clay-root/shared/square_lod0.glb";

pub(crate) struct Square {
    model: PlaceModel,
}

impl Square {
    pub(crate) fn load(art: &Path, village: &Place, map: &Map, ground: &mut Ground) -> Result<Self, String> {
        // The west edge of the swept tiles meets the existing bank on the path to Home.
        let place = map.placement(&Map::new(village, "square")?, 3.136);
        #[derive(Deserialize)]
        struct Look {
            movable_nodes: BTreeSet<String>,
        }
        let path = art.join(SQUARE);
        let look = path.with_file_name("look.json");
        let manifest: Look =
            serde_json::from_slice(&std::fs::read(&look).map_err(|e| format!("{}: {e}", look.display()))?)
                .map_err(|e| format!("{}: {e}", look.display()))?;
        let lip = |z| {
            let p = place.translation + place.rotation * Vec3::new(-16.01, 0., z);
            ground.height(p).map(|y| y - place.translation.y).ok_or("missing Home verge")
        };
        let rim = [lip(-5.99)?, lip(19.99)?];
        let (mut model, ()) =
            PlaceModel::load(path, place, &manifest.movable_nodes, Some(Fit::Square(rim)), |_| Ok(()))?;
        let nodes = BTreeMap::from([
            (APRON.into(), MaterialKind::Debris),
            ("woodland".into(), MaterialKind::Debris),
            ("forest_stems".into(), MaterialKind::Debris),
            ("grit".into(), MaterialKind::Debris),
            ("understorey".into(), MaterialKind::Brush),
            ("verge_plants".into(), MaterialKind::Brush),
            ("verge_sprays".into(), MaterialKind::Brush),
            ("ceiba_crown".into(), MaterialKind::Brush),
        ]);
        ground.add_place(&model.asset, place, &BTreeMap::new(), &nodes, |piece| {
            piece.node().starts_with("square_ground") || piece.node() == "clay_hall"
        })?;
        clay_edges(ground, &model)?;
        for (name, item) in &mut model.loose {
            if name == "hanging_gourd" {
                item.shape.layer = 0;
                continue;
            }
            if name == "broom" {
                // Rest the abandoned broom on the swept clay, with its fan flat.
                // Turn the 67.35° pack camera's right vector onto X before tipping the ribs.
                item.at.rotation =
                    place.rotation * Quat::from_rotation_x(1.67) * Quat::from_rotation_y(22.65_f32.to_radians());
                let low = item
                    .asset
                    .pieces()
                    .flat_map(|p| p.triangles())
                    .flatten()
                    .map(|v| {
                        let p = item.at.to_matrix().transform_point3(v);
                        ground.height(p).map(|y| p.y - y)
                    })
                    .try_fold(f32::INFINITY, |low, gap| gap.map(|gap| low.min(gap)))
                    .ok_or("broom lies beyond the clay")?;
                item.at.translation.y -= low;
            }
            ground.add_loose(item.at, item.shape.clone());
        }
        Ok(Self { model })
    }

    pub(crate) fn spawn(self, world: &mut World, detail: &Detail) -> Result<Option<LevelSet>, String> {
        let entity = self.model.spawn(world, Parts3d::default());
        let mut extras = Vec::new();
        for (name, item) in &self.model.loose {
            let mut mesh = Mesh3d::new(Arc::clone(&item.asset));
            mesh.visible = name != "hanging_gourd";
            let visible = mesh.visible;
            let id = world.spawn((name.clone(), item.at, mesh, item.shape.clone()));
            if visible {
                extras.push(id);
            }
        }
        let place = self.model.place;
        // The pack includes a distant tree line for this view. Keep it out of the creek and Home views.
        let centre = place.translation + place.rotation * Vec3::Z * 12.;
        Ok(self
            .model
            .levels(world, entity, detail, &seam::TREES.into_iter().chain([APRON]).map(str::to_owned).collect())?
            .map(|levels| levels.within(centre, 32., extras)))
    }
}

/// Only the inner apron is walkable. The rest closes the horizon beyond the village.
fn clay_edges(ground: &mut Ground, model: &PlaceModel) -> Result<(), String> {
    let apron = model.asset.pieces().find(|piece| piece.node() == APRON).ok_or("missing outer yard")?;
    let mesh = collision_patch(apron, model.place, |p| (-16.0..=36.).contains(&p.x) && (-52.0..=40.).contains(&p.z))?;
    let empty = BTreeMap::new();
    ground.add_place(&mesh, Transform3d::IDENTITY, &empty, &empty, |_| true)
}

/// Collision only. The full mesh still draws when looking out of its own place.
pub(crate) fn collision_patch(
    piece: Piece<'_>,
    place: Transform3d,
    keep: impl Fn(&Vec3) -> bool,
) -> Result<Asset, String> {
    let mut points = Vec::new();
    let mut uvs = Vec::new();
    let mut indices = Vec::new();
    for triangle in piece.triangles() {
        if triangle.iter().all(&keep) {
            for p in triangle {
                indices.push(u32::try_from(points.len()).map_err(|_| "too many collider vertices")?);
                points.push(place.translation + place.rotation * p);
                uvs.push(Vec2::new(p.x, p.z));
            }
        }
    }
    Ok(Asset::from_mesh_data(
        piece.node(),
        &points,
        &vec![Vec3::Y; points.len()],
        &uvs,
        &indices,
        ProceduralMaterial::new(),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::files::tests::library;
    use crate::home::Home;

    #[test]
    fn a_truncated_pack_names_the_file_and_the_missing_chunk() {
        let path = std::env::temp_dir().join(format!("rpg-short-{}.glb", std::process::id()));
        let header = b"glTF\x02\0\0\0\x24\0\0\0\x04\0\0\0JSON{}  \x04\0\0\0BIN\0";
        std::fs::write(&path, header).expect("short pack");
        let result = PlaceModel::load(path.clone(), Transform3d::IDENTITY, &BTreeSet::new(), None, |_| Ok(()));
        std::fs::remove_file(&path).expect("remove short pack");
        assert_eq!(result.err(), Some(format!("{}: short BIN chunk", path.display())));
    }

    #[test]
    fn adding_a_place_replaces_cached_heights_only_under_its_tiles() {
        let mut ground = crate::play::tests::yard(None);
        let step = Transform3d::from_translation(Vec3::new(5., 0.3, 0.));
        let tile = Asset::plane(2., 2., 1, ProceduralMaterial::new());
        let empty = BTreeMap::new();
        assert!(ground.floor(step.translation).expect("yard").abs() < 0.001);
        ground.add_place(&tile, step, &empty, &empty, |_| true).expect("lay the step");
        assert!((ground.floor(step.translation).expect("step") - 0.3).abs() < 0.001);
        assert!(ground.floor(Vec3::ZERO).expect("beside the step").abs() < 0.001);
    }

    #[test]
    fn the_shed_and_the_tree_share_the_village_frame() {
        let lib = library();
        let scenario = lib.scenario("quest1-start").expect("start");
        let village = lib.content.place(&scenario.state);
        let landing = Map::new(village, "landing").expect("Landing");
        let square = Map::new(village, "square").expect("Square");
        let place = landing.placement(&square, 0.);
        for (name, local) in [("shed", Vec3::ZERO), ("square", Vec3::Z * 24.)] {
            let actual = place.translation + place.rotation * local;
            let expected = landing.point(village.spots[name].at);
            assert!(actual.distance(expected) < 0.001, "{name}: {actual} vs {expected}");
        }
    }

    #[test]
    #[ignore = "needs the sealed Landing, Home and Square"]
    fn the_square_simplifies_and_the_whole_path_home_has_ground() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let lib = library();
        let scenario = lib.scenario("quest1-start").expect("start");
        let village = lib.content.place(&scenario.state);
        let map = Map::new(village, "landing").expect("map");
        let landing = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("Landing");
        let bank = bank(&landing, &map).expect("bank");
        let mut ground =
            Ground::with_bank(landing.model(), landing.materials(), landing.nodes(), Some(&bank)).expect("ground");
        let mut world = World::new();
        let _home = Home::new(&mut world, &art, &map, &mut ground).expect("Home");
        let at = |id: &str| map.point(village.spots[id].at);
        let start = at("by_the_board");
        assert!(ground.floor(start).is_none());
        let square = Square::load(&art, village, &map, &mut ground).expect("Square");
        // Home's distant trunks used to collapse the camera halfway down the first leg.
        for i in 0..=100 {
            let p = start.lerp(at("home_south_east"), i as f32 / 100.);
            let shoulder = p.with_y(ground.height(p).expect("clay") + 0.96);
            assert!(!ground.touches_hard(shoulder, 0.17), "blocked at {:?}", map.on_map(p));
        }
        let loose = &square.model.loose;
        assert_eq!(loose.len(), 86);
        assert!(square.model.asset.pieces().all(|piece| !loose.contains_key(piece.node())));
        assert_eq!(loose["hanging_gourd"].shape.layer, 0);
        let broom = &loose["broom"];
        let mut low = f32::INFINITY;
        let mut high = f32::NEG_INFINITY;
        for v in broom.asset.pieces().flat_map(|p| p.triangles()).flatten() {
            let p = broom.at.to_matrix().transform_point3(v);
            let gap = p.y - ground.height(p).expect("clay below broom");
            low = low.min(gap);
            high = high.max(gap);
        }
        println!("broom clearance {low}..{high}");
        assert!(low.abs() < 0.001 && high < 0.36);
        for piece in square.model.asset.pieces().filter(|piece| seam::TREES.contains(&piece.node())) {
            assert!(piece.triangles().flatten().all(|p| p.x >= -12.), "tree over Home: {}", piece.node());
        }
        let board = loose["seed_board"].at.translation;
        assert!(board.distance(map.point(rpg_core::Vec3::new(94.75, 123.22, 3.436))) < 0.001);
        assert!(loose["seed_01"].at.translation.distance(board) < 0.35);
        let mut levels = square.spawn(&mut world, &village.detail).expect("levels").expect("detail levels");
        let mut items = BTreeSet::new();
        world.for_each_read::<(Entity, &String, &Mesh3d, &MeshCollider)>(|(id, name, _, collider)| {
            assert!(world.has_component::<Transform3d>(id));
            assert!(items.insert(name.clone()));
            assert!(collider.mesh.triangle_count() > 0);
        });
        assert_eq!(items.len(), 86);
        let fov = 40.2_f32.to_radians();
        levels.update(&mut world, start + Vec3::Y * 4., fov);
        let near = levels.counts();
        levels.update(&mut world, at("square") + Vec3::Y * 5., fov);
        let far = levels.counts();
        println!("at board {near:?}, at tree {far:?}");
        assert!(near[0] > far[0] && near[1] < far[1]);
        // The roof bundles only reach the coarsest level in a wide view from the south.
        let south = map.point(rpg_core::Vec3::new(100., 82., 5.));
        levels.update(&mut world, south, 90_f32.to_radians());
        let wide = levels.counts();
        println!("wide from the south {wide:?}");
        assert!(wide[2] > 0 && wide[3] > 0);
        levels.update(&mut world, at("home_west") + Vec3::Y * 3., fov);
        world.for_each_read::<(&String, &Mesh3d)>(|(_, mesh)| assert!(!mesh.visible));
        levels.update(&mut world, start + Vec3::Y * 4., fov);
        world.for_each_read::<(&String, &Mesh3d)>(|(name, mesh)| assert_eq!(mesh.visible, name != "hanging_gourd"));
        for spot in ["shed", "square", "by_the_board"] {
            assert!(ground.floor(at(spot)).is_some(), "missing ground at {spot}");
        }
        assert!(ground.floor(at("spring_edge")).is_none());
        let mut worst = 0_f32;
        let mut deviation = 0_f32;
        for leg in village.paths["shed_to_home"].windows(2) {
            let (from, to) = (at(&leg[0]), at(&leg[1]));
            let mut last = ground.height(from).expect("start of path");
            for i in 0..=500 {
                let p = from.lerp(to, i as f32 / 500.);
                let height = ground.height(p).unwrap_or_else(|| panic!("no mesh at {:?}", map.on_map(p)));
                let floor = ground.floor(p).unwrap_or_else(|| panic!("no footing at {:?}", map.on_map(p)));
                worst = worst.max((height - last).abs());
                deviation = deviation.max((height - floor).abs());
                last = height;
            }
        }
        println!("worst step {worst}, smoothed floor error {deviation}");
        assert!(worst < 0.05 && deviation < 0.05);
    }
}
