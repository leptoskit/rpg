//! The renderer exposes clip playback for unrigged meshes. Give each mesh a
//! strip of poses in memory, beginning with every key off (the files have
//! every key on), then one key at a time. glTF interpolates adjacent poses.

use std::path::Path;
use std::sync::{Arc, Mutex, PoisonError};

use leptoskit_game::Animation3d;
use leptoskit_game::leptoskit_3d::gltf::LoadError;
use leptoskit_game::leptoskit_3d::{Asset, Play};
use serde_json::{Value, json};

pub(crate) fn pose(node: &str, phase: f32) -> Animation3d {
    Animation3d(Play::new(node).once().speed(0.).phase(phase))
}

fn append(list: &mut Value, item: Value) -> Result<usize, String> {
    let list = list.as_array_mut().ok_or("missing glTF array")?;
    list.push(item);
    Ok(list.len() - 1)
}

fn samples(doc: &mut Value, bin: &mut Vec<u8>, data: &[f32]) -> Result<usize, String> {
    let offset = bin.len();
    bin.extend(data.iter().flat_map(|value| value.to_le_bytes()));
    let view = append(&mut doc["bufferViews"], json!({"buffer":0,"byteOffset":offset,"byteLength":bin.len()-offset}))?;
    append(&mut doc["accessors"], json!({"bufferView":view,"componentType":5126,"count":data.len(),"type":"SCALAR"}))
}

fn source(folder: &Path, file: &str, clear_animations: bool) -> Result<(Value, Vec<u8>), String> {
    let path = folder.join(file);
    let bytes = std::fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    let len = match bytes.get(..20) {
        Some([b'g', b'l', b'T', b'F', _, _, _, _, _, _, _, _, a, b, c, d, b'J', b'S', b'O', b'N']) => {
            u32::from_le_bytes([*a, *b, *c, *d]) as usize
        }
        _ => return Err(format!("{file}: expected a binary glTF")),
    };
    let mut doc: Value =
        serde_json::from_slice(bytes.get(20..20 + len).ok_or("short glTF")?).map_err(|e| e.to_string())?;
    let bin = bytes.get(28 + len..).ok_or("short geometry")?.to_vec();
    if clear_animations {
        doc["animations"] = json!([]);
    }
    Ok((doc, bin))
}

/// Reads a morph-target model and keeps its authored animation clips (such as `Shy`),
/// resetting default morph weights to zero so the rest pose is un-deformed.
pub(super) fn read_clip(folder: &Path, file: &str) -> Result<Arc<Asset>, String> {
    let reload_folder = folder.to_path_buf();
    let reload_file = file.to_owned();
    Asset::reloadable(move || {
        let (mut doc, bin) = source(&reload_folder, &reload_file, false).map_err(LoadError::Resource)?;
        if let Some(meshes) = doc["meshes"].as_array_mut() {
            for mesh in meshes {
                if let Some(keys) = mesh["extras"]["targetNames"].as_array().map(Vec::len) {
                    mesh["weights"] = json!(vec![0.; keys]);
                }
            }
        }
        finish_asset(&reload_folder, &reload_file, doc, bin).map_err(LoadError::Resource)
    })
    .map(Arc::new)
    .map_err(|e| format!("{file}: {e}"))
}

pub(crate) fn read(folder: &Path, file: &str) -> Result<Arc<Asset>, String> {
    let reload_folder = folder.to_path_buf();
    let reload_file = file.to_owned();
    Asset::reloadable(move || {
        let (mut doc, mut bin) = source(&reload_folder, &reload_file, true).map_err(LoadError::Resource)?;
        let node_count = doc["nodes"].as_array().ok_or_else(|| LoadError::Resource("missing nodes".to_owned()))?.len();
        for node in 0..node_count {
            let name = doc["nodes"][node]["name"].clone();
            let index = doc["nodes"][node]["mesh"]
                .as_u64()
                .and_then(|i| usize::try_from(i).ok())
                .ok_or_else(|| LoadError::Resource("missing mesh".to_owned()))?;
            let mesh = &mut doc["meshes"][index];
            let keys = mesh["extras"]["targetNames"]
                .as_array()
                .ok_or_else(|| LoadError::Resource("missing keys".to_owned()))?
                .len();
            mesh["weights"] = json!(vec![0.; keys]);
            let mut poses = vec![0.; keys * (keys + 1)];
            for i in 0..keys {
                poses[(i + 1) * keys + i] = 1.;
            }
            let times = [0., 1., 2., 3.];
            let input = samples(
                &mut doc,
                &mut bin,
                times.get(..=keys).ok_or_else(|| LoadError::Resource("too many keys".to_owned()))?,
            )
            .map_err(LoadError::Resource)?;
            let output = samples(&mut doc, &mut bin, &poses).map_err(LoadError::Resource)?;
            append(
                &mut doc["animations"],
                json!({"name":name,
                "channels":[{"sampler":0,"target":{"node":node,"path":"weights"}}],
                "samplers":[{"input":input,"output":output}]}),
            )
            .map_err(LoadError::Resource)?;
        }
        finish_asset(&reload_folder, &reload_file, doc, bin).map_err(LoadError::Resource)
    })
    .map(Arc::new)
    .map_err(|e| format!("{file}: {e}"))
}

pub(super) fn arms(
    folder: &Path,
    file: &str,
    poses: &[(String, Vec<(usize, leptoskit_game::glam::Quat)>)],
) -> Result<Arc<Asset>, String> {
    let (mut doc, mut bin) = source(folder, file, true)?;
    let input = samples(&mut doc, &mut bin, &[0., 1.])?;
    for (name, turns) in poses {
        let mut clip = json!({"name":name,"channels":[],"samplers":[]});
        for (node, turn) in turns {
            let output = samples(&mut doc, &mut bin, &turn.to_array().repeat(2))?;
            doc["accessors"][output]["type"] = json!("VEC4");
            doc["accessors"][output]["count"] = json!(2);
            let sampler = append(&mut clip["samplers"], json!({"input":input,"output":output}))?;
            append(&mut clip["channels"], json!({"sampler":sampler,"target":{"node":node,"path":"rotation"}}))?;
        }
        append(&mut doc["animations"], clip)?;
    }
    finish_asset(folder, file, doc, bin).map(Arc::new)
}

fn finish_asset(folder: &Path, file: &str, mut doc: Value, bin: Vec<u8>) -> Result<Asset, String> {
    doc["buffers"][0] = json!({"uri":"poses.bin","byteLength":bin.len()});
    let json = serde_json::to_vec(&doc).map_err(|e| e.to_string())?;
    let owned_bin = Mutex::new(Some(bin));
    let folder = folder.to_path_buf();
    Asset::from_slice_with_reloadable_images(&json, move |name| {
        if name == "poses.bin" {
            owned_bin
                .lock()
                .unwrap_or_else(PoisonError::into_inner)
                .take()
                .ok_or_else(|| "poses.bin requested twice".to_owned())
        } else {
            std::fs::read(folder.join(name)).map_err(|e| e.to_string())
        }
    })
    .map_err(|e| format!("{file}: {e}"))
}
