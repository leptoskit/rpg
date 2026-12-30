//! He gives something to somebody: where they stand for it, and what the hands
//! of whoever takes it do.
//!
//! The two clips were recorded together, so they start in the same step and
//! belong at the same distance. `docs/motion.md` has the numbers.

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::{Character, Hand, Reach};

use crate::boy::{ahead, has_room};
use crate::camera::yaw_of;
use crate::ground::Ground;
use crate::people::DAD;
use crate::things::Things;

/// The clips, and the arm that carries what is in the hand, over whatever else plays.
pub(crate) const GIVE: &str = "give";
pub(crate) const TAKE: &str = "take";
pub(crate) const CARRY: &str = "carry_right";

/// When it goes from the one hand to the other, in seconds of both clips.
pub(crate) const PASSES: f32 = 1.5;

/// How long before that the other hand sets out for it. The clip only brings it near.
const COMES: f32 = 0.6;

/// How long an arm takes to come up to carry something, or to go down again, and how long somebody takes to bring what
/// they were given to themselves, in seconds.
pub(crate) const LIFTS: f32 = 0.4;
const KEEPS: f32 = 1.2;

/// How far apart the two stand, from hips to hips, in metres. Dad is taller than anyone else he gives things to.
const FROM_DAD: f32 = 0.83;
const FROM_OTHERS: f32 = 0.74;

/// How far the giver stands to his left of the line between them, in metres: both use their right hands.
const ASIDE: f32 = 0.04;

/// Something on its way from his hand to somebody else's.
#[derive(Clone, Debug)]
pub(crate) struct Gift {
    pub(crate) what: String,
    pub(crate) to: String,
    /// Where they stand.
    pub(crate) at: Vec3,
}

impl Gift {
    /// Where he stands to give it, and which way he faces. He stays on the side where he is, or as near to it as there is
    /// room.
    pub(crate) fn place(&self, from: Vec3, ground: &Ground) -> (Vec3, f32) {
        const ROUND: [f32; 9] = [0.0, 0.3, -0.3, 0.6, -0.6, 1.0, -1.0, 1.4, -1.4];
        let apart = if self.to == DAD { FROM_DAD } else { FROM_OTHERS };
        let toward = (from - self.at).with_y(0.0).normalize_or(Vec3::Z);
        let place = |turn: f32| {
            let toward = Quat::from_rotation_y(turn) * toward;
            let left = toward.cross(Vec3::Y);
            ((self.at + toward * apart + left * ASIDE).with_y(from.y), yaw_of(-toward))
        };
        ROUND.into_iter().map(place).find(|(to, _)| has_room(*to, ground)).unwrap_or_else(|| place(0.0))
    }
}

/// What the right hand of somebody else does, who has `has` by the rules. `gift` is what is on its way to them, and how
/// long the clips have been going.
pub(crate) fn take(character: &mut Character, things: &Things, has: Option<&str>, gift: Option<(&Gift, f32)>) {
    let left = gift.map_or(0.0, |(_, seconds)| PASSES - seconds);
    let touch = has.and_then(|what| things.touch_from_below(what));

    match touch {
        Some((thing, touch)) if left <= 0.0 => {
            if character.held(Hand::Right) != Some(thing) {
                character.hold(Hand::Right, touch);
            }

            character.set_layer(CARRY, 1.0, KEEPS);
        }
        // An open palm under it. It closes when he lets go.
        Some((_, touch)) if left <= COMES => {
            character.reach_for(Hand::Right, touch.above(things.half(has)).over(COMES));
        }
        _ => {
            if character.held(Hand::Right).is_some() || character.hand(Hand::Right) != Reach::Free {
                character.let_go(Hand::Right);
            }

            character.set_layer(CARRY, 0.0, LIFTS);
        }
    }
}

/// The way somebody faces who takes something from `giver`.
pub(crate) fn facing(taker: Vec3, giver: Vec3) -> f32 {
    yaw_of((giver - taker).with_y(0.0).normalize_or(ahead(0.0)))
}
