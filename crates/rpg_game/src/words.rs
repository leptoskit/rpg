//! The words on the screen, worked out once a frame and then drawn: by the
//! engine in the window, and by the film with the letters of `rpg-look`.

use leptoskit_native::Element;
use leptoskit_native::components::{Text, View};
use rpg_core::{HERO, Shown};

use crate::boy::Boy;
use crate::play::{Cover, Game};
use crate::things::MOVES;

/// The longest line, in letters.
const LONGEST: usize = 64;

/// How wide a letter is about, and how high a line, as parts of the picture. Only to keep words clear of him.
const LETTER: f32 = 0.0085;
const LINE: f32 = 0.04;

/// Something to read. Across and down are from 0 to 1.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Words {
    /// What drew this. In the top left corner.
    Label(Vec<String>),
    /// For whoever looks for what is wrong. In the top right corner, on a plate.
    Panel(Vec<String>),
    /// One line, beside the thing it is about.
    Prompt {
        at: (f32, f32),
        /// Whether there is a mark there. It is never anywhere but on the thing.
        has_mark: bool,
        line: String,
        /// The line ends there, and does not begin there.
        is_left: bool,
        /// How much of the holding is done, from 0 to 1.
        held: Option<f32>,
    },
    /// What is said, and what he can answer. In the middle, at the bottom.
    Spoken(Vec<String>),
    /// Nothing but dark, until the picture is there.
    Cover,
}

/// Everything there is to read now.
pub(crate) fn words(game: &Game, aspect: f32) -> Vec<Words> {
    if game.cover != Cover::Off {
        return vec![Words::Cover];
    }

    let mut words = Vec::new();
    let spoken = spoken(game);

    // Under the rest, because it darkens the picture.
    if !spoken.is_empty() {
        words.push(Words::Spoken(spoken));
    }

    words.push(Words::Label(label(game)));
    words.extend(prompt(game, aspect));

    if game.has_panel {
        words.push(Words::Panel(panel(game)));
    }

    words
}

/// What drew this, and what is not what it seems.
fn label(game: &Game) -> Vec<String> {
    let mut lines = vec!["ENGINE, the game".to_owned()];

    for line in &game.moment_status {
        lines.extend(wrap(line));
    }

    if game.paused {
        lines.push("PAUSED  (P play · . one tick · C fly · M save moment)".to_owned());
    }

    if let Some((notice, _)) = &game.notice {
        lines.extend(wrap(notice));
    }

    if game.has_panel {
        lines.extend(wrap(&format!("Not drawn: {}, and all below.", undrawn(game).join(", "))));
        lines.extend(game.not_drawn.iter().flat_map(|line| wrap(line)));
    }

    lines
}

/// Everyone the rules have in the village and nobody has made a model of.
pub(crate) fn undrawn(game: &Game) -> Vec<String> {
    let cast = game.rules.view.cast.iter().filter(|person| !game.is_drawn(&person.id));
    cast.map(|person| person.name.clone()).collect()
}

/// What the button does, by the thing it does it to.
fn prompt(game: &Game, aspect: f32) -> Option<Words> {
    let view = &game.rules.view;

    if view.scene.as_ref().is_some_and(|scene| scene.options.iter().any(|option| option.words.is_some())) {
        return None;
    }

    // His hands are not free yet, whatever the rules say.
    if game.people.boy.as_ref().is_some_and(Boy::is_busy) {
        return None;
    }

    let prompt = view.prompts.get(game.rules.picked)?;
    let how = if prompt.hold_ticks > 0 { "hold E" } else { "E" };
    let words = if prompt.text.is_empty() { &prompt.verb } else { &prompt.text };
    let mut line = format!("{how}   {words}");

    if view.prompts.len() > 1 {
        line += &format!("   {}/{}", game.rules.picked + 1, view.prompts.len());
    }

    let thing = game.place_of(&prompt.target).and_then(|at| game.on_screen(at, aspect));
    let long = line.chars().count();
    let (at, has_mark, is_left) = beside(thing, long, game.boy_on_screen(aspect));
    let at = (at.0, below(at, long, is_left, game.faces_on_screen(aspect)));
    let held = view.held_seconds.map(|[held, long]| part(held, long));
    Some(Words::Prompt { at, has_mark, line, is_left, held })
}

