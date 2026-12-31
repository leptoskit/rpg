//! Addressable moments of the game.
//!
//! A [`Moment`] puts anybody, on any machine, in front of the same instant of
//! the story. It carries both an exact snapshot (`before` + `since`) and a
//! durable story anchor (`at`: quest, scene, line and ticks after the line
//! began), plus an optional camera in map metres and a one-line short form.
//!
//! A [`mark::Mark`] is a moment with a kind of fault and a few words.
//!
//! This crate reads no files and knows no renderer. Callers pass in the
//! in-memory content map and a scenario loader.

mod index;
pub mod mark;
mod resolve;
mod short;

use std::collections::BTreeMap;
use std::fmt::Write as _;

use rpg_core::Recording;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

pub use index::{LineLocation, StoryIndex};
pub use resolve::{LiveContext, MakeRequest, ResolveOptions, Resolved, Way, from_live, make_at, resolve};
pub use short::{MAX_SHORT_LEN, is_short};

/// The version of the moment format this crate reads and writes.
pub const VERSION: u32 = 1;

/// Short git commit SHA captured at compile time (or `"unknown"` outside a git checkout).
pub const BUILD: &str = env!("RPG_BUILD");

/// The default content pack name.
pub const DEFAULT_PACK: &str = "era-1";

/// How many ticks before the target instant a snapshot sits so bodies, cloth,
/// and animals can settle behind the loading cover (3 seconds at 60 ticks/s).
pub const LEAD_IN_TICKS: u64 = 180;

/// An addressable instant of the game (`docs/tools.md`, section 2).
///
/// Only the first five fields (`version`, `pack`, `content`, `build`, `at`)
/// must be present.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Moment {
    /// The version of this format.
    pub version: u32,
    /// Which content pack it belongs to (today `"era-1"`).
    pub pack: String,
    /// 12-hex-char SHA-256 of the files the rules read: `cast.toml`,
    /// `items.toml`, `places/*.toml`, and `quests/*.toml`.
    pub content: String,
    /// The commit of the game that made it.
    pub build: String,
    /// The story anchor: quest, scene, line, and ticks after the line began.
    pub at: Anchor,
    /// Which options the player had chosen so the anchor can be reached again.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub picks: Vec<String>,
    /// The whole state a few seconds before the instant, as a `Scenario` JSON
    /// value. Stored raw so a moment naming a removed line, person, or thing
    /// still parses and falls back cleanly.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub before: Option<serde_json::Value>,
    /// What the player did from `before` to the instant.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub since: Option<Recording>,
    /// The scenario's name and the whole recording from its start.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub from_start: Option<FromStart>,
    /// Camera pose in the map's metres (`[east, north, height_above_ground]`).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub camera: Option<CameraPose>,
    /// A rectangle on the picture as fractions from 0 to 1: `[left, top, width, height]`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub region: Option<[f64; 4]>,
    /// What the rectangle is on: a person, a thing, or a named part of a model.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub subject: Option<String>,
    /// Hashes of the line's words and of the voice take that was playing.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub said: Option<Said>,
    /// An entry in the family's ledger, once there is one.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub deed: Option<String>,
    /// The hash of an attached PNG, if any.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub picture: Option<String>,
    /// The hash of an attached short film, if any.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub clip: Option<String>,
}

/// Where in the story a moment sits.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Anchor {
    /// Quest file stem (e.g. `"q2_the_goat_on_the_roof"`).
    pub quest: String,
    /// Scene id playing at the instant, or `None` when nobody is in a scene.
    #[serde(default)]
    pub scene: Option<String>,
    /// Line id currently spoken or most recently spoken.
    #[serde(default)]
    pub line: Option<String>,
    /// Ticks elapsed since `line` began.
    #[serde(default)]
    pub plus: u64,
}

/// A full replay from the start of a named scenario.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct FromStart {
    /// Name of the starting scenario (e.g. `"quest2-wall"` or `"quest1-start"`).
    pub scenario: String,
    /// Every action from the start of `scenario` to the instant.
    pub recording: Recording,
}

/// Camera pose in the map's metres (`[east, north, height_above_ground]`).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CameraPose {
    /// Camera position in map metres (`[east, north, height_above_ground]`).
    pub eye: [f64; 3],
    /// Point the camera looks at, in map metres (`[east, north, height_above_ground]`).
    pub target: [f64; 3],
    /// Vertical field of view, in degrees.
    pub fov_degrees: f64,
}

/// Hashes identifying the text and voice take of the anchored line.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Said {
    /// 12-hex-char SHA-256 of the line's words.
    pub words: String,
    /// Hash of the voice take that was playing, once voices exist.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub take: Option<String>,
}

impl Moment {
    /// Parses a moment from either JSON or the one-line short form (`/m1/...`).
    ///
    /// # Errors
    ///
    /// Returns a clear message if the text is malformed, has an unsupported
    /// version, or fails field validation.
    pub fn parse(text: &str) -> Result<Self, String> {
        if is_short(text) { Self::from_short(text) } else { Self::from_json(text) }
    }

