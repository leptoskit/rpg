//! Optional baked light probes + adaptive exposure (`--probes` / `RPG_PROBES`), SHA-256 verified on load.
//!
//! Both stay off by default; passing `--probes` (or setting `RPG_PROBES=1` or `RPG_PROBES=<path>`)
//! verifies the file's SHA-256 against its manifest, attaches [`LightProbes3d`], and enables
//! [`Adaptation::natural`] metered on the boy's head.

use std::fmt::Write as _;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use leptoskit_game::leptoskit_3d::{Adaptation, LightProbes};
use leptoskit_game::{GameApp, LightProbes3d, Render3dSettings};

use crate::play::Game;

/// Default probe bake path relative to `out/` (the parent of `out/art`).
const DEFAULT_REL: &str = "engine/probes/landing-terms-12-home-03/places.probes";

/// Expected SHA-256 of the sealed `landing-terms-12-home-03/places.probes` v2 bake (`SHA256SUMS-c.txt`).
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

/// Reads a `.probes` file, verifies its SHA-256 against an adjacent manifest (or the sealed default hash),
/// and decodes the v2 light probes.
pub(crate) fn load_verified(path: &Path) -> Result<Arc<LightProbes>, String> {
    let bytes = fs::read(path).map_err(|error| format!("{}: {error}", path.display()))?;
    let actual = sha256_hex(&bytes);
    let expected = expected_hash(path)?;
    if actual != expected {
        return Err(format!("{}: SHA-256 mismatch (expected {expected}, got {actual})", path.display()));
    }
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

/// Finds the expected SHA-256 digest for `path` in a nearby `SHA256SUMS*.txt` / `SHA256SUMS` manifest,
/// or falls back to [`DEFAULT_SHA256`] for the sealed Landing+Home v2 bake.
fn expected_hash(path: &Path) -> Result<String, String> {
    let file_name = path
        .file_name()
        .and_then(|name| name.to_str())
        .ok_or_else(|| format!("{}: invalid probe filename", path.display()))?;
    let dir = path.parent().unwrap_or_else(|| Path::new("."));

    // Search both the file's own directory (`places.probes`) and its parent (`landing-terms-12-home-03/places.probes`).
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
            .map(|e| e.path())
            .filter(|p| {
                p.file_name()
                    .and_then(|n| n.to_str())
                    .is_some_and(|n| n == "SHA256SUMS" || (n.starts_with("SHA256SUMS") && n.ends_with(".txt")))
            })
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

    if path.ends_with("landing-terms-12-home-03/places.probes") {
        return Ok(DEFAULT_SHA256.to_owned());
    }

    Err(format!("{}: no SHA-256 manifest entry found for probe file", path.display()))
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

/// FIPS 180-4 SHA-256 digest as 64 lowercase hex characters.
fn sha256_hex(data: &[u8]) -> String {
    const K: [u32; 64] = [
        0x428a_2f98, 0x7137_4491, 0xb5c0_fbcf, 0xe9b5_dba5, 0x3956_c25b, 0x59f1_11f1, 0x923f_82a4, 0xab1c_5ed5,
        0xd807_aa98, 0x1283_5b01, 0x2431_85be, 0x550c_7dc3, 0x72be_5d74, 0x80de_b1fe, 0x9bdc_06a7, 0xc19b_f174,
        0xe49b_69c1, 0xefbe_4786, 0x0fc1_9dc6, 0x240c_a1cc, 0x2de9_2c6f, 0x4a74_84aa, 0x5cb0_a9dc, 0x76f9_88da,
        0x983e_5152, 0xa831_c66d, 0xb003_27c8, 0xbf59_7fc7, 0xc6e0_0bf3, 0xd5a7_9147, 0x06ca_6351, 0x1429_2967,
        0x27b7_0a85, 0x2e1b_2138, 0x4d2c_6dfc, 0x5338_0d13, 0x650a_7354, 0x766a_0abb, 0x81c2_c92e, 0x9272_2c85,
        0xa2bf_e8a1, 0xa81a_664b, 0xc24b_8b70, 0xc76c_51a3, 0xd192_e819, 0xd699_0624, 0xf40e_3585, 0x106a_a070,
        0x19a4_c116, 0x1e37_6c08, 0x2748_774c, 0x34b0_bcb5, 0x391c_0cb3, 0x4ed8_aa4a, 0x5b9c_ca4f, 0x682e_6ff3,
        0x748f_82ee, 0x78a5_636f, 0x84c8_7814, 0x8cc7_0208, 0x90be_fffa, 0xa450_6ceb, 0xbef9_a3f7, 0xc671_78f2,
    ];

    let mut h: [u32; 8] = [
        0x6a09_e667, 0xbb67_ae85, 0x3c6e_f372, 0xa54f_f53a, 0x510e_527f, 0x9b05_688c, 0x1f83_d9ab, 0x5be0_cd19,
    ];
    let bit_len = (data.len() as u64).wrapping_mul(8);
    let pad_len = (data.len() + 9).div_ceil(64) * 64;
    let mut padded = Vec::with_capacity(pad_len);
    padded.extend_from_slice(data);
    padded.push(0x80);
    padded.resize(pad_len - 8, 0);
    padded.extend_from_slice(&bit_len.to_be_bytes());

    let mut w = [0_u32; 64];
    for chunk in padded.as_chunks::<64>().0 {
        for (i, word) in chunk.as_chunks::<4>().0.iter().enumerate() {
            w[i] = u32::from_be_bytes(*word);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let t1 = hh.wrapping_add(s1).wrapping_add(ch).wrapping_add(K[i]).wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        for (slot, delta) in h.iter_mut().zip([a, b, c, d, e, f, g, hh]) {
            *slot = slot.wrapping_add(delta);
        }
    }

    let mut out = String::with_capacity(64);
    for word in h {
        let _ = write!(out, "{word:08x}");
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sha256_matches_nist_vectors() {
        assert_eq!(sha256_hex(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(sha256_hex(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        assert_eq!(
            sha256_hex(b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"),
            "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"
        );
    }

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
