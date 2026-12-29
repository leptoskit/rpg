//! One tick: do what the player asked, move everyone, then let the world notice.

use crate::geometry::settle;
use crate::scene::Beat;
use crate::shy::{self, Body, Roots};
use crate::{
    Action, Carried, Content, Event, Going, HERO, Heading, Leaf, Pace, Plants, State, TICKS_PER_SECOND, Vec3, ticks,
};

/// How close to stop beside a person, a thing or a leaf, in metres.
const BESIDE: f64 = 0.9;

/// How far inside the edge of a spot to stop, in metres. On the edge itself,
/// rounding could say that somebody who has arrived is not there.
const INSIDE: f64 = 0.01;

/// Where somebody is headed this tick.
struct Aim {
    direction: Vec3,
    /// How much further, in metres, unless they have only been given a direction.
    left: Option<f64>,
}

impl State {
    /// Moves the world on by one tick, and says what happened.
    ///
    /// Actions are done first, in order. One that cannot be done changes
    /// nothing, and comes back as [`Event::Refused`].
    pub fn step(&mut self, content: &Content, actions: &[Action]) -> Vec<Event> {
        let mut events = Vec::new();

        for action in actions {
            if let Err(why) = self.act(content, action, &mut events) {
                events.push(Event::Refused { action: action.to_string(), why });
            }
        }

        self.follow_orders(content);
        self.move_everyone(content, &mut events);
        self.turn_heads(content);
        self.feel_footsteps(content, &mut events);
        self.play_scenes(content, &mut events);
        self.tick += 1;

        events
    }

    fn act(&mut self, content: &Content, action: &Action, events: &mut Vec<Event>) -> Result<(), String> {
        match action {
            Action::Go(going) => {
                self.check_heading(content, &going.heading)?;

                if self.is_held(content) {
                    return Err("he has to stay for this scene. He can look, but not walk".to_owned());
                }

                let hero = self.hero_mut();
                hero.going = Some(going.clone());
                hero.look = None;
            }
            Action::Stop => self.hero_mut().going = None,
            Action::Look(heading) => {
                self.check_heading(content, heading)?;
                self.hero_mut().look = Some(heading.clone());
            }
            Action::Use => self.use_prompt(content, events)?,
            Action::Next => self.hurry(content)?,
        }

        Ok(())
    }

    fn check_heading(&self, content: &Content, heading: &Heading) -> Result<(), String> {
        let Heading::Toward(id) = heading else {
            return Ok(());
        };

        if id == HERO || self.find(content, id, self.hero().at).is_none() {
            return Err(format!("there is nowhere called \"{id}\" here"));
        }

        Ok(())
    }

    fn use_prompt(&mut self, content: &Content, events: &mut Vec<Event>) -> Result<(), String> {
        let prompt = self.prompt(content).ok_or("there is nothing to use here")?;

        let Some(choice) = self.choice(content) else {
            return self.lift_leaf(content, &prompt.target, events);
        };

        let (scene, _) = self.now_playing(content).ok_or("no scene is playing")?;
        let picked = choice.options.iter().find(|(look, _)| look.contains(&prompt.target));
        let (_, first) = picked.ok_or("that is not one of the options")?;

        events.push(Event::Chose { choice: choice.id.clone(), picked: prompt.target });
        self.run_scene(scene, *first, events);

        Ok(())
    }

    fn lift_leaf(&mut self, content: &Content, patch: &str, events: &mut Vec<Event>) -> Result<(), String> {
        let hands = self.hero().at;
        let entry = content.place(self).patches.get(patch).ok_or("there are no leaves here")?;
        let plants = self.plants.get_mut(patch).ok_or("there are no leaves here")?;
        let nearest = nearest_leaf(plants, &entry.leaves, hands, true).ok_or("no leaf here is open")?;

        plants.leaves[nearest] = Leaf::Taken;

        // It takes both hands, so he stops to do it.
        let hero = self.hero_mut();
        hero.going = None;
        hero.carrying.push(Carried { item: entry.gives.clone(), plant: Some(Plants::open(1)) });
        events.push(Event::Gained { item: entry.gives.clone() });

        Ok(())
    }

