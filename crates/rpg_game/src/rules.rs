//! The rules, and whoever is playing by them. `rpg_core` is the truth: this
//! asks it for one tick at a time, and the rest of the game only reads it.

use rpg_core::autoplay::Player;
use rpg_core::{Action, Content, Event, Going, HERO, Heading, Highlight, Pace, Recording, Scenario, View};

use crate::camera::Camera;
use crate::ground::Ground;
use crate::hands::{Does, Hands};
use crate::map::Map;

/// How far the way he goes has to change before the rules hear of it, as a
/// cosine. It is about a degree, and keeps a recording short.
const SAME_WAY: f64 = 0.9998;

/// The same for the way he looks, about three degrees.
const SAME_LOOK: f64 = 0.9986;

/// Who decides what he does.
pub(crate) enum Who {
    /// Somebody at the window.
    Hands,
    /// The automatic player.
    Player(Player),
    /// Whoever it was, once more.
    Recording(Recording),
}

pub(crate) struct Rules {
    pub(crate) content: Content,
    pub(crate) scenario: Scenario,
    /// Everything about the last tick.
    pub(crate) view: View,
    pub(crate) who: Who,
    /// Which of the things to do to what is in reach.
    pub(crate) picked: usize,
    /// What he was last refused, and why.
    pub(crate) refused: Option<String>,
}

impl Rules {
    pub(crate) fn new(content: Content, scenario: Scenario, who: Who) -> Self {
        let view = scenario.state.view(&content);
        Self { content, scenario, view, who, picked: 0, refused: None }
    }

    /// Whether whoever plays has nothing left to do, unless that is somebody at the window. The rules then stop.
    pub(crate) fn is_over(&self) -> bool {
        match &self.who {
            Who::Hands => false,
            Who::Player(_) => Player::is_finished(&self.scenario.state),
            Who::Recording(recording) => self.scenario.state.tick >= recording.until_tick,
        }
    }

    /// Moves on by one tick.
    pub(crate) fn step(&mut self, hands: &mut Hands, camera: &Camera, map: &Map, ground: &Ground) -> Vec<Event> {
        if self.is_over() {
            return Vec::new();
        }

        let action = match &self.who {
            Who::Player(player) => player.decide(&self.scenario.state, &self.content),
            Who::Recording(recording) => {
                let now = self.scenario.state.tick;
                recording.actions.iter().find(|recorded| recorded.tick == now).map(|recorded| recorded.action.clone())
            }
            Who::Hands => self.by_hand(hands, camera, map, ground),
        };
        let events = self.scenario.step(&self.content, action.as_ref());
        if matches!(self.who, Who::Hands)
            && events.iter().any(|e| matches!(e, Event::Began { .. }))
            && self.scenario.state.pressing.as_ref().is_some_and(|p| p.approach.is_some())
        {
            hands.begin_approach();
        }
        self.view = self.scenario.state.view(&self.content);
        self.picked = self.picked.min(self.view.prompts.len().saturating_sub(1));

        for event in &events {
            if let Event::Refused { action, why } = event {
                self.refused = Some(format!("{action}: {why}"));
            }
        }

        events
    }

    /// One thing the player does this tick. What he does with his hands comes before where he goes.
    fn by_hand(&mut self, hands: &mut Hands, camera: &Camera, map: &Map, ground: &Ground) -> Option<Action> {
        let pressing = self.scenario.state.pressing.as_ref();
        let approaching = pressing.is_some_and(|p| p.approach.is_some());

        if pressing.is_some() && !approaching && !hands.holds(Does::Touch) {
            return Some(Action::Release);
        }

        let has_list =
            self.view.scene.as_ref().is_some_and(|scene| scene.options.iter().any(|one| one.words.is_some()));
        let count = self.view.prompts.len();
        let action = hands.take(|does| match does {
            Does::Touch => self.touch(),
            Does::PutDown => Some(Action::Put),
            Does::Next => Some(Action::Next),
            Does::Up if has_list => Some(Action::Choose(Highlight::Up)),
            Does::Down if has_list => Some(Action::Choose(Highlight::Down)),
            Does::Pick(line) if has_list => Some(Action::Choose(Highlight::Number(line))),
            _ => None,
        });

        if action.is_some() {
            return action;
        }

        let picked = hands.take(|does| match does {
            Does::Up if count > 1 => Some((self.picked + count - 1) % count),
            Does::Down if count > 1 => Some((self.picked + 1) % count),
            Does::Pick(line) if line <= count => Some(line - 1),
            _ => None,
        });
        self.picked = picked.unwrap_or(self.picked);

        // Everything else that was pressed has no use now.
        hands.settle();
        self.go(hands, camera, map, ground, approaching)
            .or_else(|| if pressing.is_some() { None } else { self.look(camera, map) })
    }

    fn touch(&self) -> Option<Action> {
        // With a list open there is one thing to do, and it has no verb.
        if self.view.scene.as_ref().is_some_and(|scene| !scene.options.is_empty()) {
            return (!self.view.prompts.is_empty()).then_some(Action::Use(None));
        }

        let prompt = self.view.prompts.get(self.picked)?;
        let id = Some(prompt.id.clone());
        Some(if prompt.hold_ticks > 0 { Action::Hold(id) } else { Action::Use(id) })
    }

    /// Sets off, turns or stops, if that is not what he does already.
    fn go(&self, hands: &mut Hands, camera: &Camera, map: &Map, ground: &Ground, approaching: bool) -> Option<Action> {
        let hero = self.scenario.state.cast.get(HERO)?;
        let going = hero.going.as_ref();
        let way = if camera.is_free { leptoskit_game::glam::Vec2::ZERO } else { hands.movement() };

        if way.length() < 0.05 {
            return going.filter(|_| !approaching).map(|_| Action::Stop);
        }

        if !self.view.free {
            return None;
        }

        let to = level(map.heading(camera.level(way.normalize())))?;
        // The village map continues beyond the last modelled ground. Leave
        // room for his next footfall and let him turn back from the edge.
        if ground.floor(map.point(hero.at.along(to, 0.4))).is_none() {
            return going.map(|_| Action::Stop);
        }
        let pace = if hands.holds(Does::Run) { Pace::Run } else { Pace::Walk };
        let is_same = going.is_some_and(|going| {
            going.pace == pace && matches!(going.heading, Heading::Direction(now) if agree(now, to) > SAME_WAY)
        });
        (!is_same).then_some(Action::Go(Going { heading: Heading::Direction(to), pace }))
    }

    /// While he stands, he looks where the player turns the camera. It is how he picks out what is around him.
    fn look(&self, camera: &Camera, map: &Map) -> Option<Action> {
        let hero = self.scenario.state.cast.get(HERO)?;

        if !camera.is_turning() || camera.is_free || hero.going.is_some() {
            return None;
        }

        // The camera looks down at his back. His own eyes are level until it looks up.
        let ahead = camera.ahead();
        let to = map.heading(ahead.with_y(ahead.y.max(0.0)).normalize_or(ahead));
        (agree(hero.facing, to) < SAME_LOOK).then_some(Action::Look(Heading::Direction(to)))
    }
}

fn level(to: rpg_core::Vec3) -> Option<rpg_core::Vec3> {
    rpg_core::Vec3::default().direction_to(to)
}

fn agree(one: rpg_core::Vec3, other: rpg_core::Vec3) -> f64 {
    one.x * other.x + one.y * other.y + one.z * other.z
}
