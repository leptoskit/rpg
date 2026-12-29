//! Scenes: who says what, what the player picks, and what changes.

use crate::condition::Condition;
use crate::{Carried, Character, Content, Event, Order, Playing, Prompt, State, TimeOfDay};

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

/// One step of a scene. Lines, choices and waits take time and have an id. The
/// rest happen at once, and a [`crate::verb::Verb`] can do those too.
#[derive(Clone, Debug)]
pub(crate) enum Beat {
    Line(Line),
    Choice(Choice),
    Wait(Wait),
    Quest {
        quest: String,
        step: String,
    },
    Remember(String),
    Give(String),
    Take(String),
    Order {
        who: String,
        /// Where they come in, if they are not here yet.
        enters: Option<String>,
        order: Order,
    },
    /// Something is different now.
    Becomes {
        on: String,
        is: String,
    },
    /// There is a sound to hear, and somewhere to look for it.
    Hear {
        from: String,
        sound: String,
    },
    Light(TimeOfDay),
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

/// The player has to pick one, for as long as it takes.
#[derive(Clone, Debug)]
pub(crate) struct Choice {
    pub(crate) id: String,
    /// The words by the button, or above the list.
    pub(crate) prompt: String,
    pub(crate) options: Vec<Pick>,
}

/// One option of a choice.
#[derive(Clone, Debug)]
pub(crate) struct Pick {
    /// Looking at any of these picks it. An option in words has its own id here.
    pub(crate) ids: Vec<String>,
    /// What it says in the list. `None` when he picks by looking.
    pub(crate) words: Option<String>,
    /// The beat it starts at.
    pub(crate) first: usize,
}

/// Nothing more is said until the world is a certain way.
///
/// This one beat is a pause, a held button, a turned head, a slow walker and a
/// boy who has to stand still, depending on what it waits for.
#[derive(Clone, Debug)]
pub(crate) struct Wait {
    pub(crate) id: String,
    pub(crate) until: Vec<Condition>,
    /// How long it has to stay that way.
    pub(crate) ticks: u32,
    /// Whether he can walk, even in a scene that holds him.
    pub(crate) free: bool,
}

impl Choice {
    /// Everything that can be picked.
    pub(crate) fn ids(&self) -> impl Iterator<Item = &str> {
        self.options.iter().flat_map(|option| &option.ids).map(String::as_str)
    }

    /// Whether it is a list of words, and not things to look at.
    pub(crate) fn is_a_list(&self) -> bool {
        self.options.iter().any(|option| option.words.is_some())
    }
}

impl Beat {
    /// The ids of options that are only words. Those to look at are the map's.
    pub(crate) fn options_in_words(&self) -> Vec<&str> {
        match self {
            Self::Choice(choice) if choice.is_a_list() => choice.ids().collect(),
            _ => Vec::new(),
        }
    }

    /// The id, for beats that take time.
    pub(crate) fn id(&self) -> Option<&str> {
        match self {
            Self::Line(line) => Some(&line.id),
            Self::Choice(choice) => Some(&choice.id),
            Self::Wait(wait) => Some(&wait.id),
            _ => None,
        }
    }

