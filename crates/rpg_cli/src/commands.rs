//! What each command does.

use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use rpg_core::autoplay::{Player, Style};
use rpg_core::{Action, Condition, Content, Event, HERO, Happened, Recording, Scenario, TICKS_PER_SECOND, ticks};
use rpg_script::{BEGINNING, Empty, Library, Lines, Played, Prologue, find_boredom, play, read_text, style};
use serde_json::{Value, json};

use crate::{Command, Out, Span, files, map, mark, models, moment, script, words};

/// What a command found out.
pub(crate) struct Answer {
    /// The exit code, as a question answered yes or no.
    pub(crate) yes: bool,
    pub(crate) json: Value,
    pub(crate) text: String,
}

impl Answer {
    fn yes(json: Value, text: impl Into<String>) -> Self {
        Self { yes: true, json, text: text.into() }
    }
}

pub(crate) fn run(command: Command, folder: Option<PathBuf>) -> Result<Answer, String> {
    // Broken content is the answer to `check`, and a failure for the rest.
    if let Command::Check { scenarios } = command {
        return check(folder, scenarios);
    }

    let library = Library::open(folder)?;
    let content = &library.content;

    match command {
        Command::Check { .. } => unreachable!("answered above"),
        Command::List => list(&library),
        Command::Start { scenario, file, seed } => start(&library, &scenario, &file, seed),
        Command::Step { file, span, out } => {
            if span.ticks.is_none() && span.seconds.is_none() && span.until.is_empty() {
                return Err("say how long: --ticks, --seconds or --until".to_owned());
            }

            advance(&library, &file, None, &span, &out)
        }
        Command::Act { file, action, span, out } => {
            let action = action.join(" ").parse()?;

            advance(&library, &file, Some(action), &span, &out)
        }
        Command::Inspect { file, who } => inspect(content, &library.read(&file)?, who.as_deref()),
        Command::Events { file, since } => Ok(events(content, &library.read_file(&file)?, since)),
        Command::Map { file, around, metres } => draw(content, &library.read(&file)?, around.as_deref(), metres),
        Command::Record { file } => {
            let json = json!(library.read_file(&file)?.recording());

            Ok(Answer::yes(json.clone(), format!("{json:#}")))
        }
        Command::Replay { scenario, recording, out } => replay(&library, &scenario, &recording, out.as_deref()),
        Command::Assert { file, conditions } => assert(content, &library.read(&file)?, &conditions),
        Command::Hash { file } => {
            let hash = library.read(&file)?.state.hash();

            Ok(Answer::yes(json!({ "hash": hash }), hash))
        }
        Command::Autoplay { scenario, all: true, mark, .. } => {
            autoplay_all(&library, &library.read(&scenario)?, mark.then_some(&scenario))
        }
        Command::Autoplay { scenario, pick, hasty, curious, clumsy, out, mark, .. } => {
            let style = match (hasty, curious, clumsy) {
                (true, ..) => Style::Hasty,
                (_, true, _) => Style::Curious,
                (.., true) => Style::Clumsy,
                _ => Style::Careful,
            };
            let player = Player { picks: pick.into_iter().collect(), style };

            autoplay(&library, library.read(&scenario)?, &player, out.as_deref(), mark.then_some(&scenario))
        }
        Command::Verbs => Ok(Answer::yes(json!(content.doings()), words::doings(content))),
        Command::Script { command } => script::run(command, &library),
        Command::Bench => bench(content, &library.read("quest1-start")?),
        Command::Moment { command } => moment::run(&library, command),
        Command::Mark { command } => mark::run(&library, command),
    }
}

fn list(library: &Library) -> Result<Answer, String> {
    let mut json = Vec::new();
    let mut text = Vec::new();

    for (name, path) in library.scenarios()? {
        let scenario = library.read_file(&path)?;
        text.push(format!("{name}\n    {}. {}", scenario.title, scenario.about));
        json.push(json!({ "name": name, "title": scenario.title, "about": scenario.about }));
    }

    Ok(Answer::yes(json!(json), text.join("\n")))
}

