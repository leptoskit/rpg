//! Who looks at what, out of what the rules say is going on. How they turn their
//! eyes, head and chest to it is the engine's.

use rpg_core::{HERO, View};

use crate::people::DAD;

/// How long they go on looking after a line, in seconds. People don't look away between one and the next.
const LINGERS: f32 = 0.9;

/// Dad glances up when the boy comes as near as the first, in metres, and again only once he has been as far as the second.
const NEAR: f64 = 3.0;
const FAR: f64 = 4.0;
const GLANCE: f32 = 1.6;

/// The boy watches Dad's hands from as near as this, in metres, when there is nothing to touch.
const WATCHES: f64 = 3.5;

/// Nobody turns to somebody who speaks further away than this, in metres.
const EARSHOT: f64 = 8.0;

/// What somebody looks at.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) enum Sees {
    Person(String),
    Thing(String),
    /// What Dad has in his hands.
    Work,
}

#[derive(Debug, Default)]
struct Talk {
    scene: String,
    speaker: String,
    /// The one who spoke before that, and is spoken to now.
    before: Option<String>,
    /// Seconds since the last of it.
    quiet: f32,
}

/// What everybody has their mind on.
#[derive(Debug, Default)]
pub(crate) struct Attention {
    talk: Option<Talk>,
    /// Whether the boy is with Dad already.
    is_near: bool,
    /// How much of a glance is left, in seconds.
    glance: f32,
    waiting: bool,
    looking_up: bool,
}

impl Attention {
    /// Moves on by a tick.
    pub(crate) fn follow(&mut self, view: &View, seconds: f32) {
        let said = view.scene.as_ref().and_then(|scene| Some((scene, scene.who.as_ref()?)));

        if let Some((scene, who)) = said {
            let old = self.talk.take().filter(|talk| talk.scene == scene.id);
            let before = old.and_then(|talk| if talk.speaker == *who { talk.before } else { Some(talk.speaker) });
            self.talk = Some(Talk { scene: scene.id.clone(), speaker: who.clone(), before, quiet: 0.0 });
        } else if let Some(talk) = &mut self.talk {
            talk.quiet += seconds;
            self.talk = self.talk.take().filter(|talk| talk.quiet < LINGERS);
        }

        let apart = apart(view, HERO, DAD).unwrap_or(f64::INFINITY);
        self.glance = if apart < NEAR && !self.is_near { GLANCE } else { (self.glance - seconds).max(0.0) };
        self.waiting |= apart < NEAR && !self.is_near;
        self.is_near = apart < if self.is_near { FAR } else { NEAR };
        self.waiting &= self.is_near;
    }

    /// Keep one greeting per visit until the knife pauses. Leave if the boy has gone.
    pub(crate) fn greets(&mut self, pause: bool) -> bool {
        self.looking_up = pause && self.is_near && (self.waiting || self.looking_up);
        if self.looking_up {
            self.waiting = false;
        }
        self.looking_up
    }

    /// What `who` looks at while Dad carves, or doesn't. `None` is wherever they like.
    pub(crate) fn of(&self, who: &str, view: &View, picked: usize, is_working: bool) -> Option<Sees> {
        let touched =
            || view.prompts.get(picked).filter(|_| who == HERO).map(|prompt| Sees::Thing(prompt.target.clone()));

        // Nobody looks away from what they have hold of.
        if view.held_seconds.is_some()
            && let Some(touched) = touched()
        {
            return Some(touched);
        }

        let glance = || (who == DAD && self.glance > 0.0).then(|| Sees::Person(HERO.to_owned()));
        let work = || (is_working && (who == DAD || apart(view, who, DAD)? < WATCHES)).then_some(Sees::Work);
        self.talks_with(who, view).map(Sees::Person).or_else(touched).or_else(glance).or_else(work)
    }

    /// The one who speaks, or for the one who speaks, whoever they say it to.
    fn talks_with(&self, who: &str, view: &View) -> Option<String> {
        let talk = self.talk.as_ref()?;
        let other = if talk.speaker != who {
            talk.speaker.as_str()
        } else if let Some(before) = &talk.before {
            before
        } else if who == HERO {
            // Nobody has answered yet, so it is whoever is closest.
            let others = view.cast.iter().filter(|person| person.id != HERO);
            let far = |id: &str| apart(view, HERO, id).unwrap_or(f64::INFINITY);
            others.min_by(|one, other| far(&one.id).total_cmp(&far(&other.id)))?.id.as_str()
        } else {
            HERO
        };
        (apart(view, who, other)? < EARSHOT).then(|| other.to_owned())
    }
}

fn apart(view: &View, one: &str, other: &str) -> Option<f64> {
    let at = |id: &str| view.cast.iter().find(|person| person.id == id).map(|person| person.at);
    Some(at(one)?.distance(at(other)?))
}

