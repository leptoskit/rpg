//! A window on the scene, with a camera you can fly.

use std::collections::BTreeSet;

use leptoskit_game::glam::{EulerRot, Quat, Vec3};
use leptoskit_game::winit::dpi::PhysicalPosition;
use leptoskit_game::winit::event::{ElementState, KeyEvent, MouseButton, MouseScrollDelta, WindowEvent};
use leptoskit_game::winit::keyboard::{KeyCode, PhysicalKey};
use leptoskit_game::{
    Camera3d, CameraCut, CloseWindow, GameApp, GameWindow, Render3dSettings, RenderStats, Stage, Time, Transform3d,
    World,
};
use leptoskit_native::Element;
use leptoskit_native::components::{Text, View};

use crate::Size;
use crate::look::{Camera, Look};
use crate::stage::{self, Switches};

/// Metres a second to begin with: an easy walk.
const WALK: f32 = 1.4;

/// How much faster Shift is.
const RUN: f32 = 4.0;

/// How quickly it starts and stops. After one part in this of a second, most
/// of the way.
const GRIP: f32 = 10.0;

/// The keys that jump to a camera, in the order of look.json.
const JUMPS: [KeyCode; 9] = [
    KeyCode::Digit1,
    KeyCode::Digit2,
    KeyCode::Digit3,
    KeyCode::Digit4,
    KeyCode::Digit5,
    KeyCode::Digit6,
    KeyCode::Digit7,
    KeyCode::Digit8,
    KeyCode::Digit9,
];

/// `rpg-look open`.
pub(crate) fn open(mut look: Look, camera: &str, size: Size) -> Result<(), String> {
    // The game's window has no call for it, so the bed shows dry, and the list says so.
    if let Some(water) = &mut look.file.water {
        water.draw = None;
    }

    let cameras: Vec<_> = look.file.cameras.iter().map(|(name, camera)| (name.clone(), camera.clone())).collect();
    let start = look.camera(camera)?;
    let flight = Flight::new(camera, start);
    let settings = Choice { switches: Switches::ALL, help: true };

    let mut app = GameApp::new();
    let world = app.world_mut();
    let (models, files) = stage::load(&look)?;
    stage::fill(world, &look, &models, settings.switches)?;
    let _ = world.spawn(stage::eye(start));
    world.insert(flight);
    world.insert(settings);
    stage::report(&look, &files)?;
    app.add_fn(Stage::Update, "fly", fly);

    let help = help(&cameras);
    GameWindow::new(app)
        .title(format!("ENGINE, the game: {}", stage::name(&look.folder)))
        .size(size.width.into(), size.height.into())
        .hud(move |world| hud(world, &help))
        .on_event(move |world, event| answer(world, event, &look, &cameras))
        .run()
        .map_err(|error| error.to_string())
}

/// What is switched on.
#[derive(Debug, Clone, Copy)]
struct Choice {
    switches: Switches,
    help: bool,
}

/// Where the camera is and where it is going.
#[derive(Debug)]
struct Flight {
    /// The camera in look.json it was last put at.
    from: String,
    /// Whether it has moved since.
    moved: bool,
    eye: Vec3,
    /// Turned left from north, and up from level, in radians.
    yaw: f32,
    pitch: f32,
    /// From the top of the picture to the bottom, in radians.
    fov: f32,
    velocity: Vec3,
    /// Metres a second.
    speed: f32,
    held: BTreeSet<KeyCode>,
    /// Where the mouse was last, while its button is down.
    drag: Option<PhysicalPosition<f64>>,
    pointer: PhysicalPosition<f64>,
}

impl Flight {
    fn new(name: &str, camera: &Camera) -> Self {
        let mut flight = Self {
            from: String::new(),
            moved: false,
            eye: Vec3::ZERO,
            yaw: 0.0,
            pitch: 0.0,
            fov: 1.0,
            velocity: Vec3::ZERO,
            speed: WALK,
            held: BTreeSet::new(),
            drag: None,
            pointer: PhysicalPosition::default(),
        };
        flight.jump(name, camera);
        flight
    }

