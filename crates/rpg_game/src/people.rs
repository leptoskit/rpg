//! Puts models where the rules say people are.

use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::{
    Body, Character, Component, Cue, Entity, GameApp, Gaze, Mesh3d, Motion, Motions, Transform3d, World,
};
use rpg_core::{HERO, Pose};
use rpg_look::Place;

use crate::boy::{self, Boy};
use crate::camera::{turn_between, yaw_of};
use crate::carving;
use crate::gaze::Attention;
use crate::ground::{FEET, Ground};
use crate::handover::{self, CARRY, GIVE, TAKE};
use crate::map::Map;
use crate::rules::Rules;
use crate::things::Things;

pub(crate) const DAD: &str = "dad";
pub(crate) const MUM: &str = "mum";
pub(crate) const UYAI: &str = "uyai";

/// A model of somebody on their feet, and how they move.
pub(crate) struct Walks {
    who: &'static str,
    /// In the art folder, before the level suffix (`_L0.glb` through `_L3.glb`).
    model: &'static str,
    /// Standing height in metres as measured by the engine on this rig.
    height: f32,
    /// Metres from the Landing's wide camera at which L1, L2 and L3 take over.
    distances: [f32; 3],
    /// The file with their clips (relative to `art`, e.g. `../motion/ready/...`).
    clips: &'static str,
    /// Optional expected SHA-256 fallback when the clips live outside a sealed manifest folder.
    clips_sha256: Option<(&'static str, &'static str)>,
    /// Optional second clip file for character-specific clips not in the shared motion set (e.g. Dad's `carve`).
    extra_clips: Option<&'static str>,
    moves: &'static [Move],
}

/// A motion: its name here, and the clip it is.
struct Move {
    name: &'static str,
    clip: &'static str,
    /// Whether it plays once, by the clock.
    is_once: bool,
    /// Whether it comes from `extra_clips` instead of `clips`.
    is_extra: bool,
}

impl Move {
    /// A clip under its own name, over and over.
    const fn loops(name: &'static str) -> Self {
        Self { name, clip: name, is_once: false, is_extra: false }
    }

    const fn once(name: &'static str) -> Self {
        Self { is_once: true, ..Self::loops(name) }
    }

    const fn extra_once(name: &'static str) -> Self {
        Self { is_once: true, is_extra: true, ..Self::loops(name) }
    }
}

/// The boy's movements (`out/motion/ready/child_10.glb`, PR #126 carrying, PR #131 kneeling, PR #136 flinch, PR #145).
const CHILD: &str = "../motion/ready/child_10.glb";
const CHILD_SHA256: (&str, &str) =
    ("motion/ready/child_10.glb", "d910daad8e7b32f7ee928758d535b01ab7150b1bcd8da8886ffae347e8052c54");

/// The reaction is built separately so the rest of the sealed child library stays byte-identical.
const FLINCH: &str = "../motion/ready/child_flinch_2.glb";
const FLINCH_SHA256: (&str, &str) =
    ("motion/ready/child_flinch_2.glb", "87f978aa789c4fc1d4a8e6e8a8e23f19841799a0bc7b5a4956ad3bc72e652bc7");

const PINCH: &str = "../motion/ready/uyai_pinch_1.glb";
const PINCH_SHA256: (&str, &str) =
    ("motion/ready/uyai_pinch_1.glb", "a2d765986ded45cd9cccf34005308293aa2a1b416304788ab19f67c05e42ec3d");

/// Dad's shared movements (`out/motion/ready/adult_5.glb`, PR #126) and his carving pack (`people-skin/dad`).
pub(crate) const ADULT: &str = "../motion/ready/adult_5.glb";
const ADULT_SHA256: (&str, &str) =
    ("motion/ready/adult_5.glb", "4d5b0e417a32ea8845ca3d94d663a8472efc120531b76bfb02eb1b3280f29610");
pub(crate) const ADULT_CARVE: &str = "people-skin/dad/dad_clips.glb";

/// Mum's shared movements (`out/motion/ready/mum_3.glb`, PR #126 carrying + PR #136 loose left hand in idle).
const MUM_CLIPS: &str = "../motion/ready/mum_3.glb";
const MUM_SHA256: (&str, &str) =
    ("motion/ready/mum_3.glb", "0a3e7e6ac96aaf1f08213be37c54d341d4d2abdb046231f4f48cf96dba1118da");

