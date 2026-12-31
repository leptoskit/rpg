//! Optional baked light probes + adaptive & local exposure (`--probes` / `RPG_PROBES`), SHA-256 verified on load.
//!
//! Both stay off by default; passing `--probes` (or setting `RPG_PROBES=1` or `RPG_PROBES=<path>`)
//! verifies the file's SHA-256 against its manifest via [`crate::files::read_verified`], attaches
//! [`LightProbes3d`], and enables [`Adaptation::natural`] metered on the boy's head alongside
//! the place's `look.json` local-exposure curve (or [`LocalExposure::natural`] if none is set).

use std::path::{Path, PathBuf};
use std::sync::Arc;

use leptoskit_game::leptoskit_3d::{Adaptation, LightProbes, LocalExposure};
use leptoskit_game::{GameApp, LightProbes3d, Render3dSettings};
use rpg_look::Place;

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

/// Returns the local-exposure curve to apply with `--probes`: the place's `look.json` curve via
/// `rpg_look`'s reader when present, or [`LocalExposure::natural`] otherwise.
pub(crate) fn local_exposure(place: &Place) -> Result<LocalExposure, String> {
    Ok(place.local_exposure()?.unwrap_or_else(LocalExposure::natural))
}

/// Loads, SHA-256-verifies, and attaches a baked light-probe volume together with natural
/// adaptive exposure (`Adaptation::natural`, metered on the boy's head) and shadow lift
/// from [`local_exposure`].
pub(crate) fn attach(app: &mut GameApp, place: &Place, spec: &Path, art: &Path) -> Result<(), String> {
    let path = resolve(spec, art);
    let probes = load_verified(&path)?;
    let head = app.world().get::<Game>().map(|game| game.boy_head().to_array());
    let lift = local_exposure(place)?;
    let world = app.world_mut();
    let _ = world.spawn((LightProbes3d(probes),));
    if let Some(settings) = world.get_mut::<Render3dSettings>() {
        settings.post_process.adaptation = Some(Adaptation { point: head, ..Adaptation::natural() });
        settings.post_process.local_exposure = Some(lift);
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
        let place = Place::read(crate::LANDING, Some(&art)).expect("landing place");
        assert_eq!(place.local_exposure(), Ok(Some(LocalExposure::natural())));
        assert_eq!(local_exposure(&place), Ok(LocalExposure::natural()));
    }

    /// Renders matched 1080p game-camera stills at the Shelter two-shot and inside Home's room with
    /// `--probes` OFF vs ON (probes + `Adaptation::natural()` + `LocalExposure::natural()`).
    #[test]
    #[ignore = "needs sealed Landing terms-14, Home, probes bake, GPU, and RPG_OUT"]
    fn probes_local_exposure_stills() {
        use leptoskit_game::leptoskit_3d::AntiAliasing;
        use leptoskit_game::{CameraCut, GameRenderer3d};
        use rpg_core::autoplay::{Player, Style};

        let out = std::env::var_os("RPG_OUT").expect("RPG_OUT is a folder");
        let out = Path::new(&out);
        std::fs::create_dir_all(out).expect("mkdir");
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = crate::files::tests::library();

        let (w, h) = (1920_u32, 1080_u32);
        let pen = rpg_look::Pen::new(22.5).expect("pen");
        let mut renderer = GameRenderer3d::new().expect("GPU");

        for with_probes in [false, true] {
            let tag = if with_probes { "on" } else { "off" };
            let label = if with_probes {
                "ENGINE, the game (--probes on, local exposure)"
            } else {
                "ENGINE, the game (--probes off)"
            };

            // 1. Shelter two-shot at Dad's line "So I have." from the game's own camera.
            {
                let mut scenario = lib.scenario("quest2-parcel").expect("parcel");
                scenario.state.scenes_done.remove("q2_a_net");
                let rules = crate::rules::Rules::new(
                    lib.content.clone(),
                    scenario,
                    crate::rules::Who::Player(Player {
                        picks: std::collections::BTreeSet::new(),
                        style: Style::Curious,
                    }),
                );
                let mut app = crate::play::app(
                    rules,
                    &place,
                    &art,
                    false,
                    crate::play::Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true },
                )
                .expect("shelter app");
                if with_probes {
                    attach(&mut app, &place, Path::new("1"), &art).expect("attach probes");
                }
                let mut hit_tick = 0_u64;
                for _ in 0..1800 {
                    app.update(1.0 / 60.0);
                    let g = app.world().get::<Game>().expect("g");
                    if g.rules
                        .view
                        .scene
                        .as_ref()
                        .and_then(|s| s.says.as_deref())
                        .is_some_and(|s| s.contains("So I have"))
                    {
                        hit_tick = g.rules.scenario.state.tick;
                        break;
                    }
                }
                assert!(hit_tick > 0, "did not reach Dad's 'So I have.' line");
                leptoskit_game::propagate_transforms(app.world_mut());
                app.world_mut().insert(CameraCut);
                let mut rgba = Vec::new();
                for _ in 0..24 {
                    rgba = renderer.render_frame(app.world_mut(), None, w, h).expect("render shelter");
                }
                let file = out.join(format!("engine_people_shelter_{tag}.png"));
                let mut img = image::RgbaImage::from_raw(w, h, rgba).expect("rgba");
                pen.write_over(&mut img, 12, 12, label);
                img.save(&file).expect("save");
                println!("wrote {} (tick {hit_tick})", file.display());
            }

            // 2. Boy inside Home's room from the game's own camera (facing east toward the mat, wrapper, and pots).
            {
                let mut scenario = lib.scenario("quest2-wall").expect("wall");
                let hero = scenario.state.cast.get_mut(rpg_core::HERO).expect("hero");
                hero.at = rpg_core::Vec3::new(71.6, 113.0, 0.0);
                hero.facing = rpg_core::Vec3::new(1.0, 0.0, 0.0);
                let rules = crate::rules::Rules::new(lib.content.clone(), scenario, crate::rules::Who::Hands);
                let mut app = crate::play::app(
                    rules,
                    &place,
                    &art,
                    false,
                    crate::play::Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true },
                )
                .expect("home app");
                if with_probes {
                    attach(&mut app, &place, Path::new("1"), &art).expect("attach probes");
                }
                for _ in 0..90 {
                    app.update(1.0 / 60.0);
                }
                leptoskit_game::propagate_transforms(app.world_mut());
                app.world_mut().insert(CameraCut);
                let mut rgba = Vec::new();
                for _ in 0..36 {
                    rgba = renderer.render_frame(app.world_mut(), None, w, h).expect("render home");
                }
                let file = out.join(format!("engine_people_home_{tag}.png"));
                let mut img = image::RgbaImage::from_raw(w, h, rgba).expect("rgba");
                pen.write_over(&mut img, 12, 12, label);
                img.save(&file).expect("save");
                println!("wrote {}", file.display());
            }
        }
    }
}
