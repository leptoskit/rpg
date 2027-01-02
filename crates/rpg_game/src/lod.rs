//! Distance-based level-of-detail switching for static place models.
//!
//! Switch thresholds live in the content file (`[detail]` in `content/places/*.toml`),
//! using one screen-size rule with optional overrides for merged batches or moving parts.
//! Levels 1–3 share the same external `.ktx2` textures as level 0 through the engine's
//! content-addressed image cache, and only nodes that actually simplify are loaded into
//! the coarser assets.

use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs::{self, File};
use std::io::{Read as _, Seek as _, SeekFrom};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError, Weak};

use leptoskit_game::glam::{Mat4, Vec3};
use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::leptoskit_3d::gltf::LoadError;
use leptoskit_game::{Entity, Mesh3d, Part3d, Parts3d, Transform3d, World};
use rpg_core::{Detail, DetailException};
use serde_json::{Value, json};

/// Short-lived raw texture cache used while loading a batch of LODs or variants.
/// Reload closures hold only a [`Weak`] reference so every cached byte is freed
/// as soon as the batch finishes loading.
#[derive(Default)]
pub(crate) struct TexCache(Arc<Mutex<HashMap<String, Vec<u8>>>>);

impl TexCache {
    pub(crate) fn weak(&self) -> Weak<Mutex<HashMap<String, Vec<u8>>>> {
        Arc::downgrade(&self.0)
    }
}

pub(crate) fn read_cached_texture(
    folder: &Path,
    name: &str,
    cache: &Weak<Mutex<HashMap<String, Vec<u8>>>>,
) -> Result<Vec<u8>, String> {
    if let Some(cache) = cache.upgrade() {
        if let Some(bytes) = cache.lock().unwrap_or_else(PoisonError::into_inner).get(name) {
            return Ok(bytes.clone());
        }
        let path = folder.join(name);
        let bytes = fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        cache.lock().unwrap_or_else(PoisonError::into_inner).insert(name.to_owned(), bytes.clone());
        return Ok(bytes);
    }
    let path = folder.join(name);
    fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))
}

/// How many levels of detail a place model may carry (`lod0` .. `lod3`).
const LEVELS: usize = 4;

/// How one node decides its desired level of detail.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Rule {
    /// Switch when `size / (2 * distance * tan(fov_y / 2))` falls below these shares.
    Screen { size: f32, thresholds: [f32; 3] },
    /// Switch when nearest-point distance passes these metres.
    Distances([f32; 3]),
}

/// One switchable node of a static place model.
struct Node {
    name: String,
    min: Vec3,
    max: Vec3,
    rule: Rule,
    /// For each desired level `0..=3`, the finest level `0..=3` that holds its geometry.
    levels: [u8; LEVELS],
    /// Desired level last chosen (for hysteresis).
    desired: u8,
    /// Entity level (`0..=3`) currently displaying this node.
    active: u8,
}

struct RawLod {
    path: PathBuf,
    doc: Value,
    bin_start: usize,
    bin_end: usize,
    tris: BTreeMap<String, usize>,
}

/// Screen-size LOD selector for a standalone prop asset (`lod0` .. `lodN`) using `[detail]` in `village.toml`.
#[derive(Clone, Copy, Debug)]
pub(crate) struct PropDetail {
    rule: Rule,
    max_level: u8,
    hysteresis: f32,
}

impl PropDetail {
    pub(crate) fn for_node(detail: &Detail, node: &str, diameter: f32) -> Self {
        let default_screen = detail.screen.unwrap_or([0.075, 0.04, 0.02]).map(as_f32);
        let exception = matching_exception(detail, node);
        let max_level = exception.and_then(|e| e.max_level).unwrap_or(3).min(3);
        let rule = build_rule(diameter, default_screen, exception);
        Self { rule, max_level, hysteresis: as_f32(detail.hysteresis) }
    }

    pub(crate) fn choose(self, distance: f32, fov_y: f32, current: u8) -> u8 {
        let view_scale = 2.0 * (fov_y * 0.5).tan().max(1e-4);
        choose_level(self.rule, distance, view_scale, current, self.hysteresis).min(self.max_level)
    }
}

/// One static place model's four LOD entities and switchable nodes.
pub(crate) struct LevelSet {
    entities: [Option<Entity>; LEVELS],
    nodes: Vec<Node>,
    hysteresis: f32,
    range: Option<(Vec3, f32, Vec<Entity>)>,
    backdrop: Option<Backdrop>,
}

struct Backdrop {
    frame: Transform3d,
    names: &'static [&'static str],
    visible: bool,
    replacement: Option<Entity>,
}