pub(crate) const WALKERS: [Walks; 4] = [
    Walks {
        who: HERO,
        model: "people-skin/boy/boy",
        height: 1.270,
        distances: [4.0, 6.0, 20.0],
        clips: CHILD,
        clips_sha256: Some(CHILD_SHA256),
        extra_clips: Some(FLINCH),
        moves: &[
            Move::loops("walk"),
            Move::loops("run"),
            Move::loops("idle"),
            Move::once(boy::RESTS[0]),
            Move::once(boy::RESTS[1]),
            Move::once(boy::RESTS[2]),
            Move::once("turn_left_45"),
            Move::once("turn_left_90"),
            Move::once("turn_right_45"),
            Move::once("turn_right_90"),
            Move::once("sit_down"),
            Move::loops("sit"),
            Move::once("get_up"),
            Move::once("pick_up"),
            Move::once(GIVE),
            Move::loops(CARRY),
            Move::once("lift"),
            Move::once("set_down"),
            Move::loops("carry_front"),
            Move::once("kneel_down"),
            Move::loops("kneel_idle"),
            Move::once("kneel_reach"),
            Move::once("kneel_scoop"),
            Move::once("kneel_up"),
            Move::loops("carry_cupped"),
            Move::extra_once("flinch"),
        ],
    },
    Walks {
        who: DAD,
        model: "people-skin/dad/dad",
        height: 1.756,
        distances: [4.5, 6.0, 20.0],
        clips: ADULT,
        clips_sha256: Some(ADULT_SHA256),
        extra_clips: Some(ADULT_CARVE),
        moves: &[
            Move { clip: "walk_wrapped", ..Move::loops("walk") },
            Move::loops("idle"),
            Move::once("sit_down"),
            Move::loops("sit"),
            Move::extra_once("carve"),
            Move::once("pick_up"),
            Move::once("get_up"),
            Move::once(TAKE),
            Move::loops(CARRY),
            // `lift` and `set_down` are omitted from Dad: deep bending pokes skin through his blue wrapper.
            Move::once("to_head"),
            Move::once("from_head"),
            Move::loops("walk_head"),
            Move::loops("wait_head"),
            Move::loops("carry_front"),
            Move::loops("steady_right"),
            Move::loops("steady_right_still"),
        ],
    },
    Walks {
        who: MUM,
        model: "people-skin/mum/mum",
        height: 1.633,
        distances: [4.5, 7.5, 20.0],
        clips: MUM_CLIPS,
        clips_sha256: Some(MUM_SHA256),
        extra_clips: None,
        moves: &[
            Move { clip: "walk_wrapped", ..Move::loops("walk") },
            Move::loops("idle"),
            Move::once(TAKE),
            Move::loops(CARRY),
            // `lift`, `set_down`, and `walk_head` are omitted from Mum: deep bends lift her wrapper away
            // from her legs, and `walk_head` pokes her right shin through the front hem mid-stride.
            Move::once("to_head"),
            Move::once("from_head"),
            Move::loops("wait_head"),
            Move::loops("carry_front"),
            Move::loops("steady_right_still"),
        ],
    },
    Walks {
        who: UYAI,
        model: "uyai-real/sunny03/final/scatter/uyai",
        height: 1.008,
        distances: [3.5, 6.0, 20.0],
        clips: "uyai-real/sunny03/final/scatter/uyai_clips.glb",
        clips_sha256: None,
        extra_clips: Some(PINCH),
        moves: &[
            Move::loops("idle"),
            Move::loops("walk"),
            Move::loops("run"),
            Move::once("sit_down"),
            Move::loops("sit"),
            Move::once("get_up"),
            Move::once("lean"),
            Move::once("look_hand"),
            Move::once("eat"),
            Move::once("take"),
            Move::once("point"),
            Move::extra_once("pinch"),
        ],
    },
];

const KNIFE_HAND: &str = "hand_r";

/// The spot where Dad sits and how close to it he must be.
const SEAT: &str = "dad_seat";
const ON_SEAT: f64 = 0.3;

/// How high Dad's hair is, on his feet and on his seat, in metres.
const STANDS_TALL: f32 = 1.85;
const SEATED: f32 = 1.4;

/// The node that says which way he faces on the log.
const LOG_NODE: &str = "seat_boy";

/// Slower than this, in metres a second, he is standing.
pub(crate) const STANDS: f32 = 0.15;

/// How quickly a person turns to face another way, and how quickly their feet take a bump in the ground.
pub(crate) const TURNS: f32 = 9.0;
const RISES: f32 = 30.0;

/// Somebody on their feet, who does nothing else.
struct Walker {
    who: &'static str,
    entity: Entity,
    at: Vec3,
    yaw: f32,
    /// Whether somebody is giving them something, and their eyes and hands are on that.
    is_taking: bool,
}

pub(crate) struct People {
    pub(crate) boy: Option<Boy>,
    walkers: Vec<Walker>,
    seat: Transform3d,
    pub(crate) is_seated: bool,
    uyai: crate::uyai::Uyai,
}

impl People {
    /// Nobody to draw.
    #[cfg(test)]
    pub(crate) fn none() -> Self {
        Self {
            boy: None,
            walkers: Vec::new(),
            seat: Transform3d::IDENTITY,
            is_seated: false,
            uyai: crate::uyai::Uyai::default(),
        }
    }