    fn hurry(&mut self, content: &Content) -> Result<(), String> {
        let is_held = self.is_held(content);
        let is_a_line = self.now_playing(content).is_some_and(|(scene, at)| matches!(scene.beats[at], Beat::Line(_)));

        match &mut self.scene {
            Some(playing) if is_a_line && is_held => playing.hurry = true,
            // He is walking about, and hurrying would carry him past things.
            Some(playing) if is_a_line => playing.ticks_left = 1,
            _ => return Err("nobody is speaking".to_owned()),
        }

        Ok(())
    }

    /// Everyone but the hero decides where to go next.
    fn follow_orders(&mut self, content: &Content) {
        let mut decisions = Vec::new();

        for (who, person) in self.cast.iter().filter(|(who, person)| *who != HERO && person.going.is_none()) {
            let going = match &person.order {
                Some(order) => {
                    order.route.first().map(|next| Going { heading: Heading::Toward(next.clone()), pace: order.pace })
                }
                None => self.graze(content, who),
            };

            if let Some(going) = going {
                decisions.push((who.clone(), going));
            }
        }

        for (who, going) in decisions {
            if let Some(person) = self.cast.get_mut(&who) {
                person.going = Some(going);
            }
        }
    }

    /// Chews for a while, then picks somewhere near to chew next.
    fn graze(&self, content: &Content, who: &str) -> Option<Going> {
        let person = self.cast.get(who)?;
        let spot = content.place(self).spots.get(person.grazes_at.as_ref()?)?;
        let has_chewed = person.still_ticks >= ticks(2.0) && person.still_ticks.is_multiple_of(TICKS_PER_SECOND);

        if !has_chewed || self.roll(who, 3) != 0 {
            return None;
        }

        let offset = |axis: &str| spot.radius * (f64::from(self.roll(&format!("{who} {axis}"), 201)) / 100.0 - 1.0);
        let to = Vec3::new(spot.at.x + offset("east"), spot.at.y + offset("north"), spot.at.z);

        Some(Going { heading: Heading::Point(to), pace: Pace::Walk })
    }

    fn move_everyone(&mut self, content: &Content, events: &mut Vec<Event>) {
        let place = content.place(self);
        // Everybody aims before anybody moves, so nobody gains by going first.
        let aims: Vec<Option<Aim>> =
            self.cast.values().map(|person| self.aim(content, person.at, person.going.as_ref())).collect();

        for ((who, person), aim) in self.cast.iter_mut().zip(aims) {
            let Some(going) = &person.going else {
                person.still_ticks = person.still_ticks.saturating_add(1);
                continue;
            };

            person.still_ticks = 0;

            let speed = content.cast.get(who).map_or(0.0, |entry| entry.speed(going.pace));
            let stride = speed / f64::from(TICKS_PER_SECOND);

            if let Some(aim) = &aim {
                let reach = aim.left.map_or(stride, |left| left.clamp(0.0, stride));
                let shapes = place.obstacles.iter().map(|obstacle| &obstacle.shape);

                person.at = settle(person.at.along(aim.direction, reach), shapes, place.size);
                person.facing = aim.direction;

                if aim.left.is_none_or(|left| left > stride) {
                    continue;
                }
            }

            let Some(Going { heading: Heading::Toward(at), .. }) = person.going.take() else {
                continue;
            };

            events.push(Event::Arrived { who: who.clone(), at: at.clone() });

            let Some(order) = &mut person.order else {
                continue;
            };

            if order.route.first() == Some(&at) {
                order.route.remove(0);
            }

            // A grazing animal forgets what it was told as soon as it is there.
            if order.route.is_empty() && content.cast.get(who).is_some_and(|entry| entry.grazes) {
                person.grazes_at = Some(at);
                person.order = None;
            }
        }
    }

    /// `None` when they are already there.
    fn aim(&self, content: &Content, from: Vec3, going: Option<&Going>) -> Option<Aim> {
        let (to, radius) = match &going?.heading {
            Heading::Direction(direction) => return Some(Aim { direction: *direction, left: None }),
            Heading::Point(to) => (*to, INSIDE),
            Heading::Toward(id) => self.find(content, id, from)?,
        };
        let left = from.distance(to) - radius + INSIDE;

        if left <= 0.0 {
            return None;
        }

        Some(Aim { direction: from.direction_to(to)?, left: Some(left) })
    }

