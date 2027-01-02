//! Plays the story, to see how it goes for somebody who is really there.

use std::sync::Mutex;
use std::thread;

use rpg_core::autoplay::{Player, Style};
use rpg_core::{Action, Content, Event, HERO, Scenario, State, TICKS_PER_SECOND, Vec3, ticks};

/// How long the automatic player gets, in seconds of the game.
const PATIENCE: f64 = 1800.0;

/// The scenario where the whole story starts.
pub const BEGINNING: &str = "quest1-start";

/// How long he can go with nothing in reach before he is bored, in seconds.
const BORED: f64 = 15.0;

/// A stretch of a game with nothing in reach.
#[derive(Clone, Debug, Default)]
pub struct Empty {
    /// How long it was.
    pub ticks: u64,
    /// When it was over, and where the boy was by then.
    until: u64,
    near: String,
}

impl Empty {
    /// How long, from when, and up to where.
    #[must_use]
    pub fn words(&self, content: &Content) -> String {
        let (long, from) = (seconds(self.ticks), seconds(self.until - self.ticks));

        format!("for {long:.1} s, from {from:.1} s, up to {}", content.name(&self.near))
    }
}

/// How a game went, apart from the story.
#[derive(Clone, Debug)]
pub struct Played {
    /// Whether he got to the end.
    pub finished: bool,
    /// How many ticks he could only look.
    pub held: u64,
    /// The longest he had to stay in one place.
    pub longest: u64,
    /// The longest he had nothing to touch.
    pub empty: Empty,
}

#[derive(Clone, Default)]
struct BestEmpty {
    ticks: u64,
    until: u64,
    place: String,
    at: Option<Vec3>,
}

impl BestEmpty {
    fn record(&mut self, ticks: u64, state: &State) {
        self.ticks = ticks;
        self.until = state.tick;
        if self.place != state.place {
            self.place.clone_from(&state.place);
        }
        self.at = state.cast.get(HERO).map(|hero| hero.at);
    }

    fn finish(&self, content: &Content) -> Empty {
        let near = self
            .at
            .filter(|_| content.cast.contains_key(HERO))
            .and_then(|from| nearest_spot_id(content, &self.place, from))
            .unwrap_or_default();
        Empty { ticks: self.ticks, until: self.until, near }
    }
}

fn nearest_spot_id(content: &Content, place: &str, from: Vec3) -> Option<String> {
    let spots = content.places.get(place)?.spots.iter();
    let (id, _) = spots.min_by(|(_, one), (_, other)| from.distance(one.at).total_cmp(&from.distance(other.at)))?;
    Some(id.clone())
}

/// Plays until the story is finished, or for as long as anybody would.
pub fn play(content: &Content, scenario: &mut Scenario, player: &Player) -> Played {
    let last = scenario.state.tick + u64::from(ticks(PATIENCE));
    let (mut held, mut longest, mut now) = (0, 0, 0);
    let (mut best, mut nothing) = (BestEmpty::default(), 0);

    while !Player::is_finished(&scenario.state) && scenario.state.tick < last {
        let action = player.decide(&scenario.state, content);
        scenario.step(content, action.as_ref());

        now = if scenario.state.is_held(content) { now + 1 } else { 0 };
        held += u64::from(now > 0);
        longest = longest.max(now);
        nothing = if scenario.state.has_something_to_do(content) { 0 } else { nothing + 1 };

        if nothing > best.ticks {
            best.record(nothing, &scenario.state);
        }
    }

    Played { finished: Player::is_finished(&scenario.state), held, longest, empty: best.finish(content) }
}

#[derive(Clone)]
struct BoredomScan {
    best: BestEmpty,
    best_at_anchor: BestEmpty,
    scanning: bool,
    nothing: u64,
    anchor_state: State,
    anchor_actions: Vec<(u64, Action)>,
}

impl BoredomScan {
    fn new(start: &State) -> Self {
        Self::from_checkpoint(start, BestEmpty::default())
    }

