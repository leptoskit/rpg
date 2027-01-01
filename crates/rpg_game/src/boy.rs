//! The boy's body: what it does on the way to where the rules already have him.
//!
//! The rules are quicker than a body. They have him on the stool, or with a
//! stone in his hand, in one tick. So he is drawn getting there: he steps up to
//! it, turns round, sits down. As soon as the player wants him somewhere else he
//! goes, and catches up as he walks.

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::{Character, Cue, Entity, Hand, Reach, Transform3d, World};
use rpg_core::HERO;

use crate::camera::{turn_between, yaw_of};
use crate::ground::Ground;
use crate::handover::{CARRY, GIVE, Gift, LIFTS, PASSES};
use crate::map::Map;
use crate::people::{STANDS, TURNS, UYAI, put, rise, stand};
use crate::rules::Rules;
use crate::things::Things;

/// Faster than this, in metres a second, he runs.
const RUNS: f32 = 2.2;

/// How fast he steps up to something, and how much faster than the rules he goes while he is behind them, in metres a
/// second.
const STEPS: f32 = 1.3;
const CATCHES_UP: f32 = 0.7;

/// How long he takes to step up to something at most, in seconds.
const STEP_UP: f32 = 1.6;

/// How far behind the rules he can be, in metres. Further, and somebody has put him there.
const BEHIND: f32 = 2.5;

/// Where he stands before he sits, in front of where his hips will be, and how high the seat in the clip is, in metres.
/// Both are in `docs/motion.md`.
const IN_FRONT: f32 = 0.18;
const CLIP_SEAT: f32 = 0.30;

/// When his hand closes round what he picks up, and when it sets out for it, in seconds of the clip. Then where the clip
/// alone would have it: to his left (it is his right hand), up and
/// ahead of his feet, in metres.
const CLOSES: f32 = 1.45;
const REACHES: f32 = 0.9;
pub(crate) const HAND_THEN: Vec3 = Vec3::new(-0.243, 0.041, 0.26);

/// Kneeling scoop timing (`passes` in `docs/motion.md`) and standing offset ahead of the plant (`0.45 m`).
const SCOOP_PASSES: f32 = 2.45;
const KNEEL_AHEAD: f32 = 0.45;
const CARRY_CUPPED: &str = "carry_cupped";
const SHY_LEAF: &str = "shy_leaf";

/// Normalized phase of Uyai's `pinch` clip (`1.60 s`) on the exact frame her fingers finish closing
/// (`close = smooth((t - 0.32) / 0.09)` reaches `1.0` at `t = 0.41` = `0.656 s`, `art/blender/people/uyai_clips.py`).
pub(crate) const PINCH_CLOSES_PHASE: f32 = 0.41;

/// The first fifth of the 900 ms clip is his involuntary recoil.
const RECOIL_END: f32 = 0.20;

/// Short blend into `flinch` so the sudden jolt at `t = 0` is not smoothed away.
const FLINCH_BLEND: f32 = 0.06;

/// How high his hips are, and how much room he needs around them, in metres.
pub(crate) const HIPS: f32 = 0.55;
const ELBOW_ROOM: f32 = 0.24;

/// He gets up faster than the clip, and without its first part, because he is wanted elsewhere.
const GETS_UP: (f32, f32) = (1.9, 0.2);

/// What he does while he waits, beside `idle`, and how long he waits for it, in seconds. All but the first are seldom: one
/// time in `SELDOM`, and never twice in a row. `idle_scratch_leg` is left out until his cloth settles on that knee.
pub(crate) const RESTS: [&str; 3] = ["idle_shift", "idle_scratch_arm", "idle_look"];
const WAITS: (f32, f32) = (8.0, 20.0);
const SELDOM: usize = 4;

/// How far he has to turn before he takes a step for it, and at most with one of the clips, in radians. For less, his head
/// and his eyes will do.
const STEPS_ROUND: f32 = 0.5;
const ONE_TURN: f32 = 1.75;

/// How long one movement takes to become another, in seconds.
const BLEND: f32 = 0.3;

/// A place to sit, in the model.
#[derive(Clone, Copy, Debug)]
struct Seat {
    /// Where his hips will be, on the ground.
    at: Vec3,
    /// How far it is above the ground.
    high: f32,
    yaw: f32,
}

#[derive(Clone, Debug)]
enum Then {
    Sits(Seat),
    PicksUp(String),
    Brace { id: &'static str, phase: f32 },
    KneelScoop,
    Gives(Gift),
}

#[derive(Clone, Debug)]
enum Act {
    /// He is where the rules have him, or on his way there.
    Free,
    StepsUp {
        to: Vec3,
        yaw: f32,
        then: Then,
        left: f32,
    },
    Brace {
        id: &'static str,
        phase: f32,
        elapsed: f32,
    },
    Recover(f32),
    SitsDown(Seat),
    Sits(Seat),
    GetsUp(Seat),
    PicksUp {
        what: String,
        for_seconds: f32,
    },
    KneelsDown,
    KneelScoops {
        for_seconds: f32,
    },
    KneelsUp,
    Gives {
        gift: Gift,
        for_seconds: f32,
    },
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum PinchFlinch {
    Ready,
    Recoiling,
    Looking,
    /// Seconds of attention left once Uyai finishes her clip.
    Holding(f32),
}

impl PinchFlinch {
    fn at(phase: f32) -> Self {
        if phase < RECOIL_END {
            Self::Recoiling
        } else if phase < 1.0 {
            Self::Looking
        } else {
            Self::Holding(0.35)
        }
    }

