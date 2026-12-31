//! The lines that differ from another version: the old above the new.

use leptoskit::prelude::*;
use rpg_script::{Change, Comparison, Part, Words};

use crate::ask::Ask;
use crate::page::{BUTTON, Desk, QUIET, part};

impl Desk {
    /// The changes that nobody has kept yet.
    pub(crate) fn changes(&self) -> Vec<Change> {
        self.kept.with(|kept| {
            self.compared.with(|compared| {
                let changes = compared.iter().flat_map(|compared| &compared.changes);

                changes.filter(|change| !kept.contains(change)).cloned().collect()
            })
        })
    }

    fn change(&self, line: &str) -> Option<Change> {
        self.changes().into_iter().find(|change| change.line == line)
    }

    /// Is content with the new words. They are in the file already, so this
    /// only takes them off the page, until they change again.
    pub(crate) fn keep(&self, line: &str) {
        let Some(change) = self.change(line).filter(|_| self.is_free()) else {
            return;
        };

        self.leave(line);
        self.kept.update(|kept| kept.push(change));
        self.to_here.request();
    }

    /// Goes back to the old words.
    pub(crate) fn revert(&self, line: &str) {
        let has_old = self.change(line).is_some_and(|change| change.old.is_some());

        if let Some((_, revision)) = self.line(line).filter(|_| has_old && self.is_free()) {
            self.ask(Ask::PutBack { line: line.to_owned(), revision });
        }
    }
}

pub(crate) fn page(desk: &Desk, compared: &Comparison) -> Element {
    let changes = desk.changes();
    let kept = compared.changes.len() - changes.len();
    let many = match (changes.len(), kept) {
        (0, 0) => format!("Every line says the same as in {}.", compared.with),
        (0, _) => "That was all of them.".to_owned(),
        (1, _) => format!("One line differs from {}.", compared.with),
        (many, _) => format!("{many} lines differ from {}.", compared.with),
    };
    let keys = "K keeps the new words, P puts the old ones back, and Enter opens the line to write it yourself.";

    View()
        .class("w-full gap-3")
        .child(Text(many).class("text-base text-stone-900"))
        .child(Text(keys).class(QUIET))
        .children(changes.iter().map(|change| self::change(desk, change)))
}

fn change(desk: &Desk, change: &Change) -> Element {
    let new = desk.line(&change.line).map(|(line, _)| part(desk, &Part::Line(line)));
    let button = |label: &str, act: fn(&Desk, &str)| {
        let (desk, line) = (desk.clone(), change.line.clone());

        // There are as many of each as there are changes.
        Button(label.to_owned())
            .aria_label(format!("{label}: {line}"))
            .class(BUTTON)
            .on_press(move || act(&desk, &line))
    };
    let is_open = desk.open.with(|open| open.as_ref().is_some_and(|open| open.line == change.line));
    let is_new = change.old.is_none();
    let is_gone = change.new.is_none();
    let buttons = (!is_open).then(|| {
        View()
            .class("flex-row flex-wrap gap-2 px-2")
            .child(button("Keep", Desk::keep))
            .children((!is_new && !is_gone).then(|| button("Put back", Desk::revert)))
            .children((!is_gone).then(|| button("Edit", Desk::open)))
    });

    View()
        .key(&change.line)
        .class("w-full gap-1 pt-3 border-t border-stone-300")
        .child(words("Before", change.old.as_ref(), "There was no such line."))
        .children(new)
        .children(is_gone.then(|| {
            Text(format!("Now: {} has gone.", change.line)).class("px-2 text-base font-semibold text-stone-900")
        }))
        .children(buttons)
}

fn words(when: &str, words: Option<&Words>, none: &str) -> Element {
    let how = words.and_then(|words| words.how.as_ref()).map(|how| format!(" ({how})")).unwrap_or_default();

    View().class("gap-1 px-2 border-l-2 border-red-800").child(Text(format!("{when}{how}")).class(QUIET)).child(
        Text(words.map_or_else(|| none.to_owned(), |words| words.says.clone()))
            .class("font-serif text-lg leading-7 text-stone-600"),
    )
}