impl LevelSet {
    /// Loads `_lod1.glb`..`_lod3.glb` beside `lod0_path` when present, prunes unchanged
    /// and pinned nodes from those coarser assets, and spawns them hidden at `place`.
    pub(crate) fn new(
        world: &mut World,
        lod0_entity: Entity,
        lod0_asset: &Asset,
        lod0_path: &Path,
        place: Transform3d,
        detail: &Detail,
        pinned: &BTreeSet<String>,
    ) -> Result<Option<Self>, String> {
        let Some(default_screen) = detail.screen else {
            return Ok(None);
        };
        let default_screen = default_screen.map(as_f32);
        let hysteresis = as_f32(detail.hysteresis);

        let lod_paths = sibling_lods(lod0_path);
        if lod_paths.iter().all(Option::is_none) {
            return Ok(None);
        }

        let bounds = world_bounds(lod0_asset, place.to_matrix());
        let lod0_tris = asset_triangle_counts(lod0_asset);

        // Read only the GLB JSON chunk for each available coarser level first so we know
        // which nodes strictly simplify without loading all three BIN chunks into RAM at once.
        let mut raw_lods: [Option<RawLod>; 3] = [None, None, None];
        for (idx, path) in lod_paths.iter().enumerate() {
            let Some(path) = path else { continue };
            let (doc, bin_start, bin_end) = read_glb_json(path).map_err(|e| format!("{}: {e}", path.display()))?;
            let tris = glb_triangle_counts(&doc);
            raw_lods[idx] = Some(RawLod { path: path.clone(), doc, bin_start, bin_end, tris });
        }

        let mut keep_per_level: [BTreeSet<String>; 3] = Default::default();
        let mut nodes = Vec::new();

        for (name, (min, max)) in bounds {
            if pinned.contains(&name) {
                continue;
            }
            let Some(&base_tris) = lod0_tris.get(&name) else {
                continue;
            };
            if base_tris == 0 {
                continue;
            }

            let exception = matching_exception(detail, &name);
            let max_level = exception.and_then(|e| e.max_level).unwrap_or(3).min(3);
            if max_level == 0 {
                continue;
            }

            let mut levels = [0_u8; LEVELS];
            let mut best_tris = base_tris;
            let mut best_level = 0_u8;

            for lvl in 1..=3_usize {
                if lvl <= usize::from(max_level)
                    && let Some(raw) = &raw_lods[lvl - 1]
                    && let Some(&count) = raw.tris.get(&name)
                    && count > 0
                    && count < best_tris
                {
                    best_tris = count;
                    best_level = u8::try_from(lvl).expect("level fits in u8");
                    keep_per_level[lvl - 1].insert(name.clone());
                }
                levels[lvl] = best_level;
            }

            if best_level == 0 {
                continue;
            }

            let rule = build_rule((max - min).length(), default_screen, exception);
            nodes.push(Node { name, min, max, rule, levels, desired: 0, active: 0 });
        }

        if nodes.is_empty() {
            return Ok(None);
        }

        let folder = lod0_path.parent().unwrap_or_else(|| Path::new("."));
        let mut entities = [Some(lod0_entity), None, None, None];
        let tex_cache = TexCache::default();

        for (idx, raw) in raw_lods.into_iter().enumerate() {
            let keep = &keep_per_level[idx];
            if keep.is_empty() {
                continue;
            }
            let Some(RawLod { path, doc, bin_start, bin_end, .. }) = raw else {
                continue;
            };
            let reload_path = path.clone();
            let reload_keep = keep.clone();
            let reload_folder = folder.to_path_buf();
            let cache_weak = tex_cache.weak();
            let initial = Mutex::new(Some((doc, bin_start, bin_end)));
            let asset = Asset::reloadable(move || {
                let (mut doc, bin_start, bin_end) = match initial.lock().unwrap_or_else(PoisonError::into_inner).take()
                {
                    Some(first) => first,
                    None => read_glb_json(&reload_path).map_err(LoadError::Resource)?,
                };
                let bin = read_glb_bin(&reload_path, bin_start, bin_end).map_err(LoadError::Resource)?;
                load_pruned_owned_weak(bin, &mut doc, &reload_keep, &reload_folder, cache_weak.clone())
                    .map_err(LoadError::Resource)
            })
            .map_err(|e| format!("{}: {e}", path.display()))?;
            let parts = asset.node_names().fold(Parts3d::default(), |parts, name| parts.with(name, Part3d::HIDDEN));
            let entity = world.spawn((place, Mesh3d::new(Arc::new(asset)), parts));
            entities[idx + 1] = Some(entity);
        }

        Ok(Some(Self { entities, nodes, hysteresis, range: None, backdrop: None }))
    }

    /// Cull a distant place as one unit, including the pieces that never simplify.
    pub(crate) fn within(mut self, centre: Vec3, radius: f32, extras: Vec<Entity>) -> Self {
        self.range = Some((centre, radius, extras));
        self
    }