    const fn plays_clip(self) -> bool {
        matches!(self, Self::Recoiling | Self::Looking)
    }
}

pub(crate) struct Boy {
    pub(crate) entity: Entity,
    pub(crate) at: Vec3,
    pub(crate) yaw: f32,
    prev_ruled: Vec3,
    act: Act,
    /// The clip that turns him where he stands, and the way he will face.
    turn: Option<(&'static str, f32)>,
    /// Tracks playing `flinch` once when Uyai's fingers close on his left side.
    flinch: PinchFlinch,
    /// What the rules have in his hand, and what is drawn in it.
    has: Option<String>,
    pub(crate) holds: Option<String>,
    /// The way he faces on the log.
    log: f32,
    rest: Rest,
}

impl Boy {
    /// `log` is the way he faces when he sits on the log.
    pub(crate) fn new(entity: Entity, log: f32) -> Self {
        let rest = Rest { left: WAITS.0, last: 0, dice: 0x9E37_79B9 };
        Self {
            entity,
            at: Vec3::NAN,
            yaw: f32::NAN,
            prev_ruled: Vec3::NAN,
            act: Act::Free,
            turn: None,
            flinch: PinchFlinch::Ready,
            has: None,
            holds: None,
            log,
            rest,
        }
    }

    /// Whether his hands and eyes have something to do of their own.
    pub(crate) const fn is_busy(&self) -> bool {
        !matches!(self.act, Act::Free | Act::Sits(_))
    }

    pub(crate) fn free_for_pinch(&self, rules: &Rules) -> bool {
        matches!(self.act, Act::Free)
            && self.turn.is_none()
            && self.holds.is_none()
            && rules.view.scene.is_none()
            && rules.scenario.state.scene.is_none()
            && rules.view.held_seconds.is_none()
    }

    /// The clip owns the recoil. Only then may the engine turn his eyes and head to Uyai.
    pub(crate) const fn looks_at_uyai(&self) -> bool {
        matches!(self.flinch, PinchFlinch::Looking | PinchFlinch::Holding(_))
    }

    /// The way his body faces, or is about to, where that is not the way the rules have him face: he sits with his back
    /// to the seat.
    pub(crate) fn faces(&self) -> Option<Vec3> {
        match self.act {
            Act::Free | Act::GetsUp(_) | Act::KneelsUp => None,
            Act::StepsUp { yaw, .. } => Some(ahead(yaw)),
            Act::SitsDown(seat) | Act::Sits(seat) => Some(ahead(seat.yaw)),
            Act::Recover(_)
            | Act::Brace { .. }
            | Act::PicksUp { .. }
            | Act::KneelsDown
            | Act::KneelScoops { .. }
            | Act::Gives { .. } => Some(ahead(self.yaw)),
        }
    }

    /// What on the ground he is bending down for, or about to.
    pub(crate) fn bends_for(&self) -> Option<&str> {
        match &self.act {
            Act::StepsUp { then: Then::PicksUp(what), .. } | Act::PicksUp { what, .. } => Some(what),
            _ => None,
        }
    }

    /// What he is giving to somebody, and for how long he has been at it. Before that he is on his way to them.
    pub(crate) const fn gives(&self) -> Option<(&Gift, Option<f32>)> {
        match &self.act {
            Act::StepsUp { then: Then::Gives(gift), .. } => Some((gift, None)),
            Act::Gives { gift, for_seconds } => Some((gift, Some(*for_seconds))),
            _ => None,
        }
    }

