//! One game being played: the rules, and everything that follows them.
//!
//! It all happens in the engine's fixed steps, sixty a second, which is the
//! rules' own rate. The engine draws whatever moved between the last two.

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::rc::Rc;

use gilrs::Gilrs;
use leptoskit_game::glam::Vec3;
use leptoskit_game::leptoskit_3d::{AntiAliasing, ContactShadows, LocalExposure, ShadowConfig};
use leptoskit_game::{
    Camera3d, CameraCut, CharacterPlugin, CloseWindow, Entity, GameApp, GameWindow, Gaze, Interpolation, Pointer,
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
use crate::people::{DAD, MUM, People, UYAI, put, stand};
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

/// How far ahead the camera keeps a speaking or approached parent clear of posts, in metres.
const FAR_TO_SEE: f32 = 11.0;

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
    pub(crate) home: Option<crate::home::Home>,
    lods: Vec<crate::lod::LevelSet>,
    pub(crate) goat: Option<Goat>,
    pub(crate) hens: Option<crate::hens::Hens>,
    pub(crate) crabs: Option<crate::crabs::Crabs>,
    pub(crate) quest: Option<crate::quest::Objects>,
    pub(crate) shore: Option<crate::shore::Shore>,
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
    /// Whether the simulation is frozen (`P`) while the camera remains live.
    pub(crate) paused: bool,
    /// Set by `.` while paused to advance exactly one fixed step on the next frame.
    stepping: bool,
    /// Rolling 1-second snapshots for the last minute, for saving moments on `M`.
    pub(crate) snapshots: crate::moment::Snapshots,
    /// Content metadata kept so pressing `M` can hash content and write under `out/moments/`.
    content_folder: PathBuf,
    content_files: BTreeMap<String, String>,
    /// On-screen banner describing how an opened moment was reached.
    pub(crate) moment_status: Vec<String>,
    /// Short on-screen confirmation message (e.g. after pressing `M`), with remaining display seconds.
    pub(crate) notice: Option<(String, f32)>,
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
            hands: None,
            low: None,
            high: None,
        });
        let snapshots = crate::moment::Snapshots::new(&rules.scenario, None);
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
            hens: None,
            crabs: None,
            quest: None,
            shore: None,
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
            paused: false,
            stepping: false,
            snapshots,
            content_folder: PathBuf::new(),
            content_files: BTreeMap::new(),
            moment_status: Vec::new(),
            notice: None,
        }
    }

    /// Attaches content folder, rule-file map, and optional starting scenario name so `M` can save moments.
    pub(crate) fn set_content_meta(
        &mut self,
        folder: PathBuf,
        files: BTreeMap<String, String>,
        start_scenario: Option<String>,
    ) {
        self.content_folder = folder;
        self.content_files = files;
        self.snapshots.start_scenario = start_scenario;
    }

    /// Freezes or resumes the simulation clock (`Time::time_scale`) while keeping the camera live.
    pub(crate) fn set_paused(&mut self, world: &mut World, paused: bool) {
        self.paused = paused;
        self.stepping = false;
        if let Some(time) = world.get_mut::<Time>() {
            time.time_scale = if paused { 0.0 } else { 1.0 };
            if paused {
                time.accumulator = 0.0;
                time.alpha = 1.0;
            }
        }
        if paused {
            world.insert(Interpolation::default());
        }
    }

    /// Arms a single fixed tick (`.` while paused) to execute on the next frame.
    pub(crate) fn step_one_tick(&mut self, world: &mut World) {
        if !self.paused {
            return;
        }
        self.stepping = true;
        if let Some(time) = world.get_mut::<Time>() {
            time.accumulator = time.fixed_dt;
        }
    }

    /// Captures the current camera pose in map metres (`[east, north, height_above_ground]`).
    pub(crate) fn capture_moment_camera(&self) -> rpg_moment::CameraPose {
        let dist = if self.camera.is_free { 3.0 } else { self.camera.distance().clamp(1.0, 6.0) };
        let target_model = self.camera.eye + self.camera.ahead() * dist;
        rpg_moment::CameraPose {
            eye: self.map.point_to_map(&self.ground, self.camera.eye, self.feet.y),
            target: self.map.point_to_map(&self.ground, target_model, self.feet.y),
            fov_degrees: f64::from(self.fov().to_degrees()),
        }
    }

    /// Cuts the camera to a saved map-metre [`rpg_moment::CameraPose`] and enters free camera mode.
    pub(crate) fn apply_moment_camera(&mut self, world: &mut World, pose: &rpg_moment::CameraPose) {
        let eye = self.map.point_on_ground(&self.ground, pose.eye, self.feet.y);
        let target = self.map.point_on_ground(&self.ground, pose.target, self.feet.y);
        self.camera.is_free = true;
        self.camera.look_from(eye, target);
        #[expect(clippy::cast_possible_truncation, reason = "vertical FOV fits in f32")]
        let fov_rad = (pose.fov_degrees as f32).to_radians();
        self.camera.wide = (fov_rad / 2.0).tan() / (self.lens / 2.0).tan().max(1e-4);

        let mut place = Transform3d::from_translation(self.camera.eye);
        place.rotation = self.camera.rotation();
        put(world, self.eye, place);
        if let Some(lens) = world.get_component::<Camera3d>(self.eye) {
            put(world, self.eye, Camera3d { fov_y: self.fov(), ..*lens });
        }
        let is_seen = self.beside.is_some() || self.camera.is_free || self.camera.distance() > TOO_CLOSE;
        self.people.show_boy(world, is_seen);
        self.update_lods(world);
        let _ = self.camera.take_cut();
        world.insert(CameraCut);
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
        let mut paused_now = false;
        while let Some(does) = self.hands.take(|does| does.is_for_the_game().then_some(does)) {
            match does {
                Does::Panel => self.has_panel = !self.has_panel,
                Does::Free => {
                    self.camera.is_free = !self.camera.is_free;
                    world.insert(CameraCut);
                }
                Does::Pause => {
                    let next = !self.paused;
                    self.set_paused(world, next);
                    paused_now = next;
                }
                Does::StepTick => self.step_one_tick(world),
                Does::SaveMoment => self.save_moment_notice(),
                Does::TurnSlower => self.hands.turns = (self.hands.turns / QUICKER).max(0.2),
                Does::TurnQuicker => self.hands.turns = (self.hands.turns * QUICKER).min(5.0),
                _ => world.insert(CloseWindow),
            }
        }
        if paused_now {
            return;
        }
        self.stepping = false;

        let timing = Rc::clone(&self.timing);
        let timed = |part| timing.borrow_mut().begin(part);
        timed(Part::Rules);
        let events = self.rules.step(&mut self.hands, &self.camera, &self.map, &self.ground);
        self.snapshots.record(&self.rules.scenario, &events);
        timed(Part::People);
        self.people.follow(world, (&self.rules, &self.things), &self.map, &self.ground, TICK);
        let dad = self.people.drawn(DAD);
        for item in &mut self.things.furniture {
            item.follow(world, &self.rules, &events, (self.people.boy.as_mut(), dad), &self.map, &self.ground);
        }
        self.things.follow(world, (&self.rules, &self.people), (&self.map, &self.ground), TICK);
        if let Some(quest) = &mut self.quest {
            quest.follow(world, &self.people, &self.rules, &self.map, &self.ground, self.goat.as_ref());
        }

        self.attention.follow(&self.rules.view, TICK);

        for who in [HERO, DAD, MUM, UYAI] {
            self.people.look(world, who, self.gaze(who), &mut self.attention);
        }

        self.slides = self.people.slides(world);

        let hero = &self.rules.scenario.state.cast[HERO];
        let before = self.feet;
        // Where he is drawn. He can be a step behind the rules.
        let drawn = self.people.boy.as_ref().map(|boy| boy.at);
        self.feet = drawn.unwrap_or_else(|| stand(&self.map, &self.ground, hero.at, before.y, TICK));
        if let Some(settings) = world.get_mut::<Render3dSettings>()
            && let Some(adaptation) = &mut settings.post_process.adaptation
        {
            adaptation.point = Some(self.boy_head().to_array());
        }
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
            let hands = partner.and_then(|head| {
                self.quest
                    .as_ref()
                    .and_then(|q| q.exchange_point(world))
                    .filter(|pt| pt.distance(self.feet) < FAR_TO_TALK)
                    .or_else(|| {
                        self.people
                            .boy
                            .as_ref()
                            .and_then(Boy::gives)
                            .map(|_| (self.feet + Vec3::Y * 0.95).lerp(head - Vec3::Y * 0.55, 0.5))
                    })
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
                hands,
                low,
                high,
            };
            self.camera.follow(subject, &self.ground, &others, TICK);
        }

        let fov = self.fov();
        if let Some(goat) = &mut self.goat {
            goat.follow(world, &self.rules, &events, &self.map, &self.ground, (&self.camera, fov));
        }
        if let Some(hens) = &mut self.hens {
            hens.follow(world, &self.rules, &self.map, &self.ground);
        }
        if let Some(shore) = &mut self.shore {
            shore.follow(world, &self.rules, &self.map, &self.ground, self.camera.eye, fov);
        }
        if let Some(crabs) = &mut self.crabs {
            crabs.follow(world, self.rules.scenario.state.tick, self.feet, &self.ground, self.camera.eye, fov);
        }
        let is_seen = self.beside.is_some() || self.camera.is_free || self.camera.distance() > TOO_CLOSE;
        self.people.show_boy(world, is_seen);

        let mut place = Transform3d::from_translation(self.camera.eye);
        place.rotation = self.camera.rotation();
        put(world, self.eye, place);
        if self.camera.take_cut() {
            world.insert(CameraCut);
        }

        if let Some(lens) = world.get_component::<Camera3d>(self.eye) {
            let lens = Camera3d { fov_y: self.fov(), ..*lens };
            put(world, self.eye, lens);
            self.sharpen(world, lens.near);
        }

        self.update_lods(world);

        timed(Part::Rest);
    }

    /// Where the boy's head is, for adaptive exposure metering (`Adaptation::point`).
    pub(crate) fn boy_head(&self) -> Vec3 {
        self.feet + Vec3::Y * 1.15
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
        let (seconds, unscaled) = world.get::<Time>().map_or((TICK, TICK), |time| (time.delta, time.unscaled_delta));

        if let Some((_, left)) = &mut self.notice {
            *left -= unscaled.max(0.0);
            if *left <= 0.0 {
                self.notice = None;
            }
        }

        if self.paused && self.cover == Cover::Off {
            let dt = if unscaled > 0.0 { unscaled } else { TICK };
            if let Some(pointer) = world.get_mut::<Pointer>() {
                self.hands.follow_pointer(pointer);
            }
            let turn = self.hands.take_turn(dt);
            if self.camera.is_free || turn.length() > 1e-4 {
                self.camera.turn(turn, dt);
            }

            while let Some(does) = self.hands.take(|does| does.is_for_the_game().then_some(does)) {
                match does {
                    Does::Panel => self.has_panel = !self.has_panel,
                    Does::Free => {
                        self.camera.is_free = !self.camera.is_free;
                        world.insert(CameraCut);
                    }
                    Does::Pause => self.set_paused(world, false),
                    Does::StepTick => self.step_one_tick(world),
                    Does::SaveMoment => self.save_moment_notice(),
                    Does::TurnSlower => self.hands.turns = (self.hands.turns / QUICKER).max(0.2),
                    Does::TurnQuicker => self.hands.turns = (self.hands.turns * QUICKER).min(5.0),
                    _ => world.insert(CloseWindow),
                }
            }
            // Discard gameplay key presses while paused so they don't fire on resume.
            self.hands.settle();

            if self.camera.is_free {
                let hands = &self.hands;
                let axis = |does| f32::from(u8::from(hands.holds(does)));
                let up = axis(Does::Rise) - axis(Does::Sink);
                self.camera.fly(hands.way(), up, hands.holds(Does::Run), dt);
            }

            let is_seen = self.beside.is_some() || self.camera.is_free || self.camera.distance() > TOO_CLOSE;
            self.people.show_boy(world, is_seen);
            let mut place = Transform3d::from_translation(self.camera.eye);
            place.rotation = self.camera.rotation();
            put(world, self.eye, place);
            if self.camera.take_cut() {
                world.insert(CameraCut);
            }
            self.update_lods(world);
            return;
        }

        if let Some(home) = &self.home {
            home.shift(world, &self.rules, &self.people);
        }
        self.things.shift(world, &self.rules, &self.map, seconds);
    }

    fn save_moment_notice(&mut self) {
        if self.content_files.is_empty() {
            self.notice = Some(("Cannot save moment: no content folder loaded".to_owned(), 4.0));
            return;
        }
        match crate::moment::save_live_moment(self, &self.content_folder, &self.content_files) {
            Ok((path, _)) => {
                let name = path.file_name().and_then(|n| n.to_str()).unwrap_or("moment.json");
                self.notice = Some((format!("Saved out/moments/{name}"), 4.0));
            }
            Err(error) => {
                eprintln!("rpg-game: save moment failed: {error}");
                self.notice = Some((format!("Save failed: {error}"), 5.0));
            }
        }
    }

    /// From the top of the picture to the bottom, in radians.
    fn fov(&self) -> f32 {
        ((self.lens / 2.0).tan() * self.camera.wide).atan() * 2.0
    }

    /// What somebody looks at, as the engine wants it.
    fn gaze(&self, who: &str) -> Option<Gaze> {
        if who == HERO {
            if self.people.boy.as_ref().is_some_and(Boy::looks_at_uyai) {
                return self.people.drawn(UYAI).map(Gaze::at);
            }
            if self.people.is_uyai_pinching() {
                return None;
            }
        }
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
        if who == UYAI && attention.is_none() {
            let order = self.rules.scenario.state.cast.get(UYAI)?.order.as_ref()?;
            if let Some(target) = order.look.as_deref() {
                return self.people.drawn(target).map(Gaze::at).or_else(|| self.place_of(target).map(Gaze::at));
            }
            if order.follow.as_deref() == Some(HERO) {
                return self.people.drawn(HERO).map(Gaze::at);
            }
            return None;
        }
        match attention? {
            // About where the eyes of somebody who is not drawn would be.
            Sees::Person(id) => self.people.drawn(&id).map(Gaze::at).or_else(|| self.place_of(&id).map(Gaze::at)),
            Sees::Thing(id) => self.place_of(&id).map(Gaze::at),
            Sees::Work => self.people.work(),
        }
    }

    /// The top of the listener's head, while they are talking or handing something over and close enough for a two-shot.
    /// Stays active through choices and brief pauses in a scene so the exchange camera does not drift.
    fn partner(&self) -> Option<Vec3> {
        let scene = self.rules.view.scene.as_ref();
        if let Some(who) = scene.and_then(|s| s.who.as_deref()) {
            if matches!(who, DAD | MUM | UYAI) {
                return self.people.head_of(who).filter(|head| head.distance(self.feet) < FAR_TO_TALK);
            }
            if who != HERO {
                return None;
            }
            return self.near_within(FAR_TO_TALK);
        }
        let in_scene = scene.is_some() || self.rules.scenario.state.scene.is_some();
        let handing = self.people.boy.as_ref().is_some_and(|boy| boy.gives().is_some())
            || self.quest.as_ref().is_some_and(crate::quest::Objects::is_handing_over);
        (in_scene || handing).then(|| self.near_within(FAR_TO_TALK)).flatten()
    }

    /// The nearest parent to keep clear of posts: within `FAR_TO_SEE` while a scene with them is active
    /// (such as calling out across the shelter), or within `7.5 m` when walking up to them.
    fn near(&self) -> Option<Vec3> {
        let scene = self.rules.view.scene.as_ref();
        if let Some(who) = scene.and_then(|s| s.who.as_deref())
            && matches!(who, DAD | MUM | UYAI)
            && let Some(head) = self.people.head_of(who)
            && head.distance(self.feet) < FAR_TO_SEE
        {
            return Some(head);
        }
        let range = if scene.is_some() || self.rules.scenario.state.scene.is_some() { FAR_TO_SEE } else { 7.5 };
        self.near_within(range)
    }

    fn near_within(&self, range: f32) -> Option<Vec3> {
        let closest = |ids: &[&str]| {
            ids.iter()
                .filter_map(|id| self.people.head_of(id))
                .filter(|head| head.distance(self.feet) < range)
                .min_by(|a, b| a.distance(self.feet).total_cmp(&b.distance(self.feet)))
        };
        closest(&[DAD, MUM]).or_else(|| closest(&[UYAI]))
    }

    /// Where the faces are in the picture, his and Dad's: the left, the top, the right and the bottom of each, from 0 to 1.
    pub(crate) fn faces_on_screen(&self, aspect: f32) -> impl Iterator<Item = [f32; 4]> {
        const HALF: f32 = 0.16;
        const LONG: f32 = 0.34;
        let right = self.camera.rotation() * Vec3::X * HALF;
        let boy = Some(self.feet + Vec3::Y * 1.3);
        [boy, self.people.head_of(DAD), self.people.head_of(MUM), self.people.head_of(UYAI)]
            .into_iter()
            .flatten()
            .filter_map(move |head| {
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
        if id == UYAI
            && let Some(head) = self.people.head_of(UYAI)
        {
            return Some(head - Vec3::Y * 0.15);
        }
        if let Some(person) = state.cast.get(id) {
            return Some(stand(&self.map, &self.ground, person.at, f32::NAN, TICK) + Vec3::Y * 1.1);
        }

        if let Some(item) = self.things.furniture.iter().find(|item| item.id == id) {
            return Some(item.top());
        }
        let at = self.map.point(at);
        let node = self.nodes.get(id).filter(|node| node.with_y(0.0).distance(at.with_y(0.0)) < AT_HOME);
        let on_ground = || at.with_y(self.ground.height(at).unwrap_or(self.feet.y) + at.y + 0.2);
        Some(node.copied().unwrap_or_else(on_ground))
    }

    #[cfg(test)]
    pub(crate) fn furniture(&self, id: &str) -> &crate::furniture::Furniture {
        self.things.furniture.iter().find(|item| item.id == id).expect("furniture")
    }

    #[cfg(test)]
    pub(crate) fn map_direction(&self, vector: rpg_core::Vec3) -> Vec3 {
        self.map.direction(vector)
    }

    #[cfg(test)]
    pub(crate) fn ground_floor(&self, at: Vec3) -> Option<f32> {
        self.ground.floor(at)
    }

    #[cfg(test)]
    pub(crate) fn eye_entity(&self) -> Entity {
        self.eye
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
    finish: Finish,
) -> Result<GameApp, String> {
    app_checked(rules, place, art, has_panel, finish, None)
}

/// Like [`app`], optionally checking that `drawn_check` stands on drawn ground
/// (Landing, Home or the Square) right after loading ground geometry and before spawning people or opening a window.
pub(crate) fn app_checked(
    rules: Rules,
    place: &Place,
    art: &Path,
    has_panel: bool,
    Finish { edges, visibility, has_contact_shadows }: Finish,
    drawn_check: Option<&rpg_core::State>,
) -> Result<GameApp, String> {
    let map = Map::new(rules.content.place(&rules.scenario.state), MODEL)?;
    let bank = crate::place::bank(place, &map)?;
    let mut ground = Ground::with_bank(place.model(), place.materials(), place.nodes(), Some(&bank))?;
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

    let village = rules.content.place(&rules.scenario.state);
    let square = crate::place::Square::load(art, village, &map, &mut ground)?;
    if let Some(target_state) = drawn_check {
        crate::moment::check_drawn(target_state, &rules.content, &map, &ground)?;
    }
    let mut things = Things::new(app.world_mut(), art, (&rules.content, &rules.scenario.state), scenery)?;
    things.furniture = crate::furniture::load(app.world_mut(), scenery, place, &rules, &map, &ground)?;
    let people = People::new(&mut app, art, place, (&rules, &things), &map, &ground)?;
    let detail = village.detail.clone();
    let landing_pinned = Things::pinned_nodes(&rules.content, &rules.scenario.state);
    let landing_levels = crate::lod::LevelSet::new(
        app.world_mut(),
        scenery,
        place.model(),
        &place.model_path(),
        Transform3d::IDENTITY,
        &detail,
        &landing_pinned,
    )?;
    let home_levels = home.levels(app.world_mut(), &detail)?;
    let home_frame = home.place();
    let (_, lens) = place.camera(LENS)?;
    let mut game = Game::new(&mut app, rules, (map, ground), (people, things), lens);
    if game.rules.scenario.state.cast.contains_key(GOAT) {
        game.goat = Some(Goat::new(app.world_mut(), art, home.elevation())?);
    }
    game.hens = Some(crate::hens::Hens::new(app.world_mut(), art, home.place(), home.roof_edge_local())?);
    game.home = Some(home);
    game.quest = Some(crate::quest::Objects::new(app.world_mut(), art, &game.map, &mut game.ground, water_level)?);
    game.shore = Some(crate::shore::Shore::new(app.world_mut(), art, &game.rules, &game.map, &game.ground)?);
    game.crabs = Some(crate::crabs::Crabs::new(app.world_mut(), art, &game.rules, &game.ground, water_level)?);
    // Keep existing entity and draw order stable in the western village.
    game.ground.lay(app.world_mut());
    let square_levels = square.spawn(app.world_mut(), &detail)?;
    if let Some(levels) = landing_levels {
        let mut mesh = leptoskit_game::Mesh3d::new(std::sync::Arc::new(bank));
        mesh.visible = false;
        let bank = app.world_mut().spawn((Transform3d::IDENTITY, mesh));
        game.lods.push(levels.with_backdrop(home_frame, crate::place::BACKDROP, Some(bank)));
    }
    game.lods.extend(home_levels);
    game.lods.extend(square_levels);
    game.update_lods(app.world_mut());
    game.has_panel = has_panel;
    game.not_drawn = place.not_drawn();
    game.not_drawn.push(
        "The Landing, Home and the Square with its Meeting Shed are drawn. The spring is still missing.".to_owned(),
    );
    game.not_drawn.push(format!(
        "He can move stones, mangoes, the paint bowl and parts of {}. Only the slip beside Mum keeps prints.",
        MOVES.join(", ")
    ));
    if game.lods.is_empty() {
        game.not_drawn.push("The place has one level of detail at every distance.".to_owned());
    }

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
            game.people.settle(world);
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
    let wall_elapsed = Rc::new(RefCell::new(0.0_f64));

    if let Some(game) = app.world_mut().get_mut::<Game>() {
        game.timing = Rc::clone(&timing);
        game.hands.turns = turns;
        game.cover = if game.paused { Cover::Waiting } else { Cover::Placing };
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
        let unscaled = world.get::<Time>().map_or(0.0, |time| f64::from(time.unscaled_delta));
        let mut wall = wall_elapsed.borrow_mut();
        *wall += unscaled;
        let stats = world.get::<RenderStats>().copied().unwrap_or_default();
        with(world, |game, _| {
            game.timing.borrow_mut().add(&stats, game.cover != Cover::Off);

            if game.cover == Cover::Waiting && stats.frames > 0 && stats.waiting == 0 {
                game.cover = Cover::Off;
            }
        });

        if seconds.is_some_and(|seconds| *wall > f64::from(seconds)) {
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
        let empty = std::collections::BTreeMap::new();
        Ground::new(&model.expect("it is a model"), &empty, &empty).expect("it has ground")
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
                        hands: None,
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

    #[test]
    #[ignore = "needs the sealed Landing, Home and quest objects"]
    fn the_camera_never_enters_solid_or_hides_a_speaker() {
        use rpg_core::Shape;

        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let template_scenario = lib.scenario("quest2-parcel").expect("parcel");
        let map = Map::new(lib.content.place(&template_scenario.state), MODEL).expect("map");
        let mut ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");
        let mut scratch = World::new();
        let _home = crate::home::Home::new(&mut scratch, &art, &map, &mut ground).expect("home");
        let _objects =
            crate::quest::Objects::new(&mut scratch, &art, &map, &mut ground, place.water_level()).expect("objects");
        let seat = crate::carving::seat(&place).expect("seat");

        // Solid circular trunks in village.toml — fail immediately if the camera ever enters their hollow interior.
        let trunks: Vec<(String, Vec3, f64)> = lib
            .content
            .place(&template_scenario.state)
            .obstacles
            .iter()
            .filter(|obs| !obs.water)
            .filter_map(|obs| match obs.shape {
                Shape::Circle { centre, radius } if radius >= 0.25 => {
                    Some((obs.name.clone(), map.point(rpg_core::Vec3::new(centre[0], centre[1], 0.0)), radius))
                }
                _ => None,
            })
            .collect();

        // Discover every scenario in content/scenarios/ and pair with every Player::all route (matching `rpg autoplay --all`).
        let scenarios_dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content/scenarios");
        let mut scenarios: Vec<String> = std::fs::read_dir(&scenarios_dir)
            .expect("scenarios dir")
            .filter_map(|e| {
                let name = e.ok()?.file_name().to_string_lossy().into_owned();
                name.strip_suffix(".json").map(str::to_owned)
            })
            .collect();
        scenarios.sort();
        let players = Player::all(&lib.content);
        assert!(!scenarios.is_empty() && !players.is_empty());

        let mut routes_checked = 0_usize;
        let mut total_modelled_ticks = 0_usize;
        let mut max_speaker_hidden = 0_u32;
        let mut max_partner_hidden = 0_u32;
        let mut max_boy_face_hidden = 0_u32;
        let mut worst_speaker = String::new();
        let mut worst_partner = String::new();
        let mut worst_boy_face = String::new();
        let mut max_near_lens = 0_u32;
        let mut worst_near_lens = String::new();
        let mut violations: Vec<String> = Vec::new();

        // First run the full drawn GameApp on the exact 35 s film route (`quest2-palm`, Careful) with live skinned actors.
        let palm = lib.scenario("quest2-palm").expect("palm");
        let careful = Player { picks: std::collections::BTreeSet::new(), style: Style::Careful };
        let rules = Rules::new(lib.content.clone(), palm, Who::Player(careful));
        let finish = Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true };
        let mut full_app = app(rules, &place, &art, false, finish).expect("game");
        let mut full_speaker_hidden = 0_u32;
        let mut full_max_speaker_hidden = 0_u32;
        let mut full_boy_face_hidden = 0_u32;
        let mut full_max_boy_face_hidden = 0_u32;
        let mut worst_full_boy_face = String::new();
        let mut full_max_hands_hidden = 0_u32;
        let mut full_hands_hidden = 0_u32;
        let mut worst_full_hands = String::new();
        let mut film_near_lens = 0_u32;
        let mut worst_film_near_lens = String::new();
        let mut film_near_run = 0_u32;
        let mut film_lower_brush_max = 0_u32;
        let mut film_lower_brush_run = 0_u32;
        let mut film_edge_penalty_max = 0.0_f32;
        let mut min_film_dist = f32::INFINITY;
        let mut min_film_dist_at = String::new();
        while !at(&mut full_app).rules.is_over() && at(&mut full_app).rules.scenario.state.tick < 20_000 {
            full_app.step_fixed();
            let world = full_app.world();
            let game = world.get::<Game>().expect("game");
            if game.ground.floor(game.feet).is_none() {
                full_speaker_hidden = 0;
                full_boy_face_hidden = 0;
                full_hands_hidden = 0;
                continue;
            }
            let tick = game.rules.scenario.state.tick;
            if game.ground.touches_hard(game.camera.eye, 0.08) {
                violations.push(format!("full quest2-palm tick {tick}: touches HARD at {:?}", game.camera.eye));
                break;
            }
            let boy_ear = game.feet + Vec3::Y * 1.15;
            let boy_forehead = game.feet + Vec3::Y * 1.27;
            if (game.ground.blocked(game.camera.eye, boy_ear).is_some()
                || game.ground.blocked(game.camera.eye, boy_forehead).is_some())
                && !game.ground.touches_hard(boy_ear, 0.18)
            {
                full_boy_face_hidden += 1;
                if full_boy_face_hidden > full_max_boy_face_hidden {
                    full_max_boy_face_hidden = full_boy_face_hidden;
                    worst_full_boy_face = format!(
                        "tick {tick} ({:.1}s) eye={:?} hero={:?}",
                        tick as f32 * TICK,
                        game.camera.eye,
                        game.rules.scenario.state.cast[HERO].at
                    );
                }
            } else {
                full_boy_face_hidden = 0;
            }
            if let Some(who) = game.rules.view.scene.as_ref().and_then(|s| s.who.as_deref()) {
                let face = match who {
                    DAD | MUM => game
                        .people
                        .head_of(who)
                        .filter(|h| h.distance(game.feet) < FAR_TO_SEE)
                        .map(|h| h - Vec3::Y * 0.12),
                    HERO if game.partner().is_some() => Some(game.feet + Vec3::Y * 1.15),
                    _ => None,
                };
                if let Some(face) = face {
                    if game.ground.blocked(game.camera.eye, face).is_some() {
                        full_speaker_hidden += 1;
                        full_max_speaker_hidden = full_max_speaker_hidden.max(full_speaker_hidden);
                    } else {
                        full_speaker_hidden = 0;
                    }
                } else {
                    full_speaker_hidden = 0;
                }
            } else {
                full_speaker_hidden = 0;
            }
            if game.partner().is_some()
                && let Some(hands) = game
                    .quest
                    .as_ref()
                    .and_then(|q| q.exchange_point(world))
                    .filter(|pt| pt.distance(game.feet) < FAR_TO_TALK)
            {
                if game.ground.blocked(game.camera.eye, hands).is_some() {
                    full_hands_hidden += 1;
                    if full_hands_hidden > full_max_hands_hidden {
                        full_max_hands_hidden = full_hands_hidden;
                        worst_full_hands = format!(
                            "tick {tick} ({:.1}s) eye={:?} hands={:?} partner={:?} hero={:?}",
                            tick as f32 * TICK,
                            game.camera.eye,
                            hands,
                            game.partner(),
                            game.rules.scenario.state.cast[HERO].at
                        );
                    }
                } else {
                    full_hands_hidden = 0;
                }
            } else {
                full_hands_hidden = 0;
            }
            if (3720..=5820).contains(&tick) {
                let d = game.camera.distance();
                if d < min_film_dist {
                    min_film_dist = d;
                    min_film_dist_at = format!(
                        "film {:.1}s (tick {tick}) eye={:?} hero={:?}",
                        (tick - 3720) as f32 * TICK,
                        game.camera.eye,
                        game.rules.scenario.state.cast[HERO].at
                    );
                }
                if game.ground.near_lens(game.camera.eye, game.camera.rotation(), 0.60, 0.165) {
                    film_near_run += 1;
                    if film_near_run > film_near_lens {
                        film_near_lens = film_near_run;
                        worst_film_near_lens = format!(
                            "film {:.1}s (tick {tick}) eye={:?} hero={:?}",
                            (tick - 3720) as f32 * TICK,
                            game.camera.eye,
                            game.rules.scenario.state.cast[HERO].at
                        );
                    }
                } else {
                    film_near_run = 0;
                }
                if game.ground.lower_brush_near(game.camera.eye, game.camera.rotation(), 1.15) {
                    film_lower_brush_run += 1;
                    film_lower_brush_max = film_lower_brush_max.max(film_lower_brush_run);
                } else {
                    film_lower_brush_run = 0;
                }
                if game.partner().is_some() {
                    let pen =
                        game.ground.near_frame_penalty(game.camera.eye, game.camera.rotation(), game.camera.distance());
                    film_edge_penalty_max = film_edge_penalty_max.max(pen);
                }
            }
        }
        println!(
            "full quest2-palm done: speaker hidden max {full_max_speaker_hidden} ticks ({:.2} s), boy face hidden max {full_max_boy_face_hidden} ticks ({:.2} s) [{worst_full_boy_face}], hands hidden max {full_max_hands_hidden} ticks ({:.2} s) [{worst_full_hands}], film near_lens max {film_near_lens} ticks [{worst_film_near_lens}], film lower_brush max {film_lower_brush_max} ticks, film exchange edge penalty max {film_edge_penalty_max:.2}, min film dist={min_film_dist:.2}m [{min_film_dist_at}]",
            full_max_speaker_hidden as f32 * TICK,
            full_max_boy_face_hidden as f32 * TICK,
            full_max_hands_hidden as f32 * TICK,
        );

        for scenario_name in &scenarios {
            for (p_idx, player) in players.iter().enumerate() {
                let scenario = lib.scenario(scenario_name).expect("scenario");
                let mut rules = Rules::new(lib.content.clone(), scenario, Who::Player(player.clone()));
                let mut hands = Hands::default();
                let hero_start = rules.scenario.state.cast[HERO].at;
                let mut feet = stand(&map, &ground, hero_start, f32::NAN, TICK);
                let mut dad_at = rules
                    .scenario
                    .state
                    .cast
                    .get(DAD)
                    .map(|p| stand(&map, &ground, p.at, f32::NAN, TICK))
                    .unwrap_or(Vec3::NAN);
                let mut mum_at = rules
                    .scenario
                    .state
                    .cast
                    .get(MUM)
                    .map(|p| stand(&map, &ground, p.at, f32::NAN, TICK))
                    .unwrap_or(Vec3::NAN);
                let mut camera = Camera::new(Subject {
                    at: feet,
                    facing: map.direction(rules.scenario.state.cast[HERO].facing),
                    leads: true,
                    partner: None,
                    near: None,
                    work: None,
                    hands: None,
                    low: None,
                    high: None,
                });

                let mut speaker_hidden = 0_u32;
                let mut partner_hidden = 0_u32;
                let mut boy_face_hidden = 0_u32;
                let mut near_lens_run = 0_u32;
                let mut pivot_blocked_run = 0_u32;

                while !rules.is_over() && rules.scenario.state.tick < 60_000 {
                    let _ = rules.step(&mut hands, &camera, &map, &ground);
                    let hero = &rules.scenario.state.cast[HERO];
                    feet = stand(&map, &ground, hero.at, feet.y, TICK);

                    let dad_sits = crate::people::sits(&rules);
                    if let Some(dad) = rules.scenario.state.cast.get(DAD) {
                        let aim =
                            if dad_sits { seat.translation } else { stand(&map, &ground, dad.at, dad_at.y, TICK) };
                        dad_at = if dad_at.is_finite() { dad_at.move_towards(aim, 2.0 * TICK) } else { aim };
                    }
                    if let Some(mum) = rules.scenario.state.cast.get(MUM) {
                        let at = crate::home::working_at(&rules).unwrap_or(mum.at);
                        let aim = stand(&map, &ground, at, mum_at.y, TICK);
                        mum_at = if mum_at.is_finite() { mum_at.move_towards(aim, 2.0 * TICK) } else { aim };
                    }

                    let head_of = |who: &str| -> Option<Vec3> {
                        match who {
                            DAD if dad_at.is_finite() => Some(dad_at + Vec3::Y * if dad_sits { 1.4 } else { 1.85 }),
                            MUM if mum_at.is_finite() => Some(mum_at + Vec3::Y * 1.67),
                            _ => None,
                        }
                    };
                    let near_range = if rules.view.scene.is_some() || rules.scenario.state.scene.is_some() {
                        FAR_TO_SEE
                    } else {
                        7.5
                    };
                    let near = [DAD, MUM]
                        .into_iter()
                        .filter_map(head_of)
                        .filter(|h| h.distance(feet) < near_range)
                        .min_by(|a, b| a.distance(feet).total_cmp(&b.distance(feet)));
                    let near_talk = [DAD, MUM]
                        .into_iter()
                        .filter_map(head_of)
                        .filter(|h| h.distance(feet) < FAR_TO_TALK)
                        .min_by(|a, b| a.distance(feet).total_cmp(&b.distance(feet)));

                    let scene = rules.view.scene.as_ref();
                    let partner = if let Some(who) = scene.and_then(|s| s.who.as_deref()) {
                        if matches!(who, DAD | MUM) {
                            head_of(who).filter(|h| h.distance(feet) < FAR_TO_TALK)
                        } else if who == HERO {
                            near_talk
                        } else {
                            None
                        }
                    } else if scene.is_some() || rules.scenario.state.scene.is_some() {
                        near_talk
                    } else {
                        None
                    };

                    let facing = map.direction(hero.facing).with_y(0.0).normalize_or(camera.ahead());
                    let others: Vec<Vec3> = [dad_at, mum_at].into_iter().filter(|v| v.is_finite()).collect();
                    let exchange_hands = partner.map(|head| (feet + Vec3::Y * 0.95).lerp(head - Vec3::Y * 0.55, 0.5));
                    let subject = Subject {
                        at: feet,
                        facing,
                        leads: true,
                        partner,
                        near,
                        work: None,
                        hands: exchange_hands,
                        low: None,
                        high: None,
                    };
                    camera.turn(Vec2::ZERO, TICK);
                    camera.follow(subject, &ground, &others, TICK);

                    // Skip unbuilt areas (the Spring is open water, listed in `not_drawn`).
                    if ground.floor(feet).is_none() {
                        speaker_hidden = 0;
                        partner_hidden = 0;
                        boy_face_hidden = 0;
                        near_lens_run = 0;
                        pivot_blocked_run = 0;
                        continue;
                    }
                    total_modelled_ticks += 1;
                    let tick = rules.scenario.state.tick;

                    // 1. Camera must NEVER touch or enter solid geometry.
                    if ground.touches_hard(camera.eye, 0.08) {
                        violations.push(format!(
                            "{scenario_name} p{p_idx} ({:?}) tick {tick}: camera touches HARD at {:?} (hero={:?})",
                            player.style, camera.eye, hero.at
                        ));
                        break;
                    }
                    for (trunk_id, center, radius) in &trunks {
                        let horiz = f64::from((camera.eye - *center).with_y(0.0).length());
                        if horiz < (*radius - 0.06).max(0.0) && camera.eye.y < center.y + 6.0 {
                            // Confirm camera is actually enclosed (not merely hovering above a short root).
                            if ground.blocked(feet + Vec3::Y * 1.0, camera.eye).is_some() {
                                violations.push(format!(
                                    "{scenario_name} p{p_idx} ({:?}) tick {tick}: camera inside trunk '{trunk_id}' (d={horiz:.3} < r={radius:.3}) at {:?}",
                                    player.style, camera.eye
                                ));
                                break;
                            }
                        }
                    }
                    if !violations.is_empty() && violations.len() > 20 {
                        break;
                    }

                    // Verify the boy's own face (ear + forehead) is never hidden for long while walking.
                    let boy_head = feet + Vec3::Y * 1.15;
                    let boy_forehead = feet + Vec3::Y * 1.27;
                    let boy_blocked = ground.blocked(boy_head, camera.eye).is_some()
                        || ground.blocked(boy_forehead, camera.eye).is_some();
                    if boy_blocked && !ground.touches_hard(boy_head, 0.18) {
                        boy_face_hidden += 1;
                        if boy_face_hidden > max_boy_face_hidden {
                            max_boy_face_hidden = boy_face_hidden;
                            worst_boy_face = format!(
                                "{scenario_name} p{p_idx} ({:?}) tick {tick} eye={:?} hero={:?}",
                                player.style, camera.eye, hero.at
                            );
                        }
                        if ground.blocked(boy_head, camera.eye).is_some() {
                            pivot_blocked_run += 1;
                            if pivot_blocked_run > 15 {
                                violations.push(format!(
                                    "{scenario_name} p{p_idx} ({:?}) tick {tick}: camera behind solid from boy head for {pivot_blocked_run} ticks at {:?} (hero={:?})",
                                    player.style, camera.eye, hero.at
                                ));
                                break;
                            }
                        } else {
                            pivot_blocked_run = 0;
                        }
                    } else {
                        boy_face_hidden = 0;
                        pivot_blocked_run = 0;
                    }

                    // 2. Speaker face must never stay hidden for more than 0.5 s (30 ticks), even calling across the shelter.
                    let speaker_face = scene.and_then(|s| s.who.as_deref()).and_then(|who| match who {
                        DAD | MUM => head_of(who).filter(|h| h.distance(feet) < FAR_TO_SEE).map(|h| h - Vec3::Y * 0.12),
                        HERO if partner.is_some() => Some(feet + Vec3::Y * 1.15),
                        _ => None,
                    });
                    if let Some(face) = speaker_face {
                        if ground.blocked(camera.eye, face).is_some() {
                            speaker_hidden += 1;
                            if speaker_hidden > max_speaker_hidden {
                                max_speaker_hidden = speaker_hidden;
                                worst_speaker = format!(
                                    "{scenario_name} p{p_idx} ({:?}) tick {tick} who={:?} eye={:?} face={:?}",
                                    player.style,
                                    scene.and_then(|s| s.who.as_deref()),
                                    camera.eye,
                                    face
                                );
                            }
                        } else {
                            speaker_hidden = 0;
                        }
                    } else {
                        speaker_hidden = 0;
                    }

                    if let Some(head) = partner {
                        if ground.blocked(camera.eye, head - Vec3::Y * 0.12).is_some() {
                            partner_hidden += 1;
                            if partner_hidden > max_partner_hidden {
                                max_partner_hidden = partner_hidden;
                                worst_partner = format!(
                                    "{scenario_name} p{p_idx} ({:?}) tick {tick} eye={:?} partner={:?}",
                                    player.style, camera.eye, head
                                );
                            }
                        } else {
                            partner_hidden = 0;
                        }
                    } else {
                        partner_hidden = 0;
                    }

                    if ground.near_lens(camera.eye, camera.rotation(), 0.60, 0.165) {
                        near_lens_run += 1;
                        if near_lens_run > max_near_lens {
                            max_near_lens = near_lens_run;
                            worst_near_lens = format!(
                                "{scenario_name} p{p_idx} ({:?}) tick {tick} eye={:?} hero={:?}",
                                player.style, camera.eye, hero.at
                            );
                        }
                    } else {
                        near_lens_run = 0;
                    }
                }
                routes_checked += 1;
            }
            println!(
                "  scenario {scenario_name} done ({routes_checked} routes, {total_modelled_ticks} ticks, violations={}, max_speaker={max_speaker_hidden})",
                violations.len()
            );
        }

        println!(
            "Checked {routes_checked} autoplay routes ({total_modelled_ticks} modelled ticks) + full quest2-palm:\n\
             - solid violations: {}\n\
             - max speaker hidden: {max_speaker_hidden} ticks ({:.2} s) [{worst_speaker}]\n\
             - max boy face/forehead hidden (walking): {max_boy_face_hidden} ticks ({:.2} s) [{worst_boy_face}]\n\
             - max partner hidden: {max_partner_hidden} ticks ({:.2} s) [{worst_partner}]\n\
             - max near_lens (0.6 m): {max_near_lens} ticks ({:.2} s) [{worst_near_lens}]\n\
             - full quest2-palm: speaker hidden max {full_max_speaker_hidden} ticks ({:.2} s), boy face hidden max {full_max_boy_face_hidden} ticks ({:.2} s) [{worst_full_boy_face}], hands hidden max {full_max_hands_hidden} ticks ({:.2} s) [{worst_full_hands}]\n\
             - film window (62..97s) max near_lens: {film_near_lens} ticks ({:.2} s) [{worst_film_near_lens}], max lower_brush: {film_lower_brush_max} ticks, max exchange edge penalty: {film_edge_penalty_max:.2}",
            violations.len(),
            max_speaker_hidden as f32 * TICK,
            max_boy_face_hidden as f32 * TICK,
            max_partner_hidden as f32 * TICK,
            max_near_lens as f32 * TICK,
            full_max_speaker_hidden as f32 * TICK,
            full_max_boy_face_hidden as f32 * TICK,
            full_max_hands_hidden as f32 * TICK,
            film_near_lens as f32 * TICK,
        );
        for v in &violations {
            println!("  VIOLATION: {v}");
        }

        assert!(violations.is_empty(), "camera entered solid geometry:\n{}", violations.join("\n"));
        assert!(
            max_speaker_hidden <= 30,
            "speaker face hidden for {max_speaker_hidden} ticks (> 30 = 0.5 s): {worst_speaker}"
        );
        assert!(
            max_boy_face_hidden <= 60,
            "boy face/forehead hidden while walking for {max_boy_face_hidden} ticks (> 60 = 1.0 s): {worst_boy_face}"
        );
        assert!(
            full_max_speaker_hidden <= 30,
            "full quest2-palm speaker face hidden for {full_max_speaker_hidden} ticks (> 30 = 0.5 s)"
        );
        assert!(
            full_max_boy_face_hidden <= 60,
            "full quest2-palm boy face/forehead hidden for {full_max_boy_face_hidden} ticks (> 60 = 1.0 s): {worst_full_boy_face}"
        );
        assert!(
            full_max_hands_hidden <= 30,
            "full quest2-palm exchange hands hidden for {full_max_hands_hidden} ticks (> 30 = 0.5 s)"
        );

        // Also check the walk spots beside the shelter post (`13_net_000`) and hung rack net
        // (`10_shelter_180`, `16_net_180`) where raw shoulder views had > 20% foreground coverage within 1 m.
        assert_walk_spots_clear_of_post_and_net(&ground);
    }

    #[test]
    #[ignore = "needs sealed Landing terms-14, Home, GPU (optional RPG_OUT for stills)"]
    fn camera_moves_off_shelter_post_and_hung_net() {
        let art =
            std::env::var_os("RPG_ART").map_or_else(rpg_look::nearest_art, |folder| Ok(folder.into())).expect("art");
        let place = Place::read(crate::LANDING, Some(&art)).expect("place");
        let lib = library();
        let scenario = lib.scenario("quest2-parcel").expect("parcel");
        let map = Map::new(lib.content.place(&scenario.state), MODEL).expect("map");
        let mut ground = Ground::new(place.model(), place.materials(), place.nodes()).expect("ground");
        let mut scratch = World::new();
        let _home = crate::home::Home::new(&mut scratch, &art, &map, &mut ground).expect("home");
        let settled = assert_walk_spots_clear_of_post_and_net(&ground);

        if let Some(out) = std::env::var_os("RPG_OUT") {
            use leptoskit_game::GameRenderer3d;
            let out = Path::new(&out);
            std::fs::create_dir_all(out).expect("mkdir");
            let rules = Rules::new(lib.content, scenario, Who::Hands);
            let mut game_app = app(
                rules,
                &place,
                &art,
                false,
                Finish { edges: AntiAliasing::OverTime, visibility: None, has_contact_shadows: true },
            )
            .expect("app");
            for _ in 0..10 {
                game_app.step_fixed();
            }
            let eye_e = game_app.world().get::<Game>().expect("g").eye_entity();
            let mut renderer = GameRenderer3d::new().expect("GPU");
            let (w, h) = (1920_u32, 1080_u32);
            for (name, eye, rot) in settled {
                put(
                    game_app.world_mut(),
                    eye_e,
                    Transform3d { translation: eye, rotation: rot, ..Transform3d::IDENTITY },
                );
                game_app.world_mut().insert(CameraCut);
                let mut rgba = Vec::new();
                for _ in 0..10 {
                    rgba = renderer.render_frame(game_app.world_mut(), None, w, h).expect("render");
                }
                let file = out.join(format!("engine_camera_{name}.png"));
                image::RgbaImage::from_raw(w, h, rgba).expect("rgba").save(&file).expect("save");
                println!("wrote {}", file.display());
            }
        }
    }

    fn assert_walk_spots_clear_of_post_and_net(
        ground: &Ground,
    ) -> Vec<(&'static str, Vec3, leptoskit_game::glam::Quat)> {
        // Exact walk views from Landing study (`13_net_000`, `10_shelter_180`, `16_net_180`):
        // (name, boy_xz, facing, raw_study_eye)
        let spots = [
            ("13_net_000", (-1.91_f32, -8.65_f32), Vec3::NEG_Z, Vec3::new(-1.31, 1.138, -5.957)),
            ("10_shelter_180", (-1.83_f32, -7.59_f32), Vec3::Z, Vec3::new(-2.43, 1.154, -10.293)),
            ("16_net_180", (-1.91_f32, -8.65_f32), Vec3::Z, Vec3::new(-2.51, 1.138, -11.343)),
        ];
        let mut results = Vec::new();
        for (name, (bx, bz), facing, raw_eye) in spots {
            let y = ground.floor(Vec3::new(bx, 0.0, bz)).unwrap_or(0.0);
            let boy = Vec3::new(bx, y, bz);
            let raw_rot =
                leptoskit_game::glam::Quat::from_euler(leptoskit_game::glam::EulerRot::YXZ, yaw_of(facing), -0.07, 0.0);
            let raw_cov = ground.foreground_coverage(raw_eye, raw_rot, 1.0);
            assert!(raw_cov > 0.20, "{name}: expected raw study view to have >20% coverage, got {raw_cov:.2}");

            // Test BOTH `leads = false` (player aiming fixed angle) and `leads = true` (walking/following).
            for leads in [false, true] {
                let subject = Subject {
                    at: boy,
                    facing,
                    leads,
                    partner: None,
                    near: None,
                    work: None,
                    hands: None,
                    low: None,
                    high: None,
                };
                let mut cam = Camera::new(subject);
                for _ in 0..90 {
                    cam.follow(subject, ground, &[], TICK);
                }
                let cov = ground.foreground_coverage(cam.eye, cam.rotation(), 1.0);
                println!("{name} (leads={leads}): raw_cov={raw_cov:.2} -> settled_cov={cov:.2} at {:?}", cam.eye);
                assert!(!ground.touches_hard(cam.eye, 0.08), "{name} (leads={leads}): camera touches HARD");
                assert!(
                    cov <= 0.20,
                    "{name} (leads={leads}): post/net still covers {:.0}% (> 20%) within 1 m at {:?}",
                    cov * 100.0,
                    cam.eye
                );
                if leads {
                    results.push((name, cam.eye, cam.rotation()));
                }
            }
        }
        results
    }

    #[test]
    fn pause_keeps_state_hash_unchanged_while_waiting_and_flying_and_period_steps_one_tick() {
        let mut app = game("quest2-parcel", Who::Hands);
        // Step a few ticks normally so the game is active.
        steps(&mut app, 10);
        let before_pause_tick = at(&mut app).rules.scenario.state.tick;
        assert_eq!(before_pause_tick, 10);

        // Press P to pause.
        at(&mut app).hands.press(KeyCode::KeyP, true);
        app.step_fixed();
        at(&mut app).hands.press(KeyCode::KeyP, false);
        assert!(at(&mut app).paused, "P must pause the game");
        let paused_tick = at(&mut app).rules.scenario.state.tick;
        let paused_hash = at(&mut app).rules.scenario.state.hash();

        // Enter free camera (C) and fly forward + up for 120 frames (2 simulated seconds) while paused.
        at(&mut app).hands.press(KeyCode::KeyC, true);
        app.update(TICK);
        at(&mut app).hands.press(KeyCode::KeyC, false);
        assert!(at(&mut app).camera.is_free, "C must toggle free camera while paused");
        let eye_start = at(&mut app).camera.eye;

        at(&mut app).hands.press(KeyCode::KeyW, true);
        at(&mut app).hands.press(KeyCode::KeyR, true);
        for _ in 0..120 {
            app.update(TICK);
        }
        at(&mut app).hands.press(KeyCode::KeyW, false);
        at(&mut app).hands.press(KeyCode::KeyR, false);

        assert!(
            at(&mut app).camera.eye.distance(eye_start) > 1.0,
            "camera must fly freely while paused (moved {:.3} m)",
            at(&mut app).camera.eye.distance(eye_start)
        );
        assert_eq!(
            at(&mut app).rules.scenario.state.tick,
            paused_tick,
            "tick must not advance while paused"
        );
        assert_eq!(
            at(&mut app).rules.scenario.state.hash(),
            paused_hash,
            "state hash must never change while waiting or flying paused"
        );

        // Press `.` while paused: advances exactly ONE simulation tick, then stays paused.
        at(&mut app).hands.press(KeyCode::Period, true);
        app.update(TICK);
        at(&mut app).hands.press(KeyCode::Period, false);
        app.update(TICK);
        assert_eq!(at(&mut app).rules.scenario.state.tick, paused_tick + 1, "`.` must step one tick");
        let stepped_hash = at(&mut app).rules.scenario.state.hash();
        for _ in 0..30 {
            app.update(TICK);
        }
        assert_eq!(at(&mut app).rules.scenario.state.tick, paused_tick + 1, "must stay paused after `.`");
        assert_eq!(at(&mut app).rules.scenario.state.hash(), stepped_hash);

        // Press P again to resume.
        at(&mut app).hands.press(KeyCode::KeyP, true);
        app.update(TICK);
        at(&mut app).hands.press(KeyCode::KeyP, false);
        assert!(!at(&mut app).paused, "P again must resume");
        app.update(TICK);
        assert_eq!(at(&mut app).rules.scenario.state.tick, paused_tick + 2);
    }

    #[test]
    fn rolling_snapshots_keep_one_minute_and_find_three_seconds_before() {
        let mut app = game("quest2-parcel", Who::Hands);
        // Run 65 seconds (3900 ticks) of simulation.
        steps(&mut app, 65 * TICKS_PER_SECOND);
        let g = at(&mut app);
        let now_tick = g.rules.scenario.state.tick;
        assert_eq!(now_tick, 3900);
        let before = g.snapshots.before(now_tick).expect("3 s snapshot exists");
        assert_eq!(before.state.tick, 3720, "before snapshot should sit 180 ticks (3 s) early");
        assert!(before.history.actions.is_empty(), "snapshot history must be cleared");
        assert!(before.history.events.is_empty(), "snapshot events must be cleared");
    }

    #[test]
    fn undrawn_place_is_refused_with_nearest_spot() {
        let lib = library();
        let scenario = lib.scenario("quest1-spring").expect("quest1-spring");
        let map = Map::new(lib.content.place(&scenario.state), MODEL).expect("map");
        // Ground covers only a small 10x10 m patch at origin, so the spring is undrawn.
        let small_ground = {
            let corner = |index: usize, bit: usize| if index >> bit & 1 == 1 { 0.5_f32 } else { -0.5 };
            let corners = (0..8).flat_map(|index| [0, 1, 2].map(|bit| corner(index, bit)));
            let sides: [[u16; 4]; 6] = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]];
            let triangles = sides.iter().flat_map(|[a, b, c, d]| [a, b, c, a, c, d]);
            let mut bytes: Vec<u8> = corners.flat_map(f32::to_le_bytes).collect();
            bytes.extend(triangles.flat_map(|index| index.to_le_bytes()));
            let file = r#"{
                "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
                "nodes": [{"name": "landing_ground_0", "mesh": 0, "translation": [0, -0.0005, 0], "scale": [10, 0.001, 10]}],
                "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
                "accessors": [
                    {"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3", "min": [-0.5, -0.5, -0.5], "max": [0.5, 0.5, 0.5]},
                    {"bufferView": 1, "componentType": 5123, "count": 36, "type": "SCALAR"}
                ],
                "bufferViews": [
                    {"buffer": 0, "byteOffset": 0, "byteLength": 96},
                    {"buffer": 0, "byteOffset": 96, "byteLength": 72}
                ],
                "buffers": [{"uri": "box.bin", "byteLength": 168}]
            }"#;
            let model = Asset::from_slice_with(file.as_bytes(), |_| Ok::<_, String>(bytes.clone())).expect("model");
            let empty = std::collections::BTreeMap::new();
            Ground::new(&model, &empty, &empty).expect("ground")
        };
        let err = crate::moment::check_drawn(&scenario.state, &lib.content, &map, &small_ground)
            .expect_err("spring must be refused as undrawn");
        assert!(err.contains("undrawn"), "{err}");
    }
}
