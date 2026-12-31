//! The page, with the keyboard and nothing else, and without a server.

use std::path::Path;
use std::sync::{Arc, Mutex};

use leptoskit::prelude::*;
use leptoskit::reactive::Owner;
use leptoskit::remember::ScreenState;
use leptoskit_testing::{Finder, WidgetTester};
use rpg_script::{Library, Lines, Part, Refusal, Saved, Script};
use rpg_studio::ask::Ask;
use rpg_studio::page::{Desk, Page};

const MUM: &str = "Q2-310";

/// Only what is on the screen can be found, so the screen is as tall as the page.
const TALL: f32 = 30_000.0;

/// The page with the real quests on it, and everything it has asked.
struct Bench {
    tester: WidgetTester,
    desk: Desk,
    script: Script,
    asked: Arc<Mutex<Vec<Ask>>>,
    _owner: Owner,
}

impl Bench {
    /// Opened at the quest with [`MUM`] in it.
    fn new(width: f32) -> Self {
        let folder = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content");
        let library = Library::open(Some(folder)).expect("the content");
        let script = Script::read(&library, &Lines::default()).expect("a script");
        let asked = Arc::new(Mutex::new(Vec::new()));

        let owner = Owner::new();
        owner.set();
        let desk = {
            let asked = Arc::clone(&asked);

            Desk::new(move |_, ask| asked.lock().expect("nothing has panicked").push(ask))
        };
        desk.read(script.clone());

        let screen = owner.with(ScreenState::new);
        owner.with(|| screen.provide());
        let tester = {
            let (owner, desk) = (owner.clone(), desk.clone());

            WidgetTester::new(move || owner.with(|| screen.build(|| Page(desk.clone()))), width, TALL)
        };
        let mut bench = Self { tester: tester.expect("a page"), desk, script, asked, _owner: owner };
        bench.tester.tap(&Finder::text(&bench.script.quests[1].title)).expect("the second quest");

        bench
    }

    fn press(&mut self, id: &str, key: &str) {
        self.tester.press_key(&Finder::test_id(id), KeyPress::new(key)).expect(key);
    }

    /// Opens a line, as Enter does.
    fn open(&mut self, id: &str) {
        self.tester.tap(&Finder::test_id(id)).expect(id);
    }

    fn press_in_words(&mut self, key: &str) {
        self.tester.press_key(&Finder::label("What Mum says"), KeyPress::new(key)).expect(key);
    }

    fn write(&mut self, says: &str) {
        self.desk.words().write(says);
        self.tester.pump();
    }

    fn asked(&self) -> Vec<Ask> {
        self.asked.lock().expect("nothing has panicked").clone()
    }

    fn is_shown(&self, text: &str) -> bool {
        self.tester.find(&Finder::text(text)).is_ok()
    }

    fn is_open(&self) -> bool {
        self.tester.find(&Finder::label("What Mum says")).is_ok()
    }

    fn says(&self) -> String {
        line(&mut self.script.clone(), MUM).says.clone()
    }

    fn revision(&self) -> String {
        self.script.quests[1].revision.clone()
    }

    fn answer(&mut self, answer: Result<Option<Saved>, Refusal>) {
        let ask = self.asked().pop().expect("something was asked");
        self.desk.read(self.script.clone());
        self.desk.answer(&ask, answer);
        self.tester.pump();
    }
}

/// A line that isn't in a choice.
fn line<'a>(script: &'a mut Script, id: &str) -> &'a mut rpg_script::Line {
    fn find<'a>(parts: &'a mut [Part], id: &str) -> Option<&'a mut rpg_script::Line> {
        parts.iter_mut().find_map(|part| match part {
            Part::Line(line) => (line.id == id).then_some(line),
            Part::Fork(fork) => fork.ways.iter_mut().find_map(|way| find(&mut way.parts, id)),
            Part::Stage(_) => None,
        })
    }

    script
        .quests
        .iter_mut()
        .flat_map(|quest| &mut quest.scenes)
        .find_map(|scene| find(&mut scene.parts, id))
        .expect("it is in the quests")
}

fn saved(says: &str) -> Saved {
    Saved {
        file: String::new(),
        said: String::new(),
        says: says.to_owned(),
        how: None,
        warning: None,
        prologue: Some("prologue.md:1 has to change".to_owned()),
    }
}

