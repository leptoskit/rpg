//! Creating moments and resolving them through the four fallback ways.

use std::collections::{BTreeMap, BTreeSet, HashMap, VecDeque};
use std::sync::{Arc, LazyLock, Mutex};

use rpg_core::autoplay::{Player, Style};
use rpg_core::{Content, Event, History, Recorded, Recording, Scenario, State, TICKS_PER_SECOND};
use serde::{Deserialize, Serialize};

use crate::{
    Anchor, CameraPose, DEFAULT_PACK, FromStart, LEAD_IN_TICKS, Moment, Said, StoryIndex, VERSION, content_hash,
    words_hash,
};

/// Maximum ticks an autoplay search will simulate before giving up (30 minutes of game time).
const MAX_PLAY_TICKS: u64 = 1800 * TICKS_PER_SECOND as u64;

/// How often rolling snapshots are captured during autoplay searches (1 second).
const SNAPSHOT_INTERVAL: u64 = TICKS_PER_SECOND as u64;

/// How often deterministic trajectory checkpoints are retained for fast lead-in reconstruction (10 seconds).
const CHECKPOINT_INTERVAL: u64 = SNAPSHOT_INTERVAL * 10;

/// Maximum number of cached deterministic autoplay trajectories kept in memory.
const TRAJECTORY_CACHE_CAPACITY: usize = 32;

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct TrajectoryKey {
    content_hash: String,
    base_hash: String,
    style: u8,
    picks: BTreeSet<String>,
}

struct Trajectory {
    start_tick: u64,
    frontier: Scenario,
    finished: bool,
    checkpoints: Vec<(u64, State)>,
    first_said: HashMap<String, u64>,
    first_scene: HashMap<String, u64>,
}

type TrajectoryCacheEntry = (TrajectoryKey, Trajectory);

static TRAJECTORY_CACHE: LazyLock<Mutex<VecDeque<TrajectoryCacheEntry>>> =
    LazyLock::new(|| Mutex::new(VecDeque::with_capacity(TRAJECTORY_CACHE_CAPACITY)));

const fn style_key(style: Style) -> u8 {
    match style {
        Style::Careful => 0,
        Style::Curious => 1,
        Style::Hasty => 2,
        Style::Clumsy => 3,
    }
}

fn scene_already_done(state: &State, scene_id: &str) -> bool {
    state.scenes_done.contains(scene_id) && state.scene.as_ref().is_none_or(|playing| playing.scene != scene_id)
}

fn q1_done(state: &State) -> bool {
    state.quests.get("q1").is_some_and(|step| step == "done") && state.scene.is_none()
}

impl Trajectory {
    fn new(base: &Scenario) -> Self {
        let mut frontier = without_history(base);
        frontier.history = History::default();
        let start_tick = frontier.state.tick;
        let mut first_said = HashMap::new();
        let mut first_scene = HashMap::new();
        if let Some(playing) = &frontier.state.scene {
            first_said.insert(playing.at.clone(), start_tick);
            first_scene.insert(playing.scene.clone(), start_tick);
        }
        let finished = Player::is_finished(&frontier.state);
        Self {
            start_tick,
            checkpoints: vec![(start_tick, frontier.state.clone())],
            frontier,
            finished,
            first_said,
            first_scene,
        }
    }

    fn step_once(&mut self, player: &Player, content: &Content) {
        let action = player.decide(&self.frontier.state, content);
        let events = self.frontier.step(content, action.as_ref());
        let tick = self.frontier.state.tick;

        if tick.is_multiple_of(CHECKPOINT_INTERVAL) {
            self.checkpoints.push((tick, self.frontier.state.clone()));
        }

        for event in &events {
            match event {
                Event::Said { line, .. } => {
                    self.first_said.entry(line.clone()).or_insert(tick);
                }
                Event::SceneStarted { scene } => {
                    self.first_scene.entry(scene.clone()).or_insert(tick);
                }
                _ => {}
            }
        }
        if let Some(playing) = &self.frontier.state.scene
            && !self.first_scene.contains_key(&playing.scene)
        {
            self.first_scene.insert(playing.scene.clone(), tick);
        }

        let limit = self.start_tick + MAX_PLAY_TICKS;
        if Player::is_finished(&self.frontier.state) || tick >= limit {
            self.finished = true;
        }
    }

    fn advance_until_line(
        &mut self,
        player: &Player,
        line_id: &str,
        scene_id: &str,
        quest_id: &str,
        content: &Content,
    ) -> Option<u64> {
        if let Some(&tick) = self.first_said.get(line_id) {
            return Some(tick);
        }
        while !self.finished {
            if scene_already_done(&self.frontier.state, scene_id) {
                return None;
            }
            if quest_id == "q1" && q1_done(&self.frontier.state) {
                return None;
            }
            self.step_once(player, content);
            if let Some(&tick) = self.first_said.get(line_id) {
                return Some(tick);
            }
        }
        None
    }

    fn advance_until_scene(
        &mut self,
        player: &Player,
        scene_id: &str,
        quest_id: &str,
        content: &Content,
    ) -> Option<u64> {
        if let Some(&tick) = self.first_scene.get(scene_id) {
            return Some(tick);
        }
        while !self.finished {
            if scene_already_done(&self.frontier.state, scene_id) {
                return None;
            }
            if quest_id == "q1" && q1_done(&self.frontier.state) {
                return None;
            }
            self.step_once(player, content);
            if let Some(&tick) = self.first_scene.get(scene_id) {
                return Some(tick);
            }
        }
        None
    }

    fn advance_to_tick(&mut self, player: &Player, target_tick: u64, content: &Content) {
        while !self.finished && self.frontier.state.tick < target_tick {
            self.step_once(player, content);
        }
    }