    fn from_checkpoint(start: &State, best: BestEmpty) -> Self {
        Self {
            best: best.clone(),
            best_at_anchor: best,
            scanning: false,
            nothing: 0,
            anchor_state: start.clone(),
            anchor_actions: Vec::new(),
        }
    }

    fn step_one(
        &mut self,
        state: &mut State,
        content: &Content,
        action: Option<&Action>,
        probe_stride: u64,
        watch_line: Option<&str>,
    ) -> bool {
        if self.scanning {
            let events = state.step(content, action.map_or(&[], std::slice::from_ref));
            let hit =
                watch_line.is_some_and(|id| events.iter().any(|e| matches!(e, Event::Said { line, .. } if line == id)));
            if state.has_something_to_do(content) {
                self.nothing = 0;
                self.scanning = false;
                if !hit {
                    self.anchor_state = state.clone();
                    self.best_at_anchor = self.best.clone();
                    self.anchor_actions.clear();
                }
            } else {
                self.nothing += 1;
                if self.nothing > self.best.ticks {
                    self.best.record(self.nothing, state);
                }
            }
            return hit;
        }

        let tick = state.tick;
        if let Some(act) = action {
            self.anchor_actions.push((tick, act.clone()));
        }
        let events = state.step(content, action.map_or(&[], std::slice::from_ref));
        let hit =
            watch_line.is_some_and(|id| events.iter().any(|e| matches!(e, Event::Said { line, .. } if line == id)));

        // Any boredom stretch > `probe_stride` ticks must cross a probe tick `anchor + probe_stride`.
        // If `has_something_to_do` is true at both `anchor` and `anchor + probe_stride`, no stretch
        // inside the open interval can exceed `probe_stride - 1` ticks.
        if !hit && state.tick - self.anchor_state.tick >= probe_stride {
            if state.has_something_to_do(content) {
                self.anchor_state = state.clone();
                self.best_at_anchor = self.best.clone();
                self.anchor_actions.clear();
            } else {
                // Rewind to `anchor_state` (where `nothing == 0`) and scan every tick of the window.
                let mut replay = self.anchor_state.clone();
                let mut action_idx = 0;
                let mut nothing = 0_u64;
                while replay.tick < state.tick {
                    let t = replay.tick;
                    let act = self.anchor_actions.get(action_idx).filter(|(at, _)| *at == t).map(|(_, act)| {
                        action_idx += 1;
                        act
                    });
                    let _ = replay.step(content, act.map_or(&[], std::slice::from_ref));
                    if replay.has_something_to_do(content) {
                        nothing = 0;
                    } else {
                        nothing += 1;
                        if nothing > self.best.ticks {
                            self.best.record(nothing, &replay);
                        }
                    }
                }
                self.nothing = nothing;
                self.scanning = true;
                self.anchor_actions.clear();
            }
        }
        hit
    }
}

struct GroupResult {
    empty: Empty,
    pre_hit: Option<(State, BestEmpty)>,
}