fn check(folder: Option<PathBuf>, scenarios: Vec<String>) -> Result<Answer, String> {
    let library = match Library::open(folder) {
        Ok(library) => library,
        Err(problems) => return Ok(checked(&[], &[problems], &[])),
    };
    let is_everything = scenarios.is_empty();
    let names = if is_everything { library.scenarios()?.into_keys().collect() } else { scenarios };
    let mut problems: Vec<String> = names.iter().filter_map(|name| library.read(name).err()).collect();
    let mut notes = Vec::new();

    if is_everything && problems.is_empty() {
        let unnoticed = library.content.unnoticed().into_iter();
        let unshown = library.content.unshown().into_iter();

        problems = models::check(&library);
        problems.extend(find_boredom(&library.content, &library.read(BEGINNING)?));
        problems.extend(unshown.map(|(id, how)| {
            format!("nobody can draw {id} when it is \"{how}\". Say what that looks like under its `shows`")
        }));
        problems.extend(unnoticed.map(|id| format!("nothing ever notices {id}. Let something ask `did hero {id} 1`")));

        match Prologue::read(&library.folder) {
            Ok(page) => problems.extend(page.problems(&library.content)),
            Err(problem) => problems.push(problem),
        }

        match Lines::read(&library.folder) {
            Ok(lines) => {
                problems.extend(lines.problems(&library.content));
                notes = lines.notes(&library.content);
            }
            Err(problem) => problems.push(problem),
        }
    }

    Ok(checked(&names, &problems, &notes))
}

/// Whether there are any problems. Notes are only worth knowing.
fn checked(scenarios: &[String], problems: &[String], notes: &[String]) -> Answer {
    let verdict = if problems.is_empty() {
        format!("The content and {} scenarios are good: {}", scenarios.len(), scenarios.join(", "))
    } else {
        problems.join("\n")
    };
    let notes_too = notes.iter().map(|note| format!("Note: {note}"));

    Answer {
        yes: problems.is_empty(),
        json: json!({ "ok": problems.is_empty(), "scenarios": scenarios, "problems": problems, "notes": notes }),
        text: std::iter::once(verdict).chain(notes_too).collect::<Vec<_>>().join("\n"),
    }
}

fn start(library: &Library, name: &str, file: &Path, seed: Option<u64>) -> Result<Answer, String> {
    let mut scenario = library.read(name)?;
    scenario.history = rpg_core::History::default();
    scenario.state.seed = seed.unwrap_or(scenario.state.seed);
    files::write(file, &scenario)?;

    let view = scenario.state.view(&library.content);
    let text =
        format!("{}\n{}\n\n{}", scenario.title, scenario.about, words::moment(&library.content, &scenario.state));

    Ok(Answer::yes(json!({ "file": file, "title": scenario.title, "view": view }), text))
}

/// `step` and `act`: one action at most, and then some time.
fn advance(library: &Library, file: &Path, action: Option<Action>, span: &Span, out: &Out) -> Result<Answer, String> {
    let content = &library.content;
    let mut scenario = library.read_file(file)?;
    let before = scenario.history.events.len();

    for condition in &span.until {
        condition.check(content)?;
    }

    let is_there = |scenario: &Scenario| span.until.iter().all(|condition| condition.holds(&scenario.state, content));
    let limit = match (span.ticks, span.seconds) {
        (Some(ticks), _) => ticks,
        (_, Some(seconds)) => ticks(seconds),
        _ if span.until.is_empty() => 1,
        _ => ticks(out.limit),
    };
    let began = scenario.state.tick;
    let passed = |scenario: &Scenario| scenario.state.tick - began;

    if let Some(action) = &action {
        let events = scenario.act(content, action);

        if let Some(Event::Refused { action, why }) = events.first() {
            return Ok(Answer {
                yes: false,
                json: json!({ "refused": { "action": action, "why": why }, "view": library.read_file(file)?.state.view(content) }),
                text: format!("Cannot \"{action}\": {why}. Nothing has changed."),
            });
        }
    }

    while passed(&scenario) < u64::from(limit) && (span.until.is_empty() || !is_there(&scenario)) {
        scenario.step(content, None);
    }

    let reached = (!span.until.is_empty()).then(|| is_there(&scenario));
    let target = out.out.as_deref().unwrap_or(file);
    files::write(target, &scenario)?;

    let new = &scenario.history.events[before..];
    let mut text = words::events(content, new);
    text.push(words::moment(content, &scenario.state));

    if reached == Some(false) {
        text.push(format!("Gave up after {:.1} s. --limit waits longer.", seconds(passed(&scenario))));
    }

    Ok(Answer {
        yes: reached != Some(false),
        json: json!({
            "file": target,
            "ticks_passed": passed(&scenario),
            "reached": reached,
            "events": new,
            "view": scenario.state.view(content),
        }),
        text: text.join("\n"),
    })
}

