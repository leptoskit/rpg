//! `rpg moment make|show|check`: create, inspect, and resolve addressable moments.

use std::fs;
use std::path::{Path, PathBuf};

use clap::{Args, Subcommand, ValueEnum};
use rpg_core::TICKS_PER_SECOND;
use rpg_core::autoplay::Style;
use rpg_moment::{
    CameraPose, LEAD_IN_TICKS, LiveContext, MakeRequest, Moment, ResolveOptions, content_hash, from_live, is_short,
    make_at, parse_line_spec, resolve, words_hash,
};
use rpg_script::{Library, read_text};
use serde_json::json;

use crate::commands::Answer;
use crate::files;

/// Build commit embedded at compile time.
pub(crate) const BUILD: &str = env!("RPG_BUILD");

/// Subcommands under `rpg moment`.
#[derive(Subcommand)]
pub(crate) enum MomentCommand {
    /// Make a moment from a line (`--at Q2-310` or `Q2-310+84`) or a saved game (`--from`).
    Make(Box<MakeArgs>),
    /// Show the fields of a moment (file or `/m1/...` short string) against the current content.
    Show {
        /// Path to a moment JSON file, or a `/m1/...` short-form string.
        moment: String,
    },
    /// Resolve a moment against the current content and print how it opened and its state hash.
    Check {
        /// Path to a moment JSON file, or a `/m1/...` short-form string.
        moment: String,
        /// Replay from the start of `from_start.scenario` instead of the 3 s snapshot.
        #[arg(long)]
        from_start: bool,
        /// Optionally write the resolved state as a saved game JSON file.
        #[arg(long, value_name = "FILE")]
        out: Option<PathBuf>,
    },
}

/// Arguments to `rpg moment make`.
#[derive(Args)]
pub(crate) struct MakeArgs {
    /// Reach this line (optionally with `+ticks`, e.g. `Q2-310+84`).
    #[arg(long, value_name = "LINE[+TICKS]", conflicts_with = "from")]
    at: Option<String>,
    /// Make a moment from a saved game file or scenario name.
    #[arg(long, value_name = "FILE", conflicts_with = "at")]
    from: Option<String>,
    /// Choice options to pick along the way. Repeatable.
    #[arg(long, value_name = "OPTION")]
    pick: Vec<String>,
    /// Starting scenario name (auto-selected when omitted).
    #[arg(long, value_name = "SCENARIO")]
    scenario: Option<String>,
    /// Autoplay style when reaching `--at`.
    #[arg(long, value_enum)]
    style: Option<PlayStyle>,
    /// Camera in map metres: `eye_x,eye_y,eye_z,target_x,target_y,target_z,fov_degrees`.
    #[arg(long, value_name = "EX,EY,EZ,TX,TY,TZ,FOV", value_parser = parse_camera, allow_hyphen_values = true)]
    camera: Option<CameraPose>,
    /// Highlight rectangle on the picture: `left,top,width,height` (fractions 0..1).
    #[arg(long, value_name = "X,Y,W,H", value_parser = parse_region)]
    region: Option<[f64; 4]>,
    /// Named subject (e.g. `mum/mouth`, `silk_cotton/bark`).
    #[arg(long, value_name = "SUBJECT")]
    subject: Option<String>,
    /// Override the build commit recorded in the moment.
    #[arg(long, value_name = "SHA")]
    build: Option<String>,
    /// Write the moment JSON to this file.
    #[arg(long, value_name = "FILE")]
    out: Option<PathBuf>,
    /// Print the one-line short form instead of JSON.
    #[arg(long)]
    short: bool,
}

#[derive(Clone, Copy, ValueEnum)]
pub(crate) enum PlayStyle {
    Careful,
    Curious,
    Hasty,
}

impl From<PlayStyle> for Style {
    fn from(value: PlayStyle) -> Self {
        match value {
            PlayStyle::Careful => Self::Careful,
            PlayStyle::Curious => Self::Curious,
            PlayStyle::Hasty => Self::Hasty,
        }
    }
}

pub(crate) fn run(library: &Library, command: MomentCommand) -> Result<Answer, String> {
    match command {
        MomentCommand::Make(args) => make(library, *args),
        MomentCommand::Show { moment } => show(library, &moment),
        MomentCommand::Check { moment, from_start, out } => check(library, &moment, from_start, out.as_deref()),
    }
}

