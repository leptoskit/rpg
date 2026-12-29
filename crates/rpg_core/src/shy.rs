//! Shy leaves fold when something fast comes near, and open when nothing moves.

use crate::state::{Leaf, Plants};
use crate::{Event, Vec3, ticks};

/// How near counts, in metres.
const NEAR: f64 = 4.0;

/// How fast frightens them, in metres a second. Between a walk and a run.
const FAST: f64 = 2.0;

/// How long nothing may move near them before the first one opens.
const STILL_SECONDS: f64 = 6.0;

/// How long after that each of the others waits. They open one at a time.
const ONE_AT_A_TIME_SECONDS: f64 = 0.5;

/// Somebody on the move this tick.
pub(crate) struct Mover {
    pub(crate) who: String,
    pub(crate) at: Vec3,
    pub(crate) speed: f64,
}

/// Lets one group of leaves feel this tick's footsteps.
///
/// The group acts as one: feet near any leaf are felt by all of them.
pub(crate) fn react(id: &str, plants: &mut Plants, roots: &[Vec3], movers: &[Mover], events: &mut Vec<Event>) {
    let near = |mover: &&Mover| roots.iter().any(|root| root.distance(mover.at) <= NEAR);

    if let Some(mover) = movers.iter().filter(near).find(|mover| mover.speed >= FAST) {
        startle(id, plants, &mover.who, events);
        return;
    }

    // Walking past does not shut an open leaf, but it does not calm a shut one.
    if movers.iter().any(|mover| near(&mover)) {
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
