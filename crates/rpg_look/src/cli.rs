//! `rpg-look`: draws a scene with the game's own renderer, and puts it beside
//! the picture it has to match.

use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::str::FromStr;

use clap::{Args, Parser, Subcommand};

use crate::look::{Lift, Look};
use crate::{open, shot, time};

/// Draw a scene with the game's own renderer, beside the picture it has to match.
#[derive(Parser)]
#[command(name = "rpg-look", version)]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Draw one frame. The same scene gives the same bytes every time.
    Shot {
        #[command(flatten)]
        scene: Scene,
        /// A camera in look.json.
        #[arg(long, default_value = "wide")]
        camera: String,
        #[arg(long, default_value = "1920x1080")]
        size: Size,
        /// Where to write the PNG. Its name must start with `engine_`.
        #[arg(long)]
        out: PathBuf,
        /// Leave the label off, to compare pixels.
        #[arg(long)]
        plain: bool,
    },
    /// Put target, Cycles and engine side by side, for each camera.
    Sheet {
        #[command(flatten)]
        scene: Scene,
        /// Only this camera.
        #[arg(long)]
        camera: Option<String>,
        /// Goes in the file names: `02` writes `engine_02_wide_sheet.png`.
        #[arg(long)]
        round: Option<String>,
        /// The size the engine draws at. The sheet shows it smaller.
        #[arg(long, default_value = "1920x1080")]
        size: Size,
        /// An older engine picture, from the `wide` camera unless you name another.
        #[arg(long, value_name = "[CAMERA=]PNG")]
        before: Vec<shot::Before>,
        /// Where to write. By default, the scene's own folder.
        #[arg(long)]
        out: Option<PathBuf>,
    },
    /// Time the frame and its passes on the GPU.
    Time {
        #[command(flatten)]
        scene: Scene,
        /// A camera in look.json.
        #[arg(long, default_value = "wide")]
        camera: String,
        /// A size to time, and you can give several. 1707x960 and 1280x720 are always timed too.
        #[arg(long, default_value = "2560x1440")]
        size: Vec<Size>,
        /// Also time it with this turned off, in turns, to see what it costs.
        #[arg(long, value_enum)]
        without: Option<time::Part>,
        /// How long to measure for, in all.
        #[arg(long, default_value_t = 36)]
        seconds: u64,
    },
    /// Fly around the scene in a window.
    Open {
        #[command(flatten)]
        scene: Scene,
        /// The camera in look.json to start at.
        #[arg(long, default_value = "wide")]
        camera: String,
        /// The window's size, in points.
        #[arg(long, default_value = "1280x720")]
        size: Size,
    },
}

#[derive(Args)]
struct Scene {
    /// A scene's name, or the folder its look.json is in.
    scene: String,
    /// Where scenes are. By default, the nearest `out/art` here or above.
    #[arg(long, value_name = "FOLDER")]
    art: Option<PathBuf>,
    /// Turn local exposure on or off, whatever look.json says. On keeps a curve that look.json gives.
    #[arg(long, value_enum, value_name = "ON|OFF")]
    local_exposure: Option<Toggle>,
    /// Shade surfaces near one another. Requires HDR and smoothing over time.
    #[arg(long, value_enum, default_value = "on", value_name = "ON|OFF")]
    contact_shadows: Toggle,
}

#[derive(Clone, Copy, PartialEq, Eq, clap::ValueEnum)]
enum Toggle {
    On,
    Off,
}

impl Scene {
    /// `landing` is `landing-real/look.json` in the art folder, and a path with a `/` starts there.
    fn read(&self) -> Result<Look, String> {
        let mut look = read(&self.scene, self.art.as_deref())?;

        match (self.local_exposure, &look.file.local_exposure) {
            (None, _) | (Some(Toggle::On), Some(Lift::Own(_))) => {}
            (Some(local), _) => look.file.local_exposure = Some(Lift::Usual(local == Toggle::On)),
        }
        look.contact_shadows = self.contact_shadows == Toggle::On;

        Ok(look)
    }
}

pub(crate) fn read(scene: &str, art: Option<&Path>) -> Result<Look, String> {
    let given = Path::new(scene);

    if given.join("look.json").is_file() {
        return Look::read(given);
    }

    let art = match art {
        Some(folder) => folder.to_owned(),
        None => nearest_art()?,
    };
    Look::read(&art.join(if scene.contains('/') { scene.to_owned() } else { format!("{scene}-real") }))
}

/// The nearest `out/art` here or above.
///
/// # Errors
///
/// There is none.
pub fn nearest_art() -> Result<PathBuf, String> {
    let here = std::env::current_dir().map_err(|error| error.to_string())?;
    here.ancestors()
        .map(|folder| folder.join("out/art"))
        .find(|folder| folder.is_dir())
        .ok_or_else(|| "no `out/art` here or above; say where the scenes are with --art".to_owned())
}

/// A picture's size in pixels.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Size {
    /// Across.
    pub width: u32,
    /// Down.
    pub height: u32,
}

impl std::fmt::Display for Size {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "{}×{}", self.width, self.height)
    }
}

impl FromStr for Size {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, String> {
        text.split_once('x')
            .and_then(|(width, height)| Some(Self { width: width.parse().ok()?, height: height.parse().ok()? }))
            .filter(|size| size.width > 0 && size.height > 0)
            .ok_or_else(|| "write it as 1920x1080".to_owned())
    }
}

/// Runs `rpg-look` with the arguments this program was given.
#[must_use]
pub fn main() -> ExitCode {
    match run(Cli::parse().command) {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("rpg-look: {error}");
            ExitCode::FAILURE
        }
    }
}

fn run(command: Command) -> Result<(), String> {
    match command {
        Command::Shot { scene, camera, size, out, plain } => shot::shot(&scene.read()?, &camera, size, &out, plain),
        Command::Sheet { scene, camera, round, size, before, out } => {
            let look = scene.read()?;
            let out = out.unwrap_or_else(|| look.folder.clone());
            shot::sheet(&look, camera.as_deref(), round.as_deref(), size, &before, &out)
        }
        Command::Time { scene, camera, size, without, seconds } => {
            time::time(&scene.read()?, &camera, &size, without, seconds)
        }
        Command::Open { scene, camera, size } => open::open(scene.read()?, &camera, size),
    }
}
