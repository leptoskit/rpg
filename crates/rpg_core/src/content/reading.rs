//! What the content files look like, and how they become [`super::Content`].
//!
//! Mistakes that show in one entry alone are caught here. Names that lead
//! nowhere are caught later, once everything has been read.

use std::collections::BTreeMap;

use serde::Deserialize;

use super::{Detail, Model, Obstacle, Patch, Place, Problem, Report, Spot, Step, Thing};
use crate::approach::Stances;
use crate::change::Change;
use crate::condition::Condition;
use crate::copy::Copied;
use crate::furniture::Furniture;
use crate::geometry::Shape;
use crate::scene::{Beat, Choice, Hold, Line, Nudge, Pick, Wait};
use crate::verb::{REACH, Verb};
use crate::{Make, Order, Pace, Pose, Ripple, TimeOfDay, Vec3, ticks};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct PlaceFile {
    name: String,
    size: [f64; 2],
    #[serde(default)]
    tide: BTreeMap<TimeOfDay, String>,
    #[serde(default, rename = "model")]
    models: BTreeMap<String, Model>,
    #[serde(default)]
    detail: Detail,
    #[serde(default, rename = "landmark")]
    landmarks: Vec<Spot>,
    #[serde(default, rename = "spot")]
    spots: Vec<Spot>,
    #[serde(default, rename = "path")]
    paths: Vec<PathEntry>,
    #[serde(default, rename = "make")]
    makes: Vec<Make>,
    #[serde(default, rename = "thing")]
    things: Vec<Thing>,
    #[serde(default, rename = "patch")]
    patches: Vec<PatchEntry>,
    #[serde(default, rename = "obstacle")]
    obstacles: Vec<ObstacleEntry>,
    #[serde(default, rename = "verb")]
    verbs: Vec<VerbEntry>,
    #[serde(default, rename = "change")]
    changes: Vec<ChangeEntry>,
}

/// One id, or a list of them.
#[derive(Deserialize)]
#[serde(untagged)]
enum Ids {
    One(String),
    Several(Vec<String>),
}

impl Ids {
    fn into_vec(self) -> Vec<String> {
        match self {
            Self::One(id) => vec![id],
            Self::Several(ids) => ids,
        }
    }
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
    on: Ids,
    verb: String,
    prompt: String,
    #[serde(default)]
    hands: String,
    #[serde(default)]
    when: Vec<String>,
    #[serde(default = "arm")]
    reach: f64,
    #[serde(default)]
    hold: f64,
    /// From the middle of the thing: how far along, and how far to the left.
    #[serde(default)]
    stands: Vec<[f64; 2]>,
    #[serde(default)]
    braces: f64,
    meanwhile: Option<String>,
    becomes: Option<String>,
    #[serde(default)]
    even_held: bool,
    #[serde(default)]
    sends: f64,
    #[serde(default)]
    pushes: f64,
    #[serde(default)]
    then: Vec<BeatEntry>,
    copied: Option<CopiedEntry>,
}

/// How it goes when somebody who follows him does it: see [`Copied`].
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CopiedEntry {
    #[serde(default)]
    hands: String,
    becomes: Option<String>,
    #[serde(default)]
    sends: f64,
    #[serde(default)]
    then: Vec<BeatEntry>,
}

