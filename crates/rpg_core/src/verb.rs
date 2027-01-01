//! What the player can do to things, animals and people.
//!
//! All of it is written in the content files, as `[[verb]]` entries. One says
//! what it is on, what it needs, where he stands for it, what his hands do, how long
//! the button is held, and what it leaves behind. The word itself, such as `press` or `give`, goes
//! out in an [`Event`] for animation, sound and physics to follow.
//!
//! So a new verb is a new entry. Only one that does something no beat can do
//! needs code, and that is a small function in [`State::finish`]. There are
//! five: `take`, `sit`, `climb`, `carry` and `throw`.

use serde::{Deserialize, Serialize};

use crate::approach::Stances;
use crate::condition::Condition;
use crate::copy::Copied;
use crate::scene::Beat;
use crate::{Approach, Carried, Content, Event, Falling, HERO, Leaf, Plants, Prompt, State, Vec3};

/// How close the hands have to be, in metres, unless the verb says otherwise.
pub(crate) const REACH: f64 = 1.2;

/// How far out of his way something can be and still be at hand, in metres. It
/// is a step or two.
const A_STEP_ASIDE: f64 = 2.0;

/// One thing that can be done to something.
#[derive(Clone, Debug)]
pub(crate) struct Verb {
    pub(crate) id: String,
    /// The file it came from, for error messages.
    pub(crate) file: String,
    /// The thing, animal, person or patch it is done to. An entry for several
    /// becomes several of these, with one id.
    pub(crate) on: String,
    /// Which of them this is, from 0.
    pub(crate) nth: usize,
    /// The word for it.
    pub(crate) verb: String,
    /// The words by the button.
    pub(crate) prompt: String,
    /// What his hands do, or his feet, for whoever animates it.
    pub(crate) hands: String,
    pub(crate) when: Vec<Condition>,
    /// In metres.
    pub(crate) reach: f64,
    /// How long the button is held. 0 is a tap.
    pub(crate) ticks: u32,
    /// Where he stands for it, if it takes more than an arm. That is always a tap.
    pub(crate) stances: Option<Stances>,
    /// How the thing is while the button is held.
    pub(crate) meanwhile: Option<String>,
    /// How the thing is afterwards.
    pub(crate) becomes: Option<String>,
    /// Whether it can be done while a scene keeps him where he is.
    pub(crate) even_held: bool,
    /// How far it sends a loose thing, in metres.
    pub(crate) sends: f64,
    /// How hard it pushes something with a make, in newton seconds.
    pub(crate) pushes: f64,
    /// What else changes.
    pub(crate) then: Vec<Beat>,
    /// How it goes when somebody who follows him does it after him.
    pub(crate) copied: Option<Copied>,
}

/// What has changed about a thing. Whatever is left out is as the content says.
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Changed {
    /// How it is now, in the word the content uses.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub is: Option<String>,
    /// The tick it became so. Time works on things from there.
    #[serde(default, skip_serializing_if = "is_the_start")]
    pub since: u64,
    /// Where it came to rest. The middle of it, if it lies on its side.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub at: Option<Vec3>,
    /// The way it lies, if it lies on its side: from its feet to its top, one metre
    /// long. Left out, it stands.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub over: Option<Vec3>,
    /// It is still on its way down.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub falling: Option<Falling>,
    /// The last tick that somebody pushed it along.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub slid: Option<u64>,
    /// Where the rules had it, if the engine has said since that it stopped
    /// somewhere else.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ours: Option<Vec3>,
    /// Who has it in their hands.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub held_by: Option<String>,
}

#[expect(clippy::trivially_copy_pass_by_ref, reason = "serde asks for a reference")]
fn is_the_start(tick: &u64) -> bool {
    *tick == 0
}