    /// Switch the western backdrop and its optional replacement together on the path east.
    pub(crate) fn with_backdrop(
        mut self,
        place: Transform3d,
        names: &'static [&'static str],
        replacement: Option<Entity>,
    ) -> Self {
        self.backdrop = Some(Backdrop { frame: place, names, visible: true, replacement });
        self
    }

    /// Updates node visibility across the four LOD entities for the given camera eye and
    /// vertical field of view (radians). Only writes `Parts3d` on levels that actually changed.
    pub(crate) fn update(&mut self, world: &mut World, eye: Vec3, fov_y: f32) {
        let view_scale = 2.0 * (fov_y * 0.5).tan().max(1e-4);
        if let Some((centre, radius, extras)) = &self.range {
            let visible = eye.distance_squared(*centre) <= radius * radius;
            for entity in self.entities.into_iter().flatten().chain(extras.iter().copied()) {
                if world.get_component::<Mesh3d>(entity).is_some_and(|mesh| mesh.visible != visible)
                    && let Some(mesh) = world.get_component_mut::<Mesh3d>(entity)
                {
                    mesh.visible = visible;
                }
            }
            if !visible {
                return;
            }
        }
        let mut changes: [Vec<(usize, bool)>; LEVELS] = Default::default();

        let mut hidden = &[][..];
        if let Some(backdrop) = &mut self.backdrop {
            let show = (backdrop.frame.rotation.inverse() * (eye - backdrop.frame.translation)).x < 2.;
            if show != backdrop.visible {
                for &name in backdrop.names {
                    let level = self.nodes.iter().find(|node| node.name == name).map_or(0, |node| node.active);
                    if let Some(id) = self.entities[usize::from(level)]
                        && let Some(parts) = world.get_component_mut::<Parts3d>(id)
                    {
                        parts.part(name).visible = show;
                    }
                }
                if let Some(id) = backdrop.replacement
                    && let Some(mesh) = world.get_component_mut::<Mesh3d>(id)
                {
                    mesh.visible = !show;
                }
                backdrop.visible = show;
            }
            if !show {
                hidden = backdrop.names;
            }
        }
        for (node_idx, node) in self.nodes.iter_mut().enumerate() {
            if !hidden.is_empty() && hidden.contains(&node.name.as_str()) {
                continue;
            }
            let distance = eye.clamp(node.min, node.max).distance(eye);
            let next_desired = choose_level(node.rule, distance, view_scale, node.desired, self.hysteresis);
            node.desired = next_desired;
            let next_active = node.levels[usize::from(next_desired)];

            if next_active != node.active {
                changes[usize::from(node.active)].push((node_idx, false));
                changes[usize::from(next_active)].push((node_idx, true));
                node.active = next_active;
            }
        }

        for (lvl, level_changes) in changes.into_iter().enumerate() {
            if level_changes.is_empty() {
                continue;
            }
            let Some(entity) = self.entities[lvl] else {
                continue;
            };
            if world.get_component::<Parts3d>(entity).is_none() {
                world.insert_component(entity, Parts3d::default());
            }
            if let Some(parts) = world.get_component_mut::<Parts3d>(entity) {
                for (node_idx, visible) in level_changes {
                    parts.part(&self.nodes[node_idx].name).visible = visible;
                }
            }
        }
    }

    /// Current active level counts `[lod0, lod1, lod2, lod3]` among managed nodes.
    #[cfg(test)]
    pub(crate) fn counts(&self) -> [usize; LEVELS] {
        let mut counts = [0; LEVELS];
        for node in &self.nodes {
            counts[usize::from(node.active)] += 1;
        }
        counts
    }
}

/// Finds `_lod1.glb`, `_lod2.glb` and `_lod3.glb` alongside a `_lod0.glb` file.
fn sibling_lods(lod0: &Path) -> [Option<PathBuf>; 3] {
    let Some(file) = lod0.file_name().and_then(|name| name.to_str()) else {
        return [None, None, None];
    };
    let Some(stem) = file.strip_suffix("_lod0.glb") else {
        return [None, None, None];
    };
    let folder = lod0.parent().unwrap_or_else(|| Path::new("."));
    [1, 2, 3].map(|lvl| {
        let path = folder.join(format!("{stem}_lod{lvl}.glb"));
        path.is_file().then_some(path)
    })
}

/// Matches the most specific exception in `detail` (exact name wins over prefix, longer prefix wins).
fn matching_exception<'a>(detail: &'a Detail, node: &str) -> Option<&'a DetailException> {
    let mut best: Option<(&DetailException, bool, usize)> = None;

    for exception in &detail.exceptions {
        let pattern = exception.nodes.as_str();
        let (matched, exact, len) = match pattern.strip_suffix('*') {
            Some(prefix) => (node.starts_with(prefix), false, prefix.len()),
            None => (node == pattern, true, pattern.len()),
        };
        if !matched {
            continue;
        }
        let better = match best {
            None => true,
            Some((_, prev_exact, prev_len)) => (exact, len) > (prev_exact, prev_len),
        };
        if better {
            best = Some((exception, exact, len));
        }
    }

    best.map(|(exception, _, _)| exception)
}

