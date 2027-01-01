//! Everything that never changes while the game runs, read from text.
//!
//! This crate does not open files. Whoever does hands the text to
//! [`Content::load`], which checks all of it at once: a wrong id is found when
//! the content loads, never in the middle of a scene.

mod reading;

use std::collections::{BTreeMap, BTreeSet};
use std::fmt;

use serde::{Deserialize, Serialize};

use self::reading::{QuestFile, read, read_beats, read_changes, read_conditions, read_place, read_verbs};
use crate::action::COMPASS;
use crate::bodies::Body;
use crate::change::Change;
use crate::condition::{Condition, Test};
use crate::furniture::{A_PLACE_TO_STAND, Furniture};
use crate::geometry::{BODY_RADIUS, Shape};
use crate::scene::{Beat, Hold, Line, Scene};
use crate::verb::Verb;
use crate::{Character, Going, Heading, Make};
use crate::{HERO, Pace, Ripple, Shown, State, TICKS_PER_SECOND, TimeOfDay, Vec3};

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
    /// Everything that can be done to anything, in the order it is offered.
    pub(crate) verbs: Vec<Verb>,
    /// Everything that time does to anything.
    pub(crate) changes: Vec<Change>,
}

/// The most that a body can be from its middle to its edge, in metres. Two of them still fit beside each other where
/// people stop to talk.
const WIDEST: f64 = 0.4;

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
    /// From the middle of their body to its edge, in metres. Nobody walks through anybody.
    pub body: f64,
    /// Kilograms. It is what they put into whatever they walk into.
    pub weight: f64,
    /// What they do when they have no orders.
    pub habit: String,
    /// Why.
    pub wants: String,
    /// Whether they wander and chew.
    #[serde(default)]
    pub grazes: bool,
    /// What they do instead of following, for as long as they are looked at.
    #[serde(default)]
    pub when_seen: Option<String>,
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
    /// What the tide does in each light. The light is the story's clock.
    pub tide: BTreeMap<TimeOfDay, String>,
    /// Whole places that have been modelled, and where each stands.
    pub models: BTreeMap<String, Model>,
    /// When a place's nodes switch to simpler levels of detail.
    pub detail: Detail,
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
    /// What stops things that slide or fall, but not people: cloth, and the last few
    /// centimetres of what people squeeze past.
    pub(crate) barriers: Vec<Shape>,
    /// The things that have a make.
    pub(crate) furniture: Vec<Furniture>,
    /// The small spots that a quest needs. Nothing that is pushed stops on one.
    pub(crate) kept_clear: Vec<Vec3>,
}

impl Place {
    /// What something is built like, if it has a make. Then it is in the way, and
    /// can be pushed.
    #[must_use]
    pub fn make(&self, id: &str) -> Option<&Make> {
        self.furniture(id).map(|furniture| &furniture.make)
    }

    pub(crate) fn furniture(&self, id: &str) -> Option<&Furniture> {
        self.furniture.iter().find(|furniture| furniture.id == id)
    }
}

/// Where the model of a whole place stands on the map.
#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Model {
    /// The spot its own (0, 0, 0) is at.
    pub origin: String,
    /// Which way its far side is: degrees from north, through east. In glTF that
    /// is its local -Z.
    pub bearing: f64,
}

/// When a place's nodes switch to simpler levels of detail, for whoever draws
/// the game. The simulation never reads it.
#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Detail {
    /// Share of the picture's height a node's size covers when it drops to
    /// levels 1, 2 and 3.
    #[serde(default)]
    pub screen: Option<[f64; 3]>,
    /// Extra share above a threshold before switching back to a finer level, so
    /// walking past a line does not flicker.
    #[serde(default)]
    pub hysteresis: f64,
    /// Nodes that need another rule, such as merged batches whose bounds are
    /// wider than one plant or frond.
    #[serde(default, rename = "exception")]
    pub exceptions: Vec<DetailException>,
}

