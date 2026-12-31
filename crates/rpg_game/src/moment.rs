//! Addressable moments in `rpg-game`: rolling 1-second snapshots, jumping to a
//! moment behind the loading cover, saving live moments (`M`), and headless
//! single-frame shots (`rpg-game shot`).

use std::collections::{BTreeMap, VecDeque};
use std::path::{Path, PathBuf};
use std::time::Instant;

use image::RgbaImage;
use leptoskit_game::leptoskit_3d::AntiAliasing;
use leptoskit_game::{CameraCut, GameApp, GameRenderer3d, Render3dSettings, propagate_transforms};
use rpg_core::{Content, Event, HERO, History, Scenario, State, TICKS_PER_SECOND};
use rpg_look::Size;
use rpg_moment::{
    LEAD_IN_TICKS, LiveContext, MakeRequest, Moment, ResolveOptions, Resolved, from_live, make_at, parse_line_spec,
    resolve,
};

use crate::files::{self, Library};
use crate::film::Pens;
use crate::ground::Ground;
use crate::map::Map;
use crate::play::{Cover, Game};
use crate::rules::Who;
use crate::words::words;

/// Build commit embedded at compile time.
pub(crate) const BUILD: &str = env!("RPG_BUILD");

/// How many 1-second snapshots are retained in memory (one full minute, ~130 KB).
const SNAPSHOT_CAPACITY: usize = 60;

/// How many frames TAA (`AntiAliasing::OverTime`) settles on a frozen moment before saving a PNG.
const TAA_SETTLE_FRAMES: usize = 24;

/// Rolling 1-second snapshot ring kept during play so pressing `M` always has
/// a `before` snapshot ~3 seconds earlier.
#[derive(Clone, Debug, Default)]
pub(crate) struct Snapshots {
    ring: VecDeque<Scenario>,
    pub(crate) last_said: Option<(String, u64)>,
    pub(crate) start_scenario: Option<String>,
}

impl Snapshots {
    /// Initializes the snapshot ring from a starting scenario.
    pub(crate) fn new(initial: &Scenario, start_scenario: Option<String>) -> Self {
        let mut ring = VecDeque::with_capacity(SNAPSHOT_CAPACITY + 1);
        ring.push_back(without_history(initial));

        let last_said = initial
            .history
            .events
            .iter()
            .rev()
            .find_map(|happened| match &happened.event {
                Event::Said { line, .. } => Some((line.clone(), happened.tick)),
                _ => None,
            })
            .or_else(|| initial.state.scene.as_ref().map(|p| (p.at.clone(), initial.state.tick)));

        Self { ring, last_said, start_scenario }
    }

    /// Updates `last_said` and captures a 1-second snapshot (`history` cleared) on every whole second.
    pub(crate) fn record(&mut self, scenario: &Scenario, events: &[Event]) {
        for event in events {
            if let Event::Said { line, .. } = event {
                self.last_said = Some((line.clone(), scenario.state.tick));
            }
        }

        let tick = scenario.state.tick;
        let interval = u64::from(TICKS_PER_SECOND);
        if tick.is_multiple_of(interval) && self.ring.back().is_none_or(|snap| snap.state.tick != tick) {
            if self.ring.len() >= SNAPSHOT_CAPACITY {
                self.ring.pop_front();
            }
            self.ring.push_back(without_history(scenario));
        }
    }

    /// Returns the snapshot closest to 3 seconds (`LEAD_IN_TICKS`) before `current_tick`.
    pub(crate) fn before(&self, current_tick: u64) -> Option<&Scenario> {
        let target = current_tick.saturating_sub(LEAD_IN_TICKS);
        self.ring.iter().rev().find(|snap| snap.state.tick <= target).or_else(|| self.ring.front())
    }
}

fn without_history(scenario: &Scenario) -> Scenario {
    Scenario {
        version: scenario.version,
        title: scenario.title.clone(),
        about: scenario.about.clone(),
        state: scenario.state.clone(),
        history: History::default(),
    }
}

/// A resolved moment ready to advance and display in `rpg-game`.
pub(crate) struct MomentPlan {
    pub(crate) moment: Moment,
    pub(crate) resolved: Resolved,
}

