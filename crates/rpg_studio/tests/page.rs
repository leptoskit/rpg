//! The page, with the keyboard and nothing else, and without a server.

use std::path::Path;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use leptoskit::prelude::*;
use leptoskit::reactive::Owner;
use leptoskit::remember::ScreenState;
use leptoskit_testing::{Finder, WidgetTester};
use leptoskit_web::MemoryDom;
use rpg_moment::mark::{Group, Kind, Mark, MarkId, Source, at_line};
use rpg_script::{Change, Comparison, Library, Lines, Part, Refusal, Saved, Script, Words};
use rpg_studio::ask::{Answer, Ask, Papers, Preview};
use rpg_studio::page::{Desk, Page};

const MUM: &str = "Q2-310";

/// Only what is on the screen can be found, so the screen is as tall as the page.
const TALL: f32 = 30_000.0;

/// The page with the real quests on it, and everything it has asked.
struct Bench {
    tester: WidgetTester,
    desk: Desk,
    script: Script,
    compared: Option<Comparison>,
    marks: Vec<Group>,
    asked: Arc<Mutex<Vec<Ask>>>,
    _owner: Owner,
}

impl Bench {
    /// Opened at the quest with [`MUM`] in it.
    fn new(width: f32) -> Self {
        let mut bench = Self::open_with(width, None, Vec::new());
        bench.tap(&bench.script.quests[1].title.clone());

        bench
    }

    fn open_with(width: f32, compared: Option<Comparison>, marks: Vec<Group>) -> Self {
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
        desk.read(papers(&script, compared.as_ref(), &marks));

        let screen = owner.with(ScreenState::new);
        owner.with(|| screen.provide());
        let tester = {
            let (owner, desk) = (owner.clone(), desk.clone());

            WidgetTester::new(move || owner.with(|| screen.build(|| Page(desk.clone()))), width, TALL)
        };

        Self { tester: tester.expect("a page"), desk, script, compared, marks, asked, _owner: owner }
    }