    /// One step. He goes where the rules have him.
    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        (rules, things): (&Rules, &Things),
        (map, ground): (&Map, &Ground),
        seconds: f32,
        pinch_phase: Option<f32>,
    ) {
        let stand_still = pinch_phase.is_some();
        let state = &rules.scenario.state;
        let Some(hero) = state.cast.get(HERO) else { return };
        let held = state
            .in_hand(HERO)
            .or_else(|| crate::home::holds_bowl(state).then_some(crate::home::BOWL))
            .or_else(|| hero.carrying.iter().any(|carried| carried.item == SHY_LEAF).then_some(SHY_LEAF));
        let ruled = stand(map, ground, hero.at, self.at.y, seconds);
        let facing = yaw_of(map.direction(hero.facing));
        let before = self.at;
        let is_going = hero.going.is_some();
        let seat = hero.sits_on.as_ref().filter(|_| hero.at.z <= 0.0);
        let seat = seat.and_then(|id| Some((id, state.locate(&rules.content, id)?)));
        let seat = seat.map(|(id, at)| {
            let at = map.point(at);
            let from = (before - at).with_y(0.0);
            // He turns his back on it, unless there is one way to sit there.
            let yaw = if id == "log" || !from.is_finite() { self.log } else { yaw_of(from) };
            Seat { at: at.with_y(0.0), high: at.y, yaw }
        });

        // The first step, or he was put somewhere else.
        let ruled_step = if self.prev_ruled.is_finite() { (ruled - self.prev_ruled).with_y(0.0).length() } else { 0.0 };
        if !(ruled - before).with_y(0.0).is_finite() || (ruled - before).with_y(0.0).length() > BEHIND {
            (self.at, self.yaw, self.act) = (ruled, facing, seat.map_or(Act::Free, Act::Sits));
            self.turn = None;
            self.has = held.map(str::to_owned);
            self.holds.clone_from(&self.has);
        }
        self.prev_ruled = ruled;

        let holder = |what: &String| state.things.get(what)?.held_by.as_ref();
        let given = self.has.as_ref().and_then(|what| {
            let to = holder(what).filter(|who| *who != HERO)?;
            Some(Gift { what: what.clone(), to: to.clone(), at: map.point(state.cast.get(to)?.at) })
        });
        let patch_at = rules
            .content
            .place(state)
            .patches
            .get("leaf_patch")
            .and_then(|patch| {
                patch.leaves.iter().copied().min_by(|a, b| a.distance(hero.at).total_cmp(&b.distance(hero.at)))
            })
            .map(|leaf| map.point(leaf));
        self.take_hold(held, given, things, ground, is_going, patch_at);
        self.change(world, seat, is_going, seconds);
        self.go((world, ground), ruled, ruled_step, facing, is_going, stand_still, seconds);
        let interrupted = is_going || ruled_step > 0.0 || !self.free_for_pinch(rules) || !state.cast.contains_key(UYAI);
        self.step_flinch(world, interrupted, pinch_phase, seconds);
        self.rise(world, ground, ruled, seconds);

        let mut place = Transform3d::from_translation(self.at);
        // A model faces the other way from a camera.
        place.rotation = turned(self.yaw);
        put(world, self.entity, place);
        self.play(world, (self.at - before).with_y(0.0).length() / seconds, seconds, stand_still);
        self.grasp(world, things);
    }

    /// Has his right hand reach for things, hold them and let go of them.
    fn grasp(&self, world: &mut World, things: &Things) {
        // Furniture sets the moving target after both bodies have stepped.
        if matches!(self.act, Act::Brace { .. }) {
            return;
        }
        let Some(character) = world.get_component_mut::<Character>(self.entity) else { return };
        let reaches_for = match &self.act {
            Act::PicksUp { what, for_seconds } if *for_seconds >= REACHES => Some(what),
            _ => None,
        };
        let held = character.held(Hand::Right);

        if let Some((thing, touch)) = self.holds.as_deref().and_then(|what| things.touch(what)) {
            if held != Some(thing) {
                character.hold(Hand::Right, touch);
            }
        } else if let Some((_, touch)) = reaches_for.and_then(|what| things.touch(what)) {
            character.reach_for(Hand::Right, touch.over(CLOSES - REACHES));
        } else if held.is_some() || character.hand(Hand::Right) != Reach::Free {
            character.let_go(Hand::Right);
        }
    }

    // On the way down his shoulder falls 2.2 m per unit of clip phase.
    // Phase 0.34 leaves a bent arm above the 32 cm seat.
    fn bend_phase(height: f32) -> f32 {
        (0.34 - (height - 0.32) / 2.2).clamp(0.18, 0.37)
    }

    /// Line his right shoulder up with the rim. Hold the bend at a height
    /// taken from the descending part of pick_up, before the floor squat.
    pub(crate) fn brace(&mut self, id: &'static str, to: Vec3, facing: Vec3, height: f32) {
        if !matches!(self.act, Act::Free)
            || self.holds.is_some()
            || !self.at.is_finite()
            || (to - self.at).with_y(0.).length() > STEPS * STEP_UP
        {
            return;
        }
        let phase = Self::bend_phase(height);
        self.act = Act::StepsUp { to, yaw: yaw_of(facing), then: Then::Brace { id, phase }, left: STEP_UP };
    }

    pub(crate) fn braced(&self, item: &str) -> bool {
        matches!(self.act, Act::Brace { id, elapsed, .. } if id == item && elapsed >= 0.26)
    }

    pub(crate) fn lift_to(&mut self, height: f32) {
        if let Act::Brace { phase, .. } = &mut self.act {
            *phase = Self::bend_phase(height);
        }
    }

    pub(crate) fn release(&mut self, item: &str) {
        if matches!(self.act, Act::Brace { id, .. } if id == item) {
            self.act = Act::Recover(BLEND);
        }
    }