fn inspect(content: &Content, scenario: &Scenario, who: Option<&str>) -> Result<Answer, String> {
    let state = &scenario.state;

    let Some(who) = who else {
        let people = state.cast.keys().filter_map(|who| state.view_person(content, who));
        let people: Vec<String> = people.map(|person| words::person(content, &person)).collect();
        let text = format!("{}\n\n{}", words::moment(content, state), people.join("\n\n"));

        return Ok(Answer::yes(json!({ "view": state.view(content), "state": state }), text));
    };

    let person = state.view_person(content, who).ok_or_else(|| {
        let known: Vec<&str> = state.cast.keys().map(String::as_str).collect();

        format!("nobody here is called \"{who}\". There are: {}", known.join(", "))
    })?;

    Ok(Answer::yes(json!({ "view": person, "state": state.cast[who] }), words::person(content, &person)))
}

fn events(content: &Content, scenario: &Scenario, since: f64) -> Answer {
    let first = u64::from(ticks(since));
    let chosen: Vec<Happened> = scenario.history.events.iter().filter(|event| event.tick >= first).cloned().collect();

    Answer::yes(json!(chosen), words::events(content, &chosen).join("\n"))
}

fn draw(content: &Content, scenario: &Scenario, around: Option<&str>, metres: f64) -> Result<Answer, String> {
    let state = &scenario.state;
    let window = match around {
        Some(_) if !(1.0..=1000.0).contains(&metres) => return Err("--metres is from 1 to 1000".to_owned()),
        Some(id) => {
            Some((state.locate(content, id).ok_or_else(|| format!("nothing here is called \"{id}\""))?, metres))
        }
        None => None,
    };
    let text = map::draw(state, content, window);

    Ok(Answer::yes(json!({ "map": text.lines().collect::<Vec<_>>() }), text))
}

fn replay(library: &Library, name: &str, file: &Path, out: Option<&Path>) -> Result<Answer, String> {
    let content = &library.content;
    let recording: Recording =
        serde_json::from_str(&read_text(file)?).map_err(|error| format!("{}: {error}", file.display()))?;
    let mut scenario = library.read(name)?;
    scenario.history = rpg_core::History::default();

    if let Err(why) = scenario.replay(content, &recording) {
        let why = format!("{}: {why}", file.display());

        return Ok(Answer { yes: false, json: json!({ "ok": false, "problem": why }), text: why });
    }

    if let Some(out) = out {
        files::write(out, &scenario)?;
    }

    let view = scenario.state.view(content);
    let text = format!(
        "Replayed {} actions, up to {:.1} s.\n{}\nHash {}",
        recording.actions.len(),
        seconds(scenario.state.tick),
        words::moment(content, &scenario.state),
        view.hash
    );

    Ok(Answer::yes(json!({ "ok": true, "hash": view.hash, "view": view }), text))
}

