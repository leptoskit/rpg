//! Everything that never changes while the game runs, read from text.
//!
//! This crate does not open files. Whoever does hands the text to
//! [`Content::load`], which checks all of it at once: a wrong id is found when
//! the content loads, never in the middle of a scene.

mod reading;

use std::collections::{BTreeMap, BTreeSet};
use std::fmt;

use serde::Deserialize;

use self::reading::{QuestFile, read, read_beats, read_conditions, read_place};
use crate::action::COMPASS;
use crate::condition::Condition;
use crate::geometry::Shape;
use crate::scene::{Beat, Line, Scene};
use crate::{HERO, Pace, State, Vec3};

/// Something wrong with a content or scenario file.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Problem {
    /// The file it is in.
    pub file: String,
    /// The line, scene or thing it is about, if there is one to name.
    pub at: Option<String>,
    /// What is wrong.
    pub problem: String,
}

impl fmt::Display for Problem {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match &self.at {
            Some(at) => write!(f, "{}: {at}: {}", self.file, self.problem),
            None => write!(f, "{}: {}", self.file, self.problem),
        }
    }
}

/// Everything found wrong, so that a writer can fix it in one go.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Problems(pub Vec<Problem>);

impl fmt::Display for Problems {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let lines: Vec<String> = self.0.iter().map(ToString::to_string).collect();

        f.write_str(&lines.join("\n"))
    }
}

impl std::error::Error for Problems {}

/// Collects problems about one file.
struct Report<'a> {
    file: &'a str,
    problems: &'a mut Vec<Problem>,
}

impl Report<'_> {
    fn add(&mut self, at: &str, problem: impl Into<String>) {
        self.problems.push(Problem { file: self.file.to_owned(), at: Some(at.to_owned()), problem: problem.into() });
    }

    /// Notes the problem, if there is one, and carries on.
    fn check(&mut self, at: &str, result: Result<(), String>) {
        if let Err(problem) = result {
            self.add(at, problem);
        }
    }
}

/// The maps, the cast, the items and the quests.
#[derive(Clone, Debug, Default)]
pub struct Content {
    /// People and animals.
    pub cast: BTreeMap<String, Person>,
    /// What each item is called.
    pub items: BTreeMap<String, String>,
    /// Maps, by file name.
    pub places: BTreeMap<String, Place>,
    /// Quests.
    pub(crate) quests: BTreeMap<String, Quest>,
    /// What each thing the world can remember means.
    pub flags: BTreeMap<String, String>,
    /// Every scene, in the order they are considered.
    pub(crate) scenes: Vec<Scene>,
}

/// One member of the cast.
#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Person {
    /// What to call them.
    pub name: String,
    /// The letter for them on a text map.
    pub glyph: char,
    /// Metres a second.
    pub walk: f64,
    /// Metres a second, for an animal that trots.
    #[serde(default)]
    pub trot: Option<f64>,
    /// Metres a second.
    pub run: f64,
    /// What they do when they have no orders.
    pub habit: String,
    /// Why.
    pub wants: String,
    /// Whether they wander and chew.
    #[serde(default)]
    pub grazes: bool,
}

impl Person {
    /// How fast they go at a pace, in metres a second.
    #[must_use]
    pub fn speed(&self, pace: Pace) -> f64 {
        match pace {
            Pace::Walk => self.walk,
            Pace::Trot => self.trot.unwrap_or(self.walk),
            Pace::Run => self.run,
        }
    }
}

/// A map.
#[derive(Clone, Debug)]
pub struct Place {
    /// What to call it.
    pub name: String,
    /// Metres east to west, and south to north.
    pub size: [f64; 2],
    /// Named points, landmarks included.
    pub spots: BTreeMap<String, Spot>,
    /// Lines of spots.
    pub paths: BTreeMap<String, Vec<String>>,
    /// Things worth looking at.
    pub things: BTreeMap<String, Thing>,
    /// Shy leaves in the ground.
    pub patches: BTreeMap<String, Patch>,
    /// What a body cannot walk through.
    pub obstacles: Vec<Obstacle>,
}