fn build_rule(diameter: f32, default_screen: [f32; 3], exception: Option<&DetailException>) -> Rule {
    if let Some(distances) = exception.and_then(|e| e.distances) {
        return Rule::Distances(distances.map(as_f32));
    }
    let size = exception.and_then(|e| e.size).map_or(diameter, as_f32);
    let thresholds = exception.and_then(|e| e.screen).map_or(default_screen, |s| s.map(as_f32));
    Rule::Screen { size, thresholds }
}

/// Computes desired LOD `0..=3` with hysteresis relative to `current`.
fn choose_level(rule: Rule, distance: f32, view_scale: f32, current: u8, hysteresis: f32) -> u8 {
    let keep = 1.0 + hysteresis;

    match rule {
        Rule::Screen { size, thresholds } => {
            if distance <= 1e-4 {
                return 0;
            }
            let screen = size / (distance * view_scale);
            let mut level = current;

            while level < 3 && screen < thresholds[usize::from(level)] {
                level += 1;
            }
            while level > 0 && screen > thresholds[usize::from(level - 1)] * keep {
                level -= 1;
            }
            level
        }
        Rule::Distances(distances) => {
            let mut level = current;

            while level < 3 && distance > distances[usize::from(level)] {
                level += 1;
            }
            while level > 0 && distance < distances[usize::from(level - 1)] / keep {
                level -= 1;
            }
            level
        }
    }
}

/// Per-node world-space AABBs from the rest-pose triangles of `asset` transformed by `matrix`.
fn world_bounds(asset: &Asset, matrix: Mat4) -> BTreeMap<String, (Vec3, Vec3)> {
    let mut bounds: BTreeMap<String, (Vec3, Vec3)> = BTreeMap::new();

    for piece in asset.pieces() {
        let entry = bounds
            .entry(piece.node().to_owned())
            .or_insert((Vec3::splat(f32::INFINITY), Vec3::splat(f32::NEG_INFINITY)));
        for tri in piece.triangles() {
            for corner in tri {
                let point = matrix.transform_point3(corner);
                entry.0 = entry.0.min(point);
                entry.1 = entry.1.max(point);
            }
        }
    }

    bounds.retain(|_, (min, max)| min.is_finite() && max.is_finite());
    bounds
}

fn asset_triangle_counts(asset: &Asset) -> BTreeMap<String, usize> {
    let mut counts: BTreeMap<String, usize> = BTreeMap::new();
    for piece in asset.pieces() {
        *counts.entry(piece.node().to_owned()).or_default() += piece.triangles().len();
    }
    counts
}

/// Reads only the GLB JSON chunk and BIN slice offsets from disk without loading geometry bytes.
pub(crate) fn read_glb_json(path: &Path) -> Result<(Value, usize, usize), String> {
    let mut file = File::open(path).map_err(|e| e.to_string())?;
    let total_len = usize::try_from(file.metadata().map_err(|e| e.to_string())?.len()).map_err(|_| "file too large")?;
    let mut header = [0_u8; 20];
    file.read_exact(&mut header).map_err(|_| "needs a binary glTF".to_owned())?;
    let json_len = match &header {
        [b'g', b'l', b'T', b'F', _, _, _, _, _, _, _, _, a, b, c, d, b'J', b'S', b'O', b'N'] => {
            u32::from_le_bytes([*a, *b, *c, *d]) as usize
        }
        _ => return Err("needs a binary glTF".into()),
    };
    let json_end = 20 + json_len;
    if json_end > total_len {
        return Err("short JSON chunk".into());
    }
    let mut json_bytes = vec![0_u8; json_len];
    file.read_exact(&mut json_bytes).map_err(|e| e.to_string())?;
    let doc: Value = serde_json::from_slice(&json_bytes).map_err(|e| e.to_string())?;

    let bin_header = json_end.next_multiple_of(4);
    if bin_header + 8 > total_len {
        return Err("missing BIN chunk".into());
    }
    file.seek(SeekFrom::Start(u64::try_from(bin_header).map_err(|_| "offset too large")?))
        .map_err(|e| e.to_string())?;
    let mut bin_hdr = [0_u8; 8];
    file.read_exact(&mut bin_hdr).map_err(|_| "missing BIN chunk".to_owned())?;
    let bin_len = match &bin_hdr {
        [a, b, c, d, b'B', b'I', b'N', 0] => u32::from_le_bytes([*a, *b, *c, *d]) as usize,
        _ => return Err("missing BIN chunk".into()),
    };
    let bin_start = bin_header + 8;
    let bin_end = bin_start + bin_len;
    if bin_end > total_len {
        return Err("short BIN chunk".into());
    }
    Ok((doc, bin_start, bin_end))
}

