//! `rpg-game`: walk about in the village, and touch things.
//!
//! The rules are in `rpg_core`, the picture is the engine's, and what is here
//! ties one to the other.

mod boy;
mod camera;
mod carving;
mod crabs;
mod files;
mod film;
mod furniture;
mod gaze;
mod goat;
mod ground;
mod handover;
mod hands;
mod hens;
mod home;
mod lod;
mod map;
mod moment;
mod people;
mod place;
mod play;
mod probes;
mod quest;
mod rules;
mod seam;
mod shore;
mod things;
mod time;
mod uyai;
mod words;

use std::path::PathBuf;
use std::process::ExitCode;
use std::time::Instant;

use clap::{Args, Parser, Subcommand, ValueEnum};
use leptoskit_game::glam::Vec3;
use leptoskit_game::leptoskit_3d::AntiAliasing;
use rpg_core::autoplay::{Player, Style};
use rpg_look::{Place, Size};

use files::Library;
use play::{Finish, Game};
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
        /// Play a recording instead: what `rpg record` prints.
        #[arg(long, value_name = "FILE", conflicts_with = "player")]
        replay: Option<PathBuf>,
        /// Open paused at a saved moment JSON file or `/m1/...` short string.
        #[arg(long, value_name = "FILE_OR_SHORT", conflicts_with_all = ["player", "replay", "at"])]
        moment: Option<String>,
        /// Open paused at a line (optionally with `+ticks`, e.g. `Q2-310` or `Q2-310+84`).
        #[arg(long, value_name = "LINE[+TICKS]", conflicts_with_all = ["player", "replay", "moment"])]
        at: Option<String>,
        /// Choice options to pick when reaching `--at`. Repeatable.
        #[arg(long, value_name = "OPTION")]
        pick: Vec<String>,
        /// Replay from the start of the scenario instead of the 3-second snapshot.
        #[arg(long)]
        from_start: bool,
        /// How far the mouse turns the camera. 2 is twice as far. The keys - and = change it too.
        #[arg(long, default_value_t = 1.0)]
        turns: f32,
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
    /// Render one still PNG of an addressable moment without opening a window.
    Shot {
        #[command(flatten)]
        start: Start,
        /// Saved moment JSON file or `/m1/...` short string.
        #[arg(long, value_name = "FILE_OR_SHORT", conflicts_with = "at")]
        moment: Option<String>,
        /// Reach this line (optionally with `+ticks`, e.g. `Q2-310` or `Q2-310+84`).
        #[arg(long, value_name = "LINE[+TICKS]", conflicts_with = "moment")]
        at: Option<String>,
        /// Choice options to pick when reaching `--at`. Repeatable.
        #[arg(long, value_name = "OPTION")]
        pick: Vec<String>,
        /// Replay from the start of the scenario instead of the 3-second snapshot.
        #[arg(long)]
        from_start: bool,
        /// The picture's size, in pixels.
        #[arg(long, default_value = "1920x1080")]
        size: Size,
        /// Show the diagnostic panel in the picture.
        #[arg(long)]
        panel: bool,
        /// Where to write the PNG. Its name must start with `engine_`.
        #[arg(long)]
        out: PathBuf,
    },
    /// Film the automatic player or a recording, without a window.
    Film {
        #[command(flatten)]
        start: Start,
        #[arg(long, value_enum, default_value = "curious")]
        player: Kind,
        /// Film a recording instead: what `rpg record` prints.
        #[arg(long, value_name = "FILE", conflicts_with = "player")]
        replay: Option<PathBuf>,
        /// The film's size, in pixels.
        #[arg(long, default_value = "1280x720")]
        size: Size,
        /// How long it is, unless the player finishes first.
        #[arg(long, default_value_t = 60.0)]
        seconds: f32,
        /// How far in it starts, in seconds. What comes before is played and not drawn.
        #[arg(long, default_value_t = 0.0)]
        from: f32,
        /// Film him from beside him instead, whatever is in the way: how far to his right, up from his feet and ahead of
        /// him, in metres. `1.8,0.4,0` is his right side, from the height of his knees.
        #[arg(long, value_name = "RIGHT,UP,AHEAD", value_parser = beside, allow_hyphen_values = true)]
        beside: Option<Vec3>,
        /// Film the panel too.
        #[arg(long)]
        panel: bool,
        /// Where to write the MP4. Its name must start with `engine_`.
        #[arg(long)]
        out: PathBuf,
    },
}