    /// Reads the models from the art folder, and stands everyone where they are.
    pub(crate) fn new(
        app: &mut GameApp,
        art: &Path,
        place: &Place,
        (rules, things): (&Rules, &Things),
        map: &Map,
        ground: &Ground,
    ) -> Result<Self, String> {
        let mut walkers = Vec::new();
        let mut boy = None;
        let seat = carving::seat(place)?;
        let log = place.node(LOG_NODE)?.transform_vector3(Vec3::Z);

        for walks in &WALKERS {
            if !rules.scenario.state.cast.contains_key(walks.who) {
                continue;
            }
            let (model, body, motions) = walks.read(art)?;
            let mut character = Character::new(&body, &motions).playing("idle").stand_on(FEET);
            // The clips breathe and shift by themselves.
            character.set_idle_motion(0.0);

            let entity = app.world_mut().spawn((Transform3d::IDENTITY, Mesh3d::new(model), character));

            if walks.who == DAD {
                let folder = art.join(ADULT_CARVE);
                carving::tools(app, folder.parent().ok_or("missing Dad's folder")?, entity, seat)?;
            }
            if walks.who == HERO {
                boy = Some(Boy::new(entity, yaw_of(log)));
            } else {
                walkers.push(Walker { who: walks.who, entity, at: Vec3::NAN, yaw: f32::NAN, is_taking: false });
            }
        }

        let world = app.world_mut();
        let mut people = Self { boy, walkers, seat, is_seated: false, uyai: crate::uyai::Uyai::default() };
        people.follow(world, (rules, things), map, ground, 1.0);
        Ok(people)
    }