/// How far down the line goes so that it is not over a face: where it is, or right under the face. `faces` are the left,
/// the top, the right and the bottom of each.
#[expect(clippy::cast_precision_loss, reason = "lines are short")]
fn below((across, down): (f32, f32), letters: usize, is_left: bool, faces: impl IntoIterator<Item = [f32; 4]>) -> f32 {
    let long = (letters + 3) as f32 * LETTER;
    let (left, right) = if is_left { (across - long, across) } else { (across, across + long) };
    faces.into_iter().fold(down, |down, [face_left, top, face_right, bottom]| {
        let is_over = left < face_right && right > face_left && down - LINE < bottom && down + LINE > top;
        if is_over { bottom + LINE } else { down }
    })
}

#[expect(clippy::cast_possible_truncation, reason = "it is from 0 to 1")]
fn part(done: f64, all: f64) -> f32 {
    (done / all.max(f64::EPSILON)).clamp(0.0, 1.0) as f32
}

/// Where the line goes, whether it has a mark, and whether it is to the left of it. The mark is on the thing. A thing
/// that is behind him or out of the picture has none, and then the line is at his side.
#[expect(clippy::cast_precision_loss, reason = "lines are short")]
fn beside(thing: Option<(f32, f32)>, letters: usize, boy: Option<[f32; 3]>) -> ((f32, f32), bool, bool) {
    let long = (letters + 3) as f32 * LETTER;
    let [left, right, top] = boy.unwrap_or([0.5, 0.5, 1.0]);
    let in_picture = |(across, down): &(f32, f32)| (0.02..0.98).contains(across) && (0.05..0.8).contains(down);
    let behind_him = |(across, down): &(f32, f32)| *down > top && (left..right).contains(across);

    let Some((across, down)) = thing.filter(|at| in_picture(at) && !behind_him(at)) else {
        return ((right.clamp(0.02, 0.98 - long), (top + 0.12).clamp(0.12, 0.72)), false, false);
    };
    // To the side with room for it, clear of him.
    let runs_into_him = down + LINE > top && across < left && across + long > left;
    let is_left = across > long + 0.02 && (runs_into_him || across + long > 0.98);
    ((across, down), true, is_left)
}

/// Who is speaking, what they say, and what he can answer.
fn spoken(game: &Game) -> Vec<String> {
    let Some(scene) = &game.rules.view.scene else { return Vec::new() };
    let mut lines = Vec::new();

    if let (Some(who), Some(says)) = (&scene.who, &scene.says) {
        let cast = &game.rules.view.cast;
        let name = cast.iter().find(|person| person.id == *who).map_or(who.as_str(), |person| &person.name);
        let is_drawn = game.is_drawn(who);
        // The stress is for whoever speaks it. There is one kind of letters here.
        let says = says.replace('*', "");
        // Nobody has given the boy a name yet.
        let speaker = match (who == HERO, is_drawn) {
            (true, _) => String::new(),
            (false, true) => format!("{name}: "),
            (false, false) => format!("{name} (not drawn): "),
        };
        lines.extend(wrap(&format!("{speaker}{says}")));
    }

    for (number, option) in (1..).zip(scene.options.iter().filter(|option| option.words.is_some())) {
        let words = option.words.as_deref().unwrap_or_default();
        lines.push(format!("{} {number}. {words}", if option.current { ">" } else { " " }));
    }

    lines
}