    fn reconstruct(
        &self,
        start_name: &str,
        base: &Scenario,
        target_tick: u64,
        lead_ticks: u64,
        content: &Content,
    ) -> SearchRun {
        let want_tick = target_tick.saturating_sub(lead_ticks);
        let aligned = (want_tick / SNAPSHOT_INTERVAL) * SNAPSHOT_INTERVAL;
        let before_tick = if aligned >= self.start_tick && aligned <= target_tick { aligned } else { self.start_tick };

        let cp_idx = self.checkpoints.partition_point(|(tick, _)| *tick <= before_tick).saturating_sub(1);
        let (cp_tick, cp_state) = &self.checkpoints[cp_idx];
        let mut state = cp_state.clone();
        let all_actions = &self.frontier.history.actions;
        let mut action_idx = all_actions.partition_point(|rec| rec.tick < *cp_tick);

        let replay_tick = |state: &mut State, action_idx: &mut usize| {
            let tick = state.tick;
            let action = all_actions.get(*action_idx).filter(|rec| rec.tick == tick).map(|rec| {
                *action_idx += 1;
                &rec.action
            });
            let _ = state.step(content, action.map_or(&[], std::slice::from_ref));
        };

        while state.tick < before_tick {
            replay_tick(&mut state, &mut action_idx);
        }
        let before = Scenario {
            version: base.version,
            title: base.title.clone(),
            about: base.about.clone(),
            state: state.clone(),
            history: History::default(),
        };

        let cached_end = target_tick.min(self.frontier.state.tick);
        let state = if cached_end == self.frontier.state.tick {
            self.frontier.state.clone()
        } else {
            while state.tick < cached_end {
                replay_tick(&mut state, &mut action_idx);
            }
            state
        };

        let actions_end = all_actions.partition_point(|rec| rec.tick < cached_end);
        let events_end = self.frontier.history.events.partition_point(|happened| happened.tick < cached_end);
        let mut scenario = Scenario {
            version: base.version,
            title: base.title.clone(),
            about: base.about.clone(),
            state,
            history: History {
                actions: all_actions[..actions_end].to_vec(),
                events: self.frontier.history.events[..events_end].to_vec(),
            },
        };

        // If `target_tick` extends past `Player::is_finished`, continue ticking with no actions.
        while scenario.state.tick < target_tick {
            scenario.step(content, None);
        }

        let since_start = scenario.history.actions.partition_point(|rec| rec.tick < before.state.tick);
        let since =
            Recording { until_tick: scenario.state.tick, actions: scenario.history.actions[since_start..].to_vec() };

        SearchRun { start_name: start_name.to_owned(), scenario, before, since }
    }
}

fn take_trajectory(key: &TrajectoryKey, base: &Scenario) -> Trajectory {
    if let Ok(mut cache) = TRAJECTORY_CACHE.lock()
        && let Some(pos) = cache.iter().position(|(k, _)| k == key)
        && let Some((_, traj)) = cache.remove(pos)
    {
        return traj;
    }
    Trajectory::new(base)
}

fn put_trajectory(key: TrajectoryKey, traj: Trajectory) {
    if let Ok(mut cache) = TRAJECTORY_CACHE.lock() {
        if let Some(pos) = cache.iter().position(|(k, _)| *k == key) {
            cache.remove(pos);
        } else if cache.len() >= TRAJECTORY_CACHE_CAPACITY {
            cache.pop_front();
        }
        cache.push_back((key, traj));
    }
}

/// Default starting scenario for Quest 1 or cross-quest runs.
const BEGINNING: &str = "quest1-start";

/// Fast starting scenario for Quest 2 lines that need no Quest 1 picks.
const QUEST2_START: &str = "quest2-wall";

/// Which of the four resolution ways reached a moment (`docs/tools.md`, section 2).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Way {
    /// Loaded `before` snapshot and replayed `since`.
    Snapshot,
    /// Replayed `from_start.recording` from `from_start.scenario`.
    FromStart,
    /// Autoplayed from the start of the story to `at.line` + `at.plus` with `picks`.
    Anchor,
    /// Autoplayed to the start of `at.scene` because the line was removed.
    Scene,
}

impl Way {
    /// Short human-readable label for display on screen and in CLI output.
    #[must_use]
    pub const fn label(self) -> &'static str {
        match self {
            Self::Snapshot => "snapshot",
            Self::FromStart => "from start",
            Self::Anchor => "anchor",
            Self::Scene => "scene fallback",
        }
    }
}

/// The result of resolving a [`Moment`] against the current content.
#[derive(Clone, Debug)]
pub struct Resolved {
    /// Which of the four ways succeeded.
    pub way: Way,
    /// Notes describing any fallback reasons, content drift, or changed line words.
    pub notes: Vec<String>,
    /// The resolved simulation scenario at the exact target tick.
    pub scenario: Scenario,
    /// Starting scenario for visual lead-in (~3 s early, or the full start for `Way::FromStart`).
    pub lead_in_start: Scenario,
    /// Recording from `lead_in_start` to `scenario` (ends on the same `hash`).
    pub lead_in_recording: Recording,
    /// Simulation hash (`scenario.state.hash()`).
    pub hash: String,
}

/// Options controlling [`resolve`].
#[derive(Clone, Copy, Debug)]
pub struct ResolveOptions {
    /// Prefer `Way::FromStart` ahead of `Way::Snapshot` (`--from-start`).
    pub prefer_from_start: bool,
    /// Target lead-in window in ticks for `Anchor` and `Scene` resolutions.
    pub lead_ticks: u64,
}

impl Default for ResolveOptions {
    fn default() -> Self {
        Self { prefer_from_start: false, lead_ticks: LEAD_IN_TICKS }
    }
}

/// Inputs for creating a moment at a story line with [`make_at`].
#[derive(Clone, Debug)]
pub struct MakeRequest {
    /// Target line id (e.g. `"Q2-310"`).
    pub line: String,
    /// Ticks after the line started.
    pub plus: u64,
    /// Explicit option picks to honor along the way.
    pub picks: Vec<String>,
    /// Optional scenario name to start from (auto-selected when `None`).
    pub scenario: Option<String>,
    /// Optional autoplay style; tries `Careful`, `Curious`, `Hasty`, `Clumsy` when `None`.
    pub style: Option<Style>,
    /// Optional camera pose in map metres.
    pub camera: Option<CameraPose>,
    /// Optional screen region `[left, top, width, height]`.
    pub region: Option<[f64; 4]>,
    /// Optional subject tag (e.g. `"mum/mouth"`).
    pub subject: Option<String>,
    /// Build commit string.
    pub build: String,
    /// How many ticks early the `before` snapshot sits.
    pub lead_ticks: u64,
}