/// A named point.
#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Spot {
    id: String,
    /// What to call it.
    pub name: String,
    /// Where.
    #[serde(deserialize_with = "reading::read_point")]
    pub at: Vec3,
    /// How close counts as being there, in metres. An animal that grazes here
    /// wanders about this far.
    #[serde(default = "half_a_metre")]
    pub radius: f64,
    /// Its number on the map in the story, if it is a landmark.
    #[serde(default)]
    pub number: Option<u32>,
}

fn half_a_metre() -> f64 {
    0.5
}

/// Something worth looking at.
#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Thing {
    id: String,
    /// What to call it.
    pub name: String,
    /// Where.
    #[serde(deserialize_with = "reading::read_point")]
    pub at: Vec3,
}

/// Shy leaves growing together.
#[derive(Clone, Debug)]
pub struct Patch {
    /// What to call it.
    pub name: String,
    /// The item you get by lifting one.
    pub gives: String,
    /// The prompt for lifting one.
    pub prompt: String,
    /// When one may be lifted.
    pub(crate) take_when: Vec<Condition>,
    /// Where each leaf grows.
    pub leaves: Vec<Vec3>,
}

/// Something solid.
#[derive(Clone, Debug)]
pub struct Obstacle {
    /// What to call it.
    pub name: String,
    /// Its outline.
    pub shape: Shape,
    /// Whether it is water, for maps.
    pub water: bool,
}

/// A quest and its steps.
#[derive(Clone, Debug)]
pub(crate) struct Quest {
    pub(crate) title: String,
    pub(crate) steps: Vec<Step>,
}

#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Step {
    pub(crate) id: String,
    /// What the journal says from this step on.
    #[serde(default)]
    pub(crate) journal: Option<String>,
}

impl Content {
    /// Reads and checks a whole content folder.
    ///
    /// `files` maps each path inside the folder, such as `places/village.toml`,
    /// to its text.
    ///
    /// # Errors
    ///
    /// Every problem in every file, each with the file and the id it is about.
    pub fn load(files: &BTreeMap<String, String>) -> Result<Self, Problems> {
        let mut content = Self::default();
        let mut problems = Vec::new();

        for (file, text) in files {
            let name = file.rsplit('/').next().unwrap_or(file).trim_end_matches(".toml");

            match file.split('/').next() {
                Some("cast.toml") => content.cast = read(file, text, &mut problems).unwrap_or_default(),
                Some("items.toml") => content.items = read(file, text, &mut problems).unwrap_or_default(),
                Some("places") => {
                    if let Some(entry) = read(file, text, &mut problems) {
                        let place = read_place(entry, &mut Report { file, problems: &mut problems });
                        content.places.insert(name.to_owned(), place);
                    }
                }
                Some("quests") => {
                    if let Some(entry) = read(file, text, &mut problems) {
                        content.add_quest(entry, &mut Report { file, problems: &mut problems });
                    }
                }
                _ => problems.push(Problem {
                    file: file.clone(),
                    at: None,
                    problem: "nothing reads this file. Content is cast.toml, items.toml, places/ and quests/"
                        .to_owned(),
                }),
            }
        }

        // A file that could not be read would make every mention of it look
        // wrong too, so those have to be fixed first.
        if problems.is_empty() {
            content.check_all(&mut problems);
        }

        if problems.is_empty() { Ok(content) } else { Err(Problems(problems)) }
    }

    fn add_quest(&mut self, entry: QuestFile, report: &mut Report<'_>) {
        let QuestFile { quest, flags, scenes } = entry;

        if self.quests.contains_key(&quest.id) {
            report.add(&quest.id, "another file already has a quest with this id");
        }

        for scene in scenes {
            let when = read_conditions(&scene.id, &scene.when, report);
            let mut beats = Vec::new();
            read_beats(&scene.id, scene.beats, &mut beats, report);

            self.scenes.push(Scene { id: scene.id, file: report.file.to_owned(), when, holds: scene.holds, beats });
        }

        self.quests.insert(quest.id, Quest { title: quest.title, steps: quest.steps });
        self.flags.extend(flags);
    }

