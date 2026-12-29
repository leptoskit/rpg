//! What the content files look like, and how they become [`super::Content`].
//!
//! Mistakes that show in one entry alone are caught here. Names that lead
//! nowhere are caught later, once everything has been read.

use std::collections::BTreeMap;

use serde::Deserialize;

use super::{Obstacle, Patch, Place, Problem, Report, Spot, Step, Thing};
use crate::condition::Condition;
use crate::geometry::Shape;
use crate::scene::{Beat, Choice, Hold, Line, Nudge, Pick, Wait};
use crate::verb::{REACH, Verb};
use crate::{Order, Pace, TimeOfDay, Vec3, ticks};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct PlaceFile {
    name: String,
    size: [f64; 2],
    #[serde(default, rename = "landmark")]
    landmarks: Vec<Spot>,
    #[serde(default, rename = "spot")]
    spots: Vec<Spot>,
    #[serde(default, rename = "path")]
    paths: Vec<PathEntry>,
    #[serde(default, rename = "thing")]
    things: Vec<Thing>,
    #[serde(default, rename = "patch")]
    patches: Vec<PatchEntry>,
    #[serde(default, rename = "obstacle")]
    obstacles: Vec<ObstacleEntry>,
    #[serde(default, rename = "verb")]
    verbs: Vec<VerbEntry>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PathEntry {
    id: String,
    spots: Vec<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PatchEntry {
    id: String,
    name: String,
    gives: String,
    leaves: Vec<[f64; 2]>,
}

/// Something that can be done to something: see [`crate::verb`].
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct VerbEntry {
    id: String,
    on: String,
    verb: String,
    prompt: String,
    #[serde(default)]
    when: Vec<String>,
    #[serde(default = "arm")]
    reach: f64,
    #[serde(default)]
    hold: f64,
    meanwhile: Option<String>,
    becomes: Option<String>,
    #[serde(default)]
    even_held: bool,
    #[serde(default)]
    then: Vec<BeatEntry>,
}

fn arm() -> f64 {
    REACH
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ObstacleEntry {
    name: String,
    #[serde(rename = "box")]
    rectangle: Option<[f64; 4]>,
    circle: Option<[f64; 3]>,
    #[serde(default)]
    water: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct QuestFile {
    pub(super) quest: QuestEntry,
    #[serde(default)]
    pub(super) flags: BTreeMap<String, String>,
    #[serde(default, rename = "verb")]
    pub(super) verbs: Vec<VerbEntry>,
    #[serde(default, rename = "scene")]
    pub(super) scenes: Vec<SceneEntry>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct QuestEntry {
    pub(super) id: String,
    pub(super) title: String,
    pub(super) steps: Vec<Step>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct SceneEntry {
    pub(super) id: String,
    pub(super) when: Vec<String>,
    #[serde(default)]
    pub(super) holds: HoldEntry,
    pub(super) beats: Vec<BeatEntry>,
}

/// `true`, `false`, or somebody to stay near and how near, as in `"mum 2"`.
#[derive(Deserialize)]
#[serde(untagged)]
pub(super) enum HoldEntry {
    Whether(bool),
    Near(String),
}

impl Default for HoldEntry {
    fn default() -> Self {
        Self::Whether(false)
    }
}

impl HoldEntry {
    pub(super) fn read(&self) -> Result<Hold, String> {
        let text = match self {
            Self::Whether(true) => return Ok(Hold::Still),
            Self::Whether(false) => return Ok(Hold::Free),
            Self::Near(text) => text,
        };
        let near = text.split_once(' ').and_then(|(who, metres)| Some((who, metres.trim().parse::<f64>().ok()?)));

        match near {
            Some((who, metres)) if metres > 0.0 && metres.is_finite() => Ok(Hold::Near { who: who.to_owned(), metres }),
            _ => Err(format!(
                "`holds` is true, false, or whom to stay near and how near, such as \"mum 3\". Not \"{text}\""
            )),
        }
    }
}

/// A beat as it is written. The first group of fields says which kind it is,
/// and exactly one of them must be there.
#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub(super) struct BeatEntry {
    line: Option<String>,
    choice: Option<String>,
    wait: Option<String>,
    quest: Option<String>,
    set: Option<String>,
    give: Option<String>,
    take: Option<String>,
    order: Option<String>,
    becomes: Option<String>,
    hear: Option<String>,
    see: Option<String>,
    light: Option<TimeOfDay>,
    holds: Option<HoldEntry>,

    who: Option<String>,
    says: Option<String>,
    how: Option<String>,
    seconds: Option<f64>,
    prompt: Option<String>,
    options: Vec<OptionEntry>,
    until: Vec<String>,
    nudge: Option<NudgeEntry>,
    step: Option<String>,
    on: Option<String>,
    sound: Option<String>,
    sight: Option<String>,
    enters: Option<String>,
    route: Vec<String>,
    pace: Option<Pace>,
    look: Option<String>,
    follow: Option<String>,
    doing: Option<String>,
    why: Option<String>,
}

/// What happens while a wait goes on: see [`Nudge`].
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct NudgeEntry {
    #[serde(default)]
    when: Vec<String>,
    seconds: f64,
    again: Option<f64>,
    turns: Vec<Vec<BeatEntry>>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct OptionEntry {
    #[serde(default)]
    look: Vec<String>,
    id: Option<String>,
    words: Option<String>,
    #[serde(default)]
    beats: Vec<BeatEntry>,
}

/// Reads `[x, y]` or `[x, y, z]`.
pub(super) fn read_point<'de, D: serde::Deserializer<'de>>(from: D) -> Result<Vec3, D::Error> {
    match Vec::<f64>::deserialize(from)?.as_slice() {
        [x, y] => Ok(Vec3::new(*x, *y, 0.0)),
        [x, y, z] => Ok(Vec3::new(*x, *y, *z)),
        _ => Err(serde::de::Error::custom("a position is [x, y] or [x, y, z]")),
    }
}

/// Reads one file, or notes why it cannot be read.
pub(super) fn read<T: serde::de::DeserializeOwned>(file: &str, text: &str, problems: &mut Vec<Problem>) -> Option<T> {
    match toml::from_str(text) {
        Ok(value) => Some(value),
        Err(error) => {
            let problem = error.to_string().trim_end().to_owned();
            problems.push(Problem { file: file.to_owned(), at: None, problem });
            None
        }
    }
}

pub(super) fn read_conditions(at: &str, when: &[String], report: &mut Report<'_>) -> Vec<Condition> {
    let mut conditions = Vec::new();

    for text in when {
        match text.parse() {
            Ok(condition) => conditions.push(condition),
            Err(problem) => report.add(at, problem),
        }
    }

    conditions
}

/// The map, and whatever can be done to the things on it.
pub(super) fn read_place(entry: PlaceFile, report: &mut Report<'_>) -> (Place, Vec<VerbEntry>) {
    let mut spots = BTreeMap::new();
    let mut things = BTreeMap::new();
    let mut patches = BTreeMap::new();
    let mut obstacles = Vec::new();

    // A map keeps the last of two entries with one id, so a repeat has to be
    // caught here, before it disappears.
    for spot in entry.landmarks.into_iter().chain(entry.spots) {
        if let Some(lost) = spots.insert(spot.id.clone(), spot) {
            report.add(&lost.id, "two places have this id");
        }
    }

    for thing in entry.things {
        if let Some(lost) = things.insert(thing.id.clone(), thing) {
            report.add(&lost.id, "two things have this id");
        }
    }

    for patch in entry.patches {
        let leaves = patch.leaves.iter().map(|[x, y]| Vec3::new(*x, *y, 0.0)).collect();

        let id = patch.id.clone();
        let patch = Patch { name: patch.name, gives: patch.gives, leaves };

        if patches.insert(id.clone(), patch).is_some() {
            report.add(&id, "two patches have this id");
        }
    }

    for obstacle in entry.obstacles {
        let shape = match (obstacle.rectangle, obstacle.circle) {
            (Some([west, south, east, north]), None) if west < east && south < north => {
                Shape::Box { min: [west, south], max: [east, north] }
            }
            (None, Some([x, y, radius])) if radius > 0.0 => Shape::Circle { centre: [x, y], radius },
            _ => {
                report.add(
                    &obstacle.name,
                    "needs either box = [west, south, east, north] or circle = [x, y, radius], with a size",
                );
                continue;
            }
        };

        obstacles.push(Obstacle { name: obstacle.name, shape, water: obstacle.water });
    }

    let paths = entry.paths.into_iter().map(|path| (path.id, path.spots)).collect();

    (Place { name: entry.name, size: entry.size, spots, paths, things, patches, obstacles }, entry.verbs)
}

pub(super) fn read_verbs(entries: Vec<VerbEntry>, report: &mut Report<'_>) -> Vec<Verb> {
    let mut verbs = Vec::new();

    for entry in entries {
        let when = read_conditions(&entry.id, &entry.when, report);
        let mut then = Vec::new();
        read_beats(&entry.id, entry.then, &mut then, report);

        if entry.verb.is_empty() || entry.verb.contains(char::is_whitespace) {
            report.add(&entry.id, "`verb` is one word");
        }

        if !(0.0..=600.0).contains(&entry.hold) || !(0.0..=600.0).contains(&entry.reach) {
            report.add(&entry.id, "`hold` and `reach` must be between 0 and 600");
        }

        if entry.meanwhile.is_some() && entry.hold == 0.0 {
            report.add(&entry.id, "`meanwhile` is for a verb with a `hold`");
        }

        verbs.push(Verb {
            id: entry.id,
            file: report.file.to_owned(),
            on: entry.on,
            verb: entry.verb,
            prompt: entry.prompt,
            when,
            reach: entry.reach,
            ticks: ticks(entry.hold),
            meanwhile: entry.meanwhile,
            becomes: entry.becomes,
            even_held: entry.even_held,
            then,
        });
    }

    verbs
}

/// Lays nested beats out in one list. Each option's beats end with a jump to
/// whatever follows the choice, which is how branches rejoin.
pub(super) fn read_beats(scene: &str, entries: Vec<BeatEntry>, beats: &mut Vec<Beat>, report: &mut Report<'_>) {
    for mut entry in entries {
        let options = std::mem::take(&mut entry.options);
        let nudge = entry.nudge.take();
        let at = entry.name().unwrap_or(scene).to_owned();
        let until = read_conditions(&at, &std::mem::take(&mut entry.until), report);

        let beat = match entry.read() {
            Ok(beat) => beat,
            Err(problem) => {
                report.add(&at, problem);
                continue;
            }
        };

        if !matches!(beat, Beat::Wait(_)) && (nudge.is_some() || !until.is_empty()) {
            report.add(&at, "only a wait has an `until` or a `nudge`");
        }

        let mut choice = match beat {
            Beat::Choice(choice) => choice,
            Beat::Wait(wait) => {
                let index = beats.len();
                beats.push(Beat::Wait(Wait { until, ..wait }));

                if let Some(nudge) = nudge.and_then(|nudge| read_nudge(scene, &at, nudge, beats, report))
                    && let Beat::Wait(wait) = &mut beats[index]
                {
                    wait.nudge = Some(nudge);
                }

                continue;
            }
            beat => {
                if !options.is_empty() {
                    report.add(&at, "only a choice can have options");
                }

                beats.push(beat);
                continue;
            }
        };

        if options.is_empty() {
            report.add(&at, "a choice needs at least one option");
        }

        let index = beats.len();
        let mut ends = Vec::new();
        beats.push(Beat::Choice(choice.clone()));

        for option in options {
            let ids = match (option.id, &option.words) {
                (Some(id), Some(_)) => vec![id],
                (None, None) if !option.look.is_empty() => option.look.clone(),
                _ => {
                    report.add(&at, "an option needs either `look`, or an `id` and `words`");
                    Vec::new()
                }
            };

            choice.options.push(Pick { ids, looks: option.look, words: option.words, first: beats.len() });
            read_beats(scene, option.beats, beats, report);
            ends.push(beats.len());
            beats.push(Beat::Jump(0));
        }

        if choice.is_a_list() && choice.options.iter().any(|option| option.words.is_none()) {
            report.add(&at, "the options have to be all things to look at, or all words");
        }

        let rejoin = beats.len();

        for end in ends {
            beats[end] = Beat::Jump(rejoin);
        }

        beats[index] = Beat::Choice(choice);
    }
}

/// Lays out the turns after the wait they belong to, which is the last beat so
/// far. Each jumps back to it.
fn read_nudge(
    scene: &str,
    at: &str,
    entry: NudgeEntry,
    beats: &mut Vec<Beat>,
    report: &mut Report<'_>,
) -> Option<Nudge> {
    let wait = beats.len() - 1;
    let when = read_conditions(at, &entry.when, report);
    let again = entry.again.unwrap_or(entry.seconds);
    let mut turns = Vec::new();

    if entry.turns.is_empty() || !(0.1..=600.0).contains(&entry.seconds) || !(0.1..=600.0).contains(&again) {
        report.add(at, "a nudge needs `turns`, and `seconds` and `again` from 0.1 to 600");
        return None;
    }

    for turn in entry.turns {
        let first = beats.len();
        read_beats(scene, turn, beats, report);

        if beats[first..].iter().any(|beat| matches!(beat, Beat::Holds(_) | Beat::Wait(Wait { nudge: Some(_), .. }))) {
            report.add(at, "a nudge cannot change what `holds` him, or have a nudge of its own");
        }

        turns.push(first);
        beats.push(Beat::Jump(wait));
    }

    Some(Nudge { when, ticks: ticks(entry.seconds), again: ticks(again), turns, end: beats.len() })
}

impl BeatEntry {
    /// The id to name in an error.
    fn name(&self) -> Option<&str> {
        self.line.as_deref().or(self.choice.as_deref()).or(self.wait.as_deref())
    }

    fn read(self) -> Result<Beat, String> {
        let need = |field: Option<String>, name: &str| {
            field.filter(|text| !text.trim().is_empty()).ok_or_else(|| format!("`{name}` is missing or empty"))
        };
        let kinds = [
            &self.line,
            &self.choice,
            &self.wait,
            &self.quest,
            &self.set,
            &self.give,
            &self.take,
            &self.order,
            &self.becomes,
            &self.hear,
            &self.see,
        ];
        let others = [self.light.is_some(), self.holds.is_some()];

        if kinds.into_iter().flatten().count() + others.into_iter().filter(|is_it| *is_it).count() != 1 {
            let kinds = "line, choice, wait, quest, set, give, take, order, becomes, hear, see, light, holds";

            return Err(format!("a beat is exactly one of: {kinds}"));
        }

        if self.seconds.is_some_and(|seconds| !(0.0..=600.0).contains(&seconds)) {
            return Err("`seconds` must be between 0 and 600".to_owned());
        }

        if let Some(id) = self.line {
            let says = need(self.says, "says")?;
            let ticks = self.seconds.map_or_else(|| time_to_say(&says), ticks).max(1);

            return Ok(Beat::Line(Line { id, who: need(self.who, "who")?, says, how: self.how, ticks }));
        }

        if let Some(id) = self.choice {
            return Ok(Beat::Choice(Choice { id, prompt: need(self.prompt, "prompt")?, options: Vec::new() }));
        }

        if let Some(id) = self.wait {
            let ticks = self.seconds.map_or(1, ticks).max(1);

            // Whoever reads the scene puts in what it waits for.
            return Ok(Beat::Wait(Wait { id, until: Vec::new(), ticks, nudge: None }));
        }

        if let Some(quest) = self.quest {
            return Ok(Beat::Quest { quest, step: need(self.step, "step")? });
        }

        if let Some(who) = self.order {
            let order = Order {
                route: self.route,
                pace: self.pace.unwrap_or(Pace::Walk),
                look: self.look,
                follow: self.follow,
                doing: need(self.doing, "doing")?,
                why: need(self.why, "why")?,
            };

            return Ok(Beat::Order { who, enters: self.enters, order });
        }

        if let Some(is) = self.becomes {
            return Ok(Beat::Becomes { on: need(self.on, "on")?, is });
        }

        if let Some(from) = self.hear {
            return Ok(Beat::Hear { from, sound: need(self.sound, "sound")? });
        }

        if let Some(at) = self.see {
            return Ok(Beat::See { at, sight: need(self.sight, "sight")? });
        }

        if let Some(holds) = self.holds {
            return holds.read().map(Beat::Holds);
        }

        if let Some(time) = self.light {
            return Ok(Beat::Light(time));
        }

        let simple = self.set.map(Beat::Remember).or(self.give.map(Beat::Give)).or(self.take.map(Beat::Take));

        simple.ok_or_else(|| "this beat does nothing".to_owned())
    }
}

/// A guess at how long a line takes to say, until there is a recording to
/// measure: half a second, and a third of a second for each word.
fn time_to_say(says: &str) -> u32 {
    let words = says.split_whitespace().count();

    30 + 20 * u32::try_from(words).unwrap_or(u32::MAX / 40)
}
