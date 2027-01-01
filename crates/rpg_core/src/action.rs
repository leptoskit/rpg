//! What comes in from outside: what a player does, and where the engine says
//! something stopped. People, tests, the automatic player and recordings all
//! use these and nothing else.

use std::fmt;
use std::str::FromStr;

use serde::{Deserialize, Serialize};

use crate::Vec3;

const DIAGONAL: f64 = std::f64::consts::FRAC_1_SQRT_2;

/// The words for the eight directions. No id in the content may use one.
pub(crate) const COMPASS: [(&str, f64, f64); 8] = [
    ("north", 0.0, 1.0),
    ("northeast", DIAGONAL, DIAGONAL),
    ("east", 1.0, 0.0),
    ("southeast", DIAGONAL, -DIAGONAL),
    ("south", 0.0, -1.0),
    ("southwest", -DIAGONAL, -DIAGONAL),
    ("west", -1.0, 0.0),
    ("northwest", -DIAGONAL, DIAGONAL),
];

/// How quickly somebody goes. The cast file says how fast each is for them.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Pace {
    /// Quiet enough for a shy leaf.
    Walk,
    /// In between, for an animal that has somewhere to be. People don't.
    Trot,
    /// Not.
    Run,
}

impl fmt::Display for Pace {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::Walk => "walk",
            Self::Trot => "trot",
            Self::Run => "run",
        })
    }
}

/// Which way to go, or to look.
///
/// Written as one word: a compass word (`north`), a direction (`dir:0.6,0.8`),
/// a point in metres (`152,158`), or the id of a place, person or thing. A third
/// number is height, for looking up.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub enum Heading {
    /// A fixed direction, one metre long.
    Direction(Vec3),
    /// A point on the ground.
    Point(Vec3),
    /// Something with an id, wherever it is now.
    Toward(String),
}

impl Heading {
    /// Toward something with an id.
    #[must_use]
    pub fn toward(id: &str) -> Self {
        Self::Toward(id.to_owned())
    }
}

impl FromStr for Heading {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, String> {
        if let Some((_, x, y)) = COMPASS.iter().find(|(word, ..)| *word == text) {
            return Ok(Self::Direction(Vec3::new(*x, *y, 0.0)));
        }

        if let Some(direction) = text.strip_prefix("dir:") {
            let to = point(direction)?;
            let length = to.agrees(to).sqrt();

            if length < 1e-9 {
                return Err(format!("\"{text}\" does not point anywhere"));
            }

            // One metre is left as it is, so that what was written down is read back
            // to the last bit.
            if (length - 1.0).abs() < 1e-9 {
                return Ok(Self::Direction(to));
            }

            return Ok(Self::Direction(Vec3::new(to.x / length, to.y / length, to.z / length)));
        }

        if text.contains(',') {
            return point(text).map(Self::Point);
        }

        if text.is_empty() || text.contains(char::is_whitespace) {
            return Err(format!("\"{text}\" is not a direction, a point such as 152,158, or an id"));
        }

        Ok(Self::Toward(text.to_owned()))
    }
}

/// Reads `x,y` or `x,y,z`.
fn point(text: &str) -> Result<Vec3, String> {
    let numbers: Result<Vec<f64>, _> = text.split(',').map(|number| number.trim().parse()).collect();

    match numbers.as_deref() {
        Ok([x, y]) if x.is_finite() && y.is_finite() => Ok(Vec3::new(*x, *y, 0.0)),
        Ok([x, y, z]) if x.is_finite() && y.is_finite() && z.is_finite() => Ok(Vec3::new(*x, *y, *z)),
        _ => Err(format!("\"{text}\" is not two or three numbers, such as 152,158")),
    }
}

/// Writes them again, without a height of 0.
fn write_point(f: &mut fmt::Formatter<'_>, at: Vec3) -> fmt::Result {
    write!(f, "{},{}", at.x, at.y)?;

    if at.z == 0.0 { Ok(()) } else { write!(f, ",{}", at.z) }
}

impl fmt::Display for Heading {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Toward(id) => f.write_str(id),
            Self::Point(at) => write_point(f, *at),
            Self::Direction(to) => match COMPASS.iter().find(|(_, x, y)| *x == to.x && *y == to.y && to.z == 0.0) {
                Some((word, ..)) => f.write_str(word),
                None => {
                    f.write_str("dir:")?;
                    write_point(f, *to)
                }
            },
        }
    }
}

/// Somebody on the move.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Going {
    /// Which way.
    pub heading: Heading,
    /// How quickly.
    pub pace: Pace,
}