/// One override to [`Detail`]'s screen-size rule.
#[derive(Clone, Debug, PartialEq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct DetailException {
    /// Exact node name, or a prefix ending with `*`.
    pub nodes: String,
    /// Feature size to project instead of the node's bounding-box diameter, in
    /// metres.
    #[serde(default)]
    pub size: Option<f64>,
    /// Share of the picture's height for levels 1, 2 and 3 instead of the
    /// place's default.
    #[serde(default)]
    pub screen: Option<[f64; 3]>,
    /// Explicit distances for levels 1, 2 and 3, in metres.
    #[serde(default)]
    pub distances: Option<[f64; 3]>,
    /// Highest level of detail this node may drop to (0 keeps it at level 0).
    #[serde(default)]
    pub max_level: Option<u8>,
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

/// Something worth looking at. What can be done to it is in the verbs.
#[derive(Clone, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Thing {
    id: String,
    /// What to call it.
    pub name: String,
    /// Where, at first.
    #[serde(deserialize_with = "reading::read_point")]
    pub at: Vec3,
    /// How it is at first, in one word, if that can change.
    #[serde(default)]
    pub state: Option<String>,
    /// How far away it can be seen, in metres.
    #[serde(default = "across_the_yard")]
    pub range: f64,
    /// Whether it can be moved.
    #[serde(default)]
    pub loose: bool,
    /// What it is built like, by the id of its `[[make]]`. Without one, it isn't
    /// in the way and can't be pushed.
    #[serde(default)]
    make: Option<String>,
    /// The room it takes up, if it is solid and nobody can push it out of the way.
    #[serde(default)]
    pub solid: Option<Solid>,
    /// The word for how it is once it lies on its side, if it has a make.
    #[serde(default = "over")]
    over: String,
    /// The node that shows it in the model of its place, if it has one yet.
    #[serde(default)]
    pub node: Option<String>,
    /// Its own model, if it is a thing by itself.
    #[serde(default)]
    pub prop: Option<Prop>,
    /// How it looks in each state. See [`Thing::shown`].
    #[serde(default)]
    pub shows: BTreeMap<String, Vec<Shown>>,
}

/// The room that something long takes up on the ground as it lies there, such as a
/// log. Nothing slides through it, and nobody walks through it. Unlike an [`Obstacle`], it can be somewhere else
/// once it is in another state.
#[derive(Clone, Debug, PartialEq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Solid {
    /// The middles of its two ends, in metres east and north.
    pub ends: [[f64; 2]; 2],
    /// From the line between them to its side, in metres.
    pub radius: f64,
    /// How far it has moved in each state, in metres east and north. It is the same
    /// as what `shows` does to the model, and the loader holds them to each other.
    #[serde(default)]
    pub moved: BTreeMap<String, [f64; 2]>,
}

/// A model of one small thing, for whoever draws the game. The simulation never
/// reads it.
#[derive(Clone, Debug, PartialEq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Prop {
    /// The file, without its ending.
    pub model: String,
    /// The part of it to draw. Other things may share the file.
    pub node: String,
    /// How high it is as it lies there, in metres.
    pub high: f64,
    /// How wide his fingers close round it, in metres from its middle. Half of
    /// how high it is, unless this says so.
    #[serde(default)]
    pub grip: Option<f64>,
    /// How far his palm stays off it, in metres. Less than 0 is nearer than his
    /// fingers alone would bring it.
    #[serde(default)]
    pub above: f64,
}

impl Solid {
    /// Whether the numbers could be a log, and it is where it is drawn.
    fn check(&self, thing: &Thing) -> Result<(), String> {
        let [[x, y], [to_x, to_y]] = self.ends;
        let long = Vec3::new(x, y, 0.0).distance(Vec3::new(to_x, to_y, 0.0));

        if !(self.radius > 0.05 && long > 2.0 * self.radius && long <= 5.0) {
            return Err("`solid` is for something long. Its `radius` is more than 5 cm, and its `ends` are further \
                        apart than it is thick, and no more than 5 m"
                .to_owned());
        }

        if thing.loose || thing.make.is_some() {
            return Err("a thing that is `loose` or has a `make` can't be `solid` too".to_owned());
        }

        for state in thing.shows.keys().chain(self.moved.keys()) {
            let own = thing.shown(Some(state)).iter().filter(|shown| shown.node.is_none());
            let drawn = own.filter_map(|shown| shown.moved).fold([0.0, 0.0], |[x, y], by| [x + by.x, y + by.y]);

            if self.moved.get(state).copied().unwrap_or_default() != drawn {
                return Err(format!(
                    "`solid.moved` and `shows` have to move it by as much when it is \"{state}\", or somebody walks \
                     into nothing"
                ));
            }
        }

        Ok(())
    }
}