    /// Parses a moment from JSON.
    ///
    /// # Errors
    ///
    /// Returns a clear message if the JSON is malformed, has an unsupported
    /// version, or has invalid camera/region numbers.
    pub fn from_json(text: &str) -> Result<Self, String> {
        let moment: Self = serde_json::from_str(text).map_err(|error| error.to_string())?;
        moment.validate()?;
        Ok(moment)
    }

    /// Formats this moment as pretty-printed JSON.
    ///
    /// # Panics
    ///
    /// Never: a [`Moment`] is plain data and always has a JSON representation.
    #[must_use]
    pub fn to_json(&self) -> String {
        serde_json::to_string_pretty(self).expect("a moment is plain data")
    }

    /// Validates structural invariants (version, non-empty pack, finite camera/region).
    ///
    /// # Errors
    ///
    /// Describes the first invalid field.
    pub fn validate(&self) -> Result<(), String> {
        if self.version != VERSION {
            return Err(format!("moment is version {}, and this build reads version {VERSION}", self.version));
        }
        if self.pack.trim().is_empty() {
            return Err("moment has an empty pack".to_owned());
        }
        if let Some(camera) = &self.camera {
            camera.validate()?;
        }
        if let Some(region) = self.region {
            validate_region(region)?;
        }
        Ok(())
    }
}

impl CameraPose {
    /// Checks that coordinates are finite, `eye != target`, and `fov_degrees` is in `(1, 179)`.
    ///
    /// # Errors
    ///
    /// Describes what is invalid about the camera pose.
    pub fn validate(&self) -> Result<(), String> {
        if !self.eye.iter().all(|v| v.is_finite()) || !self.target.iter().all(|v| v.is_finite()) {
            return Err("camera coordinates must be finite".to_owned());
        }
        let dx = self.target[0] - self.eye[0];
        let dy = self.target[1] - self.eye[1];
        let dz = self.target[2] - self.eye[2];
        if (dx * dx + dy * dy + dz * dz).sqrt() < 1e-4 {
            return Err("camera eye and target must be distinct".to_owned());
        }
        if !self.fov_degrees.is_finite() || !(1.0..179.0).contains(&self.fov_degrees) {
            return Err(format!("camera fov_degrees must be between 1 and 179, got {}", self.fov_degrees));
        }
        Ok(())
    }
}

/// Validates a screen region `[left, top, width, height]` with fractions in `[0, 1]`.
pub(crate) fn validate_region(region: [f64; 4]) -> Result<(), String> {
    if !region.iter().all(|v| v.is_finite() && (0.0..=1.0).contains(v)) {
        return Err(format!("region values must be fractions in [0, 1], got {region:?}"));
    }
    if region[2] <= 0.0 || region[3] <= 0.0 {
        return Err(format!("region width and height must be positive, got {region:?}"));
    }
    Ok(())
}

/// Parses a line specification such as `"Q2-310"` or `"Q2-310+84"`.
///
/// # Errors
///
/// Returns an error if the line id is empty or the `+ticks` suffix is not an integer.
pub fn parse_line_spec(spec: &str) -> Result<(String, u64), String> {
    let spec = spec.trim();
    if spec.is_empty() {
        return Err("line specification is empty".to_owned());
    }
    if let Some((line, plus)) = spec.split_once('+') {
        let line = line.trim();
        if line.is_empty() {
            return Err(format!("missing line id before '+' in \"{spec}\""));
        }
        let ticks: u64 = plus
            .trim()
            .parse()
            .map_err(|_| format!("invalid tick offset \"{plus}\" in \"{spec}\" (expected a whole number)"))?;
        Ok((line.to_owned(), ticks))
    } else {
        Ok((spec.to_owned(), 0))
    }
}

/// Whether a path inside `content/` is read by the rules (`rpg_core`).
///
/// Only `cast.toml`, `items.toml`, `places/*.toml`, and `quests/*.toml` affect
/// simulation state. Scenarios and editorial files such as `lines.toml` do not.
#[must_use]
pub fn is_rule_file(path: &str) -> bool {
    path == "cast.toml"
        || path == "items.toml"
        || (path.starts_with("places/") && path.ends_with(".toml"))
        || (path.starts_with("quests/") && path.ends_with(".toml"))
}

/// 12-hex-char SHA-256 over the files that `rpg_core` reads.
#[must_use]
pub fn content_hash(files: &BTreeMap<String, String>) -> String {
    let mut hasher = Sha256::new();
    for (path, text) in files {
        if is_rule_file(path) {
            hasher.update(path.as_bytes());
            hasher.update([0]);
            for chunk in text.split('\r') {
                hasher.update(chunk.as_bytes());
            }
            hasher.update([0]);
        }
    }
    short_hex(&hasher.finalize())
}

/// 12-hex-char SHA-256 of a line's spoken words.
#[must_use]
pub fn words_hash(words: &str) -> String {
    let digest = Sha256::digest(words.as_bytes());
    short_hex(&digest)
}

