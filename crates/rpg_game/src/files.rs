//! Finds and reads the content folder and the scenarios in it.
//!
//! Content folder loading goes through [`rpg_script::Library`] so non-content
//! files such as `lines.toml` are skipped in one place. `rpg_core` may not read
//! files.

use std::collections::{BTreeMap, HashMap};
use std::fmt::Write as _;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::{LazyLock, Mutex};
use std::time::SystemTime;

use rpg_core::{Content, Recording, Scenario};
use rpg_moment::{Moment, is_short};
use sha2::{Digest, Sha256};

/// The content folder, and what is in it.
pub(crate) struct Library {
    pub(crate) folder: PathBuf,
    pub(crate) files: BTreeMap<String, String>,
    pub(crate) content: Content,
}

impl Library {
    /// Opens the folder that was asked for, or the nearest `content` here or above.
    pub(crate) fn open(asked_for: Option<PathBuf>) -> Result<Self, String> {
        let library = rpg_script::Library::open(asked_for)?;
        Ok(Self { folder: library.folder, files: library.files, content: library.content })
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

/// Reads a moment from either a one-line `/m1/...` short string or a JSON file path.
pub(crate) fn load_moment(spec: &str) -> Result<Moment, String> {
    if is_short(spec) {
        return Moment::from_short(spec);
    }
    let path = Path::new(spec);
    let text = read(path)?;
    Moment::parse(&text).map_err(|error| format!("{spec}: {error}"))
}

/// Writes a moment JSON file atomically, creating parent directories if needed.
pub(crate) fn write_moment(path: &Path, moment: &Moment) -> Result<(), String> {
    let wrong = |error: std::io::Error| format!("{}: {error}", path.display());
    let unfinished = path.with_extension("json.part");
    if let Some(folder) = path.parent()
        && !folder.as_os_str().is_empty()
    {
        fs::create_dir_all(folder).map_err(wrong)?;
    }
    fs::write(&unfinished, moment.to_json() + "\n").map_err(wrong)?;
    fs::rename(&unfinished, path).map_err(wrong)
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

/// Streams `path` through SHA-256 and verifies its digest against the nearest manifest without
/// buffering the entire file in RAM.
pub(crate) fn verify(path: &Path, fallback: Option<(&str, &str)>) -> Result<(), String> {
    use std::io::Read as _;

    let expected = expected_sha256(path, fallback)?;
    let mut file = fs::File::open(path).map_err(|error| format!("{}: {error}", path.display()))?;
    let mut hasher = Sha256::new();
    let mut buf = [0_u8; 64 * 1024];
    loop {
        let read = file.read(&mut buf).map_err(|error| format!("{}: {error}", path.display()))?;
        if read == 0 {
            break;
        }
        hasher.update(&buf[..read]);
    }
    let actual = format_digest(hasher.finalize());
    if actual != expected {
        return Err(format!("{}: SHA-256 mismatch (expected {expected}, got {actual})", path.display()));
    }
    Ok(())
}

fn sha256_hex(bytes: &[u8]) -> String {
    format_digest(Sha256::digest(bytes))
}

fn format_digest(digest: impl IntoIterator<Item = u8>) -> String {
    let mut out = String::with_capacity(64);
    for byte in digest {
        let _ = write!(out, "{byte:02x}");
    }
    out
}

type ManifestStamp = (u64, Option<SystemTime>);
type ManifestEntry = (ManifestStamp, HashMap<String, String>);

static MANIFEST_CACHE: LazyLock<Mutex<HashMap<PathBuf, ManifestEntry>>> = LazyLock::new(|| Mutex::new(HashMap::new()));

fn manifest_lookup(manifest: &Path, target: &str) -> Option<String> {
    let meta = fs::metadata(manifest).ok()?;
    let stamp: ManifestStamp = (meta.len(), meta.modified().ok());
    if let Ok(cache) = MANIFEST_CACHE.lock()
        && let Some((cached_stamp, entries)) = cache.get(manifest)
        && *cached_stamp == stamp
    {
        return entries.get(target).cloned();
    }

    let text = fs::read_to_string(manifest).ok()?;
    let entries = parse_manifest(&text);
    let found = entries.get(target).cloned();
    if let Ok(mut cache) = MANIFEST_CACHE.lock() {
        cache.insert(manifest.to_path_buf(), (stamp, entries));
    }
    found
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
            if let Some(hash) = manifest_lookup(&manifest, &rel) {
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
        name == "SHA256SUMS" || name == "locked.sha256" || (name.starts_with("SHA256SUMS") && name.ends_with(".txt"))
    })
}

fn parse_manifest(text: &str) -> HashMap<String, String> {
    let mut entries = HashMap::new();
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
        if hash.len() == 64 && hash.bytes().all(|b| b.is_ascii_hexdigit()) {
            entries.entry(name.to_owned()).or_insert_with(|| hash.to_ascii_lowercase());
        }
    }
    entries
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
        verify(&file, None).expect("streaming verify must pass");

        fs::write(&file, b"abd").expect("tamper file");
        let mismatch = read_verified(&file, None).expect_err("tampered bytes must fail");
        assert!(mismatch.contains("SHA-256 mismatch"), "{mismatch}");
        let mismatch_stream = verify(&file, None).expect_err("streaming verify must catch tamper");
        assert!(mismatch_stream.contains("SHA-256 mismatch"), "{mismatch_stream}");

        let _ = fs::remove_dir_all(&base);
    }

    fn copy_dir(src: &Path, dst: &Path) {
        fs::create_dir_all(dst).expect("mkdir");
        for entry in fs::read_dir(src).expect("read dir") {
            let entry = entry.expect("entry");
            let from = entry.path();
            let to = dst.join(entry.file_name());
            if from.is_dir() {
                copy_dir(&from, &to);
            } else {
                fs::copy(&from, &to).expect("copy");
            }
        }
    }

    #[test]
    fn opens_content_folder_holding_lines_toml() {
        let dir = std::env::temp_dir().join(format!("rpg-game-lines-toml-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        copy_dir(&Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content"), &dir);

        fs::write(dir.join(rpg_script::LINES), "[Q2-310]\nby = \"owner\"\nlocked = true\nwords = \"77d0c1e2\"\n")
            .expect("write lines.toml");
        let lib = Library::open(Some(dir.clone())).expect("rpg-game must load a content folder holding lines.toml");
        assert!(lib.scenario("quest2-parcel").is_ok());

        fs::write(dir.join("unexpected.toml"), "a = 1\n").expect("write unknown toml");
        let err = Library::open(Some(dir.clone())).err().expect("unknown toml must still be refused");
        assert!(err.contains("unexpected.toml"), "{err}");

        let _ = fs::remove_dir_all(&dir);
    }
}