    /// Moves everyone to where the rules have them now.
    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        (rules, things): (&Rules, &Things),
        map: &Map,
        ground: &Ground,
        seconds: f32,
    ) {
        let wants_seat = sits(rules);
        let wants_carve = carves(rules);

        let pinch = self.uyai.is_pinching().then(|| {
            self.drawn(UYAI)
                .and_then(|u| world.get_component::<Character>(u))
                .filter(|c| c.motion() == Some("pinch"))
                .map(Character::phase)
                .unwrap_or(0.0)
        });
        if let Some(boy) = &mut self.boy {
            boy.follow(world, (rules, things), (map, ground), seconds, pinch);
        }

        for walker in &mut self.walkers {
            if walker.who == UYAI {
                self.uyai.follow(
                    world,
                    walker.entity,
                    &mut walker.at,
                    &mut walker.yaw,
                    &mut walker.is_taking,
                    self.boy.as_ref(),
                    rules,
                    map,
                    ground,
                    seconds,
                );
                continue;
            }
            let Some(person) = rules.scenario.state.cast.get(walker.who) else { continue };
            let before = walker.at;
            let Some(character) = world.get_component_mut::<Character>(walker.entity) else { continue };
            let at = if walker.who == MUM { crate::home::working_at(rules).unwrap_or(person.at) } else { person.at };
            let ruled = stand(map, ground, at, before.y, seconds);
            let aim = if walker.who == DAD && wants_seat { self.seat.translation } else { ruled };
            // If he had to put his work down first, catch up at a walk.
            walker.at = if before.is_finite() { before.move_towards(aim, 2.0 * seconds) } else { aim };
            if walker.who == DAD {
                let yaw = yaw_of(self.seat.rotation * Vec3::Z);
                let aligned = !walker.yaw.is_finite() || turn_between(walker.yaw, yaw).abs() < 0.01;
                let ready = wants_seat && walker.at.distance(aim) < 0.001 && aligned;
                let was_seated = self.is_seated;
                self.is_seated = carving::sit(character, ready, wants_carve);
                if self.is_seated != was_seated {
                    // The seated drape is fitted to the keyed knees. Fitting
                    // the soles to uneven soil would move the knees through it.
                    *character = character.clone().hold_feet(!self.is_seated);
                }
                if self.is_seated {
                    walker.is_taking = false;
                    walker.at = self.seat.translation;
                    walker.yaw = yaw;
                    if !matches!(character.motion(), Some("carve" | "sit")) {
                        handover::take(character, things, None, None);
                    }
                    put(world, walker.entity, self.seat);
                    continue;
                }
            }
            let gift = self.boy.as_ref().and_then(|boy| Some((boy.at, boy.gives()?)));
            let gift = gift.filter(|(_, (gift, _))| gift.to == walker.who && person.going.is_none());
            let stroke =
                if walker.who == MUM && gift.is_none() { crate::home::stroke(rules, map, walker.at) } else { None };
            let yaw = if let Some(brush) = stroke {
                yaw_of(brush - walker.at + map.direction(rpg_core::Vec3::new(0.0, 0.16, 0.0)))
            } else if walker.who == DAD && wants_seat {
                yaw_of(self.seat.rotation * Vec3::Z)
            } else if walker.at.distance(ruled) > 0.1 {
                yaw_of(ruled - walker.at)
            } else {
                gift.map_or_else(
                    || yaw_of(map.direction(person.facing)),
                    |(giver, _)| handover::facing(walker.at, giver),
                )
            };
            // The clips begin in the same step.
            let taken = gift.and_then(|(_, (gift, seconds))| Some((gift, seconds?)));
            walker.is_taking = gift.is_some();
            let turned = walker.yaw + turn_between(walker.yaw, yaw) * (1.0 - (-TURNS * seconds).exp());
            walker.yaw = if turned.is_finite() { turned } else { yaw };

            let mut place = Transform3d::from_translation(walker.at);
            // A model faces the other way from a camera.
            place.rotation = Quat::from_rotation_y(walker.yaw + std::f32::consts::PI);
            put(world, walker.entity, place);

            let speed = (walker.at - before).with_y(0.0).length() / seconds;

            if let Some(character) = world.get_component_mut::<Character>(walker.entity) {
                // The rules give him a pause before he heads back. Let the
                // last step die out, then bend to the seat and stay there
                // while the left hand follows it. A load has no pending lift.
                if walker.who == DAD
                    && let Some(mend) = &person.mending
                    && mend.leg == rpg_core::Leg::Back
                    && mend.ticks >= rpg_core::ticks(0.16)
                    && person.going.is_none()
                    && speed < STANDS
                    && turn_between(walker.yaw, yaw).abs() < 0.10
                    && things.furniture.iter().any(|item| item.dad_is_lifting(mend))
                {
                    character.play(Cue::new("pick_up").from(0.43).speed(0.).over(0.36));
                    continue;
                }
                if walker.who == DAD && character.motion() == Some("pick_up") {
                    character.let_go(leptoskit_game::Hand::Left);
                }
                let clip = match taken {
                    _ if speed > STANDS => "walk",
                    Some(_) => TAKE,
                    None => "idle",
                };
                character.play(Cue::new(clip).over(0.25));
                // By the rules it is his from the start. By eye it is still in the hand that gives it.
                let has = rules.scenario.state.in_hand(walker.who).filter(|_| gift.is_none() || taken.is_some());
                if let Some(brush) = stroke
                    && has.is_none()
                {
                    let grip = leptoskit_game::Touch::at(brush).grip(0.01).over(0.5);
                    character.reach_for(leptoskit_game::Hand::Right, grip);
                } else {
                    handover::take(character, things, has, taken);
                }
            }
        }
    }

    /// Where everyone but the boy is, for the camera to keep out of.
    pub(crate) fn others(&self) -> impl Iterator<Item = Vec3> {
        self.walkers.iter().map(|walker| walker.at)
    }

    pub(crate) fn feet_of(&self, who: &str) -> Option<Vec3> {
        self.walkers.iter().find(|walker| walker.who == who).map(|walker| walker.at)
    }

    /// Post-animation pelvis grounding for Uyai's stride transitions.
    pub(crate) fn settle(&self, world: &mut World) {
        if let Some(uyai) = self.drawn(UYAI) {
            self.uyai.ground_pelvis(world, uyai);
        }
    }

    /// Whether Uyai is currently pinching the edge of her brother's wrapper.
    pub(crate) const fn is_uyai_pinching(&self) -> bool {
        self.uyai.is_pinching()
    }

    /// The top of somebody's head.
    pub(crate) fn head_of(&self, who: &str) -> Option<Vec3> {
        let at = self.feet_of(who)?;
        let high = match who {
            DAD if self.is_seated => SEATED,
            MUM => 1.67,
            UYAI if self.uyai.is_seated() => crate::uyai::SEATED_TALL,
            UYAI => crate::uyai::STANDS_TALL,
            _ => STANDS_TALL,
        };
        Some(at + Vec3::Y * high)
    }

    /// How far each foot that stands has slid, left then right, in metres, for everyone on their feet.
    pub(crate) fn slides(&self, world: &World) -> Vec<(&'static str, [f32; 2])> {
        let boy = self.boy.iter().map(|boy| (HERO, boy.entity));
        let slide = |(who, entity): (&'static str, Entity)| {
            let feet = world.get_component::<Character>(entity)?.feet()?;
            Some((who, feet.map(|foot| foot.slide)))
        };
        boy.chain(self.walkers.iter().map(|walker| (walker.who, walker.entity))).filter_map(slide).collect()
    }

    /// Whoever is drawn as `who` now.
    pub(crate) fn drawn(&self, who: &str) -> Option<Entity> {
        let boy = self.boy.as_ref().filter(|_| who == HERO).map(|boy| boy.entity);
        let walker = || self.walkers.iter().find(|walker| walker.who == who).map(|walker| walker.entity);
        boy.or_else(walker)
    }

    /// Whether what somebody has by the rules can be seen in a hand: theirs, or his while he gives it to them.
    pub(crate) fn shows_in_hand(&self, who: &str, what: &str) -> bool {
        let is_on_its_way = self.boy.as_ref().is_some_and(|boy| boy.holds.as_deref() == Some(what));
        is_on_its_way || self.drawn(who).is_some()
    }

    /// Has somebody look at something, or wherever they like. Dad's hands stay with the paddle he carves.
    pub(crate) fn look(&self, world: &mut World, who: &str, gaze: Option<Gaze>, attention: &mut Attention) {
        let Some(entity) = self.drawn(who) else { return };
        if who == DAD && self.is_seated {
            let sitting_free = world.get_component::<Character>(entity).is_some_and(|c| c.motion() == Some("sit"));
            let pause = world.get_component::<Character>(entity).is_some_and(carving::pauses);
            let look_up = if sitting_free { gaze.is_some() } else { attention.greets(pause) };
            let visitor = self.boy.as_ref().filter(|_| look_up).and_then(|boy| {
                let eye = world.get_component::<Character>(boy.entity)?.bone("eye_l")?;
                Some(boy.at + boy::turned(boy.yaw) * eye.translation)
            });
            if let Some(actor) = world.get_component_mut::<Character>(entity) {
                carving::look(actor, self.seat, visitor);
            }
            return;
        }
        // He watches what his hands do. The clip has that in it.
        let is_busy = match who {
            HERO => self.boy.as_ref().is_some_and(Boy::is_busy),
            UYAI => self.uyai.is_busy() || self.walkers.iter().any(|walker| walker.who == who && walker.is_taking),
            _ => self.walkers.iter().any(|walker| walker.who == who && walker.is_taking),
        };
        let gaze = gaze.filter(|_| !is_busy);
        let pinch_phase = if who == HERO && self.uyai.is_pinching() {
            self.drawn(UYAI)
                .and_then(|u| world.get_component::<Character>(u))
                .filter(|c| c.motion() == Some("pinch"))
                .map(Character::phase)
        } else {
            None
        };

        if let Some(character) = world.get_component_mut::<Character>(entity) {
            if who == HERO {
                // The gaze jump would trigger another blink just as he finds her eyes.
                let looking = self.boy.as_ref().is_some_and(Boy::looks_at_uyai);
                character.set_blinking(pinch_phase.is_none() && !looking);
                let blink = pinch_phase
                    .filter(|phase| *phase >= boy::PINCH_CLOSES_PHASE)
                    .map_or(0.0, |phase| (1.0 - (phase - boy::PINCH_CLOSES_PHASE) / 0.07).max(0.0));
                for shape in ["eyeBlink_L", "eyeBlink_R"] {
                    character.set_face(shape, blink, 0.04);
                }
            }
            match gaze {
                Some(gaze) => character.look_at(gaze),
                None => character.look_freely(),
            }
        }
    }

    /// Where the boy is watching the cut, in the middle of Dad's hands.
    pub(crate) fn hands(&self, world: &World) -> Option<Vec3> {
        let actor = world.get_component::<Character>(self.drawn(DAD)?)?;
        if actor.motion() != Some("carve") {
            return None;
        }
        let middle = (actor.bone("hand_l")?.translation + actor.bone("hand_r")?.translation) * 0.5;
        Some(self.seat.translation + self.seat.rotation * middle)
    }

    /// What Dad does with his knife.
    pub(crate) fn work(&self) -> Option<Gaze> {
        self.drawn(DAD).filter(|_| self.is_seated).map(|dad| Gaze::at_bone(dad, KNIFE_HAND))
    }

    /// Hides the boy when the camera is where his head is.
    pub(crate) fn show_boy(&self, world: &mut World, is_shown: bool) {
        if let Some(boy) = &self.boy {
            show(world, boy.entity, is_shown);
        }
    }
}