    /// Goes straight there, so that two cameras can be flicked between.
    fn jump(&mut self, name: &str, camera: &Camera) {
        name.clone_into(&mut self.from);
        self.eye = camera.eye.into();
        let ahead = (Vec3::from(camera.target) - self.eye).normalize();
        self.yaw = (-ahead.x).atan2(-ahead.z);
        self.pitch = ahead.y.asin();
        self.fov = camera.fov_degrees.to_radians();
        self.velocity = Vec3::ZERO;
        self.moved = false;
    }

    fn rotation(&self) -> Quat {
        Quat::from_euler(EulerRot::YXZ, self.yaw, self.pitch, 0.0)
    }

    /// Turns with the mouse, so that the scene follows at the pointer's speed.
    fn turn(&mut self, to: PhysicalPosition<f64>, window_height: u32) {
        self.pointer = to;
        let Some(from) = self.drag.replace(to) else { return };
        let angle = self.fov / window_height.max(1) as f32;
        let (from, to) = (from.cast::<f32>(), to.cast::<f32>());
        self.yaw += (from.x - to.x) * angle;
        self.pitch = (self.pitch + (from.y - to.y) * angle).clamp(-1.55, 1.55);
        self.moved = true;
    }

    /// Moves by the keys that are held.
    fn step(&mut self, seconds: f32) {
        let axis = |more: KeyCode, less: KeyCode| {
            f32::from(i8::from(self.held.contains(&more)) - i8::from(self.held.contains(&less)))
        };
        let ahead = Vec3::new(axis(KeyCode::KeyD, KeyCode::KeyA), 0.0, axis(KeyCode::KeyS, KeyCode::KeyW));
        let up = Vec3::Y * axis(KeyCode::KeyE, KeyCode::KeyQ);
        let running = self.held.contains(&KeyCode::ShiftLeft) || self.held.contains(&KeyCode::ShiftRight);
        let speed = if running { self.speed * RUN } else { self.speed };
        let wanted = (self.rotation() * ahead + up).normalize_or_zero() * speed;

        // The same at any frame rate.
        self.velocity = wanted + (self.velocity - wanted) * (-GRIP * seconds).exp();

        if self.velocity.length() > 1e-3 {
            self.eye += self.velocity * seconds;
            self.moved = true;
        }
    }

    /// The camera as an entry for look.json.
    fn entry(&self) -> String {
        let target = self.eye + self.rotation() * Vec3::NEG_Z * 5.0;
        let point = |at: Vec3| format!("[{:.3}, {:.3}, {:.3}]", at.x, at.y, at.z);
        format!(
            r#""eye": {}, "target": {}, "fov_degrees": {:.2}"#,
            point(self.eye),
            point(target),
            self.fov.to_degrees()
        )
    }
}

/// Puts the game's camera where the flight is.
fn fly(world: &mut World) {
    let seconds = world.get::<Time>().map_or(0.0, |time| time.unscaled_delta);
    let Some(flight) = world.get_mut::<Flight>() else { return };
    flight.step(seconds);
    let (eye, rotation, fov) = (flight.eye, flight.rotation(), flight.fov);
    world.for_each::<(&mut Transform3d, &mut Camera3d)>(|(place, camera)| {
        (place.translation, place.rotation, camera.fov_y) = (eye, rotation, fov);
    });
}

