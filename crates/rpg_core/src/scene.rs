//! Scenes: who says what, what the player picks, and what changes.

use crate::condition::Condition;
use crate::{Carried, Content, Event, Order, Playing, State};

/// Something that plays once, when its conditions are true.
#[derive(Clone, Debug)]
pub(crate) struct Scene {
    pub(crate) id: String,
    /// The file it came from, for error messages.
    pub(crate) file: String,
    pub(crate) when: Vec<Condition>,
    /// Whether the boy has to stay where he is.
    pub(crate) holds: bool,
    pub(crate) beats: Vec<Beat>,
}

/// One step of a scene. Lines, choices and pauses take time and have an id.
/// The rest happen at once.
#[derive(Clone, Debug)]
pub(crate) enum Beat {
    Line(Line),
    Choice(Choice),
    /// He has to stand still, with the scene's conditions true, for this long.
    HoldStill {
        id: String,
        ticks: u32,
    },
    Quest {
        quest: String,
        step: String,
    },
    Remember(String),
    Give(String),
    Take(String),
    Order {
        who: String,
        order: Order,
    },
    /// Carry on from another beat. This is how branches rejoin.
    Jump(usize),
}

/// One spoken line.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Line {
    /// The id in the story, which is also the name of the recorded voice.
    pub id: String,
    /// Who says it.
    pub who: String,
    /// The words.
    pub says: String,
    /// How to say it. Never spoken.
    pub how: Option<String>,
    /// How long it takes.
    pub(crate) ticks: u32,
}

/// The player has to look at one of these and press the button.
#[derive(Clone, Debug)]
pub(crate) struct Choice {
    pub(crate) id: String,
    pub(crate) prompt: String,
    /// The things that pick each option, and the beat it starts at.
    pub(crate) options: Vec<(Vec<String>, usize)>,
}

impl Choice {
    /// Everything that can be picked.
    pub(crate) fn things(&self) -> impl Iterator<Item = &str> {
        self.options.iter().flat_map(|(look, _)| look).map(String::as_str)
    }
}

impl Beat {
    /// The id, for beats that take time.
    pub(crate) fn id(&self) -> Option<&str> {
        match self {
            Self::Line(line) => Some(&line.id),
            Self::Choice(choice) => Some(&choice.id),
            Self::HoldStill { id, .. } => Some(id),
            _ => None,
        }
    }

    /// How long it lasts by itself. A choice lasts until the player picks.
    pub(crate) fn ticks(&self) -> u32 {
        match self {
            Self::Line(line) => line.ticks,
            Self::HoldStill { ticks, .. } => *ticks,
            _ => 0,
        }
    }
}

impl Scene {
    /// Where the beat with this id is.
    pub(crate) fn find(&self, id: &str) -> Option<usize> {
        self.beats.iter().position(|beat| beat.id() == Some(id))
    }

    fn is_wanted(&self, state: &State, content: &Content) -> bool {
        self.when.iter().all(|condition| condition.holds(state, content))
    }

    /// Whether everything in it happens at once, so that it can run while
    /// somebody else is talking.
    fn is_instant(&self) -> bool {
        self.beats.iter().all(|beat| beat.id().is_none())
    }
}

