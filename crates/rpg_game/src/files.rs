//! Finds and reads the content folder and the scenarios in it.
//!
//! `rpg_cli` does the same and keeps it to itself. `rpg_core` may not read files.

use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::fs;
use std::path::{Path, PathBuf};

use rpg_core::{Content, Recording, Scenario};
use sha2::{Digest, Sha256};

/// The content folder, and what is in it.
pub(crate) struct Library {
    folder: PathBuf,
    pub(crate) content: Content,
}

impl Library {
    /// Opens the folder that was asked for, or the nearest `content` here or above.
    pub(crate) fn open(asked_for: Option<PathBuf>) -> Result<Self, String> {
        let folder = match asked_for {
            Some(folder) => folder,
            None => find()?,
        };
        let mut files = BTreeMap::new();
        collect(&folder, "", &mut files)?;
        let content = Content::load(&files).map_err(|problems| problems.to_string())?;
        Ok(Self { folder, content })
    }

    /// A scenario by its name, or a saved game by its path.
    pub(crate) fn scenario(&self, name: &str) -> Result<Scenario, String> {
        let shipped = self.folder.join("scenarios").join(format!("{name}.json"));
        let path = if shipped.is_file() { shipped } else { PathBuf::from(name) };
        Scenario::parse(&path.display().to_string(), &read(&path)?, &self.content)
            .map_err(|problems| problems.to_string())
    }
}

/// What somebody did, as `rpg record` prints it.
pub(crate) fn recording(path: &Path) -> Result<Recording, String> {
    serde_json::from_str(&read(path)?).map_err(|error| format!("{}: {error}", path.display()))
}

/// Reads `path` and verifies its SHA-256 digest against the nearest `SHA256SUMS`, `SHA256SUMS*.txt`,
/// or `locked.sha256` manifest (falling back to `(suffix, expected_hex)` only when no manifest entry is found).
pub(crate) fn read_verified(path: &Path, fallback: Option<(&str, &str)>) -> Result<Vec<u8>, String> {
    let bytes = fs::read(path).map_err(|error| format!("{}: {error}", path.display()))?;
    let expected = expected_sha256(path, fallback)?;
    let actual = sha256_hex(&bytes);
    if actual != expected {
        return Err(format!("{}: SHA-256 mismatch (expected {expected}, got {actual})", path.display()));
    }
    Ok(bytes)
}

fn sha256_hex(bytes: &[u8]) -> String {
    let digest = Sha256::digest(bytes);
    let mut out = String::with_capacity(64);
    for byte in digest {
        let _ = write!(out, "{byte:02x}");
    }
    out
}

fn expected_sha256(path: &Path, fallback: Option<(&str, &str)>) -> Result<String, String> {
    let file_name = path
        .file_name()
        .and_then(|name| name.to_str())
        .ok_or_else(|| format!("{}: invalid filename", path.display()))?;
    let dir = path.parent().unwrap_or_else(|| Path::new("."));

    // Search both the file's own folder (`file`) and its parent (`folder/file`).
    let mut candidates = vec![(dir.to_path_buf(), file_name.to_owned())];
    if let (Some(parent), Some(folder)) = (dir.parent(), dir.file_name().and_then(|n| n.to_str())) {
        candidates.push((parent.to_path_buf(), format!("{folder}/{file_name}")));
    }

    for (folder, rel) in candidates {
        let Ok(entries) = fs::read_dir(&folder) else {
            continue;
        };
        let mut manifests: Vec<PathBuf> = entries
            .filter_map(Result::ok)
            .map(|entry| entry.path())
            .filter(|candidate| is_manifest(candidate))
            .collect();
        manifests.sort();
        for manifest in manifests {
            let Ok(text) = fs::read_to_string(&manifest) else {
                continue;
            };
            if let Some(hash) = find_in_manifest(&text, &rel) {
                return Ok(hash);
            }
        }
    }

    if let Some((suffix, expected)) = fallback
        && path.ends_with(suffix)
    {
        return Ok(expected.to_ascii_lowercase());
    }

    Err(format!("{}: no SHA-256 manifest entry found", path.display()))
}

fn is_manifest(path: &Path) -> bool {
    path.file_name().and_then(|name| name.to_str()).is_some_and(|name| {
        name == "SHA256SUMS"
            || name == "locked.sha256"
            || (name.starts_with("SHA256SUMS") && name.ends_with(".txt"))
    })
}

fn find_in_manifest(text: &str, target: &str) -> Option<String> {
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let mut parts = line.split_whitespace();
        let Some(hash) = parts.next() else {
            continue;
        };
        let Some(name) = parts.next() else {
            continue;
        };
        let name = name.trim_start_matches('*').trim_start_matches("./");
        if name == target && hash.len() == 64 && hash.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Some(hash.to_ascii_lowercase());
        }
    }
    None
}

fn find() -> Result<PathBuf, String> {
    let here = std::env::current_dir().map_err(|error| error.to_string())?;
    let found = here.ancestors().map(|folder| folder.join("content")).find(|folder| folder.join("cast.toml").is_file());
    found.ok_or_else(|| "there is no content folder here or above. Say where it is with --content".to_owned())
}

/// Every TOML file, by its path in the content folder.
fn collect(folder: &Path, inside: &str, files: &mut BTreeMap<String, String>) -> Result<(), String> {
    let wrong = |error: std::io::Error| format!("{}: {error}", folder.display());

    for entry in fs::read_dir(folder).map_err(wrong)? {
        let path = entry.map_err(wrong)?.path();
        let name = path.file_name().unwrap_or_default().to_string_lossy();

        if path.is_dir() {
            collect(&path, &format!("{inside}{name}/"), files)?;
        } else if name.ends_with(".toml") {
            files.insert(format!("{inside}{name}"), read(&path)?);
        }
    }

    Ok(())
}

fn read(path: &Path) -> Result<String, String> {
    fs::read_to_string(path).map_err(|error| format!("{}: {error}", path.display()))
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    pub(crate) fn library() -> Library {
        let folder = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content");
        Library::open(Some(folder)).expect("the content is whole")
    }

    pub(crate) fn content() -> Content {
        library().content
    }

    #[test]
    fn read_verified_accepts_manifest_match_and_rejects_tampered_or_missing() {
        let base = std::env::temp_dir().join(format!("rpg-files-verify-test-{}", std::process::id()));
        let sub = base.join("pack");
        let _ = fs::remove_dir_all(&base);
        fs::create_dir_all(&sub).expect("create temp dir");

        let file = sub.join("asset.bin");
        fs::write(&file, b"abc").expect("write file");
        let missing = read_verified(&file, None).expect_err("missing manifest must fail");
        assert!(missing.contains("no SHA-256 manifest"), "{missing}");

        let manifest = base.join("SHA256SUMS-c.txt");
        let good = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
        fs::write(&manifest, format!("{good}  pack/asset.bin\n")).expect("write manifest");
        assert_eq!(read_verified(&file, None).expect("matching manifest must pass"), b"abc");

        fs::write(&file, b"abd").expect("tamper file");
        let mismatch = read_verified(&file, None).expect_err("tampered bytes must fail");
        assert!(mismatch.contains("SHA-256 mismatch"), "{mismatch}");

        let _ = fs::remove_dir_all(&base);
    }
}