    /// Notices what the rules have put in his hand, or taken out of it.
    fn take_hold(
        &mut self,
        has: Option<&str>,
        given: Option<Gift>,
        things: &Things,
        ground: &Ground,
        is_going: bool,
        patch_at: Option<Vec3>,
    ) {
        if self.has.as_deref() == has {
            return;
        }

        self.has = has.map(str::to_owned);
        let at = has.and_then(|what| things.lies(what));
        let is_free = !is_going && matches!(self.act, Act::Free);

        // It stays in his hand until the other hand has it.
        if let Some(gift) = given.filter(|gift| is_free && self.holds.as_ref() == Some(&gift.what)) {
            let (to, yaw) = gift.place(self.at, ground);
            self.act = Act::StepsUp { to, yaw, then: Then::Gives(gift), left: STEP_UP };
            return;
        }

        // Lifting a shy leaf uses the authored kneeling scoop (`kneel_down` -> `kneel_scoop` -> `kneel_up`).
        if is_free
            && has == Some(SHY_LEAF)
            && let Some(plant) = patch_at
            && plant.with_y(0.0).distance(self.at.with_y(0.0)) < 3.5
        {
            let dir = (plant - self.at).with_y(0.0).normalize_or(ahead(self.yaw));
            let yaw = yaw_of(dir);
            let to = (plant - dir * KNEEL_AHEAD).with_y(self.at.y);
            self.act = if has_room(to, ground) {
                Act::StepsUp { to, yaw, then: Then::KneelScoop, left: STEP_UP }
            } else {
                Act::KneelsDown
            };
            self.holds = None;
            return;
        }

        // There is no clip for it on the go, or for what nobody has made a model of.
        self.holds = match (&self.has, at) {
            (Some(what), Some(at)) if is_free => {
                let (to, yaw) = self.beside(at, ground);
                self.act = Act::StepsUp { to, yaw, then: Then::PicksUp(what.clone()), left: STEP_UP };
                None
            }
            (has, _) => has.clone(),
        };
    }

    /// Where to stand, and which way to face, so that his hand comes down on what lies at `at`. As he faces it now, or
    /// turned as little as it takes to have room.
    fn beside(&self, at: Vec3, ground: &Ground) -> (Vec3, f32) {
        const TURNS: [f32; 13] = [0.0, 0.3, -0.3, 0.6, -0.6, 0.9, -0.9, 1.2, -1.2, 1.6, -1.6, 2.0, -2.0];
        let faces = yaw_of((at - self.at).with_y(0.0).normalize_or(ahead(self.yaw)));
        let place = |turn: f32| {
            let yaw = faces + turn;
            ((at - turned(yaw) * HAND_THEN.with_y(0.0)).with_y(self.at.y), yaw)
        };
        // If there is none he bends down where he is, and reaches.
        let hand = yaw_of(turned(0.0) * HAND_THEN.with_y(0.0).normalize());
        TURNS.into_iter().map(place).find(|(to, _)| has_room(*to, ground)).unwrap_or((self.at, faces - hand))
    }

    /// The way to go to be at `to`, past whatever stands in between.
    fn way_to(&self, to: Vec3, ground: &Ground) -> Vec3 {
        const SIDES: [f32; 7] = [0.0, 0.5, -0.5, 1.0, -1.0, 1.5, -1.5];
        let left = (to - self.at).with_y(0.0);
        let from = self.at + Vec3::Y * HIPS;
        let is_open = |way: &Vec3| {
            let aside = way.cross(Vec3::Y) * ELBOW_ROOM * 0.8;
            let far = *way * left.length().min(ELBOW_ROOM * 2.0);
            [Vec3::ZERO, aside, -aside].into_iter().all(|side| ground.blocked(from + side, from + side + far).is_none())
        };
        let ways = SIDES.map(|side| Quat::from_rotation_y(side) * left.normalize_or_zero());
        ways.into_iter().find(is_open).unwrap_or(ways[0])
    }

    /// Goes on to the next thing his body does, when it is time for that.
    fn change(&mut self, world: &World, seat: Option<Seat>, is_going: bool, seconds: f32) {
        let character = world.get_component::<Character>(self.entity);
        let is_done =
            |name: &str| character.is_none_or(|character| character.motion() == Some(name) && character.is_finished());

        self.act = match std::mem::replace(&mut self.act, Act::Free) {
            Act::Free => match seat {
                Some(seat) => {
                    let to = seat.at + ahead(seat.yaw) * IN_FRONT;
                    Act::StepsUp { to, yaw: seat.yaw, then: Then::Sits(seat), left: STEP_UP }
                }
                None => Act::Free,
            },
            Act::StepsUp { to, yaw, then, left } => {
                let is_there = (to - self.at).with_y(0.0).length() < 0.01 && turn_between(self.yaw, yaw).abs() < 0.1;
                let is_wanted = matches!(then, Then::Sits(_)) == seat.is_some() && !is_going;

                match then {
                    then if !is_wanted => self.leave(then),
                    then if !is_there && left > 0.0 => Act::StepsUp { to, yaw, then, left: left - seconds },
                    Then::Sits(seat) => Act::SitsDown(seat),
                    Then::PicksUp(what) => Act::PicksUp { what, for_seconds: 0.0 },
                    Then::Brace { id, phase } if is_there => Act::Brace { id, phase, elapsed: 0. },
                    Then::Brace { .. } => Act::Free,
                    Then::KneelScoop => Act::KneelsDown,
                    Then::Gives(gift) => Act::Gives { gift, for_seconds: 0.0 },
                }
            }
            Act::Recover(left) if !is_going && left > seconds => Act::Recover(left - seconds),
            Act::Recover(_) => Act::Free,
            // A missed reach frees the boy. Only contact can start the prop.
            Act::Brace { elapsed, .. } if is_going || elapsed > 1.8 => Act::Free,
            Act::Brace { id, phase, elapsed } => Act::Brace { id, phase, elapsed: elapsed + seconds },
            Act::SitsDown(on) | Act::Sits(on) if seat.is_none() => Act::GetsUp(on),
            Act::SitsDown(on) if is_done("sit_down") => Act::Sits(on),
            Act::GetsUp(_) if is_done("get_up") => Act::Free,
            Act::PicksUp { what, .. } if is_going || is_done("pick_up") => self.leave(Then::PicksUp(what)),
            Act::PicksUp { what, for_seconds } => {
                let for_seconds = for_seconds + seconds;

                if for_seconds >= CLOSES {
                    self.holds.clone_from(&self.has);
                }

                Act::PicksUp { what, for_seconds }
            }
            Act::KneelsDown if is_going => {
                self.holds.clone_from(&self.has);
                Act::KneelsUp
            }
            Act::KneelsDown if is_done("kneel_down") => Act::KneelScoops { for_seconds: 0.0 },
            Act::KneelScoops { .. } if is_going || is_done("kneel_scoop") => {
                self.holds.clone_from(&self.has);
                Act::KneelsUp
            }
            Act::KneelScoops { for_seconds } => {
                let for_seconds = for_seconds + seconds;
                if for_seconds >= SCOOP_PASSES {
                    self.holds.clone_from(&self.has);
                }
                Act::KneelScoops { for_seconds }
            }
            Act::KneelsUp if is_done("kneel_up") => Act::Free,
            Act::Gives { gift, .. } if is_going || is_done(GIVE) => self.leave(Then::Gives(gift)),
            Act::Gives { gift, for_seconds } => {
                let for_seconds = for_seconds + seconds;

                if for_seconds >= PASSES {
                    self.holds.clone_from(&self.has);
                }

                Act::Gives { gift, for_seconds }
            }
            act => act,
        };
    }