/// Live game state passed into [`from_live`] when saving a moment mid-play (`M` or `rpg moment make --from`).
#[derive(Clone, Debug)]
pub struct LiveContext<'a> {
    /// Current scenario at the instant being saved.
    pub current: &'a Scenario,
    /// Optional snapshot captured ~3 seconds earlier (`history` cleared).
    pub before: Option<&'a Scenario>,
    /// Optional starting scenario name if `current.history` begins from a named scenario.
    pub start_scenario: Option<&'a str>,
    /// Optional last spoken line `(line_id, tick_when_said)` if not present in `current.history.events`.
    pub last_said: Option<(&'a str, u64)>,
    /// Optional camera pose in map metres.
    pub camera: Option<CameraPose>,
    /// Optional screen region.
    pub region: Option<[f64; 4]>,
    /// Optional subject tag.
    pub subject: Option<String>,
    /// Build commit string.
    pub build: &'a str,
}

/// Creates a full [`Moment`] at a line (`line` + `plus` ticks) by autoplaying to it.
///
/// # Errors
///
/// Returns an error if `line` does not exist, a requested pick is unknown, or
/// no autoplay route reaches `line` within the simulation horizon.
pub fn make_at<F>(
    req: &MakeRequest,
    files: &BTreeMap<String, String>,
    content: &Content,
    mut load_scenario: F,
) -> Result<(Moment, Resolved), String>
where
    F: FnMut(&str) -> Result<Scenario, String>,
{
    if let Some(camera) = &req.camera {
        camera.validate()?;
    }
    if let Some(region) = req.region {
        crate::validate_region(region)?;
    }
    let line = content.line(&req.line).ok_or_else(|| format!("there is no line called \"{}\"", req.line))?;
    validate_picks(&req.picks, content)?;

    let index = StoryIndex::cached_from_files(files)?;
    let loc = index.line(&req.line).ok_or_else(|| format!("line \"{}\" was not found in any quest file", req.line))?;

    let mut effective_picks = req.picks.clone();
    for pick in &loc.required_picks {
        if !effective_picks.contains(pick) {
            effective_picks.push(pick.clone());
        }
    }

    let current_hash = content_hash(files);
    let scenarios = candidate_scenarios(req.scenario.as_deref(), None, &loc.quest_id);
    let players = candidate_players(&effective_picks, req.style, content);
    let primary_limit = if req.style.is_some() { 1 } else { Style::ALL.len() };
    let lead_ticks = req.lead_ticks;

    let run = search_to_line(
        &scenarios,
        &players,
        primary_limit,
        &req.line,
        &loc.scene_id,
        &loc.quest_id,
        req.plus,
        lead_ticks,
        &current_hash,
        &index,
        content,
        &mut load_scenario,
    )?
    .ok_or_else(|| format!("no automatic route reached line \"{}\" with the given options", req.line))?;

    let scene_now = run.scenario.state.scene.as_ref().map(|playing| playing.scene.clone());
    let before_json = serde_json::to_value(&run.before).map_err(|error| format!("serialize snapshot: {error}"))?;
    let from_start = FromStart { scenario: run.start_name.clone(), recording: run.scenario.recording() };
    let picks = collect_picks(&run.scenario, &req.picks);

    let moment = Moment {
        version: VERSION,
        pack: DEFAULT_PACK.to_owned(),
        content: current_hash,
        build: req.build.clone(),
        at: Anchor { quest: loc.quest_stem.clone(), scene: scene_now, line: Some(req.line.clone()), plus: req.plus },
        picks,
        before: Some(before_json),
        since: Some(run.since.clone()),
        from_start: Some(from_start),
        camera: req.camera.clone(),
        region: req.region,
        subject: req.subject.clone(),
        said: Some(Said { words: words_hash(&line.says), take: None }),
        deed: None,
        picture: None,
        clip: None,
    };

    let hash = run.scenario.state.hash();
    let resolved = Resolved {
        way: Way::Snapshot,
        notes: Vec::new(),
        scenario: run.scenario,
        lead_in_start: run.before,
        lead_in_recording: run.since,
        hash,
    };

    Ok((moment, resolved))
}

/// Captures a [`Moment`] from a live or saved [`Scenario`].
///
/// # Errors
///
/// Returns an error if the quest index cannot be read or the camera/region is invalid.
pub fn from_live(
    live: &LiveContext<'_>,
    files: &BTreeMap<String, String>,
    content: &Content,
) -> Result<Moment, String> {
    if let Some(camera) = &live.camera {
        camera.validate()?;
    }
    if let Some(region) = live.region {
        crate::validate_region(region)?;
    }

    let index = StoryIndex::cached_from_files(files)?;
    let state = &live.current.state;

    let (line_id, plus) = find_last_said(live.current, live.last_said, content);
    let scene_now = state.scene.as_ref().map(|playing| playing.scene.clone());

    let quest = line_id
        .as_deref()
        .and_then(|id| index.line(id).map(|loc| loc.quest_stem.clone()))
        .or_else(|| scene_now.as_deref().and_then(|id| index.scene(id).map(|(stem, _)| stem.to_owned())))
        .or_else(|| active_quest_stem(state, &index))
        .unwrap_or_else(|| "q2_the_goat_on_the_roof".to_owned());

    let said = line_id
        .as_deref()
        .and_then(|id| content.line(id))
        .map(|line| Said { words: words_hash(&line.says), take: None });

    let (before_json, since) = if let Some(before) = live.before {
        let clean = without_history(before);
        let since_actions: Vec<Recorded> = live
            .current
            .history
            .actions
            .iter()
            .filter(|rec| rec.tick >= clean.state.tick && rec.tick < state.tick)
            .cloned()
            .collect();
        let recording = Recording { until_tick: state.tick, actions: since_actions };
        let value = serde_json::to_value(&clean).map_err(|error| format!("serialize snapshot: {error}"))?;
        (Some(value), Some(recording))
    } else {
        let clean = without_history(live.current);
        let value = serde_json::to_value(&clean).map_err(|error| format!("serialize snapshot: {error}"))?;
        (Some(value), Some(Recording { until_tick: state.tick, actions: Vec::new() }))
    };

    let from_start =
        live.start_scenario.map(|name| FromStart { scenario: name.to_owned(), recording: live.current.recording() });

    let picks = collect_picks(live.current, &[]);

    Ok(Moment {
        version: VERSION,
        pack: DEFAULT_PACK.to_owned(),
        content: content_hash(files),
        build: live.build.to_owned(),
        at: Anchor { quest, scene: scene_now, line: line_id, plus },
        picks,
        before: before_json,
        since,
        from_start,
        camera: live.camera.clone(),
        region: live.region,
        subject: live.subject.clone(),
        said,
        deed: None,
        picture: None,
        clip: None,
    })
}

