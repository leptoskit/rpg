//! The rules move a thing in one tick. Draw the journey of its middle,
//! turning about the downstream edge and keeping the actual mesh on the bank.
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{Asset, ProceduralMaterial};
use leptoskit_game::{Character, Entity, Hand, Mesh3d, Part3d, Parts3d, Reach, Touch, Transform3d, World};
use rpg_core::{Event, HERO};
use rpg_look::Place;

use crate::boy::Boy;
use crate::ground::Ground;
use crate::map::Map;
use crate::people::{DAD, put, show};
use crate::play::TICK;
use crate::rules::Rules;

pub(crate) const IDS: [&str; 3] = ["stool", "basket_path", "crab_basket"];

/// The log and anything it pushes move together.
pub(crate) const SLIDE_SECONDS: f32 = 0.28;

#[derive(Clone, Copy, Debug, PartialEq)]
struct Pose {
    // The rules give the horizontal centre, including when lying down.
    centre: Vec3,
    turn: Quat,
}

impl Pose {
    fn new(at: Vec3, over: Option<Vec3>) -> Self {
        Self {
            centre: at.with_y(0.0),
            turn: over.map_or(Quat::IDENTITY, |way| Quat::from_rotation_arc(Vec3::Y, way.normalize())),
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Action {
    Fall,
    Slide,
    Lift,
    Settle,
}

#[derive(Clone, Copy)]
struct Grip {
    dad: Option<Entity>,
    local: Vec3,
    start: Vec3,
    // The moving hand faces the near side of the rim during a lift.
    outward: Option<Vec3>,
}

impl Grip {
    fn hand(self) -> Hand {
        if self.dad.is_some() { Hand::Left } else { Hand::Right }
    }

    fn touch(self, point: Vec3) -> Touch {
        let touch = Touch::at(point).over(0.22);
        match self.outward {
            Some(out) => touch.grip(0.016).facing(out),
            None => touch.flat(),
        }
    }
}

struct Move {
    action: Action,
    from: Pose,
    elapsed: f32,
    duration: f32,
    grip: Option<Grip>,
}

impl Move {
    /// The rules have already stood it up. Leave enough of Dad's pause
    /// for the whole roll, even if his hand never finds the seat.
    fn release_if_interrupted(&mut self, world: &mut World, rules: &Rules, id: &str, drawn: Option<Entity>) {
        let Some(dad) = self.grip.and_then(|grip| grip.dad) else { return };
        // The pause starts at StoodUp (STAYS in rpg_core::mend).
        let remaining = self.duration - self.elapsed;
        let deadline = rpg_core::ticks(1.5 - f64::from(remaining));
        let waiting = rules
            .scenario
            .state
            .cast
            .get(DAD)
            .filter(|person| person.going.is_none())
            .and_then(|person| person.mending.as_ref())
            .is_some_and(|mend| mend.on == id && mend.leg == rpg_core::Leg::Back && mend.ticks < deadline);
        let present = drawn == Some(dad) && world.get_component::<Transform3d>(dad).is_some();
        if let Some(actor) = world.get_component_mut::<Character>(dad) {
            if waiting && present {
                return;
            }
            actor.let_go(Hand::Left);
        }
        // Keep the same arc and elapsed time, but stop driving the arm.
        self.grip = None;
    }

    fn pose(&self, to: Pose, edge: f32, half: f32) -> Pose {
        let mut t = (self.elapsed / self.duration).clamp(0., 1.);
        if t >= 1. {
            return to;
        }
        if self.grip.is_some() && self.action != Action::Lift {
            // He builds up speed against the rim before the free skid.
            t = t.powi(3);
        }
        let eased = t * t * (3. - 2. * t);
        let from = self.from;
        let part = match self.action {
            Action::Fall => t * (0.5 + 0.5 * t),
            Action::Slide => t * (2. - t),
            _ => eased,
        };
        let turn = from.turn.slerp(to.turn, part);
        let mut centre = from.centre.lerp(to.centre, part);
        if self.action == Action::Lift {
            // Roll up about the grounded edge, drawing the base back
            // across the clay to its ruled position as the seat rises.
            let pivot = (from.turn * Vec3::Y) * edge - Vec3::Y * half;
            let base = (from.turn * pivot).lerp(to.turn * pivot, part);
            centre += (base - turn * pivot).with_y(0.);
        }
        if self.action == Action::Fall {
            let way = to.turn * Vec3::Y;
            let pivot = way * edge - Vec3::Y * half;
            // Only the travel beyond a pure roll is a skid.
            let roll = |rotation: Quat| (pivot - rotation * pivot).with_y(0.);
            // Friction stops the skid just before impact. In the last two
            // ticks the rim is still descending but no longer travels.
            let skid = 1. - (1. - t).powi(4);
            let rolling = from.centre + roll(turn) + (to.centre - from.centre - roll(to.turn)) * skid;
            let remaining = ((self.duration - self.elapsed) / (4. * TICK)).min(1.);
            centre = to.centre.lerp(rolling, remaining.powi(3));
        }
        Pose { centre, turn }
    }
}

pub(crate) struct Furniture {
    pub(crate) id: &'static str,
    node: String,
    scenery: Entity,
    origin: Vec3,
    middle: Vec3,
    half: f32,
    edge: f32,
    vertices: Vec<Vec3>,
    pose: Pose,
    part: Part3d,
    movement: Option<Move>,
    dust: Dust,
}

pub(crate) fn load(
    world: &mut World,
    scenery: Entity,
    place: &Place,
    rules: &Rules,
    map: &Map,
    ground: &Ground,
) -> Result<Vec<Furniture>, String> {
    let state = &rules.scenario.state;
    let village = rules.content.place(state);
    let dust =
        Arc::new(Asset::sphere(1., 8, 5, ProceduralMaterial::new().base_color([0.58, 0.28, 0.13, 0.13]).alpha_blend()));
    let mut items = Vec::new();
    for id in IDS {
        let Some(make) = village.make(id) else { continue };
        let node = village.things[id].node.as_ref().ok_or_else(|| format!("{id} needs a Landing node"))?;
        let origin = place.node(node)?.w_axis.truncate();
        let mut vertices = Vec::new();
        for piece in place.model().pieces().filter(|p| p.node() == node) {
            for triangle in piece.triangles() {
                vertices.extend(triangle.map(|v| v - origin));
            }
        }
        if vertices.is_empty() {
            return Err(format!("{id}: no triangles in {node}"));
        }
        vertices.sort_unstable_by_key(|v| v.to_array().map(f32::to_bits));
        vertices.dedup();
        let bottom = vertices.iter().map(|v| v.y).fold(f32::INFINITY, f32::min);
        let top = vertices.iter().map(|v| v.y).fold(f32::NEG_INFINITY, f32::max);
        let middle = Vec3::Y * f32::midpoint(bottom, top);
        let changed = state.things.get(id);
        let at = changed.and_then(|c| c.at).unwrap_or(village.things[id].at);
        let over = changed.and_then(|c| c.over).map(|way| map.direction(way));
        let to = Pose::new(map.point(at), over);
        let movement = changed.and_then(|c| {
            let falling = c.falling?;
            Some(Move {
                action: Action::Fall,
                from: Pose::new(map.point(falling.from), None),
                elapsed: state.tick.saturating_sub(c.since) as f32 * TICK,
                duration: falling.lands.saturating_sub(c.since).max(1) as f32 * TICK,
                grip: None,
            })
        });
        #[expect(clippy::cast_possible_truncation, reason = "metres in the model")]
        let edge = make.stands.edge as f32;
        let mut item = Furniture {
            id,
            node: node.clone(),
            scenery,
            origin,
            middle,
            half: middle.y - bottom,
            edge,
            vertices,
            pose: to,
            part: Part3d::REST,
            movement,
            dust: Dust::new(world, &dust),
        };
        let pose = item.movement.as_ref().map_or(to, |m| m.pose(to, edge, item.half));
        item.draw(world, ground, pose, 0.);
        items.push(item);
    }
    Ok(items)
}

impl Furniture {
    pub(crate) fn top(&self) -> Vec3 {
        self.point(self.middle) + Vec3::Y * self.half
    }

    fn point(&self, local: Vec3) -> Vec3 {
        self.origin + self.part.translation + self.part.rotation * local
    }

    fn approach(&self, boy: &mut Boy, ground: &Ground, lifting: bool) -> Grip {
        let way = self.pose.turn * Vec3::Y;
        // Lift from beside the arc. Reaching across the feet from the
        // bottom end would put his face in the path of the seat.
        let facing = if lifting {
            Vec3::Y.cross(way)
        } else {
            (self.pose.centre - boy.at).with_y(0.).normalize_or(crate::boy::ahead(boy.yaw))
        };
        let side = facing.cross(Vec3::Y);
        // Aim outside the top ring, slightly uphill on a fallen rim.
        // The nearest actual vertex supplies the contact point.
        let rim = self.middle + Vec3::Y * self.half - (facing + side * if lifting { 0.45 } else { 0. }) * 0.30;
        let grip = self
            .vertices
            .iter()
            .copied()
            .filter(|p| p.y >= self.middle.y + self.half * 0.8)
            .min_by(|a, b| a.distance_squared(rim).total_cmp(&b.distance_squared(rim)))
            .expect("top vertex");
        let at = self.point(grip);
        // Centre the sweep over his right hand, 22 cm off his midline.
        let travel = if lifting { ((self.pose.turn * (grip - self.middle)) - grip).dot(side) * 0.5 } else { 0. };
        let to = at - facing * if lifting { 0.40 } else { 0.35 } - side * (0.22 + travel);
        boy.brace(self.id, to, facing, at.y - ground.floor(to).unwrap_or(boy.at.y));
        Grip { dad: None, local: grip, start: at, outward: lifting.then(|| (-facing + Vec3::Y * 0.25).normalize()) }
    }

    fn dad_grip(&self, dad: Entity, at: Vec3) -> Grip {
        // Dad stops where his route ends. Favour the high edge of the
        // fallen seat, but keep it on his side once it is upright too.
        let out = (at - self.pose.centre).with_y(0.).normalize_or_zero();
        let rim = self.point(self.middle) + (out + Vec3::Y) * self.edge;
        let distance = |v: Vec3| {
            let upright = (v - self.middle - out * self.edge).with_y(0.);
            self.point(v).distance_squared(rim) + 0.45 * upright.length_squared()
        };
        let local = self
            .vertices
            .iter()
            .copied()
            .filter(|v| v.y > self.middle.y)
            .min_by(|&a, &b| distance(a).total_cmp(&distance(b)))
            .expect("seat");
        Grip { dad: Some(dad), local, start: self.point(local), outward: Some((out + Vec3::Y * 1.2).normalize()) }
    }

    pub(crate) fn dad_is_lifting(&self, mending: &rpg_core::Mending) -> bool {
        self.id == mending.on && self.movement.as_ref().and_then(|m| m.grip?.dad).is_some()
    }

    fn draw(&mut self, world: &mut World, ground: &Ground, pose: Pose, bounce: f32) {
        self.pose = pose;
        let base = (pose.centre - pose.turn * self.middle).with_y(0.);
        let mut height = f32::NEG_INFINITY;
        for v in &self.vertices {
            let p = base + pose.turn * *v;
            // The cached foot surface smooths out clods. Cast against the
            // triangles for vertices within two centimetres of supporting it.
            if ground.floor(p).is_some_and(|floor| floor - p.y > height - 0.02)
                && let Some(clay) = ground.height(p)
            {
                height = height.max(clay - p.y);
            }
        }
        let y = if height.is_finite() { height } else { self.origin.y };
        self.part = Part3d { translation: base.with_y(y + bounce) - self.origin, rotation: pose.turn, visible: true };
        if let Some(parts) = world.get_component_mut::<Parts3d>(self.scenery) {
            *parts.part(&self.node) = self.part;
        }
    }

    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        rules: &Rules,
        events: &[Event],
        (mut boy, dad): (Option<&mut Boy>, Option<Entity>),
        map: &Map,
        ground: &Ground,
    ) {
        self.dust.step(world);
        let state = &rules.scenario.state;
        let Some(changed) = state.things.get(self.id) else { return };
        let at = changed.at.unwrap_or(rules.content.place(state).things[self.id].at);
        let to = Pose::new(map.point(at), changed.over.map(|way| map.direction(way)));
        let mut action = None;
        let mut by_hand = false;
        let mut by_dad = false;
        for event in events {
            match event {
                Event::Did { who, verb, on, .. }
                    if who == HERO && on == self.id && matches!(verb.as_str(), "shove" | "tip" | "set_up") =>
                {
                    by_hand = true;
                }
                Event::WentOver { thing, .. } if thing == self.id => action = Some(Action::Fall),
                Event::StoodUp { thing, by, .. } if thing == self.id => {
                    action = Some(Action::Lift);
                    by_dad = by.as_deref() == Some(DAD);
                }
                Event::Slid { thing, .. } if thing == self.id => action = Some(Action::Slide),
                Event::CameToRest { thing, .. } if thing == self.id && self.movement.is_none() && self.pose != to => {
                    action = Some(Action::Settle);
                }
                _ => {}
            }
        }
        if action == Some(Action::Lift) && !by_hand && !by_dad {
            self.movement = None;
            self.draw(world, ground, to, 0.);
            return;
        }
        if let Some(action) = action {
            let grip = if by_dad && action == Action::Lift {
                dad.and_then(|dad| {
                    let place = world.get_component::<Transform3d>(dad)?;
                    Some(self.dad_grip(dad, place.translation))
                })
            } else {
                boy.as_deref_mut().filter(|_| by_hand).map(|boy| self.approach(boy, ground, action == Action::Lift))
            };
            let duration = match action {
                Action::Lift if by_dad => 0.58,
                Action::Lift => 0.72,
                _ if grip.is_some() => 0.42,
                Action::Fall => {
                    changed.falling.map_or(TICK, |f| f.lands.saturating_sub(changed.since).max(1) as f32 * TICK)
                }
                Action::Slide => SLIDE_SECONDS,
                Action::Settle => 0.15,
            };
            self.movement = Some(Move { action, from: self.pose, elapsed: 0., duration, grip });
        }
        let Some(motion) = &mut self.movement else {
            // Continuous scrapes only emit the first Slid.
            if self.pose != to {
                self.draw(world, ground, to, 0.);
            }
            return;
        };
        motion.release_if_interrupted(world, rules, self.id, dad);
        let grip = motion.grip;
        // Leaving the stance or failing to reach never starts a push.
        // A later event can supersede an interrupted attempt.
        if let Some(grip) = grip
            && motion.elapsed == 0.
        {
            let Some(entity) = grip.dad.or_else(|| boy.as_deref().filter(|b| b.braced(self.id)).map(|b| b.entity))
            else {
                return;
            };
            let Some(actor) = world.get_component_mut::<Character>(entity) else { return };
            if grip.dad.is_some() && actor.motion() != Some("pick_up") {
                return;
            }
            actor.reach_for(grip.hand(), grip.touch(grip.start));
            if actor.hand(grip.hand()) != Reach::There {
                return;
            }
        }
        let before = motion.elapsed;
        motion.elapsed += TICK;
        let since = motion.elapsed - motion.duration;
        let impact = motion.action == Action::Fall && before < motion.duration && since >= 0.;
        let scrape = motion.action == Action::Slide && before == 0.;
        let pose = motion.pose(to, self.edge, self.half);
        let bounce = if motion.action == Action::Fall { 0.10 } else { 0. };
        let lift = 4.905 * since.max(0.) * (bounce - since).max(0.);
        let elapsed = motion.elapsed;
        if since >= bounce {
            self.movement = None;
        }
        self.draw(world, ground, pose, lift);
        if let Some(grip) = grip
            && let Some(dad) = grip.dad
        {
            if let Some(actor) = world.get_component_mut::<Character>(dad) {
                actor.reach_for(Hand::Left, grip.touch(self.point(grip.local)));
            }
        } else if let Some(grip) = grip
            && let Some(boy) = boy.filter(|b| b.braced(self.id))
        {
            let point = self.point(grip.local);
            let lifting = grip.outward.is_some();
            if lifting {
                boy.lift_to(point.y - boy.at.y);
            }
            // Finish the push at arm's length. Leave the hand extended for
            // the follow-through as the prop moves out from under it.
            if (lifting || point.distance(grip.start) <= 0.11)
                && let Some(actor) = world.get_component_mut::<Character>(boy.entity)
            {
                actor.reach_for(Hand::Right, grip.touch(point));
            }
            if since >= 0. || !lifting && elapsed >= 0.32 {
                boy.release(self.id);
            }
        }
        if impact || scrape {
            let at = pose.centre + pose.turn * Vec3::Y * self.half * 0.75;
            self.dust.start(at.with_y(ground.floor(at).unwrap_or(self.origin.y)));
        }
    }
}

/// A few translucent motes share one mesh. They rise, drift and shrink away.
struct Dust {
    motes: [Entity; 6],
    at: Vec3,
    age: f32,
}

impl Dust {
    fn new(world: &mut World, mesh: &Arc<Asset>) -> Self {
        let motes = std::array::from_fn(|_| {
            let entity = world.spawn((Transform3d::IDENTITY, Mesh3d::new(Arc::clone(mesh))));
            show(world, entity, false);
            entity
        });
        Self { motes, at: Vec3::ZERO, age: 1. }
    }

    fn start(&mut self, at: Vec3) {
        self.at = at;
        self.age = 0.;
    }

    fn step(&mut self, world: &mut World) {
        if self.age >= 1. {
            return;
        }
        self.age += TICK / 0.38;
        let t = self.age;
        for (i, &entity) in self.motes.iter().enumerate() {
            show(world, entity, t < 1.);
            let angle = i as f32 * 2.4;
            let spread = Vec3::new(angle.cos(), 0., angle.sin()) * (0.035 + t * 0.12);
            let translation = self.at + spread + Vec3::Y * (0.018 + t * (0.09 + 0.015 * i as f32));
            let scale = Vec3::new(1., 0.64, 1.) * (0.06 * (1. - t).max(0.));
            put(world, entity, Transform3d { translation, scale, ..Transform3d::IDENTITY });
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::files::tests::library;
    use crate::play::{self, Finish, Game};
    use crate::rules::Who;
    use leptoskit_game::leptoskit_3d::AntiAliasing;
    use rpg_core::Scenario;

    #[test]
    fn even_the_shortest_fall_finishes_its_skid_before_the_last_film_frame() {
        for way in [Vec3::X, Vec3::NEG_Z, (Vec3::X + Vec3::Z).normalize()] {
            let to = Pose::new(way * 1.27, Some(way));
            let mut motion = Move {
                from: Pose::new(Vec3::ZERO, None),
                action: Action::Fall,
                elapsed: 0.,
                duration: 9. * TICK,
                grip: None,
            };
            assert_eq!(motion.pose(to, 0.1, 0.17).centre, Vec3::ZERO);
            for frame in [7., 8., 9.] {
                motion.elapsed = frame * TICK;
                let pose = motion.pose(to, 0.1, 0.17);
                assert!(pose.centre.distance(to.centre) < 0.01, "{frame} {:?}", pose.centre);
            }
            assert!((motion.pose(to, 0.1, 0.17).turn * Vec3::Y).distance(way) < 1e-5);
        }
    }

    fn start() -> Rules {
        let lib = library();
        let scenario = Scenario::parse(
            "shelter",
            r#"{"version":2,"title":"The stool","about":"At the shelter",
            "state":{"place":"village","day":1,"time_of_day":"golden_hour","seed":1612,
            "cast":{"hero":{"at":[42.45,93.64,0],"look":"stool"}}}}"#,
            &lib.content,
        )
        .expect("start");
        Rules::new(lib.content, scenario, Who::Hands)
    }

    #[test]
    fn a_scrape_keeps_the_pose_and_a_lift_rolls_about_the_base() {
        let lying = Pose::new(Vec3::X, Some(Vec3::Z));
        let slide = Move { action: Action::Slide, from: lying, elapsed: 0.14, duration: 0.28, grip: None };
        let part = slide.pose(Pose::new(Vec3::ZERO, Some(Vec3::Z)), 0.15, 0.28);
        assert!((part.turn * Vec3::Y).distance(Vec3::Z) < 1e-5);
        assert!(part.centre.x > 0. && part.centre.x < 0.5);
        let lift = Move { action: Action::Lift, ..slide };
        let halfway = lift.pose(Pose::new(Vec3::X, None), 0.15, 0.28);
        assert!(halfway.centre.z > 0.);
        assert!((halfway.turn * Vec3::Y).distance((Vec3::Y + Vec3::Z).normalize()) < 1e-5);
    }

    #[test]
    #[ignore = "requires the Landing pack"]
    fn six_landings_and_a_save_on_the_way_down() {
        let art = rpg_look::nearest_art().expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("Landing");
        let rules = start();
        let map = Map::new(rules.content.place(&rules.scenario.state), "landing").expect("map");
        let bank = crate::place::bank(&place, &map).expect("bank");
        let ground = Ground::with_bank(place.model(), place.materials(), place.nodes(), Some(&bank)).expect("ground");
        let mut world = World::new();
        let scenery = world.spawn((Parts3d::default(),));
        let mut worst = 0_f32;
        for (x, y) in [(1., 0.), (-0.6, 0.8), (-1., 0.), (-0.6, -0.8), (0., -1.), (0.6, -0.8)] {
            let mut rules = start();
            rules.scenario.state.cast.get_mut(HERO).expect("hero").at = rpg_core::Vec3::new(43.05 - x, 93.64 - y, 0.);
            let mut items = load(&mut world, scenery, &place, &rules, &map, &ground).expect("items");
            let stool = &mut items[0];
            let run = format!("run dir:{x},{y}").parse().expect("run");
            let mut resumed: Option<Scenario> = None;
            let mut gap = 0_f32;
            let mut depth = 0_f32;
            for tick in 0..65 {
                let action = match tick {
                    0 => Some(&run),
                    29 => Some(&rpg_core::Action::Stop),
                    _ => None,
                };
                let events = rules.scenario.step(&rules.content, action);
                if let Some(saved) = &mut resumed {
                    saved.step(&rules.content, action);
                }
                stool.follow(&mut world, &rules, &events, (None, None), &map, &ground);
                let part = world.get_component::<Parts3d>(scenery).expect("parts").0["stool"];
                let point = |v| stool.origin + part.translation + part.rotation * v;
                for v in &stool.vertices {
                    let p: Vec3 = point(*v);
                    depth = depth.max(ground.height(p).expect("clay") - p.y);
                }
                let state = &rules.scenario.state;
                let Some(changed) = state.things.get("stool") else { continue };
                if let Some(f) = changed.falling {
                    if f.lands.saturating_sub(state.tick) <= 2 {
                        let target = map.point(changed.at.expect("ruled centre"));
                        gap = gap.max((point(stool.middle) - target).with_y(0.).length());
                    }
                    if resumed.is_none() && state.tick >= u64::midpoint(changed.since, f.lands) {
                        let scenario =
                            Scenario::parse("save", &rules.scenario.to_json(), &rules.content).expect("read save");
                        let loaded = Rules::new(rules.content.clone(), scenario, Who::Hands);
                        let fresh = load(&mut world, scenery, &place, &loaded, &map, &ground).expect("resume");
                        assert!(fresh[0].part.translation.distance(part.translation) < 0.0001);
                        assert!(fresh[0].part.rotation.abs_diff_eq(part.rotation, 0.0001));
                        resumed = Some(loaded.scenario);
                    }
                }
            }
            assert_eq!(resumed.expect("saved in flight").state.hash(), rules.scenario.state.hash());
            assert!(stool.movement.is_none());
            println!("run {x},{y}: last two ticks {gap:.6} m, penetration {depth:.6} m");
            worst = worst.max(depth).max(gap);
        }
        assert!(worst < 0.01, "{worst} m");
    }

    #[test]
    #[ignore = "requires the Landing pack"]
    fn the_wide_basket_slides_and_the_creek_basket_turns_once_even_after_reload() {
        let art = rpg_look::nearest_art().expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("Landing");
        let ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");
        let mut world = World::new();
        let scenery = world.spawn((Parts3d::default(),));
        for (id, verb) in [("basket_path", "shove"), ("crab_basket", "tip")] {
            let mut rules = start();
            let village = rules.content.place(&rules.scenario.state);
            let map = Map::new(village, "landing").expect("map");
            let at = village.things[id].at;
            rules.scenario.state.cast.get_mut(HERO).expect("hero").at = rpg_core::Vec3::new(at.x - 0.6, at.y, 0.);
            let mut items = load(&mut world, scenery, &place, &rules, &map, &ground).expect("items");
            let item = items.iter_mut().find(|item| item.id == id).expect("basket");
            let look = format!("look {id}").parse().expect("look");
            let push = format!("use {verb}").parse().expect("use");
            for tick in 0..75 {
                let events = rules.scenario.step(&rules.content, [&look, &push].get(tick).copied());
                item.follow(&mut world, &rules, &events, (None, None), &map, &ground);
            }
            let changed = &rules.scenario.state.things[id];
            let centre = map.point(changed.at.expect("moved"));
            assert!(centre.distance(map.point(at)) > 0.1);
            let up = changed.over.map_or(Vec3::Y, |over| map.direction(over));
            assert_eq!(changed.over.is_some(), id == "crab_basket");
            let fresh = load(&mut world, scenery, &place, &rules, &map, &ground).expect("reload");
            let loaded = fresh.iter().find(|item| item.id == id).expect("basket");
            assert_eq!(item.part, loaded.part);
            assert!((loaded.point(loaded.middle) - centre).with_y(0.).length() < 0.001);
            assert!((loaded.part.rotation * Vec3::Y).distance(up) < 0.001);
        }
    }

    #[test]
    #[ignore = "requires the Landing pack"]
    fn a_missed_reach_does_not_move_the_stool() {
        let art = rpg_look::nearest_art().expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("Landing");
        let ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");
        let mut rules = start();
        let map = Map::new(rules.content.place(&rules.scenario.state), "landing").expect("map");
        let mut world = World::new();
        let scenery = world.spawn((Parts3d::default(),));
        let mut items = load(&mut world, scenery, &place, &rules, &map, &ground).expect("items");
        let stool = &mut items[0];
        let before = stool.part;
        // Without a rig the boy can step into position but cannot touch it.
        let mut boy = Boy::new(world.spawn((Transform3d::IDENTITY,)), 0.);
        let things = crate::things::Things::default();
        let look = "look stool".parse().expect("look");
        let push = "use shove".parse().expect("use");
        for tick in 0..210 {
            let events = rules.scenario.step(&rules.content, [&look, &push].get(tick).copied());
            boy.follow(&mut world, (&rules, &things), (&map, &ground), TICK, None);
            stool.follow(&mut world, &rules, &events, (Some(&mut boy), None), &map, &ground);
            assert_eq!(stool.part, before);
        }
        assert!(rules.scenario.state.things["stool"].over.is_some());
        assert!(!boy.is_busy());
    }

    const BANK: &str = r#"{"version":2,"title":"The stool","about":"At the shelter",
            "state":{"place":"village","day":1,"time_of_day":"golden_hour","seed":1612,"tick":2670,
            "cast":{"hero":{"at":[36.12,89.5,0],"look":"stool"},
            "dad":{"at":"by_the_net","look":"gift","order":{"look":"gift","pose":"carve",
            "doing":"carving something long, with his thumb along the wood","why":"It was promised for yesterday."}}},
            "things":{"stool":{"is":"over","at":[43.349,93.64,0.32],"over":[1,0,0],"since":0}}}}"#;

    #[test]
    #[ignore = "requires the game art and motion clips"]
    fn a_missed_or_interrupted_grip_releases_dad_and_finishes_the_roll() {
        let art = rpg_look::nearest_art().expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("Landing");
        let ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");
        let content = library().content;
        let bank = Scenario::parse("bank", BANK, &content).expect("scenario");
        let map = Map::new(content.place(&bank.state), "landing").expect("map");
        let (model, body, motions) = crate::people::WALKERS[1].read(&art).expect("Dad");
        #[derive(Debug)]
        enum Failure {
            Miss,
            Interrupted,
            Despawned,
        }
        for case in [Failure::Miss, Failure::Interrupted, Failure::Despawned] {
            let mut rules = Rules::new(content.clone(), bank.clone(), Who::Hands);
            let mut app = leptoskit_game::GameApp::new();
            app.add_plugin(leptoskit_game::CharacterPlugin);
            // Keep the rig at the model origin, well out of reach of the actual seat.
            let actor = Character::new(&body, &motions).playing("pick_up");
            let dad = app.world_mut().spawn((Transform3d::IDENTITY, Mesh3d::new(Arc::clone(&model)), actor));
            let scenery = app.world_mut().spawn((Parts3d::default(),));
            let mut items = load(app.world_mut(), scenery, &place, &rules, &map, &ground).expect("items");
            let stool = &mut items[0];
            let mut first = None;
            let mut steps = 0;
            let mut reset = None;
            for _ in 0..500 {
                let events = rules.scenario.step(&rules.content, None);
                let tick = rules.scenario.state.tick;
                if events.iter().any(|e| matches!(e, Event::StoodUp { thing, .. } if thing == "stool")) {
                    reset = Some(tick);
                }
                let Some(start) = reset else { continue };
                let elapsed = tick - start;
                if elapsed == 20 {
                    let actor = app.world().get_component::<Character>(dad).expect("reaching");
                    assert!(matches!(actor.hand(Hand::Left), Reach::OutOfReach(_)));
                    match case {
                        Failure::Interrupted => rules.scenario.state.cast.get_mut(DAD).expect("Dad").mending = None,
                        Failure::Despawned => assert!(app.world_mut().despawn(dad)),
                        Failure::Miss => {}
                    }
                }
                let before = stool.part;
                stool.follow(app.world_mut(), &rules, &events, (None, Some(dad)), &map, &ground);
                app.step_fixed();
                if stool.part != before {
                    first.get_or_insert(elapsed);
                    steps += 1;
                    assert!(before.rotation.angle_between(stool.part.rotation) < 0.08);
                    assert!(before.translation.distance(stool.part.translation) < 0.03);
                }
                if first.is_some()
                    && let Some(actor) = app.world().get_component::<Character>(dad)
                {
                    assert_eq!(actor.hand(Hand::Left), Reach::Free);
                }
                if elapsed == 89 {
                    assert!(stool.movement.is_none(), "still moving when Dad walks back");
                    break;
                }
            }
            let delay = first.expect("roll starts");
            println!("Dad {case:?}: roll begins after {delay} ticks, {steps} steps");
            assert_eq!(delay, if matches!(case, Failure::Miss) { 55 } else { 20 });
            assert!(steps >= 30);
            let fresh = load(app.world_mut(), scenery, &place, &rules, &map, &ground).expect("reload");
            assert_eq!(stool.part, fresh[0].part);
            assert_eq!(stool.part.rotation, Quat::IDENTITY);
        }
    }

    #[test]
    #[ignore = "requires the game art and motion clips"]
    fn dad_stops_and_takes_hold_before_the_stool_turns() {
        let art = rpg_look::nearest_art().expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("Landing");
        let content = library().content;
        let play = |json| {
            let scenario = Scenario::parse("bank", json, &content).expect("scenario");
            let replay = rpg_core::Recording { actions: vec![], until_tick: 3160 };
            let rules = Rules::new(content.clone(), scenario, Who::Recording(replay));
            let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
            play::app(rules, &place, &art, false, finish).expect("game")
        };
        let mut app = play(BANK);
        let mut grip = None;
        let mut contact = None;
        let mut turned = 0;
        let mut worst = 0_f32;
        let mut saved = None;
        let mut last = app.world().get::<Game>().expect("game").furniture("stool").part;
        for _ in 2670..3160 {
            app.update(TICK);
            let world = app.world();
            let game = world.get::<Game>().expect("game");
            let stool = game.furniture("stool");
            let state = &game.rules.scenario.state;
            if let Some(m) = &stool.movement {
                grip = m.grip;
            }
            let Some(held) = grip else { continue };
            let dad = game.people.drawn(DAD).expect("Dad");
            let body = world.get_component::<Character>(dad).expect("actor");
            let place = world.get_component::<Transform3d>(dad).expect("stance");
            let bone = |name| place.translation + place.rotation * body.bone(name).expect("bone").translation;
            let palm = bone("middle_02_l").lerp(bone("thumb_02_l"), 0.5);
            let gap = palm.distance(stool.point(held.local));
            if last != stool.part {
                if turned == 0 {
                    let (reach, before) = contact.expect("wait for his hand");
                    println!("Dad starts turning at {} after contact at {before:.5} m", state.tick);
                    assert_eq!(reach, Reach::There);
                    assert!(before < 0.025);
                }
                assert!(state.cast[DAD].going.is_none());
                let facing = (stool.pose.centre - place.translation).with_y(0.).normalize();
                assert!((place.rotation * Vec3::Z).dot(facing) > 0.98);
                assert_eq!(body.hand(Hand::Left), Reach::There);
                assert!(last.rotation.angle_between(stool.part.rotation) < 0.08);
                assert!(last.translation.distance(stool.part.translation) < 0.03);
                worst = worst.max(gap);
                turned += 1;
                if turned == 17 {
                    assert!(state.things["stool"].over.is_none());
                    assert!((0.5..0.9).contains(&(stool.part.rotation * Vec3::Y).y));
                    saved = Some(game.rules.scenario.to_json());
                }
                last = stool.part;
            }
            contact = Some((body.hand(Hand::Left), gap));
            if stool.movement.is_none() {
                grip = None;
            }
        }
        println!("Dad kept hold for {turned} ticks, greatest palm gap {worst:.5} m");
        assert!(turned >= 30 && worst < 0.025);
        assert_eq!(last.rotation, Quat::IDENTITY);
        let end = app.world().get::<Game>().expect("game").rules.scenario.state.hash();
        drop(app);
        // The rule already stood it up. Reload at rest, without a second lift.
        let mut loaded = play(&saved.expect("saved during the roll"));
        loop {
            let game = loaded.world().get::<Game>().expect("game");
            let stool = game.furniture("stool");
            assert_eq!(stool.part, last);
            assert!(stool.movement.is_none());
            if game.rules.is_over() {
                assert_eq!(game.rules.scenario.state.hash(), end);
                println!("Mid-lift reload agrees at {}: {end}", game.rules.scenario.state.tick);
                break;
            }
            loaded.update(TICK);
        }
    }

    #[test]
    #[ignore = "requires the game art and motion clips"]
    fn his_hand_arrives_for_the_shove_and_the_lift() {
        let art = rpg_look::nearest_art().expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("Landing");
        for id in IDS {
            let mut rules = start();
            let at = rules.content.place(&rules.scenario.state).things[id].at;
            let hero = rules.scenario.state.cast.get_mut(HERO).expect("hero");
            hero.at = rpg_core::Vec3::new(at.x - 0.6, at.y, 0.);
            let commands: &[(u64, &str)] = match id {
                "stool" => &[(0, "look stool"), (24, "use shove"), (219, "use set_up")],
                "basket_path" => &[(0, "look basket_path"), (20, "use shove")],
                _ => &[(0, "look crab_basket"), (20, "use tip"), (220, "walk crab_basket"), (275, "use set_up")],
            };
            let until_tick = commands.last().expect("commands").0 + 165;
            rules.who = Who::Recording(rpg_core::Recording {
                until_tick,
                actions: commands
                    .iter()
                    .map(|&(tick, text)| rpg_core::Recorded { tick, action: text.parse().expect("action") })
                    .collect(),
            });
            let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
            let mut app = play::app(rules, &place, &art, false, finish).expect("game");
            let item = app.world().get::<Game>().expect("game").furniture(id);
            let radius = item.vertices.iter().map(|v| v.with_y(0.).length()).fold(0.0_f32, f32::max);
            let mut contacts = [0, 0];
            let mut worst = [0_f32; 2];
            let mut closest = [f32::INFINITY; 2];
            let mut preceding = None;
            let mut push = 0_f32;
            for tick in 0..until_tick {
                app.update(TICK);
                let game = app.world().get::<Game>().expect("game");
                let item = game.furniture(id);
                let Some(m) = item.movement.as_ref() else { continue };
                let Some(grip) = m.grip else { continue };
                let boy = game.people.boy.as_ref().expect("boy");
                let actor = app.world().get_component::<Character>(boy.entity).expect("actor");
                let bone = |name| boy.at + crate::boy::turned(boy.yaw) * actor.bone(name).expect("bone").translation;
                let lifting = m.action == Action::Lift;
                let stage = usize::from(lifting);
                // Measure the posed bones against the moving vertex. The palm
                // pad lies below the bones between the wrist and knuckles.
                let hand = if lifting {
                    bone("middle_02_r").lerp(bone("thumb_02_r"), 0.5)
                } else {
                    bone("hand_r").lerp(bone("middle_01_r"), 0.55)
                };
                let point = item.point(grip.local);
                let distance = hand.distance(point);
                if m.elapsed == 0. {
                    assert_eq!(item.pose, m.from);
                    preceding = Some((distance, actor.hand(Hand::Right)));
                    continue;
                }
                if m.elapsed == TICK {
                    let (before, reach) = preceding.take().expect("wait for the hand");
                    println!("{id} lift={lifting} tick {tick}: hand before movement {before:.5} m");
                    assert_eq!(reach, Reach::There);
                    assert!(before < 0.025);
                    assert!(grip.local.y > item.middle.y);
                }
                if !lifting && distance < 0.025 {
                    push = push.max(point.distance(grip.start));
                }
                if lifting || m.elapsed <= 0.15 {
                    contacts[stage] += 1;
                    worst[stage] = worst[stage].max(distance);
                }
                // Enclose the entire turning mesh in a cylinder. Check the
                // head, torso, knees and arm against it in its own frame.
                let gap = |p: Vec3| {
                    let d = item.pose.turn.inverse() * (p - item.point(item.middle));
                    (d.y.abs() - item.half).max(d.with_y(0.).length() - radius)
                };
                let head = gap(bone("Head")) - 0.14;
                closest[0] = closest[0].min(head);
                for (name, r) in [
                    ("calf_r", 0.063),
                    ("calf_l", 0.063),
                    ("lowerarm_r", 0.04),
                    ("hand_r", 0.017),
                    ("hand_l", 0.035),
                    ("pelvis", 0.11),
                    ("spine_02", 0.105),
                ] {
                    let clearance = gap(bone(name)) - r;
                    closest[1] = closest[1].min(clearance);
                    assert!(clearance >= 0., "{id} tick {tick} {name} {clearance}");
                }
            }
            println!(
                "{id} push {push:.4} m, contact ticks {contacts:?}, maximum hand distances {worst:?} m, minimum head and body clearance {closest:?} m"
            );
            assert!(push > 0.06, "{id} lost the rim after {push} m");
            assert!(closest[0] > 0.);
            assert!(contacts[0] >= 8 && (id == "basket_path" || contacts[1] >= 40));
            assert!(worst.into_iter().all(|d| d < 0.025));
            assert!(app.world().get::<Game>().expect("game").furniture(id).movement.is_none());
        }
    }
}
