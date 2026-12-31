//! CLI integration tests for `rpg moment make|show|check`.

use std::fs;
use std::path::PathBuf;
use std::process::Command;

fn rpg() -> Command {
    Command::new(env!("CARGO_BIN_EXE_rpg"))
}

fn temp_dir(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("rpg-cli-moment-{name}-{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("create temp dir");
    dir
}

#[test]
fn moment_make_show_check_matches_rpg_hash() {
    let dir = temp_dir("roundtrip");
    let moment_file = dir.join("q2-310.json");
    let saved_file = dir.join("resolved.json");

    let make = rpg()
        .args([
            "--json",
            "moment",
            "make",
            "--at",
            "Q2-310+84",
            "--camera",
            "64.1,113.9,1.35,65.0,115.2,1.42,38",
            "--region",
            "0.46,0.31,0.08,0.06",
            "--subject",
            "mum/mouth",
            "--out",
        ])
        .arg(&moment_file)
        .output()
        .expect("run rpg moment make");
    assert!(make.status.success(), "make stderr: {}", String::from_utf8_lossy(&make.stderr));
    let made: serde_json::Value = serde_json::from_slice(&make.stdout).expect("make json");
    let made_hash = made["hash"].as_str().expect("made hash").to_owned();
    let short = made["short"].as_str().expect("short").to_owned();
    assert!(short.starts_with("/m1/"), "{short}");
    assert!(short.len() < 500, "{short}");

    let show = rpg().args(["--json", "moment", "show"]).arg(&moment_file).output().expect("run rpg moment show");
    assert!(show.status.success(), "show stderr: {}", String::from_utf8_lossy(&show.stderr));
    let shown: serde_json::Value = serde_json::from_slice(&show.stdout).expect("show json");
    assert_eq!(shown["content_matches"], true);
    assert_eq!(shown["words_changed"], false);

    let check = rpg()
        .args(["--json", "moment", "check"])
        .arg(&moment_file)
        .arg("--out")
        .arg(&saved_file)
        .output()
        .expect("run rpg moment check");
    assert!(check.status.success(), "check stderr: {}", String::from_utf8_lossy(&check.stderr));
    let checked: serde_json::Value = serde_json::from_slice(&check.stdout).expect("check json");
    assert_eq!(checked["way"], "snapshot");
    assert_eq!(checked["hash"], made_hash);

    let hash_out = rpg().args(["--json", "hash"]).arg(&saved_file).output().expect("run rpg hash");
    assert!(hash_out.status.success());
    let hashed: serde_json::Value = serde_json::from_slice(&hash_out.stdout).expect("hash json");
    assert_eq!(hashed["hash"], made_hash);

    // Checking the short-form string directly also resolves to the exact same hash.
    let short_check = rpg().args(["--json", "moment", "check", &short]).output().expect("run rpg moment check short");
    assert!(short_check.status.success(), "short check stderr: {}", String::from_utf8_lossy(&short_check.stderr));
    let short_checked: serde_json::Value = serde_json::from_slice(&short_check.stdout).expect("short check json");
    assert_eq!(short_checked["way"], "anchor");
    assert_eq!(short_checked["hash"], made_hash);

    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn moment_check_survives_edited_content_and_removed_line() {
    let dir = temp_dir("edits");
    let content_copy = dir.join("content");
    copy_dir(PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../content").as_path(), &content_copy);

    let moment_file = dir.join("q2-310.json");
    let make = rpg()
        .arg("--content")
        .arg(&content_copy)
        .args(["moment", "make", "--at", "Q2-310", "--out"])
        .arg(&moment_file)
        .output()
        .expect("make");
    assert!(make.status.success(), "{}", String::from_utf8_lossy(&make.stderr));

    // Edit Q2-010 to add 10 words, then verify `rpg moment check` still succeeds.
    let q2_path = content_copy.join("quests/q2_the_goat_on_the_roof.toml");
    let orig = fs::read_to_string(&q2_path).expect("read q2");
    let edited = orig.replacen(
        r#"says = "Stop there. Don't lean on anything.""#,
        r#"says = "Stop right there by the yard. Please do not lean on anything at all today.""#,
        1,
    );
    assert_ne!(orig, edited);
    fs::write(&q2_path, &edited).expect("write edited q2");

    let check_edited = rpg()
        .arg("--content")
        .arg(&content_copy)
        .args(["--json", "moment", "check"])
        .arg(&moment_file)
        .output()
        .expect("check edited");
    assert!(check_edited.status.success(), "{}", String::from_utf8_lossy(&check_edited.stdout));
    let val: serde_json::Value = serde_json::from_slice(&check_edited.stdout).expect("json");
    assert_eq!(val["ok"], true);
    assert_eq!(val["beat"], "Q2-310");

    // Now remove Q2-310 completely and verify fallback to scene `q2_the_parcel`.
    let removed =
        edited.replacen("  { line = \"Q2-310\", who = \"mum\", says = \"You can have what he leaves.\" },\n", "", 1);
    assert_ne!(edited, removed);
    fs::write(&q2_path, &removed).expect("write removed q2");

    let check_removed = rpg()
        .arg("--content")
        .arg(&content_copy)
        .args(["--json", "moment", "check"])
        .arg(&moment_file)
        .output()
        .expect("check removed");
    assert!(check_removed.status.success(), "{}", String::from_utf8_lossy(&check_removed.stdout));
    let val: serde_json::Value = serde_json::from_slice(&check_removed.stdout).expect("json");
    assert_eq!(val["ok"], true);
    assert_eq!(val["way"], "scene");
    assert_eq!(val["scene"], "q2_the_parcel");

    let _ = fs::remove_dir_all(&dir);
}

fn copy_dir(src: &std::path::Path, dst: &std::path::Path) {
    fs::create_dir_all(dst).expect("mkdir");
    for entry in fs::read_dir(src).expect("read_dir") {
        let entry = entry.expect("entry");
        let path = entry.path();
        let target = dst.join(entry.file_name());
        if path.is_dir() {
            copy_dir(&path, &target);
        } else {
            fs::copy(&path, &target).expect("copy");
        }
    }
}