/// Resolves a [`Moment`] against the current content using the four ways in order:
/// `Snapshot` -> `FromStart` (or `FromStart` first when `options.prefer_from_start`)
/// -> `Anchor` -> `Scene`.
///
/// # Errors
///
/// Returns an error if all four ways fail, including every diagnostic note.
pub fn resolve<F>(
    moment: &Moment,
    files: &BTreeMap<String, String>,
    content: &Content,
    mut load_scenario: F,
    options: ResolveOptions,
) -> Result<Resolved, String>
where
    F: FnMut(&str) -> Result<Scenario, String>,
{
    moment.validate()?;
    let mut index: Option<Arc<StoryIndex>> = None;
    let current_hash = content_hash(files);
    let mut notes = Vec::new();

    if moment.content != current_hash {
        notes.push(format!("content changed since moment was saved ({} -> {current_hash})", moment.content));
    }

    if let (Some(line_id), Some(saved_said)) = (&moment.at.line, &moment.said)
        && let Some(line) = content.line(line_id)
    {
        let now_words = words_hash(&line.says);
        if saved_said.words != now_words {
            notes.push(format!(
                "line {line_id} words changed since moment was saved ({} -> {now_words}); now says: {:?}",
                saved_said.words, line.says
            ));
        }
    }

    let order = if options.prefer_from_start {
        [Way::FromStart, Way::Snapshot, Way::Anchor, Way::Scene]
    } else {
        [Way::Snapshot, Way::FromStart, Way::Anchor, Way::Scene]
    };

    for way in order {
        match way {
            Way::Snapshot => {
                if let Some(resolved) = try_snapshot(moment, &current_hash, content, &mut notes) {
                    return Ok(resolved);
                }
            }
            Way::FromStart => {
                if let Some(resolved) = try_from_start(moment, &current_hash, content, &mut load_scenario, &mut notes) {
                    return Ok(resolved);
                }
            }
            Way::Anchor => {
                let story_index = match &index {
                    Some(cached) => Arc::clone(cached),
                    None => {
                        let loaded = StoryIndex::cached_from_files(files)?;
                        index = Some(Arc::clone(&loaded));
                        loaded
                    }
                };
                if let Some(resolved) = try_anchor(
                    moment,
                    &story_index,
                    &current_hash,
                    content,
                    &mut load_scenario,
                    options.lead_ticks,
                    &mut notes,
                ) {
                    return Ok(resolved);
                }
            }
            Way::Scene => {
                let story_index = match &index {
                    Some(cached) => Arc::clone(cached),
                    None => {
                        let loaded = StoryIndex::cached_from_files(files)?;
                        index = Some(Arc::clone(&loaded));
                        loaded
                    }
                };
                if let Some(resolved) = try_scene(
                    moment,
                    &story_index,
                    &current_hash,
                    content,
                    &mut load_scenario,
                    options.lead_ticks,
                    &mut notes,
                ) {
                    return Ok(resolved);
                }
            }
        }
    }

    let detail = if notes.is_empty() {
        "no snapshot, recording, existing line, or existing scene could be resolved".to_owned()
    } else {
        notes.join("; ")
    };
    Err(format!("could not resolve moment: {detail}"))
}

fn try_snapshot(moment: &Moment, current_hash: &str, content: &Content, notes: &mut Vec<String>) -> Option<Resolved> {
    let before_value = moment.before.as_ref()?;
    let before_text = match serde_json::to_string(before_value) {
        Ok(text) => text,
        Err(error) => {
            notes.push(format!("snapshot skipped: {error}"));
            return None;
        }
    };
    let mut before = match Scenario::parse("moment.before", &before_text, content) {
        Ok(scenario) => scenario,
        Err(problems) => {
            notes.push(format!("snapshot refused: {problems}"));
            return None;
        }
    };
    before.history = History::default();

    let since =
        moment.since.clone().unwrap_or_else(|| Recording { until_tick: before.state.tick, actions: Vec::new() });

    let mut played = before.clone();
    if let Err(problem) = played.replay(content, &since) {
        notes.push(format!("snapshot replay refused: {problem}"));
        return None;
    }

    // If the content changed and the moment was anchored inside an active scene, verify the
    // short replay still reaches the anchored line (otherwise an edit inside the 3 s window
    // shifted it out of range and Anchor should take over).
    if moment.content != current_hash
        && let (Some(expected_line), Some(_)) = (&moment.at.line, &moment.at.scene)
    {
        let reached = played.state.scene.as_ref().is_some_and(|p| p.at == *expected_line)
            || before.state.scene.as_ref().is_some_and(|p| p.at == *expected_line)
            || played
                .history
                .events
                .iter()
                .any(|h| matches!(&h.event, Event::Said { line, .. } if line == expected_line));
        if !reached {
            notes.push(format!("snapshot no longer reaches line {expected_line} after content edit"));
            return None;
        }
    }

    let hash = played.state.hash();
    Some(Resolved {
        way: Way::Snapshot,
        notes: notes.clone(),
        scenario: played,
        lead_in_start: before,
        lead_in_recording: since,
        hash,
    })
}