/// Answers the keyboard and the mouse.
fn answer(world: &mut World, event: &WindowEvent, look: &Look, cameras: &[(String, Camera)]) {
    let height = world.get::<RenderStats>().map_or(720, |stats| stats.surface.1);
    let Some(flight) = world.get_mut::<Flight>() else { return };

    match event {
        WindowEvent::CursorMoved { position, .. } if flight.drag.is_some() => flight.turn(*position, height),
        WindowEvent::CursorMoved { position, .. } => flight.pointer = *position,
        WindowEvent::MouseInput { state, button: MouseButton::Left | MouseButton::Right, .. } => {
            flight.drag = (*state == ElementState::Pressed).then_some(flight.pointer);
        }
        WindowEvent::MouseWheel { delta, .. } => {
            let notches = match delta {
                MouseScrollDelta::LineDelta(_, lines) => *lines,
                MouseScrollDelta::PixelDelta(pixels) => pixels.cast::<f32>().y / 40.0,
            };
            flight.speed = (flight.speed * 1.15_f32.powf(notches)).clamp(0.1, 40.0);
        }
        // Its keys may be let go where this window cannot see it.
        WindowEvent::Focused(false) => {
            flight.held.clear();
            flight.drag = None;
        }
        WindowEvent::KeyboardInput {
            event: KeyEvent { physical_key: PhysicalKey::Code(key), state, repeat, .. },
            ..
        } => match state {
            ElementState::Released => {
                flight.held.remove(key);
            }
            ElementState::Pressed if !repeat => {
                flight.held.insert(*key);
                press(world, *key, look, cameras);
            }
            ElementState::Pressed => {}
        },
        _ => {}
    }
}

/// Answers a key that does one thing when it goes down.
fn press(world: &mut World, key: KeyCode, look: &Look, cameras: &[(String, Camera)]) {
    let jump = JUMPS.iter().position(|jump| *jump == key).and_then(|index| cameras.get(index));

    if let (Some((name, camera)), Some(flight)) = (jump, world.get_mut::<Flight>()) {
        flight.jump(name, camera);
        world.insert(CameraCut);
    }

    let Some(choice) = world.get_mut::<Choice>() else { return };

    match key {
        KeyCode::KeyC => choice.switches.shadows = !choice.switches.shadows,
        KeyCode::KeyP => choice.switches.post = !choice.switches.post,
        KeyCode::KeyL => choice.switches.local_exposure = !choice.switches.local_exposure,
        KeyCode::KeyH => choice.help = !choice.help,
        KeyCode::Escape => return world.insert(CloseWindow),
        KeyCode::KeyV => {
            if let Some(flight) = world.get::<Flight>() {
                println!("{}", flight.entry());
            }
            return;
        }
        _ => return,
    }

    let switches = choice.switches;
    // The curve's name was checked before the window opened.
    if let Ok(settings) = stage::settings(look, switches) {
        println!("{}", stage::contacts(look, switches).1);
        world.insert::<Render3dSettings>(settings);
    }
}

fn help(cameras: &[(String, Camera)]) -> Vec<String> {
    let mut lines = vec![
        "WASD  move      Q E  down, up      Shift  faster".to_owned(),
        "Drag  look      Scroll  change speed".to_owned(),
    ];
    let jumps: Vec<_> = (1..=JUMPS.len()).zip(cameras).map(|(key, (name, _))| format!("{key}  {name}")).collect();
    lines.push(jumps.join("      "));
    lines.push("C  shadows      P  post-processing      L  local exposure".to_owned());
    lines.push("V  print this view      H  hide this      Esc  quit".to_owned());
    lines
}

