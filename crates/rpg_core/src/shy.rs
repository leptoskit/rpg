//! Shy leaves fold when something fast comes near or anything touches them, and
//! open when nothing moves.

use crate::state::{Leaf, Plants};
use crate::{Event, HERO, State, Vec3, ticks};

/// How near counts, in metres.
const NEAR: f64 = 4.0;

/// How close is touching, in metres. A person who stops to lift a leaf stays well
/// outside it.
const TOUCH: f64 = 0.35;

/// How fast frightens them, in metres a second. Between a walk and a run.
const FAST: f64 = 2.0;

/// How long nothing may move near them before the first one opens.
const STILL_SECONDS: f64 = 6.0;

/// How long after that each of the others waits. They open one at a time.
const ONE_AT_A_TIME_SECONDS: f64 = 0.5;

/// Somebody a leaf might feel this tick.
pub(crate) struct Body<'a> {
    pub(crate) who: &'a str,
    pub(crate) at: Vec3,
    /// In metres a second. 0 when they stand still.
    pub(crate) speed: f64,
}

/// Where a group of leaves is.
#[derive(Clone, Copy)]
pub(crate) enum Roots<'a> {
    /// In the ground, one place for each leaf.
    Ground(&'a [Vec3]),
    /// In somebody's cupped hands, where nothing can brush against it.
    Hands(Vec3),
}

impl Roots<'_> {
    /// How far a body is from the nearest leaf that is still there.
    fn distance(self, leaves: &[Leaf], at: Vec3) -> f64 {
        match self {
            Self::Hands(hands) => hands.distance(at),
            Self::Ground(roots) => leaves
                .iter()
                .zip(roots)
                .filter(|(leaf, _)| **leaf != Leaf::Taken)
                .fold(f64::INFINITY, |nearest, (_, root)| nearest.min(root.distance(at))),
        }
    }
}

/// Lets one group of leaves feel everybody near it.
///
/// The group acts as one: whatever one leaf feels, they all do.
pub(crate) fn react(id: &str, plants: &mut Plants, roots: Roots<'_>, bodies: &[Body<'_>], events: &mut Vec<Event>) {
    let mut is_calm = true;

    for body in bodies {
        let distance = roots.distance(&plants.leaves, body.at);
        let is_touching = distance < TOUCH && matches!(roots, Roots::Ground(_));

        if is_touching || (distance <= NEAR && body.speed >= FAST) {
            startle(id, plants, body.who, events);
            return;
        }

        is_calm &= distance > NEAR || body.speed == 0.0;
    }

    // Walking past does not shut an open leaf, but it does not calm a shut one.
    if !is_calm {
        plants.still_ticks = 0;
        return;
    }

    plants.still_ticks = plants.still_ticks.saturating_add(1);

    let waited = plants.still_ticks.checked_sub(ticks(STILL_SECONDS));
    let is_due = waited.is_some_and(|waited| waited.is_multiple_of(ticks(ONE_AT_A_TIME_SECONDS)));

    if !is_due {
        return;
    }

    if let Some(leaf) = plants.leaves.iter_mut().find(|leaf| **leaf == Leaf::Shut) {
        *leaf = Leaf::Open;
        events.push(Event::LeafOpened { plant: id.to_owned() });
    }
}

impl State {
    /// The boy has frightened these leaves without going near them.
    pub(crate) fn startle(&mut self, id: &str, events: &mut Vec<Event>) {
        let in_hand = self.cast.get_mut(HERO).map(|hero| &mut hero.carrying);
        let in_hand =
            in_hand.and_then(|carrying| carrying.iter_mut().find(|carried| carried.item == id)?.plant.as_mut());

        if let Some(plants) = self.plants.get_mut(id).or(in_hand) {
            startle(id, plants, HERO, events);
        }
    }
}

fn startle(id: &str, plants: &mut Plants, by: &str, events: &mut Vec<Event>) {
    plants.still_ticks = 0;

    if !plants.any_open() {
        return;
    }

    for leaf in plants.leaves.iter_mut().filter(|leaf| **leaf == Leaf::Open) {
        *leaf = Leaf::Shut;
    }

    *plants.startled.entry(by.to_owned()).or_default() += 1;
    events.push(Event::LeavesShut { plant: id.to_owned(), by: by.to_owned() });
}

/// How long until a shut group's first leaf opens, if nothing moves near it.
pub(crate) fn opens_in(plants: &Plants) -> Option<u32> {
    let is_all_shut = plants.leaves.contains(&Leaf::Shut) && !plants.any_open();

    is_all_shut.then(|| ticks(STILL_SECONDS).saturating_sub(plants.still_ticks))
}