/// What is going on underneath.
fn panel(game: &Game) -> Vec<String> {
    let view = &game.rules.view;
    let mut lines = game.timing.borrow().lines();
    lines.push(format!("Tick {}  {:.1} s  hash {}", view.tick, view.seconds, view.hash));

    if let Some(hero) = view.cast.iter().find(|person| person.id == HERO) {
        let near =
            hero.near.as_ref().map_or_else(String::new, |near| format!("  {:.1} m from {}", near.metres, near.id));
        lines.push(format!("At {:.2}, {:.2}{near}", hero.at.x, hero.at.y));
        lines.push(format!("Looks at {}", hero.looking_at.as_deref().unwrap_or("nothing")));

        if !hero.carrying.is_empty() {
            lines.push(format!("Carries {}", hero.carrying.join(", ")));
        }

        let nearest =
            view.things.iter().min_by(|one, other| hero.at.distance(one.at).total_cmp(&hero.at.distance(other.at)));

        if let Some(thing) = nearest {
            lines.push(format!(
                "Nearest: {}, {:.1} m, {}",
                thing.id,
                hero.at.distance(thing.at),
                thing.is.as_deref().unwrap_or("as it was"),
            ));

            // For what the game does not draw yet, this is the only place it shows.
            for shown in thing.shows.iter().filter(|shown| !is_drawn(&thing.id, shown)) {
                let mut what: Vec<_> = shown.node.iter().cloned().collect();
                what.extend(shown.moved.map(|by| format!("moved {:.2}, {:.2}, {:.2}", by.x, by.y, by.z)));
                what.extend(shown.turned.map(|by| format!("turned {:.0}, {:.0}, {:.0}", by.x, by.y, by.z)));
                what.extend(shown.hidden.then(|| "hidden".to_owned()));
                what.extend(shown.wet.then(|| "wet".to_owned()));
                what.extend(shown.mark.as_ref().map(|mark| format!("marked: {}", mark.what)));
                lines.extend(wrap(&format!("  not drawn: {}", what.join(", "))));
            }
        }
    }

    for (who, [left, right]) in &game.slides {
        lines.push(format!("Feet of {who} slide {:.0} and {:.0} mm", left * 1000.0, right * 1000.0));
    }

    if let Some(refused) = &game.rules.refused {
        lines.extend(wrap(&format!("Refused: {refused}")));
    }

    if game.camera.is_free {
        lines.push("Flying. R and F go up and down. C goes back to him.".to_owned());
    }

    lines.extend(wrap(crate::hands::HELP));
    lines
}

/// Whether the picture has it. The wet clay has a map of its own for each print.
fn is_drawn(thing: &str, shown: &Shown) -> bool {
    matches!(
        thing,
        "wall_clay" | "brown_hen" | "grey_hen" | "stepping_stones" | "shed_pod" | "bend_pod" | "home_pod" | "tide_twig"
    ) || shown.mark.is_none()
        && !shown.wet
        && (MOVES.contains(&thing) || crate::furniture::IDS.contains(&thing) || shown.hidden && shown.node.is_none())
}

/// Breaks a line between words.
fn wrap(text: &str) -> Vec<String> {
    let mut lines = vec![String::new()];

    for word in text.split_whitespace() {
        let last = lines.len() - 1;

        if lines[last].is_empty() {
            word.clone_into(&mut lines[last]);
        } else if lines[last].chars().count() + word.chars().count() < LONGEST {
            lines[last] = format!("{} {word}", lines[last]);
        } else {
            lines.push(word.to_owned());
        }
    }

    lines
}

/// The words, for the engine to draw. It has one size of letters, and no soft edges: the shadow is a second line
/// under the first, and the dark under what is said is in steps.
pub(crate) fn screen(words: Vec<Words>) -> Element {
    words.into_iter().fold(View().class("w-full h-full"), |screen, words| {
        screen.child(Element::memo(format!("{words:?}"), || drawn(words)))
    })
}

