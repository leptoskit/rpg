//! One tick: do what the player asked, move everyone, then let the world notice.

use crate::bodies::{self, Step};
use crate::geometry::settle;
use crate::scene::{Beat, Hold};
use crate::shy::{self, Body, Roots};
use crate::{
    Action, Character, Content, Event, Going, HERO, Heading, Highlight, Leaf, Obstacle, Order, Pace, State,
    TICKS_PER_SECOND, Thing, Vec3, ticks,
};

/// How close to stop beside a person, a thing or a leaf, in metres.
pub(crate) const BESIDE: f64 = 0.9;

/// How far inside the edge of a spot to stop, in metres. On the edge itself,
/// rounding could say that somebody who has arrived is not there.
const INSIDE: f64 = 0.01;

/// How far behind somebody has to be before they walk to catch up, and then
/// run, in metres.
const LAGGING: [f64; 2] = [1.6, 5.0];

/// Where somebody is headed this tick.
struct Aim {
    direction: Vec3,
    /// How much further, in metres, unless they have only been given a direction.
    left: Option<f64>,
    /// How far up it is, or down.
    rise: f64,
    /// The point itself and how near counts, if somebody else could be standing on it.
    goal: Option<(Vec3, f64)>,
}

impl State {
    /// Moves the world on by one tick, and says what happened.
    ///
    /// Actions are done first, in order. One that cannot be done changes
    /// nothing, and comes back as [`Event::Refused`].
    pub fn step(&mut self, content: &Content, actions: &[Action]) -> Vec<Event> {
        let mut events = Vec::new();
        let mark = self.mark_in_view(content);

        for action in actions {
            if let Err(why) = self.act(content, action, &mut events) {
                events.push(Event::Refused { action: action.to_string(), why });
            }
        }

        self.go_up_to_it(content, &mut events);
        self.follow_orders(content);
        self.walk_into_things(content, &mut events);
        self.move_everyone(content, &mut events);
        self.make_way(content, &mut events);
        self.mend(content, &mut events);
        self.turn_heads(content);
        self.keep_pressing(content, &mut events);
        self.copy_him(content, &mut events);
        self.land(content, &mut events);
        self.pass_time(content, &mut events);
        self.feel_footsteps(content, &mut events);
        self.play_scenes(content, &mut events);

        // Again, for whoever has just been told to look at something else.
        if !events.is_empty() {
            self.turn_heads(content);
        }

        // Turning to something lights up its line in the list. Looking on at it
        // doesn't, or he could never step to another.
        if let Some(lit) = self.mark_in_view(content).filter(|lit| mark != Some(*lit))
            && let Some(playing) = &mut self.scene
        {
            playing.current = lit;
        }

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

                if matches!(going.heading, Heading::Direction(to) if Vec3::default().direction_to(to).is_none()) {
                    return Err("he cannot walk straight up".to_owned());
                }

                if self.is_approaching() {
                    self.let_go(content, events);
                }

                self.get_off(events);
                let hero = self.hero_mut();
                hero.going = Some(going.clone());
                hero.look = None;
            }
            Action::Stop => self.hero_mut().going = None,
            Action::Look(heading) => {
                self.check_heading(content, heading)?;
                self.hero_mut().look = Some(heading.clone());
            }
            Action::Use(verb) => self.press(content, verb.as_deref(), false, events)?,
            Action::Hold(verb) => self.press(content, verb.as_deref(), true, events)?,
            // It was a tap, and the button is up in any case.
            Action::Release if self.is_approaching() => {}
            Action::Release => self.let_go(content, events),
            Action::Put => self.put_down(content, events)?,
            Action::Choose(highlight) => self.light_up(content, *highlight)?,
            Action::Rest { thing, at, over } => self.come_to_rest(content, thing, *at, *over, events)?,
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

