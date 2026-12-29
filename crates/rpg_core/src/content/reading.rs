//! What the content files look like, and how they become [`super::Content`].
//!
//! Mistakes that show in one entry alone are caught here. Names that lead
//! nowhere are caught later, once everything has been read.

use std::collections::BTreeMap;

use serde::Deserialize;

use super::{Obstacle, Patch, Place, Problem, Report, Spot, Step, Thing};
use crate::condition::Condition;
use crate::geometry::Shape;
use crate::scene::{Beat, Choice, Line};
use crate::{Order, Pace, Vec3, ticks};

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
    prompt: String,
    #[serde(default)]
    take_when: Vec<String>,
    leaves: Vec<[f64; 2]>,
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
    pub(super) holds: bool,
    pub(super) beats: Vec<BeatEntry>,
}

/// A beat as it is written. The first group of fields says which kind it is,
/// and exactly one of them must be there.
#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub(super) struct BeatEntry {
    line: Option<String>,
    choice: Option<String>,
    hold_still: Option<String>,
    quest: Option<String>,
    set: Option<String>,
    give: Option<String>,
    take: Option<String>,
    order: Option<String>,

    who: Option<String>,
    says: Option<String>,
    how: Option<String>,
    seconds: Option<f64>,
    prompt: Option<String>,
    options: Vec<OptionEntry>,
    step: Option<String>,
    route: Vec<String>,
    pace: Option<Pace>,
    doing: Option<String>,
    why: Option<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct OptionEntry {
    look: Vec<String>,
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

pub(super) fn read_place(entry: PlaceFile, report: &mut Report<'_>) -> Place {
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
        let take_when = read_conditions(&patch.id, &patch.take_when, report);
        let leaves = patch.leaves.iter().map(|[x, y]| Vec3::new(*x, *y, 0.0)).collect();

        let id = patch.id.clone();
        let patch = Patch { name: patch.name, gives: patch.gives, prompt: patch.prompt, take_when, leaves };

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

    Place { name: entry.name, size: entry.size, spots, paths, things, patches, obstacles }
}

/// Lays nested beats out in one list. Each option's beats end with a jump to
/// whatever follows the choice, which is how branches rejoin.
pub(super) fn read_beats(scene: &str, entries: Vec<BeatEntry>, beats: &mut Vec<Beat>, report: &mut Report<'_>) {
    for mut entry in entries {
        let options = std::mem::take(&mut entry.options);
        let at = entry.name().unwrap_or(scene).to_owned();

        let beat = match entry.read() {
            Ok(beat) => beat,
            Err(problem) => {
                report.add(&at, problem);
                continue;
            }
        };

        let Beat::Choice(mut choice) = beat else {
            if !options.is_empty() {
                report.add(&at, "only a choice can have options");
            }

            beats.push(beat);
            continue;
        };

        if options.is_empty() {
            report.add(&at, "a choice needs at least one option");
        }

        let index = beats.len();
        let mut ends = Vec::new();
        beats.push(Beat::Choice(choice.clone()));

        for option in options {
            if option.look.is_empty() {
                report.add(&at, "an option needs something to look at");
            }

            choice.options.push((option.look, beats.len()));
            read_beats(scene, option.beats, beats, report);
            ends.push(beats.len());
            beats.push(Beat::Jump(0));
        }

        let rejoin = beats.len();

        for end in ends {
            beats[end] = Beat::Jump(rejoin);
        }

        beats[index] = Beat::Choice(choice);
    }
}

impl BeatEntry {
    /// The id to name in an error.
    fn name(&self) -> Option<&str> {
        self.line.as_deref().or(self.choice.as_deref()).or(self.hold_still.as_deref())
    }

    fn read(self) -> Result<Beat, String> {
        let need = |field: Option<String>, name: &str| {
            field.filter(|text| !text.trim().is_empty()).ok_or_else(|| format!("`{name}` is missing or empty"))
        };
        let kinds =
            [&self.line, &self.choice, &self.hold_still, &self.quest, &self.set, &self.give, &self.take, &self.order];

        if kinds.into_iter().flatten().count() != 1 {
            return Err("a beat is exactly one of: line, choice, hold_still, quest, set, give, take, order".to_owned());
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

        if let Some(id) = self.hold_still {
            let seconds = self.seconds.ok_or("`seconds` is missing")?;

            return Ok(Beat::HoldStill { id, ticks: ticks(seconds).max(1) });
        }

        if let Some(quest) = self.quest {
            return Ok(Beat::Quest { quest, step: need(self.step, "step")? });
        }

        if let Some(who) = self.order {
            let order = Order {
                route: self.route,
                pace: self.pace.unwrap_or(Pace::Walk),
                doing: need(self.doing, "doing")?,
                why: need(self.why, "why")?,
            };

            return Ok(Beat::Order { who, order });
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