fn assert(content: &Content, scenario: &Scenario, conditions: &[Condition]) -> Result<Answer, String> {
    let mut json = Vec::new();
    let mut text = Vec::new();
    let mut yes = true;

    for condition in conditions {
        condition.check(content)?;

        let holds = condition.holds(&scenario.state, content);
        yes &= holds;
        text.push(format!("{} {condition}", if holds { "yes" } else { "NO " }));
        json.push(json!({ "condition": condition.to_string(), "holds": holds }));
    }

    Ok(Answer { yes, json: json!({ "ok": yes, "conditions": json }), text: text.join("\n") })
}

/// Leaves a mark where a player was stuck. `name` is what he started from.
fn mark_stuck(
    library: &Library,
    start: &Scenario,
    stuck: &Scenario,
    name: &str,
    player: &Player,
) -> Result<String, String> {
    // Somebody's saved game says nothing to anybody else, and its name could
    // say too much.
    let is_shipped = library.scenarios()?.contains_key(name);
    let mut command = format!("rpg autoplay {}", if is_shipped { name } else { "<a saved game>" });
    player.picks.iter().for_each(|pick| command.push_str(&format!(" --pick {pick}")));

    match player.style {
        Style::Careful => {}
        Style::Curious => command.push_str(" --curious"),
        Style::Hasty => command.push_str(" --hasty"),
        Style::Clumsy => command.push_str(" --clumsy"),
    }

    let said = words::events(&library.content, &stuck.history.events);
    let said = said[said.len().saturating_sub(5)..].to_vec();
    let start = (is_shipped && start.state.tick == 0).then_some(name);
    let mark = mark::stuck(library, stuck, start, command, said)?;

    Ok(mark.id.to_string())
}

fn autoplay(
    library: &Library,
    mut scenario: Scenario,
    player: &Player,
    out: Option<&Path>,
    mark: Option<&String>,
) -> Result<Answer, String> {
    let content = &library.content;
    let options: Vec<&str> = content.choices().into_iter().flat_map(|(_, options)| options).collect();

    if let Some(unknown) = player.picks.iter().find(|pick| !options.contains(&pick.as_str())) {
        return Err(format!("\"{unknown}\" is not an option anywhere. There are: {}", options.join(", ")));
    }

    let before = scenario.history.events.len();
    let start = scenario.clone();
    let finished = play(content, &mut scenario, player).finished;
    let mark =
        mark.filter(|_| !finished).map(|name| mark_stuck(library, &start, &scenario, name, player)).transpose()?;

    if let Some(out) = out {
        files::write(out, &scenario)?;
    }

    let new = &scenario.history.events[before..];
    let hash = scenario.state.hash();
    let mut text = words::events(content, new);
    text.push(format!(
        "{} at {:.1} s. Hash {hash}",
        if finished { "Finished" } else { "NOT finished" },
        seconds(scenario.state.tick)
    ));
    text.extend(mark.iter().map(|id| format!("Marked: {id}")));

    Ok(Answer {
        yes: finished,
        json: json!({
            "finished": finished,
            "tick": scenario.state.tick,
            "hash": hash,
            "events": new,
            "mark": mark,
        }),
        text: text.join("\n"),
    })
}

