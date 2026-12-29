//! What a person would see: worked out from the state each time, never stored,
//! so it cannot disagree with it.

use std::collections::BTreeSet;

use serde::Serialize;

use crate::{Content, HERO, Heading, Leaf, Pace, State, TICKS_PER_SECOND, TimeOfDay, Vec3, shy};

/// How far away something can be and still be looked at, in metres.
const LOOK_RANGE: f64 = 12.0;

/// How straight the look has to be: the cosine of 14 degrees.
const LOOK_STRAIGHT: f64 = 0.97;

/// How close the hands have to be to lift a leaf, in metres.
const REACH: f64 = 1.2;

/// The words by the button on the screen.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct Prompt {
    /// What it says.
    pub text: String,
    /// What it is about.
    pub target: String,
}

/// Everything about one moment, ready to show or to print.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct View {
    /// Ticks since the story began.
    pub tick: u64,
    /// The same, in seconds.
    pub seconds: f64,
    /// See [`State::hash`].
    pub hash: String,
    /// The map.
    pub place: String,
    /// The day of the story.
    pub day: u32,
    /// The light.
    pub time_of_day: TimeOfDay,
    /// Whether the player can walk.
    pub free: bool,
    /// What the button does now.
    pub prompt: Option<Prompt>,
    /// The scene that is playing.
    pub scene: Option<SceneView>,
    /// Quests that have begun.
    pub quests: Vec<QuestView>,
    /// What the world remembers.
    pub flags: BTreeSet<String>,
    /// Shy leaves, in the ground and in hand.
    pub plants: Vec<PlantView>,
    /// Everyone, and what they are up to.
    pub cast: Vec<PersonView>,
}

/// Where a scene has got to.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct SceneView {
    /// The scene.
    pub id: String,
    /// The line, choice or pause.
    pub at: String,
    /// Who is speaking.
    pub who: Option<String>,
    /// What they are saying.
    pub says: Option<String>,
    /// What can be picked, by looking at it.
    pub options: Vec<String>,
}

/// A quest that has begun.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct QuestView {
    /// The quest.
    pub id: String,
    /// Its title.
    pub title: String,
    /// The step it has reached.
    pub step: String,
    /// What the journal says.
    pub journal: Vec<String>,
}

/// A group of shy leaves.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct PlantView {
    /// The patch or the item.
    pub id: String,
    /// How many are open.
    pub open: usize,
    /// How many are shut.
    pub shut: usize,
    /// When the first will open, if they are all shut and nothing moves near.
    pub opens_in_seconds: Option<f64>,
}

/// The nearest named spot.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Near {
    /// The spot.
    pub id: String,
    /// How far to it, in metres. 0 when they are there.
    pub metres: f64,
}

/// One person or animal.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct PersonView {
    /// Who.
    pub id: String,
    /// What to call them.
    pub name: String,
    /// Where.
    pub at: Vec3,
    /// The nearest named spot.
    pub near: Option<Near>,
    /// How they are moving. `None` when they stand still.
    pub pace: Option<Pace>,
    /// Which way.
    pub heading: Option<Heading>,
    /// How long they have stood still.
    pub still_seconds: f64,
    /// What they are doing.
    pub doing: String,
    /// Why.
    pub why: String,
    /// What they are looking at.
    pub looking_at: Option<String>,
    /// What is in their hands.
    pub carrying: Vec<String>,
}

/// Ticks as seconds, for people to read.
fn seconds(ticks: u32) -> f64 {
    f64::from(ticks) / f64::from(TICKS_PER_SECOND)
}

impl State {
    /// The person, thing or patch that somebody is looking at: the one they
    /// face most squarely, near enough to see.
    #[must_use]
    pub fn looking_at<'a>(&'a self, content: &'a Content, who: &str) -> Option<&'a str> {
        let looker = self.cast.get(who)?;
        let place = content.place(self);
        let people = self.cast.keys().filter(|id| *id != who);
        let things = place.things.keys().chain(place.patches.keys());
        let mut best = None;

        for id in people.chain(things) {
            let Some((at, _)) = self.find(content, id, looker.at) else {
                continue;
            };

            // Right on top of it, there is no direction, and no doubt either.
            let straight = looker.at.direction_to(at).map_or(1.0, |to| to.x * looker.facing.x + to.y * looker.facing.y);
            let is_better = best.is_none_or(|(other, _)| straight > other);

            if is_better && straight >= LOOK_STRAIGHT && looker.at.distance(at) <= LOOK_RANGE {
                best = Some((straight, id.as_str()));
            }
        }

        best.map(|(_, id)| id)
    }