const LANDING: &str = "landing-real/terms-14/shared";

#[derive(Args)]
struct Start {
    /// A scenario's name, or the path of a saved game.
    #[arg(long, default_value = "quest2-parcel")]
    scenario: String,
    /// The scene to draw: its name, or the folder its look.json is in.
    #[arg(long, default_value = LANDING)]
    scene: String,
    /// Where scenes and people are. By default, the nearest `out/art` here or above.
    #[arg(long, value_name = "FOLDER")]
    art: Option<PathBuf>,
    /// The content folder. By default, the nearest one here or above.
    #[arg(long, value_name = "FOLDER")]
    content: Option<PathBuf>,
    /// How edges are smoothed.
    #[arg(long, value_enum, default_value = "over-time")]
    edges: Edges,
    /// Leave out the shade where things are close together, to see what it does. `--edges samples` has none either.
    #[arg(long)]
    no_contact_shadows: bool,
    /// How far one sees through the haze, in metres. By default, as far as the scene says.
    #[arg(long, value_name = "METRES")]
    visibility: Option<f32>,
    /// Load a SHA-256-verified v2 light-probe file (`.probes`) and enable adaptive + local exposure
    /// (`Adaptation::natural` + the place's `look.json` curve or `LocalExposure::natural`). Off by
    /// default; pass `--probes` alone (or `RPG_PROBES=1`) for `out/engine/probes/landing-terms-12-home-03/places.probes`.
    #[arg(long, value_name = "FILE", num_args = 0..=1, default_missing_value = "default")]
    probes: Option<PathBuf>,
}

/// How edges are smoothed, and nets, hair and leaves.
#[derive(Clone, Copy, ValueEnum)]
enum Edges {
    /// Over several frames. They don't flicker.
    OverTime,
    /// Within one frame.
    Samples,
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

/// Three numbers with commas between them.
fn beside(text: &str) -> Result<Vec3, String> {
    let numbers: Result<Vec<f32>, _> = text.split(',').map(|part| part.trim().parse()).collect();

    match numbers.map_err(|error| error.to_string())?[..] {
        [right, up, ahead] => Ok(Vec3::new(right, up, ahead)),
        _ => Err("it takes three numbers".to_owned()),
    }
}

/// On macOS, `libmalloc` reads `MallocSpaceEfficient` before `main` runs, so a binary started
/// from a terminal must re-exec itself once with the variable set to trim allocator caches.
#[cfg(target_os = "macos")]
fn use_space_efficient_malloc() {
    use std::os::unix::process::CommandExt;

    if std::env::var_os("MallocSpaceEfficient").is_some() {
        return;
    }

    let Ok(exe) = std::env::current_exe() else {
        return;
    };
    let mut args = std::env::args_os();
    let mut command = std::process::Command::new(exe);

    if let Some(first) = args.next() {
        command.arg0(first);
    }

    let _ = command.args(args).env("MallocSpaceEfficient", "1").exec();
}

fn main() -> ExitCode {
    #[cfg(target_os = "macos")]
    use_space_efficient_malloc();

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
        Command::Play { start, player, replay, moment: moment_spec, at, pick, from_start, turns, size, seconds, panel } => {
            if moment_spec.is_some() || at.is_some() {
                let library = Library::open(start.content.clone())?;
                let plan = moment::prepare(&library, moment_spec.as_deref(), at.as_deref(), pick, from_start)?;
                let mut app = start.app_for_moment(library, &plan, panel)?;
                moment::advance_lead_in(&mut app, &plan)?;
                return play::open(app, size, seconds, turns);
            }
            let who = player.map_or(Who::Hands, |kind| Who::Player(kind.player()));
            let who = replay.map_or(Ok(who), |file| files::recording(&file).map(Who::Recording))?;
            play::open(start.app(who, panel)?, size, seconds, turns)
        }
        Command::Shot { start, moment: moment_spec, at, pick, from_start, size, panel, out } => {
            let began = Instant::now();
            rpg_look::must_be_named(&out, "engine_")?;
            let library = Library::open(start.content.clone())?;
            let plan = moment::prepare(&library, moment_spec.as_deref(), at.as_deref(), pick, from_start)?;
            let app = start.app_for_moment(library, &plan, panel)?;
            moment::shot(app, &plan, size, &out, began)
        }
        Command::Film { start, player, replay, size, seconds, from, beside, panel, out } => {
            rpg_look::must_be_named(&out, "engine_")?;
            let library = Library::open(start.content.clone())?;
            let scenario = library.scenario(&start.scenario)?;
            let player = Who::Player(player.player());
            let who = replay.map_or(Ok(player), |file| files::recording(&file).map(Who::Recording))?;
            let mut app = start.app(who, panel)?;

            if let (Some(beside), Some(game)) = (beside, app.world_mut().get_mut::<Game>()) {
                game.beside = Some(beside);
            }

            film::film(app, (&library.content, scenario), size, (from, seconds), &out)
        }
    }
}

