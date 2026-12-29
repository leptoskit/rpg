//! Scenes: who says what, what the player picks, and what changes.

use crate::condition::Condition;
use crate::{Carried, Character, Content, Event, HERO, Order, Playing, Prompt, Ripple, State, TimeOfDay, Vec3};

/// How much further than earshot he has to go before they stop talking, in
/// metres. Without it, somebody on the edge would stop and start them.
const TURNING_BACK: f64 = 0.5;

/// Something that plays once, when its conditions are true.
#[derive(Clone, Debug)]
pub(crate) struct Scene {
    pub(crate) id: String,
    /// The file it came from, for error messages.
    pub(crate) file: String,
    pub(crate) when: Vec<Condition>,
    /// How far the boy can go, until a [`Beat::Holds`] says something else.
    pub(crate) holds: Hold,
    pub(crate) beats: Vec<Beat>,
}

/// How far the boy can go while a scene plays.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Hold {
    /// Anywhere. It goes on without him.
    Free,
    /// Within earshot of somebody. When he goes further they finish what they
    /// were saying, and wait for him to come back.
    Near { who: String, metres: f64 },
    /// Nowhere. He can look.
    Still,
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
        /// Where it is now, if it has moved.
        at: Option<Vec3>,
    },
    /// There is a sound to hear, and somewhere to look for it.
    Hear {
        from: String,
        sound: String,
    },
    /// There is something to see, and it is there.
    See {
        at: String,
        sight: String,
    },
    /// Something has touched the water.
    Ripple(Ripple),
    /// Something has frightened these shy leaves, in the ground or in his hands.
    Startle(String),
    /// From here on he can go this far.
    Holds(Hold),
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
    /// What can be picked. These are things to look at, or the option's own id if
    /// it has words.
    pub(crate) ids: Vec<String>,
    /// Looking at any of these lights it up.
    pub(crate) looks: Vec<String>,
    /// What it says in the list. `None` when he picks by looking.
    pub(crate) words: Option<String>,
    /// The beat it starts at.
    pub(crate) first: usize,
}

/// Nothing more is said until the world is a certain way.
///
/// This one beat is a pause, a held button, a turned head, a slow walker and a
/// boy who has to come closer, depending on what it waits for.
#[derive(Clone, Debug)]
pub(crate) struct Wait {
    pub(crate) id: String,
    pub(crate) until: Vec<Condition>,
    /// How long it has to stay that way.
    pub(crate) ticks: u32,
    /// What happens if he takes his time.
    pub(crate) nudge: Option<Nudge>,
}

/// What is said or done, again and again, while a [`Wait`] goes on.
#[derive(Clone, Debug)]
pub(crate) struct Nudge {
    /// Only while this is true. It starts afresh each time it becomes true.
    pub(crate) when: Vec<Condition>,
    /// How long that takes to be too long.
    pub(crate) ticks: u32,
    /// How long after one the next comes, if nothing has changed.
    pub(crate) again: u32,
    /// The first beat of each. They come in turn, and then the last of them over
    /// and over. All of them follow the wait, and each jumps back to it.
    pub(crate) turns: Vec<usize>,
    /// The first beat after the last of them, where the scene goes on.
    pub(crate) end: usize,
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
    /// The same beat, for one of the things an entry is for. The writer calls it
    /// `it`, as in a condition.
    pub(crate) fn about(mut self, it: &str) -> Self {
        if let Self::Becomes { on: what, .. }
        | Self::Take(what)
        | Self::Hear { from: what, .. }
        | Self::See { at: what, .. }
        | Self::Ripple(Ripple { at: what, .. }) = &mut self
            && what == "it"
        {
            it.clone_into(what);
        }

        self
    }

    /// The ids of options that are only words. Those to look at are the map's.
    pub(crate) fn options_in_words(&self) -> Vec<&str> {
        match self {
            Self::Choice(choice) if choice.is_a_list() => choice.ids().collect(),
            _ => Vec::new(),
        }
    }

    /// How it disturbs the water, if it does.
    pub(crate) fn ripple(&self) -> Option<&Ripple> {
        if let Self::Ripple(ripple) = self { Some(ripple) } else { None }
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
            && state.is_in_earshot(content, self.hold_at(0), 0.0)
    }