/// A person's file, read: the model, its bones, and how it moves.
pub(crate) type Read = (Arc<Asset>, Arc<Body>, Arc<Motions>);

impl Walks {
    /// Shares of the frame height at the three distances on the Landing's wide lens.
    /// The engine brings a finer model back at 110% of its share.
    fn level_shares(&self) -> [f32; 3] {
        self.distances.map(|distance| self.height / (2.0 * crate::camera::LENS * distance))
    }

    pub(crate) fn read(&self, art: &Path) -> Result<Read, String> {
        let steps: Vec<_> = self
            .moves
            .iter()
            .filter(|one| !one.is_extra && matches!(one.name, "walk" | "run" | "walk_head"))
            .map(|one| one.clip)
            .collect();
        // Keep one character on the original skeleton. Only the renderer changes meshes.
        // `rpg_look::read_model` returns reloadable assets so L0..L3 drop CPU meshes and
        // embedded textures after GPU upload while `Body` retains skeleton/clips/morphs.
        let path = |level| art.join(format!("{}_L{level}.glb", self.model));
        let model = rpg_look::read_model(&path(0))?;
        let mut body = Body::new(&model).map_err(|error| format!("{}: {error}", path(0).display()))?;
        for (level, share) in (1..).zip(self.level_shares()) {
            let file = path(level);
            let mesh = rpg_look::read_model(&file)?;
            body = body.with_level(&mesh, share).map_err(|error| format!("{}: {error}", file.display()))?;
        }
        let body = Arc::new(body);
        let (_, mover) = labelled(&art.join(self.clips), &steps, self.clips_sha256)?;
        let extra = match self.extra_clips {
            Some(path) => {
                let hash = match path {
                    FLINCH => Some(FLINCH_SHA256),
                    PINCH => Some(PINCH_SHA256),
                    _ => None,
                };
                Some(labelled(&art.join(path), &[], hash)?.1)
            }
            None => None,
        };
        let mut motions = Motions::new();

        for Move { name, clip, is_once, is_extra } in self.moves {
            let source = if *is_extra {
                extra.as_ref().ok_or_else(|| format!("{}: {name}: missing extra clip file", self.who))?
            } else {
                &mover
            };
            let motion = Motion::new(*name).clip(*clip);
            let motion = if (self.who == DAD && matches!(*name, "sit_down" | "sit" | "carve" | "get_up"))
                || (self.who == UYAI && matches!(*name, "sit_down" | "sit" | "get_up"))
                || matches!(
                    *name,
                    "kneel_down"
                        | "kneel_idle"
                        | "kneel_reach"
                        | "kneel_scoop"
                        | "kneel_up"
                        | "lift"
                        | "set_down"
                        | "to_head"
                        | "from_head"
                        | "flinch"
                ) {
                motion.anchored()
            } else {
                motion
            };
            let motion = if *is_once { motion.once().timed() } else { motion };
            motions = motions.with(source, &motion).map_err(|error| format!("{}: {name}: {error}", self.clips))?;
        }

        if self.who == HERO {
            motions = motions
                .with(&body, &Motion::new("Stand").clip("Stand"))
                .map_err(|error| format!("{}: Stand: {error}", path(0).display()))?;
        }
        let motions = crate::quest::arms::layers(art, self.clips, self.who, &body, &mover, motions)?;
        Ok((model, body, Arc::new(motions)))
    }
}