fn try_from_start<F>(
    moment: &Moment,
    current_hash: &str,
    content: &Content,
    load_scenario: &mut F,
    notes: &mut Vec<String>,
) -> Option<Resolved>
where
    F: FnMut(&str) -> Result<Scenario, String>,
{
    let from_start = moment.from_start.as_ref()?;
    if moment.content != current_hash {
        notes.push(format!("from_start skipped: content changed ({} -> {current_hash})", moment.content));
        return None;
    }

    let mut start = match load_scenario(&from_start.scenario) {
        Ok(scenario) => scenario,
        Err(error) => {
            notes.push(format!("from_start scenario \"{}\" failed to load: {error}", from_start.scenario));
            return None;
        }
    };
    start.history = History::default();

    let mut played = start.clone();
    if let Err(problem) = played.replay(content, &from_start.recording) {
        notes.push(format!("from_start replay refused: {problem}"));
        return None;
    }

    let hash = played.state.hash();
    Some(Resolved {
        way: Way::FromStart,
        notes: notes.clone(),
        scenario: played,
        lead_in_start: start,
        lead_in_recording: from_start.recording.clone(),
        hash,
    })
}

fn try_anchor<F>(
    moment: &Moment,
    index: &StoryIndex,
    current_hash: &str,
    content: &Content,
    load_scenario: &mut F,
    lead_ticks: u64,
    notes: &mut Vec<String>,
) -> Option<Resolved>
where
    F: FnMut(&str) -> Result<Scenario, String>,
{
    let line_id = moment.at.line.as_deref()?;
    if content.line(line_id).is_none() {
        notes.push(format!("line {line_id} no longer exists"));
        return None;
    }
    let Some(loc) = index.line(line_id) else {
        notes.push(format!("line {line_id} is missing from quest index"));
        return None;
    };

    let mut valid_picks = filter_known_picks(&moment.picks, content, notes);
    for pick in &loc.required_picks {
        if !valid_picks.contains(pick) {
            valid_picks.push(pick.clone());
        }
    }
    let hint = moment.from_start.as_ref().map(|fs| fs.scenario.as_str());
    let scenarios = candidate_scenarios(None, hint, &loc.quest_id);
    let players = candidate_players(&valid_picks, None, content);

    match search_to_line(
        &scenarios,
        &players,
        Style::ALL.len(),
        line_id,
        &loc.scene_id,
        &loc.quest_id,
        moment.at.plus,
        lead_ticks,
        current_hash,
        index,
        content,
        load_scenario,
    ) {
        Ok(Some(run)) => {
            let hash = run.scenario.state.hash();
            Some(Resolved {
                way: Way::Anchor,
                notes: notes.clone(),
                scenario: run.scenario,
                lead_in_start: run.before,
                lead_in_recording: run.since,
                hash,
            })
        }
        Ok(None) => {
            notes.push(format!("anchor search could not reach line {line_id}"));
            None
        }
        Err(error) => {
            notes.push(format!("anchor search failed: {error}"));
            None
        }
    }
}

fn try_scene<F>(
    moment: &Moment,
    index: &StoryIndex,
    current_hash: &str,
    content: &Content,
    load_scenario: &mut F,
    lead_ticks: u64,
    notes: &mut Vec<String>,
) -> Option<Resolved>
where
    F: FnMut(&str) -> Result<Scenario, String>,
{
    let scene_id = moment
        .at
        .scene
        .as_deref()
        .or_else(|| moment.at.line.as_deref().and_then(|line| index.line(line).map(|l| l.scene_id.as_str())))?;

    let Some((_, quest_id)) = index.scene(scene_id) else {
        notes.push(format!("scene {scene_id} no longer exists"));
        return None;
    };

    let valid_picks = filter_known_picks(&moment.picks, content, notes);
    let hint = moment.from_start.as_ref().map(|fs| fs.scenario.as_str());
    let scenarios = candidate_scenarios(None, hint, quest_id);
    let players = candidate_players(&valid_picks, None, content);

    match search_to_scene(
        &scenarios,
        &players,
        Style::ALL.len(),
        scene_id,
        quest_id,
        lead_ticks,
        current_hash,
        index,
        content,
        load_scenario,
    ) {
        Ok(Some(run)) => {
            notes.push(format!("opened start of scene {scene_id}"));
            let hash = run.scenario.state.hash();
            Some(Resolved {
                way: Way::Scene,
                notes: notes.clone(),
                scenario: run.scenario,
                lead_in_start: run.before,
                lead_in_recording: run.since,
                hash,
            })
        }
        Ok(None) => {
            notes.push(format!("scene fallback could not reach scene {scene_id}"));
            None
        }
        Err(error) => {
            notes.push(format!("scene fallback failed: {error}"));
            None
        }
    }
}

struct SearchRun {
    start_name: String,
    scenario: Scenario,
    before: Scenario,
    since: Recording,
}

#[expect(clippy::too_many_arguments, reason = "internal search driver")]
fn search_to_line<F>(
    scenarios: &[String],
    players: &[Player],
    primary_limit: usize,
    line_id: &str,
    scene_id: &str,
    quest_id: &str,
    plus: u64,
    lead_ticks: u64,
    current_hash: &str,
    index: &StoryIndex,
    content: &Content,
    load_scenario: &mut F,
) -> Result<Option<SearchRun>, String>
where
    F: FnMut(&str) -> Result<Scenario, String>,
{
    let mut loaded: Vec<(String, Scenario, String)> = Vec::new();
    let mut last_error = None;
    for name in scenarios {
        match load_scenario(name) {
            Ok(mut scenario) => {
                scenario.history = History::default();
                let base_hash = scenario.state.hash();
                loaded.push((name.clone(), scenario, base_hash));
            }
            Err(error) => last_error = Some(error),
        }
    }
    if loaded.is_empty() {
        return Err(last_error.unwrap_or_else(|| "no starting scenario could be loaded".to_owned()));
    }

    // Try primary styles (Careful / Curious / Hasty / Clumsy, or the single requested style) across
    // all candidate scenarios first so a line reachable only from `quest1-start` is found immediately
    // instead of exhausting all permutations on `quest2-wall`.
    let primary = players.len().min(primary_limit);
    for (start_name, base, base_hash) in &loaded {
        if scene_already_done(&base.state, scene_id) {
            continue;
        }
        for player in &players[..primary] {
            if let Some(run) = play_until_line(
                start_name,
                base,
                base_hash,
                player,
                line_id,
                scene_id,
                quest_id,
                plus,
                lead_ticks,
                current_hash,
                index,
                content,
            ) {
                return Ok(Some(run));
            }
        }
    }
    for (start_name, base, base_hash) in &loaded {
        if scene_already_done(&base.state, scene_id) {
            continue;
        }
        for player in &players[primary..] {
            if let Some(run) = play_until_line(
                start_name,
                base,
                base_hash,
                player,
                line_id,
                scene_id,
                quest_id,
                plus,
                lead_ticks,
                current_hash,
                index,
                content,
            ) {
                return Ok(Some(run));
            }
        }
    }

    Ok(None)
}