/// One thing the player does.
///
/// Written the way a person would type it: `walk spring`, `run north`, `stop`,
/// `look at pit_big`, `use`, `choose down`, `next`.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub enum Action {
    /// Start walking or running, and keep going until told otherwise. He looks
    /// where he is going.
    Go(Going),
    /// Stand still.
    Stop,
    /// Look at something. It lasts until he next sets off.
    Look(Heading),
    /// Tap the button for the prompt on the screen, or for the one with this
    /// id or this word when there are several.
    Use(Option<String>),
    /// Press it and keep it down.
    Hold(Option<String>),
    /// Let it up again.
    Release,
    /// Put down what he picked up.
    Put,
    /// Light up another line of a list. `use` then picks it.
    Choose(Highlight),
    /// Not the player: the engine says where something it was rolling or
    /// throwing has stopped. It is an action so that a recording has it.
    Rest {
        /// The thing.
        thing: String,
        /// Where it is now.
        at: Vec3,
        /// Which way it lies, from its feet to its top, if it lies on its side.
        over: Option<Vec3>,
    },
    /// Hurry past the line being spoken. While somebody is talking to him, time
    /// still passes for everybody: see [`crate::State::is_hurrying`].
    Next,
}

/// Which line of a list to light up. A controller and a keyboard step through
/// it, and a thumb or a number key goes straight to one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Highlight {
    /// The one above, or the last from the first.
    Up,
    /// The one below, or the first from the last.
    Down,
    /// This one, from 1.
    Number(usize),
}

impl Action {
    /// What can be typed, for help and for error messages.
    pub const HELP: &str = "walk <where> | run <where> | stop | look <where> | use [verb] | hold [verb] | release | put down | \
        choose up|down|<number> | next | rest <thing> <x,y> [over <x,y>]";
}

impl FromStr for Action {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, String> {
        let mut words = text.split_whitespace();
        let verb = words.next().unwrap_or_default();
        // "walk to spring" and "look at pit_big" read better, and mean the same.
        let target: Vec<&str> = words.filter(|word| !matches!(*word, "to" | "toward" | "at")).collect();

        match (verb, target.as_slice()) {
            ("walk", [to]) => Ok(Self::Go(Going { heading: to.parse()?, pace: Pace::Walk })),
            ("run", [to]) => Ok(Self::Go(Going { heading: to.parse()?, pace: Pace::Run })),
            ("look", [to]) => Ok(Self::Look(to.parse()?)),
            ("stop", []) => Ok(Self::Stop),
            ("use", []) => Ok(Self::Use(None)),
            ("use", [verb]) => Ok(Self::Use(Some((*verb).to_owned()))),
            ("hold", []) => Ok(Self::Hold(None)),
            ("hold", [verb]) => Ok(Self::Hold(Some((*verb).to_owned()))),
            ("release", []) => Ok(Self::Release),
            ("put", ["down"] | []) => Ok(Self::Put),
            ("choose", ["up"]) => Ok(Self::Choose(Highlight::Up)),
            ("choose", ["down"]) => Ok(Self::Choose(Highlight::Down)),
            ("choose", [number]) => {
                let wrong = |_| format!("\"{number}\" is not up, down or the number of an option");

                number.parse().map(|number| Self::Choose(Highlight::Number(number))).map_err(wrong)
            }
            ("next", []) => Ok(Self::Next),
            ("rest", [thing, at]) => Ok(Self::Rest { thing: (*thing).to_owned(), at: point(at)?, over: None }),
            ("rest", [thing, at, "over", way]) => {
                let over = point(way)?;

                if Vec3::default().direction_to(over).is_none() {
                    return Err(format!("\"{way}\" does not point anywhere"));
                }

                Ok(Self::Rest { thing: (*thing).to_owned(), at: point(at)?, over: Some(over) })
            }
            _ => Err(format!("\"{text}\" is not an action. Try: {}", Self::HELP)),
        }
    }
}

impl fmt::Display for Action {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Go(going) => write!(f, "{} {}", going.pace, going.heading),
            Self::Stop => f.write_str("stop"),
            Self::Look(heading) => write!(f, "look {heading}"),
            Self::Use(None) => f.write_str("use"),
            Self::Use(Some(verb)) => write!(f, "use {verb}"),
            Self::Hold(None) => f.write_str("hold"),
            Self::Hold(Some(verb)) => write!(f, "hold {verb}"),
            Self::Release => f.write_str("release"),
            Self::Put => f.write_str("put down"),
            Self::Choose(Highlight::Up) => f.write_str("choose up"),
            Self::Choose(Highlight::Down) => f.write_str("choose down"),
            Self::Choose(Highlight::Number(number)) => write!(f, "choose {number}"),
            Self::Rest { thing, at, over } => {
                write!(f, "rest {thing} ")?;
                write_point(f, *at)?;

                over.map_or(Ok(()), |way| {
                    f.write_str(" over ")?;
                    write_point(f, way)
                })
            }
            Self::Next => f.write_str("next"),
        }
    }
}

/// Lets a type be stored as the text a person would type for it, so there is
/// one spelling for the command line, saved games and recordings.
macro_rules! stored_as_text {
    ($($type:ty),*) => {$(
        impl TryFrom<String> for $type {
            type Error = String;

            fn try_from(text: String) -> Result<Self, String> {
                text.parse()
            }
        }

        impl From<$type> for String {
            fn from(value: $type) -> Self {
                value.to_string()
            }
        }
    )*};
}

stored_as_text!(Heading, Action);