#[cfg(test)]
mod tests {
    use rpg_core::{Prompt, SceneView, Vec3};

    use super::*;
    use crate::files::tests::library;

    const TICK: f32 = 1.0 / 60.0;

    /// Dad and the boy, so far apart, with nothing going on.
    fn quiet(apart: f64) -> View {
        let library = library();
        let scenario = library.scenario("quest2-parcel").expect("it is there");
        let mut view = scenario.state.view(&library.content);
        (view.scene, view.held_seconds) = (None, None);
        view.prompts.clear();
        view.cast.retain(|person| person.id == HERO || person.id == DAD);

        for person in &mut view.cast {
            person.at = if person.id == HERO { Vec3 { x: apart, ..Vec3::default() } } else { Vec3::default() };
        }

        view
    }

    fn says(view: &mut View, who: &str) {
        let (id, at) = ("talk".to_owned(), "1".to_owned());
        view.scene =
            Some(SceneView { id, at, who: Some(who.to_owned()), says: Some("Eh?".to_owned()), options: Vec::new() });
    }

    fn person(id: &str) -> Option<Sees> {
        Some(Sees::Person(id.to_owned()))
    }

    #[test]
    fn two_who_talk_look_at_each_other_and_a_moment_longer() {
        let (mut view, mut minds) = (quiet(2.0), Attention { is_near: true, ..Attention::default() });

        for who in [DAD, HERO] {
            says(&mut view, who);
            minds.follow(&view, TICK);
            assert_eq!(minds.of(DAD, &view, 0, true), person(HERO));
            assert_eq!(minds.of(HERO, &view, 0, false), person(DAD));
        }

        view.scene = None;
        minds.follow(&view, LINGERS / 2.0);
        assert_eq!(minds.of(HERO, &view, 0, false), person(DAD));
        minds.follow(&view, LINGERS);
        assert_eq!(minds.of(HERO, &view, 0, false), None);
        assert_eq!(minds.of(HERO, &view, 0, true), Some(Sees::Work), "he watches");
        assert_eq!(minds.of(DAD, &view, 0, true), Some(Sees::Work));
    }

    #[test]
    fn nobody_turns_to_a_voice_from_far_away() {
        let (mut view, mut minds) = (quiet(20.0), Attention::default());
        says(&mut view, DAD);
        minds.follow(&view, TICK);
        assert_eq!(minds.of(HERO, &view, 0, false), None);
    }

    #[test]
    fn he_waits_for_the_cut_to_finish_and_only_greets_once() {
        let mut minds = Attention::default();
        minds.follow(&quiet(1.0), TICK);
        assert!(!minds.greets(false));
        minds.follow(&quiet(1.0), 6.0);
        assert!(minds.greets(true));
        assert!(minds.greets(true));
        assert!(!minds.greets(false));
        assert!(!minds.greets(true));
        minds.follow(&quiet(5.0), TICK);
        minds.follow(&quiet(2.0), TICK);
        assert!(minds.greets(true));
        minds.follow(&quiet(5.0), TICK);
        assert!(!minds.greets(true));
    }

    #[test]
    fn dad_glances_up_once_each_time_the_boy_comes() {
        let mut minds = Attention::default();
        let mut look = |apart: f64, seconds: f32| {
            let view = quiet(apart);
            minds.follow(&view, seconds);
            minds.of(DAD, &view, 0, true)
        };
        assert_eq!(look(5.0, TICK), Some(Sees::Work));
        assert_eq!(look(2.0, TICK), person(HERO));
        assert_eq!(look(2.0, GLANCE), Some(Sees::Work));
        // He only shifts about.
        assert_eq!(look(3.5, TICK), Some(Sees::Work));
        assert_eq!(look(2.0, TICK), Some(Sees::Work));
        assert_eq!(look(5.0, TICK), Some(Sees::Work));
        assert_eq!(look(2.0, TICK), person(HERO));
    }

    #[test]
    fn the_boy_looks_at_what_he_can_touch_and_keeps_to_it_while_he_holds_it() {
        let (mut view, mut minds) = (quiet(4.5), Attention::default());
        let [id, verb, text] = ["roll", "roll", "Roll it."].map(str::to_owned);
        view.prompts.push(Prompt { id, verb, text, target: "log".to_owned(), hold_ticks: 60 });
        let log = Some(Sees::Thing("log".to_owned()));
        minds.follow(&view, TICK);
        assert_eq!(minds.of(HERO, &view, 0, false), log);
        assert_eq!(minds.of(DAD, &view, 0, false), None);

        says(&mut view, DAD);
        minds.follow(&view, TICK);
        assert_eq!(minds.of(HERO, &view, 0, false), person(DAD));
        view.held_seconds = Some([0.2, 1.0]);
        assert_eq!(minds.of(HERO, &view, 0, false), log);
    }
}
