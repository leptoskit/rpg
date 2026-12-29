//! Questions about the world with a yes or no answer.
//!
//! The same few are used to start scenes, to say how far to step, and to check
//! the result. They are a fixed list and not a language: they do not nest, and
//! asking one never changes anything.

use std::fmt;
use std::str::FromStr;

use crate::{Character, Content, HERO, Pace, State, ticks};

/// One question, such as `near hero spring 8` or `not open shy_leaf`.
#[derive(Clone, Debug, PartialEq)]
pub struct Condition {
    text: String,
    negated: bool,
    test: Test,
}

#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Test {
    Quest { quest: String, step: String },
    Flag(String),
    Near { who: String, what: String, metres: f64 },
    Has { who: String, item: String },
    Ran { who: String, item: String, seconds: f64 },
    Open(String),
    Is { what: String, how: String },
    Did { who: String, verb: String, times: u32 },
    Tide(String),
    Still { who: String, seconds: f64 },
    Pace { who: String, pace: Pace },
    Looking { who: String, what: String },
    Startled { who: String, plant: String, times: u32 },
    At(String),
    Done(String),
    Prompt,
    Free,
}

impl Condition {
    /// Every question that can be asked, one to a line.
    pub const HELP: &str = "\
quest <quest> <step>            the quest is at this step
flag <flag>                     the world remembers this
near <who> <what> <metres>      they are within this distance
has <who> <item>                it is in their hands: an item, or a thing they picked up
ran <who> <item> <seconds>      they have run with it for this long, all told
open <patch or item>            at least one of these shy leaves is open
is <thing> <how>                it is like this now, such as `is wet_clay printed`
did <who> <verb id> <times>     they have done it at least this often
tide low|rising|high|falling    the tide is like this. It goes by the light
still <who> <seconds>           they have not moved for this long
pace <who> walk|trot|run        they are moving like this
looking <who> <what>            they are looking at it
startled <who> <plant> <times>  they have made it shut at least this often
at <line or choice>             the scene has reached this line or choice
done <scene>                    this scene has played to its end
prompt                          there is something to use
free                            no scene is keeping the boy where he is
Put `not` in front of any of them to ask the opposite.";

    /// Checks that everything the question names exists.
    ///
    /// # Errors
    ///
    /// Says which name is unknown.
    pub fn check(&self, content: &Content) -> Result<(), String> {
        match &self.test {
            Test::Quest { quest, step } => content.check_step(quest, step),
            Test::Flag(flag) => content.check_flag(flag),
            Test::Near { who, what, .. } | Test::Looking { who, what } => {
                content.check_person(who).and_then(|()| content.check_findable(what))
            }
            Test::Has { who, item } => content.check_person(who).and_then(|()| content.check_holdable(item)),
            Test::Ran { who, item, .. } => content.check_person(who).and_then(|()| content.check_item(item)),
            Test::Did { who, verb, .. } => content.check_person(who).and_then(|()| content.check_verb_id(verb)),
            Test::Tide(tide) => content.check_tide(tide),
            Test::Open(plant) => content.check_plant(plant),
            Test::Is { what, how } => content.check_how(what, how),
            Test::Startled { who, plant, .. } => content.check_person(who).and_then(|()| content.check_plant(plant)),
            Test::Still { who, .. } | Test::Pace { who, .. } => content.check_person(who),
            Test::At(beat) => content.check_beat(beat),
            Test::Done(scene) => content.check_scene(scene),
            Test::Prompt | Test::Free => Ok(()),
        }
    }

    /// What it asks, if it is not asking for the opposite.
    pub(crate) fn test(&self) -> Option<&Test> {
        (!self.negated).then_some(&self.test)
    }

    /// What it asks, and whether it wants the opposite.
    pub(crate) fn question(&self) -> (&Test, bool) {
        (&self.test, self.negated)
    }

    /// Whether it asks what the button does. A verb cannot wait for that,
    /// because the verb is what it does.
    pub(crate) fn is_about_the_prompt(&self) -> bool {
        self.test == Test::Prompt
    }

    /// The answer.
    #[must_use]
    pub fn holds(&self, state: &State, content: &Content) -> bool {
        self.test.holds(state, content) != self.negated
    }
}