/// The button is down, and has to stay down for a while longer. Or it was only a
/// tap, and he is on his way to what he means to do.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Pressing {
    /// The verb's id.
    pub verb: String,
    /// What it is being done to. Left out, the only thing it can be done to.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub on: Option<String>,
    /// How long it has been down, or how long ago the tap was.
    pub ticks: u32,
    /// Where he goes for it, if it is a tap that he has to go somewhere for. Then
    /// it makes no difference that the button is up.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub approach: Option<Approach>,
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
        let thing = self.things.entry(id.to_owned()).or_default();

        thing.is = is;
        thing.since = self.tick;
    }

    /// Everything the button could do now. A thing with several verbs has
    /// several, in the order the content lists them. What can be done with the
    /// thing in his hands comes last.
    #[must_use]
    pub fn prompts(&self, content: &Content) -> Vec<Prompt> {
        if let Some(choice) = self.choice(content) {
            return self.choice_prompt(content, choice).into_iter().collect();
        }

        let is_held = self.is_held(content);
        let on_offer = |verb: &&Verb| {
            (verb.even_held || !is_held)
                && self.can_reach(content, verb, 0.0)
                && self.is_wanted(content, verb)
                && self.has_a_stance(content, verb)
        };
        let on_offer: Vec<&Verb> = content.verbs.iter().filter(on_offer).collect();
        // Whatever he can do nothing with is never in the way.
        let faced = self.facing(content, HERO, |id| on_offer.iter().any(|verb| verb.on == id));
        let with = |target| on_offer.iter().filter(move |verb| Some(verb.on.as_str()) == target);

        with(faced)
            .chain(with(self.in_hand(HERO)))
            .map(|verb| Prompt {
                id: verb.id.clone(),
                verb: verb.verb.clone(),
                text: verb.prompt.clone(),
                target: verb.on.clone(),
                hold_ticks: verb.ticks,
            })
            .collect()
    }

    /// The first of [`State::prompts`].
    #[must_use]
    pub fn prompt(&self, content: &Content) -> Option<Prompt> {
        self.prompts(content).into_iter().next()
    }

    /// Whether this is a moment for it.
    pub(crate) fn is_wanted(&self, content: &Content, verb: &Verb) -> bool {
        let has_what_it_takes = match verb.verb.as_str() {
            "throw" => self.in_hand(HERO).is_some(),
            "carry" => self.things.get(&verb.on).is_none_or(|thing| thing.held_by.is_none()),
            _ => true,
        };
        // Nobody can push what somebody sits on.
        let has_what_it_takes = has_what_it_takes && (verb.pushes <= 0.0 || !self.is_sat_on(&verb.on));

        has_what_it_takes
            && verb.when.iter().all(|condition| condition.holds(self, content))
            && self.has_room_to_be(content, &verb.on, verb.becomes.as_deref())
    }

    /// Whether he is close enough, or would be after going this much further.
    pub(crate) fn can_reach(&self, content: &Content, verb: &Verb, further: f64) -> bool {
        // Shut leaves give nothing to hold on to.
        if self.plants.get(&verb.on).is_some_and(|plants| !plants.any_open()) {
            return false;
        }

        self.distance(content, HERO, &verb.on).is_some_and(|distance| distance <= verb.reach + further)
    }

    /// Whether there is anything for him to do here: something to pick, or
    /// something to touch within a step or two. He may not have seen it yet.
    #[must_use]
    pub fn has_something_to_do(&self, content: &Content) -> bool {
        if self.pressing.is_some() || self.choice(content).is_some() {
            return true;
        }

        let is_held = self.is_held(content);
        let further = if is_held { 0.0 } else { A_STEP_ASIDE };

        // What is in his hands is always within reach, and nobody offers it to him.
        let in_hand = self.in_hand(HERO);

        content.verbs.iter().any(|verb| {
            (verb.even_held || !is_held)
                && in_hand != Some(verb.on.as_str())
                && self.can_reach(content, verb, further)
                && self.is_wanted(content, verb)
        })
    }

    /// The button goes down, and comes straight up again unless he keeps it.
    pub(crate) fn press(
        &mut self,
        content: &Content,
        word: Option<&str>,
        keeps: bool,
        events: &mut Vec<Event>,
    ) -> Result<(), String> {
        if self.is_approaching() {
            return Err("he is on his way to do something. `walk` or `run` calls it off".to_owned());
        }

        if self.pressing.is_some() {
            return Err("the button is already down. `release` lets go".to_owned());
        }

        let prompts = self.prompts(content);
        // The id is that one and no other. Several can have the same word, for several people to give something to.
        let by_id = prompts.iter().find(|prompt| word == Some(prompt.id.as_str()));
        let prompt = by_id.or_else(|| prompts.iter().find(|prompt| word.is_none_or(|word| prompt.verb == word)));
        let prompt = prompt.ok_or_else(|| match word {
            Some(word) => format!("there is nothing to {word} here"),
            None => "there is nothing to use here".to_owned(),
        })?;

        if self.choice(content).is_some() {
            return self.pick(content, &prompt.id, events);
        }

        let verb = content.verb(&prompt.id, Some(&prompt.target)).ok_or("there is nothing to use here")?;

        if verb.stances.is_some() {
            let approach = self.approach_to(content, verb).ok_or("he can't get at it from here")?;
            self.get_off(events);
            self.start_on(verb, Some(approach), events);

            return Ok(());
        }

        if verb.ticks == 0 {
            self.finish(content, verb, None, events);
            return Ok(());
        }

        if !keeps {
            return Err("this one has to be held. Try `hold`, and `release` to let go".to_owned());
        }

        self.start_on(verb, None, events);

        if verb.meanwhile.is_some() {
            self.change(&verb.on, verb.meanwhile.clone());
            self.lie_as_it_says(content, &verb.on, (Some(HERO), None), events);
        }

        Ok(())
    }

    fn start_on(&mut self, verb: &Verb, approach: Option<Approach>, events: &mut Vec<Event>) {
        let (id, on) = (verb.id.clone(), Some(verb.on.clone()));
        let was = self.things.get(&verb.on).and_then(|thing| thing.is.clone());

        self.pressing = Some(Pressing { verb: id, on, ticks: 0, approach, was });
        self.hero_mut().going = None;
        events.push(Event::Began { verb: verb.verb.clone(), on: verb.on.clone() });
    }

    /// Whether he is on his way to something, or bends down to it.
    pub(crate) fn is_approaching(&self) -> bool {
        self.pressing.as_ref().is_some_and(|pressing| pressing.approach.is_some())
    }

    /// The button comes up, or something comes in between. If that was too soon,
    /// everything is as it was. He stays where he has got to.
    pub(crate) fn let_go(&mut self, content: &Content, events: &mut Vec<Event>) {
        let Some(pressing) = self.pressing.take() else {
            return;
        };

        let Some(verb) = content.verb(&pressing.verb, pressing.on.as_deref()) else {
            return;
        };

        if pressing.approach.is_some() {
            self.hero_mut().going = None;
        }

        events.push(Event::LetGo { verb: verb.verb.clone(), on: verb.on.clone() });

        if verb.meanwhile.is_some() {
            self.change(&verb.on, pressing.was);
            self.lie_as_it_says(content, &verb.on, (Some(HERO), None), events);
        }
    }

    /// Another tick with the button down. He may look about, but not walk off.
    pub(crate) fn keep_pressing(&mut self, content: &Content, events: &mut Vec<Event>) {
        let pressing = self.pressing.as_ref();
        let Some(verb) = pressing.and_then(|pressing| content.verb(&pressing.verb, pressing.on.as_deref())) else {
            return;
        };

        if let Some(approach) = pressing.and_then(|pressing| pressing.approach.as_ref()) {
            let way = approach.way;

            if self.has_his_hands_on_it(content, verb, events) {
                self.pressing = None;
                self.finish(content, verb, Some(way), events);
            }

            // He has just got there, or has only now let it be.
            self.turn_heads(content);

            return;
        }

        if !self.can_reach(content, verb, 0.0) {
            self.let_go(content, events);
            return;
        }

        if let Some(pressing) = &mut self.pressing {
            pressing.ticks += 1;

            if pressing.ticks >= verb.ticks {
                // Somebody can have come to stand there in the meantime.
                if self.has_room_to_be(content, &verb.on, verb.becomes.as_deref()) {
                    self.pressing = None;
                    self.finish(content, verb, None, events);
                } else {
                    self.let_go(content, events);
                }
            }
        }
    }

    /// It is done. Most verbs only change what their entry says they change. `way` is
    /// the way he faced for it, if he had to go and stand somewhere.
    fn finish(&mut self, content: &Content, verb: &Verb, way: Option<Vec3>, events: &mut Vec<Event>) {
        self.note(content, (HERO, way), verb, verb.becomes.as_ref(), events);

        match verb.verb.as_str() {
            "take" => self.lift_leaf(content, &verb.on, events),
            "sit" => self.get_on(content, &verb.on, false),
            "climb" => self.get_on(content, &verb.on, true),
            "carry" => self.pick_up(content, &verb.on, events),
            "throw" => self.throw_at(content, &verb.on, events),
            _ => {}
        }

        if verb.sends > 0.0 {
            self.send(content, &verb.on, HERO, verb.sends, events);
        }

        if verb.pushes > 0.0 {
            self.shove(content, &verb.on, (HERO, way), verb.pushes, events);
        }

        for beat in &verb.then {
            self.do_beat(content, beat, events);
        }

        self.show_followers(verb);
    }

    /// Somebody has done something to something. It is different now, and the
    /// world remembers who did it and how often.
    pub(crate) fn note(
        &mut self,
        content: &Content,
        (who, way): (&str, Option<Vec3>),
        verb: &Verb,
        becomes: Option<&String>,
        events: &mut Vec<Event>,
    ) {
        if let Some(is) = becomes {
            self.push_along(content, &verb.on, is, events);
            self.change(&verb.on, becomes.cloned());
        }

        if let Some(person) = self.cast.get_mut(who) {
            *person.did.entry(verb.id.clone()).or_default() += 1;
        }

        events.push(Event::Did {
            who: who.to_owned(),
            verb: verb.verb.clone(),
            on: verb.on.clone(),
            is: becomes.cloned(),
            at: self.locate(content, &verb.on).unwrap_or_default(),
        });

        if becomes.is_some() {
            self.lie_as_it_says(content, &verb.on, (Some(who), way), events);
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
        self.empty_his_hands(content, events);
        let hero = self.hero_mut();
        hero.going = None;
        hero.carrying.push(Carried::new(&patch.gives, Some(Plants::open(1))));
        events.push(Event::Gained { item: patch.gives.clone() });
    }

    /// He sits on it, or stands on top of it, until he next sets off.
    fn get_on(&mut self, content: &Content, id: &str, is_up: bool) {
        let Some(top) = self.locate(content, id) else {
            return;
        };

        let hero = self.hero_mut();
        hero.going = None;
        hero.at = Vec3::new(top.x, top.y, if is_up { top.z } else { hero.at.z });
        hero.sits_on = Some(id.to_owned());
    }

    /// He is off. If he was up on something, he jumps down.
    pub(crate) fn get_off(&mut self, events: &mut Vec<Event>) {
        let hero = self.hero_mut();
        let Some(from) = hero.sits_on.take().filter(|_| hero.at.z > 0.0) else {
            return;
        };

        hero.at.z = 0.0;
        events.push(Event::JumpedDown { who: HERO.to_owned(), from });
    }
}