#[expect(clippy::too_many_arguments, reason = "internal recursive choice-tree runner")]
fn run_group<'a>(
    scope: &'a thread::Scope<'a, '_>,
    content: &'a Content,
    players: &'a [Player],
    group: Vec<usize>,
    mut state: State,
    last: u64,
    probe_stride: u64,
    watch_line: Option<&'a str>,
    mut pre_hit: Option<(State, BestEmpty)>,
    mut scan: BoredomScan,
    results: &'a Mutex<Vec<Option<GroupResult>>>,
) {
    let step = |state: &mut State,
                action: Option<&Action>,
                scan: &mut BoredomScan,
                pre_hit: &mut Option<(State, BestEmpty)>| {
        let watch = if pre_hit.is_none() { watch_line } else { None };
        let hit = scan.step_one(state, content, action, probe_stride, watch);
        if hit && pre_hit.is_none() {
            *pre_hit = Some((scan.anchor_state.clone(), scan.best_at_anchor.clone()));
        }
    };

    while !Player::is_finished(&state) && state.tick < last {
        if group.len() == 1 || state.scene.is_none() {
            // `Player::decide` only inspects `picks` during a scene choice, so players
            // sharing a `Style` agree on every tick outside scenes.
            let action = players[group[0]].decide(&state, content);
            step(&mut state, action.as_ref(), &mut scan, &mut pre_hit);
            continue;
        }

        let first_action = players[group[0]].decide(&state, content);
        let mut buckets: Vec<(Option<Action>, Vec<usize>)> = vec![(first_action, vec![group[0]])];
        for &idx in &group[1..] {
            let action = players[idx].decide(&state, content);
            if let Some((_, members)) = buckets.iter_mut().find(|(act, _)| *act == action) {
                members.push(idx);
            } else {
                buckets.push((action, vec![idx]));
            }
        }

        if buckets.len() == 1 {
            let (action, _) = buckets.pop().expect("one bucket");
            step(&mut state, action.as_ref(), &mut scan, &mut pre_hit);
            continue;
        }

        let mut iter = buckets.into_iter();
        let (first_action, first_members) = iter.next().expect("at least two buckets");
        for (action, members) in iter {
            let mut branch_state = state.clone();
            let mut branch_scan = scan.clone();
            let mut branch_pre_hit = pre_hit.clone();
            step(&mut branch_state, action.as_ref(), &mut branch_scan, &mut branch_pre_hit);
            scope.spawn(move || {
                run_group(
                    scope,
                    content,
                    players,
                    members,
                    branch_state,
                    last,
                    probe_stride,
                    watch_line,
                    branch_pre_hit,
                    branch_scan,
                    results,
                );
            });
        }

        step(&mut state, first_action.as_ref(), &mut scan, &mut pre_hit);
        run_group(
            scope,
            content,
            players,
            first_members,
            state,
            last,
            probe_stride,
            watch_line,
            pre_hit,
            scan,
            results,
        );
        return;
    }

    let empty = scan.best.finish(content);
    let mut out = results.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    for idx in group {
        out[idx] = Some(GroupResult { empty: empty.clone(), pre_hit: pre_hit.clone() });
    }
}

fn format_problem(player: &Player, empty: &Empty, content: &Content) -> String {
    format!("a {} player has nothing in reach {}. {BORED} s is the most", style(player), empty.words(content))
}

fn run_all_players(
    content: &Content,
    start: &Scenario,
    players: &[Player],
    watch_line: Option<&str>,
) -> Vec<GroupResult> {
    let last = start.state.tick + u64::from(ticks(PATIENCE));
    let probe_stride = u64::from(ticks(BORED));
    let results: Mutex<Vec<Option<GroupResult>>> = Mutex::new((0..players.len()).map(|_| None).collect());

    // Group players by `Style` so identical prefixes up to each choice point are simulated once.
    let mut by_style: [Vec<usize>; 4] = Default::default();
    for (idx, player) in players.iter().enumerate() {
        let slot = match player.style {
            Style::Careful => 0,
            Style::Curious => 1,
            Style::Hasty => 2,
            Style::Clumsy => 3,
        };
        by_style[slot].push(idx);
    }

    thread::scope(|scope| {
        for group in by_style {
            if group.is_empty() {
                continue;
            }
            let state = start.state.clone();
            let scan = BoredomScan::new(&state);
            let results = &results;
            scope.spawn(move || {
                run_group(scope, content, players, group, state, last, probe_stride, watch_line, None, scan, results);
            });
        }
    });

    results.into_inner().unwrap_or_else(std::sync::PoisonError::into_inner).into_iter().flatten().collect()
}

