//! One game being played: the rules, and everything that follows them.
//!
//! It all happens in the engine's fixed steps, sixty a second, which is the
//! rules' own rate. The engine draws whatever moved between the last two.

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::path::Path;
use std::rc::Rc;

use gilrs::Gilrs;
use leptoskit_game::glam::Vec3;
use leptoskit_game::leptoskit_3d::{AntiAliasing, ContactShadows, LocalExposure, ShadowConfig};
use leptoskit_game::{
    Camera3d, CharacterPlugin, CloseWindow, Entity, GameApp, GameWindow, Gaze, Interpolation, Pointer,
    Render3dSettings, RenderStats, Stage, Time, Transform3d, World,
};
use rpg_core::{HERO, TICKS_PER_SECOND};
use rpg_look::{Place, SHADOWS, Size};

use crate::boy::{Boy, HIPS, turned};
use crate::camera::{Camera, Subject, turn_between, yaw_of};
use crate::gaze::{Attention, Sees};
use crate::goat::{GOAT, Goat};
use crate::ground::{Ground, top};
use crate::hands::{Does, Hands};
use crate::map::Map;
use crate::people::{DAD, MUM, People, put, stand};
use crate::rules::{Rules, Who};
use crate::things::{MOVES, Things};
use crate::time::{Part, Timing};
use crate::words;

/// The model in the content that this draws, and the camera its lens is from.
const MODEL: &str = "landing";
const LENS: &str = "wide";

/// One tick, in seconds.
#[expect(clippy::cast_precision_loss, reason = "it is 60")]
pub(crate) const TICK: f32 = 1.0 / TICKS_PER_SECOND as f32;

/// The boy is not drawn when the camera is nearer than this, in metres: it would be in his head.
const TOO_CLOSE: f32 = 0.6;

/// How far apart two people can be and still be in one picture as they talk, in metres.
const FAR_TO_TALK: f32 = 4.5;

/// Lifts what is in shade. Off for now: it was fitted to pictures whose shade is dark, and the engine lets the whole sky in
/// under a roof. Shade there is too bright already, and with this it goes flat. `LocalExposure::natural()` once it doesn't.
const LIFT: Option<LocalExposure> = None;

/// How far behind him the finest shadows end while something changes hands, in metres: past whoever takes it.
const BEYOND: f32 = 1.2;

/// How much quicker or slower the mouse turns the camera with each press.
const QUICKER: f32 = 1.2;

/// How far a thing can be from its node and still be where the model has it, in metres.
const AT_HOME: f32 = 0.7;

pub(crate) struct Game {
    pub(crate) rules: Rules,
    map: Map,
    ground: Ground,
    pub(crate) people: People,
    things: Things,
    home: Option<crate::home::Home>,
    lods: Vec<crate::lod::LevelSet>,
    pub(crate) goat: Option<Goat>,
    pub(crate) quest: Option<crate::quest::Objects>,
    attention: Attention,
    pub(crate) camera: Camera,
    eye: Entity,
    /// From the top of the picture to the bottom, in radians, before the camera widens it.
    lens: f32,
    /// Where the boy has his feet, in the model.
    feet: Vec3,
    /// Where the nodes of things are, by the thing.
    nodes: BTreeMap<String, Vec3>,
    /// How far everyone's feet have slid where they stand.
    pub(crate) slides: Vec<(&'static str, [f32; 2])>,
    pub(crate) hands: Hands,
    pads: Option<Gilrs>,
    pub(crate) has_panel: bool,
    pub(crate) not_drawn: Vec<String>,
    pub(crate) timing: Rc<RefCell<Timing>>,
    pub(crate) cover: Cover,
    /// Where a film has the camera instead: how far to his right, up from his feet, and ahead of him, in metres.
    pub(crate) beside: Option<Vec3>,
    /// Whether the shadows are set for something close.
    is_close: bool,
}

/// How the picture is finished, where that can be chosen.
pub(crate) struct Finish {
    pub(crate) edges: AntiAliasing,
    /// How far one sees through the haze, in metres, if that is not for the scene to say.
    pub(crate) visibility: Option<f32>,
    /// Whether it is darker where things are close together. The engine needs `AntiAliasing::OverTime` for it.
    pub(crate) has_contact_shadows: bool,
}

/// What hides the picture while parts of it are still missing.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) enum Cover {
    #[default]
    Off,
    /// Everybody still has to be put where they belong.
    Placing,
    /// They are there, and wait with the rules until all of it can be drawn.
    Waiting,
}

impl Game {
    fn new(
        app: &mut GameApp,
        rules: Rules,
        (map, ground): (Map, Ground),
        (people, things): (People, Things),
        lens: Camera3d,
    ) -> Self {
        let hero = &rules.scenario.state.cast[HERO];
        let feet = stand(&map, &ground, hero.at, f32::NAN, TICK);
        let camera = Camera::new(Subject {
            at: feet,
            facing: map.direction(hero.facing),
            leads: true,
            partner: None,
            near: None,
            work: None,
            low: None,
            high: None,
        });
        let eye = app.world_mut().spawn((Transform3d::from_translation(camera.eye), lens));
        Self {
            rules,
            map,
            ground,
            people,
            things,
            home: None,
            lods: Vec::new(),
            goat: None,
            quest: None,
            attention: Attention::default(),
            camera,
            eye,
            lens: lens.fov_y,
            feet,
            nodes: BTreeMap::new(),
            slides: Vec::new(),
            hands: Hands::default(),
            pads: None,
            has_panel: false,
            not_drawn: Vec::new(),
            timing: Rc::default(),
            cover: Cover::Off,
            beside: None,
            is_close: false,
        }
    }