/// What time does to something: see [`crate::change`].
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct ChangeEntry {
    on: Ids,
    from: Ids,
    after: f64,
    #[serde(default)]
    when: Vec<String>,
    becomes: String,
    by: Option<String>,
    #[serde(default, deserialize_with = "read_some_point")]
    at: Option<Vec3>,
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
    outline: Option<Vec<[f64; 2]>>,
    #[serde(default)]
    water: bool,
    #[serde(default)]
    seats: Vec<String>,
    /// It only stops things.
    #[serde(default)]
    lets_people_by: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct QuestFile {
    pub(super) quest: QuestEntry,
    #[serde(default)]
    pub(super) flags: BTreeMap<String, String>,
    #[serde(default, rename = "verb")]
    pub(super) verbs: Vec<VerbEntry>,
    #[serde(default, rename = "change")]
    pub(super) changes: Vec<ChangeEntry>,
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
    /// Into whose hands, for `take`.
    to: Option<String>,
    order: Option<String>,
    becomes: Option<String>,
    hear: Option<String>,
    see: Option<String>,
    startle: Option<String>,
    ripple: Option<String>,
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
    #[serde(deserialize_with = "read_some_point")]
    at: Option<Vec3>,
    sound: Option<String>,
    sight: Option<String>,
    enters: Option<String>,
    route: Vec<String>,
    pace: Option<Pace>,
    look: Option<String>,
    follow: Option<String>,
    carries: Option<String>,
    pose: Option<Pose>,
    doing: Option<String>,
    why: Option<String>,
    radius: f64,
    speed: f64,
    away: f64,
    short: f64,
    after: f64,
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

fn read_some_point<'de, D: serde::Deserializer<'de>>(from: D) -> Result<Option<Vec3>, D::Error> {
    read_point(from).map(Some)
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

/// Conditions about one of the things an entry is for. The writer calls it `it`.
fn read_conditions_about(it: &str, at: &str, when: &[String], report: &mut Report<'_>) -> Vec<Condition> {
    let named = |text: &String| {
        let words: Vec<&str> = text.split(' ').map(|word| if word == "it" { it } else { word }).collect();

        words.join(" ")
    };

    read_conditions(at, &when.iter().map(named).collect::<Vec<_>>(), report)
}

/// The beats of an entry, for one of the things it is for.
fn about(it: &str, then: &[Beat]) -> Vec<Beat> {
    then.iter().cloned().map(|beat| beat.about(it)).collect()
}

/// The map, whatever can be done to the things on it, and what time does to them.
pub(super) fn read_place(entry: PlaceFile, report: &mut Report<'_>) -> (Place, Vec<VerbEntry>, Vec<ChangeEntry>) {
    let mut spots = BTreeMap::new();
    let mut things = BTreeMap::new();
    let mut patches = BTreeMap::new();
    let mut obstacles = Vec::new();
    let mut barriers = Vec::new();

    // A map keeps the last of two entries with one id, so a repeat has to be
    // caught here, before it disappears.
    for spot in entry.landmarks.into_iter().chain(entry.spots) {
        if let Some(lost) = spots.insert(spot.id.clone(), spot) {
            report.add(&lost.id, "two places have this id");
        }
    }

    let furniture = read_furniture(entry.makes, &entry.things, report);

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
        let shape = match (obstacle.rectangle, obstacle.circle, obstacle.outline) {
            (Some([west, south, east, north]), None, None) if west < east && south < north => {
                Shape::Box { min: [west, south], max: [east, north] }
            }
            (None, Some([x, y, radius]), None) if radius > 0.0 => Shape::Circle { centre: [x, y], radius },
            (None, None, Some(corners)) if corners.len() > 2 => Shape::outline(corners),
            _ => {
                report.add(
                    &obstacle.name,
                    "needs either box = [west, south, east, north], circle = [x, y, radius] or outline = [[x, y], …], \
                     with a size",
                );
                continue;
            }
        };

        if obstacle.lets_people_by {
            if obstacle.water || !obstacle.seats.is_empty() {
                report.add(&obstacle.name, "what lets people by is no `water`, and has no `seats`");
            }

            barriers.push(shape);
            continue;
        }

        obstacles.push(Obstacle { name: obstacle.name, shape, water: obstacle.water, seats: obstacle.seats });
    }

    let paths = entry.paths.into_iter().map(|path| (path.id, path.spots)).collect();

    let place = Place {
        name: entry.name,
        size: entry.size,
        tide: entry.tide,
        models: entry.models,
        detail: entry.detail,
        spots,
        paths,
        things,
        patches,
        obstacles,
        barriers,
        furniture,
        // Once the quests have been read.
        kept_clear: Vec::new(),
    };

    (place, entry.verbs, entry.changes)
}

/// Every thing with a make, and that make.
fn read_furniture(makes: Vec<Make>, things: &[Thing], report: &mut Report<'_>) -> Vec<Furniture> {
    let mut known = BTreeMap::new();

    for make in makes {
        report.check(&make.id, make.check());

        if let Some(lost) = known.insert(make.id.clone(), make) {
            report.add(&lost.id, "two makes have this id");
        }
    }

    let mut furniture = Vec::new();

    for (thing, id) in things.iter().filter_map(|thing| Some((thing, thing.make.as_ref()?))) {
        match known.get(id) {
            Some(make) => furniture.push(Furniture {
                id: thing.id.clone(),
                make: make.clone(),
                at: thing.at,
                over: thing.over.clone(),
            }),
            None => report.add(&thing.id, format!("there is no [[make]] called \"{id}\"")),
        }
    }

    furniture
}

pub(super) fn read_verbs(entries: Vec<VerbEntry>, report: &mut Report<'_>) -> Vec<Verb> {
    let mut verbs = Vec::new();

    for entry in entries {
        let mut then = Vec::new();
        read_beats(&entry.id, entry.then, &mut then, report);
        let copied = entry.copied.map(|copied| read_copied(&entry.id, copied, report));

        if entry.hands.trim().is_empty() {
            report.add(&entry.id, "`hands` is missing. Say what his hands do, for whoever animates it");
        }

        if entry.verb.is_empty() || entry.verb.contains(char::is_whitespace) {
            report.add(&entry.id, "`verb` is one word");
        }

        if [entry.hold, entry.reach, entry.sends, entry.pushes].iter().any(|number| !(0.0..=600.0).contains(number)) {
            report.add(&entry.id, "`hold`, `reach`, `sends` and `pushes` must be between 0 and 600");
        }

        if entry.meanwhile.is_some() && entry.hold == 0.0 {
            report.add(&entry.id, "`meanwhile` is for a verb with a `hold`");
        }

        let is_a_step_off = |[far, aside]: &[f64; 2]| (0.2..=entry.reach).contains(&(far * far + aside * aside).sqrt());

        if !entry.stands.iter().all(is_a_step_off) {
            report.add(&entry.id, "`stands` is in metres from the middle of it, 0.2 or more and within his `reach`");
        }

        if entry.stands.is_empty() != (entry.braces == 0.0) || !(0.0..=5.0).contains(&entry.braces) {
            report.add(&entry.id, "`stands` and `braces` go together, and `braces` is no more than 5 seconds");
        }

        if !entry.stands.is_empty() && entry.hold > 0.0 {
            report.add(&entry.id, "`stands` is for a tap. This one has a `hold`");
        }

        let stances =
            (!entry.stands.is_empty()).then(|| Stances { places: entry.stands.clone(), brace: ticks(entry.braces) });

        // One for each thing it can be done to, so that nothing else has to know
        // that they were written as one.
        for (nth, on) in entry.on.into_vec().into_iter().enumerate() {
            verbs.push(Verb {
                id: entry.id.clone(),
                file: report.file.to_owned(),
                nth,
                when: read_conditions_about(&on, &entry.id, &entry.when, report),
                then: about(&on, &then),
                copied: copied.clone().map(|copied| Copied { then: about(&on, &copied.then), ..copied }),
                on,
                verb: entry.verb.clone(),
                prompt: entry.prompt.clone(),
                hands: entry.hands.clone(),
                reach: entry.reach,
                ticks: ticks(entry.hold),
                stances: stances.clone(),
                meanwhile: entry.meanwhile.clone(),
                becomes: entry.becomes.clone(),
                even_held: entry.even_held,
                sends: entry.sends,
                pushes: entry.pushes,
            });
        }
    }

    verbs
}

fn read_copied(at: &str, entry: CopiedEntry, report: &mut Report<'_>) -> Copied {
    let mut then = Vec::new();
    read_beats(at, entry.then, &mut then, report);

    if entry.hands.trim().is_empty() {
        report.add(at, "`copied` needs `hands`. Say how it goes when she does it");
    }

    if !(0.0..=600.0).contains(&entry.sends) {
        report.add(at, "`sends` must be between 0 and 600");
    }

    Copied { hands: entry.hands, becomes: entry.becomes, sends: entry.sends, then }
}

pub(super) fn read_changes(entries: Vec<ChangeEntry>, report: &mut Report<'_>) -> Vec<Change> {
    let mut changes = Vec::new();

    for entry in entries {
        let from = entry.from.into_vec();
        let things = entry.on.into_vec();
        let at = things.first().cloned().unwrap_or_default();
        let mut then = Vec::new();
        read_beats(&at, entry.then, &mut then, report);

        if !(0.0..=3600.0).contains(&entry.after) {
            report.add(&at, "`after` must be between 0 and 3600 seconds");
        }

        for on in things {
            changes.push(Change {
                file: report.file.to_owned(),
                from: from.clone(),
                ticks: ticks(entry.after),
                when: read_conditions_about(&on, &on, &entry.when, report),
                then: about(&on, &then),
                on,
                becomes: entry.becomes.clone(),
                by: entry.by.clone(),
                at: entry.at,
            });
        }
    }

    changes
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
            &self.startle,
            &self.ripple,
        ];
        let others = [self.light.is_some(), self.holds.is_some()];

        if kinds.into_iter().flatten().count() + others.into_iter().filter(|is_it| *is_it).count() != 1 {
            return Err(
                "a beat is exactly one of: line, choice, wait, quest, set, give, take, order, becomes, hear, see, \
                        startle, ripple, light, holds"
                    .to_owned(),
            );
        }

        if self.seconds.is_some_and(|seconds| !(0.0..=600.0).contains(&seconds)) {
            return Err("`seconds` must be between 0 and 600".to_owned());
        }

        if self.to.is_some() && self.take.is_none() {
            return Err("`to` is for `take`".to_owned());
        }

        if (self.carries.is_some() || self.pose.is_some()) && self.order.is_none() {
            return Err("`carries` and `pose` are for `order`".to_owned());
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
                carries: self.carries,
                pose: self.pose,
                doing: need(self.doing, "doing")?,
                why: need(self.why, "why")?,
            };

            return Ok(Beat::Order { who, enters: self.enters, order });
        }

        if let Some(is) = self.becomes {
            return Ok(Beat::Becomes { on: need(self.on, "on")?, is, at: self.at });
        }

        if let Some(from) = self.hear {
            return Ok(Beat::Hear { from, sound: need(self.sound, "sound")? });
        }

        if let Some(at) = self.see {
            return Ok(Beat::See { at, sight: need(self.sight, "sight")? });
        }

        if let Some(at) = self.ripple {
            let Self { radius, speed, away, short, after, .. } = self;

            // Wider than a canoe is long, or faster than a stone falls, is a slip.
            if !(0.02..=5.0).contains(&radius) || (speed == 0.0 && away == 0.0) || speed.abs().max(away.abs()) > 15.0 {
                return Err(
                    "a ripple needs a `radius` from 0.02 to 5 metres, and a `speed` or `away` up to 15 metres \
                            a second"
                        .to_owned(),
                );
            }

            if !(0.0..=50.0).contains(&short) || !(0.0..=30.0).contains(&after) {
                return Err("`short` is from 0 to 50 metres, and `after` from 0 to 30 seconds".to_owned());
            }

            return Ok(Beat::Ripple(Ripple { at, radius, speed, away, short, after }));
        }

        if let Some(holds) = self.holds {
            return holds.read().map(Beat::Holds);
        }

        if let Some(time) = self.light {
            return Ok(Beat::Light(time));
        }

        let to = self.to;
        let hands = self.give.map(Beat::Give).or(self.take.map(|what| Beat::Take { what, to }));

        hands
            .or(self.set.map(Beat::Remember))
            .or(self.startle.map(Beat::Startle))
            .ok_or_else(|| "this beat does nothing".to_owned())
    }
}

/// A guess at how long a line takes to say, until there is a recording to
/// measure: half a second, and a third of a second for each word.
fn time_to_say(says: &str) -> u32 {
    let words = says.split_whitespace().count();

    30 + 20 * u32::try_from(words).unwrap_or(u32::MAX / 40)
}
