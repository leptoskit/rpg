//! Quest objects from `quest-things/quest-01/desktop`:
//! - the leaf parcel and smoked fish (Mum → Boy → Dad, unfolding, broken fish, missed fish)
//! - the six shy leaves by the spring (`leaf_patch`) and the lifted/planted clod (`shy_leaf`)
//! - the hollow silk-cotton root on the path home (`hollow_root`, mossy/scraped)
//! - the fallen leaf boat on the spring pool and the goat's bitten half leaf (`fallen_leaf`)
//!
//! The rules own items, states and quest steps; this module mirrors them with the
//! sealed meshes, morph keys, clips and recorded hand grips.

pub(crate) mod arms;
pub(crate) mod shapes;

use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::Play;
use leptoskit_game::{Animation3d, Character, Entity, Mesh3d, Part3d, Parts3d, Transform3d, World};
use rpg_core::{HERO, Leaf, Plants, State};
use serde::Deserialize;

use crate::goat::Goat;
use crate::ground::Ground;
use crate::map::Map;
use crate::people::{DAD, MUM, People, put, show};
use crate::play::TICK;
use crate::rules::Rules;

const DIRECTORY: &str = "quest-things/quest-01/desktop";

/// Local offset of the `fish` node inside `parcel_lod0.glb` (subtracted when holding `fish` alone).
const FISH_NODE_OFFSET: Vec3 = Vec3::new(-0.044, -0.0055, 0.0);

/// Duration of the boy-to-Dad parcel handover, in seconds.
const HANDOVER_OFFER_S: f32 = 0.65;
const HANDOVER_PASS_S: f32 = 0.95;
const HANDOVER_END_S: f32 = 1.50;

/// How long Dad takes to unfold the parcel (`Slack` → `Lift` → `Open`), in seconds.
const UNFOLD_S: f32 = 1.8;

#[derive(Deserialize)]
struct Grip {
    joint: String,
    translation: [f32; 3],
    rotation_xyzw: [f32; 4],
}

#[derive(Deserialize)]
struct Grips {
    boy: Boy,
    dad: Dad,
    mum: Mum,
}

#[derive(Deserialize)]
struct Boy {
    parcel: [Grip; 2],
    fish: [Grip; 1],
    shy_leaf: [Grip; 2],
}

#[derive(Deserialize)]
struct Dad {
    parcel: [Grip; 1],
    fish: [Grip; 1],
}

#[derive(Deserialize)]
struct Mum {
    parcel: [Grip; 2],
}

#[derive(Deserialize)]
struct HollowRootSpec {
    east_north: [f64; 2],
    landing_height: f64,
    yaw_from_east_rad: f64,
}

#[derive(Deserialize)]
struct LeafPatchSpec {
    origin_east_north: [f64; 2],
    sites_east_north: Vec<[f64; 2]>,
    nodes: Vec<String>,
    close_s: f32,
    reopen_s: f32,
}

#[derive(Deserialize)]
struct Catalog {
    grips: Grips,
    hollow_root: HollowRootSpec,
    leaf_patch: LeafPatchSpec,
}

impl Catalog {
    fn read(art: &Path) -> Result<Self, String> {
        let path = art.join(DIRECTORY).join("quest_things.json");
        let bytes = std::fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let mut catalog: Self = serde_json::from_slice(&bytes).map_err(|e| format!("{}: {e}", path.display()))?;
        for grip in &mut catalog.grips.boy.parcel {
            grip.cup();
        }
        for grip in &mut catalog.grips.mum.parcel {
            grip.seat(0.016, 0.022, 0.115);
        }
        for grip in &mut catalog.grips.dad.parcel {
            grip.seat(0.022, 0.012, 0.03);
        }
        for grip in &mut catalog.grips.dad.fish {
            grip.seat(-0.014, 0.018, 0.04);
        }
        for grip in &mut catalog.grips.boy.fish {
            grip.seat(0.002, 0.028, 0.08);
        }
        // Seat the shy-leaf clod slightly deeper into the cupped palm hollow without altering the clip.
        for grip in &mut catalog.grips.boy.shy_leaf {
            grip.seat(0.006, 0.006, 0.0);
        }
        Ok(catalog)
    }
}

impl Grip {
    // The supplied flat rest pose leaves the parcel on the heel of each
    // hand. Bring it forward onto the fingers and lift the heel beneath it.
    fn cup(&mut self) {
        self.seat(0.018, 0.020, 0.115);
    }

    fn seat(&mut self, lift: f32, forward: f32, pitch: f32) {
        let turn = Quat::from_rotation_x(pitch) * Quat::from_array(self.rotation_xyzw).inverse();
        let mut at = Quat::from_array(self.rotation_xyzw).inverse() * -Vec3::from(self.translation);
        at.z += forward;
        at.y += lift;
        self.rotation_xyzw = turn.inverse().to_array();
        self.translation = (turn.inverse() * -at).to_array();
    }