    /// How far he can go during this beat.
    pub(crate) fn hold_at(&self, at: usize) -> &Hold {
        let changed = self.beats[..at].iter().rev().find_map(|beat| match beat {
            Beat::Holds(hold) => Some(hold),
            _ => None,
        });

        changed.unwrap_or(&self.holds)
    }

    /// The nudge that this beat waits for, or is part of.
    fn nudge_at(&self, at: usize) -> Option<&Nudge> {
        self.beats[..=at].iter().rev().find_map(|beat| match beat {
            Beat::Wait(Wait { nudge: Some(nudge), .. }) if at < nudge.end => Some(nudge),
            _ => None,
        })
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

    /// The choice the player has to make now. Nobody can answer from too far off.
    pub(crate) fn choice<'a>(&self, content: &'a Content) -> Option<&'a Choice> {
        let (scene, at) = self.now_playing(content).filter(|_| !self.is_away())?;

        match &scene.beats[at] {
            Beat::Choice(choice) => Some(choice),
            _ => None,
        }
    }

    /// Whether a scene is keeping the boy where he is.
    #[must_use]
    pub fn is_held(&self, content: &Content) -> bool {
        self.hold(content) == &Hold::Still
    }

    /// Whether he has gone too far off, and they are waiting for him.
    #[must_use]
    pub fn is_away(&self) -> bool {
        self.scene.as_ref().is_some_and(|playing| playing.away)
    }

    /// Whether anybody is in the middle of a line.
    pub(crate) fn is_anyone_speaking(&self, content: &Content) -> bool {
        self.now_playing(content).is_some_and(|(scene, at)| matches!(scene.beats[at], Beat::Line(_)))
    }

    /// How far he can go now.
    pub(crate) fn hold<'a>(&self, content: &'a Content) -> &'a Hold {
        self.now_playing(content).map_or(&Hold::Free, |(scene, at)| scene.hold_at(at))
    }

    fn is_in_earshot(&self, content: &Content, hold: &Hold, slack: f64) -> bool {
        let Hold::Near { who, metres } = hold else {
            return true;
        };

        self.distance(content, HERO, who).is_none_or(|distance| distance <= metres + slack)
    }

    /// The option he is looking at, if it is one that can be looked at and has
    /// words too.
    pub(crate) fn mark_in_view(&self, content: &Content) -> Option<usize> {
        let choice = self.choice(content).filter(|choice| choice.is_a_list())?;

        if choice.options.iter().all(|option| option.looks.is_empty()) {
            return None;
        }

        let target = self.looking_at(content, HERO)?;

        choice.options.iter().position(|option| option.looks.iter().any(|mark| mark == target))
    }

    /// What the button picks: the current line of a list, or what he looks at.
    pub(crate) fn choice_prompt(&self, content: &Content, choice: &Choice) -> Option<Prompt> {
        let (picked, text) = if choice.is_a_list() {
            let current = choice.options.get(self.scene.as_ref()?.current)?;

            (current.ids.first()?.as_str(), current.words.as_ref()?)
        } else {
            (self.looking_at(content, HERO)?, &choice.prompt)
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

            // Nearly all of them ask first how far a quest is. That is quicker to
            // answer than whether they are over, and most of the time it is no.
            let is_too_soon = || scene.when.first().is_some_and(|first| !first.holds(self, content));

            if is_waiting || is_too_soon() || self.scenes_done.contains(&scene.id) || !scene.is_wanted(self, content) {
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
        let slack = if self.is_away() { 0.0 } else { TURNING_BACK };
        let is_here = self.is_in_earshot(content, scene.hold_at(at), slack);
        let nudge = scene.nudge_at(at);
        let is_idle = nudge.is_some_and(|nudge| nudge.when.iter().all(|condition| condition.holds(self, content)));
        let is_as_it_should_be = match beat {
            Beat::Wait(wait) => wait.until.iter().all(|condition| condition.holds(self, content)),
            _ => true,
        };

        let Some(playing) = &mut self.scene else {
            return;
        };

        if playing.away == is_here {
            let scene = scene.id.clone();

            playing.away = !is_here;
            events.push(if is_here { Event::SceneResumed { scene } } else { Event::SceneBroken { scene } });
        }

        if playing.away {
            playing.hurry = false;
            // They finish the line first. Everything else has to begin again.
            playing.ticks_left = if let Beat::Line(_) = beat { (playing.ticks_left - 1).max(1) } else { beat.ticks() };
            return;
        }

        if matches!(beat, Beat::Choice(_)) {
            return;
        }

        if let Some(nudge) = nudge {
            playing.patience = is_idle.then(|| playing.patience.unwrap_or(nudge.ticks).saturating_sub(1));
        }

        if is_as_it_should_be {
            playing.ticks_left = playing.ticks_left.saturating_sub(1);

            if playing.ticks_left == 0 {
                let next = if let Beat::Wait(Wait { nudge: Some(nudge), .. }) = beat { nudge.end } else { at + 1 };
                self.run_scene(content, scene, next, events);
            }

            return;
        }

        playing.ticks_left = beat.ticks();

        if let Some(nudge) = nudge.filter(|_| playing.patience == Some(0)) {
            let turn = nudge.turns[playing.nudges.min(nudge.turns.len() - 1)];

            playing.nudges += 1;
            playing.patience = Some(nudge.again);
            self.run_scene(content, scene, turn, events);
        }
    }

    /// Plays a scene from one of its beats up to the next that takes time, or
    /// to the end.
    fn run_scene(&mut self, content: &Content, scene: &Scene, from: usize, events: &mut Vec<Event>) {
        let mut next = from;

        while let Some(beat) = scene.beats.get(next) {
            if let Some(id) = beat.id() {
                self.scene = Some(self.begin(scene, next, id));
                events.extend(announce(beat));

                if let Some(lit) = self.mark_in_view(content)
                    && let Some(playing) = &mut self.scene
                {
                    playing.current = lit;
                }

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

    /// Starts on a beat. A nudge is part of the wait it belongs to, so how many
    /// there have been lasts until the wait is over.
    fn begin(&self, scene: &Scene, at: usize, id: &str) -> Playing {
        let playing = Playing::new(&scene.id, id, scene.beats[at].ticks());
        let before = self.scene.as_ref().filter(|before| before.scene == scene.id);
        let end_of = |at: usize| scene.nudge_at(at).map(|nudge| nudge.end);

        match before {
            Some(before) if end_of(at).is_some() && scene.find(&before.at).and_then(end_of) == end_of(at) => {
                Playing { patience: before.patience, nudges: before.nudges, ..playing }
            }
            _ => playing,
        }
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
                self.empty_his_hands(content, events);
                self.hero_mut().carrying.push(Carried::new(item, None));
                events.push(Event::Gained { item: item.clone() });
            }
            Beat::Take(item) => {
                let at = self.hero().at;
                self.hero_mut().carrying.retain(|carried| carried.item != *item);

                // Something he had picked up is gone from the world. What its state shows is where he stood.
                if self.in_hand(HERO) == Some(item.as_str())
                    && let Some(thing) = self.things.get_mut(item)
                {
                    thing.held_by = None;
                    thing.at = Some(Vec3::new(at.x, at.y, 0.0));
                }

                events.push(Event::Lost { item: item.clone() });
            }
            Beat::Order { who, enters, order } => self.give_order(content, who, enters.as_deref(), order, events),
            Beat::Becomes { on, is, at } => self.become_like(content, on, is, *at, events),
            Beat::Startle(plant) => self.startle(plant, events),
            Beat::Hear { from, sound } => events.push(Event::Heard { from: from.clone(), sound: sound.clone() }),
            Beat::See { at, sight } => events.push(Event::Seen { at: at.clone(), sight: sight.clone() }),
            Beat::Ripple(ripple) => events.extend(self.ripple(content, ripple)),
            Beat::Light(time) => {
                self.time_of_day = *time;
                events.push(Event::LightChanged { to: *time });
            }
            Beat::Line(_) | Beat::Choice(_) | Beat::Wait(_) | Beat::Holds(_) | Beat::Jump(_) => {}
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