    /// Checks every id, and everything that mentions one.
    fn check_all(&self, problems: &mut Vec<Problem>) {
        let mut seen = BTreeSet::new();
        let mut unique = |file: &str, id: &str, problems: &mut Vec<Problem>| {
            let mut report = Report { file, problems };

            if !seen.insert(id.to_owned()) {
                report.add(id, "this id is used twice");
            }

            if COMPASS.iter().any(|(word, ..)| *word == id) || id.contains(|c: char| c.is_whitespace() || c == ',') {
                report.add(id, "an id cannot be a compass word, or have a space or a comma in it");
            }
        };

        for (id, person) in &self.cast {
            unique("cast.toml", id, problems);

            let trot = person.trot.unwrap_or(person.walk);

            if !(person.walk > 0.0 && trot >= person.walk && person.run >= trot) {
                let problem =
                    "walk must be more than 0, and trot and run must each be no slower than the last".to_owned();
                problems.push(Problem { file: "cast.toml".to_owned(), at: Some(id.clone()), problem });
            }
        }

        for id in self.items.keys() {
            unique("items.toml", id, problems);
        }

        for (name, place) in &self.places {
            let file = format!("places/{name}.toml");

            for id in place.spots.keys().chain(place.things.keys()).chain(place.patches.keys()) {
                unique(&file, id, problems);
            }

            self.check_place(place, &mut Report { file: &file, problems });
        }

        for scene in &self.scenes {
            unique(&scene.file, &scene.id, problems);

            for id in scene.beats.iter().filter_map(Beat::id) {
                unique(&scene.file, id, problems);
            }

            self.check_scene_mentions(scene, &mut Report { file: &scene.file, problems });
        }

        if !self.cast.contains_key(HERO) {
            let problem = format!("there is no \"{HERO}\". The player needs somebody to be");
            problems.push(Problem { file: "cast.toml".to_owned(), at: None, problem });
        }
    }

    fn check_place(&self, place: &Place, report: &mut Report<'_>) {
        for (id, spots) in &place.paths {
            for spot in spots.iter().filter(|spot| !place.spots.contains_key(*spot)) {
                report.add(id, format!("there is no spot called \"{spot}\""));
            }
        }

        for (id, patch) in &place.patches {
            report.check(id, self.check_item(&patch.gives));

            for condition in &patch.take_when {
                report.check(id, condition.check(self));
            }
        }
    }

    fn check_scene_mentions(&self, scene: &Scene, report: &mut Report<'_>) {
        for condition in &scene.when {
            report.check(&scene.id, condition.check(self));
        }

        for beat in &scene.beats {
            match beat {
                Beat::Line(line) => report.check(&line.id, self.check_person(&line.who)),
                Beat::Choice(choice) => {
                    for what in choice.options.iter().flat_map(|(look, _)| look) {
                        report.check(&choice.id, self.check_findable(what));
                    }
                }
                Beat::Quest { quest, step } => report.check(&scene.id, self.check_step(quest, step)),
                Beat::Remember(flag) => report.check(&scene.id, self.check_flag(flag)),
                Beat::Give(item) | Beat::Take(item) => report.check(&scene.id, self.check_item(item)),
                Beat::Order { who, order } => {
                    report.check(&scene.id, self.check_person(who));

                    if who == HERO {
                        report.add(&scene.id, "only the player tells the hero what to do");
                    }

                    if order.pace == Pace::Trot && self.cast.get(who).is_some_and(|person| person.trot.is_none()) {
                        report.add(&scene.id, format!("\"{who}\" has no `trot` in cast.toml"));
                    }

                    for spot in &order.route {
                        report.check(&scene.id, self.check_spot(spot));
                    }
                }
                Beat::HoldStill { .. } | Beat::Jump(_) => {}
            }
        }
    }

    pub(crate) fn check_person(&self, id: &str) -> Result<(), String> {
        exists(self.cast.contains_key(id), || format!("nobody in cast.toml is called \"{id}\""))
    }

    pub(crate) fn check_item(&self, id: &str) -> Result<(), String> {
        exists(self.items.contains_key(id), || format!("nothing in items.toml is called \"{id}\""))
    }