pub(crate) fn read_glb_bin(path: &Path, bin_start: usize, bin_end: usize) -> Result<Vec<u8>, String> {
    let mut file = File::open(path).map_err(|e| e.to_string())?;
    file.seek(SeekFrom::Start(u64::try_from(bin_start).map_err(|_| "offset too large")?)).map_err(|e| e.to_string())?;
    let mut bin = vec![0_u8; bin_end - bin_start];
    file.read_exact(&mut bin).map_err(|e| e.to_string())?;
    Ok(bin)
}

fn glb_triangle_counts(doc: &Value) -> BTreeMap<String, usize> {
    let Some(nodes) = doc["nodes"].as_array() else { return BTreeMap::new() };
    let Some(meshes) = doc["meshes"].as_array() else { return BTreeMap::new() };
    let Some(accessors) = doc["accessors"].as_array() else { return BTreeMap::new() };

    let mut counts = BTreeMap::new();
    for node in nodes {
        let (Some(name), Some(mesh_idx)) = (node["name"].as_str(), node["mesh"].as_u64()) else {
            continue;
        };
        let Some(primitives) =
            meshes.get(usize::try_from(mesh_idx).unwrap_or(usize::MAX)).and_then(|m| m["primitives"].as_array())
        else {
            continue;
        };
        let mut tris = 0_usize;
        for primitive in primitives {
            let accessor = primitive["indices"].as_u64().or_else(|| primitive["attributes"]["POSITION"].as_u64());
            if let Some(count) = accessor
                .and_then(|idx| accessors.get(usize::try_from(idx).unwrap_or(usize::MAX)))
                .and_then(|acc| acc["count"].as_u64())
            {
                tris += usize::try_from(count).unwrap_or(0) / 3;
            }
        }
        counts.insert(name.to_owned(), tris);
    }
    counts
}

/// Prunes unreferenced `materials`, `textures`, and `images` from a glTF document after
/// its `meshes` array has been trimmed, avoiding redundant external `.ktx2` reads and decodes.
pub(crate) fn prune_unused_materials(doc: &mut Value) {
    let Some(old_materials) = doc["materials"].as_array() else { return };
    if old_materials.is_empty() {
        return;
    }

    // 1. Collect material indices referenced by remaining meshes.
    let mut mat_remap: BTreeMap<usize, usize> = BTreeMap::new();
    if let Some(meshes) = doc["meshes"].as_array() {
        for mesh in meshes {
            if let Some(primitives) = mesh["primitives"].as_array() {
                for prim in primitives {
                    if let Some(idx) = prim["material"].as_u64().and_then(|v| usize::try_from(v).ok())
                        && idx < old_materials.len()
                    {
                        let next = mat_remap.len();
                        mat_remap.entry(idx).or_insert(next);
                    }
                }
            }
        }
    }

    if mat_remap.len() == old_materials.len() {
        return;
    }

    let mut new_materials = vec![Value::Null; mat_remap.len()];
    for (&old_idx, &new_idx) in &mat_remap {
        new_materials[new_idx] = old_materials[old_idx].clone();
    }
    if let Some(meshes) = doc["meshes"].as_array_mut() {
        for mesh in meshes {
            if let Some(primitives) = mesh["primitives"].as_array_mut() {
                for prim in primitives {
                    if let Some(old_idx) = prim["material"].as_u64().and_then(|v| usize::try_from(v).ok())
                        && let Some(&new_idx) = mat_remap.get(&old_idx)
                    {
                        prim["material"] = json!(new_idx);
                    }
                }
            }
        }
    }

    // 2. Collect texture indices referenced by kept materials.
    let mut tex_remap: BTreeMap<usize, usize> = BTreeMap::new();
    let old_tex_len = doc["textures"].as_array().map_or(0, Vec::len);
    for mat in &new_materials {
        collect_texture_indices(mat, old_tex_len, &mut tex_remap);
    }
    for mat in &mut new_materials {
        remap_texture_indices(mat, &tex_remap);
    }
    doc["materials"] = Value::Array(new_materials);

    // 3. Compact textures and collect referenced images.
    if let Some(old_textures) = doc["textures"].as_array()
        && tex_remap.len() < old_textures.len()
    {
        let mut new_textures = vec![Value::Null; tex_remap.len()];
        for (&old_idx, &new_idx) in &tex_remap {
            new_textures[new_idx] = old_textures[old_idx].clone();
        }
        let old_img_len = doc["images"].as_array().map_or(0, Vec::len);
        let mut img_remap: BTreeMap<usize, usize> = BTreeMap::new();
        for tex in &new_textures {
            for idx in texture_image_sources(tex) {
                if idx < old_img_len {
                    let next = img_remap.len();
                    img_remap.entry(idx).or_insert(next);
                }
            }
        }
        for tex in &mut new_textures {
            remap_texture_sources(tex, &img_remap);
        }
        doc["textures"] = Value::Array(new_textures);

        if let Some(old_images) = doc["images"].as_array()
            && img_remap.len() < old_images.len()
        {
            let mut new_images = vec![Value::Null; img_remap.len()];
            for (&old_idx, &new_idx) in &img_remap {
                new_images[new_idx] = old_images[old_idx].clone();
            }
            doc["images"] = Value::Array(new_images);
        }
    }
}

