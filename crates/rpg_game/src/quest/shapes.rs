//! The renderer exposes clip playback for unrigged meshes. Give each mesh a
//! strip of poses in memory, beginning with every key off (the files have
//! every key on), then one key at a time. glTF interpolates adjacent poses.

use std::cell::RefCell;
use std::path::Path;
use std::sync::Arc;

use leptoskit_game::Animation3d;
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
    let (mut doc, bin) = source(folder, file, false)?;
    if let Some(meshes) = doc["meshes"].as_array_mut() {
        for mesh in meshes {
            if let Some(keys) = mesh["extras"]["targetNames"].as_array().map(Vec::len) {
                mesh["weights"] = json!(vec![0.; keys]);
            }
        }
    }
    finish(folder, file, doc, bin)
}

pub(crate) fn read(folder: &Path, file: &str) -> Result<Arc<Asset>, String> {
    let (mut doc, mut bin) = source(folder, file, true)?;
    for node in 0..doc["nodes"].as_array().ok_or("missing nodes")?.len() {
        let name = doc["nodes"][node]["name"].clone();
        let index = doc["nodes"][node]["mesh"].as_u64().and_then(|i| usize::try_from(i).ok()).ok_or("missing mesh")?;
        let mesh = &mut doc["meshes"][index];
        let keys = mesh["extras"]["targetNames"].as_array().ok_or("missing keys")?.len();
        mesh["weights"] = json!(vec![0.; keys]);
        let mut poses = vec![0.; keys * (keys + 1)];
        for i in 0..keys {
            poses[(i + 1) * keys + i] = 1.;
        }
        let times = [0., 1., 2., 3.];
        let input = samples(&mut doc, &mut bin, times.get(..=keys).ok_or("too many keys")?)?;
        let output = samples(&mut doc, &mut bin, &poses)?;
        append(
            &mut doc["animations"],
            json!({"name":name,
            "channels":[{"sampler":0,"target":{"node":node,"path":"weights"}}],
            "samplers":[{"input":input,"output":output}]}),
        )?;
    }
    finish(folder, file, doc, bin)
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
    finish(folder, file, doc, bin)
}
fn finish(folder: &Path, file: &str, mut doc: Value, bin: Vec<u8>) -> Result<Arc<Asset>, String> {
    doc["buffers"][0] = json!({"uri":"poses.bin","byteLength":bin.len()});
    let json = serde_json::to_vec(&doc).map_err(|e| e.to_string())?;
    let owned_bin = RefCell::new(Some(bin));
    Asset::from_slice_with(&json, |name| {
        if name == "poses.bin" {
            owned_bin.borrow_mut().take().ok_or_else(|| "poses.bin requested twice".to_owned())
        } else {
            std::fs::read(folder.join(name)).map_err(|e| e.to_string())
        }
    })
    .map(Arc::new)
    .map_err(|e| format!("{file}: {e}"))
}
