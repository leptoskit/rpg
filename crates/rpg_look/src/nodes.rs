//! Finds where a named node stands in a GLB. The engine keeps its own copy of
//! the nodes to itself.

use leptoskit_game::glam::{Mat4, Quat, Vec3};
use serde::Deserialize;

/// The part of a glTF file that is read here.
#[derive(Deserialize)]
struct File {
    #[serde(default)]
    nodes: Vec<Node>,
}

#[derive(Deserialize)]
struct Node {
    #[serde(default)]
    name: String,
    #[serde(default)]
    children: Vec<usize>,
    matrix: Option<[f32; 16]>,
    translation: Option<[f32; 3]>,
    rotation: Option<[f32; 4]>,
    scale: Option<[f32; 3]>,
}

impl Node {
    fn local(&self) -> Mat4 {
        self.matrix.as_ref().map_or_else(
            || {
                Mat4::from_scale_rotation_translation(
                    self.scale.map_or(Vec3::ONE, Vec3::from),
                    self.rotation.map_or(Quat::IDENTITY, Quat::from_array),
                    self.translation.map_or(Vec3::ZERO, Vec3::from),
                )
            },
            Mat4::from_cols_array,
        )
    }
}

/// The node called `name`, in the model's space.
pub(crate) fn place(glb: &[u8], name: &str) -> Result<Mat4, String> {
    // Twelve bytes of header, then a chunk: its length, its kind, and itself.
    let length = match glb.get(..20) {
        Some([b'g', b'l', b'T', b'F', _, _, _, _, _, _, _, _, a, b, c, d, b'J', b'S', b'O', b'N']) => {
            u32::from_le_bytes([*a, *b, *c, *d]) as usize
        }
        _ => return Err("figures stand only in a .glb".to_owned()),
    };
    let json = glb.get(20..20 + length).ok_or("the .glb is cut short")?;
    let file: File = serde_json::from_slice(json).map_err(|error| error.to_string())?;
    let mut at = file.nodes.iter().position(|node| node.name == name).ok_or_else(|| format!("no node `{name}`"))?;
    let mut place = file.nodes[at].local();

    // A file whose nodes hold one another in a ring would never end.
    for _ in 0..file.nodes.len() {
        let Some(parent) = file.nodes.iter().position(|node| node.children.contains(&at)) else { break };
        place = file.nodes[parent].local() * place;
        at = parent;
    }

    Ok(place)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_node_stands_where_its_parents_put_it() {
        let json = br#"{"nodes": [
            {"name": "bank", "translation": [1, 0, 0], "rotation": [0, 0.70710677, 0, 0.70710677], "children": [1]},
            {"name": "seat", "translation": [0, 0.4, 2]}
        ]}"#;
        let mut glb = b"glTF\x02\0\0\0\0\0\0\0".to_vec();
        glb.extend(u32::try_from(json.len()).expect("it is short").to_le_bytes());
        glb.extend(b"JSON");
        glb.extend(json);

        let seat = place(&glb, "seat").expect("it is there").transform_point3(Vec3::ZERO);
        assert!(seat.abs_diff_eq(Vec3::new(3.0, 0.4, 0.0), 1e-5), "{seat}");
        assert_eq!(place(&glb, "stool"), Err("no node `stool`".to_owned()));
        assert!(place(b"{}", "seat").is_err());
    }
}