    fn tap(&mut self, text: &str) {
        self.tester.tap(&Finder::text(text)).expect(text);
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

    fn fill(&mut self, label: &str, text: &str) {
        self.tester.enter_text(&Finder::label(label), text).expect(label);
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

    fn answer(&mut self, answer: Result<Answer, Refusal>) {
        let ask = self.asked().pop().expect("something was asked");
        self.desk.read(papers(&self.script, self.compared.as_ref(), &self.marks));
        self.desk.answer(&ask, answer);
        self.tester.pump();
    }
}

fn papers(script: &Script, compared: Option<&Comparison>, marks: &[Group]) -> Papers {
    Papers {
        script: script.clone(),
        compared: compared.cloned(),
        marks: marks.to_vec(),
        problems: Vec::new(),
        sends: true,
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
        prologue: Some("prologue.md:1".to_owned()),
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
    bench.answer(Ok(Answer::Saved(saved(&says))));
    assert!(!bench.is_open());
    assert!(bench.is_shown(&says));
    assert!(bench.is_shown("Q2-310 is saved, and it is yours."));
}

/// [`Bench`] draws the page again after every event. A browser doesn't: it puts
/// a field back to what the page last said is in it, and only what follows a
/// signal moves. So this is the part of a browser that does that.
#[test]
fn a_field_keeps_every_letter() {
    let script = Bench::new(1000.0).script;
    let owner = Owner::new();
    let desk = owner.with(|| Desk::new(|_, _| {}));
    desk.read(papers(&script, None, &[]));
    let dom = MemoryDom::new();
    let _page = {
        let desk = desk.clone();

        dom.mount_element(move || Page(desk.clone()))
    };
    let type_in = |id: &str, text: &str| {
        for letter in text.chars() {
            let field = dom.find_by_attr("id", id).expect(id);
            let shown = dom.node_prop(field, "value").unwrap_or_default();
            dom.dispatch_input(field, &format!("{shown}{letter}"));
        }

        dom.node_prop(dom.find_by_attr("id", id).expect(id), "value")
    };
    let mut lines = script.lines().filter(|line| line.how.is_none()).map(|line| line.id.as_str());
    let (line, other) = (lines.next().expect("a line"), lines.next().expect("another"));
    let find = |id: &str| dom.find_by_testid(id).expect(id);

    dom.dispatch_event(find(other), &NativeEvent::Key(KeyPress::new("d")));
    assert_eq!(type_in("note", "too clever").as_deref(), Some("too clever"));

    let note = dom.find_by_attr("id", "note").expect("a field");
    dom.dispatch_event(note, &NativeEvent::Key(KeyPress::new("Escape")));
    dom.dispatch_click(find(line));
    assert_eq!(type_in("how", "slowly now").as_deref(), Some("slowly now"));
}

#[test]
fn how_a_line_is_said_can_be_written_too() {
    let mut bench = Bench::new(1000.0);
    bench.open(MUM);
    bench.fill("How it is said", "without turning round");
    bench.tester.press_key(&Finder::label("How it is said"), KeyPress::new("Enter")).expect("a field");
    assert!(matches!(&bench.asked()[..], [Ask::Save { how, .. }] if how == "without turning round"));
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
    bench.answer(Ok(Answer::Done));
    bench.open(MUM);
    assert!(!bench.is_open(), "there is nothing to write in");

    bench.tester.tap(&Finder::text("Unlock")).expect("a way to unlock it");
    assert_eq!(bench.asked().last(), Some(&Ask::Unlock { line: MUM.to_owned() }));
    line(&mut bench.script, MUM).locked = false;
    bench.answer(Ok(Answer::Done));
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

/// Marks about these lines, a group for each.
fn marks(lines: &[(&str, usize)]) -> Vec<Group> {
    let library =
        Library::open(Some(Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content"))).expect("the content");
    let mark = |line: &str, second: usize| {
        let moment = at_line(line, &library.files, &library.content, "abc1234").expect("a line");
        let mut mark = Mark::new(Source::Owner, Kind::Text, moment, Duration::from_secs(second as u64));
        mark.note = format!("{line} is wrong, {second}");

        mark
    };

    lines.iter().map(|(line, many)| Group { marks: (0..*many).map(|nth| mark(line, nth)).collect() }).collect()
}

fn ids(groups: &[Group]) -> Vec<MarkId> {
    groups.iter().flat_map(|group| &group.marks).map(|mark| mark.id.clone()).collect()
}

#[test]
fn a_line_that_nobody_likes_is_marked() {
    let mut bench = Bench::new(1000.0);
    bench.press(MUM, "d");
    bench.fill("What don't you like about it?", "too clever for a boy of eight");
    bench
        .tester
        .press_key(&Finder::label("What don't you like about it?"), KeyPress::new("Enter"))
        .expect("the same field");
    let note = "too clever for a boy of eight".to_owned();
    assert_eq!(bench.asked(), [Ask::Dislike { line: MUM.to_owned(), note }]);

    bench.marks = marks(&[(MUM, 1)]);
    bench.answer(Ok(Answer::Done));
    assert!(bench.is_shown("Q2-310 is marked. It waits under Marks."));
    assert!(!bench.is_shown("What don't you like about it?"));
    assert!(bench.is_shown("Marks (1)"));

    // From a line that is open too, without losing what is written in it.
    bench.open(MUM);
    bench.write("Something else.");
    bench.tap("I don't like this");
    bench.tap("Never mind");
    assert!(bench.is_open());
    bench.press_in_words("Enter");
    assert!(matches!(bench.asked().last(), Some(Ask::Save { says, .. }) if says == "Something else."));
}

#[test]
fn marks_are_sorted_with_the_keyboard_alone() {
    let mut bench = Bench::open_with(1000.0, None, marks(&[(MUM, 2), ("Q2-340", 1)]));
    bench.tap("Marks (3)");
    let ids = ids(&bench.marks);
    let (first, second, third) = (ids[0].as_str(), ids[1].as_str(), ids[2].as_str());
    assert!(bench.is_shown("3 marks about 2 things. What stops the game comes first."));

    bench.press(first, "ArrowDown");
    bench.press(second, "o");
    assert_eq!(bench.asked().pop(), Some(Ask::Split { mark: ids[1].clone() }));
    bench.answer(Err(Refusal::Wrong("no".to_owned())));
    assert!(bench.is_shown("no. Nothing was saved."));

    bench.press(first, "j");
    assert!(bench.is_shown("Go to the group that this belongs with, and press J."));
    bench.press(first, "Escape");
    assert!(!bench.is_shown("Go to the group that this belongs with, and press J."));
    bench.press(first, "j");
    bench.press(third, "j");
    assert_eq!(bench.asked().pop(), Some(Ask::Join { mark: ids[0].clone(), with: ids[2].clone() }));
    bench.answer(Ok(Answer::Done));

    // Enter opens the words that are there.
    bench.tester.tap(&Finder::test_id(first)).expect("a mark");
    let field = Finder::label("What is wrong with it?");
    bench.fill("What is wrong with it?", "shorter");
    bench.tester.press_key(&field, KeyPress::new("Enter")).expect("a field");
    assert_eq!(bench.asked().pop(), Some(Ask::Note { mark: ids[0].clone(), note: "shorter".to_owned() }));
    bench.answer(Ok(Answer::Done));

    bench.press(third, "Delete");
    assert_eq!(bench.asked().pop(), Some(Ask::Throw { mark: ids[2].clone() }));
    bench.marks.pop();
    bench.answer(Ok(Answer::Done));
    assert!(bench.is_shown("2 marks about one thing."));
}

#[test]
fn nothing_is_sent_before_it_is_shown() {
    let mut bench = Bench::open_with(1000.0, None, marks(&[(MUM, 1)]));
    bench.tap("Marks (1)");
    let id = ids(&bench.marks)[0].clone();
    assert!(!bench.is_shown("Send it, for anybody to read"));
    bench.press(id.as_str(), "s");
    assert_eq!(bench.asked(), [Ask::Preview { mark: id.clone() }]);

    let preview = Preview {
        mark: id.clone(),
        issue: None,
        title: Some("Q2-310, Mum".to_owned()),
        labels: vec!["mark".to_owned(), "text".to_owned()],
        posts: vec!["All of it, word for word".to_owned()],
        digest: "abc".to_owned(),
    };
    bench.answer(Ok(Answer::Preview(preview)));
    assert!(bench.is_shown("All of it, word for word"));
    assert!(bench.is_shown("This would be a new issue. Anybody can read it."));
    bench.tap("Send it, for anybody to read");
    assert_eq!(bench.asked().last(), Some(&Ask::Send { mark: id, digest: "abc".to_owned() }));

    bench.marks.clear();
    bench.answer(Ok(Answer::Sent(12)));
    assert!(bench.is_shown("It is in https://github.com/leptoskit/rpg/issues/12"));
    assert!(!bench.is_shown("All of it, word for word"));
}

#[test]
fn a_send_that_breaks_says_only_what_is_so() {
    let mut bench = Bench::open_with(1000.0, None, marks(&[(MUM, 1), ("Q2-340", 1)]));
    bench.tap("Marks (2)");
    let id = ids(&bench.marks)[0].clone();
    let preview = |posts: &[&str], issue| Preview {
        mark: id.clone(),
        issue,
        title: None,
        labels: vec!["mark".to_owned()],
        posts: posts.iter().map(|post| (*post).to_owned()).collect(),
        digest: "abc".to_owned(),
    };
    let send = |bench: &mut Bench, refusal: Refusal| {
        bench.press(id.as_str(), "s");
        bench.answer(Ok(Answer::Preview(preview(&["All of it"], Some(3)))));
        bench.tap("Send it, for anybody to read");
        bench.answer(Err(refusal));
    };

    send(&mut bench, Refusal::Stale("it has changed".to_owned()));
    assert!(bench.is_shown("it has changed. Nothing was sent."));
    send(&mut bench, Refusal::Failed("this was made public: #1".to_owned()));
    assert!(bench.is_shown("this was made public: #1."));

    // The mark was in the part that got there, and the page still says so.
    let all = bench.marks.clone();
    bench.press(id.as_str(), "s");
    bench.answer(Ok(Answer::Preview(preview(&["All of it"], Some(3)))));
    bench.tap("Send it, for anybody to read");
    bench.marks.retain(|group| *group.id() != id);
    bench.answer(Err(Refusal::Failed("this was made public: #2".to_owned())));
    assert!(bench.is_shown("this was made public: #2."));

    // One that is there already is only put away.
    bench.marks = all;
    bench.desk.read(papers(&bench.script, None, &bench.marks));
    bench.tester.pump();
    bench.press(id.as_str(), "s");
    bench.answer(Ok(Answer::Preview(preview(&[], Some(3)))));
    assert!(bench.is_shown("It is in issue #3 already. Nothing more would be sent."));
    assert!(!bench.is_shown("Send it, for anybody to read"));
    bench.tap("Put it away");
    assert!(matches!(bench.asked().last(), Some(Ask::Send { .. })));
}

/// [`MUM`] and another line, which say something else than they did.
fn compared(script: &Script) -> Comparison {
    let words = |says: &str| Some(Words { who: "mum".to_owned(), says: says.to_owned(), how: None, by: None });
    let now = |id: &str| script.lines().find(|line| line.id == id).map(Words::from);

    Comparison {
        with: "origin/main".to_owned(),
        changes: vec![
            Change { line: MUM.to_owned(), old: words("What she said."), new: now(MUM) },
            Change { line: "Q2-340".to_owned(), old: words("What she said then."), new: now("Q2-340") },
            Change { line: "Q2-999".to_owned(), old: words("What nobody says."), new: None },
        ],
    }
}

#[test]
fn only_what_differs_is_shown_and_it_is_kept_put_back_or_edited() {
    let script = Bench::new(1000.0).script;
    let mut bench = Bench::open_with(1000.0, Some(compared(&script)), Vec::new());
    assert!(bench.is_shown("3 lines differ from origin/main."));
    assert!(bench.is_shown("What she said.") && bench.is_shown(&bench.says()));
    assert!(bench.is_shown("Now: Q2-999 has gone."));
    let another = script.quests[1].lines()[0].id.clone();
    assert!(bench.tester.find(&Finder::test_id(&another)).is_err(), "{another} is the same");

    bench.press(MUM, "k");
    assert!(!bench.is_shown("What she said."));
    assert!(bench.is_shown("Changes (2)"));
    assert_eq!(bench.asked(), [], "the new words are there already");

    bench.press("Q2-340", "p");
    let revision = bench.revision();
    assert_eq!(bench.asked(), [Ask::PutBack { line: "Q2-340".to_owned(), revision }]);
    bench.compared.as_mut().expect("a comparison").changes.remove(1);
    bench.answer(Ok(Answer::Saved(saved("What she said then."))));
    assert!(bench.is_shown("Q2-340 says what it said before."));
    assert!(bench.is_shown("Changes (1)"));

    // What is kept comes back when it changes again.
    line(&mut bench.script, MUM).says = "And now this.".to_owned();
    let new = compared(&bench.script).changes.swap_remove(0);
    bench.compared.as_mut().expect("a comparison").changes[0] = new;
    bench.desk.read(papers(&bench.script, bench.compared.as_ref(), &[]));
    bench.tester.pump();
    assert!(bench.is_shown("And now this."));
    bench.tester.tap(&Finder::label("Edit: Q2-310")).expect("a way to edit it");
    assert!(bench.is_open());
}

#[test]
fn the_new_pages_are_no_wider_than_a_phone() {
    let script = Bench::new(400.0).script;
    let mut bench = Bench::open_with(400.0, Some(compared(&script)), marks(&[(MUM, 2), ("Q2-340", 1)]));
    let narrow = |finders: &[Finder]| {
        for finder in finders {
            let frame = bench.tester.find(finder).unwrap_or_else(|error| panic!("{finder:?}: {error:?}")).frame;
            assert!(frame.x >= 0.0 && frame.x + frame.width <= 400.0, "{finder:?}: {frame:?}");
        }
    };

    narrow(&[
        Finder::test_id(MUM),
        Finder::label("Keep: Q2-310"),
        Finder::label("Put back: Q2-310"),
        Finder::label("Edit: Q2-310"),
        Finder::text("Marks (3)"),
    ]);
    bench.tap("Marks (3)");
    let id = ids(&bench.marks)[0].clone();
    bench.tester.tap(&Finder::test_id(id.as_str())).expect("a mark");
    let frame = bench.tester.find(&Finder::label("What is wrong with it?")).expect("a field").frame;
    assert!(frame.x >= 0.0 && frame.x + frame.width <= 400.0, "{frame:?}");

    for text in ["See what is sent", "Join with…", "Go to the line", "On its own", "Throw away", "Mark it"] {
        let found = bench.tester.find_all(&Finder::text(text));
        assert!(!found.is_empty(), "{text}");
        assert!(found.iter().all(|it| it.frame.x >= 0.0 && it.frame.x + it.frame.width <= 400.0), "{text}: {found:?}");
    }
}