impl Thing {
    /// What to do to its model when it is like this. Nothing, if that is how the
    /// model rests.
    #[must_use]
    pub fn shown(&self, is: Option<&str>) -> &[Shown] {
        is.and_then(|is| self.shows.get(is)).map_or(&[], Vec::as_slice)
    }
}

fn over() -> String {
    "over".to_owned()
}

fn across_the_yard() -> f64 {
    crate::view::LOOK_RANGE
}

/// Shy leaves growing together.
#[derive(Clone, Debug)]
pub struct Patch {
    /// What to call it.
    pub name: String,
    /// The item you get by lifting one.
    pub gives: String,
    /// Where each leaf grows.
    pub leaves: Vec<Vec3>,
}

/// One thing that can be done, for whoever has to animate it.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Doing<'a> {
    /// The verb's id.
    pub id: &'a str,
    /// The word that an [`crate::Event`] calls it by.
    pub verb: &'a str,
    /// Everything it can be done to.
    pub on: Vec<&'a str>,
    /// The words by the button.
    pub prompt: &'a str,
    /// What his hands do, or his feet.
    pub hands: &'a str,
    /// How it disturbs the water.
    pub ripples: Vec<&'a Ripple>,
    /// How long the button has to stay down.
    pub hold_seconds: f64,
    /// How it goes when somebody copies him.
    pub copied: Option<&'a str>,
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
    /// The spots and things to sit on that it has. It doesn't stop whoever goes to one of them, or gets up from it.
    pub seats: Vec<String>,
}

impl Obstacle {
    /// Whether it stops somebody at all.
    pub(crate) fn is_in_the_way_of(&self, person: &Character) -> bool {
        // Somebody at its edge is off it. Rounding must not put them back on.
        const ON: f64 = BODY_RADIUS - 1e-6;

        let is_going_there =
            || matches!(&person.going, Some(Going { heading: Heading::Toward(to), .. }) if self.seats.contains(to));

        self.seats.is_empty() || !(is_going_there() || self.shape.is_between(person.at, person.at, ON))
    }

    /// Any circular obstacle as a body that never moves, so people steer round trunks of any width.
    pub(crate) fn circle(&self) -> Option<Body> {
        match self.shape {
            Shape::Circle { centre: [east, north], radius } => {
                Some(Body { at: Vec3::new(east, north, 0.0), radius, is_going: false })
            }
            _ => None,
        }
    }

    /// A slender post (`<= 0.5 m`), used by the automatic player to decide when a straight line still counts as clear.
    pub(crate) fn post(&self) -> Option<Body> {
        const WIDEST: f64 = 0.5;

        self.circle().filter(|body| body.radius <= WIDEST)
    }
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
                        let mut report = Report { file, problems: &mut problems };
                        let (place, verbs, changes) = read_place(entry, &mut report);
                        content.verbs.extend(read_verbs(verbs, &mut report));
                        content.changes.extend(read_changes(changes, &mut report));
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

