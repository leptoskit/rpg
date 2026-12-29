//! What a player can do. People, tests, the automatic player and recordings
//! all use these and nothing else.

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
/// a point in metres (`152,158`), or the id of a place, person or thing.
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

            return Vec3::default()
                .direction_to(to)
                .map(Self::Direction)
                .ok_or_else(|| format!("\"{text}\" does not point anywhere"));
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

/// Reads `x,y`.
fn point(text: &str) -> Result<Vec3, String> {
    let wrong = || format!("\"{text}\" is not two numbers such as 152,158");
    let (x, y) = text.split_once(',').ok_or_else(wrong)?;
    let x: f64 = x.trim().parse().map_err(|_| wrong())?;
    let y: f64 = y.trim().parse().map_err(|_| wrong())?;

    if !x.is_finite() || !y.is_finite() {
        return Err(wrong());
    }

    Ok(Vec3::new(x, y, 0.0))
}

impl fmt::Display for Heading {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Toward(id) => f.write_str(id),
            Self::Point(at) => write!(f, "{},{}", at.x, at.y),
            Self::Direction(to) => match COMPASS.iter().find(|(_, x, y)| *x == to.x && *y == to.y) {
                Some((word, ..)) => f.write_str(word),
                None => write!(f, "dir:{},{}", to.x, to.y),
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
/// `look at pit_big`, `use`, `next`.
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
    /// Press the button for the prompt on the screen.
    Use,
    /// Hurry past the line being spoken. While a scene keeps him where he is,
    /// time still passes for everybody else: see [`crate::State::is_hurrying`].
    Next,
}

impl Action {
    /// What can be typed, for help and for error messages.
    pub const HELP: &str = "walk <where> | run <where> | stop | look <where> | use | next";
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
            ("use", []) => Ok(Self::Use),
            ("next", []) => Ok(Self::Next),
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
            Self::Use => f.write_str("use"),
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