/// A model and its bones. When the feet are on the ground in `steps` is worked out here if the file doesn't say.
fn labelled(
    path: &Path,
    steps: &[&str],
    sha256_fallback: Option<(&str, &str)>,
) -> Result<(Arc<Asset>, Arc<Body>), String> {
    let failed = |error: &dyn std::fmt::Display| format!("{}: {error}", path.display());
    let read = |file: &[u8]| {
        let model = Arc::new(Asset::from_slice(file).map_err(|error| failed(&error))?);
        let body = Arc::new(Body::new(&model).map_err(|error| failed(&error))?);
        Ok::<_, String>((model, body))
    };
    let mut file = match sha256_fallback {
        Some(fallback) => crate::files::read_verified(path, Some(fallback))?,
        None => std::fs::read(path).map_err(|error| failed(&error))?,
    };
    let (mut model, mut body) = read(&file)?;
    let mut changed = false;

    for clip in steps {
        if model.clip_labels(clip).is_empty() {
            let contacts = body.find_contacts(clip).map_err(|error| failed(&error))?;
            file = Asset::label_clip(&file, clip, &contacts).map_err(|error| failed(&error))?;
            changed = true;
        }
    }

    if changed {
        (model, body) = read(&file)?;
    }

    Ok((model, body))
}

/// Whether Dad is on his seat, and not on his way from it.
pub(crate) fn sits(rules: &Rules) -> bool {
    let seat = rules.content.place(&rules.scenario.state).spots.get(SEAT);
    let dad = rules.scenario.state.cast.get(DAD);
    seat.zip(dad).is_some_and(|(seat, dad)| dad.going.is_none() && dad.at.distance(seat.at) <= ON_SEAT)
}

/// Whether Dad keeps carving while seated on the log. Eating and holding out the last piece of fish put the tools down.
fn carves(rules: &Rules) -> bool {
    let Some(order) = rules.scenario.state.cast.get(DAD).and_then(|dad| dad.order.as_ref()) else { return true };
    order.pose != Some(Pose::Eat) && order.carries.as_deref() != Some("missed_fish")
}

pub(crate) fn show(world: &mut World, entity: Entity, is_shown: bool) {
    let is_new = world.get_component::<Mesh3d>(entity).is_some_and(|mesh| mesh.visible != is_shown);

    if is_new && let Some(mesh) = world.get_component_mut::<Mesh3d>(entity) {
        mesh.visible = is_shown;
    }
}

/// Changes a component only if it is another: the engine draws again what was written to, even with the same.
pub(crate) fn put<T: Component + PartialEq>(world: &mut World, entity: Entity, new: T) {
    if world.get_component::<T>(entity).is_some_and(|old| *old != new)
        && let Some(old) = world.get_component_mut(entity)
    {
        *old = new;
    }
}