#[expect(clippy::too_many_arguments, reason = "internal search driver")]
fn search_to_scene<F>(
    scenarios: &[String],
    players: &[Player],
    primary_limit: usize,
    scene_id: &str,
    quest_id: &str,
    lead_ticks: u64,
    current_hash: &str,
    index: &StoryIndex,
    content: &Content,
    load_scenario: &mut F,
) -> Result<Option<SearchRun>, String>
where
    F: FnMut(&str) -> Result<Scenario, String>,
{
    let mut loaded: Vec<(String, Scenario, String)> = Vec::new();
    let mut last_error = None;
    for name in scenarios {
        match load_scenario(name) {
            Ok(mut scenario) => {
                scenario.history = History::default();
                let base_hash = scenario.state.hash();
                loaded.push((name.clone(), scenario, base_hash));
            }
            Err(error) => last_error = Some(error),
        }
    }
    if loaded.is_empty() {
        return Err(last_error.unwrap_or_else(|| "no starting scenario could be loaded".to_owned()));
    }

    let primary = players.len().min(primary_limit);
    for (start_name, base, base_hash) in &loaded {
        if scene_already_done(&base.state, scene_id) {
            continue;
        }
        for player in &players[..primary] {
            if let Some(run) = play_until_scene(
                start_name,
                base,
                base_hash,
                player,
                scene_id,
                quest_id,
                lead_ticks,
                current_hash,
                index,
                content,
            ) {
                return Ok(Some(run));
            }
        }
    }
    for (start_name, base, base_hash) in &loaded {
        if scene_already_done(&base.state, scene_id) {
            continue;
        }
        for player in &players[primary..] {
            if let Some(run) = play_until_scene(
                start_name,
                base,
                base_hash,
                player,
                scene_id,
                quest_id,
                lead_ticks,
                current_hash,
                index,
                content,
            ) {
                return Ok(Some(run));
            }
        }
    }

    Ok(None)
}

fn effective_cache_picks(base: &Scenario, picks: &BTreeSet<String>, index: &StoryIndex) -> BTreeSet<String> {
    if !q1_done(&base.state) {
        return picks.clone();
    }
    picks.iter().filter(|pick| index.option_quest(pick) != Some("q1")).cloned().collect()
}

#[expect(clippy::too_many_arguments, reason = "internal replay helper")]
fn play_until_line(
    start_name: &str,
    base: &Scenario,
    base_hash: &str,
    player: &Player,
    line_id: &str,
    scene_id: &str,
    quest_id: &str,
    plus: u64,
    lead_ticks: u64,
    current_hash: &str,
    index: &StoryIndex,
    content: &Content,
) -> Option<SearchRun> {
    let key = TrajectoryKey {
        content_hash: current_hash.to_owned(),
        base_hash: base_hash.to_owned(),
        style: style_key(player.style),
        picks: effective_cache_picks(base, &player.picks, index),
    };
    let mut traj = take_trajectory(&key, base);
    let result = traj.advance_until_line(player, line_id, scene_id, quest_id, content).map(|said_tick| {
        let target_tick = said_tick.saturating_add(plus);
        traj.advance_to_tick(player, target_tick, content);
        traj.reconstruct(start_name, base, target_tick, lead_ticks, content)
    });
    put_trajectory(key, traj);
    result
}

