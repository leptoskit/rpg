//! How a thing looks in each of its states, as the few things a model can do.
//!
//! The content has it beside the thing, so whoever draws the game needs no rule
//! for any one of them: find the thing, find how it is, and do what that says to
//! the model. The simulation never reads it.

use serde::{Deserialize, Serialize};

use crate::Vec3;

/// One part of how something looks, compared with its model at rest. Whatever is
/// left out is as the model has it.
#[derive(Clone, Debug, Default, PartialEq, Deserialize, Serialize)]
#[serde(default, deny_unknown_fields)]
pub struct Shown {
    /// The part of the model this is about, if it is not the thing's own.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub node: Option<String>,
    /// How far it has moved: metres east, north and up. It is on top of wherever
    /// the state says the thing is by now.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub moved: Option<Vec3>,
    /// How far it has turned, as one turn: its axis points east, north and up by
    /// this much, and is as long as the degrees. Seen from the end of the axis it
    /// turns against the clock, so `[0, 0, 90]` is from east to north.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub turned: Option<Vec3>,
    /// Whether it is out of sight.
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub hidden: bool,
    /// Whether it is wet, or the ground there is.
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub wet: bool,
    /// What is left on the surface there: on the ground, or on the thing.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub mark: Option<Mark>,
}

/// A mark on the ground, a wall or a thing.
#[derive(Clone, Debug, PartialEq, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Mark {
    /// The word for it. Every mark with the same word is the same picture.
    pub what: String,
    /// How big it is, across, in metres.
    pub size: f64,
    /// How far from the thing it is: metres east, north and up.
    #[serde(default, skip_serializing_if = "is_right_there")]
    pub from: Vec3,
}

fn is_right_there(from: &Vec3) -> bool {
    *from == Vec3::default()
}