/// Where somebody at a point on the map has their feet. The map is flat, so the height comes from the model, and
/// where the model ends they go on at the height they had.
pub(crate) fn stand(map: &Map, ground: &Ground, at: rpg_core::Vec3, height: f32, seconds: f32) -> Vec3 {
    let at = map.point(at);
    let height = if height.is_finite() { height } else { ground.floor(at).unwrap_or(0.0) + at.y };
    let floor = ground.floor(at).map_or(height, |floor| floor + at.y);
    at.with_y(rise(floor, height, seconds))
}

/// How high somebody's feet are who had them at `height`, on ground at `floor`.
pub(crate) fn rise(floor: f32, height: f32, seconds: f32) -> f32 {
    floor + (height - floor) * (-RISES * seconds).exp()
}

#[cfg(test)]
mod tests {
    use super::*;
    use rpg_look::read_model;

    /// Use the renderer's projection without opening a GPU. The choice itself
    /// is private to Body: it switches below the share and returns at 110%.
    fn share(walks: &Walks, distance: f32) -> f32 {
        use leptoskit_game::leptoskit_3d::{NodeId, Op, Transform, World};

        let mut scene = World::new();
        let node = NodeId(1);
        scene.apply([
            Op::Spawn { node, asset: None, parent: None },
            Op::SetCamera {
                transform: Transform::from_translation(0.0, 0.9, distance),
                fov_y: 40.16735_f32.to_radians(),
                near: 0.1,
                far: 100.0,
            },
        ]);
        scene.share_of_model(node, walks.height)
    }

    #[test]
    fn each_person_crosses_three_borders_and_has_room_to_sway() {
        for (who, distances) in
            [(HERO, [4.0, 6.0, 20.0]), (DAD, [4.5, 6.0, 20.0]), (MUM, [4.5, 7.5, 20.0]), (UYAI, [3.5, 6.0, 20.0])]
        {
            let walks = WALKERS.iter().find(|walks| walks.who == who).expect("a family member");
            for (distance, threshold) in distances.into_iter().zip(walks.level_shares()) {
                assert!(share(walks, distance * 1.01) < threshold);
                // Just inside, keep whichever mesh was already showing.
                let inside = share(walks, distance * 0.99);
                assert!((threshold..threshold * 1.1).contains(&inside));
                assert!(share(walks, distance * 0.90) > threshold * 1.1);
            }
        }
    }

    #[test]
    fn even_coming_back_to_his_shoulder_the_boy_has_full_detail() {
        let boy = WALKERS.iter().find(|walks| walks.who == HERO).expect("the player");
        // Even the longer sprint view is inside the return threshold.
        assert!(share(boy, 3.6) > boy.level_shares()[0] * 1.1);
        assert!(share(boy, 4.1) < boy.level_shares()[0]);
    }

    /// The engine turns a clip to the way the model faces. If it got that wrong, he would go sideways.
    #[test]
    #[ignore = "it needs the models in out/art"]
    fn two_steps_go_straight_ahead_at_a_walk() {
        const PARTS: u16 = 120;
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let art = art.expect("there is an art folder");

        for walks in &WALKERS {
            let (_, body, motions) = walks.read(&art).expect("it can walk");
            let long = motions.duration("walk").expect("it is there");
            let (mut gone, mut turned) = (Vec3::ZERO, 0.0);

            for part in 0..PARTS {
                let cue = Cue::new("walk").from(f32::from(part) / f32::from(PARTS));
                let stride = Character::new(&body, &motions).playing(cue).stride(long / f32::from(PARTS));
                gone += stride.travel;
                turned += stride.turn;
            }

            println!("{}: {gone} m and {:.1} degrees in {long} s", walks.who, turned.to_degrees());
            assert!(gone.normalize().z > 0.99, "{gone}");
            assert!((0.6..1.6).contains(&(gone.z / long)), "{} m/s", gone.z / long);
            assert!(turned.abs() < 0.1, "{turned}");
        }
    }

    /// The two who hand something over each have a clip, and this has one number for both.
    #[test]
    #[ignore = "it needs the models in out/art"]
    fn it_changes_hands_when_both_clips_say_so() {
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let art = art.expect("there is an art folder");

        for (file, clip) in [(CHILD, GIVE), (ADULT, TAKE)] {
            let clips = read_model(&art.join(file)).expect("it is there");
            let label = clips.clip_labels(clip).iter().find(|label| label.name == "passes").expect("it says when");
            assert!((label.start - crate::handover::PASSES).abs() < 1e-3, "{clip}: {} s", label.start);
        }
    }