fn collect_texture_indices(val: &Value, max_len: usize, remap: &mut BTreeMap<usize, usize>) {
    match val {
        Value::Object(map) => {
            if let Some(idx) = map.get("index").and_then(Value::as_u64).and_then(|v| usize::try_from(v).ok())
                && idx < max_len
            {
                let next = remap.len();
                remap.entry(idx).or_insert(next);
            }
            for child in map.values() {
                collect_texture_indices(child, max_len, remap);
            }
        }
        Value::Array(arr) => {
            for child in arr {
                collect_texture_indices(child, max_len, remap);
            }
        }
        _ => {}
    }
}

fn remap_texture_indices(val: &mut Value, remap: &BTreeMap<usize, usize>) {
    match val {
        Value::Object(map) => {
            if let Some(old_idx) = map.get("index").and_then(Value::as_u64).and_then(|v| usize::try_from(v).ok())
                && let Some(&new_idx) = remap.get(&old_idx)
            {
                map.insert("index".to_owned(), json!(new_idx));
            }
            for child in map.values_mut() {
                remap_texture_indices(child, remap);
            }
        }
        Value::Array(arr) => {
            for child in arr {
                remap_texture_indices(child, remap);
            }
        }
        _ => {}
    }
}

fn texture_image_sources(tex: &Value) -> impl Iterator<Item = usize> {
    let direct = tex["source"].as_u64().and_then(|v| usize::try_from(v).ok());
    let basisu = tex["extensions"]["KHR_texture_basisu"]["source"].as_u64().and_then(|v| usize::try_from(v).ok());
    direct.into_iter().chain(basisu)
}

fn remap_texture_sources(tex: &mut Value, remap: &BTreeMap<usize, usize>) {
    if let Some(old_idx) = tex["source"].as_u64().and_then(|v| usize::try_from(v).ok())
        && let Some(&new_idx) = remap.get(&old_idx)
    {
        tex["source"] = json!(new_idx);
    }
    if let Some(old_idx) =
        tex["extensions"]["KHR_texture_basisu"]["source"].as_u64().and_then(|v| usize::try_from(v).ok())
        && let Some(&new_idx) = remap.get(&old_idx)
    {
        tex["extensions"]["KHR_texture_basisu"]["source"] = json!(new_idx);
    }
}

fn prune_flat_nodes(doc: &mut Value, keep: &BTreeSet<String>) {
    let is_flat_static = doc["skins"].as_array().is_none_or(Vec::is_empty)
        && doc["animations"].as_array().is_none_or(Vec::is_empty)
        && doc["nodes"]
            .as_array()
            .is_some_and(|nodes| nodes.iter().all(|n| n["children"].as_array().is_none_or(Vec::is_empty)));

    if is_flat_static
        && let (Some(old_nodes), Some(old_meshes)) =
            (doc["nodes"].as_array().cloned(), doc["meshes"].as_array().cloned())
    {
        let mut new_nodes = Vec::with_capacity(keep.len());
        let mut new_meshes = Vec::new();
        let mut mesh_remap: BTreeMap<usize, usize> = BTreeMap::new();

        for mut node in old_nodes {
            let Some(name) = node["name"].as_str() else { continue };
            if !keep.contains(name) {
                continue;
            }
            if let Some(old_mesh) = node["mesh"].as_u64().and_then(|idx| usize::try_from(idx).ok()) {
                let mapped = *mesh_remap.entry(old_mesh).or_insert_with(|| {
                    let next = new_meshes.len();
                    if let Some(mesh) = old_meshes.get(old_mesh) {
                        new_meshes.push(mesh.clone());
                    }
                    next
                });
                node["mesh"] = json!(mapped);
            }
            new_nodes.push(node);
        }

        let scene_indices: Vec<Value> = (0..new_nodes.len()).map(|i| json!(i)).collect();
        doc["nodes"] = Value::Array(new_nodes);
        doc["meshes"] = Value::Array(new_meshes);
        if let Some(scene) = doc["scenes"].as_array_mut().and_then(|scenes| scenes.first_mut()) {
            scene["nodes"] = Value::Array(scene_indices);
        }
        prune_unused_materials(doc);
    }
}