    /// He is wanted elsewhere. What he was going to pick up is in his hand, and what he was giving is not.
    fn leave(&mut self, then: Then) -> Act {
        if !matches!(then, Then::Sits(_)) {
            self.holds.clone_from(&self.has);
        }

        Act::Free
    }

    /// Turns him where he stands, a step at a time, as the feet in the clip go.
    fn turn_round(&mut self, world: &World, facing: f32, seconds: f32) {
        let Some(character) = world.get_component::<Character>(self.entity) else {
            self.yaw = facing;
            return;
        };

        if let Some((clip, to)) = self.turn
            && character.motion() == Some(clip)
        {
            // This step's part of what is left of the clip is the same part of what is left for him.
            let all = character.stride(10.0).turn;
            let part = if all.abs() < 1e-4 { 1.0 } else { character.stride(seconds).turn / all };
            self.yaw += turn_between(self.yaw, to) * part.clamp(0.0, 1.0);

            if character.is_finished() {
                self.turn = None;
            }
        }

        let left = turn_between(self.yaw, facing);

        if self.turn.is_none() && left.abs() > STEPS_ROUND {
            let is_far = left.abs() > 1.2;
            let clip = match (left > 0.0, is_far) {
                (true, false) => "turn_left_45",
                (true, true) => "turn_left_90",
                (false, false) => "turn_right_45",
                (false, true) => "turn_right_90",
            };
            self.turn = Some((clip, self.yaw + left.clamp(-ONE_TURN, ONE_TURN)));
        }
    }

    /// Moves and turns him over the ground.
    #[expect(clippy::too_many_arguments, reason = "keeps boy locomotion parameters explicit without a wrapper struct")]
    fn go(
        &mut self,
        (world, ground): (&World, &Ground),
        ruled: Vec3,
        ruled_step: f32,
        facing: f32,
        is_going: bool,
        stand_still: bool,
        seconds: f32,
    ) {
        let height = self.at.y;

        if matches!(self.act, Act::Free) && !is_going {
            let offset = (ruled - self.at).with_y(0.0);
            let far = offset.length();
            if stand_still || far <= 0.01 {
                if !stand_still {
                    self.at = ruled.with_y(height);
                }
                self.turn_round(world, facing, seconds);
                return;
            }
            // Walk smoothly back to where `State` has him (e.g. after stepping aside for `take_hold`).
            self.turn = None;
            let step_len = STEPS * seconds;
            if far <= step_len && ground.blocked(self.at + Vec3::Y * HIPS, ruled + Vec3::Y * HIPS).is_none() {
                self.at = ruled.with_y(height);
            } else {
                let step_dir = self.way_to(ruled, ground);
                self.at = (self.at + step_dir * step_len.min(far)).with_y(height);
                let walk_yaw = yaw_of(step_dir);
                self.yaw += turn_between(self.yaw, walk_yaw) * (1.0 - (-TURNS * seconds).exp());
            }
            return;
        }

        self.turn = None;
        let stride = || {
            let character = world.get_component::<Character>(self.entity);
            character.map_or(Vec3::ZERO, |character| turned(self.yaw) * character.stride(seconds).travel)
        };

        let (at, yaw) = match &self.act {
            Act::Free => {
                // Keep pace with `State`'s step (`ruled_step`) and close any remaining lag at `CATCHES_UP`.
                let budget = ruled_step + CATCHES_UP * seconds;
                let far = (ruled - self.at).with_y(0.0).length();
                let next = if far <= budget { ruled } else { self.at + self.way_to(ruled, ground) * budget };
                (next, facing)
            }
            Act::StepsUp { to, yaw, .. } => {
                let left = (*to - self.at).with_y(0.0).length();
                let step = self.way_to(*to, ground) * (STEPS * seconds).min(left);
                (self.at + step, *yaw)
            }
            Act::SitsDown(seat) | Act::GetsUp(seat) => (self.at + stride(), seat.yaw),
            Act::Sits(seat) => (seat.at, seat.yaw),
            Act::Recover(_)
            | Act::Brace { .. }
            | Act::PicksUp { .. }
            | Act::KneelsDown
            | Act::KneelScoops { .. }
            | Act::KneelsUp
            | Act::Gives { .. } => (self.at, self.yaw),
        };
        self.at = at.with_y(height);
        self.yaw += turn_between(self.yaw, yaw) * (1.0 - (-TURNS * seconds).exp());
    }

