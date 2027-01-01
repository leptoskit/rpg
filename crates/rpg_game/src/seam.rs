//! Fit the two overlapping pack outskirts in memory, retaining their UVs, colours and materials.
use std::collections::BTreeMap;

use leptoskit_game::glam::Vec3;
use leptoskit_game::leptoskit_3d::gltf::meshopt::{self, Filter, Mode};
use serde_json::{Value, json};

use crate::map::Map;

pub(crate) const BANK: [&str; 2] = ["clay beyond the landing", "clay beyond the landing.001"];
pub(crate) const APRON: &str = "outer yard";
pub(crate) const TREES: [&str; 7] =
    ["forest_stems", "woodland", "verge_wood", "verge_plants", "verge_sprays", "understorey_stems", "understorey"];

fn number(value: &Value) -> Result<usize, String> {
    value.as_u64().and_then(|v| usize::try_from(v).ok()).ok_or_else(|| format!("expected a pack index, got {value}"))
}

/// Both sealed packs store positions as float triples and indices as 16 or 32 bit triangle lists.
/// Decode only the views we change. All other attributes keep their original compressed buffers.
fn unpack(doc: &mut Value, bin: &mut Vec<u8>, view: usize) -> Result<usize, String> {
    let v = &mut doc["bufferViews"][view];
    let ext = &v["extensions"]["EXT_meshopt_compression"];
    let offset = number(&ext["byteOffset"])?;
    let stride = number(&ext["byteStride"])?;
    let (mode, filter) = match (ext["mode"].as_str(), ext["filter"].as_str(), stride) {
        (Some("ATTRIBUTES"), Some("EXPONENTIAL"), 12) => (Mode::Attributes, Filter::Exponential),
        (Some("TRIANGLES"), None, 2 | 4) => (Mode::Triangles, Filter::None),
        _ => return Err(format!("unknown village mesh layout in view {view}")),
    };
    let bytes =
        bin.get(offset..).and_then(|s| s.get(..ext["byteLength"].as_u64()?.try_into().ok()?)).ok_or("short view")?;
    let decoded = meshopt::decode(bytes, number(&ext["count"])?, stride, mode, filter).map_err(|e| e.to_string())?;
    bin.resize(bin.len().next_multiple_of(4), 0);
    let start = bin.len();
    v.as_object_mut().ok_or("missing view")?.remove("extensions");
    v["buffer"] = json!(0);
    v["byteOffset"] = json!(start);
    bin.extend(decoded);
    doc["buffers"][0]["byteLength"] = json!(bin.len());
    Ok(start)
}

/// The west lip of the apron meets Home's linear east verge at x=84, then dips under it.
/// Beyond the houses it rolls down to the creek instead of ending at a vertical cut.
fn apron(p: Vec3, rim: [f32; 2]) -> f32 {
    if p.x >= -12.0 {
        return p.y;
    }
    let lip = rim[0] + (rim[1] - rim[0]) * ((p.z + 6.) / 26.).clamp(0., 1.);
    let beside = ((p.z - 7.).abs() - 13.).max(0.);
    let blend = (beside / 12.).clamp(0., 1.);
    let land = lip + (p.y - lip) * blend;
    let edge = -16. - blend * (13. + (p.z * 0.56).sin() * 3.);
    land - (edge - p.x).clamp(0., 8.) * 0.9
}

pub(crate) enum Fit<'a> {
    Bank(&'a Map),
    Square([f32; 2]),
}

pub(crate) fn fit(doc: &mut Value, bin: &mut Vec<u8>, fit: Fit<'_>) -> Result<(), String> {
    let mut views = BTreeMap::new();
    let nodes = doc["nodes"].as_array().ok_or("missing pack nodes")?.len();
    for n in 0..nodes {
        let node = &doc["nodes"][n];
        let Some(name) = node["name"].as_str() else { continue };
        let trees = TREES.contains(&name);
        if !match fit {
            Fit::Bank(_) => BANK.contains(&name),
            Fit::Square(_) => name == APRON || trees,
        } {
            continue;
        }
        let prim = &doc["meshes"][number(&node["mesh"])?]["primitives"][0];
        let position = number(&prim["attributes"]["POSITION"])?;
        let indices = number(&prim["indices"])?;
        let mut span = |doc: &mut Value, id: usize, stride| -> Result<_, String> {
            let a = &doc["accessors"][id];
            let view = number(&a["bufferView"])?;
            let offset = a.get("byteOffset").map(number).transpose()?.unwrap_or(0);
            let count = number(&a["count"])?;
            let base = match views.entry(view) {
                std::collections::btree_map::Entry::Occupied(e) => *e.get(),
                std::collections::btree_map::Entry::Vacant(e) => *e.insert(unpack(doc, bin, view)?),
            };
            let start = base.checked_add(offset).ok_or("bad vertex offset")?;
            let size = count.checked_mul(stride).ok_or("bad vertex count")?;
            Ok(start..start.checked_add(size).ok_or("bad vertex span")?)
        };
        let vertices = span(doc, position, 12_usize)?;
        let width = match number(&doc["accessors"][indices]["componentType"])? {
            5123 => 2_usize,
            5125 => 4,
            _ => return Err("unexpected index type".into()),
        };
        let triangles = if trees { Some(span(doc, indices, width)?) } else { None };
        let mut remove = Vec::new();
        for v in bin.get_mut(vertices).ok_or("short position stream")?.as_chunks_mut::<12>().0 {
            let p = Vec3::from_array(std::array::from_fn(|i| {
                f32::from_le_bytes(v[4 * i..4 * i + 4].try_into().expect("float"))
            }));
            let y = match fit {
                Fit::Bank(map) => {
                    if map.on_map(p).x > 84.01 {
                        p.y.min(0.)
                    } else {
                        p.y
                    }
                }
                Fit::Square(rim) if !trees => apron(p, rim),
                Fit::Square(_) => {
                    // Leave the Home courtyard clear and open a shoulder-width sight line beside the path.
                    let west = if (-3.0..18.).contains(&p.z) { -6. } else { -12. };
                    remove.push(p.x < west);
                    p.y
                }
            };
            v[4..8].copy_from_slice(&y.to_le_bytes());
        }
        if let Some(range) = triangles {
            if !number(&doc["accessors"][indices]["count"])?.is_multiple_of(3) {
                return Err(format!("incomplete triangles in mesh {n}"));
            }
            let mut kept = 0;
            let data = bin.get_mut(range).ok_or("short index stream")?;
            for first in (0..data.len()).step_by(width * 3) {
                let mut cut = false;
                for i in data[first..first + width * 3].chunks_exact(width) {
                    let mut bytes = [0; 4];
                    bytes[..width].copy_from_slice(i);
                    cut |= *remove.get(u32::from_le_bytes(bytes) as usize).ok_or("missing plant vertex")?;
                }
                if !cut {
                    data.copy_within(first..first + width * 3, kept);
                    kept += width * 3;
                }
            }
            doc["accessors"][indices]["count"] = json!(kept / width);
        }
    }
    Ok(())
}