    /// What pressing the button would do now, if anything.
    #[must_use]
    pub fn prompt(&self, content: &Content) -> Option<Prompt> {
        // Cheap checks first: looking is the slow part, and this runs often.
        if let Some(choice) = self.choice(content) {
            let target = self.looking_at(content, HERO)?;
            let is_an_option = choice.things().any(|thing| thing == target);

            return is_an_option.then(|| Prompt { text: choice.prompt.clone(), target: target.to_owned() });
        }

        if self.is_held(content) {
            return None;
        }

        let target = self.looking_at(content, HERO)?;
        let patch = content.place(self).patches.get(target)?;
        let leaf = self.find(content, target, self.hero().at)?.0;
        let is_in_reach = self.plant(target)?.any_open() && self.hero().at.distance(leaf) <= REACH;
        let is_wanted = patch.take_when.iter().all(|condition| condition.holds(self, content));

        (is_in_reach && is_wanted).then(|| Prompt { text: patch.prompt.clone(), target: target.to_owned() })
    }

    /// Everything about this moment.
    #[must_use]
    pub fn view(&self, content: &Content) -> View {
        let in_hand = self.hero().carrying.iter().filter_map(|carried| Some((&carried.item, carried.plant.as_ref()?)));

        View {
            tick: self.tick,
            seconds: seconds(u32::try_from(self.tick).unwrap_or(u32::MAX)),
            hash: self.hash(),
            place: self.place.clone(),
            day: self.day,
            time_of_day: self.time_of_day,
            free: !self.is_held(content),
            prompt: self.prompt(content),
            scene: self.view_scene(content),
            quests: self.quests.iter().filter_map(|(id, step)| view_quest(content, id, step)).collect(),
            flags: self.flags.clone(),
            plants: self
                .plants
                .iter()
                .chain(in_hand)
                .map(|(id, plants)| PlantView {
                    id: id.clone(),
                    open: plants.leaves.iter().filter(|leaf| **leaf == Leaf::Open).count(),
                    shut: plants.leaves.iter().filter(|leaf| **leaf == Leaf::Shut).count(),
                    opens_in_seconds: shy::opens_in(plants).map(seconds),
                })
                .collect(),
            cast: self.cast.keys().filter_map(|who| self.view_person(content, who)).collect(),
        }
    }

    fn view_scene(&self, content: &Content) -> Option<SceneView> {
        let playing = self.scene.as_ref()?;
        let line = content.line(&playing.at);

        Some(SceneView {
            id: playing.scene.clone(),
            at: playing.at.clone(),
            who: line.map(|line| line.who.clone()),
            says: line.map(|line| line.says.clone()),
            options: content.options(&playing.at).into_iter().map(str::to_owned).collect(),
        })
    }

    /// One person, and what they are doing and why.
    #[must_use]
    pub fn view_person(&self, content: &Content, who: &str) -> Option<PersonView> {
        let person = self.cast.get(who)?;
        let entry = content.cast.get(who)?;
        let (doing, why) = match &person.order {
            Some(order) => (order.doing.clone(), order.why.clone()),
            None if who == HERO => self.view_errand(content),
            None => (entry.habit.clone(), entry.wants.clone()),
        };

        Some(PersonView {
            id: who.to_owned(),
            name: entry.name.clone(),
            at: person.at,
            near: self.nearest_spot(content, person.at),
            pace: person.going.as_ref().map(|going| going.pace),
            heading: person.going.as_ref().map(|going| going.heading.clone()),
            still_seconds: seconds(person.still_ticks),
            doing,
            why,
            looking_at: self.looking_at(content, who).map(str::to_owned),
            carrying: person.carrying.iter().map(|carried| carried.item.clone()).collect(),
        })
    }

    /// The hero does what the player says, so his reason is the latest quest
    /// that is not finished.
    fn view_errand(&self, content: &Content) -> (String, String) {
        let hero = &content.cast[HERO];
        let errand = self
            .quests
            .iter()
            .filter_map(|(id, step)| Some((id, step, content.quests.get(id)?)))
            .rfind(|(_, step, quest)| quest.steps.last().is_some_and(|last| last.id != **step));

        match errand {
            Some((id, step, quest)) => (
                format!("on \"{}\", at the step {id} {step}", quest.title),
                quest.journal(step).pop().unwrap_or_else(|| hero.wants.clone()),
            ),
            None => (hero.habit.clone(), hero.wants.clone()),
        }
    }

    /// Small spots win over the wide landmarks around them.
    fn nearest_spot(&self, content: &Content, from: Vec3) -> Option<Near> {
        let spots = content.place(self).spots.iter();
        let (id, spot) =
            spots.min_by(|(_, one), (_, other)| from.distance(one.at).total_cmp(&from.distance(other.at)))?;

        Some(Near { id: id.clone(), metres: (from.distance(spot.at) - spot.radius).max(0.0) })
    }
}

fn view_quest(content: &Content, id: &str, step: &str) -> Option<QuestView> {
    let quest = content.quests.get(id)?;

    Some(QuestView {
        id: id.to_owned(),
        title: quest.title.clone(),
        step: step.to_owned(),
        journal: quest.journal(step),
    })
}

impl crate::content::Quest {
    /// What the journal says once the quest has reached a step.
    fn journal(&self, reached: &str) -> Vec<String> {
        let last = self.steps.iter().position(|step| step.id == reached).unwrap_or(0);

        self.steps.iter().take(last + 1).filter_map(|step| step.journal.clone()).collect()
    }
}
