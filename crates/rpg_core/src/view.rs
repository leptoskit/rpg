//! What a person would see: worked out from the state each time, never stored,
//! so it cannot disagree with it.

use std::collections::BTreeSet;

use serde::Serialize;

use crate::{Character, Content, HERO, Heading, Leaf, Pace, Shown, State, TICKS_PER_SECOND, TimeOfDay, Vec3, shy};

/// How far away something can be and still be looked at, in metres, unless the
/// map says otherwise.
pub(crate) const LOOK_RANGE: f64 = 12.0;

/// How straight the look has to be: the cosine of 14 degrees.
const LOOK_STRAIGHT: f64 = 0.97;

/// The words by the button on the screen.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct Prompt {
    /// The id of the verb, or of the option it picks.
    pub id: String,
    /// The word for what it does.
    pub verb: String,
    /// What it says.
    pub text: String,
    /// What it is about.
    pub target: String,
    /// How long the button has to be held. 0 is a tap.
    pub hold_ticks: u32,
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
    /// Whether they have stopped talking until he comes back.
    pub away: bool,
    /// What the button does now. A thing with several verbs has several.
    pub prompts: Vec<Prompt>,
    /// How long the button has been held on something, and how long it has to be.
    pub held_seconds: Option<[f64; 2]>,
    /// The scene that is playing.
    pub scene: Option<SceneView>,
    /// Quests that have begun.
    pub quests: Vec<QuestView>,
    /// What the world remembers.
    pub flags: BTreeSet<String>,
    /// Shy leaves, in the ground and in hand.
    pub plants: Vec<PlantView>,
    /// Things that can change, and how they are.
    pub things: Vec<ThingView>,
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
    /// What can be picked.
    pub options: Vec<OptionView>,
}

/// One option of a choice.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct OptionView {
    /// Its id. Without words, it is something to look at.
    pub id: String,
    /// What it says in the list.
    pub words: Option<String>,
    /// Looking at any of these lights it up.
    pub looks: Vec<String>,
    /// Whether the button would pick this one.
    pub current: bool,
}

