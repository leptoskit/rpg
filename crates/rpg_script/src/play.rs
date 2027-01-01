//! Plays the story, to see how it goes for somebody who is really there.

use std::thread;

use rpg_core::autoplay::{Player, Style};
use rpg_core::{Content, HERO, Scenario, TICKS_PER_SECOND, ticks};

/// How long the automatic player gets, in seconds of the game.
const PATIENCE: f64 = 1800.0;

/// The scenario where the whole story starts.
pub const BEGINNING: &str = "quest1-start";

/// How long he can go with nothing in reach before he is bored, in seconds.
const BORED: f64 = 15.0;

/// A stretch of a game with nothing in reach.
#[derive(Clone, Debug, Default)]
pub struct Empty {
    /// How long it was.
    pub ticks: u64,
    /// When it was over, and where the boy was by then.
    until: u64,
    near: String,
}

impl Empty {
    /// How long, from when, and up to where.
    #[must_use]
    pub fn words(&self, content: &Content) -> String {
        let (long, from) = (seconds(self.ticks), seconds(self.until - self.ticks));

        format!("for {long:.1} s, from {from:.1} s, up to {}", content.name(&self.near))
    }
}

/// How a game went, apart from the story.
#[derive(Clone, Debug)]
pub struct Played {
    /// Whether he got to the end.
    pub finished: bool,
    /// How many ticks he could only look.
    pub held: u64,
    /// The longest he had to stay in one place.
    pub longest: u64,
    /// The longest he had nothing to touch.
    pub empty: Empty,
}

/// Plays until the story is finished, or for as long as anybody would.
pub fn play(content: &Content, scenario: &mut Scenario, player: &Player) -> Played {
    let last = scenario.state.tick + u64::from(ticks(PATIENCE));
    let (mut held, mut longest, mut now) = (0, 0, 0);
    let (mut empty, mut nothing) = (Empty::default(), 0);

    while !Player::is_finished(&scenario.state) && scenario.state.tick < last {
        let action = player.decide(&scenario.state, content);
        scenario.step(content, action.as_ref());

        now = if scenario.state.is_held(content) { now + 1 } else { 0 };
        held += u64::from(now > 0);
        longest = longest.max(now);
        nothing = if scenario.state.has_something_to_do(content) { 0 } else { nothing + 1 };

        if nothing > empty.ticks {
            let near = scenario.state.view_person(content, HERO).and_then(|hero| hero.near);

            empty = Empty {
                ticks: nothing,
                until: scenario.state.tick,
                near: near.map_or_else(String::new, |near| near.id),
            };
        }
    }

    Played { finished: Player::is_finished(&scenario.state), held, longest, empty }
}

/// Every stretch of the story that is too long with nothing in reach. Whoever
/// touches nothing on the way has to pass all of it, and so does whoever has
/// already touched everything.
///
/// The players don't wait for each other: one game takes seconds.
#[must_use]
pub fn find_boredom(content: &Content, start: &Scenario) -> Vec<String> {
    let players = Player::all(content);
    let games = |player: &Player| play(content, &mut start.clone(), player).empty;

    let empties: Vec<Empty> = thread::scope(|scope| {
        let running: Vec<_> = players.iter().map(|player| scope.spawn(|| games(player))).collect();

        running.into_iter().map(|game| game.join().unwrap_or_else(|panic| std::panic::resume_unwind(panic))).collect()
    });

    let is_too_long = |empty: &Empty| empty.ticks > u64::from(ticks(BORED));
    let mut problems: Vec<String> = players
        .iter()
        .zip(empties)
        .filter(|(_, empty)| is_too_long(empty))
        .map(|(player, empty)| {
            format!("a {} player has nothing in reach {}. {BORED} s is the most", style(player), empty.words(content))
        })
        .collect();

    problems.dedup();
    problems
}

/// What to call the way somebody plays.
#[must_use]
pub fn style(player: &Player) -> &'static str {
    match player.style {
        Style::Careful => "careful",
        Style::Curious => "curious",
        Style::Hasty => "hasty",
        Style::Clumsy => "clumsy",
    }
}

fn seconds(ticks: u64) -> f64 {
    ticks as f64 / f64::from(TICKS_PER_SECOND)
}