    /// One tick of the rules, and of everything that follows them.
    fn tick(&mut self, world: &mut World) {
        match self.cover {
            Cover::Off => {}
            Cover::Placing => self.cover = Cover::Waiting,
            Cover::Waiting => return,
        }

        if let Some(pointer) = world.get_mut::<Pointer>() {
            self.hands.follow_pointer(pointer);
        }

        let turn = self.hands.take_turn(TICK);
        self.camera.turn(turn, TICK);

        // What is not about him.
        while let Some(does) = self.hands.take(|does| does.is_for_the_game().then_some(does)) {
            match does {
                Does::Panel => self.has_panel = !self.has_panel,
                Does::Free => self.camera.is_free = !self.camera.is_free,
                Does::TurnSlower => self.hands.turns = (self.hands.turns / QUICKER).max(0.2),
                Does::TurnQuicker => self.hands.turns = (self.hands.turns * QUICKER).min(5.0),
                _ => world.insert(CloseWindow),
            }
        }

        let timing = Rc::clone(&self.timing);
        let timed = |part| timing.borrow_mut().begin(part);
        timed(Part::Rules);
        let events = self.rules.step(&mut self.hands, &self.camera, &self.map, &self.ground);
        timed(Part::People);
        self.people.follow(world, (&self.rules, &self.things), &self.map, &self.ground, TICK);
        self.things.follow(world, (&self.rules, &self.people), (&self.map, &self.ground), TICK);
        if let Some(quest) = &mut self.quest {
            quest.follow(world, &self.people, &self.rules, &self.map, &self.ground, self.goat.as_ref());
        }

        self.attention.follow(&self.rules.view, TICK);

        for who in [HERO, DAD, MUM] {
            self.people.look(world, who, self.gaze(who), &mut self.attention);
        }

        self.slides = self.people.slides(world);

        let hero = &self.rules.scenario.state.cast[HERO];
        let before = self.feet;
        // Where he is drawn. He can be a step behind the rules.
        let drawn = self.people.boy.as_ref().map(|boy| boy.at);
        self.feet = drawn.unwrap_or_else(|| stand(&self.map, &self.ground, hero.at, before.y, TICK));
        timed(Part::Camera);

        if let Some((beside, boy)) = self.beside.zip(self.people.boy.as_ref()) {
            // The models look along z, so their right hand is at the other end of x.
            let way = turned(boy.yaw) * (beside * Vec3::new(-1.0, 1.0, 1.0));
            self.camera.look_from(boy.at + way, boy.at + Vec3::Y * HIPS);
        } else if self.camera.is_free {
            let hands = &self.hands;
            let axis = |does| f32::from(u8::from(hands.holds(does)));
            let up = axis(Does::Rise) - axis(Does::Sink);
            self.camera.fly(hands.way(), up, hands.holds(Does::Run), TICK);
        } else {
            let body = self.people.boy.as_ref().and_then(Boy::faces);
            let facing = body.unwrap_or_else(|| self.map.direction(hero.facing));
            let facing = facing.with_y(0.0).normalize_or(self.camera.ahead());
            // It goes round behind him as he walks. If he comes toward it, that is where the player wants to see him.
            let away = turn_between(yaw_of(self.camera.ahead()), yaw_of(facing)).abs();
            let low = self.people.boy.as_ref().and_then(Boy::bends_for).and_then(|what| self.things.lies(what));
            let leads = match self.rules.who {
                Who::Player(_) | Who::Recording(_) => true,
                Who::Hands => low.is_some() || self.partner().is_some() || hero.going.is_some() && away < 2.2,
            };
            let (partner, near) = (self.partner(), self.near());
            let others: Vec<_> = self.people.others().collect();
            let work = self.people.hands(world).filter(|at| {
                let to = (*at - self.feet).with_y(0.0);
                to.length() < 3.5 && to.normalize_or_zero().dot(facing) > 0.5 && low.is_none()
            });
            let high = self.goat.as_ref().and_then(|g| g.head).filter(|head| {
                head.y > self.feet.y + 2.0 && matches!(&hero.look, Some(rpg_core::Heading::Toward(id)) if id == GOAT)
            });
            let subject = Subject {
                at: self.feet,
                facing,
                leads: leads || work.is_some() || high.is_some(),
                partner,
                near,
                work,
                low,
                high,
            };
            self.camera.follow(subject, &self.ground, &others, TICK);
        }

        let fov = self.fov();
        if let Some(goat) = &mut self.goat {
            goat.follow(world, &self.rules, &events, &self.map, &self.ground, (&self.camera, fov));
        }
        let is_seen = self.beside.is_some() || self.camera.is_free || self.camera.distance() > TOO_CLOSE;
        self.people.show_boy(world, is_seen);

        let mut place = Transform3d::from_translation(self.camera.eye);
        place.rotation = self.camera.rotation();
        put(world, self.eye, place);

        if let Some(lens) = world.get_component::<Camera3d>(self.eye) {
            let lens = Camera3d { fov_y: self.fov(), ..*lens };
            put(world, self.eye, lens);
            self.sharpen(world, lens.near);
        }

        self.update_lods(world);

        timed(Part::Rest);
    }

    fn update_lods(&mut self, world: &mut World) {
        let (eye, fov) = (self.camera.eye, self.fov());
        for set in &mut self.lods {
            set.update(world, eye, fov);
        }
    }