    /// Puts him on the ground, or as high as the seat is higher than the one in the clip.
    fn rise(&mut self, world: &World, ground: &Ground, ruled: Vec3, seconds: f32) {
        let part = world.get_component::<Character>(self.entity).map_or(0.0, Character::phase);
        let ease = |part: f32| part * part * (3.0 - 2.0 * part);
        let over = match self.act {
            Act::SitsDown(seat) => (seat.high - CLIP_SEAT) * ease(((part - 0.3) / 0.5).clamp(0.0, 1.0)),
            Act::Sits(seat) => seat.high - CLIP_SEAT,
            Act::GetsUp(seat) => (seat.high - CLIP_SEAT) * ease(((0.7 - part) / 0.5).clamp(0.0, 1.0)),
            _ => {
                self.at.y = rise(ground.floor(self.at).unwrap_or(ruled.y), self.at.y, seconds);
                return;
            }
        };
        self.at.y = ground.floor(self.at).unwrap_or(ruled.y) + over;
    }

    /// Triggers `flinch` once on the frame Uyai's fingers close on his left side, and ends it cleanly.
    fn step_flinch(&mut self, world: &World, interrupted: bool, pinch_phase: Option<f32>, seconds: f32) {
        if interrupted {
            self.flinch = PinchFlinch::Ready;
            return;
        }
        let Some(phase) = pinch_phase else {
            // Only a completed reaction can linger after she walks away.
            self.flinch = match self.flinch {
                PinchFlinch::Holding(left) if left > seconds => PinchFlinch::Holding(left - seconds),
                _ => PinchFlinch::Ready,
            };
            return;
        };
        if self.flinch == PinchFlinch::Ready && phase >= PINCH_CLOSES_PHASE {
            self.flinch = PinchFlinch::Recoiling;
        } else if self.flinch.plays_clip()
            && let Some(clip) = world.get_component::<Character>(self.entity)
            && clip.motion() == Some("flinch")
        {
            self.flinch = PinchFlinch::at(clip.phase());
        }
    }

    /// Plays what goes with all that.
    fn play(&mut self, world: &mut World, speed: f32, seconds: f32, stand_still: bool) {
        let Some(character) = world.get_component_mut::<Character>(self.entity) else { return };
        let is_still = speed <= STANDS;

        let cue = match self.act {
            Act::Free | Act::StepsUp { .. } if !is_still => {
                let gait = if speed > RUNS { "run" } else { "walk" };
                // The other foot does not come down first because he goes faster.
                let part = if matches!(character.motion(), Some("walk" | "run")) { character.phase() } else { 0.0 };
                Cue::new(gait).from(part).over(BLEND)
            }
            Act::Free => match self.turn {
                Some((clip, _)) => Cue::new(clip).over(BLEND),
                None if self.flinch.plays_clip() => Cue::new("flinch").over(FLINCH_BLEND),
                None if stand_still => Cue::new("Stand").over(0.20),
                None => Cue::new(self.rest.choose(character, seconds)).over(BLEND),
            },
            Act::StepsUp { .. } | Act::Recover(_) => Cue::new("idle").over(BLEND),
            Act::SitsDown(_) => Cue::new("sit_down").over(BLEND),
            Act::Sits(_) => Cue::new("sit").over(BLEND),
            Act::GetsUp(_) => Cue::new("get_up").speed(GETS_UP.0).from(GETS_UP.1).over(0.15),
            Act::Brace { phase, .. } => {
                // Follow the lifting hand back up the same clip without
                // restarting the blend on every tick.
                let speed = if character.motion() == Some("pick_up") {
                    ((phase - character.phase()) * 32.).clamp(-1.3, 1.3)
                } else {
                    0.
                };
                Cue::new("pick_up").from(phase).speed(speed).over(0.42)
            }
            Act::PicksUp { .. } => Cue::new("pick_up").over(BLEND),
            Act::KneelsDown => Cue::new("kneel_down").over(BLEND),
            Act::KneelScoops { .. } => Cue::new("kneel_scoop").over(0.15),
            Act::KneelsUp => Cue::new("kneel_up").over(0.25),
            Act::Gives { .. } => Cue::new(GIVE).over(BLEND),
        };
        // An arm that carries would go into his thighs when he bends or sits.
        let is_upright = matches!(self.act, Act::Free | Act::StepsUp { then: Then::Gives(_), .. });
        let holds_shy = self.holds.as_deref() == Some(SHY_LEAF);
        let carries_one = is_upright && self.holds.is_some() && !holds_shy;
        let carries_cupped = holds_shy && (is_upright || matches!(self.act, Act::KneelsUp));
        character.set_layer(CARRY, f32::from(u8::from(carries_one)), LIFTS);
        character.set_layer(CARRY_CUPPED, f32::from(u8::from(carries_cupped)), 0.25);

        if !matches!(self.act, Act::Free) || !is_still {
            self.rest.left = WAITS.0;
        }

        character.play(cue);
    }
}

/// What he does while nobody asks anything of him.
struct Rest {
    /// How long until the next one, in seconds.
    left: f32,
    last: usize,
    dice: u32,
}

impl Rest {
    fn choose(&mut self, character: &Character, seconds: f32) -> &'static str {
        let is_at_it = character.motion() == Some(RESTS[self.last]);