fn short_hex(digest: &[u8]) -> String {
    let mut out = String::with_capacity(12);
    for byte in &digest[..6] {
        let _ = write!(out, "{byte:02x}");
    }
    out
}

#[cfg(test)]
mod tests {
    use std::path::Path;

    use rpg_core::Content;

    use super::*;

    pub(crate) fn load_repo_content() -> (BTreeMap<String, String>, Content) {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content");
        let mut files = BTreeMap::new();
        collect_toml(&root, "", &mut files);
        let content = Content::load(&files).expect("repo content loads cleanly");
        (files, content)
    }

    pub(crate) fn load_repo_scenario(name: &str, content: &Content) -> Result<rpg_core::Scenario, String> {
        let path = Path::new(env!("CARGO_MANIFEST_DIR")).join(format!("../../content/scenarios/{name}.json"));
        let text = std::fs::read_to_string(&path).map_err(|error| format!("{}: {error}", path.display()))?;
        rpg_core::Scenario::parse(&path.display().to_string(), &text, content).map_err(|p| p.to_string())
    }

    fn collect_toml(folder: &Path, prefix: &str, files: &mut BTreeMap<String, String>) {
        for entry in std::fs::read_dir(folder).expect("read dir") {
            let path = entry.expect("entry").path();
            let name = path.file_name().expect("file name").to_string_lossy();
            if path.is_dir() {
                collect_toml(&path, &format!("{prefix}{name}/"), files);
            } else if name.ends_with(".toml") {
                let text = std::fs::read_to_string(&path).expect("read toml");
                files.insert(format!("{prefix}{name}"), text);
            }
        }
    }

    #[test]
    fn content_hash_tracks_rule_files_only() {
        let (mut files, _) = load_repo_content();
        let base = content_hash(&files);
        assert_eq!(base.len(), 12);
        assert!(base.bytes().all(|b| b.is_ascii_hexdigit()));

        files.insert("lines.toml".to_owned(), "[Q2-310]\nby = \"owner\"\n".to_owned());
        files.insert("scenarios/quest2-wall.json".to_owned(), "{}".to_owned());
        assert_eq!(content_hash(&files), base, "non-rule files must not change content hash");

        files.get_mut("quests/q2_the_goat_on_the_roof.toml").expect("q2").push_str("\n# edit\n");
        assert_ne!(content_hash(&files), base, "quest edit must change content hash");
    }

    #[test]
    fn parses_all_three_examples_from_docs_tools() {
        let ex1 = r#"{ "version": 1, "pack": "era-1", "content": "3f9c21ab04de", "build": "ecc0bed",
          "at": { "quest": "q2_the_goat_on_the_roof", "scene": "q2_the_names", "line": "Q2-740", "plus": 0 },
          "subject": "dad", "said": { "words": "9b1e04c7aa21", "take": "f45ddda7bbe0" } }"#;
        let m1 = Moment::from_json(ex1).expect("example 1");
        assert_eq!(m1.at.line.as_deref(), Some("Q2-740"));
        assert_eq!(m1.subject.as_deref(), Some("dad"));

        let ex2 = r#"{ "version": 1, "pack": "era-1", "content": "3f9c21ab04de", "build": "ecc0bed",
          "at": { "quest": "q2_the_goat_on_the_roof", "scene": "q2_the_parcel", "line": "Q2-310", "plus": 118 },
          "picks": ["pit_good"],
          "camera": { "eye": [64.1, 113.9, 1.35], "target": [65.0, 115.2, 1.42], "fov_degrees": 38 },
          "region": [0.46, 0.31, 0.08, 0.06], "subject": "mum/mouth",
          "said": { "words": "77d0c1e2b9f4", "take": "02ac9913de57" } }"#;
        let m2 = Moment::from_json(ex2).expect("example 2");
        assert_eq!(m2.at.plus, 118);
        assert_eq!(m2.picks, vec!["pit_good"]);

        let ex3 = r#"{ "version": 1, "pack": "era-1", "content": "3f9c21ab04de", "build": "ecc0bed",
          "at": { "quest": "q2_the_goat_on_the_roof", "scene": null, "line": "Q2-010", "plus": 1460 },
          "camera": { "eye": [52.8, 101.5, 1.2], "target": [55.9, 106.9, 4.0], "fov_degrees": 50 },
          "region": [0.12, 0.05, 0.30, 0.55], "subject": "silk_cotton/bark" }"#;
        let m3 = Moment::from_json(ex3).expect("example 3");
        assert_eq!(m3.at.scene, None);
        assert_eq!(m3.at.plus, 1460);
    }

    #[test]
    fn parse_line_spec_handles_plain_and_plus() {
        assert_eq!(parse_line_spec("Q2-310"), Ok(("Q2-310".to_owned(), 0)));
        assert_eq!(parse_line_spec("Q2-310+84"), Ok(("Q2-310".to_owned(), 84)));
        assert!(parse_line_spec("+84").is_err());
        assert!(parse_line_spec("Q2-310+abc").is_err());
    }
}
