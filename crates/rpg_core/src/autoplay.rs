//! A player made of a few rules, to prove that the quest can be finished.
//!
//! It gets the same [`State`] a person sees and answers with the same
//! [`Action`]s a person has. It keeps no memory of its own, so it can take over
//! any scenario at any moment.

use crate::{Action, Content, Going, HERO, Heading, Pace, State};

const QUEST: &str = "q1";
const LEAVES: &str = "leaf_patch";
const PATH: &str = "shed_to_spring";

/// The first choice, where the branches are.
pub const FIRST_CHOICE: &str = "q1_first_pit";

const STEP: &str = "shed_step";

/// How it goes about things.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Style {
    /// Runs only where no leaf can feel it.
    Careful,
    /// Runs at the leaves twice, runs all the way home, and then waits.
    Hasty,
}

/// Plays Quest 1.
#[derive(Clone, Debug)]
pub struct Player {
    /// The pit to call out in the first scene.
    pub pit: String,
    /// Whether to walk or run.
    pub style: Style,
}

impl Player {
    /// One player for each pit and each style: together, every way through.
    #[must_use]
    pub fn all(content: &Content) -> Vec<Self> {
        let pits = content.options(FIRST_CHOICE);
        let styles = [Style::Careful, Style::Hasty];

        pits.iter().flat_map(|pit| styles.map(|style| Self { pit: (*pit).to_owned(), style })).collect()
    }

    /// Whether there is nothing left to do.
    #[must_use]
    pub fn is_finished(state: &State) -> bool {
        state.quests.get(QUEST).is_some_and(|step| step == "done") && state.flags.contains("shy_leaf_planted")
    }

    /// What to do this tick. `None` is to carry on as before.
    #[must_use]
    pub fn decide(&self, state: &State, content: &Content) -> Option<Action> {
        if let Some(choice) = state.choice(content) {
            return self.pick(state, content, choice.things().collect());
        }

        // Somebody is talking to him, or he is showing them the leaf.
        if state.scene.as_ref().and_then(|playing| content.scene(&playing.scene)).is_some_and(|scene| scene.holds) {
            return None;
        }

        match state.quests.get(QUEST).map(String::as_str) {
            Some("fetch") => self.fetch(state, content),
            Some("carry") => self.carry(state, content),
            _ => None,
        }
    }

    fn pick(&self, state: &State, content: &Content, options: Vec<&str>) -> Option<Action> {
        let wanted = options.iter().find(|option| **option == self.pit).or(options.first())?;

        if state.prompt(content).is_some_and(|prompt| prompt.target == *wanted) {
            return Some(Action::Use);
        }

        let look = Heading::toward(wanted);

        (state.hero().look.as_ref() != Some(&look)).then_some(Action::Look(look))
    }

    fn fetch(&self, state: &State, content: &Content) -> Option<Action> {
        let frights = state.plants.get(LEAVES)?.startled.get(HERO).copied().unwrap_or(0);
        let is_open = state.plants.get(LEAVES)?.any_open();
        let distance = state.distance(content, HERO, LEAVES)?;
        let is_clumsy = self.style == Style::Hasty && frights < 2;

        if !is_clumsy && state.prompt(content).is_some() {
            return Some(Action::Use);
        }

        // The end of the path is a little closer than this, and just too far
        // away to frighten a leaf.
        if distance > 6.0 {
            return follow(state, content, PATH, false);
        }

        match (is_open, is_clumsy) {
            // Nothing opens while anyone is moving.
            (false, _) => stand_still(state),
            (true, false) => go(state, Pace::Walk, LEAVES),
            (true, true) => go(state, Pace::Run, LEAVES),
        }
    }

    fn carry(&self, state: &State, content: &Content) -> Option<Action> {
        let is_open = state.plant("shy_leaf")?.any_open();
        let is_home = state.distance(content, HERO, STEP)? <= 2.0;

        match self.style {
            Style::Hasty if !is_home => follow(state, content, PATH, true),
            Style::Careful if is_open => walk_home(state, content),
            _ => stand_still(state),
        }
    }
}

/// Asks to go somewhere, unless he is already on his way.
fn go(state: &State, pace: Pace, to: &str) -> Option<Action> {
    let going = Going { heading: Heading::toward(to), pace };

    (state.hero().going.as_ref() != Some(&going)).then_some(Action::Go(going))
}

fn stand_still(state: &State) -> Option<Action> {
    state.hero().going.is_some().then_some(Action::Stop)
}

fn walk_home(state: &State, content: &Content) -> Option<Action> {
    go(state, Pace::Walk, next_on_path(state, content, PATH, true)?)
}

fn follow(state: &State, content: &Content, path: &str, backwards: bool) -> Option<Action> {
    go(state, Pace::Run, next_on_path(state, content, path, backwards)?)
}

/// The next spot along a path, from wherever he is.
fn next_on_path<'a>(state: &State, content: &'a Content, path: &str, backwards: bool) -> Option<&'a str> {
    let mut spots: Vec<&str> = content.place(state).paths.get(path)?.iter().map(String::as_str).collect();

    if backwards {
        spots.reverse();
    }

    let distance = |spot: &str| state.distance(content, HERO, spot).unwrap_or(f64::INFINITY);
    let nearest = (0..spots.len()).min_by(|one, other| distance(spots[*one]).total_cmp(&distance(spots[*other])))?;
    let Some(next) = spots.get(nearest + 1) else {
        return Some(spots[nearest]);
    };

    // On to the next once he is as good as at this one, or already past it:
    // closer to the next than the two spots are to each other.
    let at = |spot: &str| content.place(state).spots.get(spot).map(|spot| spot.at);
    let gap = at(spots[nearest])?.distance(at(next)?);
    let is_done_here = distance(spots[nearest]) <= 1.0 || distance(next) <= gap;

    Some(if is_done_here { next } else { spots[nearest] })
}