/// Prunes unkept nodes, meshes, and unused materials/textures from a static GLB document,
/// moving the owned BIN buffer directly without copying it.
pub(crate) fn load_pruned_owned(
    bin: Vec<u8>,
    doc: &mut Value,
    keep: &BTreeSet<String>,
    folder: &Path,
    tex_cache: &TexCache,
) -> Result<Asset, String> {
    load_pruned_owned_weak(bin, doc, keep, folder, tex_cache.weak())
}

fn load_pruned_owned_weak(
    bin: Vec<u8>,
    doc: &mut Value,
    keep: &BTreeSet<String>,
    folder: &Path,
    tex_cache: Weak<Mutex<HashMap<String, Vec<u8>>>>,
) -> Result<Asset, String> {
    prune_flat_nodes(doc, keep);
    load_model_owned_weak(doc, bin, folder, tex_cache)
}

pub(crate) fn load_model_owned(
    doc: &mut Value,
    bin: Vec<u8>,
    folder: &Path,
    tex_cache: &TexCache,
) -> Result<Asset, String> {
    load_model_owned_weak(doc, bin, folder, tex_cache.weak())
}

pub(crate) fn load_model_owned_weak(
    doc: &mut Value,
    bin: Vec<u8>,
    folder: &Path,
    tex_cache: Weak<Mutex<HashMap<String, Vec<u8>>>>,
) -> Result<Asset, String> {
    doc["buffers"][0]["uri"] = json!("lod.bin");
    let json_bytes = serde_json::to_vec(doc).map_err(|e| e.to_string())?;
    load_json_bytes_owned(&json_bytes, bin, folder, tex_cache)
}

pub(crate) fn load_json_bytes_owned(
    json_bytes: &[u8],
    bin: Vec<u8>,
    folder: &Path,
    tex_cache: Weak<Mutex<HashMap<String, Vec<u8>>>>,
) -> Result<Asset, String> {
    let owned_bin = Mutex::new(Some(bin));
    let folder = folder.to_path_buf();
    Asset::from_slice_with_reloadable_images(json_bytes, move |name| {
        if name == "lod.bin" {
            return owned_bin
                .lock()
                .unwrap_or_else(PoisonError::into_inner)
                .take()
                .ok_or_else(|| "lod.bin requested twice".to_owned());
        }
        read_cached_texture(&folder, name, &tex_cache)
    })
    .map_err(|e| format!("LOD: {e}"))
}

pub(crate) fn load_model_cached(
    doc: &mut Value,
    bin: &[u8],
    folder: &Path,
    tex_cache: &TexCache,
) -> Result<Asset, String> {
    load_model_owned(doc, bin.to_vec(), folder, tex_cache)
}

#[expect(clippy::cast_possible_truncation, reason = "screen fractions and metres fit cleanly in f32")]
const fn as_f32(value: f64) -> f32 {
    value as f32
}

#[cfg(test)]
mod tests {
    use super::*;

    fn detail_sample() -> Detail {
        Detail {
            screen: Some([0.30, 0.15, 0.07]),
            hysteresis: 0.10,
            exceptions: vec![
                DetailException {
                    nodes: "mangrove.*".into(),
                    size: Some(3.5),
                    screen: None,
                    distances: None,
                    max_level: None,
                },
                DetailException {
                    nodes: "mangrove.049".into(),
                    size: None,
                    screen: None,
                    distances: Some([18.0, 32.0, 60.0]),
                    max_level: None,
                },
                DetailException {
                    nodes: "tussocks*".into(),
                    size: Some(3.0),
                    screen: None,
                    distances: None,
                    max_level: Some(2),
                },
            ],
        }
    }

    #[test]
    fn exact_exception_beats_prefix_exception() {
        let detail = detail_sample();
        assert_eq!(matching_exception(&detail, "mangrove.049").and_then(|e| e.distances), Some([18.0, 32.0, 60.0]));
        assert_eq!(matching_exception(&detail, "mangrove.003").and_then(|e| e.size), Some(3.5));
        assert_eq!(matching_exception(&detail, "tussocks.001").and_then(|e| e.max_level), Some(2));
        assert!(matching_exception(&detail, "basket_net").is_none());
    }

    #[test]
    fn screen_rule_and_hysteresis_prevent_flicker() {
        let rule = Rule::Screen { size: 1.0, thresholds: [0.25, 0.12, 0.06] };
        let view = 1.0; // screen = 1 / distance

        // Dropping coarser as we move away:
        assert_eq!(choose_level(rule, 3.5, view, 0, 0.12), 0); // screen = 0.286
        assert_eq!(choose_level(rule, 4.1, view, 0, 0.12), 1); // screen = 0.244 < 0.25
        // Stepping slightly closer inside hysteresis band stays at LOD1:
        assert_eq!(choose_level(rule, 3.8, view, 1, 0.12), 1); // screen = 0.263 <= 0.28
        // Stepping clearly closer returns to LOD0:
        assert_eq!(choose_level(rule, 3.4, view, 1, 0.12), 0); // screen = 0.294 > 0.28
        // Jumping straight to far distance reaches LOD3 immediately:
        assert_eq!(choose_level(rule, 20.0, view, 0, 0.12), 3); // screen = 0.05 < 0.06
        // Inside AABB (distance 0) always snaps to LOD0:
        assert_eq!(choose_level(rule, 0.0, view, 3, 0.12), 0);
    }