fn make(library: &Library, args: MakeArgs) -> Result<Answer, String> {
    let MakeArgs { at, from, pick: picks, scenario, style, camera, region, subject, build, out, short } = args;
    let style = style.map(Style::from);
    let build = build.unwrap_or_else(|| BUILD.to_owned());

    let (moment, hash, tick) = match (at, from) {
        (Some(spec), None) => {
            let (line, plus) = parse_line_spec(&spec)?;
            let req = MakeRequest {
                line,
                plus,
                picks,
                scenario,
                style,
                camera,
                region,
                subject,
                build,
                lead_ticks: LEAD_IN_TICKS,
            };
            let (moment, resolved) = make_at(&req, &library.files, &library.content, |name| library.read(name))?;
            (moment, resolved.hash, resolved.scenario.state.tick)
        }
        (None, Some(source)) => {
            let loaded = library.read(&source)?;
            let live = LiveContext {
                current: &loaded,
                before: None,
                start_scenario: scenario.as_deref(),
                last_said: None,
                camera,
                region,
                subject,
                build: &build,
            };
            let moment = from_live(&live, &library.files, &library.content)?;
            (moment, loaded.state.hash(), loaded.state.tick)
        }
        _ => return Err("say what to capture: --at <LINE>[+<TICKS>] or --from <FILE>".to_owned()),
    };

    if let Some(path) = &out {
        write_moment(path, &moment)?;
    }

    let short_str = moment.to_short();
    let json = json!({
        "moment": moment,
        "short": short_str,
        "tick": tick,
        "hash": hash,
        "out": out,
    });

    let text = if short {
        short_str
    } else if let Some(path) = &out {
        format!("Wrote {} (tick {tick}, hash {hash})\n{short_str}", path.display())
    } else {
        moment.to_json()
    };

    Ok(Answer { yes: true, json, text })
}

fn show(library: &Library, spec: &str) -> Result<Answer, String> {
    let moment = load_moment(spec)?;
    let current_content = content_hash(&library.files);
    let content_matches = moment.content == current_content;
    let short_str = moment.to_short();

    let current_line = moment.at.line.as_deref().and_then(|id| library.content.line(id));
    let current_words = current_line.map(|line| line.says.as_str());
    let words_changed = match (&moment.said, current_words) {
        (Some(said), Some(words)) => Some(said.words != words_hash(words)),
        _ => None,
    };

    let mut lines = vec![
        format!("Moment v{}  pack {}  build {}", moment.version, moment.pack, moment.build),
        format!(
            "Content: {} ({})",
            moment.content,
            if content_matches { "matches current" } else { "differs from current" }
        ),
        format!(
            "Anchor: quest={}  scene={}  line={}  +{} ticks",
            if moment.at.quest.is_empty() { "-" } else { &moment.at.quest },
            moment.at.scene.as_deref().unwrap_or("-"),
            moment.at.line.as_deref().unwrap_or("-"),
            moment.at.plus,
        ),
    ];

    if let Some(words) = current_words {
        let note = match words_changed {
            Some(true) => " (CHANGED since saved)",
            Some(false) => " (unchanged)",
            None => "",
        };
        lines.push(format!("Line: \"{words}\"{note}"));
    } else if let Some(line_id) = &moment.at.line {
        lines.push(format!("Line: {line_id} (REMOVED from current content)"));
    }

    if !moment.picks.is_empty() {
        lines.push(format!("Picks: {}", moment.picks.join(", ")));
    }
    lines.push(format!(
        "Has: snapshot={}  from_start={}  camera={}  region={}  subject={}",
        if moment.before.is_some() { "yes" } else { "no" },
        moment.from_start.as_ref().map_or("no", |fs| fs.scenario.as_str()),
        if moment.camera.is_some() { "yes" } else { "no" },
        if moment.region.is_some() { "yes" } else { "no" },
        moment.subject.as_deref().unwrap_or("-"),
    ));
    if let Some(cam) = &moment.camera {
        lines.push(format!(
            "Camera: eye=[{:.2}, {:.2}, {:.2}]  target=[{:.2}, {:.2}, {:.2}]  fov={:.1}°",
            cam.eye[0], cam.eye[1], cam.eye[2], cam.target[0], cam.target[1], cam.target[2], cam.fov_degrees
        ));
    }
    lines.push(format!("Short: {short_str}"));

    Ok(Answer {
        yes: true,
        json: json!({
            "moment": moment,
            "short": short_str,
            "current_content": current_content,
            "content_matches": content_matches,
            "current_words": current_words,
            "words_changed": words_changed,
        }),
        text: lines.join("\n"),
    })
}