impl Test {
    fn holds(&self, state: &State, content: &Content) -> bool {
        match self {
            Self::Quest { quest, step } => state.quests.get(quest) == Some(step),
            Self::Flag(flag) => state.flags.contains(flag),
            Self::Near { who, what, metres } => {
                state.distance(content, who, what).is_some_and(|distance| distance <= *metres)
            }
            Self::Has { who, item } => {
                let was_given = |person: &Character| person.carrying.iter().any(|carried| carried.item == *item);

                state.in_hand(who) == Some(item.as_str()) || state.cast.get(who).is_some_and(was_given)
            }
            Self::Did { who, verb, times } => {
                state.cast.get(who).is_some_and(|person| person.did.get(verb).copied().unwrap_or(0) >= *times)
            }
            Self::Tide(tide) => content.place(state).tide.get(&state.time_of_day) == Some(tide),
            Self::Ran { who, item, seconds } => state.cast.get(who).is_some_and(|person| {
                person.carrying.iter().any(|carried| carried.item == *item && carried.run_ticks >= ticks(*seconds))
            }),
            Self::Open(plant) => state.plant(plant).is_some_and(crate::Plants::any_open),
            Self::Is { what, how } => state.how_is(content, what) == Some(how.as_str()),
            Self::Still { who, seconds } => state
                .cast
                .get(who)
                .is_some_and(|person| person.going.is_none() && person.still_ticks >= ticks(*seconds)),
            Self::Pace { who, pace } => {
                state.cast.get(who).and_then(|person| person.going.as_ref()).is_some_and(|going| going.pace == *pace)
            }
            Self::Looking { who, what } => state.looking_at(content, who) == Some(what.as_str()),
            Self::Startled { who, plant, times } => {
                state.plant(plant).and_then(|plants| plants.startled.get(who)).is_some_and(|startled| startled >= times)
            }
            Self::At(beat) => state.scene.as_ref().is_some_and(|playing| playing.at == *beat),
            Self::Done(scene) => state.scenes_done.contains(scene),
            Self::Prompt => state.prompt(content).is_some(),
            Self::Free => !state.is_held(content),
        }
    }
}

impl State {
    /// The shy leaves with this id: a patch in the ground, or one in the boy's hands.
    pub(crate) fn plant(&self, id: &str) -> Option<&crate::Plants> {
        self.plants.get(id).or_else(|| {
            let carrying = &self.cast.get(HERO)?.carrying;

            carrying.iter().find(|carried| carried.item == id)?.plant.as_ref()
        })
    }
}

impl FromStr for Condition {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, String> {
        let words: Vec<&str> = text.split_whitespace().collect();
        let (negated, words) = match words.split_first() {
            Some((&"not", rest)) => (true, rest),
            _ => (false, words.as_slice()),
        };
        let own = |word: &str| word.to_owned();
        let number = |word: &str| {
            let read: Option<f64> = word.parse().ok().filter(|number: &f64| number.is_finite() && *number >= 0.0);

            read.ok_or_else(|| format!("\"{text}\": \"{word}\" is not a number"))
        };

        let whole = |word: &str| word.parse().map_err(|_| format!("\"{text}\": \"{word}\" is not a whole number"));

        let test = match *words {
            ["quest", quest, step] => Test::Quest { quest: own(quest), step: own(step) },
            ["flag", flag] => Test::Flag(own(flag)),
            ["near", who, what, metres] => Test::Near { who: own(who), what: own(what), metres: number(metres)? },
            ["has", who, item] => Test::Has { who: own(who), item: own(item) },
            ["ran", who, item, seconds] => Test::Ran { who: own(who), item: own(item), seconds: number(seconds)? },
            ["open", plant] => Test::Open(own(plant)),
            ["is", what, how] => Test::Is { what: own(what), how: own(how) },
            ["did", who, verb, times] => Test::Did { who: own(who), verb: own(verb), times: whole(times)? },
            ["tide", tide] => Test::Tide(own(tide)),
            ["still", who, seconds] => Test::Still { who: own(who), seconds: number(seconds)? },
            ["pace", who, "walk"] => Test::Pace { who: own(who), pace: Pace::Walk },
            ["pace", who, "trot"] => Test::Pace { who: own(who), pace: Pace::Trot },
            ["pace", who, "run"] => Test::Pace { who: own(who), pace: Pace::Run },
            ["looking", who, what] => Test::Looking { who: own(who), what: own(what) },
            ["startled", who, plant, times] => {
                Test::Startled { who: own(who), plant: own(plant), times: whole(times)? }
            }
            ["at", beat] => Test::At(own(beat)),
            ["done", scene] => Test::Done(own(scene)),
            ["prompt"] => Test::Prompt,
            ["free"] => Test::Free,
            _ => return Err(format!("\"{text}\" is not a condition. Use one of:\n{}", Self::HELP)),
        };

        Ok(Self { text: text.to_owned(), negated, test })
    }
}

impl fmt::Display for Condition {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.text)
    }
}