    /// Has finer shadows near the camera while something changes hands. Only once, or their edges would crawl.
    fn sharpen(&mut self, world: &mut World, near: f32) {
        let is_close = self.people.boy.as_ref().is_some_and(|boy| boy.gives().is_some());

        if is_close == std::mem::replace(&mut self.is_close, is_close) {
            return;
        }

        if let Some(settings) = world.get_mut::<Render3dSettings>() {
            let usual = ShadowConfig { enabled: settings.shadows.enabled, ..SHADOWS };
            let past_them = self.camera.distance() + BEYOND;
            settings.shadows = if is_close { usual.with_first_map_to(past_them, near) } else { usual };
        }
    }

    /// Once a frame.
    fn shift(&mut self, world: &mut World) {
        let seconds = world.get::<Time>().map_or(TICK, |time| time.delta);
        if let Some(home) = &self.home {
            home.shift(world, &self.rules, &self.people);
        }
        self.things.shift(world, &self.rules, &self.map, seconds);
    }

    /// From the top of the picture to the bottom, in radians.
    fn fov(&self) -> f32 {
        ((self.lens / 2.0).tan() * self.camera.wide).atan() * 2.0
    }

    /// What somebody looks at, as the engine wants it.
    fn gaze(&self, who: &str) -> Option<Gaze> {
        let is_working = self.people.is_seated;

        let attention = self.attention.of(who, &self.rules.view, self.rules.picked, is_working);
        if who == MUM && attention.is_none() {
            let feet = self.people.feet_of(MUM)?;
            if let Some(brush) = crate::home::stroke(&self.rules, &self.map, feet) {
                return Some(Gaze::at(brush));
            }
            let order = self.rules.scenario.state.cast.get(MUM)?.order.as_ref()?;
            return self.place_of(order.look.as_deref()?).map(Gaze::at);
        }
        match attention? {
            // About where the eyes of somebody who is not drawn would be.
            Sees::Person(id) => self.people.drawn(&id).map(Gaze::at).or_else(|| self.place_of(&id).map(Gaze::at)),
            Sees::Thing(id) => self.place_of(&id).map(Gaze::at),
            Sees::Work => self.people.work(),
        }
    }

    /// The top of the listener's head, while they are talking and not far apart.
    fn partner(&self) -> Option<Vec3> {
        let who = self.rules.view.scene.as_ref()?.who.as_deref()?;
        matches!(who, HERO | DAD | MUM).then(|| self.near())?
    }

    /// The nearest parent in speaking distance.
    fn near(&self) -> Option<Vec3> {
        [DAD, MUM]
            .into_iter()
            .filter_map(|id| self.people.head_of(id))
            .filter(|head| head.distance(self.feet) < FAR_TO_TALK)
            .min_by(|a, b| a.distance(self.feet).total_cmp(&b.distance(self.feet)))
    }

    /// Where the faces are in the picture, his and Dad's: the left, the top, the right and the bottom of each, from 0 to 1.
    pub(crate) fn faces_on_screen(&self, aspect: f32) -> impl Iterator<Item = [f32; 4]> {
        const HALF: f32 = 0.16;
        const LONG: f32 = 0.34;
        let right = self.camera.rotation() * Vec3::X * HALF;
        let boy = Some(self.feet + Vec3::Y * 1.3);
        [boy, self.people.head_of(DAD), self.people.head_of(MUM)].into_iter().flatten().filter_map(move |head| {
            let (left, top) = self.on_screen(head - right, aspect)?;
            let (right, bottom) = self.on_screen(head + right - Vec3::Y * LONG, aspect)?;
            Some([left, top, right, bottom])
        })
    }

    /// The boy in the picture: his left, his right, and his head, from 0 to 1.
    pub(crate) fn boy_on_screen(&self, aspect: f32) -> Option<[f32; 3]> {
        const HALF: f32 = 0.3;
        let right = self.camera.rotation() * Vec3::X * HALF;
        let middle = self.feet + Vec3::Y * 0.7;
        let (left, _) = self.on_screen(middle - right, aspect)?;
        let (right, _) = self.on_screen(middle + right, aspect)?;
        let (_, top) = self.on_screen(self.feet + Vec3::Y * 1.3, aspect)?;
        Some([left, right, top])
    }

    pub(crate) fn is_drawn(&self, id: &str) -> bool {
        self.people.drawn(id).is_some() || id == GOAT && self.goat.as_ref().is_some_and(|goat| goat.head.is_some())
    }

    /// Where something is in the model, at about the height a hand would reach for it.
    pub(crate) fn place_of(&self, id: &str) -> Option<Vec3> {
        let state = &self.rules.scenario.state;
        let at = state.locate(&self.rules.content, id)?;

        if id == GOAT {
            return self.goat.as_ref()?.head;
        }
        if let Some(person) = state.cast.get(id) {
            return Some(stand(&self.map, &self.ground, person.at, f32::NAN, TICK) + Vec3::Y * 1.1);
        }

        let at = self.map.point(at);
        let node = self.nodes.get(id).filter(|node| node.with_y(0.0).distance(at.with_y(0.0)) < AT_HOME);
        let on_ground = || at.with_y(self.ground.height(at).unwrap_or(self.feet.y) + at.y + 0.2);
        Some(node.copied().unwrap_or_else(on_ground))
    }