fn drawn(words: Words) -> Element {
    match words {
        Words::Cover => View().class("absolute left-0 top-0 w-full h-full bg-black"),
        Words::Label(lines) => column(lines, "absolute left-4 top-3"),
        Words::Panel(lines) => column(lines, "absolute right-4 top-4 p-2 bg-black/60"),
        Words::Prompt { at: (across, down), has_mark, line, is_left, held } => {
            let at = format!("top-[{:.2}%]", down * 100.0);
            let at = if is_left {
                format!("absolute right-[{:.2}%] {at} flex-row-reverse", (1.0 - across) * 100.0)
            } else {
                format!("absolute left-[{:.2}%] {at} flex-row", across * 100.0)
            };
            let line = View().class("flex-col px-2 rounded-md bg-black/50").child(shaded(line));
            let line = match held {
                Some(held) => line.child(View().class(format!("h-[2px] w-[{:.0}px] bg-white", held * 96.0))),
                None => line,
            };
            let mark = View().class(if has_mark { "w-2 h-2 mt-2 bg-white" } else { "w-2 h-2" });
            View().class(format!("{at} gap-3")).child(mark).child(line)
        }
        Words::Spoken(lines) => {
            const STEPS: u8 = 12;
            let dark = (0..STEPS)
                .fold(View().class("absolute left-0 bottom-0 w-full h-[30%] flex-col"), |dark, step| {
                    dark.child(View().class(format!("w-full flex-1 bg-black/{}", step * 5)))
                });
            let said = View().class("absolute left-0 bottom-8 w-full flex-col items-center");
            View()
                .class("absolute left-0 top-0 w-full h-full")
                .child(dark)
                .child(said.child(column(lines, "items-center")))
        }
    }
}

fn column(lines: Vec<String>, class: &str) -> Element {
    lines.into_iter().fold(View().class(format!("flex-col {class}")), |column, line| column.child(shaded(line)))
}

/// A line with a shadow.
fn shaded(line: String) -> Element {
    let shadow = Text(line.clone()).class("absolute left-[1px] top-[1px] h-6 text-black text-sm");
    View().class("relative h-6").child(shadow).child(Text(line).class("h-6 text-white text-sm"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_mark_is_on_its_thing_or_there_is_none() {
        let boy = Some([0.25, 0.42, 0.4]);
        assert_eq!(beside(Some((0.6, 0.5)), 12, boy), ((0.6, 0.5), true, false));
        assert_eq!(beside(Some((0.2, 0.5)), 12, boy), ((0.2, 0.5), true, true), "left of him");
        assert_eq!(beside(Some((0.3, 0.2)), 12, boy), ((0.3, 0.2), true, false), "over his head");
        assert_eq!(beside(Some((0.95, 0.5)), 12, boy), ((0.95, 0.5), true, true), "at the edge");

        // Behind him, out of the picture, and behind the camera.
        for thing in [Some((0.3, 0.5)), Some((1.4, 0.5)), None] {
            let (at, has_mark, is_left) = beside(thing, 12, boy);
            assert_eq!((at.0, has_mark, is_left), (0.42, false, false), "{thing:?}");
        }
    }

    #[test]
    fn a_line_goes_under_a_face() {
        let face = [0.5, 0.2, 0.6, 0.35];
        assert_eq!(below((0.45, 0.3), 12, false, [face]), 0.35 + LINE);
        assert_eq!(below((0.65, 0.3), 12, false, [face]), 0.3, "beside it");
        assert_eq!(below((0.65, 0.3), 12, true, [face]), 0.35 + LINE, "it ends there");
        assert_eq!(below((0.45, 0.6), 12, false, [face]), 0.6, "far under it");
    }

    #[test]
    fn a_long_line_breaks_between_words_and_loses_none() {
        let text = "word ".repeat(40);
        let lines = wrap(&text);
        assert!(lines.iter().all(|line| line.len() <= LONGEST), "{lines:?}");
        assert_eq!(lines.join(" "), text.trim());
    }
}