    /// How long it lasts by itself. A choice lasts until the player picks.
    pub(crate) fn ticks(&self) -> u32 {
        match self {
            Self::Line(line) => line.ticks,
            Self::Wait(wait) => wait.ticks,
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
    pub(crate) fn is_instant(&self) -> bool {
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
            .is_some_and(|(scene, at)| scene.holds && !matches!(&scene.beats[at], Beat::Wait(Wait { free: true, .. })))
    }

    /// What the button picks: the current line of a list, or what he looks at.
    pub(crate) fn choice_prompt(&self, content: &Content, choice: &Choice) -> Option<Prompt> {
        let (picked, text) = if choice.is_a_list() {
            let current = choice.options.get(self.scene.as_ref()?.current)?;

            (current.ids.first()?.as_str(), current.words.as_ref()?)
        } else {
            (self.looking_at(content, crate::HERO)?, &choice.prompt)
        };

        choice.ids().any(|id| id == picked).then(|| Prompt {
            id: picked.to_owned(),
            verb: "choose".to_owned(),
            text: text.clone(),
            target: picked.to_owned(),
            hold_ticks: 0,
        })
    }

    pub(crate) fn pick(&mut self, content: &Content, id: &str, events: &mut Vec<Event>) -> Result<(), String> {
        let (scene, _) = self.now_playing(content).ok_or("no scene is playing")?;
        let choice = self.choice(content).ok_or("there is nothing to choose")?;
        let option = choice.options.iter().find(|option| option.ids.iter().any(|known| known == id));
        let first = option.ok_or("that is not one of the options")?.first;

        events.push(Event::Chose { choice: choice.id.clone(), picked: id.to_owned() });
        self.run_scene(content, scene, first, events);

        Ok(())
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
            self.run_scene(content, scene, 0, events);
        }
    }

    fn continue_scene(&mut self, content: &Content, events: &mut Vec<Event>) {
        let Some((scene, at)) = self.now_playing(content) else {
            return;
        };

        let beat = &scene.beats[at];
        let could_leave = matches!(beat, Beat::Wait(_) | Beat::Choice(_)) && !self.is_held(content);

        // He was free to go, and went. It starts again when he comes back.
        if could_leave && !scene.is_wanted(self, content) {
            self.scene = None;
            events.push(Event::SceneBroken { scene: scene.id.clone() });
            return;
        }

        let is_as_it_should_be = match beat {
            Beat::Choice(_) => return,
            Beat::Wait(wait) => wait.until.iter().all(|condition| condition.holds(self, content)),
            _ => true,
        };

        let Some(playing) = &mut self.scene else {
            return;
        };

        if !is_as_it_should_be {
            playing.ticks_left = beat.ticks();
            return;
        }

        playing.ticks_left = playing.ticks_left.saturating_sub(1);

        if playing.ticks_left == 0 {
            self.run_scene(content, scene, at + 1, events);
        }
    }

    /// Plays a scene from one of its beats up to the next that takes time, or
    /// to the end.
    fn run_scene(&mut self, content: &Content, scene: &Scene, from: usize, events: &mut Vec<Event>) {
        let mut next = from;

        while let Some(beat) = scene.beats.get(next) {
            if let Some(id) = beat.id() {
                self.scene = Some(Playing::new(&scene.id, id, beat.ticks()));
                events.extend(announce(beat));

                if self.is_held(content) {
                    self.hero_mut().going = None;
                }

                return;
            }

            next = if let Beat::Jump(to) = beat { *to } else { next + 1 };
            self.do_beat(content, beat, events);
        }

        // An instant scene can end while another is still being spoken.
        if self.scene.as_ref().is_some_and(|playing| playing.scene == scene.id) {
            self.scene = None;
        }

        self.scenes_done.insert(scene.id.clone());
        events.push(Event::SceneEnded { scene: scene.id.clone() });
    }

    /// Does one of the beats that happen at once.
    pub(crate) fn do_beat(&mut self, content: &Content, beat: &Beat, events: &mut Vec<Event>) {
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
            Beat::Order { who, enters, order } => self.give_order(content, who, enters.as_deref(), order, events),
            Beat::Becomes { on, is } => {
                self.change(on, Some(is.clone()));
                events.push(Event::Became { on: on.clone(), is: is.clone() });
            }
            Beat::Hear { from, sound } => events.push(Event::Heard { from: from.clone(), sound: sound.clone() }),
            Beat::Light(time) => {
                self.time_of_day = *time;
                events.push(Event::LightChanged { to: *time });
            }
            Beat::Line(_) | Beat::Choice(_) | Beat::Wait(_) | Beat::Jump(_) => {}
        }
    }

    /// A scenario may leave people out. Then nobody hears the order, unless it
    /// says where they come in. If that is somewhere along the route, they have
    /// already walked that far.
    fn give_order(
        &mut self,
        content: &Content,
        who: &str,
        enters: Option<&str>,
        order: &Order,
        events: &mut Vec<Event>,
    ) {
        let mut order = order.clone();
        let entrance = enters.and_then(|spot| Some((spot, content.place(self).spots.get(spot)?.at)));

        if let Some((spot, at)) = entrance.filter(|_| !self.cast.contains_key(who)) {
            let walked = order.route.iter().position(|on_the_way| on_the_way == spot).map_or(0, |index| index + 1);

            order.route.drain(..walked);
            self.cast.insert(who.to_owned(), Character::standing_at(at));
        }

        let Some(person) = self.cast.get_mut(who) else {
            return;
        };

        events.push(Event::Ordered { who: who.to_owned(), doing: order.doing.clone(), why: order.why.clone() });
        person.going = None;
        person.order = Some(order);
        person.look_when_there();
    }
}

/// What the player hears or sees when a beat begins.
fn announce(beat: &Beat) -> Option<Event> {
    match beat {
        Beat::Line(line) => Some(Event::Said { line: line.id.clone(), who: line.who.clone() }),
        Beat::Choice(choice) => Some(Event::ChoiceOffered {
            choice: choice.id.clone(),
            prompt: choice.prompt.clone(),
            options: choice.ids().map(str::to_owned).collect(),
        }),
        _ => None,
    }
}