impl State {
    /// The scene that is playing, and the beat it is on.
    pub(crate) fn now_playing<'a>(&self, content: &'a Content) -> Option<(&'a Scene, usize)> {
        let playing = self.scene.as_ref()?;
        let scene = content.scene(&playing.scene)?;

        Some((scene, scene.find(&playing.at)?))
    }

    /// The choice the player has to make now.
    pub(crate) fn choice<'a>(&self, content: &'a Content) -> Option<&'a Choice> {
        let (scene, at) = self.now_playing(content)?;

        match &scene.beats[at] {
            Beat::Choice(choice) => Some(choice),
            _ => None,
        }
    }

    /// Whether a scene is keeping the boy where he is.
    #[must_use]
    pub fn is_held(&self, content: &Content) -> bool {
        self.now_playing(content)
            .is_some_and(|(scene, at)| scene.holds && !matches!(scene.beats[at], Beat::HoldStill { .. }))
    }

    /// Moves the current scene on, then starts any whose time has come.
    pub(crate) fn play_scenes(&mut self, content: &Content, events: &mut Vec<Event>) {
        self.continue_scene(content, events);

        for scene in &content.scenes {
            // One voice at a time. A scene that has to wait starts when the
            // talking stops, if its conditions are still true.
            let is_waiting = self.scene.is_some() && !scene.is_instant();

            if is_waiting || self.scenes_done.contains(&scene.id) || !scene.is_wanted(self, content) {
                continue;
            }

            events.push(Event::SceneStarted { scene: scene.id.clone() });

            if scene.holds {
                self.hero_mut().going = None;
            }

            self.run_scene(scene, 0, events);
        }
    }

    fn continue_scene(&mut self, content: &Content, events: &mut Vec<Event>) {
        let Some((scene, at)) = self.now_playing(content) else {
            return;
        };

        let beat = &scene.beats[at];
        let is_moving = self.hero().going.is_some();

        if matches!(beat, Beat::HoldStill { .. }) && !scene.is_wanted(self, content) {
            self.scene = None;
            events.push(Event::SceneBroken { scene: scene.id.clone() });
            return;
        }

        let Some(playing) = &mut self.scene else {
            return;
        };

        match beat {
            Beat::Choice(_) => return,
            Beat::HoldStill { ticks, .. } if is_moving => playing.ticks_left = *ticks,
            _ => playing.ticks_left = playing.ticks_left.saturating_sub(1),
        }

        if playing.ticks_left == 0 {
            self.run_scene(scene, at + 1, events);
        }
    }

    /// Plays a scene from one of its beats up to the next that takes time, or
    /// to the end.
    pub(crate) fn run_scene(&mut self, scene: &Scene, from: usize, events: &mut Vec<Event>) {
        let mut next = from;

        while let Some(beat) = scene.beats.get(next) {
            if let Some(id) = beat.id() {
                self.scene = Some(Playing {
                    scene: scene.id.clone(),
                    at: id.to_owned(),
                    ticks_left: beat.ticks(),
                    hurry: false,
                });
                events.extend(announce(beat));
                return;
            }

            next = if let Beat::Jump(to) = beat { *to } else { next + 1 };
            self.do_beat(beat, events);
        }

        // An instant scene can end while another is still being spoken.
        if self.scene.as_ref().is_some_and(|playing| playing.scene == scene.id) {
            self.scene = None;
        }

        self.scenes_done.insert(scene.id.clone());
        events.push(Event::SceneEnded { scene: scene.id.clone() });
    }

    /// Does one of the beats that happen at once.
    fn do_beat(&mut self, beat: &Beat, events: &mut Vec<Event>) {
        match beat {
            Beat::Quest { quest, step } => {
                self.quests.insert(quest.clone(), step.clone());
                events.push(Event::QuestStep { quest: quest.clone(), step: step.clone() });
            }
            Beat::Remember(flag) => {
                self.flags.insert(flag.clone());
                events.push(Event::Remembered { flag: flag.clone() });
            }
            Beat::Give(item) => {
                self.hero_mut().carrying.push(Carried { item: item.clone(), plant: None });
                events.push(Event::Gained { item: item.clone() });
            }
            Beat::Take(item) => {
                self.hero_mut().carrying.retain(|carried| carried.item != *item);
                events.push(Event::Lost { item: item.clone() });
            }
            Beat::Order { who, order } => self.give_order(who, order, events),
            Beat::Line(_) | Beat::Choice(_) | Beat::HoldStill { .. } | Beat::Jump(_) => {}
        }
    }

    /// A scenario may leave people out, and then nobody hears the order.
    fn give_order(&mut self, who: &str, order: &Order, events: &mut Vec<Event>) {
        let Some(person) = self.cast.get_mut(who) else {
            return;
        };

        person.going = None;
        person.order = Some(order.clone());
        events.push(Event::Ordered { who: who.to_owned(), doing: order.doing.clone(), why: order.why.clone() });
    }
}

/// What the player hears or sees when a beat begins.
fn announce(beat: &Beat) -> Option<Event> {
    match beat {
        Beat::Line(line) => Some(Event::Said { line: line.id.clone(), who: line.who.clone() }),
        Beat::Choice(choice) => Some(Event::ChoiceOffered {
            choice: choice.id.clone(),
            prompt: choice.prompt.clone(),
            options: choice.things().map(str::to_owned).collect(),
        }),
        _ => None,
    }
}