    /// Where a point is in the picture, across and down from 0 to 1. `None` behind the camera.
    pub(crate) fn on_screen(&self, point: Vec3, aspect: f32) -> Option<(f32, f32)> {
        let seen = self.camera.rotation().inverse() * (point - self.camera.eye);
        let half = -seen.z * (self.fov() / 2.0).tan();
        (half > 0.05).then(|| (0.5 + seen.x / (half * aspect) / 2.0, 0.5 - seen.y / half / 2.0))
    }
}

/// Runs `work` on the game, which the engine's world holds.
fn with(world: &mut World, work: impl FnOnce(&mut Game, &mut World)) {
    if let Some(mut game) = world.remove_resource::<Game>() {
        work(&mut game, world);
        world.insert(game);
    }
}

/// The game, ready to run.
pub(crate) fn app(
    rules: Rules,
    place: &Place,
    art: &Path,
    has_panel: bool,
    Finish { edges, visibility, has_contact_shadows }: Finish,
) -> Result<GameApp, String> {
    let map = Map::new(rules.content.place(&rules.scenario.state), MODEL)?;
    let mut ground = Ground::new(place.model())?;
    let mut app = GameApp::new();
    app.add_plugin(CharacterPlugin);
    let scenery = place.fill(app.world_mut())?;
    let home = crate::home::Home::new(app.world_mut(), art, &map, &mut ground)?;
    ground.lay(app.world_mut());

    let water_level = place.water_level();
    if let Some(water) = place.water(|at| ground.height(Vec3::new(at.x, 0.0, at.y)))? {
        app.world_mut().insert(water);
    }

    if let Some(settings) = app.world_mut().get_mut::<Render3dSettings>() {
        settings.post_process.anti_aliasing = edges;
        settings.post_process.local_exposure = LIFT;
        // From the first frame, so that they are ready before the cover comes off.
        settings.post_process.contact_shadows = has_contact_shadows.then(ContactShadows::natural);

        if let Some(sky) = &mut settings.sky {
            sky.visibility = visibility.unwrap_or(sky.visibility);
        }
    }

    let things = Things::new(app.world_mut(), art, (&rules.content, &rules.scenario.state), scenery)?;
    let people = People::new(&mut app, art, place, (&rules, &things), &map, &ground)?;
    let detail = rules.content.place(&rules.scenario.state).detail.clone();
    let landing_pinned = Things::pinned_nodes(&rules.content, &rules.scenario.state);
    let mut lods = Vec::new();
    if let Some(set) = crate::lod::LevelSet::new(
        app.world_mut(),
        scenery,
        place.model(),
        &place.model_path(),
        Transform3d::IDENTITY,
        &detail,
        &landing_pinned,
    )? {
        lods.push(set);
    }
    if let Some(home_asset) = home.asset(app.world())
        && let Some(set) = crate::lod::LevelSet::new(
            app.world_mut(),
            home.entity(),
            &home_asset,
            &crate::home::Home::model_path(art),
            home.place(),
            &detail,
            &home.pinned(),
        )?
    {
        lods.push(set);
    }
    let (_, lens) = place.camera(LENS)?;
    let mut game = Game::new(&mut app, rules, (map, ground), (people, things), lens);
    if game.rules.scenario.state.cast.contains_key(GOAT) {
        game.goat = Some(Goat::new(app.world_mut(), art, home.elevation())?);
    }
    game.home = Some(home);
    game.lods = lods;
    game.update_lods(app.world_mut());
    game.quest = Some(crate::quest::Objects::new(app.world_mut(), art, &game.map, &game.ground, water_level)?);
    game.has_panel = has_panel;
    game.not_drawn = place.not_drawn();
    game.not_drawn.push(format!(
        "He can move stones, mangoes, the paint bowl and parts of {}. Only the slip beside Mum keeps prints.",
        MOVES.join(", ")
    ));
    game.not_drawn.push(
        if game.lods.is_empty() {
            "The place and the people have one level of detail each, at every distance."
        } else {
            "The people have one level of detail each, at every distance."
        }
        .to_owned(),
    );

    if let Some(metres) = visibility {
        game.not_drawn.push(format!("The haze is not the scene's own: one sees {metres} m through it."));
    }

    let things = &game.rules.content.place(&game.rules.scenario.state).things;
    let nodes = things.iter().filter_map(|(id, thing)| Some((id, thing.node.as_ref()?)));
    // Some of them are in Dad's model, and not in the place's.
    let nodes = nodes.filter_map(|(id, node)| {
        let at = place.node(node).ok()?.w_axis.truncate();
        // On top of it, where a hand would go. A node is often on the ground under its thing.
        Some((id.clone(), at.with_y(top(place.model(), node, at).unwrap_or(at.y))))
    });
    let nodes = nodes.collect();
    game.nodes = nodes;
    run(&mut app, game);
    Ok(app)
}

fn run(app: &mut GameApp, game: Game) {
    // The window adds this itself. A film has to ask.
    app.insert_resource(Interpolation::default());
    app.insert_resource(game);
    app.add_fn(Stage::FixedUpdate, "tick", |world| with(world, Game::tick));
    app.add_fn(Stage::FixedPostUpdate, "in hand", |world| {
        with(world, |game, world| {
            if let Some(quest) = &game.quest {
                quest.settle(world, &game.people, game.goat.as_ref());
            }
        });
    });
    app.add_fn(Stage::Update, "shift", |world| with(world, Game::shift));
}

