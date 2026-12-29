//! What the player's hands are on: one table of what every key and button does.
//!
//! A new way to play is new rows here. Nothing past this file knows what a key is.

use gilrs::{Axis, Button, EventType, Gilrs};
use leptoskit_game::glam::Vec2;
use leptoskit_game::winit::dpi::PhysicalPosition;
use leptoskit_game::winit::event::{ElementState, KeyEvent, MouseButton, WindowEvent};
use leptoskit_game::winit::keyboard::{KeyCode, PhysicalKey};

/// What a key or button is for.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Does {
    Ahead,
    Back,
    Left,
    Right,
    /// While it is held.
    Run,
    /// Do what the words by the thing say. For some it has to be held.
    Touch,
    PutDown,
    /// Hurry past the line that is being spoken.
    Next,
    /// Another line of a list, or another thing to do to what is in reach.
    Up,
    Down,
    /// This line of a list, from 1.
    Pick(usize),
    /// Show or hide what is going on underneath.
    Panel,
    /// Leave the boy, and fly.
    Free,
    /// Up and down, while flying.
    Rise,
    Sink,
    Quit,
}

/// Where a press comes from.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Input {
    Key(KeyCode),
    Mouse(MouseButton),
    Pad(Button),
}

use Does::{Ahead, Back, Down, Free, Left, Next, Panel, Pick, PutDown, Quit, Right, Rise, Run, Sink, Touch, Up};
use Input::{Key, Mouse, Pad};

/// Everything the player can press. The names of the buttons are gilrs's: on an Xbox controller `South` is A, `East` is
/// B, `North` is Y, `Select` is View, and the second triggers are LT and RT. The sticks are in [`Hands::poll`].
pub(crate) const TABLE: [(Input, Does); 34] = [
    (Key(KeyCode::KeyW), Ahead),
    (Key(KeyCode::KeyS), Back),
    (Key(KeyCode::KeyA), Left),
    (Key(KeyCode::KeyD), Right),
    (Key(KeyCode::ShiftLeft), Run),
    (Key(KeyCode::ShiftRight), Run),
    (Pad(Button::RightTrigger2), Run),
    (Key(KeyCode::KeyE), Touch),
    (Mouse(MouseButton::Left), Touch),
    (Pad(Button::South), Touch),
    (Key(KeyCode::KeyQ), PutDown),
    (Pad(Button::East), PutDown),
    (Key(KeyCode::Space), Next),
    (Pad(Button::North), Next),
    (Key(KeyCode::ArrowUp), Up),
    (Pad(Button::DPadUp), Up),
    (Key(KeyCode::ArrowDown), Down),
    (Pad(Button::DPadDown), Down),
    (Key(KeyCode::Digit1), Pick(1)),
    (Key(KeyCode::Digit2), Pick(2)),
    (Key(KeyCode::Digit3), Pick(3)),
    (Key(KeyCode::Digit4), Pick(4)),
    (Key(KeyCode::Digit5), Pick(5)),
    (Key(KeyCode::Digit6), Pick(6)),
    (Key(KeyCode::Tab), Panel),
    (Pad(Button::Select), Panel),
    (Key(KeyCode::KeyC), Free),
    (Pad(Button::RightThumb), Free),
    (Key(KeyCode::KeyR), Rise),
    (Pad(Button::RightTrigger), Rise),
    (Key(KeyCode::KeyF), Sink),
    (Pad(Button::LeftTrigger), Sink),
    (Key(KeyCode::Escape), Quit),
    (Pad(Button::Start), Quit),
];

/// The keys, in a line, for whoever has the window open.
pub(crate) const HELP: &str =
    "WASD walk   Shift run   Mouse look   E touch   Q put down   Space next   Tab panel   C fly   Esc quit";

/// How far the whole width of the window turns him, in radians.
const ACROSS: f32 = std::f32::consts::PI;

/// How fast a stick turns him, in radians a second.
const STICK_TURNS: f32 = 2.4;

/// How far a stick has to go before it counts.
const SLACK: f32 = 0.16;

/// What is held, and what has happened since the rules last asked.
#[derive(Debug, Default)]
pub(crate) struct Hands {
    down: Vec<Input>,
    pressed: Vec<Does>,
    /// Radians to turn, left and up.
    turned: Vec2,
    sticks: [Vec2; 2],
    pointer: Option<PhysicalPosition<f64>>,
}

impl Hands {
    pub(crate) fn holds(&self, does: Does) -> bool {
        TABLE.iter().any(|(from, for_what)| *for_what == does && self.down.contains(from))
    }

    fn set(&mut self, from: Input, is_down: bool) {
        let was_down = self.down.contains(&from);

        if was_down == is_down {
            return;
        }

        if is_down {
            self.down.push(from);
            self.pressed.extend(TABLE.iter().find(|(row, _)| *row == from).map(|(_, does)| *does));
        } else {
            self.down.retain(|held| *held != from);
        }
    }