/// Resolves `--moment <FILE_OR_SHORT>` or `--at <LINE[+TICKS]>` into a [`MomentPlan`].
pub(crate) fn prepare(
    library: &Library,
    moment_spec: Option<&str>,
    at_spec: Option<&str>,
    picks: Vec<String>,
    from_start: bool,
) -> Result<MomentPlan, String> {
    let options = ResolveOptions { prefer_from_start: from_start, lead_ticks: LEAD_IN_TICKS };

    match (moment_spec, at_spec) {
        (Some(spec), None) => {
            let moment = files::load_moment(spec)?;
            let resolved = resolve(&moment, &library.files, &library.content, |name| library.scenario(name), options)?;
            Ok(MomentPlan { moment, resolved })
        }
        (None, Some(spec)) => {
            let (line, plus) = parse_line_spec(spec)?;
            let req = MakeRequest {
                line,
                plus,
                picks,
                scenario: None,
                style: None,
                camera: None,
                region: None,
                subject: None,
                build: BUILD.to_owned(),
                lead_ticks: LEAD_IN_TICKS,
            };
            let (moment, made) = make_at(&req, &library.files, &library.content, |name| library.scenario(name))?;
            let resolved = if from_start {
                resolve(&moment, &library.files, &library.content, |name| library.scenario(name), options)?
            } else {
                made
            };
            Ok(MomentPlan { moment, resolved })
        }
        _ => Err("give either --moment <FILE_OR_SHORT> or --at <LINE>[+<TICKS>]".to_owned()),
    }
}

/// Verifies that the hero stands on drawn ground (Landing or Home) before
/// opening a window or writing a PNG.
pub(crate) fn check_drawn(state: &State, content: &Content, map: &Map, ground: &Ground) -> Result<(), String> {
    let Some(hero) = state.cast.get(HERO) else {
        return Err("cannot draw this moment: there is no hero in the state".to_owned());
    };
    let on_ground = state.place == "village" && ground.floor(map.point(hero.at)).is_some();
    if on_ground {
        return Ok(());
    }

    let place = content.place(state);
    let nearest = place
        .spots
        .iter()
        .min_by(|(_, a), (_, b)| hero.at.distance(a.at).total_cmp(&hero.at.distance(b.at)))
        .map(|(id, spot)| format!("near {id} ({}, {:.1} m away)", spot.name, hero.at.distance(spot.at)))
        .unwrap_or_else(|| format!("in \"{}\"", state.place));

    Err(format!(
        "this moment is in an undrawn place: the boy is at ({:.1}, {:.1}), {nearest}. Only the Landing and Home are drawn",
        hero.at.x, hero.at.y
    ))
}

/// Plays the moment's lead-in behind the cover, verifies the simulation hash,
/// cuts the camera (`CameraCut`), applies any saved map-metre camera pose, and
/// pauses the game at the exact target tick.
pub(crate) fn advance_lead_in(app: &mut GameApp, plan: &MomentPlan) -> Result<(), String> {
    let start_tick = plan.resolved.lead_in_start.state.tick;
    let target_tick = plan.resolved.lead_in_recording.until_tick;
    let steps = target_tick.saturating_sub(start_tick);

    for _ in 0..steps {
        app.step_fixed();
    }

    let actual_hash = {
        let game = app.world().get::<Game>().ok_or("the game is gone")?;
        game.rules.scenario.state.hash()
    };

    if actual_hash != plan.resolved.hash {
        return Err(format!(
            "lead-in ended on hash {actual_hash}, expected {} (at tick {target_tick})",
            plan.resolved.hash
        ));
    }

    let status = status_lines(plan);
    let saved_camera = plan.moment.camera.clone();
    if let Some(mut game) = app.world_mut().remove_resource::<Game>() {
        game.rules.who = Who::Hands;
        game.moment_status = status;
        if let Some(pose) = &saved_camera {
            game.apply_moment_camera(app.world_mut(), pose);
        }
        game.set_paused(app.world_mut(), true);
        game.cover = Cover::Off;
        app.world_mut().insert(game);
    }
    app.world_mut().insert(CameraCut);
    propagate_transforms(app.world_mut());
    Ok(())
}

