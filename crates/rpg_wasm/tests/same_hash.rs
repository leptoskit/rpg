//! One recording, here and in WebAssembly.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::Command;

use rpg_core::autoplay::{Player, Style};
use rpg_core::{Action, Content, Event, Recording, Scenario, ticks};
use rpg_wasm::hash_after;
use wasmi::{CompilationMode, Config, Engine, Instance, Linker, Module, Store};

const TARGET: &str = "wasm32-unknown-unknown";

const FILES: [&str; 5] = [
    "cast.toml",
    "items.toml",
    "places/village.toml",
    "quests/q1_the_shy_leaf.toml",
    "quests/q2_the_goat_on_the_roof.toml",
];

fn read(path: &str) -> String {
    let folder = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content");

    std::fs::read_to_string(folder.join(path)).expect(path)
}

/// The clumsy player finishes the story from the palm on. When he has the stool
/// over, the engine says that it lies somewhere else. Everything after that
/// happens round it.
fn a_game_with_a_rest(content: &Content, scenario: &str) -> Recording {
    let mut game = Scenario::parse("scenario.json", scenario, content).unwrap_or_else(|problems| panic!("{problems}"));
    let player = Player { picks: std::collections::BTreeSet::new(), style: Style::Clumsy };
    let mut has_rested = false;

    for _ in 0..ticks(1800.0) {
        if Player::is_finished(&game.state) {
            break;
        }

        let stool = game.state.things.get("stool").filter(|stool| stool.over.is_some() && stool.falling.is_none());
        let action = match stool.and_then(|stool| stool.at).filter(|_| !has_rested) {
            Some(at) => {
                let (x, y) = (at.x + 0.1234567890123, at.y + 0.1987654321);
                has_rested = true;

                Some(format!("rest stool {x},{y} over 0.31,-0.72").parse::<Action>().expect("a rest"))
            }
            None => player.decide(&game.state, content),
        };
        let before = game.state.locate(content, "stool");
        let events = game.step(content, action.as_ref());

        if let Some(Action::Rest { .. }) = action {
            assert!(!events.iter().any(|event| matches!(event, Event::Refused { .. })), "{events:?}");
            assert_ne!(game.state.locate(content, "stool"), before, "the rules took the engine's word");
        }
    }

    assert!(has_rested && Player::is_finished(&game.state));

    game.recording()
}

/// Builds this crate as WebAssembly, and says where it is.
fn build() -> PathBuf {
    // By its name, so that whatever stands in for it on this machine is asked too.
    let output = Command::new("cargo")
        .args(["build", "--release", "--locked", "--package", "rpg_wasm", "--lib", "--target", TARGET])
        .args(["--message-format", "json"])
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .output()
        .expect("cargo runs");
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));

    let messages = String::from_utf8(output.stdout).expect("JSON");
    let files = messages.lines().filter_map(|line| serde_json::from_str::<serde_json::Value>(line).ok());
    let files = files.filter_map(|message| message.get("filenames")?.as_array().cloned()).flatten();
    let mut files = files.filter_map(|file| file.as_str().map(PathBuf::from));

    files.find(|file| file.extension().is_some_and(|end| end == "wasm")).expect("cargo made a module")
}

fn hash_in_wasm(module: &[u8], game: &[u8]) -> u64 {
    let mut config = Config::default();
    config.compilation_mode(CompilationMode::Lazy);
    let engine = Engine::new(&config);
    let module = Module::new(&engine, module).expect("a good module");
    let mut store = Store::new(&engine, ());
    // It asks the outside for nothing, or this fails.
    let instance: Instance = Linker::new(&engine).instantiate_and_start(&mut store, &module).expect("it starts");
    let alloc = instance.get_typed_func::<u32, u32>(&store, "rpg_alloc").expect("rpg_alloc");
    let memory = instance.get_memory(&store, "memory").expect("memory");
    let hash = instance.get_typed_func::<(), u64>(&store, "rpg_hash").expect("rpg_hash");

    let len = u32::try_from(game.len()).expect("game fits in wasm memory");
    let ptr = alloc.call(&mut store, len).expect("room for game");
    memory.write(&mut store, ptr as usize, game).expect("write game");

    hash.call(&mut store, ()).expect("it plays")
}

#[test]
fn a_recording_with_a_rest_ends_the_same_in_wasm() {
    let files: BTreeMap<String, String> = FILES.map(|path| (path.to_owned(), read(path))).into();
    let content = Content::load(&files).unwrap_or_else(|problems| panic!("{problems}"));
    let scenario = read("scenarios/quest2-palm.json");
    let recording = a_game_with_a_rest(&content, &scenario);
    let game = serde_json::to_vec(&(&files, &scenario, &recording)).expect("plain data");

    let here = hash_after(&game).expect("it plays here");
    let there = hash_in_wasm(&std::fs::read(build()).expect("the module"), &game);

    assert_eq!(format!("{there:016x}"), format!("{here:016x}"), "after {} ticks", recording.until_tick);
    println!("{} ticks end at {here:016x} on both", recording.until_tick);
}
