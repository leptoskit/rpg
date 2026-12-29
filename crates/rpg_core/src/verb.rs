//! What the player can do to things, animals and people.
//!
//! All of it is written in the content files, as `[[verb]]` entries. One says
//! what it is on, what it needs, how long the button is held, and what it
//! leaves behind. The word itself, such as `press` or `give`, goes out in an
//! [`Event`] for animation, sound and physics to follow.
//!
//! So a new verb is a new entry. Only one that does something no beat can do
//! needs code, and that is a small function in [`State::finish`].

use serde::{Deserialize, Serialize};

use crate::condition::Condition;
use crate::scene::Beat;
use crate::{Carried, Content, Event, HERO, Leaf, Plants, Prompt, State, Vec3};

/// How close the hands have to be, in metres, unless the verb says otherwise.
pub(crate) const REACH: f64 = 1.2;

/// One thing that can be done to something.
#[derive(Clone, Debug)]
pub(crate) struct Verb {
    pub(crate) id: String,
    /// The file it came from, for error messages.
    pub(crate) file: String,
    /// The thing, animal, person or patch it is done to.
    pub(crate) on: String,
    /// The word for it.
    pub(crate) verb: String,
    /// The words by the button.
    pub(crate) prompt: String,
    pub(crate) when: Vec<Condition>,
    /// In metres.
    pub(crate) reach: f64,
    /// How long the button is held. 0 is a tap.
    pub(crate) ticks: u32,
    /// How the thing is while the button is held.
    pub(crate) meanwhile: Option<String>,
    /// How the thing is afterwards.
    pub(crate) becomes: Option<String>,
    /// Whether it can be done while a scene keeps him where he is.
    pub(crate) even_held: bool,
    /// What else changes.
    pub(crate) then: Vec<Beat>,
}

/// What has changed about a thing. Whatever is left out is as the content says.
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Changed {
    /// How it is now, in the word the content uses.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub is: Option<String>,
    /// Where it came to rest.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub at: Option<Vec3>,
}

/// The button is down, and has to stay down for a while longer.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Pressing {
    /// The verb's id.
    pub verb: String,
    /// How long it has been down.
    pub ticks: u32,
    /// How the thing was before, for when he lets go.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub was: Option<String>,
}

impl State {
    /// How a thing is, in the word the content uses, if it has one.
    #[must_use]
    pub fn how_is<'a>(&'a self, content: &'a Content, id: &str) -> Option<&'a str> {
        let now = self.things.get(id).and_then(|thing| thing.is.as_ref());
        let at_first = || content.place(self).things.get(id)?.state.as_ref();

        now.or_else(at_first).map(String::as_str)
    }

    pub(crate) fn change(&mut self, id: &str, is: Option<String>) {
        self.things.entry(id.to_owned()).or_default().is = is;
    }

    /// Everything the button could do now. A thing with several verbs has
    /// several, in the order the content lists them.
    #[must_use]
    pub fn prompts(&self, content: &Content) -> Vec<Prompt> {
        if let Some(choice) = self.choice(content) {
            return self.choice_prompt(content, choice).into_iter().collect();
        }

        let is_held = self.is_held(content);
        let Some(target) = self.looking_at(content, HERO) else {
            return Vec::new();
        };

        content
            .verbs
            .iter()
            .filter(|verb| verb.on == target && (verb.even_held || !is_held))
            .filter(|verb| self.is_in_reach(content, verb))
            .filter(|verb| verb.when.iter().all(|condition| condition.holds(self, content)))
            .map(|verb| Prompt {
                id: verb.id.clone(),
                verb: verb.verb.clone(),
                text: verb.prompt.clone(),
                target: target.to_owned(),
                hold_ticks: verb.ticks,
            })
            .collect()
    }

    /// The first of [`State::prompts`].
    #[must_use]
    pub fn prompt(&self, content: &Content) -> Option<Prompt> {
        self.prompts(content).into_iter().next()
    }

    fn is_in_reach(&self, content: &Content, verb: &Verb) -> bool {
        // Shut leaves give nothing to hold on to.
        let is_shut = self.plants.get(&verb.on).is_some_and(|plants| !plants.any_open());
        let hands = self.hero().at;

        !is_shut && self.find(content, &verb.on, hands).is_some_and(|(at, _)| hands.distance(at) <= verb.reach)
    }