/// Opens a window, and gives what the frames took once it is closed.
pub(crate) fn open(mut app: GameApp, size: Size, seconds: Option<f32>, turns: f32) -> Result<(), String> {
    let timing = Rc::new(RefCell::new(Timing::default()));

    if let Some(game) = app.world_mut().get_mut::<Game>() {
        game.timing = Rc::clone(&timing);
        game.hands.turns = turns;
        game.cover = Cover::Placing;
        // Without one there is still the keyboard.
        game.pads = Gilrs::new().map_err(|error| eprintln!("no controllers: {error}")).ok();
    }

    app.add_fn(Stage::PreUpdate, "controllers", |world| {
        with(world, |game, _| {
            if let Some(pads) = &mut game.pads {
                game.hands.poll(pads);
            }
        });
    });
    app.add_fn(Stage::Update, "time", move |world| {
        let elapsed = world.get::<Time>().map_or(0.0, |time| time.elapsed);
        let stats = world.get::<RenderStats>().copied().unwrap_or_default();
        with(world, |game, _| {
            game.timing.borrow_mut().add(&stats, game.cover != Cover::Off);

            if game.cover == Cover::Waiting && stats.frames > 0 && stats.waiting == 0 {
                game.cover = Cover::Off;
            }
        });

        if seconds.is_some_and(|seconds| elapsed > f64::from(seconds)) {
            world.insert(CloseWindow);
        }
    });
    GameWindow::new(app)
        .title("ENGINE, the game: the Landing")
        .size(size.width.into(), size.height.into())
        .hud(|world| {
            let surface = world.get::<RenderStats>().map_or((16, 9), |stats| stats.surface);
            #[expect(clippy::cast_precision_loss, reason = "windows are small")]
            let aspect = surface.0.max(1) as f32 / surface.1.max(1) as f32;
            words::screen(world.get::<Game>().map(|game| words::words(game, aspect)).unwrap_or_default())
        })
        .on_event(|world, event| {
            let is_captured = world.get::<Pointer>().is_some_and(Pointer::is_captured);
            with(world, |game, _| game.hands.follow(event, is_captured));
        })
        .run()
        .map_err(|error| error.to_string())?;

    for line in timing.borrow().report() {
        println!("{line}");
    }

    Ok(())
}

#[cfg(test)]
pub(crate) mod tests {
    use leptoskit_game::glam::Vec2;
    use leptoskit_game::leptoskit_3d::Asset;
    use leptoskit_game::winit::keyboard::KeyCode;
    use rpg_core::autoplay::{Player, Style};
    use rpg_core::{Event, Pace};

    use super::*;
    use crate::files::tests::library;

    /// Level ground, and maybe a wall across it, two metres high.
    pub(crate) fn yard(wall: Option<Vec3>) -> Ground {
        yard_with(wall.map(|at| (at, Vec3::new(9.0, 2.0, 0.1))))
    }

