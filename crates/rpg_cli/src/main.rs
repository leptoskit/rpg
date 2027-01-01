//! `rpg`: set up, step, inspect and replay any moment of the game.
//!
//! There is no server. A game is a file, every command reads one and says what
//! it found, and the ones that move time on write it back.

mod commands;
mod files;
mod map;
mod mark;
mod models;
mod moment;
mod picture;
mod script;
mod words;

use std::io::Write;
use std::path::PathBuf;
use std::process::ExitCode;

use clap::{Args, Parser, Subcommand};
use rpg_core::{Action, Condition};

use crate::script::ScriptCommand;

const AFTER_HELP: &str = "\
Exit codes: 0 yes or done, 1 no (an assertion failed, an action was refused, a
condition was never met, or content is broken), 2 the command could not be run.

A session:
  rpg start quest1-start out/play.json
  rpg step out/play.json --until 'at q1_first_pit'
  rpg act out/play.json look at pit_big
  rpg act out/play.json use --until 'quest q1 fetch'
  rpg act out/play.json walk to shed_corner --until 'still hero 0'";

/// Set up, step, inspect and replay any moment of the game.
#[derive(Parser)]
#[command(name = "rpg", version, after_help = AFTER_HELP)]
struct Cli {
    /// Print JSON, on one line.
    #[arg(long, global = true)]
    json: bool,

    /// The content folder. By default, the nearest one here or above.
    #[arg(long, global = true, value_name = "FOLDER")]
    content: Option<PathBuf>,

    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// List the scenarios that come with the game.
    List,
    /// Check the content, and every scenario or the ones you name. With no
    /// names, also play the story, look for a stretch with nothing to do, and
    /// compare the lines with the prologue and with the ones that are locked.
    Check {
        /// Scenario names, or files.
        scenarios: Vec<String>,
    },
    /// Start a scenario, or a copy of a saved game, in a new file.
    Start {
        /// A scenario's name, or a file.
        scenario: String,
        /// The file to play in.
        file: PathBuf,
        /// Change what happens by chance.
        #[arg(long)]
        seed: Option<u64>,
    },
    /// Let time pass.
    Step {
        /// The game.
        file: PathBuf,
        #[command(flatten)]
        span: Span,
        #[command(flatten)]
        out: Out,
    },
    /// Do something, then let time pass. One tick, unless you say more.
    #[command(after_help = format!("Actions: {}\n\n<where> is north, southwest and so on, dir:0.6,0.8, a point such as 152,158,\nor the id of a place, person or thing.", Action::HELP))]
    Act {
        /// The game.
        file: PathBuf,
        /// Such as `walk to spring`, `look at pit_big`, `use` or `stop`.
        #[arg(required = true)]
        action: Vec<String>,
        #[command(flatten)]
        span: Span,
        #[command(flatten)]
        out: Out,
    },
    /// Show this moment, or one person: what they are doing, and why.
    Inspect {
        /// The game, or a scenario's name.
        file: String,
        /// Somebody in it.
        who: Option<String>,
    },
    /// Show what has happened since the game was started.
    Events {
        /// The game.
        file: PathBuf,
        /// Leave out everything before this many seconds.
        #[arg(long, value_name = "SECONDS", default_value_t = 0.0)]
        since: f64,
    },
    /// Draw a map made of letters.
    Map {
        /// The game, or a scenario's name.
        file: String,
        /// Draw only the ground around this person, place or thing.
        #[arg(long, value_name = "ID")]
        around: Option<String>,
        /// How many metres across.
        #[arg(long, default_value_t = 36.0, requires = "around")]
        metres: f64,
    },
    /// Print everything the player did, for `replay`.
    Record {
        /// The game.
        file: PathBuf,
    },
    /// Do everything in a recording again.
    Replay {
        /// The scenario it was recorded from.
        scenario: String,
        /// The recording.
        recording: PathBuf,
        /// Keep the result as a saved game.
        #[arg(long, value_name = "FILE")]
        out: Option<PathBuf>,
    },
    /// Exit with 0 if every condition is true, and 1 if not.
    #[command(after_help = format!("Conditions:\n{}", Condition::HELP))]
    Assert {
        /// The game, or a scenario's name.
        file: String,
        /// Such as 'quest q1 done' or 'not open shy_leaf'.
        #[arg(required = true)]
        conditions: Vec<Condition>,
    },
    /// Print the hash of the state. The same state has the same hash anywhere.
    Hash {
        /// The game, or a scenario's name.
        file: String,
    },
    /// List everything that can be done, and what the hands do, for animators.
    Verbs,
    /// Let the automatic player finish the story so far.
    Autoplay {
        /// The scenario or saved game to finish.
        #[arg(default_value = "quest1-start")]
        scenario: String,
        /// An option to pick when it is offered. Say it again for other
        /// choices. Without one, it picks the first.
        #[arg(long, value_name = "OPTION")]
        pick: Vec<String>,
        /// Run everywhere, let go of the button too soon, and notice nothing.
        #[arg(long)]
        hasty: bool,
        /// Touch everything on the way, once.
        #[arg(long, conflicts_with = "hasty")]
        curious: bool,
        /// Run everywhere, and into everything that gives.
        #[arg(long, conflicts_with_all = ["hasty", "curious"])]
        clumsy: bool,
        /// Pick every option there is, in every style. Name any line that nobody
        /// ever says, and anything that nobody ever does.
        #[arg(long, conflicts_with_all = ["pick", "hasty", "curious", "clumsy", "out"])]
        all: bool,
        /// Keep the result as a saved game.
        #[arg(long, value_name = "FILE")]
        out: Option<PathBuf>,
        /// Where it can't finish, leave a mark in `out/marks`.
        #[arg(long)]
        mark: bool,
    },
    /// Read the quests as a script, and change a line of one.
    Script {
        #[command(subcommand)]
        command: ScriptCommand,
    },
    /// Measure how fast the simulation runs on this machine.
    Bench,
    /// Make, inspect, or resolve an addressable moment of the game.
    Moment {
        #[command(subcommand)]
        command: moment::MomentCommand,
    },
    /// Say what is wrong at a moment, make it a public issue, and prove a fix.
    Mark {
        #[command(subcommand)]
        command: mark::MarkCommand,
    },
}