    fn light_up(&mut self, content: &Content, highlight: Highlight) -> Result<(), String> {
        let choice = self.choice(content).filter(|choice| choice.is_a_list());
        let (Some(choice), Some(playing)) = (choice, &mut self.scene) else {
            return Err("there is no list to choose from".to_owned());
        };

        let count = choice.options.len();

        playing.current = match highlight {
            Highlight::Up => (playing.current + count - 1) % count,
            Highlight::Down => (playing.current + 1) % count,
            Highlight::Number(number) if (1..=count).contains(&number) => number - 1,
            Highlight::Number(number) => return Err(format!("there is no option {number}. There are {count}")),
        };

        Ok(())
    }

    fn hurry(&mut self, content: &Content) -> Result<(), String> {
        let is_talking_to_him = self.hold(content) != &Hold::Free && !self.is_away();
        let is_a_line = self.now_playing(content).is_some_and(|(scene, at)| matches!(scene.beats[at], Beat::Line(_)));

        match &mut self.scene {
            Some(playing) if is_a_line && is_talking_to_him => playing.hurry = true,
            // He is off somewhere, and hurrying would carry him past things.
            Some(playing) if is_a_line => playing.ticks_left = 1,
            _ => return Err("nobody is speaking".to_owned()),
        }

        Ok(())
    }

    /// Everyone but the hero decides where to go next.
    fn follow_orders(&mut self, content: &Content) {
        let others = self.cast.iter().filter(|(who, _)| *who != HERO);
        let decisions: Vec<(String, Option<Going>)> =
            others.filter_map(|(who, person)| Some((who.clone(), self.decide(content, who, person)?))).collect();

        for (who, going) in decisions {
            if let Some(person) = self.cast.get_mut(&who) {
                person.going = going;
            }
        }
    }

    /// Where somebody goes from now on, if they change their mind. `Some(None)`
    /// is to stop.
    fn decide(&self, content: &Content, who: &str, person: &Character) -> Option<Option<Going>> {
        if let Some(going) = Self::go_and_mend(person) {
            return going.map(Some);
        }

        match (&person.order, &person.going) {
            (Some(Order { follow: Some(whom), route, .. }), _) if route.is_empty() => {
                if self.is_copying(who) {
                    self.go_and_copy(content, who)
                } else {
                    self.keep_up(content, who, person, whom)
                }
            }
            (_, Some(_)) => None,
            (Some(order), None) => {
                Some(Some(Going { heading: Heading::toward(order.route.first()?), pace: order.pace }))
            }
            (None, None) => self.graze(content, who).map(Some),
        }
    }

    /// Walks after somebody, runs when they get away, and stops beside them.
    fn keep_up(&self, content: &Content, who: &str, person: &Character, whom: &str) -> Option<Option<Going>> {
        // She thinks that if she can't see him, he can't see her.
        if self.is_hiding(content, who) {
            return person.going.is_some().then_some(None);
        }

        let behind = self.distance(content, who, whom)?;
        let [walk, run] = LAGGING;

        if person.going.is_none() && behind <= walk {
            return None;
        }

        let going = Going { heading: Heading::toward(whom), pace: if behind > run { Pace::Run } else { Pace::Walk } };

        (person.going.as_ref() != Some(&going)).then_some(Some(going))
    }

