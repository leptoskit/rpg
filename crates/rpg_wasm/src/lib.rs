//! The simulation as WebAssembly, for one test: a recording has to end the same
//! in a browser as it does here.
//!
//! The game itself links `rpg_core` straight into its own WebAssembly, and never
//! this.

use std::collections::BTreeMap;

use rpg_core::{Content, Recording, Scenario};

/// Plays a recording to the end. Returns the hash of how the game is then.
///
/// `game` is JSON, so that it is the same on both sides: the content files by
/// name, a scenario as its file has it, and the recording.
///
/// # Errors
///
/// When any of those can't be read, or the recording doesn't fit the scenario.
pub fn hash_after(game: &[u8]) -> Result<u64, String> {
    let (files, scenario, recording): (BTreeMap<String, String>, String, Recording) =
        serde_json::from_slice(game).map_err(|error| error.to_string())?;
    let content = Content::load(&files).map_err(|problems| problems.to_string())?;
    let mut game = Scenario::parse("scenario.json", &scenario, &content).map_err(|problems| problems.to_string())?;

    game.replay(&content, &recording)?;

    u64::from_str_radix(&game.state.hash(), 16).map_err(|error| error.to_string())
}

/// What the outside can call. It hands the game over one byte at a time, so that
/// nobody has to touch the memory.
#[cfg(target_arch = "wasm32")]
mod outside {
    use std::sync::Mutex;

    static GAME: Mutex<Vec<u8>> = Mutex::new(Vec::new());

    /// The next byte of the game.
    #[expect(unsafe_code, reason = "it has to keep its name. Nothing else here has it")]
    #[unsafe(no_mangle)]
    extern "C" fn rpg_push(byte: u32) {
        let byte = u8::try_from(byte).expect("a byte");

        GAME.lock().expect("there is one thread").push(byte);
    }

    /// Plays it. Stops the whole machine if it can't.
    #[expect(unsafe_code, reason = "it has to keep its name. Nothing else here has it")]
    #[unsafe(no_mangle)]
    extern "C" fn rpg_hash() -> u64 {
        super::hash_after(&GAME.lock().expect("there is one thread")).expect("a game that plays")
    }
}