    /// Follows the window. `width` is in pixels.
    pub(crate) fn follow(&mut self, event: &WindowEvent, width: u32) {
        match event {
            WindowEvent::KeyboardInput {
                event: KeyEvent { physical_key: PhysicalKey::Code(key), state, .. }, ..
            } => self.set(Key(*key), *state == ElementState::Pressed),
            WindowEvent::MouseInput { state, button, .. } => self.set(Mouse(*button), *state == ElementState::Pressed),
            WindowEvent::CursorMoved { position, .. } => {
                if let Some(from) = self.pointer.replace(*position) {
                    let (from, to) = (from.cast::<f32>(), position.cast::<f32>());
                    self.turned += Vec2::new(from.x - to.x, from.y - to.y) * ACROSS / width.max(1) as f32;
                }
            }
            // It comes back somewhere else, and he should not spin round.
            WindowEvent::CursorLeft { .. } => self.pointer = None,
            // Keys can be let go where this window cannot see it.
            WindowEvent::Focused(false) => self.down.clear(),
            _ => {}
        }
    }

    /// Reads the controllers.
    pub(crate) fn poll(&mut self, pads: &mut Gilrs) {
        while let Some(event) = pads.next_event() {
            match event.event {
                EventType::ButtonPressed(button, _) => self.set(Pad(button), true),
                EventType::ButtonReleased(button, _) => self.set(Pad(button), false),
                EventType::AxisChanged(axis, value, _) => match axis {
                    Axis::LeftStickX => self.sticks[0].x = value,
                    Axis::LeftStickY => self.sticks[0].y = value,
                    Axis::RightStickX => self.sticks[1].x = value,
                    Axis::RightStickY => self.sticks[1].y = value,
                    _ => {}
                },
                EventType::Disconnected => *self = Self::default(),
                _ => {}
            }
        }
    }

    /// Which way to go, right and ahead, no longer than 1.
    pub(crate) fn way(&self) -> Vec2 {
        let axis = |more, less| f32::from(i8::from(self.holds(more)) - i8::from(self.holds(less)));
        let keys = Vec2::new(axis(Right, Left), axis(Ahead, Back));
        (keys + eased(self.sticks[0])).clamp_length_max(1.0)
    }

    /// How far to turn, left and up, in radians, for a step of `seconds`.
    pub(crate) fn take_turn(&mut self, seconds: f32) -> Vec2 {
        let stick = eased(self.sticks[1]) * Vec2::new(-1.0, 1.0) * STICK_TURNS * seconds;
        std::mem::take(&mut self.turned) + stick
    }

    /// The first thing pressed that `wanted` has a use for. It is then dealt with.
    pub(crate) fn take<T>(&mut self, wanted: impl Fn(Does) -> Option<T>) -> Option<T> {
        let (at, found) = self.pressed.iter().enumerate().find_map(|(at, does)| Some((at, wanted(*does)?)))?;
        self.pressed.remove(at);
        Some(found)
    }

    /// Forgets what was pressed and has no use now, so that it does not happen later.
    pub(crate) fn settle(&mut self) {
        self.pressed.clear();
    }

    #[cfg(test)]
    pub(crate) fn press(&mut self, key: KeyCode, is_down: bool) {
        self.set(Key(key), is_down);
    }
}

/// A stick without its slack, finer near the middle.
fn eased(stick: Vec2) -> Vec2 {
    let far = ((stick.length() - SLACK) / (1.0 - SLACK)).clamp(0.0, 1.0);
    stick.normalize_or_zero() * far * far.sqrt()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nothing_is_in_the_table_twice() {
        for (index, (from, _)) in TABLE.iter().enumerate() {
            assert!(TABLE[index + 1..].iter().all(|(other, _)| other != from), "{from:?}");
        }
    }

    #[test]
    fn a_key_is_held_until_it_is_let_go() {
        let mut hands = Hands::default();
        hands.press(KeyCode::KeyE, true);
        // The keyboard says it again while it is down.
        hands.press(KeyCode::KeyE, true);
        assert!(hands.holds(Touch));
        assert_eq!(hands.take(|does| (does == Touch).then_some(1)), Some(1));
        assert_eq!(hands.take(|does| (does == Touch).then_some(1)), None);
        assert!(hands.holds(Touch));
        hands.press(KeyCode::KeyE, false);
        assert!(!hands.holds(Touch));
    }

    #[test]
    fn two_keys_go_no_faster_than_one() {
        let mut hands = Hands::default();
        hands.press(KeyCode::KeyW, true);
        assert_eq!(hands.way(), Vec2::Y);
        hands.press(KeyCode::KeyD, true);
        assert!((hands.way().length() - 1.0).abs() < 1e-6);
        hands.press(KeyCode::KeyS, true);
        assert_eq!(hands.way(), Vec2::X);
    }

    #[test]
    fn a_stick_at_rest_does_nothing() {
        assert_eq!(eased(Vec2::new(0.1, -0.1)), Vec2::ZERO);
        assert!((eased(Vec2::Y) - Vec2::Y).length() < 1e-6);
    }
}