    /// Whether a follower who hides when she is looked at is being looked at.
    pub(crate) fn is_hiding(&self, content: &Content, who: &str) -> bool {
        let hides = content.cast.get(who).is_some_and(|entry| entry.when_seen.is_some());
        let follows = || self.cast.get(who)?.order.as_ref()?.follow.as_ref();

        // She is too busy for that when she is doing something herself.
        hides && follows().is_some() && !self.is_copying(who) && self.is_looking_at(content, HERO, who)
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
            self.cast.iter().map(|(who, person)| self.aim(content, who, person.at, person.going.as_ref())).collect();

        let mut bodies: Vec<bodies::Body> = self
            .cast
            .iter()
            .map(|(who, person)| bodies::Body {
                at: person.at,
                radius: content.cast.get(who).map_or(0.0, |entry| entry.body),
                is_going: person.going.is_some(),
            })
            .collect();
        let furniture = self.furniture_bodies(content);
        let solid = self.solid_bodies(content);

        for (index, ((who, person), aim)) in self.cast.iter_mut().zip(aims).enumerate() {
            let Some(going) = &person.going else {
                person.still_ticks = person.still_ticks.saturating_add(1);
                person.blocked_ticks = 0;
                continue;
            };

            person.still_ticks = 0;

            let speed = content.cast.get(who).map_or(0.0, |entry| entry.speed(going.pace));
            let stride = speed / f64::from(TICKS_PER_SECOND);

            if let Some(aim) = &aim {
                let reach = aim.left.map_or(stride, |left| left.clamp(0.0, stride));
                let rise = aim.left.map_or(0.0, |left| aim.rise * (reach / left));

                // Walls only stop those on the ground. A goat on her way up one
                // is not.
                let is_up = person.at.z > 0.0 || aim.rise > 0.0;
                let is_in_the_way = |wall: &&Obstacle| !is_up && wall.is_in_the_way_of(person);
                let walls: Vec<&Obstacle> = place.obstacles.iter().filter(is_in_the_way).collect();
                let circles = walls.iter().filter_map(|wall| wall.circle());
                let shapes = walls.iter().filter(|wall| wall.circle().is_none()).map(|wall| &wall.shape);
                let flank_shapes = walls
                    .iter()
                    .filter(|wall| {
                        wall.circle().is_none()
                            && !aim.goal.is_some_and(|(goal, _)| wall.shape.is_between(goal, goal, 0.0))
                    })
                    .map(|wall| &wall.shape);

                let body = bodies[index];
                let others = bodies
                    .iter()
                    .enumerate()
                    .filter(|(other, _)| *other != index)
                    .map(|(_, other)| *other)
                    .chain(furniture.iter().copied())
                    .chain(solid.iter().copied())
                    .chain(circles);
                let step = body.step(
                    aim.direction,
                    reach,
                    aim.goal,
                    others,
                    |to| settle(to, shapes.clone(), place.size),
                    |at| settle(at, flank_shapes.clone(), place.size) == at,
                );

                // Somebody on their way round gets on, most of the time. Somebody who
                // goes to and fro in front of it does not. Steered by hand, he pushes.
                let is_beside_it = aim.left.is_some() && !is_up && furniture.iter().any(|it| body.is_beside(*it));
                let went = match step {
                    Step::Taken(to) | Step::Round(to) => Vec3::new(to.x - body.at.x, to.y - body.at.y, 0.0),
                    Step::Waits | Step::Arrives => Vec3::default(),
                };

                if !is_beside_it || step == Step::Arrives {
                    person.blocked_ticks = 0;
                } else if went.agrees(aim.direction) < reach / 2.0 {
                    person.blocked_ticks = person.blocked_ticks.saturating_add(1);
                }

                if let Step::Taken(to) | Step::Round(to) = step {
                    person.at = Vec3 { z: to.z + rise, ..to };
                    bodies[index].at = person.at;
                }

                person.facing = aim.direction;

                if going.pace == Pace::Run {
                    for carried in &mut person.carrying {
                        carried.run_ticks = carried.run_ticks.saturating_add(1);
                    }
                }

                let is_there = match step {
                    Step::Taken(_) => aim.left.is_some_and(|left| left <= stride),
                    Step::Round(_) | Step::Waits => false,
                    Step::Arrives => true,
                };

                if !is_there {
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

            // A grazing animal forgets what it was told as soon as it is there,
            // unless there is something worth staring at.
            let forgets = order.look.is_none() && content.cast.get(who).is_some_and(|entry| entry.grazes);

            if order.route.is_empty() && forgets {
                person.grazes_at = Some(at);
                person.order = None;
            }

            person.look_when_there();
        }
    }

    /// `None` when they are already there.
    fn aim(&self, content: &Content, who: &str, from: Vec3, going: Option<&Going>) -> Option<Aim> {
        let heading = &going?.heading;
        let (to, radius) = match heading {
            Heading::Direction(to) => {
                return Some(Aim { direction: Vec3::default().direction_to(*to)?, left: None, rise: 0.0, goal: None });
            }
            Heading::Point(to) => (*to, INSIDE),
            Heading::Toward(id) => self.find(content, id, from)?,
        };
        let left = from.distance(to) - radius + INSIDE;

        if left <= 0.0 {
            return None;
        }

        // Only a spot can be up high, and the boy is not allowed on the roof.
        let is_a_spot = matches!(heading, Heading::Toward(id) if content.place(self).spots.contains_key(id));
        let rise = if is_a_spot && who != HERO { to.z - from.z } else { 0.0 };
        let goal = (is_a_spot || matches!(heading, Heading::Point(_))).then_some((to, radius));

        Some(Aim { direction: from.direction_to(to)?, left: Some(left), rise, goal })
    }

    /// Points people at whatever they are looking at on purpose. Where he stands to do
    /// something, he faces that.
    pub(crate) fn turn_heads(&mut self, content: &Content) {
        let turns: Vec<Option<Vec3>> = self
            .cast
            .values()
            .map(|person| match person.look.as_ref()? {
                Heading::Direction(direction) => Some(*direction),
                Heading::Point(to) => person.at.look_to(*to),
                Heading::Toward(id) => person.at.look_to(self.find(content, id, person.at)?.0),
            })
            .collect();

        for (person, turn) in self.cast.values_mut().zip(turns) {
            person.facing = turn.unwrap_or(person.facing);
        }

        let approach = self.pressing.as_ref().and_then(|pressing| pressing.approach.as_ref());

        if let Some(way) = approach.filter(|approach| approach.route.is_empty()).map(|approach| approach.way) {
            self.hero_mut().facing = way;
        }
    }

    fn feel_footsteps(&mut self, content: &Content, events: &mut Vec<Event>) {
        let place = content.place(self);
        let bodies: Vec<Body<'_>> = self
            .cast
            .iter()
            .filter_map(|(who, person)| {
                let (who, entry) = content.cast.get_key_value(who)?;
                let speed = person.going.as_ref().map_or(0.0, |going| entry.speed(going.pace));

                Some(Body { who, at: person.at, speed })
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
        // No two have the same id, so the shortest list can come first.
        if let Some(person) = self.cast.get(id) {
            return Some((person.at, BESIDE));
        }

        let place = content.place(self);

        if let Some(thing) = place.things.get(id) {
            return Some((self.now_at(id, thing), BESIDE));
        }

        if let Some(spot) = place.spots.get(id) {
            return Some((spot.at, spot.radius));
        }

        let leaves = &place.patches.get(id)?.leaves;
        let plants = self.plants.get(id)?;
        let open = plants.nearest(leaves, from, |leaf| leaf == Leaf::Open);
        let best = open.or_else(|| plants.nearest(leaves, from, |leaf| leaf != Leaf::Taken))?;

        Some((leaves[best], BESIDE))
    }

    /// Where a thing is, wherever it was put, or whoever has it.
    pub(crate) fn now_at(&self, id: &str, thing: &Thing) -> Vec3 {
        let changed = self.things.get(id);
        let holder = changed.and_then(|thing| self.cast.get(thing.held_by.as_ref()?));

        holder.map(|holder| holder.at).or(changed.and_then(|thing| thing.at)).unwrap_or(thing.at)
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
            let nearest = self.plants.get(what)?.nearest(&patch.leaves, from, |leaf| leaf != Leaf::Taken)?;

            return Some(from.distance(patch.leaves[nearest]));
        }

        self.find(content, what, from).map(|(at, _)| from.distance(at))
    }
}
