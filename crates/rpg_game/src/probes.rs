//! Optional baked light probes + adaptive exposure (`--probes` / `RPG_PROBES`), SHA-256 verified on load.
//!
//! Both stay off by default; passing `--probes` (or setting `RPG_PROBES=1` or `RPG_PROBES=<path>`)
//! verifies the file's SHA-256 against its manifest via [`crate::files::read_verified`], attaches
//! [`LightProbes3d`], and enables [`Adaptation::natural`] metered on the boy's head.

use std::path::{Path, PathBuf};
use std::sync::Arc;

use leptoskit_game::leptoskit_3d::{Adaptation, LightProbes};
use leptoskit_game::{GameApp, LightProbes3d, Render3dSettings};

use crate::files;
use crate::play::Game;

/// Default probe bake path relative to `out/` (the parent of `out/art`).
const DEFAULT_REL: &str = "engine/probes/landing-terms-12-home-03/places.probes";

/// Sealed path suffix and SHA-256 of `landing-terms-12-home-03/places.probes` (`SHA256SUMS-c.txt`).
const DEFAULT_TAIL: &str = "landing-terms-12-home-03/places.probes";
const DEFAULT_SHA256: &str = "2418cab9026fce39ff5e0719fa6f7f43822e9cc25fe19d544adc544f28898331";

/// Resolves `--probes` / `RPG_PROBES` to a concrete `.probes` file path.
pub(crate) fn resolve(spec: &Path, art: &Path) -> PathBuf {
    let raw = spec.to_str().map(str::trim);
    if matches!(raw, Some("" | "1" | "true" | "default")) {
        art.parent().unwrap_or(art).join(DEFAULT_REL)
    } else {
        spec.to_path_buf()
    }
}

/// Reads a `.probes` file, verifies its SHA-256 against its manifest, and decodes the v2 light probes.
pub(crate) fn load_verified(path: &Path) -> Result<Arc<LightProbes>, String> {
    let bytes = files::read_verified(path, Some((DEFAULT_TAIL, DEFAULT_SHA256)))?;
    let probes = LightProbes::from_bytes(&bytes).map_err(|error| format!("{}: {error}", path.display()))?;
    Ok(Arc::new(probes))
}

/// Loads, SHA-256-verifies, and attaches a baked light-probe volume together with natural
/// adaptive exposure (`Adaptation::natural`) metered on the boy's head.
pub(crate) fn attach(app: &mut GameApp, spec: &Path, art: &Path) -> Result<(), String> {
    let path = resolve(spec, art);
    let probes = load_verified(&path)?;
    let head = app.world().get::<Game>().map(|game| game.boy_head().to_array());
    let world = app.world_mut();
    let _ = world.spawn((LightProbes3d(probes),));
    if let Some(settings) = world.get_mut::<Render3dSettings>() {
        settings.post_process.adaptation = Some(Adaptation { point: head, ..Adaptation::natural() });
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::*;

    #[test]
    fn load_rejects_tampered_bytes_and_missing_manifest() {
        let base = std::env::temp_dir().join(format!("rpg-probes-test-{}", std::process::id()));
        let sub = base.join("bake");
        let _ = fs::remove_dir_all(&base);
        fs::create_dir_all(&sub).expect("create temp dir");

        let file = sub.join("test.probes");
        fs::write(&file, b"not-a-probe").expect("write probe");
        let missing = load_verified(&file).expect_err("missing manifest must fail");
        assert!(missing.contains("no SHA-256 manifest"), "{missing}");

        let manifest = base.join("SHA256SUMS-c.txt");
        let wrong_hash = "0".repeat(64);
        fs::write(&manifest, format!("{wrong_hash}  bake/test.probes\n")).expect("write manifest");
        let mismatch = load_verified(&file).expect_err("tampered bytes must fail");
        assert!(mismatch.contains("SHA-256 mismatch"), "{mismatch}");

        let _ = fs::remove_dir_all(&base);
    }

    #[test]
    #[ignore = "needs the sealed v2 light probe bake in out/engine/probes"]
    fn verified_default_probe_file_loads_as_v2() {
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let art = art.expect("art folder");
        let path = resolve(Path::new("1"), &art);
        let probes = load_verified(&path).expect("v2 probes should verify and decode");
        assert!(Arc::strong_count(&probes) == 1);
    }
}