    /// The button goes down, and comes straight up again unless he keeps it.
    pub(crate) fn press(
        &mut self,
        content: &Content,
        word: Option<&str>,
        keeps: bool,
        events: &mut Vec<Event>,
    ) -> Result<(), String> {
        if self.pressing.is_some() {
            return Err("the button is already down. `release` lets go".to_owned());
        }

        let prompts = self.prompts(content);
        let prompt = prompts.into_iter().find(|prompt| word.is_none_or(|word| prompt.verb == word));
        let prompt = prompt.ok_or_else(|| match word {
            Some(word) => format!("there is nothing to {word} here"),
            None => "there is nothing to use here".to_owned(),
        })?;

        if self.choice(content).is_some() {
            return self.pick(content, &prompt.id, events);
        }

        let verb = content.verb(&prompt.id).ok_or("there is nothing to use here")?;

        if verb.ticks == 0 {
            self.finish(content, verb, events);
            return Ok(());
        }

        if !keeps {
            return Err("this one has to be held. Try `hold`, and `release` to let go".to_owned());
        }

        let was = self.things.get(&verb.on).and_then(|thing| thing.is.clone());
        self.pressing = Some(Pressing { verb: verb.id.clone(), ticks: 0, was });
        self.hero_mut().going = None;
        events.push(Event::Began { verb: verb.verb.clone(), on: verb.on.clone() });

        if verb.meanwhile.is_some() {
            self.change(&verb.on, verb.meanwhile.clone());
        }

        Ok(())
    }

    /// The button comes up. If that was too soon, everything is as it was.
    pub(crate) fn let_go(&mut self, content: &Content, events: &mut Vec<Event>) {
        let Some(pressing) = self.pressing.take() else {
            return;
        };

        let Some(verb) = content.verb(&pressing.verb) else {
            return;
        };

        if verb.meanwhile.is_some() {
            self.change(&verb.on, pressing.was);
        }

        events.push(Event::LetGo { verb: verb.verb.clone(), on: verb.on.clone() });
    }

    /// Another tick with the button down. He may look about, but not walk off.
    pub(crate) fn keep_pressing(&mut self, content: &Content, events: &mut Vec<Event>) {
        let verb = self.pressing.as_ref().and_then(|pressing| content.verb(&pressing.verb));
        let Some(verb) = verb else {
            return;
        };

        if !self.is_in_reach(content, verb) {
            self.let_go(content, events);
            return;
        }

        if let Some(pressing) = &mut self.pressing {
            pressing.ticks += 1;

            if pressing.ticks >= verb.ticks {
                self.pressing = None;
                self.finish(content, verb, events);
            }
        }
    }

    /// It is done. Most verbs only change what their entry says they change.
    fn finish(&mut self, content: &Content, verb: &Verb, events: &mut Vec<Event>) {
        if verb.becomes.is_some() {
            self.change(&verb.on, verb.becomes.clone());
        }

        events.push(Event::Did { verb: verb.verb.clone(), on: verb.on.clone(), is: verb.becomes.clone() });

        match verb.verb.as_str() {
            "take" => self.lift_leaf(content, &verb.on, events),
            "sit" => self.sit(content, &verb.on),
            _ => {}
        }

        for beat in &verb.then {
            self.do_beat(content, beat, events);
        }
    }

    /// Takes the nearest open leaf out of a patch. Other things are not leaves.
    fn lift_leaf(&mut self, content: &Content, id: &str, events: &mut Vec<Event>) {
        let hands = self.hero().at;
        let (Some(patch), Some(plants)) = (content.place(self).patches.get(id), self.plants.get_mut(id)) else {
            return;
        };

        let Some(nearest) = plants.nearest(&patch.leaves, hands, |leaf| leaf == Leaf::Open) else {
            return;
        };

        plants.leaves[nearest] = Leaf::Taken;

        // It takes both hands, so he stops to do it.
        let hero = self.hero_mut();
        hero.going = None;
        hero.carrying.push(Carried { item: patch.gives.clone(), plant: Some(Plants::open(1)) });
        events.push(Event::Gained { item: patch.gives.clone() });
    }

    /// He sits until he next sets off.
    fn sit(&mut self, content: &Content, id: &str) {
        let Some(seat) = self.locate(content, id) else {
            return;
        };

        let hero = self.hero_mut();
        hero.going = None;
        hero.at = Vec3::new(seat.x, seat.y, hero.at.z);
        hero.sits_on = Some(id.to_owned());
    }

    /// The engine says where something stopped rolling. What happened on the
    /// way is its business. Where it is now is ours, or a replay would differ.
    pub(crate) fn come_to_rest(
        &mut self,
        content: &Content,
        id: &str,
        at: Vec3,
        events: &mut Vec<Event>,
    ) -> Result<(), String> {
        let place = content.place(self);
        let thing = place.things.get(id).ok_or_else(|| format!("there is no thing called \"{id}\" here"))?;

        if !thing.loose {
            return Err(format!("{} is not `loose`, so it cannot have moved", thing.name));
        }

        if at.x < 0.0 || at.y < 0.0 || at.x > place.size[0] || at.y > place.size[1] {
            return Err("that is off the map".to_owned());
        }

        self.things.entry(id.to_owned()).or_default().at = Some(at);
        events.push(Event::CameToRest { thing: id.to_owned(), at });

        Ok(())
    }
}