#[expect(clippy::too_many_arguments, reason = "internal replay helper")]
fn play_until_scene(
    start_name: &str,
    base: &Scenario,
    base_hash: &str,
    player: &Player,
    scene_id: &str,
    quest_id: &str,
    lead_ticks: u64,
    current_hash: &str,
    index: &StoryIndex,
    content: &Content,
) -> Option<SearchRun> {
    let key = TrajectoryKey {
        content_hash: current_hash.to_owned(),
        base_hash: base_hash.to_owned(),
        style: style_key(player.style),
        picks: effective_cache_picks(base, &player.picks, index),
    };
    let mut traj = take_trajectory(&key, base);
    let result = traj
        .advance_until_scene(player, scene_id, quest_id, content)
        .map(|target_tick| traj.reconstruct(start_name, base, target_tick, lead_ticks, content));
    put_trajectory(key, traj);
    result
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

fn candidate_scenarios(explicit: Option<&str>, hint: Option<&str>, quest_id: &str) -> Vec<String> {
    if let Some(name) = explicit {
        return vec![name.to_owned()];
    }
    let mut list = Vec::new();

    if let Some(name) = hint
        && !(quest_id == "q1" && name.starts_with("quest2-"))
    {
        list.push(name.to_owned());
    }
    if quest_id == "q2" && !list.iter().any(|s| s == QUEST2_START) {
        list.push(QUEST2_START.to_owned());
    }
    if !list.iter().any(|s| s == BEGINNING) {
        list.push(BEGINNING.to_owned());
    }
    list
}

fn candidate_players(picks: &[String], style: Option<Style>, content: &Content) -> Vec<Player> {
    let requested: BTreeSet<String> = picks.iter().cloned().collect();
    let styles: Vec<Style> = match style {
        Some(only) => vec![only],
        None => Style::ALL.to_vec(),
    };
    let mut players = Vec::new();

    for st in &styles {
        players.push(Player { picks: requested.clone(), style: *st });
    }

    for mut base in Player::all(content) {
        if style.is_some_and(|only| base.style != only) {
            continue;
        }
        base.picks.extend(requested.iter().cloned());
        if !players.iter().any(|existing| existing.style == base.style && existing.picks == base.picks) {
            players.push(base);
        }
    }

    players
}

fn validate_picks(picks: &[String], content: &Content) -> Result<(), String> {
    let known: BTreeSet<&str> = content.choices().into_iter().flat_map(|(_, opts)| opts).collect();
    if let Some(bad) = picks.iter().find(|pick| !known.contains(pick.as_str())) {
        let all: Vec<&str> = known.into_iter().collect();
        return Err(format!("\"{bad}\" is not a known choice option. Known: {}", all.join(", ")));
    }
    Ok(())
}

fn filter_known_picks(picks: &[String], content: &Content, notes: &mut Vec<String>) -> Vec<String> {
    let known: BTreeSet<&str> = content.choices().into_iter().flat_map(|(_, opts)| opts).collect();
    let mut kept = Vec::new();
    for pick in picks {
        if known.contains(pick.as_str()) {
            kept.push(pick.clone());
        } else {
            notes.push(format!("ignored removed choice option \"{pick}\""));
        }
    }
    kept
}

fn collect_picks(scenario: &Scenario, extra: &[String]) -> Vec<String> {
    let mut picks = Vec::new();
    for happened in &scenario.history.events {
        if let Event::Chose { picked, .. } = &happened.event
            && !picks.contains(picked)
        {
            picks.push(picked.clone());
        }
    }
    for pick in extra {
        if !picks.contains(pick) {
            picks.push(pick.clone());
        }
    }
    picks
}

fn find_last_said(scenario: &Scenario, last_said: Option<(&str, u64)>, content: &Content) -> (Option<String>, u64) {
    let from_history = scenario.history.events.iter().rev().find_map(|happened| match &happened.event {
        Event::Said { line, .. } => Some((line.clone(), happened.tick)),
        _ => None,
    });
    if let Some((line, said_tick)) = from_history {
        return (Some(line), scenario.state.tick.saturating_sub(said_tick));
    }
    if let Some((line, said_tick)) = last_said {
        return (Some(line.to_owned()), scenario.state.tick.saturating_sub(said_tick));
    }
    if let Some(playing) = &scenario.state.scene
        && content.line(&playing.at).is_some()
    {
        return (Some(playing.at.clone()), 0);
    }
    (None, scenario.state.tick)
}

fn active_quest_stem(state: &rpg_core::State, index: &StoryIndex) -> Option<String> {
    for (quest_id, step) in &state.quests {
        if step != "done"
            && let Some(stem) = index.quest_stem(quest_id)
        {
            return Some(stem.to_owned());
        }
    }
    state.quests.keys().next_back().and_then(|id| index.quest_stem(id).map(str::to_owned))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::tests::{load_repo_content, load_repo_scenario};

    fn req(line: &str, plus: u64) -> MakeRequest {
        MakeRequest {
            line: line.to_owned(),
            plus,
            picks: Vec::new(),
            scenario: None,
            style: None,
            camera: None,
            region: None,
            subject: None,
            build: "test".to_owned(),
            lead_ticks: LEAD_IN_TICKS,
        }
    }

    #[test]
    fn every_line_of_both_quests_makes_and_resolves_to_same_hash() {
        let (files, content) = load_repo_content();
        let line_ids: Vec<String> = content.lines().map(|line| line.id.clone()).collect();
        assert!(line_ids.len() >= 200, "expected ~202 lines, got {}", line_ids.len());

        let mut cache: BTreeMap<String, Scenario> = BTreeMap::new();
        for name in [BEGINNING, QUEST2_START] {
            cache.insert(name.to_owned(), load_repo_scenario(name, &content).expect("load scenario"));
        }

        // First discover which style + picks reaches each line across all 202 lines in one pass.
        let mut route_for: BTreeMap<String, (Style, Vec<String>)> = BTreeMap::new();
        for player in Player::all(&content) {
            let mut sc = cache[BEGINNING].clone();
            let limit = sc.state.tick + MAX_PLAY_TICKS;
            while !Player::is_finished(&sc.state) && sc.state.tick < limit {
                let action = player.decide(&sc.state, &content);
                let events = sc.step(&content, action.as_ref());
                for event in events {
                    if let Event::Said { line, .. } = event {
                        route_for.entry(line).or_insert_with(|| (player.style, player.picks.iter().cloned().collect()));
                    }
                }
            }
        }
        assert_eq!(route_for.len(), line_ids.len(), "every line must be reached by at least one autoplay route");

        let mut loader = |name: &str| cache.get(name).cloned().ok_or_else(|| format!("unknown scenario {name}"));

        for line_id in &line_ids {
            let (style, picks) = &route_for[line_id];
            let mut request = req(line_id, 0);
            request.style = Some(*style);
            request.picks = picks.clone();
            let (moment, made) = make_at(&request, &files, &content, &mut loader)
                .unwrap_or_else(|error| panic!("make_at failed for {line_id}: {error}"));
            let json = moment.to_json();
            let parsed = Moment::from_json(&json).expect("moment json round-trip");
            let resolved = resolve(&parsed, &files, &content, &mut loader, ResolveOptions::default())
                .unwrap_or_else(|error| panic!("resolve failed for {line_id}: {error}"));
            assert_eq!(resolved.way, Way::Snapshot, "{line_id}");
            assert_eq!(resolved.hash, made.hash, "hash mismatch for {line_id}");

            let mut check_lead = resolved.lead_in_start.clone();
            check_lead.replay(&content, &resolved.lead_in_recording).expect("lead-in replay");
            assert_eq!(check_lead.state.hash(), made.hash, "lead-in hash mismatch for {line_id}");
        }
    }

    #[test]
    fn make_at_without_hints_finds_choice_curious_and_hasty_lines() {
        let (files, content) = load_repo_content();
        let mut cache: BTreeMap<String, Scenario> = BTreeMap::new();
        for name in [BEGINNING, QUEST2_START] {
            cache.insert(name.to_owned(), load_repo_scenario(name, &content).expect("load scenario"));
        }
        let mut loader = |name: &str| cache.get(name).cloned().ok_or_else(|| format!("unknown scenario {name}"));

        // Choice branch in Quest 1 (`pit_near`), choice branch in Quest 2 (`ask_is_it_the_creek`, `name_umo`),
        // and a Hasty-only running line (`Q2-340` in `q2_running_with_it`).
        for line_id in ["Q1-050b", "Q2-120", "Q2-731"] {
            let (moment, made) = make_at(&req(line_id, 0), &files, &content, &mut loader)
                .unwrap_or_else(|error| panic!("make_at without hints failed for {line_id}: {error}"));
            let resolved = resolve(&moment, &files, &content, &mut loader, ResolveOptions::default()).expect("resolve");
            assert_eq!(resolved.hash, made.hash, "{line_id}");
        }
    }

    #[test]
    fn ten_more_words_in_q2_010_still_opens_q2_310_and_reports_way() {
        let (files, content) = load_repo_content();
        let mut loader = |name: &str| load_repo_scenario(name, &content);
        let (moment, made) = make_at(&req("Q2-310", 0), &files, &content, &mut loader).expect("make Q2-310");
        let short = moment.to_short();

        // Add ten more words to Q2-010 in memory.
        let mut edited_files = files.clone();
        let q2_key = "quests/q2_the_goat_on_the_roof.toml";
        let q2_text = edited_files.get_mut(q2_key).expect("q2 file");
        let needle = r#"says = "Stop there. Don't lean on anything.""#;
        let replacement = r#"says = "Stop right there by the yard. Please do not lean on anything at all today.""#;
        assert!(q2_text.contains(needle));
        *q2_text = q2_text.replacen(needle, replacement, 1);
        let edited_content = Content::load(&edited_files).expect("edited content");
        let mut edited_loader = |name: &str| load_repo_scenario(name, &edited_content);

        // 1. Full moment with snapshot still resolves cleanly via Snapshot (and notes content drift).
        let snap_res = resolve(&moment, &edited_files, &edited_content, &mut edited_loader, ResolveOptions::default())
            .expect("snapshot still opens after Q2-010 edit");
        assert_eq!(snap_res.way, Way::Snapshot);
        assert!(snap_res.notes.iter().any(|n| n.contains("content changed")), "{:?}", snap_res.notes);
        assert_eq!(snap_res.scenario.state.scene.as_ref().map(|p| p.at.as_str()), Some("Q2-310"));

        // 2. With --from-start (or short form without snapshot), from_start is skipped because content changed
        // and Anchor cleanly reaches Q2-310 despite the ~200-tick shift.
        let short_moment = Moment::from_short(&short).expect("short");
        let anchor_res =
            resolve(&short_moment, &edited_files, &edited_content, &mut edited_loader, ResolveOptions::default())
                .expect("short moment opens via Anchor after Q2-010 edit");
        assert_eq!(anchor_res.way, Way::Anchor);
        assert_eq!(anchor_res.scenario.state.scene.as_ref().map(|p| p.at.as_str()), Some("Q2-310"));
        assert_ne!(anchor_res.scenario.state.tick, made.scenario.state.tick, "10 words must shift Q2-310's tick");

        let from_start_res = resolve(
            &moment,
            &edited_files,
            &edited_content,
            &mut edited_loader,
            ResolveOptions { prefer_from_start: true, lead_ticks: LEAD_IN_TICKS },
        )
        .expect("prefer_from_start falls through cleanly after content edit");
        assert!(from_start_res.notes.iter().any(|n| n.contains("from_start skipped")), "{:?}", from_start_res.notes);
    }

    #[test]
    fn removed_line_falls_back_to_scene_and_says_so() {
        let (files, content) = load_repo_content();
        let mut loader = |name: &str| load_repo_scenario(name, &content);
        let (moment, _) = make_at(&req("Q2-310", 0), &files, &content, &mut loader).expect("make Q2-310");

        // Remove Q2-310 from q2_the_parcel in memory.
        let mut edited_files = files.clone();
        let q2_key = "quests/q2_the_goat_on_the_roof.toml";
        let q2_text = edited_files.get_mut(q2_key).expect("q2 file");
        let line_row = "  { line = \"Q2-310\", who = \"mum\", says = \"You can have what he leaves.\" },\n";
        assert!(q2_text.contains(line_row));
        *q2_text = q2_text.replacen(line_row, "", 1);
        let edited_content = Content::load(&edited_files).expect("edited content without Q2-310");
        let mut edited_loader = |name: &str| load_repo_scenario(name, &edited_content);

        let res = resolve(&moment, &edited_files, &edited_content, &mut edited_loader, ResolveOptions::default())
            .expect("removed line must fall back to scene");
        assert_eq!(res.way, Way::Scene);
        assert_eq!(res.scenario.state.scene.as_ref().map(|p| p.scene.as_str()), Some("q2_the_parcel"));
        assert!(res.notes.iter().any(|n| n.contains("Q2-310") && n.contains("no longer exists")), "{:?}", res.notes);
        assert!(res.notes.iter().any(|n| n.contains("q2_the_parcel")), "{:?}", res.notes);
    }

    #[test]
    fn same_moment_resolves_deterministically_via_snapshot_and_from_start() {
        let (files, content) = load_repo_content();
        let mut loader = |name: &str| load_repo_scenario(name, &content);
        let (moment, made) = make_at(&req("Q2-310", 84), &files, &content, &mut loader).expect("make Q2-310+84");

        let a = resolve(&moment, &files, &content, &mut loader, ResolveOptions::default()).expect("first");
        let b = resolve(&moment, &files, &content, &mut loader, ResolveOptions::default()).expect("second");
        let c = resolve(
            &moment,
            &files,
            &content,
            &mut loader,
            ResolveOptions { prefer_from_start: true, lead_ticks: LEAD_IN_TICKS },
        )
        .expect("from start");

        assert_eq!(a.way, Way::Snapshot);
        assert_eq!(b.way, Way::Snapshot);
        assert_eq!(c.way, Way::FromStart);
        assert_eq!(a.hash, made.hash);
        assert_eq!(b.hash, made.hash);
        assert_eq!(c.hash, made.hash);
    }
}