/// How long to let pass.
#[derive(Args)]
#[group(multiple = false)]
struct Span {
    /// This many ticks. There are 60 in a second.
    #[arg(long)]
    ticks: Option<u32>,
    /// This many seconds.
    #[arg(long)]
    seconds: Option<f64>,
    /// Until this is true. Say it again to wait for several things at once.
    #[arg(long, value_name = "CONDITION")]
    until: Vec<Condition>,
}

#[derive(Args)]
struct Out {
    /// Write here and leave the game's own file alone.
    #[arg(long, value_name = "FILE")]
    out: Option<PathBuf>,
    /// Give up on --until after this many seconds.
    #[arg(long, value_name = "SECONDS", default_value_t = 120.0)]
    limit: f64,
}

fn main() -> ExitCode {
    let cli = Cli::parse();

    match commands::run(cli.command, cli.content) {
        Ok(answer) => {
            say(&if cli.json { answer.json.to_string() } else { answer.text });

            if answer.yes { ExitCode::SUCCESS } else { ExitCode::from(1) }
        }
        Err(problem) => {
            if cli.json {
                say(&serde_json::json!({ "error": problem }).to_string());
            } else {
                eprintln!("{problem}");
            }

            ExitCode::from(2)
        }
    }
}

/// Prints an answer. `println!` would panic when the reader has seen enough and
/// gone, as in `rpg events play.json | head`, and that is not a mistake.
fn say(text: &str) {
    let _ = writeln!(std::io::stdout(), "{text}");
}