    fn held(&self, world: &World, person: Entity) -> Option<Transform3d> {
        let at = world.get_component::<Transform3d>(person)?;
        let wrist = world.get_component::<Character>(person)?.bone(&self.joint)?;
        Some(Transform3d {
            translation: at.translation
                + at.rotation * (wrist.translation + wrist.rotation * Vec3::from(self.translation)),
            rotation: at.rotation * wrist.rotation * Quat::from_array(self.rotation_xyzw),
            ..Transform3d::IDENTITY
        })
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Carrier {
    Mother,
    Boy,
    Father,
}

impl Carrier {
    fn who(self) -> &'static str {
        match self {
            Self::Mother => MUM,
            Self::Boy => HERO,
            Self::Father => DAD,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum FishState {
    Hidden,
    InParcel,
    DadOffers,
    BoyHolds,
}

/// Tracks the smooth parcel pass from the boy's two cupped palms to Dad's right hand.
struct Handover {
    elapsed: f32,
}

/// Tracks the `Shy` fold/reopen animation clock for either `leaf_patch` or `shy_leaf`.
struct ShyTrack {
    close_s: f32,
    reopen_s: f32,
    duration: f32,
    /// Seconds elapsed since the leaves shut (`None` while open).
    shut_time: Option<f32>,
    /// Seconds spent playing the reopen tail (`reopen_s .. duration`).
    reopen_time: Option<f32>,
    last_phase: f32,
}

impl ShyTrack {
    fn new(close_s: f32, reopen_s: f32, duration: f32) -> Self {
        Self {
            close_s,
            reopen_s,
            duration: duration.max(reopen_s + 0.01),
            shut_time: None,
            reopen_time: None,
            last_phase: 0.0,
        }
    }

    fn step(&mut self, plants: Option<&Plants>) -> f32 {
        let Some(plants) = plants else {
            self.shut_time = None;
            self.reopen_time = None;
            self.last_phase = 0.0;
            return 0.0;
        };
        let has_shut = plants.leaves.contains(&Leaf::Shut);
        let any_open = plants.any_open();
        let still_s = f32::from(u16::try_from(plants.still_ticks.min(u32::from(u16::MAX))).unwrap_or(u16::MAX))
            / f32::from(u16::try_from(rpg_core::TICKS_PER_SECOND).unwrap_or(60));

        let seconds = if has_shut && !any_open {
            // All remaining leaves are shut: close over `close_s`, then hold until `reopen_s`.
            self.reopen_time = None;
            let t = self.shut_time.map_or(0.0, |t| t + TICK).min(self.close_s);
            self.shut_time = Some(t);
            if t < self.close_s {
                t
            } else {
                // Approach `reopen_s` as `still_s` climbs toward 6.0 s, without exceeding `reopen_s`.
                self.close_s.max(still_s.min(self.reopen_s))
            }
        } else if has_shut && any_open {
            // Staggered reopening in progress across the patch.
            let t = self.reopen_time.map_or(self.reopen_s, |t| t + TICK).min(self.duration);
            self.reopen_time = Some(t);
            self.shut_time = None;
            t
        } else if let Some(t) = self.reopen_time {
            // Finish smoothly opening the last leaf to full rest.
            let next = t + TICK;
            if next >= self.duration {
                self.reopen_time = None;
                0.0
            } else {
                self.reopen_time = Some(next);
                next
            }
        } else if self.shut_time.is_some() {
            // Just transitioned from shut to all open: play the reopen ramp.
            self.shut_time = None;
            self.reopen_time = Some(self.reopen_s);
            self.reopen_s
        } else {
            0.0
        };

        self.last_phase = (seconds / self.duration).clamp(0.0, 1.0);
        self.last_phase
    }
}

pub(crate) struct Objects {
    grips: Grips,
    // Parcel + Fish (two entities sharing one `parcel_lod0.glb` asset so each morph clip runs independently).
    parcel: Entity,
    fish: Entity,
    owner: Option<Carrier>,
    handover: Option<Handover>,
    parcel_phase: f32,
    fish_state: FishState,
    fish_phase: f32,
    // Shy leaves: 6-leaf patch by the spring + lifted/planted single clod.
    leaf_patch: Entity,
    leaf_nodes: Vec<String>,
    patch_shy: ShyTrack,
    shy_leaf: Entity,
    carried_shy: ShyTrack,
    boy_holds_shy: bool,
    // Hollow silk-cotton root on the path home.
    hollow_root: Entity,
    root_scraped: bool,
    // Fallen leaf boat on the spring pool / half leaf in the goat's mouth.
    fallen_leaf: Entity,
    boat_bitten: bool,
    boat_time: f32,
    boat_state: String,
    water_level: Option<f32>,
}

impl Objects {
    pub(crate) fn new(
        world: &mut World,
        art: &Path,
        map: &Map,
        ground: &mut Ground,
        water_level: Option<f32>,
    ) -> Result<Self, String> {
        let folder = art.join(DIRECTORY);
        let Catalog { grips, hollow_root: root_spec, leaf_patch: patch_spec } = Catalog::read(art)?;

        // 1. Parcel and Fish share one decoded `parcel_lod0.glb`.
        let meal_asset = shapes::read(&folder, "parcel_lod0.glb")?;
        let parcel = world.spawn((
            Transform3d::IDENTITY,
            Mesh3d::new(Arc::clone(&meal_asset)),
            Parts3d::default().with("fish", Part3d::HIDDEN),
            shapes::pose("parcel", 0.0),
        ));
        show(world, parcel, false);

        let fish = world.spawn((
            Transform3d::IDENTITY,
            Mesh3d::new(meal_asset),
            Parts3d::default().with("parcel", Part3d::HIDDEN),
            shapes::pose("fish", 0.0),
        ));
        show(world, fish, false);

        // 2. Six-leaf shy patch at the spring.
        let patch_asset = shapes::read_clip(&folder, "leaf_patch_lod0.glb")?;
        let patch_dur = patch_asset.clip_duration("Shy").unwrap_or(7.10);
        let origin_at =
            map.point(rpg_core::Vec3::new(patch_spec.origin_east_north[0], patch_spec.origin_east_north[1], 0.0));
        let origin_y = ground.floor(origin_at).unwrap_or(0.0);
        let east_rot = east_rotation(map);
        let mut patch_parts = Parts3d::default();
        for (name, site) in patch_spec.nodes.iter().zip(&patch_spec.sites_east_north) {
            let pt = map.point(rpg_core::Vec3::new(site[0], site[1], 0.0));
            let y = ground.floor(pt).unwrap_or(origin_y);
            patch_parts.part(name).translation.y = y - origin_y;
        }
        let leaf_patch = world.spawn((
            Transform3d { translation: origin_at.with_y(origin_y), rotation: east_rot, ..Transform3d::IDENTITY },
            Mesh3d::new(patch_asset),
            patch_parts,
            Animation3d(Play::new("Shy").once().speed(0.0).phase(0.0)),
        ));

        // 3. Lifted / planted shy leaf clod.
        let shy_asset = shapes::read_clip(&folder, "shy_leaf_lod0.glb")?;
        let shy_dur = shy_asset.clip_duration("Shy").unwrap_or(6.78);
        let shy_leaf = world.spawn((
            Transform3d::IDENTITY,
            Mesh3d::new(shy_asset),
            Animation3d(Play::new("Shy").once().speed(0.0).phase(0.0)),
        ));
        show(world, shy_leaf, false);

        // 4. Hollow silk-cotton root on the path home (its trunk and buttresses also block the camera).
        let root_asset = shapes::read(&folder, "hollow_root_lod0.glb")?;
        let root_pos =
            map.point(rpg_core::Vec3::new(root_spec.east_north[0], root_spec.east_north[1], root_spec.landing_height));
        let root_rot = east_heading_rotation(map, root_spec.yaw_from_east_rad);
        let root_place = Transform3d { translation: root_pos, rotation: root_rot, ..Transform3d::IDENTITY };
        ground.add_solid(&root_asset, root_place)?;
        let hollow_root = world.spawn((root_place, Mesh3d::new(root_asset), shapes::pose("hollow_root", 0.0)));

        // 5. Fallen leaf boat / goat's bitten half leaf.
        let boat_asset = shapes::read(&folder, "fallen_leaf_lod0.glb")?;
        let fallen_leaf =
            world.spawn((Transform3d::IDENTITY, Mesh3d::new(boat_asset), shapes::pose("fallen_leaf", 0.0)));
        show(world, fallen_leaf, false);

        Ok(Self {
            grips,
            parcel,
            fish,
            owner: None,
            handover: None,
            parcel_phase: 0.0,
            fish_state: FishState::Hidden,
            fish_phase: 0.0,
            leaf_patch,
            leaf_nodes: patch_spec.nodes,
            patch_shy: ShyTrack::new(patch_spec.close_s, patch_spec.reopen_s, patch_dur),
            shy_leaf,
            carried_shy: ShyTrack::new(patch_spec.close_s, patch_spec.reopen_s, shy_dur),
            boy_holds_shy: false,
            hollow_root,
            root_scraped: false,
            fallen_leaf,
            boat_bitten: false,
            boat_time: 0.0,
            boat_state: String::new(),
            water_level,
        })
    }

    fn parcel_grips(&self, owner: Carrier) -> &[Grip] {
        match owner {
            Carrier::Boy => &self.grips.boy.parcel,
            Carrier::Mother => &self.grips.mum.parcel,
            Carrier::Father => &self.grips.dad.parcel,
        }
    }

    /// Whether the parcel handover animation between Boy and Dad is currently in progress.
    pub(crate) fn is_handing_over(&self) -> bool {
        self.handover.is_some()
    }

    /// World position of the parcel or offered fish during an exchange, so the camera keeps the hands clear of posts.
    pub(crate) fn exchange_point(&self, world: &World) -> Option<Vec3> {
        if self.handover.is_some() || self.owner.is_some() {
            return world.get_component::<Transform3d>(self.parcel).map(|tf| tf.translation);
        }
        if matches!(self.fish_state, FishState::DadOffers | FishState::BoyHolds) {
            return world.get_component::<Transform3d>(self.fish).map(|tf| tf.translation);
        }
        None
    }

    /// Whether Dad is currently offering the last missed piece of smoked fish to the boy.
    pub(crate) fn dad_offers_fish(state: &State) -> bool {
        state
            .cast
            .get(DAD)
            .and_then(|dad| dad.order.as_ref())
            .is_some_and(|order| order.carries.as_deref() == Some("missed_fish"))
    }

    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        people: &People,
        rules: &Rules,
        map: &Map,
        ground: &Ground,
        goat: Option<&Goat>,
    ) {
        let state = &rules.scenario.state;
        self.follow_parcel_and_fish(world, people, state);
        self.follow_shy_leaves(world, people, rules, map, ground);
        self.follow_hollow_root(world, state);
        self.follow_fallen_leaf(world, rules, map, ground, goat);
    }

    fn follow_parcel_and_fish(&mut self, world: &mut World, people: &People, state: &State) {
        let boy_has_parcel = state.cast.get(HERO).is_some_and(|h| h.carrying.iter().any(|c| c.item == "parcel"));
        let boy_has_fish = state.cast.get(HERO).is_some_and(|h| h.carrying.iter().any(|c| c.item == "missed_fish"));
        let dad_offers_fish = Self::dad_offers_fish(state);
        let q2 = state.quests.get("q2").map(String::as_str);
        let mum_holds = state
            .cast
            .get(MUM)
            .and_then(|mum| mum.order.as_ref())
            .is_some_and(|order| order.carries.as_deref() == Some("parcel"));
        let dad_carries_meal = state
            .cast
            .get(DAD)
            .and_then(|dad| dad.order.as_ref())
            .is_some_and(|order| matches!(order.carries.as_deref(), Some("parcel" | "missed_fish")));

        let owner = if boy_has_parcel {
            Some(Carrier::Boy)
        } else if matches!(q2, Some("word" | "log" | "listen")) || (q2 == Some("back") && dad_carries_meal) {
            Some(Carrier::Father)
        } else if mum_holds {
            Some(Carrier::Mother)
        } else {
            None
        };

        // Trigger smooth handover animation when the boy hands the parcel to standing Dad.
        if self.owner == Some(Carrier::Boy) && owner == Some(Carrier::Father) && !people.is_seated {
            self.handover = Some(Handover { elapsed: 0.0 });
        } else if let Some(previous) = self.owner.filter(|last| Some(*last) != owner)
            && self.handover.is_none()
            && let Some(person) = people.drawn(previous.who()).and_then(|e| world.get_component_mut::<Character>(e))
        {
            person.set_layer(arms::MEAL, 0.0, 0.25);
            if previous == Carrier::Boy {
                person.set_layer(arms::OFFER, 0.0, 0.25);
            }
        }
        self.owner = owner;

        // Advance handover timer if active.
        if let Some(handover) = &mut self.handover {
            handover.elapsed += TICK;
            if handover.elapsed >= HANDOVER_END_S || owner != Some(Carrier::Father) || people.is_seated {
                if let Some(boy) = people.drawn(HERO).and_then(|e| world.get_component_mut::<Character>(e)) {
                    boy.set_layer(arms::MEAL, 0.0, 0.25);
                    boy.set_layer(arms::OFFER, 0.0, 0.25);
                }
                self.handover = None;
            }
        }

        // Update parcel arm layers for Boy, Dad, and Mum.
        if let Some(handover) = &self.handover {
            let offering = handover.elapsed < HANDOVER_PASS_S;
            if let Some(boy) = people.drawn(HERO).and_then(|e| world.get_component_mut::<Character>(e)) {
                boy.set_layer(arms::MEAL, 0.0, 0.20);
                boy.set_layer(arms::OFFER, if offering { 1.0 } else { 0.0 }, 0.25);
            }
            if let Some(dad) = people.drawn(DAD).and_then(|e| world.get_component_mut::<Character>(e)) {
                dad.set_layer(arms::MEAL, 1.0, 0.25);
            }
        } else {
            for carrier in [Carrier::Mother, Carrier::Boy, Carrier::Father] {
                let active = owner == Some(carrier) && !(carrier == Carrier::Father && people.is_seated);
                let hold_parcel = active && !(carrier == Carrier::Father && dad_offers_fish);
                if let Some(actor) = people.drawn(carrier.who()).and_then(|e| world.get_component_mut::<Character>(e)) {
                    actor.set_layer(arms::MEAL, if hold_parcel { 1.0 } else { 0.0 }, 0.25);
                    if carrier == Carrier::Boy {
                        actor.set_layer(arms::OFFER, 0.0, 0.25);
                    }
                }
            }
        }

        // Parcel visibility and unfolding (`Slack` → `Lift` → `Open`).
        show(world, self.parcel, owner.is_some());
        let should_open = owner == Some(Carrier::Father)
            && self.handover.is_none()
            && matches!(q2, Some("word" | "log" | "listen" | "back"));
        let target_parcel_phase = if should_open { 1.0 } else { 0.0 };
        if self.parcel_phase != target_parcel_phase {
            if matches!(q2, Some("log" | "listen" | "back")) {
                // Already opened in earlier scenes/saves.
                self.parcel_phase = 1.0;
            } else {
                let step = TICK / UNFOLD_S;
                self.parcel_phase =
                    if target_parcel_phase > self.parcel_phase { (self.parcel_phase + step).min(1.0) } else { 0.0 };
            }
            put(world, self.parcel, shapes::pose("parcel", self.parcel_phase));
        }

        // Fish state machine: hidden, inside open parcel, held out by Dad, or carried by Boy.
        let dad_free_to_offer = !people.is_seated
            || people
                .drawn(DAD)
                .and_then(|e| world.get_component::<Character>(e))
                .is_some_and(|c| c.motion() == Some("sit"));
        let parcel_is_empty = q2 == Some("back") || boy_has_fish || (dad_offers_fish && dad_free_to_offer);
        let next_fish = if boy_has_fish {
            FishState::BoyHolds
        } else if dad_offers_fish && dad_free_to_offer {
            FishState::DadOffers
        } else if owner == Some(Carrier::Father) && self.parcel_phase > 0.35 && !parcel_is_empty {
            FishState::InParcel
        } else {
            FishState::Hidden
        };
        self.fish_state = next_fish;

        // Fish arm layers on Boy and Dad.
        if let Some(boy) = people.drawn(HERO).and_then(|e| world.get_component_mut::<Character>(e)) {
            boy.set_layer(arms::FISH, if next_fish == FishState::BoyHolds { 1.0 } else { 0.0 }, 0.25);
        }
        if let Some(dad) = people.drawn(DAD).and_then(|e| world.get_component_mut::<Character>(e)) {
            let standing_offer = next_fish == FishState::DadOffers && !people.is_seated;
            let seated_offer = next_fish == FishState::DadOffers && people.is_seated;
            dad.set_layer(arms::FISH, if standing_offer { 1.0 } else { 0.0 }, 0.25);
            dad.set_layer(arms::FISH_SEATED, if seated_offer { 1.0 } else { 0.0 }, 0.25);
        }

        // Fish visibility & morph keys (`Rest` = 0.0, `Broken` = 0.5, `Last` = 1.0).
        show(world, self.fish, next_fish != FishState::Hidden);
        let broken = state.flags.contains("fish_in_pieces");
        let target_fish_phase = match next_fish {
            FishState::BoyHolds | FishState::DadOffers => 1.0, // Last = 1, Broken = 0
            FishState::InParcel if broken => 0.5,              // Broken = 1
            FishState::InParcel | FishState::Hidden => 0.0,    // Whole fish
        };
        if (self.fish_phase - target_fish_phase).abs() > 1e-4 {
            // Smoothly reduce Broken to 0 as Last rises to 1 when offering the missed piece.
            if next_fish == FishState::DadOffers && self.fish_phase >= 0.49 && self.fish_phase < 1.0 {
                self.fish_phase = (self.fish_phase + TICK * 2.0).min(1.0);
            } else {
                self.fish_phase = target_fish_phase;
            }
            put(world, self.fish, shapes::pose("fish", self.fish_phase));
        }
    }

    fn follow_shy_leaves(&mut self, world: &mut World, people: &People, rules: &Rules, map: &Map, ground: &Ground) {
        let state = &rules.scenario.state;

        // 1. Patch of 6 shy leaves at the spring (`leaf_patch`).
        let patch = state.plants.get("leaf_patch");
        if let Some(patch) = patch {
            let changed = world.get_component::<Parts3d>(self.leaf_patch).is_some_and(|parts| {
                self.leaf_nodes
                    .iter()
                    .zip(&patch.leaves)
                    .any(|(name, leaf)| parts.0.get(name).is_none_or(|p| p.visible != (*leaf != Leaf::Taken)))
            });
            if changed && let Some(parts) = world.get_component_mut::<Parts3d>(self.leaf_patch) {
                for (name, leaf) in self.leaf_nodes.iter().zip(&patch.leaves) {
                    parts.part(name).visible = *leaf != Leaf::Taken;
                }
            }
        }
        let patch_phase = self.patch_shy.step(patch);
        put(world, self.leaf_patch, Animation3d(Play::new("Shy").once().speed(0.0).phase(patch_phase)));

        // 2. Single lifted clod (`shy_leaf`), held in both cupped palms (`carry_cupped` / `kneel_scoop`)
        //    or buried at `etebom_step`.
        let carried = state.cast.get(HERO).and_then(|hero| hero.carrying.iter().find(|c| c.item == "shy_leaf"));
        let planted = carried.is_none() && state.flags.contains("shy_leaf_planted");
        self.boy_holds_shy =
            carried.is_some() && people.boy.as_ref().is_none_or(|boy| boy.holds.as_deref() == Some("shy_leaf"));

        show(world, self.shy_leaf, self.boy_holds_shy || planted);
        if self.boy_holds_shy
            && let Some(carried) = carried
        {
            let phase = self.carried_shy.step(carried.plant.as_ref());
            put(world, self.shy_leaf, Animation3d(Play::new("Shy").once().speed(0.0).phase(phase)));
        } else if planted {
            if let Some(step) = rules.content.place(state).spots.get("etebom_step") {
                let at = map.point(step.at);
                let y = ground.floor(at).unwrap_or(0.0);
                // Pivot is at the soil line, burying the wet clod and leaving the open rosette above earth.
                put(
                    world,
                    self.shy_leaf,
                    Transform3d { translation: at.with_y(y), rotation: east_rotation(map), ..Transform3d::IDENTITY },
                );
            }
            put(world, self.shy_leaf, Animation3d(Play::new("Shy").once().speed(0.0).phase(0.0)));
        }
    }

    fn follow_hollow_root(&mut self, world: &mut World, state: &State) {
        let scraped = state.things.get("hollow_root").and_then(|t| t.is.as_deref()) == Some("scraped");
        if scraped != self.root_scraped {
            self.root_scraped = scraped;
            put(world, self.hollow_root, shapes::pose("hollow_root", if scraped { 1.0 } else { 0.0 }));
        }
    }

    fn follow_fallen_leaf(
        &mut self,
        world: &mut World,
        rules: &Rules,
        map: &Map,
        ground: &Ground,
        goat: Option<&Goat>,
    ) {
        let state = &rules.scenario.state;
        let Some(thing_def) = rules.content.place(state).things.get("fallen_leaf") else {
            show(world, self.fallen_leaf, false);
            return;
        };
        let status = state
            .things
            .get("fallen_leaf")
            .and_then(|t| t.is.as_deref())
            .or(thing_def.state.as_deref())
            .unwrap_or("fallen");

        if self.boat_state != status {
            self.boat_state.clear();
            self.boat_state.push_str(status);
            self.boat_time = 0.0;
        } else {
            self.boat_time += TICK;
        }

        let q1_done = state.quests.get("q1").map(String::as_str) == Some("done");
        let in_goat_mouth = status == "eaten" && !q1_done && goat.is_some();
        let visible = status != "eaten" || in_goat_mouth;
        show(world, self.fallen_leaf, visible);
        if !visible {
            return;
        }

        let bitten = in_goat_mouth;
        if bitten != self.boat_bitten {
            self.boat_bitten = bitten;
            put(world, self.fallen_leaf, shapes::pose("fallen_leaf", if bitten { 1.0 } else { 0.0 }));
        }

        if in_goat_mouth {
            if let Some(socket) = goat.and_then(|g| g.leaf_socket(world)) {
                put(world, self.fallen_leaf, socket);
            }
            return;
        }

        let base = thing_def.at;
        let east_rot = east_rotation(map);
        let float_pt = rpg_core::Vec3::new(base.x + 0.43, base.y + 0.41, -0.05);
        let sail_mid = rpg_core::Vec3::new(151.2, 157.4, -0.05);
        let shore_pt = rpg_core::Vec3::new(149.8, 160.3, -0.02);

        let (village_pos, bob, yaw_extra) = match status {
            "floating" => {
                let bob = (self.boat_time * 2.8).sin() * 0.004;
                (float_pt, bob, (self.boat_time * 0.4).sin() * 0.08)
            }
            "sailing" => {
                // Smoothly sail across the pool over 10 seconds toward shore_pt.
                let t = (self.boat_time / 10.0).clamp(0.0, 1.0);
                let pos = if t < 0.25 {
                    let k = t / 0.25;
                    lerp_v3(float_pt, sail_mid, f64::from(k))
                } else {
                    let k = (t - 0.25) / 0.75;
                    lerp_v3(sail_mid, shore_pt, f64::from(k))
                };
                let bob = (self.boat_time * 3.2).sin() * 0.005;
                (pos, bob, 0.35 * t + (self.boat_time * 1.1).sin() * 0.10)
            }
            "ashore" => (shore_pt, 0.0, 0.42),
            _ => (base, 0.0, 0.0),
        };

        let world_pt = map.point(rpg_core::Vec3::new(village_pos.x, village_pos.y, 0.0));
        let ground_y = ground.floor(world_pt);
        #[expect(clippy::cast_possible_truncation, reason = "small height offset in metres")]
        let y = match (status, ground_y, self.water_level) {
            ("floating" | "sailing", Some(h), Some(water)) => h.max(water) + bob,
            ("floating" | "sailing", _, _) => ground_y.unwrap_or(0.0) + village_pos.z as f32 + bob,
            _ => ground_y.unwrap_or(0.0) + village_pos.z as f32,
        };
        let tilt = if matches!(status, "floating" | "sailing") {
            Quat::from_rotation_x((self.boat_time * 2.1).sin() * 0.04)
                * Quat::from_rotation_z((self.boat_time * 1.7).cos() * 0.04)
        } else {
            Quat::IDENTITY
        };
        put(
            world,
            self.fallen_leaf,
            Transform3d {
                translation: world_pt.with_y(y),
                rotation: east_rot * Quat::from_rotation_y(yaw_extra) * tilt,
                ..Transform3d::IDENTITY
            },
        );
    }

    /// Runs in `FixedPostUpdate` after `CharacterPlugin` writes bone transforms, so carried
    /// items stay locked to wrists with zero one-frame lag.
    pub(crate) fn settle(&self, world: &mut World, people: &People, goat: Option<&Goat>) {
        // 1. Parcel placement (in hand, during handover transfer, or resting on Dad's log).
        let mut parcel_place = None;
        if let Some(handover) = &self.handover {
            let boy_at = people.drawn(HERO).and_then(|e| self.grips.boy.parcel[0].held(world, e));
            let dad_at = people.drawn(DAD).and_then(|e| self.grips.dad.parcel[0].held(world, e));
            let at = match (boy_at, dad_at) {
                (Some(_), Some(d)) if handover.elapsed >= HANDOVER_PASS_S => Some(d),
                (Some(b), Some(d)) if handover.elapsed > HANDOVER_OFFER_S => {
                    let t =
                        ((handover.elapsed - HANDOVER_OFFER_S) / (HANDOVER_PASS_S - HANDOVER_OFFER_S)).clamp(0.0, 1.0);
                    let s = t * t * (3.0 - 2.0 * t);
                    Some(Transform3d {
                        translation: b.translation.lerp(d.translation, s),
                        rotation: b.rotation.slerp(d.rotation, s),
                        ..Transform3d::IDENTITY
                    })
                }
                (Some(b), _) => Some(b),
                (None, d) => d,
            };
            if let Some(at) = at {
                put(world, self.parcel, at);
                parcel_place = Some(at);
            }
        } else if let Some(owner) = self.owner {
            if people.is_seated && owner == Carrier::Father {
                if let Some(dad) = people.drawn(DAD)
                    && let Some(dad_tf) = world.get_component::<Transform3d>(dad)
                {
                    let at = Transform3d {
                        translation: dad_tf.translation + dad_tf.rotation * Vec3::new(-0.53, 0.465, 0.0),
                        rotation: dad_tf.rotation
                            * Quat::from_rotation_x(-0.20)
                            * Quat::from_rotation_y(std::f32::consts::PI),
                        ..Transform3d::IDENTITY
                    };
                    put(world, self.parcel, at);
                    parcel_place = Some(at);
                }
            } else if let Some(entity) = people.drawn(owner.who())
                && let Some(at) = self.parcel_grips(owner)[0].held(world, entity)
            {
                put(world, self.parcel, at);
                parcel_place = Some(at);
            }
        }

        // 2. Fish placement (inside open parcel, held out by Dad, or carried by Boy).
        match self.fish_state {
            FishState::Hidden => {}
            FishState::InParcel => {
                if let Some(at) = parcel_place {
                    put(world, self.fish, at);
                }
            }
            FishState::DadOffers => {
                if let Some(dad) = people.drawn(DAD)
                    && let Some(at) = self.grips.dad.fish[0].held(world, dad)
                {
                    put(world, self.fish, unoffset_fish(at));
                }
            }
            FishState::BoyHolds => {
                if let Some(boy) = people.drawn(HERO)
                    && let Some(at) = self.grips.boy.fish[0].held(world, boy)
                {
                    put(world, self.fish, unoffset_fish(at));
                }
            }
        }

        // 3. Shy leaf clod nestled into Boy's two cupped palms (`kneel_scoop` / `carry_cupped`).
        if self.boy_holds_shy
            && let Some(boy) = people.drawn(HERO)
            && let Some(at) = held_cupped(&self.grips.boy.shy_leaf, world, boy)
        {
            put(world, self.shy_leaf, at);
        }

        // 4. Bitten half leaf locked to the goat's chewing mouth socket.
        if self.boat_bitten
            && let Some(socket) = goat.and_then(|g| g.leaf_socket(world))
        {
            put(world, self.fallen_leaf, socket);
        }
    }
}

/// Places a cupped load between two palms, keeping it resting toward the lower palm when one arm
/// dips during a walking stride so the lower palm never drops away beneath it.
fn held_cupped(grips: &[Grip; 2], world: &World, person: Entity) -> Option<Transform3d> {
    let a = grips[0].held(world, person)?;
    let b = grips[1].held(world, person)?;
    let mid = a.translation.lerp(b.translation, 0.5);
    let low = a.translation.y.min(b.translation.y);
    let translation = mid.with_y(low + (mid.y - low) * 0.20);
    let q = if a.rotation.dot(b.rotation) < 0.0 { -b.rotation } else { b.rotation };
    Some(Transform3d { translation, rotation: a.rotation.slerp(q, 0.5), ..Transform3d::IDENTITY })
}

fn unoffset_fish(at: Transform3d) -> Transform3d {
    Transform3d { translation: at.translation - at.rotation * FISH_NODE_OFFSET, ..at }
}

/// Rotation that maps village east (+X) / north (-Z) into the Landing model's world frame.
fn east_rotation(map: &Map) -> Quat {
    let x = map.direction(rpg_core::Vec3::new(1.0, 0.0, 0.0));
    Quat::from_rotation_y((-x.z).atan2(x.x))
}

/// Rotation that maps local +X along village `(cos(yaw), sin(yaw))` in the Landing world frame.
fn east_heading_rotation(map: &Map, yaw_from_east_rad: f64) -> Quat {
    let (sin, cos) = yaw_from_east_rad.sin_cos();
    let x = map.direction(rpg_core::Vec3::new(cos, sin, 0.0));
    Quat::from_rotation_y((-x.z).atan2(x.x))
}

fn lerp_v3(a: rpg_core::Vec3, b: rpg_core::Vec3, t: f64) -> rpg_core::Vec3 {
    rpg_core::Vec3::new(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shy_track_closes_holds_and_reopens_smoothly() {
        let mut track = ShyTrack::new(0.34, 6.0, 6.78);
        let open = Plants { leaves: vec![Leaf::Open], still_ticks: 0, startled: Default::default() };
        assert_eq!(track.step(Some(&open)), 0.0);

        // Startled: closes over 0.34s (~20 ticks).
        let mut shut = Plants { leaves: vec![Leaf::Shut], still_ticks: 0, startled: Default::default() };
        let mut phase = 0.0;
        for _ in 0..25 {
            phase = track.step(Some(&shut));
        }
        assert!((phase - 0.34 / 6.78).abs() < 0.01, "closed phase {phase}");

        // Standing still approaches reopen_s.
        shut.still_ticks = 300; // 5.0 s
        let mid = track.step(Some(&shut));
        assert!(mid > 0.34 / 6.78 && mid <= 6.0 / 6.78, "waiting phase {mid}");

        // Reopens cleanly back to 0.0 once open.
        let mut p = track.step(Some(&open));
        assert!(p >= 6.0 / 6.78 - 0.01, "reopen start {p}");
        for _ in 0..60 {
            p = track.step(Some(&open));
        }
        assert_eq!(p, 0.0);
    }

    #[test]
    #[ignore = "needs the sealed quest objects, Landing, people and doe"]
    fn all_five_quest_objects_load_and_track_states() {
        use crate::files::tests::library;
        use crate::play::{self, Finish, Game};
        use crate::rules::Who;
        use leptoskit_game::leptoskit_3d::AntiAliasing;

        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let rules = Rules::new(lib.content, scenario, Who::Hands);
        let mut app = play::app(
            rules,
            &place,
            &art,
            false,
            Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true },
        )
        .expect("game");

        app.step_fixed();
        {
            let game = app.world().get::<Game>().expect("game");
            let quest = game.quest.as_ref().expect("quest objects");
            // Parcel visible in boy's hands; hollow_root visible & mossy; fallen_leaf fallen.
            assert!(app.world().get_component::<Mesh3d>(quest.parcel).expect("parcel").visible);
            assert!(!app.world().get_component::<Mesh3d>(quest.fish).expect("fish").visible);
            assert!(app.world().get_component::<Mesh3d>(quest.hollow_root).expect("root").visible);
            assert!(!quest.root_scraped);
            // Goat leaf socket resolves cleanly.
            let socket = game.goat.as_ref().and_then(|g| g.leaf_socket(app.world()));
            assert!(socket.is_some(), "goat leaf socket should resolve");
        }

        // Scrape the hollow root and give the parcel to Dad (with fish_in_pieces flag).
        {
            let game = app.world_mut().get_mut::<Game>().expect("game");
            game.rules.scenario.state.things.entry("hollow_root".into()).or_default().is = Some("scraped".into());
            game.rules.scenario.state.flags.insert("fish_in_pieces".into());
            game.rules.scenario.state.cast.get_mut(HERO).expect("hero").carrying.retain(|c| c.item != "parcel");
            game.rules.scenario.state.quests.insert("q2".into(), "word".into());
        }
        for _ in 0..240 {
            app.step_fixed();
        }
        {
            let game = app.world().get::<Game>().expect("game");
            let quest = game.quest.as_ref().expect("quest objects");
            assert!(quest.root_scraped);
            assert!((quest.parcel_phase - 1.0).abs() < 0.01, "parcel should open: {}", quest.parcel_phase);
            assert!(app.world().get_component::<Mesh3d>(quest.fish).expect("fish").visible);
            assert!((quest.fish_phase - 0.5).abs() < 0.01, "broken fish phase: {}", quest.fish_phase);
        }
    }

    #[test]
    #[ignore = "needs sealed quest-01, child_10, Landing, GPU, and RPG_OUT"]
    fn boy_kneels_scoops_and_carries_shy_leaf_in_cupped_palms() {
        use std::path::Path;

        use leptoskit_game::leptoskit_3d::AntiAliasing;
        use leptoskit_game::{Camera3d, GameRenderer3d};

        use crate::files::tests::library;
        use crate::play::{self, Finish, Game};
        use crate::rules::Who;

        let out = std::env::var_os("RPG_OUT").expect("RPG_OUT");
        let out = Path::new(&out);
        std::fs::create_dir_all(out).expect("mkdir");
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = rpg_look::Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();

        // 1. Verify full kneel_down -> kneel_scoop (clod passes at 2.45s) -> kneel_up -> carry_cupped sequence
        //    on dry modelled ground, asserting knees, feet, and the plant 0.45 m ahead all rest above water.
        {
            let mut content = lib.content.clone();
            let water_level = place.water_level().unwrap_or(-0.82);
            let mut scenario = lib.scenario("quest2-parcel").expect("parcel");
            let plant_v = rpg_core::Vec3::new(46.2, 97.4, 0.0);
            if let Some(patch) = content.places.get_mut("village").and_then(|v| v.patches.get_mut("leaf_patch")) {
                patch.leaves = vec![plant_v];
            }
            {
                let hero = scenario.state.cast.get_mut(HERO).expect("hero");
                hero.at = rpg_core::Vec3::new(46.8, 98.1, 0.0);
                hero.facing = rpg_core::Vec3::new(-0.6, -0.7, 0.0);
                hero.carrying.clear();
            }
            let rules = Rules::new(content, scenario, Who::Hands);
            let mut game_app = play::app(
                rules,
                &place,
                &art,
                false,
                Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true },
            )
            .expect("game");
            for _ in 0..10 {
                game_app.step_fixed();
            }
            // Give hero `shy_leaf` as `lift_a_leaf` does, and watch the kneeling scoop sequence unfold.
            {
                let g = game_app.world_mut().get_mut::<Game>().expect("g");
                g.rules.scenario.state.cast.get_mut(HERO).expect("hero").carrying.push(rpg_core::Carried {
                    item: "shy_leaf".into(),
                    plant: Some(Plants { leaves: vec![Leaf::Open], still_ticks: 0, startled: Default::default() }),
                    run_ticks: 0,
                });
            }
            let mut renderer = GameRenderer3d::new().expect("GPU");
            let (w, h) = (1920_u32, 1080_u32);
            let mut motions_seen = Vec::new();
            let mut hidden_before_pass = false;
            let mut visible_after_pass = false;
            let mut scoop_rendered = false;
            let mut scoop_ticks = 0_u32;
            for _ in 0..540 {
                game_app.step_fixed();
                let (motion, shy_vis) = {
                    let w = game_app.world();
                    let g = w.get::<Game>().expect("g");
                    let boy_e = g.people.drawn(HERO).expect("boy");
                    let motion =
                        w.get_component::<Character>(boy_e).and_then(Character::motion).unwrap_or("").to_owned();
                    let shy_vis = w.get_component::<Mesh3d>(g.quest.as_ref().expect("q").shy_leaf).expect("m").visible;
                    (motion, shy_vis)
                };
                if motions_seen.last().map(String::as_str) != Some(motion.as_str()) {
                    motions_seen.push(motion.clone());
                }
                if motion == "kneel_down" && !shy_vis {
                    hidden_before_pass = true;
                }
                if motion == "kneel_scoop" {
                    scoop_ticks += 1;
                    if !scoop_rendered && shy_vis && scoop_ticks >= 185 {
                        // Verify ground height under both knees, both feet, and the plant 0.45 m ahead is above water.
                        {
                            let w = game_app.world();
                            let g = w.get::<Game>().expect("g");
                            let boy_e = g.people.drawn(HERO).expect("boy");
                            let boy_tf = *w.get_component::<Transform3d>(boy_e).expect("boy tf");
                            let ch = w.get_component::<Character>(boy_e).expect("boy char");
                            for joint in ["calf_l", "calf_r", "foot_l", "foot_r"] {
                                let b = ch.bone(joint).unwrap_or_else(|| panic!("missing bone {joint}"));
                                let world_pt = boy_tf.translation + boy_tf.rotation * b.translation;
                                let h_ground = g
                                    .ground_floor(world_pt)
                                    .unwrap_or_else(|| panic!("no modelled ground under {joint} at {world_pt:?}"));
                                assert!(
                                    h_ground > water_level + 0.05,
                                    "{joint} over water: ground={h_ground:.3} <= water={water_level:.3}"
                                );
                            }
                            let boy_fwd = crate::boy::ahead(g.people.boy.as_ref().expect("boy").yaw);
                            let plant_pt = boy_tf.translation + boy_fwd * 0.45;
                            let plant_h = g.ground_floor(plant_pt).expect("ground under plant 0.45 m ahead");
                            assert!(
                                plant_h > water_level + 0.05,
                                "plant 0.45 m ahead over water: ground={plant_h:.3} <= water={water_level:.3}"
                            );
                            println!("kneel dry-ground check OK: plant_h={plant_h:.3} > water={water_level:.3}");
                        }
                        // ~3.08 s into kneel_scoop (clod lifted in both palms before kneel_up).
                        let (eye_e, clod_at, boy_fwd) = {
                            let w = game_app.world();
                            let g = w.get::<Game>().expect("g");
                            let clod = w
                                .get_component::<Transform3d>(g.quest.as_ref().expect("q").shy_leaf)
                                .expect("tf")
                                .translation;
                            let boy = g.people.boy.as_ref().expect("boy");
                            (g.eye_entity(), clod, crate::boy::ahead(boy.yaw))
                        };
                        let side = boy_fwd.cross(Vec3::Y).normalize_or(Vec3::X);
                        let from = clod_at + boy_fwd * 0.72 + side * 0.52 + Vec3::Y * 0.25;
                        put(
                            game_app.world_mut(),
                            eye_e,
                            Transform3d::from_translation(from).looking_at(clod_at, Vec3::Y),
                        );
                        if let Some(cam) = game_app.world().get_component::<Camera3d>(eye_e).cloned() {
                            put(game_app.world_mut(), eye_e, Camera3d { fov_y: 34.0_f32.to_radians(), ..cam });
                        }
                        let mut rgba = Vec::new();
                        for _ in 0..8 {
                            rgba = renderer.render_frame(game_app.world_mut(), None, w, h).expect("render");
                        }
                        image::RgbaImage::from_raw(w, h, rgba)
                            .expect("rgba")
                            .save(out.join("engine_boy_kneel_scoop_clod.png"))
                            .expect("save");
                        println!("wrote {}", out.join("engine_boy_kneel_scoop_clod.png").display());
                        scoop_rendered = true;
                    }
                }
                if motion == "kneel_up" && shy_vis {
                    visible_after_pass = true;
                }
            }
            println!("kneel sequence motions: {motions_seen:?}");
            for req in ["kneel_down", "kneel_scoop", "kneel_up"] {
                assert!(motions_seen.iter().any(|m| m == req), "missing {req}: {motions_seen:?}");
            }
            assert!(hidden_before_pass && visible_after_pass, "clod should appear at kneel_scoop passes");
            assert!(scoop_rendered, "failed to render kneel_scoop still");
        }

        // 2. Render close-up stills on open sunlit Landing track: standing & walking with `carry_cupped`.
        let mut scenario = lib.scenario("quest2-parcel").expect("parcel");
        {
            let hero = scenario.state.cast.get_mut(HERO).expect("hero");
            hero.at = rpg_core::Vec3::new(47.0, 98.0, 0.0);
            hero.facing = rpg_core::Vec3::new(-0.6, -0.8, 0.0);
            hero.carrying = vec![rpg_core::Carried {
                item: "shy_leaf".into(),
                plant: Some(Plants { leaves: vec![Leaf::Open], still_ticks: 0, startled: Default::default() }),
                run_ticks: 0,
            }];
        }
        let recording = rpg_core::Recording {
            until_tick: 120,
            actions: vec![rpg_core::Recorded {
                tick: 45,
                action: rpg_core::Action::Go(rpg_core::Going {
                    heading: rpg_core::Heading::Direction(rpg_core::Vec3::new(-0.6, -0.8, 0.0)),
                    pace: rpg_core::Pace::Walk,
                }),
            }],
        };
        let rules = Rules::new(lib.content, scenario, Who::Recording(recording));
        let mut game_app = play::app(
            rules,
            &place,
            &art,
            false,
            Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true },
        )
        .expect("game");
        for _ in 0..44 {
            game_app.step_fixed();
        }
        let mut renderer = GameRenderer3d::new().expect("GPU");
        let (w, h) = (1920_u32, 1080_u32);
        let snap = |game_app: &mut leptoskit_game::GameApp, renderer: &mut GameRenderer3d, name: &str| {
            let (eye_e, clod_at, boy_fwd) = {
                let w = game_app.world();
                let g = w.get::<Game>().expect("g");
                let boy_e = g.people.drawn(HERO).expect("boy");
                let boy_tf = *w.get_component::<Transform3d>(boy_e).expect("boy tf");
                let ch = w.get_component::<Character>(boy_e).expect("boy char");
                let q = g.quest.as_ref().expect("q");
                let clod_tf = *w.get_component::<Transform3d>(q.shy_leaf).expect("tf");
                let hl = ch.bone("hand_l").expect("hand_l").translation;
                let hr = ch.bone("hand_r").expect("hand_r").translation;
                let ml = ch.bone("middle_02_l").expect("middle_02_l").translation;
                let mr = ch.bone("middle_02_r").expect("middle_02_r").translation;
                let inv = boy_tf.rotation.inverse();
                let clod_local = inv * (clod_tf.translation - boy_tf.translation);
                let a_local =
                    inv * (q.grips.boy.shy_leaf[0].held(w, boy_e).expect("a").translation - boy_tf.translation);
                let b_local =
                    inv * (q.grips.boy.shy_leaf[1].held(w, boy_e).expect("b").translation - boy_tf.translation);
                println!(
                    "{name}: motion={:?} phase={:.3} hand_l={hl:.4} hand_r={hr:.4} mid_l={ml:.4} mid_r={mr:.4} a={a_local:.4} b={b_local:.4} clod={clod_local:.4}",
                    ch.motion(),
                    ch.phase()
                );
                let boy = g.people.boy.as_ref().expect("boy");
                (g.eye_entity(), clod_tf.translation, crate::boy::ahead(boy.yaw))
            };
            let side = boy_fwd.cross(Vec3::Y).normalize_or(Vec3::X);
            let from = clod_at + boy_fwd * 0.80 + side * 0.48 + Vec3::Y * 0.22;
            put(game_app.world_mut(), eye_e, Transform3d::from_translation(from).looking_at(clod_at, Vec3::Y));
            if let Some(cam) = game_app.world().get_component::<Camera3d>(eye_e).cloned() {
                put(game_app.world_mut(), eye_e, Camera3d { fov_y: 34.0_f32.to_radians(), ..cam });
            }
            let mut rgba = Vec::new();
            for _ in 0..10 {
                rgba = renderer.render_frame(game_app.world_mut(), None, w, h).expect("render");
            }
            image::RgbaImage::from_raw(w, h, rgba).expect("rgba").save(out.join(name)).expect("save");
            println!("wrote {}", out.join(name).display());
        };
        snap(&mut game_app, &mut renderer, "engine_boy_carry_cupped_clod.png");

        // Walk forward 32 ticks (~0.53 s, mid-stride) while keeping shy_leaf cupped in both palms.
        for step in 1..=48 {
            game_app.step_fixed();
            if step % 8 == 0 {
                let w = game_app.world();
                let g = w.get::<Game>().expect("g");
                let boy_e = g.people.drawn(HERO).expect("boy");
                let boy_tf = *w.get_component::<Transform3d>(boy_e).expect("boy tf");
                let ch = w.get_component::<Character>(boy_e).expect("boy char");
                let q = g.quest.as_ref().expect("q");
                let clod_tf = *w.get_component::<Transform3d>(q.shy_leaf).expect("tf");
                let hl = ch.bone("hand_l").expect("hand_l").translation;
                let hr = ch.bone("hand_r").expect("hand_r").translation;
                let ml = ch.bone("middle_02_l").expect("middle_02_l").translation;
                let mr = ch.bone("middle_02_r").expect("middle_02_r").translation;
                let clod_local = boy_tf.rotation.inverse() * (clod_tf.translation - boy_tf.translation);
                println!(
                    "walk+{step:02}: motion={:?} phase={:.3} dy_hand={:.4} dy_mid={:.4} hand_l={hl:.4} hand_r={hr:.4} mid_l={ml:.4} mid_r={mr:.4} clod={clod_local:.4}",
                    ch.motion(),
                    ch.phase(),
                    hl.y - hr.y,
                    ml.y - mr.y,
                );
            }
            if step == 32 {
                {
                    let w = game_app.world();
                    let g = w.get::<Game>().expect("g");
                    let boy_e = g.people.drawn(HERO).expect("boy");
                    let motion = w.get_component::<Character>(boy_e).and_then(Character::motion);
                    assert_eq!(motion, Some("walk"), "expected walking mid-stride, got {motion:?}");
                }
                snap(&mut game_app, &mut renderer, "engine_boy_carry_cupped_walk.png");
            }
        }
    }
}