fn autoplay_all(library: &Library, start: &Scenario, mark: Option<&String>) -> Result<Answer, String> {
    let content = &library.content;
    let mut yes = true;
    let mut runs = Vec::new();
    let mut text = Vec::new();
    let mut emptiest = (Empty::default(), "careful");
    let mut unsaid: Vec<&str> = content.lines().map(|line| line.id.as_str()).collect();
    let doings = content.doings();
    let mut undone: Vec<&str> = doings.iter().map(|doing| doing.id).collect();
    let mut uncopied: Vec<&str> = doings.iter().filter(|doing| doing.copied.is_some()).map(|doing| doing.id).collect();

    for player in Player::all(content) {
        let mut scenario = start.clone();
        let Played { finished, held, longest, empty } = play(content, &mut scenario, &player);
        let hash = scenario.state.hash();
        let style = style(&player);
        let said: Vec<&str> = scenario.history.events.iter().filter_map(line_said).collect();
        let picks: Vec<&str> = player.picks.iter().map(String::as_str).collect();

        unsaid.retain(|line| !said.contains(line));
        undone.retain(|id| !scenario.state.hero().did.contains_key(*id));
        uncopied
            .retain(|id| !scenario.state.cast.iter().any(|(who, person)| who != HERO && person.did.contains_key(*id)));
        yes &= finished;
        let mark =
            mark.filter(|_| !finished).map(|name| mark_stuck(library, start, &scenario, name, &player)).transpose()?;
        text.push(format!(
            "{:<12} {style:<8} {:>6.1} s  {:>3} lines  held {:>5.1} s, {:>4.1} s at most  nothing in reach {:>4.1} s at most  {hash}  {}",
            if finished { "finished" } else { "NOT finished" },
            seconds(scenario.state.tick),
            said.len(),
            seconds(held),
            seconds(longest),
            seconds(empty.ticks),
            picks.join(" "),
        ));
        text.extend(mark.iter().map(|id| format!("             marked: {id}")));
        emptiest = if empty.ticks > emptiest.0.ticks { (empty.clone(), style) } else { emptiest };
        runs.push(json!({
            "picks": picks,
            "style": style,
            "finished": finished,
            "tick": scenario.state.tick,
            "lines": said.len(),
            "held_seconds": seconds(held),
            "longest_held_seconds": seconds(longest),
            "longest_empty_seconds": seconds(empty.ticks),
            "hash": hash,
            "mark": mark,
        }));
    }

    let missing = |what: &str, missing: &[&str]| match missing {
        [] => format!("Everything was {what} in at least one of these."),
        missing => format!("Never {what}: {}", missing.join(", ")),
    };

    text.extend([missing("said", &unsaid), missing("done", &undone), missing("copied", &uncopied)]);
    text.push(format!(
        "The longest with nothing in reach: {}, for a {} player.",
        emptiest.0.words(content),
        emptiest.1
    ));

    Ok(Answer {
        yes,
        json: json!({ "finished": yes, "runs": runs, "never_said": unsaid, "never_done": undone, "never_copied": uncopied }),
        text: text.join("\n"),
    })
}

fn line_said(happened: &Happened) -> Option<&str> {
    match &happened.event {
        Event::Said { line, .. } => Some(line),
        _ => None,
    }
}

/// Plays the whole story over and over for two seconds. Every player has gone
/// through it once by then, so this is the time of the simulation alone, and
/// not of making up his mind.
fn bench(content: &Content, start: &Scenario) -> Result<Answer, String> {
    let mut recordings = Vec::new();

    for player in Player::all(content) {
        let mut scenario = start.clone();
        play(content, &mut scenario, &player);
        recordings.push(scenario.recording());
    }

    let began = Instant::now();
    let mut passed = 0;
    let mut games = 0;

    for recording in recordings.iter().cycle() {
        let mut scenario = start.clone();
        scenario.replay(content, recording)?;
        passed += scenario.state.tick;
        games += 1;

        if began.elapsed() >= Duration::from_secs(2) {
            break;
        }
    }

    let real = began.elapsed().as_secs_f64();
    let simulated = seconds(passed);
    let speed = (simulated / real).round();
    let each = (real * 1e8 / passed as f64).round() / 100.0;
    let build = if cfg!(debug_assertions) { "debug" } else { "release" };

    Ok(Answer::yes(
        json!({
            "build": build,
            "games": games,
            "simulated_seconds": simulated,
            "real_seconds": real,
            "speed": speed,
            "microseconds_per_tick": each,
        }),
        format!(
            "{games} games, {simulated:.0} simulated seconds in {real:.2} real ones: \
             {speed} times real time, {each} microseconds a tick ({build} build)"
        ),
    ))
}

fn seconds(ticks: u64) -> f64 {
    ticks as f64 / f64::from(TICKS_PER_SECOND)
}
