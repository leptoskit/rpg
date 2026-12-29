//! `rpg-game`: walk about in the village, and touch things.
//!
//! The rules are in `rpg_core`, the picture is the engine's, and what is here
//! ties one to the other.

mod camera;
mod files;
mod film;
mod gaze;
mod ground;
mod hands;
mod map;
mod people;
mod play;
mod rules;
mod time;
mod words;

use std::path::PathBuf;
use std::process::ExitCode;

use clap::{Args, Parser, Subcommand, ValueEnum};
use rpg_core::autoplay::{Player, Style};
use rpg_look::{Place, Size};

use files::Library;
use rules::{Rules, Who};

/// Walk about in the village, and touch things.
#[derive(Parser)]
#[command(name = "rpg-game", version)]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Open a window and play.
    Play {
        #[command(flatten)]
        start: Start,
        /// Let the automatic player play, and watch.
        #[arg(long, value_enum)]
        player: Option<Kind>,
        /// The window's size, in points.
        #[arg(long, default_value = "1280x720")]
        size: Size,
        /// Close it after this long. What the frames took is printed when it closes.
        #[arg(long)]
        seconds: Option<f32>,
        /// Open it with the panel showing.
        #[arg(long)]
        panel: bool,
    },
    /// Film the automatic player, without a window.
    Film {
        #[command(flatten)]
        start: Start,
        #[arg(long, value_enum, default_value = "curious")]
        player: Kind,
        /// The film's size, in pixels.
        #[arg(long, default_value = "1280x720")]
        size: Size,
        /// How long it is, unless the player finishes first.
        #[arg(long, default_value_t = 60.0)]
        seconds: f32,
        /// Film the panel too.
        #[arg(long)]
        panel: bool,
        /// Where to write the MP4. Its name must start with `engine_`.
        #[arg(long)]
        out: PathBuf,
    },
}

#[derive(Args)]
struct Start {
    /// A scenario's name, or the path of a saved game.
    #[arg(long, default_value = "quest2-parcel")]
    scenario: String,
    /// The scene to draw: its name, or the folder its look.json is in.
    #[arg(long, default_value = "landing-real/terms-03/shared")]
    scene: String,
    /// Where scenes and people are. By default, the nearest `out/art` here or above.
    #[arg(long, value_name = "FOLDER")]
    art: Option<PathBuf>,
    /// The content folder. By default, the nearest one here or above.
    #[arg(long, value_name = "FOLDER")]
    content: Option<PathBuf>,
}

/// How the automatic player goes about it.
#[derive(Clone, Copy, ValueEnum)]
enum Kind {
    /// Does as he is told.
    Careful,
    /// Touches everything on the way.
    Curious,
    /// Runs, and listens to nobody.
    Hasty,
}

impl Kind {
    fn player(self) -> Player {
        let style = match self {
            Self::Careful => Style::Careful,
            Self::Curious => Style::Curious,
            Self::Hasty => Style::Hasty,
        };
        Player { picks: std::collections::BTreeSet::new(), style }
    }
}

fn main() -> ExitCode {
    match run(Cli::parse().command) {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("rpg-game: {error}");
            ExitCode::FAILURE
        }
    }
}

fn run(command: Command) -> Result<(), String> {
    match command {
        Command::Play { start, player, size, seconds, panel } => {
            let who = player.map_or(Who::Hands, |kind| Who::Player(kind.player()));
            play::open(start.app(who, panel)?, size, seconds)
        }
        Command::Film { start, player, size, seconds, panel, out } => {
            rpg_look::must_be_named(&out, "engine_")?;
            let library = Library::open(start.content.clone())?;
            let scenario = library.scenario(&start.scenario)?;
            let app = start.app(Who::Player(player.player()), panel)?;
            film::film(app, (&library.content, scenario, &player.player()), size, seconds, &out)
        }
    }
}

impl Start {
    fn app(&self, who: Who, panel: bool) -> Result<leptoskit_game::GameApp, String> {
        let library = Library::open(self.content.clone())?;
        let scenario = library.scenario(&self.scenario)?;
        let art = self.art.clone().map_or_else(rpg_look::nearest_art, Ok)?;
        let place = Place::read(&self.scene, Some(&art))?;
        play::app(Rules::new(library.content, scenario, who), &place, &art, panel)
    }
}