    /// Level ground, and maybe a box on it: where its middle is, and its size.
    pub(crate) fn yard_with(wall: Option<(Vec3, Vec3)>) -> Ground {
        let corner = |index: usize, bit: usize| if index >> bit & 1 == 1 { 0.5_f32 } else { -0.5 };
        let corners = (0..8).flat_map(|index| [0, 1, 2].map(|bit| corner(index, bit)));
        let sides: [[u16; 4]; 6] = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]];
        let triangles = sides.iter().flat_map(|[a, b, c, d]| [a, b, c, a, c, d]);
        let mut bytes: Vec<u8> = corners.flat_map(f32::to_le_bytes).collect();
        bytes.extend(triangles.flat_map(|index| index.to_le_bytes()));
        let wall = wall.map_or_else(String::new, |(at, size)| {
            format!(
                r#", {{"name": "shelter", "mesh": 0, "translation": [{}, {}, {}], "scale": [{}, {}, {}]}}"#,
                at.x, at.y, at.z, size.x, size.y, size.z
            )
        });
        let file = format!(
            r#"{{
                "asset": {{"version": "2.0"}}, "scene": 0, "scenes": [{{"nodes": [0{}]}}],
                "nodes": [{{"name": "landing_ground_0", "mesh": 0, "translation": [0, -0.0005, 0], "scale": [900, 0.001, 900]}}{wall}],
                "meshes": [{{"primitives": [{{"attributes": {{"POSITION": 0}}, "indices": 1}}]}}],
                "accessors": [
                    {{"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3", "min": [-0.5, -0.5, -0.5], "max": [0.5, 0.5, 0.5]}},
                    {{"bufferView": 1, "componentType": 5123, "count": 36, "type": "SCALAR"}}
                ],
                "bufferViews": [
                    {{"buffer": 0, "byteOffset": 0, "byteLength": 96}},
                    {{"buffer": 0, "byteOffset": 96, "byteLength": 72}}
                ],
                "buffers": [{{"uri": "box.bin", "byteLength": 168}}]
            }}"#,
            if wall.is_empty() { "" } else { ", 1" },
        );
        let model = Asset::from_slice_with(file.as_bytes(), |_| Ok::<_, String>(bytes.clone()));
        Ground::new(&model.expect("it is a model")).expect("it has ground")
    }

    /// A game on level ground, with nobody to look at.
    fn game(scenario: &str, who: Who) -> GameApp {
        let library = library();
        let scenario = library.scenario(scenario).expect("it is there");
        let rules = Rules::new(library.content, scenario, who);
        let map = Map::new(rules.content.place(&rules.scenario.state), MODEL).expect("the landing has a model");
        let mut app = GameApp::new();
        let game =
            Game::new(&mut app, rules, (map, yard(None)), (People::none(), Things::default()), Camera3d::default());
        run(&mut app, game);
        app
    }

    fn curious() -> Player {
        Player { picks: std::collections::BTreeSet::new(), style: Style::Curious }
    }

    fn at(app: &mut GameApp) -> &mut Game {
        app.world_mut().get_mut::<Game>().expect("it is there")
    }

    fn steps(app: &mut GameApp, count: u32) {
        (0..count).for_each(|_| app.step_fixed());
    }

    #[test]
    #[ignore = "needs the sealed Landing and Home"]
    fn the_garden_fence_and_the_door_leave_the_right_ways_open() {
        use leptoskit_game::winit::keyboard::KeyCode;
        use rpg_core::Vec3 as Point;

        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let rules = Rules::new(lib.content, scenario, Who::Hands);
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut app = app(rules, &place, &art, false, finish).expect("game");
        let game = at(&mut app);
        let mut walk = |from: Point, direction: Point, ticks| {
            let hero = game.rules.scenario.state.cast.get_mut(HERO).expect("boy");
            hero.at = from;
            hero.going = None;
            game.camera.look_from(Vec3::ZERO, game.map.direction(direction));
            game.hands.press(KeyCode::KeyW, true);
            for _ in 0..ticks {
                game.rules.step(&mut game.hands, &game.camera, &game.map, &game.ground);
            }
            game.hands.press(KeyCode::KeyW, false);
            game.rules.step(&mut game.hands, &game.camera, &game.map, &game.ground);
            game.rules.scenario.state.hero().at
        };
        for (x, y, slope, side) in
            [(61.215, 115.305, 0.50, 1.0), (59.07, 119.625, 0.41, 1.0), (61.78, 122.4, 0.32, -1.0)]
        {
            let middle = Point::new(x, y, 0.0);
            let across = Point::new(side, side * slope, 0.0);
            let stop = walk(middle.along(across, -1.0), across, 150);
            assert!((0.2..0.5).contains(&((x - stop.x) * side)), "{stop:?}");
        }
        // Approach the end of the path head on and from both sides.
        for dx in [-0.85, -0.47, 0.0] {
            let start = Point::new(62.3 - dx, 116.1, 0.0);
            let stop = walk(start, Point::new(dx, 1.0, 0.0), 120);
            let edge = 117.58 + (stop.x - 61.3) * 1.27 / 2.7;
            assert!(stop.y > 117.0 && stop.y < edge - 0.29, "{stop:?}");
        }
        let back = walk(Point::new(80.0, 126.0, 0.0), Point::new(1.0, 1.0, 0.0), 900);
        assert!((81.0..88.0).contains(&back.x), "{back:?}");
        let inside = walk(Point::new(66.0, 112.49, 0.0), Point::new(1.0, 0.0, 0.0), 295);
        assert!(inside.x > 71.0, "{inside:?}");
        assert!(game.ground.floor(game.map.point(back)).is_some());
        for id in [
            "room_water_pot",
            "room_small_pot",
            "room_basket",
            "sleeping_mat",
            "room_stool",
            "room_pegs",
            "room_wrapper",
        ] {
            let state = &game.rules.scenario.state;
            let target = state.locate(&game.rules.content, id).expect("room thing");
            let to = inside.look_to(target).expect("direction");
            game.camera.turn(leptoskit_game::glam::Vec2::X, TICK);
            game.camera.look_from(Vec3::ZERO, game.map.direction(to));
            game.rules.step(&mut game.hands, &game.camera, &game.map, &game.ground);
            assert_eq!(game.rules.scenario.state.looking_at(&game.rules.content, HERO), Some(id));
        }
    }

    #[test]
    #[ignore = "needs the game art"]
    fn he_carries_the_bowl_while_mum_walks_and_returns_it_to_the_step() {
        use leptoskit_game::{Character, Parts3d};
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("place");
        let library = library();
        let scenario = library.scenario("quest2-wall").expect("scenario");
        let rules = Rules::new(library.content, scenario, Who::Player(curious()));
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut app = app(rules, &place, &art, false, finish).expect("game");
        let mum = at(&mut app).people.drawn(MUM).expect("Mum");
        let mut carried = 0;
        for _ in 0..3600 {
            app.update(TICK);
            let mut bowl = None;
            app.world().for_each_read::<(Entity, &Parts3d)>(|(_, parts)| {
                if let Some(part) = parts.0.get("white_bowl") {
                    bowl = Some(part.translation);
                }
            });
            let offset = bowl.unwrap_or_default();
            if crate::home::holds_bowl(&at(&mut app).rules.scenario.state) {
                assert!(offset.y > 0.3, "the bowl is still on the ground");
                if app.world().get_component::<Character>(mum).expect("Mum").motion() == Some("walk") {
                    carried += 1;
                }
            } else if carried > 0 {
                assert_eq!(offset, Vec3::ZERO);
                assert!(carried > 60);
                return;
            }
        }
        panic!("the bowl never came back after {carried} ticks of walking");
    }

    #[test]
    #[ignore = "needs the sealed village and doe"]
    fn she_waits_if_the_camera_can_see_either_end_of_the_climb() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-roof").expect("roof");
        let spots = &lib.content.place(&scenario.state).spots;
        let back = spots["behind_home"].at;
        let roof = spots["roof_back"].at;
        let track = spots["by_the_root"].at;
        let rules = Rules::new(lib.content, scenario, Who::Hands);
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut app = app(rules, &place, &art, false, finish).expect("game");
        let game = at(&mut app);
        let mut goat = game.goat.take().expect("a doe");
        let mut held = 0;
        let mut clear = 0;
        with(app.world_mut(), |game, world| {
            let points = [
                track,
                rpg_core::Vec3::new(63.0, 114.0, 0.0),
                rpg_core::Vec3::new(65.0, 125.0, 0.0),
                rpg_core::Vec3::new(76.0, 126.0, 0.0),
                rpg_core::Vec3::new(84.0, 124.5, 0.0),
            ];
            for point in points {
                let feet = stand(&game.map, &game.ground, point, f32::NAN, TICK);
                let towards = (game.map.point(back) - feet).with_y(0.0).normalize();
                for eighth in 0..8_u8 {
                    let facing =
                        leptoskit_game::glam::Quat::from_rotation_y(f32::from(eighth) * std::f32::consts::FRAC_PI_4)
                            * towards;
                    let subject = Subject {
                        at: feet,
                        facing,
                        leads: false,
                        partner: None,
                        near: None,
                        work: None,
                        low: None,
                        high: None,
                    };
                    game.camera = Camera::new(subject);
                    for _ in 0..90 {
                        game.camera.follow(subject, &game.ground, &[], TICK);
                    }
                    let mut put_at = |at| {
                        game.rules.scenario.state.cast.get_mut(GOAT).expect("goat").at = at;
                        goat.follow(world, &game.rules, &[], &game.map, &game.ground, (&game.camera, game.fov()));
                        goat.head.expect("the doe stays drawn")
                    };
                    let before = put_at(back);
                    let mid = put_at(rpg_core::Vec3::new(80.0, 122.75, 2.9));
                    assert_eq!(before, mid);
                    let after = put_at(roof);
                    let visible = |p| {
                        game.on_screen(p, 16.0 / 9.0)
                            .is_some_and(|(x, y)| (0.0..=1.0).contains(&x) && (0.0..=1.0).contains(&y))
                    };
                    if visible(before) || visible(game.map.point(roof) + Vec3::Y * 1.8) {
                        assert_eq!(before, after);
                        held += 1;
                    } else if after.y > 6.0 {
                        clear += 1;
                    }
                    // Walking away along the track must release any pending move
                    // before we set up the next approach.
                    let along = (game.map.point(track) - game.map.point(back)).with_y(0.0).normalize();
                    game.camera = Camera::new(Subject { at: game.map.point(track), facing: along, ..subject });
                    goat.follow(world, &game.rules, &[], &game.map, &game.ground, (&game.camera, game.fov()));
                    assert!(goat.head.expect("on the ridge").y > 6.0);
                }
            }
        });
        assert!(held > 0 && clear > 0, "{held} held, {clear} clear");

        // Hold the lens on her the entire time. The rules can still finish
        // the roof scene, and turning away then lets her join the ridge.
        let game = at(&mut app);
        game.camera.is_free = true;
        let eye = game.map.point(rpg_core::Vec3::new(76.0, 126.0, 2.6));
        let target = game.map.point(back) + Vec3::Y * 1.8;
        game.camera.look_from(eye, target);
        game.rules.who = Who::Player(curious());
        with(app.world_mut(), |game, world| {
            for spot in [back, rpg_core::Vec3::new(80.0, 122.75, 2.9), roof] {
                game.rules.scenario.state.cast.get_mut(GOAT).expect("goat").at = spot;
                goat.follow(world, &game.rules, &[], &game.map, &game.ground, (&game.camera, game.fov()));
            }
            game.goat = Some(goat);
        });
        let waiting = at(&mut app).goat.as_ref().expect("doe").head.expect("at the back");
        assert!(waiting.y < 3.0);
        for _ in 0..4800 {
            app.update(TICK);
            let game = at(&mut app);
            assert_eq!(game.goat.as_ref().expect("doe").head, Some(waiting));
            if game.rules.is_over() {
                break;
            }
        }
        assert!(at(&mut app).rules.is_over());
        at(&mut app).camera.look_from(eye, eye + (eye - target));
        app.update(TICK);
        assert!(at(&mut app).goat.as_ref().expect("doe").head.expect("on the ridge").y > 6.0);
    }

    #[test]
    #[ignore = "needs the sealed village and doe"]
    fn the_doe_crosses_the_ridge_bleats_then_braces_when_dad_pulls() {
        use leptoskit_game::Animation3d;
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-roof").expect("roof");
        let edge = lib.content.place(&scenario.state).spots["roof_edge"].at;
        let rules = Rules::new(lib.content, scenario, Who::Player(curious()));
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut app = app(rules, &place, &art, false, finish).expect("game");
        let mut clips = Vec::new();
        for _ in 0..4800 {
            app.update(TICK);
            let world = app.world();
            let game = world.get::<Game>().expect("game");
            world.for_each_read::<(&Animation3d, &Transform3d)>(|(motion, pose)| {
                let clip = &motion.0.clip;
                if clips.last() != Some(clip) {
                    clips.push(clip.clone());
                }
                if matches!(clip.as_str(), "bleat" | "roof_brace") {
                    let expected =
                        game.map.point(edge) + game.map.direction(rpg_core::Vec3::new(-0.017, 0.0, 1.3 - 0.064));
                    assert!(pose.translation.distance(expected) < 0.02, "{pose:?} at {clip}");
                    let south = game.map.direction(rpg_core::Vec3::new(0.0, -1.0, 0.0));
                    assert!((pose.rotation * Vec3::X).dot(south) > 0.99);
                }
            });
            if game.rules.is_over() {
                break;
            }
        }
        let mut seen = clips.iter();
        for clip in ["roof_trot", "bleat", "ridge", "roof_brace"] {
            assert!(seen.any(|name| name == clip), "missing {clip} in {clips:?}");
        }
    }

    #[test]
    fn a_whole_scenario_ends_as_it_does_without_a_picture() {
        let mut app = game("quest2-parcel", Who::Player(curious()));

        // Frames that are not the length of a tick, as in a window.
        for _ in 0..40_000 {
            app.update(1.0 / 47.0);

            // The words are read every frame, and must not change anything either.
            let game = at(&mut app);
            assert!(!words::words(game, 1.78).is_empty());

            if game.rules.is_over() {
                break;
            }
        }

        let library = library();
        let mut alone = library.scenario("quest2-parcel").expect("it is there");

        while !Player::is_finished(&alone.state) {
            let action = curious().decide(&alone.state, &library.content);
            alone.step(&library.content, action.as_ref());
        }

        let drawn = &at(&mut app).rules.scenario.state;
        assert_eq!((drawn.tick, drawn.hash()), (alone.state.tick, alone.state.hash()));
    }

    #[test]
    fn he_walks_where_the_camera_looks_and_stops() {
        let mut app = game("quest2-parcel", Who::Hands);
        let game = at(&mut app);
        let (start, ahead) = (game.feet, game.camera.level(Vec2::Y));
        game.hands.press(KeyCode::KeyW, true);
        steps(&mut app, 60);
        let game = at(&mut app);
        let gone = game.feet - start;
        assert!(gone.normalize().dot(ahead) > 0.99, "he went {gone}, and the camera looks {ahead}");
        assert!((gone.length() - 1.4).abs() < 0.1, "{} m in a second", gone.length());
        assert_eq!(game.rules.scenario.history.actions.len(), 1, "he is told once");

        game.hands.press(KeyCode::ShiftLeft, true);
        steps(&mut app, 2);
        let going = at(&mut app).rules.scenario.state.cast[HERO].going.clone();
        assert_eq!(going.expect("he is going").pace, Pace::Run);

        at(&mut app).hands.press(KeyCode::KeyW, false);
        steps(&mut app, 2);
        assert!(at(&mut app).rules.scenario.state.cast[HERO].going.is_none());
    }

    #[test]
    fn a_verb_that_is_held_ends_when_the_key_is_let_go() {
        let mut app = game("quest2-parcel", Who::Player(curious()));
        let held = |game: &Game| game.rules.view.prompts.iter().position(|prompt| prompt.hold_ticks > 0);

        // He knows the way to something that is held. Then the keyboard takes over.
        while held(at(&mut app)).is_none() || at(&mut app).rules.view.held_seconds.is_some() {
            assert!(at(&mut app).rules.view.seconds < 60.0, "nothing is held");
            steps(&mut app, 1);
        }

        let game = at(&mut app);
        game.rules.who = Who::Hands;
        game.rules.picked = held(game).expect("something is held");
        game.hands.press(KeyCode::KeyE, true);
        steps(&mut app, 5);
        assert!(at(&mut app).rules.view.held_seconds.is_some());
        at(&mut app).hands.press(KeyCode::KeyE, false);
        steps(&mut app, 2);
        let game = at(&mut app);
        assert!(game.rules.view.held_seconds.is_none());
        let let_go = |happened: &rpg_core::Happened| matches!(happened.event, Event::LetGo { .. });
        assert!(game.rules.scenario.history.events.iter().any(let_go));
    }

    #[test]
    fn nothing_goes_on_behind_the_cover() {
        let mut app = game("quest2-parcel", Who::Player(curious()));
        at(&mut app).cover = Cover::Placing;
        let before = at(&mut app).rules.scenario.state.tick;
        steps(&mut app, 30);
        let game = at(&mut app);
        assert_eq!((game.cover, game.rules.scenario.state.tick), (Cover::Waiting, before + 1));
        assert!(matches!(words::words(game, 1.5)[..], [words::Words::Cover]));

        game.cover = Cover::Off;
        steps(&mut app, 30);
        assert_eq!(at(&mut app).rules.scenario.state.tick, before + 31);
    }

    #[test]
    fn a_free_camera_leaves_him_where_he_is() {
        let mut app = game("quest2-parcel", Who::Hands);
        steps(&mut app, 1);
        let before = at(&mut app).camera.eye;
        at(&mut app).hands.press(KeyCode::KeyC, true);
        at(&mut app).hands.press(KeyCode::KeyW, true);
        steps(&mut app, 60);
        let game = at(&mut app);
        assert!((game.camera.eye - before).length() > 1.0);
        assert!(game.rules.scenario.state.cast[HERO].going.is_none());
    }

    #[test]
    fn what_he_faces_is_in_the_middle_of_the_picture() {
        let mut app = game("quest2-parcel", Who::Hands);
        let game = at(&mut app);
        let far = game.camera.eye + game.camera.ahead() * 10.0;
        let (across, down) = game.on_screen(far, 1.5).expect("it is ahead");
        assert!((across - 0.5).abs() < 1e-3 && (down - 0.5).abs() < 1e-3);
        assert_eq!(game.on_screen(game.camera.eye - game.camera.ahead(), 1.5), None);
    }
}
