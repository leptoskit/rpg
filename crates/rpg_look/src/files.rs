//! Reads models and the files that stand beside them, and counts what was read.

use std::collections::BTreeMap;
use std::fmt;
use std::io::Read as _;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError};

use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::leptoskit_3d::gltf::LoadError;
use serde::Deserialize;

/// Every file read, and its size in bytes. One that two models share is counted
/// once, as it would be downloaded.
#[derive(Debug, Default)]
pub(crate) struct Files(BTreeMap<PathBuf, usize>);

impl Files {
    /// The model at `path`, loaded with reloadable meshes and images so CPU
    /// copies leave memory once uploaded to the GPU.
    pub(crate) fn model(&mut self, path: &Path) -> Result<Asset, String> {
        let failed = |error: &dyn fmt::Display| format!("{}: {error}", path.display());
        let meta = std::fs::metadata(path).map_err(|error| failed(&error))?;
        let canon = path.canonicalize().map_err(|error| failed(&error))?;
        let file_len = usize::try_from(meta.len()).map_err(|_| failed(&"file is too large"))?;

        if glb_is_self_contained(path) {
            let reload_path = path.to_path_buf();
            let asset = Asset::reloadable(move || Asset::from_file_with_reloadable_images(&reload_path))
                .map_err(|error| failed(&error))?;
            self.0.insert(canon, file_len);
            return Ok(asset);
        }

        let folder = path.parent().unwrap_or(Path::new(".")).to_path_buf();
        let reload_path = path.to_path_buf();
        let recorded: Arc<Mutex<Option<BTreeMap<PathBuf, usize>>>> = Arc::new(Mutex::new(Some(BTreeMap::new())));
        let record_for_load = Arc::clone(&recorded);
        let asset = Asset::reloadable(move || {
            let bytes = std::fs::read(&reload_path).map_err(|error| LoadError::Resource(error.to_string()))?;
            let folder = folder.clone();
            let record_for_beside = Arc::clone(&record_for_load);
            Asset::from_slice_with_reloadable_images(&bytes, move |name| {
                let (beside_canon, data) = read_beside(&folder, name).map_err(|error| format!("{name}: {error}"))?;
                if let Some(map) = record_for_beside.lock().unwrap_or_else(PoisonError::into_inner).as_mut() {
                    map.insert(beside_canon, data.len());
                }
                Ok(data)
            })
        })
        .map_err(|error| failed(&error))?;

        let extra = recorded.lock().unwrap_or_else(PoisonError::into_inner).take().unwrap_or_default();
        self.0.insert(canon, file_len);
        self.0.extend(extra);
        Ok(asset)
    }

    pub(crate) fn read(&mut self, path: &Path) -> std::io::Result<Vec<u8>> {
        let bytes = std::fs::read(path)?;
        self.0.insert(path.canonicalize()?, bytes.len());
        Ok(bytes)
    }
}

/// Reads a file that a model in `folder` names. The engine refuses absolute
/// paths, `..` and URLs before it asks. A link could still lead outside.
fn read_beside(folder: &Path, name: &str) -> Result<(PathBuf, Vec<u8>), String> {
    let folder = folder.canonicalize().map_err(|error| error.to_string())?;
    let path = folder.join(name).canonicalize().map_err(|error| error.to_string())?;

    if path.starts_with(&folder) {
        let bytes = std::fs::read(&path).map_err(|error| error.to_string())?;
        Ok((path, bytes))
    } else {
        Err("a link that leads outside the model's folder".to_owned())
    }
}

/// Whether `path` is a `.glb` whose JSON chunk names no external buffer or image URIs.
fn glb_is_self_contained(path: &Path) -> bool {
    #[derive(Deserialize)]
    struct Entry {
        uri: Option<String>,
    }
    #[derive(Deserialize)]
    struct Check {
        #[serde(default)]
        buffers: Vec<Entry>,
        #[serde(default)]
        images: Vec<Entry>,
    }

    let Ok(mut file) = std::fs::File::open(path) else {
        return false;
    };
    let mut header = [0_u8; 20];
    if file.read_exact(&mut header).is_err() {
        return false;
    }
    let length = match header {
        [b'g', b'l', b'T', b'F', _, _, _, _, _, _, _, _, a, b, c, d, b'J', b'S', b'O', b'N'] => {
            u32::from_le_bytes([a, b, c, d]) as usize
        }
        _ => return false,
    };
    let mut json = vec![0_u8; length];
    if file.read_exact(&mut json).is_err() {
        return false;
    }
    serde_json::from_slice::<Check>(&json)
        .is_ok_and(|doc| doc.buffers.iter().all(|b| b.uri.is_none()) && doc.images.iter().all(|i| i.uri.is_none()))
}

impl fmt::Display for Files {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let (count, bytes) = (self.0.len(), self.0.values().sum::<usize>());
        write!(f, "{count} file{}, {:.1} MB in all", if count == 1 { "" } else { "s" }, bytes as f64 / 1e6)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_model_reads_only_what_stands_beside_it() {
        let root = std::env::temp_dir().join(format!("rpg-look-files-{}", std::process::id()));
        let folder = root.join("model");
        std::fs::create_dir_all(folder.join("textures")).expect("the folder is made");
        std::fs::write(root.join("outside.bin"), [0; 1_000]).expect("it is written");
        std::fs::write(folder.join("textures/keys.bin"), [0; 200_000]).expect("it is written");

        let load = |files: &mut Files, uri: &str| {
            let path = folder.join("model.gltf");
            let json =
                format!(r#"{{"asset": {{"version": "2.0"}}, "buffers": [{{"uri": "{uri}", "byteLength": 4}}]}}"#);
            std::fs::write(&path, json).expect("it is written");
            files.model(&path).map(|_| ())
        };

        let mut files = Files::default();
        assert_eq!(load(&mut files, "textures/keys.bin"), Ok(()));
        assert_eq!(load(&mut files, "textures/keys.bin"), Ok(()));
        assert_eq!(files.to_string(), "2 files, 0.2 MB in all");

        let absolute = root.join("outside.bin");
        let absolute = absolute.to_str().expect("it is text");

        for uri in ["../outside.bin", "%2e%2e/outside.bin", absolute, "https://example.com/keys.bin", "file:keys.bin"] {
            let error = load(&mut files, uri).expect_err(uri);
            assert!(error.contains("outside its folder"), "{error}");
        }

        #[cfg(unix)]
        {
            std::os::unix::fs::symlink(root.join("outside.bin"), folder.join("link.bin")).expect("it is linked");
            let error = load(&mut files, "link.bin").expect_err("it leads outside");
            assert!(error.contains("link.bin: a link that leads outside"), "{error}");
        }

        assert!(load(&mut files, "gone.bin").expect_err("it is not there").contains("gone.bin"));
        assert_eq!(files.to_string(), "2 files, 0.2 MB in all");
        std::fs::remove_dir_all(&root).expect("it is cleared away");
    }
}