/// Where you are and what it costs, over the keys.
fn hud(world: &World, help: &[String]) -> Element {
    let screen = View().class("w-full h-full");
    let (Some(flight), Some(choice)) = (world.get::<Flight>(), world.get::<Choice>()) else { return screen };

    if !choice.help {
        return screen;
    }

    let stats = world.get::<RenderStats>().copied().unwrap_or_default();
    let gpu = stats.gpu.map_or_else(|| "?".to_owned(), |time| format!("{:.0}", time.duration.as_secs_f64() * 1000.0));
    let on = |on| if on { "on" } else { "OFF" };
    let place = if flight.moved { format!("from {}", flight.from) } else { flight.from.clone() };
    let mut lines = vec![
        format!("ENGINE  {place}   {:.1} m/s", flight.speed),
        format!("GPU {gpu} ms   {}k triangles   {}x{}", stats.triangles / 1000, stats.picture.0, stats.picture.1),
        format!(
            "Shadows {}   Post-processing {}   Local exposure {}",
            on(choice.switches.shadows),
            on(choice.switches.post),
            on(choice.switches.local_exposure)
        ),
        String::new(),
    ];
    lines.extend_from_slice(help);
    let panel =
        lines.into_iter().fold(View().class("absolute left-4 bottom-4 p-2 bg-black/60 flex-col"), |panel, line| {
            panel.child(Text(line).class("h-6 text-white text-sm"))
        });
    screen.child(panel)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn camera(eye: [f32; 3], target: [f32; 3]) -> Camera {
        Camera { eye, target, fov_degrees: 40.0, target_image: None, cycles_image: None }
    }

    #[test]
    fn a_jump_looks_where_the_camera_does() {
        for target in [[0.0, 1.0, -6.0], [4.0, 0.2, 3.0], [-2.0, 5.0, 0.0]] {
            let camera = camera([0.0, 1.0, 0.0], target);
            let flight = Flight::new("wide", &camera);
            let expected = stage::eye(&camera).0.rotation * Vec3::NEG_Z;
            assert!((flight.rotation() * Vec3::NEG_Z).abs_diff_eq(expected, 1e-4), "{target:?}");
        }
    }

    #[test]
    fn it_goes_as_far_at_any_frame_rate() {
        let distance = |frames: u16| {
            let mut flight = Flight::new("wide", &camera([0.0; 3], [0.0, 0.0, -1.0]));
            flight.held.insert(KeyCode::KeyW);

            for _ in 0..frames {
                flight.step(2.0 / f32::from(frames));
            }

            -flight.eye.z
        };
        let (slow, fast) = (distance(60), distance(480));
        assert!((slow / fast - 1.0).abs() < 0.02, "{slow} m and {fast} m");
        // Two seconds at a walk, less a tenth of a second to get going.
        assert!((fast - WALK * 1.9).abs() < 0.02, "{fast} m");
    }

    #[test]
    fn the_mouse_turns_it_only_while_its_button_is_down() {
        let device_id = leptoskit_game::winit::event::DeviceId::dummy();
        let look = Look::parse(std::path::Path::new(""), stage::tests::LIGHT).expect("it is whole");
        let mut world = World::new();
        world.insert(Flight::new("wide", &camera([0.0; 3], [0.0, 0.0, -1.0])));
        let mut yaw_after = |event| {
            answer(&mut world, &event, &look, &[]);
            world.get::<Flight>().expect("it is there").yaw
        };
        let to = |x| WindowEvent::CursorMoved { device_id, position: PhysicalPosition::new(x, 0.0) };
        let button = |state| WindowEvent::MouseInput { device_id, state, button: MouseButton::Left };

        assert_eq!(yaw_after(to(500.0)), 0.0);
        assert_eq!(yaw_after(button(ElementState::Pressed)), 0.0);
        let turned = yaw_after(to(600.0));
        assert!(turned < -0.05, "dragging right looks right");
        assert_eq!(yaw_after(button(ElementState::Released)), turned);
        assert_eq!(yaw_after(to(900.0)), turned);
    }

    #[test]
    fn dragging_across_the_window_turns_by_what_it_shows() {
        let mut flight = Flight::new("wide", &camera([0.0; 3], [0.0, 0.0, -1.0]));
        flight.drag = Some(PhysicalPosition::new(0.0, 0.0));
        flight.turn(PhysicalPosition::new(0.0, 720.0), 720);
        assert!((flight.pitch.to_degrees() + 40.0).abs() < 1e-3);
        flight.turn(PhysicalPosition::new(0.0, 7200.0), 720);
        assert!(flight.pitch > -std::f32::consts::FRAC_PI_2, "it never tips over");
    }
}