        if is_at_it && !character.is_finished() {
            return RESTS[self.last];
        }

        self.left -= seconds;

        if self.left > 0.0 {
            return "idle";
        }

        self.last = if self.last == 0 && self.roll(SELDOM) == 0 { 1 + self.roll(RESTS.len() - 1) } else { 0 };
        self.left = WAITS.0 + (WAITS.1 - WAITS.0) * self.roll(100) as f32 / 100.0;
        RESTS[self.last]
    }

    fn roll(&mut self, sides: usize) -> usize {
        self.dice ^= self.dice << 13;
        self.dice ^= self.dice >> 17;
        self.dice ^= self.dice << 5;
        self.dice as usize % sides
    }
}

/// Whether nothing solid is within reach of his elbows when he stands at `at`.
pub(crate) fn has_room(at: Vec3, ground: &Ground) -> bool {
    let at = at + Vec3::Y * HIPS;
    (0..8_u8)
        .map(|part| ahead(f32::from(part) * std::f32::consts::FRAC_PI_4) * ELBOW_ROOM)
        .all(|side| ground.blocked(at + side, at).is_none())
}

/// A model turned to face the way a camera with this yaw looks.
pub(crate) fn turned(yaw: f32) -> Quat {
    Quat::from_rotation_y(yaw + std::f32::consts::PI)
}

pub(crate) fn ahead(yaw: f32) -> Vec3 {
    turned(yaw) * Vec3::Z
}

#[cfg(test)]
mod tests {
    use rpg_core::autoplay::{Player, Style};

    use super::*;
    use crate::camera::Camera;
    use crate::files::tests::library;
    use crate::hands::Hands;
    use crate::play::TICK;
    use crate::play::tests::yard;
    use crate::rules::Who;

    #[test]
    fn uyai_pinch_waits_for_closure_and_movement_cancels_the_look() {
        let mut world = World::new();
        let mut boy = Boy::new(world.spawn((Transform3d::IDENTITY,)), 0.0);
        boy.step_flinch(&world, false, Some(0.40), TICK);
        assert_eq!(boy.flinch, PinchFlinch::Ready);
        boy.step_flinch(&world, false, Some(PINCH_CLOSES_PHASE), TICK);
        assert!(boy.flinch.plays_clip());
        assert!(!boy.looks_at_uyai());
        for (phase, looks, plays) in [(0.19, false, true), (0.20, true, true), (1.0, true, false)] {
            boy.flinch = PinchFlinch::at(phase);
            assert_eq!(boy.looks_at_uyai(), looks);
            assert_eq!(boy.flinch.plays_clip(), plays);
            boy.step_flinch(&world, true, Some(0.75), TICK);
            assert!(!boy.looks_at_uyai());
            assert!(!boy.flinch.plays_clip());
        }
    }

    #[test]
    fn uyai_glance_expires_and_yields_to_dialogue_actions_and_absence() {
        let lib = library();
        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let mut rules = Rules::new(lib.content, scenario, Who::Hands);
        rules.scenario.state.cast.get_mut(HERO).expect("hero").carrying.clear();
        let map = Map::new(rules.content.place(&rules.scenario.state), "landing").expect("landing map");
        let ground = yard(None);
        let things = Things::default();
        let mut world = World::new();
        let mut boy = Boy::new(world.spawn((Transform3d::IDENTITY,)), 0.0);
        let mut follow = |boy: &mut Boy, rules: &Rules| {
            boy.follow(&mut world, (rules, &things), (&map, &ground), TICK, None);
        };
        follow(&mut boy, &rules);
        boy.flinch = PinchFlinch::at(1.0);
        for _ in 0..12 {
            follow(&mut boy, &rules);
        }
        assert!(boy.looks_at_uyai());
        for _ in 0..12 {
            follow(&mut boy, &rules);
        }
        assert!(!boy.looks_at_uyai());

        boy.flinch = PinchFlinch::at(1.0);
        rules.view.scene = Some(rpg_core::SceneView {
            id: "wall".into(),
            at: "start".into(),
            who: Some("mum".into()),
            says: None,
            options: vec![],
        });
        follow(&mut boy, &rules);
        assert!(!boy.looks_at_uyai());
        rules.view.scene = None;

        boy.flinch = PinchFlinch::at(1.0);
        rules.view.held_seconds = Some([0.1, 1.0]);
        follow(&mut boy, &rules);
        assert!(!boy.looks_at_uyai());
        rules.view.held_seconds = None;

        boy.flinch = PinchFlinch::at(1.0);
        rules.scenario.state.cast.remove(UYAI);
        follow(&mut boy, &rules);
        assert!(!boy.looks_at_uyai());
    }