/// Builds the on-screen status lines announcing how the moment was reached.
pub(crate) fn status_lines(plan: &MomentPlan) -> Vec<String> {
    let anchor = match (&plan.moment.at.line, plan.moment.at.plus) {
        (Some(line), 0) => line.clone(),
        (Some(line), plus) => format!("{line}+{plus}"),
        (None, _) => plan.moment.at.scene.clone().unwrap_or_else(|| "moment".to_owned()),
    };
    let mut lines = vec![format!("Moment ({}): {anchor}", plan.resolved.way.label())];
    for note in &plan.resolved.notes {
        lines.push(format!("  {note}"));
    }
    lines
}

/// Saves the live moment from `M` into `<repo>/out/moments/` and prints its path and short form.
pub(crate) fn save_live_moment(
    game: &Game,
    content_folder: &Path,
    content_files: &BTreeMap<String, String>,
) -> Result<(PathBuf, String), String> {
    let state = &game.rules.scenario.state;
    let before = game.snapshots.before(state.tick);
    let camera = game.capture_moment_camera();
    let last_said = game.snapshots.last_said.as_ref().map(|(line, tick)| (line.as_str(), *tick));

    let live = LiveContext {
        current: &game.rules.scenario,
        before,
        start_scenario: game.snapshots.start_scenario.as_deref(),
        last_said,
        camera: Some(camera),
        region: None,
        subject: None,
        build: BUILD,
    };

    let moment = from_live(&live, content_files, &game.rules.content)?;
    let short = moment.to_short();
    let hash = state.hash();
    let anchor = moment
        .at
        .line
        .as_deref()
        .or(moment.at.scene.as_deref())
        .unwrap_or("moment")
        .replace(|c: char| !c.is_ascii_alphanumeric() && c != '-' && c != '_', "_");
    let root = content_folder.parent().unwrap_or(content_folder);
    let file = root.join("out").join("moments").join(format!(
        "moment_{anchor}_t{}_{}.json",
        state.tick,
        &hash[..hash.len().min(8)]
    ));

    files::write_moment(&file, &moment)?;
    println!("Saved moment: {}\n{short}", file.display());
    Ok((file, short))
}

/// Renders one moment offscreen to a PNG labelled with `ENGINE, the game` and
/// which resolution way was used.
pub(crate) fn shot(mut app: GameApp, plan: &MomentPlan, size: Size, out: &Path, began: Instant) -> Result<(), String> {
    rpg_look::must_be_named(out, "engine_")?;
    advance_lead_in(&mut app, plan)?;

    let settles = match app.world().get::<Render3dSettings>().map(|s| s.post_process.anti_aliasing) {
        Some(AntiAliasing::Samples) => 2,
        _ => TAA_SETTLE_FRAMES,
    };

    let mut renderer = GameRenderer3d::new().map_err(|error| error.to_string())?;
    propagate_transforms(app.world_mut());
    app.world_mut().insert(CameraCut);

    let mut rgba = Vec::new();
    for _ in 0..settles {
        rgba =
            renderer.render_frame(app.world_mut(), None, size.width, size.height).map_err(|error| error.to_string())?;
    }

    let mut picture = RgbaImage::from_raw(size.width, size.height, rgba).ok_or("half a picture")?;
    #[expect(clippy::cast_precision_loss, reason = "pictures are small")]
    let (aspect, high) = (size.width as f32 / size.height as f32, size.height as f32);
    let pens = Pens::for_height(high)?;
    let game = app.world().get::<Game>().ok_or("the game is gone")?;

    for item in words(game, aspect) {
        pens.write(&mut picture, &item);
    }

    if let Some(parent) = out.parent()
        && !parent.as_os_str().is_empty()
    {
        std::fs::create_dir_all(parent).map_err(|error| format!("{}: {error}", out.display()))?;
    }
    picture.save(out).map_err(|error| format!("{}: {error}", out.display()))?;

    let elapsed = began.elapsed().as_secs_f64();
    let tick = game.rules.scenario.state.tick;
    let hash = game.rules.scenario.state.hash();
    println!("{}: via {}, tick {tick}, hash {hash} ({elapsed:.2} s)", out.display(), plan.resolved.way.label());
    for note in &plan.resolved.notes {
        println!("  note: {note}");
    }
    Ok(())
}