/// Every stretch of the story that is too long with nothing in reach. Whoever
/// touches nothing on the way has to pass all of it, and so does whoever has
/// already touched everything.
///
/// The players don't wait for each other: one game takes seconds.
#[must_use]
pub fn find_boredom(content: &Content, start: &Scenario) -> Vec<String> {
    let players = Player::all(content);
    let results = run_all_players(content, start, &players, None);
    let bored_ticks = u64::from(ticks(BORED));

    let mut problems: Vec<String> = players
        .iter()
        .zip(results)
        .filter(|(_, res)| res.empty.ticks > bored_ticks)
        .map(|(player, res)| format_problem(player, &res.empty, content))
        .collect();

    problems.dedup();
    problems
}

/// Finds boredom problems newly introduced by changing a single spoken line `edited_line`.
///
/// Because `baseline` and `edited` are identical until `edited_line` is first spoken, any player
/// that never speaks `edited_line` has identical boredom in both, and any failing style only
/// needs its baseline replayed from the pre-hit checkpoint rather than tick 0.
pub(crate) fn find_new_boredom_for_line_edit(
    baseline: &Content,
    edited: &Content,
    start: &Scenario,
    edited_line: &str,
) -> Vec<String> {
    let players = Player::all(edited);
    let edited_results = run_all_players(edited, start, &players, Some(edited_line));
    let bored_ticks = u64::from(ticks(BORED));

    let mut problems: Vec<String> = Vec::new();
    let mut failing_styles = [false; 4];
    for (player, res) in players.iter().zip(&edited_results) {
        if res.empty.ticks > bored_ticks {
            problems.push(format_problem(player, &res.empty, edited));
            let slot = match player.style {
                Style::Careful => 0,
                Style::Curious => 1,
                Style::Hasty => 2,
                Style::Clumsy => 3,
            };
            failing_styles[slot] = true;
        }
    }
    problems.dedup();
    if problems.is_empty() {
        return problems;
    }

    // Only replay the baseline for players of styles that failed, starting from their pre-hit checkpoint.
    let last = start.state.tick + u64::from(ticks(PATIENCE));
    let probe_stride = u64::from(ticks(BORED));
    let before_results: Mutex<Vec<Option<GroupResult>>> = Mutex::new((0..players.len()).map(|_| None).collect());

    thread::scope(|scope| {
        for (idx, (player, res)) in players.iter().zip(&edited_results).enumerate() {
            let slot = match player.style {
                Style::Careful => 0,
                Style::Curious => 1,
                Style::Hasty => 2,
                Style::Clumsy => 3,
            };
            if !failing_styles[slot] {
                continue;
            }
            let Some((pre_state, pre_best)) = res.pre_hit.clone() else {
                // Player never reached `edited_line`, so baseline result is identical to edited result.
                let mut out = before_results.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                out[idx] = Some(GroupResult { empty: res.empty.clone(), pre_hit: None });
                continue;
            };
            let scan = BoredomScan::from_checkpoint(&pre_state, pre_best);
            let players_ref = &players;
            let out_ref = &before_results;
            scope.spawn(move || {
                run_group(
                    scope,
                    baseline,
                    players_ref,
                    vec![idx],
                    pre_state,
                    last,
                    probe_stride,
                    None,
                    None,
                    scan,
                    out_ref,
                );
            });
        }
    });

    let before_slots = before_results.into_inner().unwrap_or_else(std::sync::PoisonError::into_inner);
    let mut before_problems: Vec<String> = players
        .iter()
        .zip(before_slots)
        .filter_map(|(player, slot)| {
            slot.filter(|res| res.empty.ticks > bored_ticks).map(|res| format_problem(player, &res.empty, baseline))
        })
        .collect();
    before_problems.dedup();

    problems.retain(|problem| !before_problems.contains(problem));
    problems
}

/// What to call the way somebody plays.
#[must_use]
pub fn style(player: &Player) -> &'static str {
    match player.style {
        Style::Careful => "careful",
        Style::Curious => "curious",
        Style::Hasty => "hasty",
        Style::Clumsy => "clumsy",
    }
}

fn seconds(ticks: u64) -> f64 {
    ticks as f64 / f64::from(TICKS_PER_SECOND)
}