    /// Regression test: playing `quest2-wall` through `q2_the_wall` and `q2_the_palm` to `Q2-310`
    /// must keep `Boy`'s drawn position synced to `State` (no lag while walking, and no parking
    /// off `State` once `hero.going` returns to `None`).
    #[test]
    fn boy_drawn_position_matches_state_after_q2_the_wall() {
        let lib = library();
        let scenario = lib.scenario("quest2-wall").expect("quest2-wall");
        let player = Player { picks: std::collections::BTreeSet::new(), style: Style::Careful };
        let mut rules = Rules::new(lib.content, scenario, Who::Player(player));
        let map = Map::new(rules.content.place(&rules.scenario.state), "landing").expect("landing map");
        let ground = yard(None);

        let mut world = World::new();
        let hero_start = map.point(rules.scenario.state.cast[HERO].at);
        let things = Things::default();
        let boy_entity = world.spawn((Transform3d::from_translation(hero_start),));
        let mut boy = Boy::new(boy_entity, 0.0);
        let mut hands = Hands::default();
        let camera = Camera::new(crate::camera::Subject {
            at: hero_start,
            facing: map.direction(rules.scenario.state.cast[HERO].facing),
            leads: true,
            partner: None,
            near: None,
            work: None,
            hands: None,
            low: None,
            high: None,
        });

        let mut reached_q2_310 = false;
        let mut wall_done_offset = None;
        for _ in 0..8000 {
            let events = rules.step(&mut hands, &camera, &map, &ground);
            boy.follow(&mut world, (&rules, &things), (&map, &ground), TICK, None);
            let ruled = map.point(rules.scenario.state.cast[HERO].at);
            if wall_done_offset.is_none() && rules.scenario.state.scenes_done.contains("q2_the_wall") {
                wall_done_offset = Some((boy.at - ruled).with_y(0.0).length());
            }
            if events.iter().any(|e| matches!(e, rpg_core::Event::Said { line, .. } if line == "Q2-310")) {
                reached_q2_310 = true;
                break;
            }
        }

        assert!(reached_q2_310, "should reach Q2-310 in quest2-wall");
        let after_wall = wall_done_offset.expect("q2_the_wall should finish before Q2-310");
        assert!(after_wall < 0.02, "boy lagged behind State right after q2_the_wall: {after_wall:.3} m");
        let ruled = map.point(rules.scenario.state.cast[HERO].at);
        let final_offset = (boy.at - ruled).with_y(0.0).length();
        assert!(
            final_offset < 0.02,
            "at Q2-310, boy drawn pos {:?} must match State pos {:?} (offset {final_offset:.3} m)",
            boy.at,
            ruled
        );
    }

    /// Regression test: if `take_hold` steps `Boy` aside to pick up a prop while `hero.going` is
    /// `None`, once back in `Act::Free` he must walk back to `State`'s position instead of staying
    /// parked beside the prop.
    #[test]
    fn boy_returns_to_state_after_take_hold_step_aside() {
        let lib = library();
        let scenario = lib.scenario("quest2-wall").expect("quest2-wall");
        let mut rules = Rules::new(lib.content, scenario, Who::Hands);
        let map = Map::new(rules.content.place(&rules.scenario.state), "landing").expect("landing map");
        let ground = yard(None);

        let mut world = World::new();
        let hero_start = map.point(rules.scenario.state.cast[HERO].at);
        // Place a loose prop 1.2 m away from the hero so `take_hold` triggers `Act::StepsUp`.
        let prop_at = hero_start + Vec3::new(1.2, 0.0, 0.0);
        let things = Things::with_prop(&mut world, crate::home::BOWL, prop_at);
        let boy_entity = world.spawn((Transform3d::from_translation(hero_start),));
        let mut boy = Boy::new(boy_entity, 0.0);

        // First tick initializes `boy.at == hero_start` with `hero.going == None`.
        boy.follow(&mut world, (&rules, &things), (&map, &ground), TICK, None);
        // Give him `paint_bowl` while standing still: `take_hold` steps him aside to `prop_at`.
        rules.scenario.state.cast.get_mut(HERO).expect("hero").carrying.push(rpg_core::Carried {
            item: crate::home::BOWL.to_owned(),
            plant: None,
            run_ticks: 0,
        });

        let mut max_offset = 0.0_f32;
        for _ in 0..300 {
            boy.follow(&mut world, (&rules, &things), (&map, &ground), TICK, None);
            max_offset = max_offset.max((boy.at - hero_start).with_y(0.0).length());
        }
        assert!(max_offset > 0.5, "expected take_hold to step boy aside toward prop (max {max_offset:.3} m)");
        let final_offset = (boy.at - hero_start).with_y(0.0).length();
        assert!(final_offset < 0.02, "boy stayed parked off State after take_hold (offset {final_offset:.3} m)");
    }
}
