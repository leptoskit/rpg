//! Finds where a named node stands in a GLB. The engine keeps its own copy of
//! the nodes to itself.

use std::collections::HashMap;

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

/// Pre-parsed world transforms of every named node in a GLB.
#[derive(Debug)]
pub(crate) struct NodeIndex {
    transforms: HashMap<String, Mat4>,
}

impl NodeIndex {
    /// Reads only the JSON chunk of the `.glb` at `path` and resolves every named node's transform.
    pub(crate) fn from_file(path: &std::path::Path) -> Result<Self, String> {
        use std::io::Read as _;

        let mut file = std::fs::File::open(path).map_err(|error| format!("{}: {error}", path.display()))?;
        let mut header = [0_u8; 20];
        file.read_exact(&mut header).map_err(|_| "figures stand only in a .glb".to_owned())?;
        let length = match header {
            [b'g', b'l', b'T', b'F', _, _, _, _, _, _, _, _, a, b, c, d, b'J', b'S', b'O', b'N'] => {
                u32::from_le_bytes([a, b, c, d]) as usize
            }
            _ => return Err("figures stand only in a .glb".to_owned()),
        };
        let mut json = vec![0_u8; length];
        file.read_exact(&mut json).map_err(|_| "the .glb is cut short".to_owned())?;
        Self::from_json(&json)
    }

    /// Reads the JSON chunk of `glb` once and resolves every named node's transform.
    #[cfg(test)]
    pub(crate) fn from_glb(glb: &[u8]) -> Result<Self, String> {
        // Twelve bytes of header, then a chunk: its length, its kind, and itself.
        let length = match glb.get(..20) {
            Some([b'g', b'l', b'T', b'F', _, _, _, _, _, _, _, _, a, b, c, d, b'J', b'S', b'O', b'N']) => {
                u32::from_le_bytes([*a, *b, *c, *d]) as usize
            }
            _ => return Err("figures stand only in a .glb".to_owned()),
        };
        let json = glb.get(20..20 + length).ok_or("the .glb is cut short")?;
        Self::from_json(json)
    }

    fn from_json(json: &[u8]) -> Result<Self, String> {
        let file: File = serde_json::from_slice(json).map_err(|error| error.to_string())?;
        let count = file.nodes.len();
        let locals: Vec<Mat4> = file.nodes.iter().map(Node::local).collect();
        let mut parents: Vec<Option<usize>> = vec![None; count];
        for (parent_idx, node) in file.nodes.iter().enumerate() {
            for &child in &node.children {
                if child < count {
                    parents[child].get_or_insert(parent_idx);
                }
            }
        }

        let mut transforms = HashMap::with_capacity(count);
        for (idx, node) in file.nodes.iter().enumerate() {
            if node.name.is_empty() || transforms.contains_key(&node.name) {
                continue;
            }
            let mut at = idx;
            let mut world = locals[at];
            // A file whose nodes hold one another in a ring would never end.
            for _ in 0..count {
                let Some(parent) = parents[at] else { break };
                world = locals[parent] * world;
                at = parent;
            }
            transforms.insert(node.name.clone(), world);
        }

        Ok(Self { transforms })
    }

    /// Where the node called `name` stands, in the model's space.
    pub(crate) fn get(&self, name: &str) -> Result<Mat4, String> {
        self.transforms.get(name).copied().ok_or_else(|| format!("no node `{name}`"))
    }
}

/// The node called `name`, in the model's space.
#[cfg(test)]
pub(crate) fn place(glb: &[u8], name: &str) -> Result<Mat4, String> {
    NodeIndex::from_glb(glb)?.get(name)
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