    pub(crate) fn check_flag(&self, id: &str) -> Result<(), String> {
        exists(self.flags.contains_key(id), || format!("no quest file has \"{id}\" under [flags]"))
    }

    pub(crate) fn check_step(&self, quest: &str, step: &str) -> Result<(), String> {
        let Some(known) = self.quests.get(quest) else {
            return Err(format!("there is no quest called \"{quest}\""));
        };

        exists(known.steps.iter().any(|known| known.id == step), || {
            format!("quest \"{quest}\" has no step called \"{step}\"")
        })
    }

    pub(crate) fn check_spot(&self, id: &str) -> Result<(), String> {
        exists(self.places.values().any(|place| place.spots.contains_key(id)), || {
            format!("there is no spot or landmark called \"{id}\"")
        })
    }

    /// Anything that is somewhere: a person, spot, thing or patch.
    pub(crate) fn check_findable(&self, id: &str) -> Result<(), String> {
        let is_on_a_map = self.places.values().any(|place| {
            place.spots.contains_key(id) || place.things.contains_key(id) || place.patches.contains_key(id)
        });

        exists(is_on_a_map || self.cast.contains_key(id), || {
            format!("there is no person, place or thing called \"{id}\"")
        })
    }

    pub(crate) fn check_plant(&self, id: &str) -> Result<(), String> {
        let mut patches = self.places.values().flat_map(|place| &place.patches);

        exists(patches.any(|(patch, entry)| patch == id || entry.gives == id), || {
            format!("there are no shy leaves called \"{id}\"")
        })
    }

    pub(crate) fn check_scene(&self, id: &str) -> Result<(), String> {
        exists(self.scene(id).is_some(), || format!("there is no scene called \"{id}\""))
    }

    pub(crate) fn check_beat(&self, id: &str) -> Result<(), String> {
        exists(self.scenes.iter().any(|scene| scene.find(id).is_some()), || {
            format!("there is no line or choice called \"{id}\"")
        })
    }

    pub(crate) fn scene(&self, id: &str) -> Option<&Scene> {
        self.scenes.iter().find(|scene| scene.id == id)
    }

    /// The map a state is on.
    ///
    /// # Panics
    ///
    /// If there is no such map. [`crate::Scenario::parse`] refuses such a state.
    #[must_use]
    pub fn place(&self, state: &State) -> &Place {
        self.places.get(&state.place).expect("a checked state is on a known map")
    }

    /// The line with this id.
    #[must_use]
    pub fn line(&self, id: &str) -> Option<&Line> {
        self.lines().find(|line| line.id == id)
    }

    /// Every line anybody can say.
    pub fn lines(&self) -> impl Iterator<Item = &Line> {
        self.scenes.iter().flat_map(|scene| &scene.beats).filter_map(|beat| match beat {
            Beat::Line(line) => Some(line),
            _ => None,
        })
    }

    /// The ids of everything that can be picked at a choice, in the order the
    /// writer put them.
    #[must_use]
    pub fn options(&self, choice: &str) -> Vec<&str> {
        self.scenes
            .iter()
            .flat_map(|scene| &scene.beats)
            .filter_map(|beat| match beat {
                Beat::Choice(known) if known.id == choice => Some(known.things()),
                _ => None,
            })
            .flatten()
            .collect()
    }

    /// What to call anything with an id, for people to read.
    #[must_use]
    pub fn name<'a>(&'a self, id: &'a str) -> &'a str {
        let person = self.cast.get(id).map(|person| &person.name);
        let on_a_map = || {
            self.places.values().find_map(|place| {
                let spot = place.spots.get(id).map(|spot| &spot.name);
                let thing = place.things.get(id).map(|thing| &thing.name);

                spot.or(thing).or_else(|| place.patches.get(id).map(|patch| &patch.name))
            })
        };

        person.or_else(on_a_map).or_else(|| self.items.get(id)).map_or(id, String::as_str)
    }
}

fn exists(yes: bool, problem: impl FnOnce() -> String) -> Result<(), String> {
    if yes { Ok(()) } else { Err(problem()) }
}