/// Something that is not only scenery.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct ThingView {
    /// The thing.
    pub id: String,
    /// How it is.
    pub is: Option<String>,
    /// Where it is. The middle of it, if it lies on its side.
    pub at: Vec3,
    /// The way it lies, if it lies on its side: from its feet to its top.
    pub over: Option<Vec3>,
    /// The node that shows it, if it has one.
    pub node: Option<String>,
    /// What to do to that node, and to the ground there.
    pub shows: Vec<Shown>,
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
        self.facing(content, who, |_| true)
    }

    /// The same, but only out of some of them.
    pub(crate) fn facing<'a>(
        &'a self,
        content: &'a Content,
        who: &str,
        counts: impl Fn(&str) -> bool,
    ) -> Option<&'a str> {
        let looker = self.cast.get(who)?;
        let place = content.place(self);
        let people = self.cast.iter().filter(|(id, _)| *id != who && counts(id));
        let people = people.map(|(id, person)| (id, person.at, LOOK_RANGE));
        // What he sits on is under him, and what he carries is at his side. They
        // would be in the way of everything else.
        let with_him = [looker.sits_on.as_deref(), self.in_hand(who)];
        let things = place.things.iter().filter(|(id, _)| !with_him.contains(&Some(id.as_str())) && counts(id));
        let things = things.map(|(id, thing)| (id, self.now_at(id, thing), thing.range));
        let patches = place.patches.keys().filter(|id| counts(id));
        let patches = patches.filter_map(|id| Some((id, self.find(content, id, looker.at)?.0, LOOK_RANGE)));
        let mut best = None;

        for (id, at, range) in people.chain(things).chain(patches) {
            let straight = looker.sees(at, range);

            if let Some(straight) = straight.filter(|straight| best.is_none_or(|(other, _)| *straight > other)) {
                best = Some((straight, id.as_str()));
            }
        }

        best.map(|(_, id)| id)
    }

    /// Whether this is what somebody is looking at. It is nearly always out of
    /// sight, and then there is no need to look through everything else.
    pub(crate) fn is_looking_at(&self, content: &Content, who: &str, what: &str) -> bool {
        let Some(looker) = self.cast.get(who) else {
            return false;
        };

        let range = content.place(self).things.get(what).map_or(LOOK_RANGE, |thing| thing.range);
        let is_in_sight = self.find(content, what, looker.at).is_some_and(|(at, _)| looker.sees(at, range).is_some());

        is_in_sight && self.looking_at(content, who) == Some(what)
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
            away: self.is_away(),
            prompts: self.prompts(content),
            held_seconds: self.pressing.as_ref().filter(|pressing| pressing.approach.is_none()).and_then(|pressing| {
                Some([seconds(pressing.ticks), seconds(content.verb(&pressing.verb, pressing.on.as_deref())?.ticks)])
            }),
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
            things: self.view_things(content),
            cast: self.cast.keys().filter_map(|who| self.view_person(content, who)).collect(),
        }
    }

    fn view_scene(&self, content: &Content) -> Option<SceneView> {
        let playing = self.scene.as_ref()?;
        let line = content.line(&playing.at);
        let choice = self.choice(content);
        let picked = choice.and_then(|choice| self.choice_prompt(content, choice)).map(|prompt| prompt.id);
        let options = choice.iter().flat_map(|choice| &choice.options);
        let options = options.flat_map(|option| option.ids.iter().map(move |id| (id, option)));

        Some(SceneView {
            id: playing.scene.clone(),
            at: playing.at.clone(),
            who: line.map(|line| line.who.clone()),
            says: line.map(|line| line.says.clone()),
            options: options
                .map(|(id, option)| OptionView {
                    id: id.clone(),
                    words: option.words.clone(),
                    looks: option.looks.clone(),
                    current: picked.as_ref() == Some(id),
                })
                .collect(),
        })
    }

    fn view_things(&self, content: &Content) -> Vec<ThingView> {
        let things = &content.place(self).things;
        let is_scenery = |id: &str| things.get(id).is_some_and(|thing| thing.state.is_none() && !thing.loose);
        let ids: BTreeSet<&String> = things.keys().filter(|id| !is_scenery(id)).chain(self.things.keys()).collect();

        ids.into_iter()
            .filter_map(|id| {
                let is = self.how_is(content, id);
                let thing = things.get(id);

                Some(ThingView {
                    id: id.clone(),
                    is: is.map(str::to_owned),
                    at: self.locate(content, id)?,
                    over: self.things.get(id).and_then(|thing| thing.over),
                    node: thing.and_then(|thing| thing.node.clone()),
                    shows: thing.map_or(&[][..], |thing| thing.shown(is)).to_vec(),
                })
            })
            .collect()
    }

    /// One person, and what they are doing and why.
    #[must_use]
    pub fn view_person(&self, content: &Content, who: &str) -> Option<PersonView> {
        let person = self.cast.get(who)?;
        let entry = content.cast.get(who)?;
        let (doing, why) = match &person.order {
            _ if self.is_off_to(who).is_some() => {
                let on = self.is_off_to(who).unwrap_or_default();

                (format!("going over to put {} right", content.name(on)), "Nobody else has.".to_owned())
            }
            Some(order) => match self.copied(content, who) {
                Some((_, copied)) => (copied.hands.clone(), "He did it first.".to_owned()),
                None if self.is_hiding(content, who) => (entry.when_seen.clone()?, order.why.clone()),
                None => (order.doing.clone(), order.why.clone()),
            },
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
            carrying: person
                .carrying
                .iter()
                .map(|carried| carried.item.as_str())
                .chain(self.in_hand(who))
                .map(str::to_owned)
                .collect(),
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

impl Character {
    /// How squarely they face something, up to 1. `None` when it is out of
    /// sight.
    fn sees(&self, at: Vec3, range: f64) -> Option<f64> {
        // Right on top of it, there is no direction, and no doubt either.
        let straight = self.at.look_to(at).map_or(1.0, |to| to.agrees(self.facing));

        (straight >= LOOK_STRAIGHT && self.at.distance(at) <= range).then_some(straight)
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