    #[test]
    fn distance_rule_respects_hysteresis() {
        let rule = Rule::Distances([10.0, 20.0, 40.0]);
        assert_eq!(choose_level(rule, 9.5, 1.0, 0, 0.10), 0);
        assert_eq!(choose_level(rule, 10.5, 1.0, 0, 0.10), 1);
        assert_eq!(choose_level(rule, 9.5, 1.0, 1, 0.10), 1); // 9.5 >= 10 / 1.1 = 9.09
        assert_eq!(choose_level(rule, 9.0, 1.0, 1, 0.10), 0); // 9.0 < 9.09
        assert_eq!(choose_level(rule, 45.0, 1.0, 0, 0.10), 3);
    }

    #[test]
    fn prune_unused_materials_drops_unreferenced_textures_and_images() {
        let mut doc = json!({
            "meshes": [
                {"primitives": [{"material": 2}]}
            ],
            "materials": [
                {"name": "unused0", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}},
                {"name": "unused1", "normalTexture": {"index": 1}},
                {"name": "kept", "pbrMetallicRoughness": {"baseColorTexture": {"index": 2}}}
            ],
            "textures": [
                {"source": 0},
                {"source": 1},
                {"extensions": {"KHR_texture_basisu": {"source": 2}}}
            ],
            "images": [
                {"uri": "a.ktx2"},
                {"uri": "b.ktx2"},
                {"uri": "c.ktx2"}
            ]
        });

        prune_unused_materials(&mut doc);

        assert_eq!(doc["meshes"][0]["primitives"][0]["material"], json!(0));
        assert_eq!(doc["materials"].as_array().map(Vec::len), Some(1));
        assert_eq!(doc["materials"][0]["name"], json!("kept"));
        assert_eq!(doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["index"], json!(0));
        assert_eq!(doc["textures"].as_array().map(Vec::len), Some(1));
        assert_eq!(doc["textures"][0]["extensions"]["KHR_texture_basisu"]["source"], json!(0));
        assert_eq!(doc["images"].as_array().map(Vec::len), Some(1));
        assert_eq!(doc["images"][0]["uri"], json!("c.ktx2"));
    }

    #[test]
    #[ignore = "needs the sealed Landing and Home"]
    fn landing_and_home_switch_levels_across_distances() {
        use crate::files::tests::library;
        use crate::ground::Ground;
        use crate::home::Home;
        use crate::map::Map;
        use rpg_look::Place;

        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let village = lib.content.place(&scenario.state);
        let map = Map::new(village, "landing").expect("map");
        let mut ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");
        let mut world = World::new();
        let scenery = place.fill(&mut world).expect("scenery");
        let home = Home::new(&mut world, &art, &map, &mut ground).expect("home");

        let pinned_landing: BTreeSet<String> = crate::home::PREVIEW.iter().map(|s| (*s).to_owned()).collect();
        let mut landing_lods = LevelSet::new(
            &mut world,
            scenery,
            place.model(),
            &place.model_path(),
            Transform3d::IDENTITY,
            &village.detail,
            &pinned_landing,
        )
        .expect("landing lods")
        .expect("landing has lods");

        let mut home_lods = home.levels(&mut world, &village.detail).expect("home lods").expect("home has lods");

        let fov = 40.2_f32.to_radians();
        // At the log: Home is ~56 m away so most of Home drops to LOD2/LOD3; Landing has all 4 levels active.
        let log_eye = Vec3::new(-5.13, 1.14, -21.01);
        landing_lods.update(&mut world, log_eye, fov);
        home_lods.update(&mut world, log_eye, fov);
        let lc = landing_lods.counts();
        let hc = home_lods.counts();
        assert!(lc[0] > 0 && lc[1] + lc[2] + lc[3] > 0, "landing at log: {lc:?}");
        assert!(hc[2] + hc[3] > hc[0], "home from log should simplify: {hc:?}");

        // At Home's yard: nearby Home parts return to LOD0.
        let yard_eye = map.point(rpg_core::Vec3::new(63.8, 114.5, 2.5));
        home_lods.update(&mut world, yard_eye, fov);
        let hc_yard = home_lods.counts();
        assert!(hc_yard[0] > hc[0], "home up close should return to LOD0: log={hc:?}, yard={hc_yard:?}");
    }
}