fn check(library: &Library, spec: &str, from_start: bool, out: Option<&Path>) -> Result<Answer, String> {
    let moment = load_moment(spec)?;
    let options = ResolveOptions { prefer_from_start: from_start, lead_ticks: LEAD_IN_TICKS };

    match resolve(&moment, &library.files, &library.content, |name| library.read(name), options) {
        Ok(resolved) => {
            if let Some(path) = out {
                files::write(path, &resolved.scenario)?;
            }
            let tick = resolved.scenario.state.tick;
            #[expect(clippy::cast_precision_loss, reason = "tick counts are small")]
            let secs = tick as f64 / f64::from(TICKS_PER_SECOND);
            let active_scene = resolved.scenario.state.scene.as_ref().map(|p| p.scene.as_str());
            let active_beat = resolved.scenario.state.scene.as_ref().map(|p| p.at.as_str());

            let mut text =
                vec![format!("OK via {}  tick {tick} ({secs:.1} s)  hash {}", resolved.way.label(), resolved.hash)];
            if let (Some(scene), Some(beat)) = (active_scene, active_beat) {
                text.push(format!("Scene: {scene} ({beat})"));
            }
            for note in &resolved.notes {
                text.push(format!("Note: {note}"));
            }
            if let Some(path) = out {
                text.push(format!("Wrote {}", path.display()));
            }

            Ok(Answer {
                yes: true,
                json: json!({
                    "ok": true,
                    "way": resolved.way,
                    "tick": tick,
                    "seconds": secs,
                    "hash": resolved.hash,
                    "scene": active_scene,
                    "beat": active_beat,
                    "notes": resolved.notes,
                    "out": out,
                }),
                text: text.join("\n"),
            })
        }
        Err(problem) => Ok(Answer { yes: false, json: json!({ "ok": false, "problem": problem }), text: problem }),
    }
}

pub(crate) fn load_moment(spec: &str) -> Result<Moment, String> {
    if is_short(spec) {
        return Moment::from_short(spec);
    }
    let text = read_text(Path::new(spec))?;
    Moment::parse(&text).map_err(|error| format!("{spec}: {error}"))
}

pub(crate) fn write_moment(path: &Path, moment: &Moment) -> Result<(), String> {
    let wrong = |error: std::io::Error| format!("{}: {error}", path.display());
    let unfinished = path.with_extension("json.part");
    if let Some(folder) = path.parent()
        && !folder.as_os_str().is_empty()
    {
        fs::create_dir_all(folder).map_err(wrong)?;
    }
    fs::write(&unfinished, moment.to_json() + "\n").map_err(wrong)?;
    fs::rename(&unfinished, path).map_err(wrong)
}

fn parse_camera(text: &str) -> Result<CameraPose, String> {
    let nums: Result<Vec<f64>, _> = text.split(',').map(|p| p.trim().parse::<f64>()).collect();
    let nums = nums.map_err(|error| error.to_string())?;
    if nums.len() != 7 {
        return Err(format!("camera needs 7 numbers (eye x,y,z, target x,y,z, fov_degrees), got {}", nums.len()));
    }
    let pose =
        CameraPose { eye: [nums[0], nums[1], nums[2]], target: [nums[3], nums[4], nums[5]], fov_degrees: nums[6] };
    pose.validate()?;
    Ok(pose)
}

fn parse_region(text: &str) -> Result<[f64; 4], String> {
    let nums: Result<Vec<f64>, _> = text.split(',').map(|p| p.trim().parse::<f64>()).collect();
    let nums = nums.map_err(|error| error.to_string())?;
    if nums.len() != 4 {
        return Err(format!("region needs 4 numbers (left,top,width,height), got {}", nums.len()));
    }
    let rect = [nums[0], nums[1], nums[2], nums[3]];
    if !rect.iter().all(|v| v.is_finite() && (0.0..=1.0).contains(v)) || rect[2] <= 0.0 || rect[3] <= 0.0 {
        return Err("region values must be fractions in [0, 1] with positive width and height".to_owned());
    }
    Ok(rect)
}