    /// He stands where his hand comes down on the thing, so where that is has to be right.
    #[test]
    #[ignore = "it needs the models in out/art"]
    fn his_hand_comes_down_where_the_thing_is() {
        let art = std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into()));
        let (model, body, motions) = WALKERS[0].read(&art.expect("there is an art folder")).expect("he can move");
        let mut app = GameApp::new();
        app.add_plugin(leptoskit_game::CharacterPlugin);
        let character = Character::new(&body, &motions).playing("pick_up");
        let boy = app.world_mut().spawn((Transform3d::IDENTITY, Mesh3d::new(model), character));
        (0..87).for_each(|_| app.step_fixed());
        let character = app.world().get_component::<Character>(boy).expect("he is there");
        // The middle of a closed hand is between the finger and the thumb.
        let [finger, thumb] = ["middle_02_r", "thumb_02_r"].map(|name| character.bone(name).expect("he has it"));
        let middle = (finger.translation + thumb.translation) / 2.0;
        println!("at 1.45 s his hand is at {middle}");
        assert!(middle.distance(boy::HAND_THEN) < 0.02, "{middle}");
    }

    /// Renders full-size stills of the new carrying (PR #126) and kneeling (PR #131) clips on the real dressed
    /// models in our engine so cloth coverage can be checked before wiring any pose into play.
    #[test]
    #[ignore = "needs sealed people-skin, motion/ready GLBs, GPU, and RPG_OUT"]
    fn new_motion_clips_cloth_check_stills() {
        use leptoskit_game::leptoskit_3d::{AntiAliasing, Sky};
        use leptoskit_game::{Camera3d, DirectionalLight3d, GameRenderer3d, Render3dSettings};

        let out = std::env::var_os("RPG_OUT").expect("RPG_OUT");
        let out = Path::new(&out);
        std::fs::create_dir_all(out).expect("mkdir");
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");

        let mut renderer = GameRenderer3d::new().expect("GPU");
        let (w, h) = (1920_u32, 1080_u32);

        let shoot_pose = |renderer: &mut GameRenderer3d,
                          walks: &Walks,
                          clip: &'static str,
                          layer: Option<&'static str>,
                          seconds: f32,
                          cam_offset: Vec3,
                          target_y: f32,
                          file: &str| {
            let (model, body, motions) = walks.read(&art).expect("read walker");
            let mut app = GameApp::new();
            app.add_plugin(leptoskit_game::CharacterPlugin);
            let mut character = Character::new(&body, &motions).playing(Cue::new(clip));
            character.set_idle_motion(0.0);
            if let Some(l) = layer {
                character.set_layer(l, 1.0, 0.0);
            }
            let _actor = app.world_mut().spawn((Transform3d::IDENTITY, Mesh3d::new(model), character));
            app.world_mut().spawn((
                Transform3d::IDENTITY,
                DirectionalLight3d {
                    direction: Vec3::new(-0.55, -0.70, -0.45).normalize().to_array(),
                    color: [1.0, 0.96, 0.88],
                    intensity: 3.5,
                    ambient: 0.45,
                },
            ));
            if let Some(s) = app.world_mut().get_mut::<Render3dSettings>() {
                s.post_process.anti_aliasing = AntiAliasing::OverTime;
                s.sky = Some(Sky::default());
            }
            let target = Vec3::new(0.0, target_y, 0.15);
            app.world_mut().spawn((
                Transform3d::from_translation(target + cam_offset).looking_at(target, Vec3::Y),
                Camera3d { fov_y: 36.0_f32.to_radians(), ..Camera3d::default() },
            ));
            #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "short clip")]
            let ticks = (seconds * 60.0).round() as usize;
            for _ in 0..ticks {
                app.step_fixed();
            }
            let mut rgba = Vec::new();
            for _ in 0..6 {
                rgba = renderer.render_frame(app.world_mut(), None, w, h).expect("render");
            }
            image::RgbaImage::from_raw(w, h, rgba).expect("rgba").save(out.join(file)).expect("save");
            println!("wrote {}", out.join(file).display());
        };

        // Check `to_head` and `from_head` cloth on Mum and Dad, plus Boy kneeling & carrying the real shy-leaf clod.
        shoot_pose(
            &mut renderer,
            &WALKERS[2],
            "to_head",
            None,
            1.60,
            Vec3::new(1.65, 0.45, 2.05),
            0.95,
            "engine_cloth_mum_to_head.png",
        );
        shoot_pose(
            &mut renderer,
            &WALKERS[2],
            "from_head",
            None,
            1.00,
            Vec3::new(1.65, 0.45, 2.05),
            0.95,
            "engine_cloth_mum_from_head.png",
        );
        shoot_pose(
            &mut renderer,
            &WALKERS[1],
            "to_head",
            None,
            1.45,
            Vec3::new(1.75, 0.45, 2.15),
            1.00,
            "engine_cloth_dad_to_head.png",
        );
        shoot_pose(
            &mut renderer,
            &WALKERS[1],
            "from_head",
            None,
            0.85,
            Vec3::new(1.75, 0.45, 2.15),
            1.00,
            "engine_cloth_dad_from_head.png",
        );
    }
}
