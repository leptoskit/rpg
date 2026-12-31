//! Writes saved games.

use std::fs;
use std::path::Path;

use rpg_core::Scenario;

/// Writes a saved game, making its folder if need be. It goes to a second file
/// first, so that stopping half-way never leaves half a game.
pub(crate) fn write(path: &Path, scenario: &Scenario) -> Result<(), String> {
    let wrong = |error: std::io::Error| format!("{}: {error}", path.display());
    let unfinished = path.with_extension("json.part");

    if let Some(folder) = path.parent() {
        fs::create_dir_all(folder).map_err(wrong)?;
    }

    fs::write(&unfinished, scenario.to_json() + "\n").map_err(wrong)?;
    fs::rename(&unfinished, path).map_err(wrong)
}
