//! Reads models and the files that stand beside them, and counts what was read.

use std::collections::BTreeMap;
use std::fmt;
use std::path::{Path, PathBuf};

use leptoskit_game::leptoskit_3d::Asset;

/// Every file read, and its size in bytes. One that two models share is counted
/// once, as it would be downloaded.
#[derive(Debug, Default)]
pub(crate) struct Files(BTreeMap<PathBuf, usize>);

impl Files {
    /// The model at `path`, and its bytes.
    pub(crate) fn model(&mut self, path: &Path) -> Result<(Vec<u8>, Asset), String> {
        let failed = |error: &dyn fmt::Display| format!("{}: {error}", path.display());
        let bytes = self.read(path).map_err(|error| failed(&error))?;
        let folder = path.parent().unwrap_or(Path::new("."));
        let asset = Asset::from_slice_with(&bytes, |name| {
            self.beside(folder, name).map_err(|error| format!("{name}: {error}"))
        });
        Ok((bytes, asset.map_err(|error| failed(&error))?))
    }

    /// A file that a model in `folder` names. The engine refuses absolute paths,
    /// `..` and URLs before it asks. A link could still lead outside.
    fn beside(&mut self, folder: &Path, name: &str) -> Result<Vec<u8>, String> {
        let folder = folder.canonicalize().map_err(|error| error.to_string())?;
        let path = folder.join(name).canonicalize().map_err(|error| error.to_string())?;

        if path.starts_with(&folder) {
            self.read(&path).map_err(|error| error.to_string())
        } else {
            Err("a link that leads outside the model's folder".to_owned())
        }
    }

    pub(crate) fn read(&mut self, path: &Path) -> std::io::Result<Vec<u8>> {
        let bytes = std::fs::read(path)?;
        self.0.insert(path.canonicalize()?, bytes.len());
        Ok(bytes)
    }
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
