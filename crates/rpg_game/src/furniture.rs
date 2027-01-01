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
use crate::people::{put, show};
use crate::play::TICK;
use crate::rules::Rules;

pub(crate) const IDS: [&str; 3] = ["stool", "basket_path", "crab_basket"];

#[derive(Clone, Copy, PartialEq)]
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

struct Move {
    action: Action,
    from: Pose,
    elapsed: f32,
    duration: f32,
    // A point on the mesh, relative to its origin. Follow it as it turns.
    grip: Option<Vec3>,
}

impl Move {
    fn pose(&self, to: Pose, edge: f32, half: f32) -> Pose {
        let t = (self.elapsed / self.duration).clamp(0., 1.);
        if t >= 1. {
            return to;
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

    pub(crate) fn touch(&self) -> Option<Touch> {
        let motion = self.movement.as_ref()?;
        let touch = Touch::at(self.point(motion.grip?));
        Some(if motion.action == Action::Lift { touch.grip(0.018) } else { touch.flat() })
    }

    fn grip(&self, boy: &Boy) -> Vec3 {
        let toward = (boy.at - self.pose.centre).with_y(0.).normalize_or_zero();
        let near = self.top() + toward * self.edge;
        self.vertices
            .iter()
            .copied()
            .min_by(|a, b| self.point(*a).distance_squared(near).total_cmp(&self.point(*b).distance_squared(near)))
            .unwrap_or_default()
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
        mut boy: Option<&mut Boy>,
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
        for event in events {
            match event {
                Event::Did { who, verb, on, .. }
                    if who == HERO && on == self.id && matches!(verb.as_str(), "shove" | "tip" | "set_up") =>
                {
                    by_hand = true;
                }
                Event::WentOver { thing, .. } if thing == self.id => action = Some(Action::Fall),
                Event::StoodUp { thing, .. } if thing == self.id => action = Some(Action::Lift),
                Event::Slid { thing, .. } if thing == self.id => action = Some(Action::Slide),
                Event::CameToRest { thing, .. } if thing == self.id && self.movement.is_none() && self.pose != to => {
                    action = Some(Action::Settle);
                }
                _ => {}
            }
        }
        if action == Some(Action::Lift) && !by_hand {
            // The timed reset can name somebody twelve metres away, or
            // nobody. There is no approach in the rules to animate.
            self.movement = None;
            self.draw(world, ground, to, 0.);
            return;
        }
        if let Some(action) = action {
            let duration = match action {
                Action::Fall => {
                    changed.falling.map_or(TICK, |f| f.lands.saturating_sub(changed.since).max(1) as f32 * TICK)
                }
                Action::Slide => 0.28,
                Action::Lift => 0.45,
                Action::Settle => 0.15,
            };
            let grip = boy.as_deref_mut().filter(|_| by_hand).and_then(|boy| {
                let grip = self.grip(boy);
                boy.bend_to(self.id, self.point(grip), ground).then_some(grip)
            });
            self.movement = Some(Move { action, from: self.pose, elapsed: 0., duration, grip });
        }
        let Some(motion) = &mut self.movement else {
            // Continuous scrapes only emit the first Slid.
            if self.pose != to {
                self.draw(world, ground, to, 0.);
            }
            return;
        };
        if motion.grip.is_some() {
            let reaching = boy.filter(|boy| boy.reaching_for(self.id));
            if motion.elapsed == 0.
                && let Some(boy) = reaching.as_ref()
                && world.get_component::<Character>(boy.entity).is_some_and(|c| c.hand(Hand::Right) != Reach::There)
            {
                return;
            }
            if reaching.is_none() || motion.action != Action::Lift && motion.elapsed > 0.04 {
                motion.grip = None;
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
        if since >= bounce {
            self.movement = None;
        }
        self.draw(world, ground, pose, lift);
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
    fn a_scrape_keeps_the_pose_and_a_lift_keeps_the_centre() {
        let lying = Pose::new(Vec3::X, Some(Vec3::Z));
        let slide = Move { action: Action::Slide, from: lying, elapsed: 0.14, duration: 0.28, grip: None };
        let part = slide.pose(Pose::new(Vec3::ZERO, Some(Vec3::Z)), 0.15, 0.28);
        assert!((part.turn * Vec3::Y).distance(Vec3::Z) < 1e-5);
        assert!(part.centre.x > 0. && part.centre.x < 0.5);
        let lift = Move { action: Action::Lift, ..slide };
        let halfway = lift.pose(Pose::new(Vec3::X, None), 0.15, 0.28);
        assert_eq!(halfway.centre, lying.centre);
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
                stool.follow(&mut world, &rules, &events, None, &map, &ground);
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
                item.follow(&mut world, &rules, &events, None, &map, &ground);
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
    #[ignore = "requires the game art and motion clips"]
    fn his_hand_arrives_for_the_shove_and_the_lift() {
        let art = rpg_look::nearest_art().expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("Landing");
        let mut rules = start();
        rules.who = Who::Recording(
            serde_json::from_str(
                r#"{"actions":[
            {"do":"look stool","tick":0},{"do":"use shove","tick":24},{"do":"use set_up","tick":219}
            ],"until_tick":424}"#,
            )
            .expect("recording"),
        );
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut app = play::app(rules, &place, &art, false, finish).expect("game");
        let mut contacts = [0, 0];
        for _ in 0..424 {
            app.update(TICK);
            let game = app.world().get::<Game>().expect("game");
            let boy = game.people.boy.as_ref().expect("boy");
            let actor = app.world().get_component::<Character>(boy.entity).expect("character");
            let tick = game.rules.scenario.state.tick;
            if boy.bends_for() == Some("stool") && actor.hand(Hand::Right) == Reach::There {
                contacts[usize::from(tick >= 219)] += 1;
            }
        }
        println!("hand contact ticks {contacts:?}");
        assert!(contacts[0] > 0 && contacts[1] >= 20);
    }
}
