//! Captures the short git commit SHA at compile time for `rpg_moment::BUILD`.

use std::process::Command;

fn main() {
    println!("cargo:rerun-if-env-changed=RPG_BUILD");
    if let Ok(explicit) = std::env::var("RPG_BUILD")
        && !explicit.trim().is_empty()
    {
        println!("cargo:rustc-env=RPG_BUILD={}", explicit.trim());
        return;
    }

    if let Some(head) = git(&["rev-parse", "--git-path", "HEAD"]) {
        println!("cargo:rerun-if-changed={head}");
    }
    if let Some(sym) = git(&["rev-parse", "--symbolic-full-name", "HEAD"])
        && sym != "HEAD"
        && let Some(ref_path) = git(&["rev-parse", "--git-path", &sym])
    {
        println!("cargo:rerun-if-changed={ref_path}");
    }

    let sha = git(&["rev-parse", "--short=7", "HEAD"]).unwrap_or_else(|| "unknown".to_owned());
    println!("cargo:rustc-env=RPG_BUILD={sha}");
}

fn git(args: &[&str]) -> Option<String> {
    let output = Command::new("git").args(args).output().ok()?;
    if !output.status.success() {
        return None;
    }
    let text = String::from_utf8(output.stdout).ok()?;
    let trimmed = text.trim();
    (!trimmed.is_empty()).then(|| trimmed.to_owned())
}