impl Start {
    fn app(&self, who: Who, panel: bool) -> Result<leptoskit_game::GameApp, String> {
        let library = Library::open(self.content.clone())?;
        let scenario = library.scenario(&self.scenario)?;
        self.build_app(library, scenario, who, panel, Some(self.scenario.clone()), None)
    }

    fn app_for_moment(
        &self,
        library: Library,
        plan: &moment::MomentPlan,
        panel: bool,
    ) -> Result<leptoskit_game::GameApp, String> {
        let start_name = plan.moment.from_start.as_ref().map(|fs| fs.scenario.clone());
        self.build_app(
            library,
            plan.resolved.lead_in_start.clone(),
            Who::Recording(plan.resolved.lead_in_recording.clone()),
            panel,
            start_name,
            Some(&plan.resolved.scenario.state),
        )
    }

    fn build_app(
        &self,
        library: Library,
        scenario: rpg_core::Scenario,
        who: Who,
        panel: bool,
        start_name: Option<String>,
        drawn_check: Option<&rpg_core::State>,
    ) -> Result<leptoskit_game::GameApp, String> {
        let art = self.art.clone().map_or_else(rpg_look::nearest_art, Ok)?;
        let place = Place::read(&self.scene, Some(&art))?;
        let Library { folder, files, content } = library;
        let edges = match self.edges {
            Edges::OverTime => AntiAliasing::OverTime,
            Edges::Samples => AntiAliasing::Samples,
        };
        let has_contact_shadows = !self.no_contact_shadows;
        let finish = Finish { edges, visibility: self.visibility, has_contact_shadows };
        let mut app = if drawn_check.is_some() {
            play::app_checked(Rules::new(content, scenario, who), &place, &art, panel, finish, drawn_check)?
        } else {
            play::app(Rules::new(content, scenario, who), &place, &art, panel, finish)?
        };
        if let Some(game) = app.world_mut().get_mut::<Game>() {
            game.set_content_meta(folder, files, start_name);
        }
        let probes = self.probes.clone().or_else(|| {
            std::env::var_os("RPG_PROBES").filter(|value| !value.is_empty() && value != "0").map(PathBuf::from)
        });
        if let Some(spec) = probes {
            probes::attach(&mut app, &place, &spec, &art)?;
        }
        Ok(app)
    }
}