#[test]
fn enter_saves_what_was_written() {
    let mut bench = Bench::new(1000.0);
    bench.open(MUM);
    bench.write("You can have whatever he leaves.");
    bench.press_in_words("Enter");

    let how = String::new();
    let says = "You can have whatever he leaves.".to_owned();
    let revision = bench.revision();
    assert_eq!(bench.asked(), [Ask::Save { line: MUM.to_owned(), says: says.clone(), how, revision }]);
    assert!(bench.is_open(), "it stays until it is saved");

    // Nothing is asked twice.
    bench.press_in_words("Enter");
    assert_eq!(bench.asked().len(), 1);

    line(&mut bench.script, MUM).says.clone_from(&says);
    bench.answer(Ok(Some(saved(&says))));
    assert!(!bench.is_open());
    assert!(bench.is_shown(&says));
    assert!(bench.is_shown(
        "Q2-310 is saved, and it is yours. The story's own page has to say so too, or `rpg check` will fail. \
         prologue.md:1 has to change"
    ));
}

#[test]
fn escape_puts_it_back() {
    let mut bench = Bench::new(1000.0);
    bench.open(MUM);
    bench.write("Something else.");
    bench.press_in_words("Escape");

    assert!(!bench.is_open());
    assert!(bench.is_shown(&bench.says()));
    assert_eq!(bench.asked(), []);

    // And nothing of it is left when the line is opened again.
    bench.open(MUM);
    bench.press_in_words("Enter");
    assert_eq!(bench.asked(), []);
    assert!(!bench.is_open());
}

#[test]
fn a_refusal_is_shown_and_loses_nothing() {
    let mut bench = Bench::new(1000.0);
    bench.open(MUM);
    bench.write("Something else.");
    bench.press_in_words("Enter");
    line(&mut bench.script, MUM).says = "Somebody was here.".to_owned();
    bench.script.quests[1].revision = "new".to_owned();
    bench.answer(Err(Refusal::Stale("the file has changed".to_owned())));

    assert!(bench.is_shown("the file has changed. Nothing was saved."));
    assert!(bench.is_open());
    assert!(bench.is_shown("Somebody was here."));

    // Having been told, it can be saved over that.
    bench.press_in_words("Enter");
    assert!(matches!(
        bench.asked().last(),
        Some(Ask::Save { says, revision, .. }) if says == "Something else." && revision == "new"
    ));
}

#[test]
fn another_line_waits_until_this_one_is_saved() {
    let mut bench = Bench::new(1000.0);
    let other = bench.script.quests[1].lines()[0].id.clone();
    bench.open(MUM);
    bench.write("Something else.");
    bench.open(&other);

    assert!(bench.is_open());
    assert!(bench.is_shown("Save Q2-310 first, or put it back."));
}

#[test]
fn a_locked_line_is_unlocked_before_it_is_changed() {
    let mut bench = Bench::new(1000.0);
    let lock = Ask::Lock { line: MUM.to_owned(), revision: bench.revision() };
    bench.press(MUM, "l");
    assert_eq!(bench.asked(), [lock]);

    line(&mut bench.script, MUM).locked = true;
    bench.answer(Ok(None));
    bench.open(MUM);
    assert!(!bench.is_open(), "there is nothing to write in");

    bench.tester.tap(&Finder::text("Unlock")).expect("a way to unlock it");
    assert_eq!(bench.asked().last(), Some(&Ask::Unlock { line: MUM.to_owned() }));
    line(&mut bench.script, MUM).locked = false;
    bench.answer(Ok(None));
    assert!(bench.is_open());
}

#[test]
fn a_long_line_is_pointed_out_and_pasted_lines_are_joined() {
    let mut bench = Bench::new(1000.0);
    bench.open(MUM);
    bench.write("one two three four five six seven\n\n eight nine ten eleven twelve thirteen fourteen");
    assert!(!bench.is_shown("That is 15 words. Over 14 is a lot to say at once."));

    bench.write("one two three four five six seven\neight nine ten eleven twelve thirteen fourteen fifteen");
    assert!(bench.is_shown("That is 15 words. Over 14 is a lot to say at once."));
    bench.press_in_words("Enter");
    assert!(matches!(bench.asked().last(), Some(Ask::Save { says, .. }) if says.contains("seven eight")));
}

#[test]
fn nothing_is_wider_than_a_phone() {
    let mut bench = Bench::new(400.0);
    bench.open(MUM);

    for line in bench.script.quests[1].lines().into_iter().filter(|line| line.id != MUM) {
        let frame = bench.tester.find(&Finder::test_id(&line.id)).expect("a line").frame;
        assert!(frame.x >= 0.0 && frame.x + frame.width <= 400.0, "{}: {frame:?}", line.id);
    }

    for button in ["Save", "Put it back", "Lock", "Next draft"] {
        let frame = bench.tester.find(&Finder::text(button)).expect(button).frame;
        assert!(frame.x >= 0.0 && frame.x + frame.width <= 400.0, "{button}: {frame:?}");
    }
}