    /// Points people at whatever they are looking at on purpose.
    pub(crate) fn turn_heads(&mut self, content: &Content) {
        let turns: Vec<Option<Vec3>> = self
            .cast
            .values()
            .map(|person| match person.look.as_ref()? {
                Heading::Direction(direction) => Some(*direction),
                Heading::Point(to) => person.at.direction_to(*to),
                Heading::Toward(id) => person.at.direction_to(self.find(content, id, person.at)?.0),
            })
            .collect();

        for (person, turn) in self.cast.values_mut().zip(turns) {
            person.facing = turn.unwrap_or(person.facing);
        }
    }

    fn feel_footsteps(&mut self, content: &Content, events: &mut Vec<Event>) {
        let place = content.place(self);
        let bodies: Vec<Body> = self
            .cast
            .iter()
            .filter_map(|(who, person)| {
                let entry = content.cast.get(who)?;
                let speed = person.going.as_ref().map_or(0.0, |going| entry.speed(going.pace));

                Some(Body { who: who.clone(), at: person.at, speed })
            })
            .collect();

        for (id, plants) in &mut self.plants {
            if let Some(patch) = place.patches.get(id) {
                shy::react(id, plants, Roots::Ground(&patch.leaves), &bodies, events);
            }
        }

        for person in self.cast.values_mut() {
            let hands = Roots::Hands(person.at);

            for carried in &mut person.carrying {
                if let Some(plant) = &mut carried.plant {
                    shy::react(&carried.item, plant, hands, &bodies, events);
                }
            }
        }
    }

    /// Where something is, and how close counts as reaching it. For a patch
    /// that is the best leaf to walk up to.
    pub(crate) fn find(&self, content: &Content, id: &str, from: Vec3) -> Option<(Vec3, f64)> {
        let place = content.place(self);

        if let Some(spot) = place.spots.get(id) {
            return Some((spot.at, spot.radius));
        }

        if let Some(person) = self.cast.get(id) {
            return Some((person.at, BESIDE));
        }

        if let Some(thing) = place.things.get(id) {
            return Some((thing.at, BESIDE));
        }

        let leaves = &place.patches.get(id)?.leaves;
        let plants = self.plants.get(id)?;
        let best = nearest_leaf(plants, leaves, from, true).or_else(|| nearest_leaf(plants, leaves, from, false))?;

        Some((leaves[best], BESIDE))
    }

    /// Where anything with an id is now: a person, place, thing or patch.
    #[must_use]
    pub fn locate(&self, content: &Content, id: &str) -> Option<Vec3> {
        self.find(content, id, self.hero().at).map(|(at, _)| at)
    }

    /// How far one person is from anything with an id, in metres. A patch is as
    /// near as its nearest leaf, open or shut.
    #[must_use]
    pub fn distance(&self, content: &Content, who: &str, what: &str) -> Option<f64> {
        let from = self.cast.get(who)?.at;

        if let Some(patch) = content.place(self).patches.get(what) {
            let nearest = nearest_leaf(self.plants.get(what)?, &patch.leaves, from, false)?;

            return Some(from.distance(patch.leaves[nearest]));
        }

        self.find(content, what, from).map(|(at, _)| from.distance(at))
    }
}

/// The leaf closest to somebody that is still in the ground.
fn nearest_leaf(plants: &Plants, roots: &[Vec3], from: Vec3, only_open: bool) -> Option<usize> {
    let is_good = |leaf: Leaf| if only_open { leaf == Leaf::Open } else { leaf != Leaf::Taken };

    plants
        .leaves
        .iter()
        .zip(roots)
        .enumerate()
        .filter(|(_, (leaf, _))| is_good(**leaf))
        .min_by(|(_, (_, one)), (_, (_, other))| from.distance(**one).total_cmp(&from.distance(**other)))
        .map(|(index, _)| index)
}