        if problems.is_empty() {
            content.keep_spots_clear();

            Ok(content)
        } else {
            Err(Problems(problems))
        }
    }

    fn add_quest(&mut self, entry: QuestFile, report: &mut Report<'_>) {
        let QuestFile { quest, flags, verbs, changes, scenes } = entry;

        if self.quests.contains_key(&quest.id) {
            report.add(&quest.id, "another file already has a quest with this id");
        }

        for scene in scenes {
            let when = read_conditions(&scene.id, &scene.when, report);
            let holds = scene.holds.read();
            let mut beats = Vec::new();
            read_beats(&scene.id, scene.beats, &mut beats, report);

            match holds {
                Ok(holds) => {
                    self.scenes.push(Scene { id: scene.id, file: report.file.to_owned(), when, holds, beats });
                }
                Err(problem) => report.add(&scene.id, problem),
            }
        }

        self.verbs.extend(read_verbs(verbs, report));
        self.changes.extend(read_changes(changes, report));
        self.quests.insert(quest.id, Quest { title: quest.title, steps: quest.steps });
        self.flags.extend(flags);
    }

    /// Finds the small spots that somebody is sent to, or that something waits for
    /// somebody to get to.
    fn keep_spots_clear(&mut self) {
        let whens = (self.scenes.iter().map(|scene| &scene.when))
            .chain(self.verbs.iter().map(|verb| &verb.when))
            .chain(self.changes.iter().map(|change| &change.when));
        let near = whens.flatten().chain(self.waits()).filter_map(|condition| match condition.question().0 {
            Test::Near { what, .. } => Some(what),
            _ => None,
        });
        let sent = self.scenes.iter().flat_map(|scene| &scene.beats).flat_map(|beat| match beat {
            Beat::Order { enters, order, .. } => order.route.iter().chain(enters).collect(),
            _ => Vec::new(),
        });
        let needed: BTreeSet<String> = near.chain(sent).cloned().collect();

        for place in self.places.values_mut() {
            let small = place.spots.iter().filter(|(id, spot)| needed.contains(*id) && spot.radius <= A_PLACE_TO_STAND);

            place.kept_clear = small.map(|(_, spot)| spot.at).filter(|at| at.z <= 0.0).collect();
        }
    }

    /// Everything that a scene stops to wait for, or that hurries it up.
    fn waits(&self) -> impl Iterator<Item = &Condition> {
        let waits = self.scenes.iter().flat_map(|scene| &scene.beats).filter_map(|beat| match beat {
            Beat::Wait(wait) => Some(wait.until.iter().chain(wait.nudge.iter().flat_map(|nudge| &nudge.when))),
            _ => None,
        });

        waits.flatten()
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

            if !(person.weight > 0.0 && person.weight <= 300.0) {
                let problem = "weight must be more than 0, and no more than 300 kg".to_owned();
                problems.push(Problem { file: "cast.toml".to_owned(), at: Some(id.clone()), problem });
            }

            if !(person.body > 0.0 && person.body <= WIDEST) {
                let problem = format!("body must be more than 0, and no more than {WIDEST} m");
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

            for option in scene.beats.iter().flat_map(Beat::options_in_words) {
                unique(&scene.file, option, problems);
            }

            let mut report = Report { file: &scene.file, problems };

            for condition in &scene.when {
                report.check(&scene.id, condition.check(self));
            }

            report.check(&scene.id, self.check_hold(&scene.holds));
            self.check_beats(&scene.id, &scene.beats, &mut report);
        }

        for verb in &self.verbs {
            if verb.nth == 0 {
                unique(&verb.file, &verb.id, problems);
            }

            self.check_verb(verb, &mut Report { file: &verb.file, problems });
        }

        for change in &self.changes {
            self.check_change(change, &mut Report { file: &change.file, problems });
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
        }

        for (id, model) in &place.models {
            report.check(id, self.check_spot(&model.origin));
        }

        check_detail(&place.detail, report);

        for (id, thing) in &place.things {
            for how in thing.shows.keys() {
                report.check(id, self.check_how(id, how));
            }

            if let Some(solid) = &thing.solid {
                report.check(id, solid.check(thing));
            }

            // Without a word for how it stands, nothing could ever set it up.
            if thing.make.is_some() && thing.state.as_ref().is_none_or(|state| *state == thing.over) {
                report.add(
                    id,
                    format!("a thing with a `make` needs a `state` for how it stands, and not \"{}\"", thing.over),
                );
            }
        }
    }

    fn check_verb(&self, verb: &Verb, report: &mut Report<'_>) {
        report.check(&verb.id, self.check_findable(&verb.on));

        for condition in &verb.when {
            report.check(&verb.id, condition.check(self));

            if condition.is_about_the_prompt() {
                report.add(&verb.id, "a verb cannot wait for `prompt`, because it is what makes one");
            }
        }

        let copied = verb.copied.as_ref();
        let sends = verb.sends + copied.map_or(0.0, |copied| copied.sends);

        if (sends > 0.0 || verb.verb == "carry") && !self.is_loose(&verb.on) {
            report.add(&verb.id, format!("\"{}\" has to be `loose` before it can be moved", verb.on));
        }

        if verb.pushes > 0.0 && !self.places.values().any(|place| place.furniture(&verb.on).is_some()) {
            report.add(&verb.id, format!("\"{}\" has to have a `make` before it can be pushed", verb.on));
        }

        // She is four. Nothing she does can move the story on.
        if copied.is_some_and(|copied| copied.then.iter().any(|beat| matches!(beat, Beat::Quest { .. }))) {
            report.add(&verb.id, "only the boy can move a quest on, so it can't be under `copied`");
        }

        self.check_at_once(&verb.id, &verb.then, report);
        self.check_at_once(&verb.id, copied.map_or(&[], |copied| &copied.then), report);
    }

    fn check_change(&self, change: &Change, report: &mut Report<'_>) {
        for how in &change.from {
            report.check(&change.on, self.check_how(&change.on, how));
        }

        report.check(&change.on, change.by.as_ref().map_or(Ok(()), |who| self.check_person(who)));

        if change.by.as_deref() == Some(HERO) {
            report.add(&change.on, "`by` is for the others. What he does is a verb");
        }

        for condition in &change.when {
            report.check(&change.on, condition.check(self));
        }

        self.check_at_once(&change.on, &change.then, report);
    }

    /// Checks the beats of a `then`, which have no time to take.
    fn check_at_once(&self, at: &str, then: &[Beat], report: &mut Report<'_>) {
        if then.iter().any(|beat| beat.id().is_some() || matches!(beat, Beat::Holds(_))) {
            report.add(at, "`then` is for beats that happen at once. Let a scene wait for them, and do the talking");
        }

        self.check_beats(at, then, report);
    }

    /// The verbs that nobody and nothing will ever know about. That is no
    /// mistake, but it is a pity.
    #[must_use]
    pub fn unnoticed(&self) -> Vec<&str> {
        let mut ids: Vec<&str> =
            self.verbs.iter().filter(|verb| !self.is_noticed(verb)).map(|verb| verb.id.as_str()).collect();
        ids.dedup();

        ids
    }

    /// Whether he will ever hear of it again. It moves the story on, or puts
    /// something in his hands, or else a scene, another verb or time asks about
    /// it.
    fn is_noticed(&self, verb: &Verb) -> bool {
        let copied = verb.copied.as_ref().and_then(|copied| copied.becomes.as_ref());
        let pushed = self.over(&verb.on).filter(|_| verb.pushes > 0.0);
        let states = [verb.becomes.as_ref(), verb.meanwhile.as_ref(), copied, pushed].into_iter().flatten();
        // It may be something else that is different: a rope is let go, and it is
        // the canoe that anybody misses.
        let others = verb.then.iter().filter_map(|beat| match beat {
            Beat::Becomes { on, is, .. } => Some((on, is)),
            _ => None,
        });
        let leaves: Vec<(&String, &String)> = states.map(|how| (&verb.on, how)).chain(others).collect();
        let matters =
            |beat: &Beat| matches!(beat, Beat::Quest { .. } | Beat::Give(_) | Beat::Take { .. } | Beat::Startle(_));

        let mut asked = (self.scenes.iter().map(|scene| &scene.when))
            .chain(self.verbs.iter().filter(|other| other.id != verb.id).map(|verb| &verb.when))
            .chain(self.changes.iter().map(|change| &change.when))
            .flatten()
            .chain(self.waits());

        verb.then.iter().any(matters)
            || ["take", "carry"].contains(&verb.verb.as_str())
            || self.changes.iter().any(|change| change.from.iter().any(|how| leaves.contains(&(&change.on, how))))
            || asked.any(|condition| match condition.question() {
                (Test::Did { verb: id, .. }, _) => *id == verb.id,
                // "Is it still as it was?" is a way of asking, too.
                (Test::Is { what, how }, is_not) => {
                    leaves.contains(&(what, how)) || (is_not && leaves.iter().any(|(on, _)| *on == what))
                }
                _ => false,
            })
    }

    /// Checks everything a list of beats mentions. `at` is the scene or the verb
    /// they are in.
    fn check_beats(&self, at: &str, beats: &[Beat], report: &mut Report<'_>) {
        for beat in beats {
            match beat {
                Beat::Line(line) => report.check(&line.id, self.check_person(&line.who)),
                Beat::Choice(choice) => {
                    for what in choice.options.iter().flat_map(|option| &option.looks) {
                        report.check(&choice.id, self.check_findable(what));
                    }
                }
                Beat::Wait(wait) => {
                    for condition in wait.until.iter().chain(wait.nudge.iter().flat_map(|nudge| &nudge.when)) {
                        report.check(&wait.id, condition.check(self));
                    }
                }
                Beat::Quest { quest, step } => report.check(at, self.check_step(quest, step)),
                Beat::Remember(flag) => report.check(at, self.check_flag(flag)),
                Beat::Give(item) => report.check(at, self.check_item(item)),
                Beat::Take { what, to: None } => report.check(at, self.check_holdable(what)),
                Beat::Take { what, to: Some(who) } => {
                    report.check(at, self.check_person(who));

                    if !self.is_loose(what) {
                        report
                            .add(at, format!("\"{what}\" has to be a `loose` thing before somebody else can hold it"));
                    }
                }
                Beat::Becomes { on, .. } => report.check(at, self.check_findable(on)),
                Beat::Startle(plant) => report.check(at, self.check_plant(plant)),
                Beat::Hear { from: place, .. }
                | Beat::See { at: place, .. }
                | Beat::Ripple(Ripple { at: place, .. }) => {
                    report.check(at, self.check_findable(place));
                }
                Beat::Holds(hold) => report.check(at, self.check_hold(hold)),
                Beat::Order { who, enters, order } => {
                    report.check(at, self.check_person(who));

                    if who == HERO {
                        report.add(at, "only the player tells the hero what to do");
                    }

                    if order.pace == Pace::Trot && self.cast.get(who).is_some_and(|person| person.trot.is_none()) {
                        report.add(at, format!("\"{who}\" has no `trot` in cast.toml"));
                    }

                    for spot in order.route.iter().chain(enters) {
                        report.check(at, self.check_spot(spot));
                    }

                    report.check(at, self.check_order(order));
                }
                Beat::Light(_) | Beat::Jump(_) => {}
            }
        }
    }

    fn check_hold(&self, hold: &Hold) -> Result<(), String> {
        if let Hold::Near { who, .. } = hold { self.check_findable(who) } else { Ok(()) }
    }

    /// The names in an order that a saved game could get wrong too, apart from
    /// its route.
    pub(crate) fn check_order(&self, order: &crate::Order) -> Result<(), String> {
        order.look.as_ref().map_or(Ok(()), |what| self.check_findable(what))?;
        order.follow.as_ref().map_or(Ok(()), |whom| self.check_person(whom))?;
        order.carries.as_ref().map_or(Ok(()), |what| self.check_holdable(what))
    }

    /// Whether something can ever be like this.
    pub(crate) fn check_how(&self, id: &str, how: &str) -> Result<(), String> {
        self.check_findable(id)?;

        exists(self.states(id).any(|known| known == how), || format!("\"{id}\" is never \"{how}\""))
    }

    /// The word for something that lies on its side, if it can.
    fn over(&self, id: &str) -> Option<&String> {
        self.places.values().find_map(|place| Some(&place.furniture(id)?.over))
    }

    /// Every way something can be, starting with how it is at first. Some come up
    /// more than once.
    fn states<'a>(&'a self, id: &'a str) -> impl Iterator<Item = &'a str> {
        let at_first = self.places.values().filter_map(|place| place.things.get(id)?.state.as_deref());
        let beats = self.scenes.iter().flat_map(|scene| &scene.beats);
        let copied = self.verbs.iter().filter_map(|verb| verb.copied.as_ref());
        let beats = beats.chain(self.verbs.iter().flat_map(|verb| &verb.then));
        let beats = beats.chain(copied.flat_map(|copied| &copied.then));
        let beats = beats.chain(self.changes.iter().flat_map(|change| &change.then));
        let by_a_beat = beats.filter_map(move |beat| match beat {
            Beat::Becomes { on, is, .. } if on == id => Some(is.as_str()),
            _ => None,
        });
        let on_it = self.verbs.iter().filter(move |verb| verb.on == id);
        let by_a_verb = on_it.flat_map(|verb| {
            [&verb.meanwhile, &verb.becomes].into_iter().chain(verb.copied.as_ref().map(|copied| &copied.becomes))
        });
        let by_time = self.changes.iter().filter(move |change| change.on == id).map(|change| change.becomes.as_str());

        at_first
            .chain(self.over(id).map(String::as_str))
            .chain(by_a_beat)
            .chain(by_a_verb.filter_map(Option::as_deref))
            .chain(by_time)
    }

    /// Every state that nobody has said the look of, with the thing it is about.
    /// How a thing is at first is how its model rests, unless it says otherwise. A
    /// thing that lies on its side is its model on its side, and that isn't a look.
    #[must_use]
    pub fn unshown(&self) -> BTreeSet<(&str, &str)> {
        let things = self.places.values().flat_map(|place| &place.things);

        things
            .flat_map(|(id, thing)| {
                let is_at_first = |how: &str| thing.state.as_deref() == Some(how);
                let states = self.states(id).filter(move |how| {
                    !is_at_first(how) && self.over(id).is_none_or(|over| over != how) && !thing.shows.contains_key(*how)
                });

                states.map(move |how| (id.as_str(), how))
            })
            .collect()
    }

    pub(crate) fn check_person(&self, id: &str) -> Result<(), String> {
        exists(self.cast.contains_key(id), || format!("nobody in cast.toml is called \"{id}\""))
    }

    pub(crate) fn check_item(&self, id: &str) -> Result<(), String> {
        exists(self.items.contains_key(id), || format!("nothing in items.toml is called \"{id}\""))
    }

    /// Something that can be in somebody's hands.
    pub(crate) fn check_holdable(&self, id: &str) -> Result<(), String> {
        if self.is_loose(id) { Ok(()) } else { self.check_item(id) }
    }

    fn is_loose(&self, id: &str) -> bool {
        self.places.values().any(|place| place.things.get(id).is_some_and(|thing| thing.loose))
    }

    pub(crate) fn check_verb_id(&self, id: &str) -> Result<(), String> {
        exists(self.verb(id, None).is_some(), || format!("there is no verb called \"{id}\""))
    }

    pub(crate) fn check_tide(&self, tide: &str) -> Result<(), String> {
        exists(self.places.values().any(|place| place.tide.values().any(|known| known == tide)), || {
            format!("the tide is never \"{tide}\"")
        })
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

    /// Everything that can be done, once each, for whoever animates it.
    #[must_use]
    pub fn doings(&self) -> Vec<Doing<'_>> {
        let one_each = self.verbs.iter().filter(|verb| verb.nth == 0);

        one_each
            .map(|verb| Doing {
                id: &verb.id,
                verb: &verb.verb,
                on: self.verbs.iter().filter(|other| other.id == verb.id).map(|verb| verb.on.as_str()).collect(),
                prompt: &verb.prompt,
                hands: &verb.hands,
                ripples: verb.then.iter().filter_map(Beat::ripple).collect(),
                hold_seconds: f64::from(verb.ticks) / f64::from(TICKS_PER_SECOND),
                copied: verb.copied.as_ref().map(|copied| copied.hands.as_str()),
            })
            .collect()
    }

    /// The verb with this id, done to this. Without the thing, any of them.
    pub(crate) fn verb(&self, id: &str, on: Option<&str>) -> Option<&Verb> {
        self.verbs.iter().find(|verb| verb.id == id && on.is_none_or(|on| on == verb.on))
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

    /// Every choice there is, and the ids of everything that can be picked at it,
    /// all in the order the writer put them.
    #[must_use]
    pub fn choices(&self) -> Vec<(&str, Vec<&str>)> {
        let beats = self.scenes.iter().flat_map(|scene| &scene.beats);

        beats
            .filter_map(|beat| match beat {
                Beat::Choice(choice) => Some((choice.id.as_str(), choice.ids().collect())),
                _ => None,
            })
            .collect()
    }

    /// What an option says in its list, if it is not something to look at.
    #[must_use]
    pub fn words(&self, option: &str) -> Option<&str> {
        let beats = self.scenes.iter().flat_map(|scene| &scene.beats);
        let mut options =
            beats.filter_map(|beat| if let Beat::Choice(choice) = beat { Some(&choice.options) } else { None });

        options.find_map(|options| options.iter().find(|pick| pick.ids.iter().any(|id| id == option))?.words.as_deref())
    }

    /// What to look at to light up an option that has words too.
    #[must_use]
    pub fn marks(&self, option: &str) -> &[String] {
        let beats = self.scenes.iter().flat_map(|scene| &scene.beats);
        let choices = beats.filter_map(|beat| if let Beat::Choice(choice) = beat { Some(choice) } else { None });
        let mut options = choices.filter(|choice| choice.is_a_list()).flat_map(|choice| &choice.options);

        options.find(|pick| pick.ids.iter().any(|id| id == option)).map_or(&[], |pick| &pick.looks)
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

fn check_detail(detail: &Detail, report: &mut Report<'_>) {
    let valid_screen =
        |[a, b, c]: [f64; 3]| a.is_finite() && b.is_finite() && c.is_finite() && a > b && b > c && c > 0.0;
    let valid_distances =
        |[a, b, c]: [f64; 3]| a.is_finite() && b.is_finite() && c.is_finite() && a > 0.0 && a < b && b < c;

    if let Some(screen) = detail.screen
        && !valid_screen(screen)
    {
        report.add("detail", "`screen` needs three decreasing numbers above 0");
    }

    if !(detail.hysteresis.is_finite() && (0.0..=0.5).contains(&detail.hysteresis)) {
        report.add("detail", "`hysteresis` must be between 0 and 0.5");
    }

    for exception in &detail.exceptions {
        let pattern = exception.nodes.as_str();
        let trimmed = pattern.strip_suffix('*').unwrap_or(pattern);

        if trimmed.is_empty() || trimmed.contains('*') {
            report.add("detail.exception", format!("`nodes` pattern \"{pattern}\" must be a name or `prefix*`"));
        }

        let at = format!("detail.exception \"{pattern}\"");

        if exception.size.is_none()
            && exception.screen.is_none()
            && exception.distances.is_none()
            && exception.max_level.is_none()
        {
            report.add(&at, "needs at least one of `size`, `screen`, `distances` or `max_level`");
        }

        if exception.distances.is_some() && (exception.size.is_some() || exception.screen.is_some()) {
            report.add(&at, "`distances` cannot be combined with `size` or `screen`");
        }

        if let Some(size) = exception.size
            && !(size.is_finite() && size > 0.0)
        {
            report.add(&at, "`size` must be above 0");
        }

        if let Some(screen) = exception.screen
            && !valid_screen(screen)
        {
            report.add(&at, "`screen` needs three decreasing numbers above 0");
        }

        if let Some(distances) = exception.distances
            && !valid_distances(distances)
        {
            report.add(&at, "`distances` needs three increasing numbers above 0");
        }

        if let Some(max_level) = exception.max_level
            && max_level > 3
        {
            report.add(&at, "`max_level` must be from 0 to 3");
        }
    }
}
