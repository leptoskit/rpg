//! The page: a script to read, where any line can be opened and changed.

use std::sync::Arc;

use leptoskit::native::{FocusIndicator, Live, Role};
use leptoskit::prelude::*;
use rpg_script::{Author, Change, Comparison, Fork, Line, Part, Quest, Refusal, Scene, Script, Way, warning};

use crate::ask::{Answer, Ask, Papers};
use crate::marks::Pile;
use crate::words::Words;
use crate::{compare, marks};

pub(crate) const QUIET: &str = "text-sm leading-5 text-stone-600";
pub(crate) const BUTTON: &str = "px-3 min-h-10 rounded-md text-sm font-semibold border border-stone-400 bg-white text-stone-900 \
                      hover:bg-stone-100 active:bg-stone-200 disabled:opacity-50";
pub(crate) const FIRST_BUTTON: &str = "px-3 min-h-10 rounded-md text-sm font-semibold border border-teal-900 bg-teal-900 \
                            text-white hover:bg-teal-800 active:bg-teal-950 disabled:opacity-50";
pub(crate) const FIELD: &str =
    "w-full min-h-10 px-3 py-2 rounded-md border border-stone-400 bg-white text-base text-stone-900";

/// What the page shows.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Tab {
    /// One quest.
    Quest(usize),
    /// The lines that differ from another version.
    Changes,
    /// What was marked.
    Marks,
}

/// The line that is open.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Open {
    /// Its id.
    pub(crate) line: String,
    /// What it said when it was opened.
    says: String,
    /// How it was said then.
    how: String,
}

/// What the page tells the owner.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct News {
    /// The id of the line or the mark it is about, which it is shown under.
    /// Anything else is shown at the top.
    about: Option<String>,
    tone: Tone,
    text: String,
}

impl News {
    pub(crate) fn is_waiting(&self) -> bool {
        self.tone == Tone::Waiting
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Tone {
    /// An answer is on its way, and nothing else can be asked until then.
    Waiting,
    Good,
    Bad,
}

/// What takes a question to the server.
type Courier = Arc<dyn Fn(&Desk, Ask) + Send + Sync>;

/// Everything the page knows, and what can be done on it.
#[derive(Clone)]
pub struct Desk {
    pub(crate) script: RwSignal<Option<Script>>,
    /// The lines that differ from another version, and those that are kept.
    pub(crate) compared: RwSignal<Option<Comparison>>,
    pub(crate) kept: RwSignal<Vec<Change>>,
    pub(crate) pile: Pile,
    tab: RwSignal<Tab>,
    pub(crate) open: RwSignal<Option<Open>>,
    /// The editor for the words of the open line, and what it says.
    words: Words,
    says: RwSignal<String>,
    how: RwSignal<String>,
    /// The line that the keyboard is on, or was before it was opened.
    pub(crate) here: RwSignal<Option<String>>,
    pub(crate) to_here: FocusRequest,
    to_unlock: FocusRequest,
    /// Changes when the keyboard has to go to the words.
    to_words: RwSignal<u32>,
    /// The id of the line or the mark that a few words are being written about,
    /// and the words.
    pub(crate) writing: RwSignal<Option<String>>,
    pub(crate) note: RwSignal<String>,
    pub(crate) to_note: FocusRequest,
    pub(crate) news: RwSignal<Option<News>>,
    to_news: Reveal,
    courier: Courier,
}

impl Desk {
    /// An empty page. `send` takes what it asks to the server, and the answer
    /// comes back in [`Desk::answer`].
    #[must_use]
    pub fn new(send: impl Fn(&Self, Ask) + Send + Sync + 'static) -> Self {
        let says = RwSignal::new(String::new());

        Self {
            script: RwSignal::new(None),
            compared: RwSignal::new(None),
            kept: RwSignal::new(Vec::new()),
            pile: Pile::new(),
            tab: RwSignal::new(Tab::Quest(0)),
            open: RwSignal::new(None),
            words: Words::new(move |text| says.set(text)),
            says,
            how: RwSignal::new(String::new()),
            here: RwSignal::new(None),
            to_here: FocusRequest::new(),
            to_unlock: FocusRequest::new(),
            to_words: RwSignal::new(0),
            writing: RwSignal::new(None),
            note: RwSignal::new(String::new()),
            to_note: FocusRequest::new(),
            news: RwSignal::new(Some(News {
                about: None,
                tone: Tone::Waiting,
                text: "Reading the quests…".to_owned(),
            })),
            to_news: Reveal::new(),
            courier: Arc::new(send),
        }
    }

    /// The editor for the words of the open line.
    #[must_use]
    pub fn words(&self) -> Words {
        self.words
    }

    /// Changes each time the keyboard has to go to [`Desk::words`].
    #[must_use]
    pub fn to_words(&self) -> RwSignal<u32> {
        self.to_words
    }

    /// Shows everything as it is now. What is being written stays.
    pub fn read(&self, papers: Papers) {
        let Papers { script, compared, marks, problems, sends } = papers;
        let is_first = self.script.with_untracked(Option::is_none);
        let open = self.open.get_untracked();
        let is_gone = open.is_some_and(|open| !script.lines().any(|line| line.id == open.line));

        if self.here.with_untracked(Option::is_none) {
            self.here.set(script.lines().next().map(|line| line.id.clone()));
        }

        self.script.set(Some(script));
        self.pile.read(marks, problems);
        self.pile.sends.set(sends);

        // Who asked for a comparison wants to see that.
        if is_first && compared.is_some() {
            self.tab.set(Tab::Changes);
        }

        self.compared.set(compared);

        if is_first {
            self.start();
        }

        if is_gone {
            self.open.set(None);
            let text =
                format!("That line isn't in the quests any more. You had written: {}", self.says.get_untracked());
            self.tell(None, Tone::Bad, text);
        } else if self.news.with_untracked(|news| news.as_ref().is_some_and(|news| news.about.is_none())) {
            self.news.set(None);
        }
    }

    /// Says that something has gone wrong which isn't an answer.
    pub fn fail(&self, why: &str) {
        let about = self.news.get_untracked().and_then(|news| news.about);
        self.tell(about, Tone::Bad, why.to_owned());
    }

    pub(crate) fn tell(&self, about: Option<String>, tone: Tone, text: String) {
        self.news.set(Some(News { about, tone, text }));
        self.to_news.request();
    }

    fn is_waiting(&self) -> bool {
        self.news.get_untracked().is_some_and(|news| news.is_waiting())
    }

    /// Takes the answer to `ask`. [`Desk::read`] comes first, with everything as
    /// it is after it.
    pub fn answer(&self, ask: &Ask, answer: Result<Answer, Refusal>) {
        let about = ask.about();
        let answer = match answer {
            Ok(answer) => answer,
            Err(refusal) => {
                let nothing = match (ask, &refusal) {
                    // It went wrong on the way, so some of it can be public. The
                    // answer says what.
                    (Ask::Send { .. }, Refusal::Failed(_)) => "",
                    (Ask::Preview { .. } | Ask::Send { .. }, _) => " Nothing was sent.",
                    _ => " Nothing was saved.",
                };
                // What was written in a line that has gone is on the page already.
                let is_gone = matches!(ask, Ask::Save { .. })
                    && self.open.with_untracked(Option::is_none)
                    && self.line(about).is_none();

                if !is_gone {
                    // A mark that was put away has nothing beside it any more.
                    let is_put_away = matches!(ask, Ask::Send { .. }) && !self.pile.has(about);
                    let about = (!is_put_away).then(|| about.to_owned());
                    self.tell(about, Tone::Bad, format!("{}.{nothing}", refusal.why()));
                }

                return;
            }
        };
        let good = |text: String| self.tell(Some(about.to_owned()), Tone::Good, text);
        // The mark isn't where it was, so what is said about it is at the top.
        let gone = |text: String| {
            self.pile.leave();
            self.tell(None, Tone::Good, text);
            self.pile.to_here.request();
        };

        match ask {
            Ask::Save { line, .. } => {
                self.close();
                good(format!("{line} is saved, and it is yours."));
            }
            Ask::Lock { line, .. } => {
                self.close();
                good(format!("{line} is locked. Nobody changes it until you unlock it."));
            }
            Ask::Unlock { line } => {
                // The words are where the button was.
                if self.open.with_untracked(Option::is_some) {
                    self.to_words.update(|times| *times += 1);
                }

                good(format!("{line} is unlocked."));
            }
            Ask::PutBack { line, .. } => {
                self.start();
                self.to_here.request();
                self.tell(None, Tone::Good, format!("{line} says what it said before."));
            }
            Ask::Dislike { line, .. } => {
                self.stop_writing();
                good(format!("{line} is marked. It waits under Marks."));
            }
            Ask::Note { .. } => {
                self.stop_writing();
                good("It says so now.".to_owned());
            }
            Ask::Join { .. } => {
                self.pile.to_here.request();
                good("They are together.".to_owned());
            }
            Ask::Split { .. } => {
                self.pile.to_here.request();
                good("It is on its own.".to_owned());
            }
            Ask::Throw { mark } => gone(format!("It is thrown away. It is still in out/marks/thrown/{mark}.json.")),
            Ask::Preview { .. } => {
                self.news.set(None);

                if let Answer::Preview(preview) = answer {
                    self.pile.show(preview);
                }
            }
            Ask::Send { .. } => {
                if let Answer::Sent(issue) = answer {
                    gone(format!("It is in https://github.com/leptoskit/rpg/issues/{issue}"));
                }
            }
        }
    }

    /// The line with this id, and the revision of its quest.
    pub(crate) fn line(&self, id: &str) -> Option<(Line, String)> {
        self.script.with_untracked(|script| {
            script.iter().flat_map(|script| &script.quests).find_map(|quest| {
                let line = quest.lines().into_iter().find(|line| line.id == id)?;

                Some((line.clone(), quest.revision.clone()))
            })
        })
    }

    /// Whether something is written that isn't saved.
    fn is_changed(&self) -> bool {
        self.open.with_untracked(|open| {
            open.as_ref().is_some_and(|open| {
                self.says.with_untracked(|says| *says != open.says) || self.how.with_untracked(|how| *how != open.how)
            })
        })
    }

    /// Whether something else can be done now. If words would be lost, it says
    /// so, and goes back to them.
    pub(crate) fn is_free(&self) -> bool {
        if self.is_waiting() {
            return false;
        }

        if let Some(open) = self.open.get_untracked().filter(|_| self.is_changed()) {
            let text = format!("Save {} first, or put it back.", open.line);
            self.tell(Some(open.line), Tone::Bad, text);
            self.to_words.update(|times| *times += 1);

            return false;
        }

        true
    }

    pub(crate) fn open(&self, id: &str) {
        let Some((line, _)) = self.line(id).filter(|_| self.is_free()) else {
            return;
        };

        let how = line.how.unwrap_or_default();
        self.words.write(&line.says);
        self.says.set(line.says.clone());
        self.how.set(how.clone());
        self.here.set(Some(line.id.clone()));
        self.writing.set(None);
        self.open.set(Some(Open { line: line.id, says: line.says, how }));
        self.news.set(None);

        if line.locked {
            self.to_unlock.request();
        } else {
            self.to_words.update(|times| *times += 1);
        }
    }

    /// Closes the open line, and goes back to where it was opened.
    fn close(&self) {
        self.open.set(None);
        self.to_here.request();
    }

    fn put_back(&self) {
        if !self.is_waiting() {
            self.news.set(None);
            self.close();
        }
    }

    fn save(&self) {
        let Some(open) = self.open.get_untracked() else {
            return;
        };

        if !self.is_changed() {
            self.put_back();
        } else if let Some((_, revision)) = self.line(&open.line) {
            let (says, how) = (self.says.get_untracked(), self.how.get_untracked());
            self.ask(Ask::Save { line: open.line, says, how, revision });
        }
    }

    /// Locks the line, or unlocks it.
    fn turn(&self, id: &str) {
        let Some((line, revision)) = self.line(id).filter(|_| self.is_free()) else {
            return;
        };

        self.here.set(Some(line.id.clone()));
        self.ask(if line.locked { Ask::Unlock { line: line.id } } else { Ask::Lock { line: line.id, revision } });
    }

    pub(crate) fn ask(&self, ask: Ask) {
        if !self.is_waiting() {
            let text = match ask {
                Ask::Save { .. } | Ask::PutBack { .. } => "Checking that the story still works…",
                Ask::Preview { .. } => "Asking GitHub what is there already…",
                Ask::Send { .. } => "Sending it…",
                _ => "One moment…",
            };
            self.tell(Some(ask.about().to_owned()), Tone::Waiting, text.to_owned());
            (self.courier)(self, ask);
        }
    }

    /// Says what is wrong with a line, or starts to.
    fn dislike(&self, id: &str) {
        if !self.is_waiting() {
            self.here.set(Some(id.to_owned()));
            self.write_about(id, "");
        }
    }

    /// Asks for a few words about a line or a mark.
    pub(crate) fn write_about(&self, id: &str, words: &str) {
        self.note.set(words.to_owned());
        self.writing.set(Some(id.to_owned()));
        self.news.set(None);
        self.to_note.request();
    }

    /// Goes back to where that was asked.
    pub(crate) fn stop_writing(&self) {
        self.writing.set(None);
        self.news.set(None);

        if self.tab.get_untracked() == Tab::Marks {
            self.pile.to_here.request();
        } else if self.open.with_untracked(Option::is_some) {
            self.to_words.update(|times| *times += 1);
        } else {
            self.to_here.request();
        }
    }

    /// The lines that are shown, in order.
    fn shown(&self) -> Vec<Line> {
        match self.tab.get_untracked() {
            Tab::Quest(place) => self.script.with_untracked(|script| {
                let quest = script.as_ref().and_then(|script| script.quests.get(place));

                quest.into_iter().flat_map(Quest::lines).cloned().collect()
            }),
            Tab::Changes => {
                self.changes().iter().filter_map(|change| self.line(&change.line)).map(|(line, _)| line).collect()
            }
            Tab::Marks => Vec::new(),
        }
    }

    /// Goes to the line this many below.
    fn step(&self, from: &str, by: isize) {
        let lines = self.shown();
        let place = lines.iter().position(|line| line.id == from).and_then(|place| place.checked_add_signed(by));

        self.go(place.and_then(|place| lines.get(place)));
    }

    /// Goes to the next line that nobody has passed, and round to the top.
    fn next_draft(&self) {
        let here = self.here.get_untracked();
        let lines = self.shown();
        let place = lines.iter().position(|line| Some(&line.id) == here.as_ref()).map_or(0, |place| place + 1);
        let (before, after) = lines.split_at(place);

        self.go(after.iter().chain(before).find(|line| line.by.is_none()));
    }

    fn go(&self, to: Option<&Line>) {
        if let Some(line) = to {
            self.here.set(Some(line.id.clone()));
            self.to_here.request();
        }
    }

    /// Puts the keyboard's place on the line after this one, which is about to
    /// go, or else on the one before.
    pub(crate) fn leave(&self, line: &str) {
        let lines = self.shown();
        let place = lines.iter().position(|other| other.id == line).unwrap_or(0);
        let next = lines.get(place + 1).or_else(|| lines.get(place.checked_sub(1)?));

        self.here.set(next.map(|line| line.id.clone()));
    }

    /// Puts the keyboard's place on a line that is shown.
    fn start(&self) {
        let lines = self.shown();
        let is_shown = self.here.with_untracked(|here| lines.iter().any(|line| Some(&line.id) == here.as_ref()));

        if !is_shown {
            self.here.set(lines.first().map(|line| line.id.clone()));
        }
    }

    pub(crate) fn show(&self, tab: Tab) {
        if self.is_free() {
            self.open.set(None);
            self.writing.set(None);
            self.pile.leave();
            self.news.set(None);
            self.tab.set(tab);
            self.start();
        }
    }
}

/// The whole page.
#[component]
pub fn Page(desk: Desk) -> Element {
    let script = desk.script.get();
    let tab = desk.tab.get();
    let quest = script.as_ref().and_then(|script| match tab {
        Tab::Quest(place) => script.quests.get(place),
        Tab::Changes | Tab::Marks => None,
    });
    let compared = desk.compared.get().filter(|_| tab == Tab::Changes);

    View().class("w-full min-h-screen bg-stone-100").child(
        View()
            .role(Role::Main)
            .class("w-full max-w-3xl mx-auto gap-5 px-4 sm:px-8 py-5 sm:py-8")
            .child(Heading(1, "The script").class("text-2xl font-bold text-stone-900"))
            .children(script.as_ref().map(|script| tabs(&desk, script)))
            .children(quest.map(|quest| progress(&desk, quest)))
            .children(news(&desk, None))
            .children(compared.map(|compared| compare::page(&desk, &compared)))
            .children((script.is_some() && tab == Tab::Marks).then(|| marks::page(&desk)))
            .children(quest.into_iter().flat_map(|quest| &quest.scenes).map(|scene| self::scene(&desk, scene))),
    )
}

fn tabs(desk: &Desk, script: &Script) -> Element {
    let shown = desk.tab.get();
    let tab = |label: String, tab: Tab| {
        let desk = desk.clone();
        let class = if tab == shown { FIRST_BUTTON } else { BUTTON };

        // With nothing left to be on, the keyboard comes back here.
        let is_empty = match tab {
            Tab::Quest(_) | Tab::Changes => desk.shown().is_empty(),
            Tab::Marks => desk.pile.groups.with(Vec::is_empty),
        };
        let to_here = if tab == Tab::Marks { desk.pile.to_here } else { desk.to_here };
        let button = Button(label).class(class).aria_pressed(tab == shown).on_press(move || desk.show(tab));

        if tab == shown && is_empty { button.focus_on(to_here) } else { button }
    };
    let quests = script.quests.iter().enumerate().map(|(place, quest)| tab(quest.title.clone(), Tab::Quest(place)));
    let changes = desk.compared.with(Option::is_some).then(|| format!("Changes ({})", desk.changes().len()));
    let marks = desk.pile.groups.with(|groups| groups.iter().map(|group| group.marks.len()).sum::<usize>());

    View()
        .role(Role::Group)
        .aria_label("What to read")
        .class("flex-row flex-wrap gap-2")
        .children(changes.map(|label| tab(label, Tab::Changes)))
        .children(quests)
        .child(tab(format!("Marks ({marks})"), Tab::Marks))
}

/// How much of it the owner has passed, and how to get to the rest.
fn progress(desk: &Desk, quest: &Quest) -> Element {
    let lines = quest.lines();
    let drafts = lines.iter().filter(|line| line.by.is_none()).count();
    let locked = lines.iter().filter(|line| line.locked).count();
    let next = {
        let desk = desk.clone();

        move || desk.next_draft()
    };

    View()
        .class("gap-2")
        .child(
            View()
                .class("flex-row flex-wrap items-center gap-x-4 gap-y-2")
                .child(
                    Text(format!("{} lines. {drafts} are drafts, and {locked} are locked.", lines.len()))
                        .class("text-base text-stone-900"),
                )
                .child(Button("Next draft").class(BUTTON).enabled(drafts > 0).on_press(next)),
        )
        .child(
            Text("Enter opens a line. ↑ and ↓ move, N goes to the next draft, L locks, and D says that you don't like it. In a line, Enter saves and Esc puts it back.")
                .class(QUIET),
        )
}

/// What there is to say about a line or a mark, or about nothing in particular.
pub(crate) fn news(desk: &Desk, about: Option<&str>) -> Option<Element> {
    let news = desk.news.get().filter(|news| news.about.as_deref() == about)?;
    let boxed = "w-full px-3 py-2 my-1 rounded-md border text-sm leading-5 font-semibold";

    let shown = match news.tone {
        Tone::Waiting | Tone::Good => {
            Status(news.text).class(format!("{boxed} border-teal-900 bg-white text-stone-900"))
        }
        Tone::Bad => Alert(news.text).class(format!("{boxed} border-red-800 bg-red-50 text-red-900")),
    };

    Some(shown.reveal_on(desk.to_news, ScrollAlign::Nearest))
}

fn scene(desk: &Desk, scene: &Scene) -> Element {
    let when = (!scene.when.is_empty()).then(|| Text(format!("When {}", scene.when.join(", and "))).class(QUIET));

    View()
        .key(&scene.id)
        .class("gap-1 pt-4 border-t border-stone-300")
        .child(
            View()
                .class("flex-row flex-wrap items-center justify-between gap-x-2")
                .child(Heading(2, heading(&scene.id)).class("text-lg font-bold text-stone-900"))
                .child(Text(scene.id.clone()).class("text-xs text-stone-600")),
        )
        .children(when)
        .children(scene.parts.iter().map(|part| self::part(desk, part)))
}

/// "The step", for `q1_the_step`.
fn heading(scene: &str) -> String {
    let words = scene.split_once('_').map_or(scene, |(_, words)| words).replace('_', " ");
    let mut letters = words.chars();

    letters.next().map(|first| first.to_uppercase().chain(letters).collect()).unwrap_or_default()
}

pub(crate) fn part(desk: &Desk, part: &Part) -> Element {
    match part {
        Part::Line(line) => {
            let open = desk.open.get().filter(|open| open.line == line.id);
            let shown = open.map_or_else(|| row(desk, line), |open| editor(desk, line, &open));

            let is_written = desk.writing.with(|writing| writing.as_ref() == Some(&line.id));
            let note = is_written.then(|| {
                let id = line.id.clone();

                desk.note("What don't you like about it?", move |note| Ask::Dislike { line: id.clone(), note })
            });

            View().key(&line.id).class("w-full").child(shown).children(note).children(news(desk, Some(&line.id)))
        }
        Part::Fork(fork) => self::fork(desk, fork),
        Part::Stage(happens) => Text(happens.clone()).class(format!("{QUIET} py-1 px-2 italic")),
    }
}

fn fork(desk: &Desk, fork: &Fork) -> Element {
    let way = |way: &Way| {
        let nothing = way.parts.is_empty().then(|| Text("Nothing more is said.").class(format!("{QUIET} px-2")));

        View()
            .class("gap-1 pl-3 sm:pl-6 border-l-2 border-amber-700")
            .child(Text(way.label.clone()).class("text-sm leading-5 font-semibold text-amber-900"))
            .children(nothing)
            .children(way.parts.iter().map(|part| self::part(desk, part)))
    };

    View()
        .key(&fork.id)
        .class("gap-3 py-2")
        .child(Text(fork.asks.clone()).class(format!("{QUIET} px-2 italic")))
        .children(fork.ways.iter().map(way))
}

/// Whose a line is, and whether it is finished.
fn mark(line: &Line) -> &'static str {
    match (line.locked, line.changed, line.by) {
        (true, true, _) => "Locked, but changed since",
        (true, false, _) => "Locked",
        (false, true, _) => "Changed since",
        (false, false, Some(Author::Owner)) => "Yours",
        (false, false, Some(Author::Ai)) => "By an AI",
        (false, false, None) => "Draft",
    }
}

/// Who speaks, how, and whose words they are.
fn title(line: &Line, how: Option<&str>) -> Element {
    View()
        .class("flex-row flex-wrap items-center gap-x-2")
        .child(Text(line.speaker.to_uppercase()).class("text-sm font-bold text-stone-900"))
        .children(how.map(|how| Text(format!("({how})")).class("text-sm italic text-stone-600")))
        .child(View().class("flex-1"))
        .child(Text(format!("{} · {}", line.id, mark(line))).class("text-xs text-stone-600"))
}

/// A line to read.
fn row(desk: &Desk, line: &Line) -> Element {
    let how = line.how.as_ref().map(|how| format!(" ({how})")).unwrap_or_default();
    let label = format!("{}, {}. {}{how}: {}", line.id, mark(line), line.speaker, line.says);
    let open = {
        let (desk, id) = (desk.clone(), line.id.clone());

        move || desk.open(&id)
    };
    let keys = {
        let (desk, id) = (desk.clone(), line.id.clone());

        move |press: &KeyPress| {
            if press.ctrl || press.alt || press.meta {
                return EventOutcome::Unhandled;
            }

            match press.key.as_str() {
                "ArrowDown" => desk.step(&id, 1),
                "ArrowUp" => desk.step(&id, -1),
                "n" | "N" => {
                    desk.here.set(Some(id.clone()));
                    desk.next_draft();
                }
                "l" | "L" => desk.turn(&id),
                "d" | "D" => desk.dislike(&id),
                "k" | "K" if desk.tab.get_untracked() == Tab::Changes => desk.keep(&id),
                "p" | "P" if desk.tab.get_untracked() == Tab::Changes => desk.revert(&id),
                _ => return EventOutcome::Unhandled,
            }

            EventOutcome::Handled
        }
    };
    let row = Pressable(label)
        .test_id(&line.id)
        .class("w-full gap-1 px-2 py-2 rounded-md hover:bg-white active:bg-stone-200 focus-visible:bg-white")
        .on_press(open)
        .on_key(keys)
        .child(title(line, line.how.as_deref()))
        .child(Text(line.says.clone()).class("font-serif text-lg leading-7 text-stone-900"));

    if desk.here.with(|here| here.as_ref() == Some(&line.id)) { row.focus_on(desk.to_here) } else { row }
}

/// The line that is open.
fn editor(desk: &Desk, line: &Line, open: &Open) -> Element {
    let panel = View()
        .role(Role::Group)
        .aria_label(format!("{}, {}", line.id, line.speaker))
        .class("w-full gap-3 my-2 p-3 rounded-lg border-2 border-teal-900 bg-white");

    if line.locked { locked(desk, line, panel) } else { unlocked(desk, line, open, panel) }
}

fn locked(desk: &Desk, line: &Line, panel: Element) -> Element {
    let unlock = {
        let (desk, id) = (desk.clone(), line.id.clone());

        move || desk.turn(&id)
    };
    let keys = {
        let desk = desk.clone();

        move |press: &KeyPress| escape(&desk, press)
    };

    panel
        .on_key(keys)
        .child(title(line, line.how.as_deref()))
        .child(Text(line.says.clone()).class("font-serif text-lg leading-7 text-stone-900"))
        .child(Text("You have finished with this line. Unlock it to change it.").class(QUIET))
        .child(
            View()
                .class("flex-row flex-wrap gap-2")
                .child(Button("Unlock").class(FIRST_BUTTON).focus_on(desk.to_unlock).on_press(unlock))
                .child(put_back(desk, "Close"))
                .child(dislike(desk, line)),
        )
}

fn unlocked(desk: &Desk, line: &Line, open: &Open, panel: Element) -> Element {
    let is_waiting = desk.news.get().is_some_and(|news| news.is_waiting());
    let save = {
        let desk = desk.clone();

        move || desk.save()
    };
    let lock = {
        let (desk, id) = (desk.clone(), line.id.clone());

        move || desk.turn(&id)
    };
    let keys = {
        let desk = desk.clone();

        move |press: &KeyPress| {
            if press.key == "Enter" {
                desk.save();

                EventOutcome::Handled
            } else {
                escape(&desk, press)
            }
        }
    };
    let (says, how) = (desk.says, desk.how);
    let is_moved = line.says != open.says || line.how.as_deref().unwrap_or_default() != open.how;
    let moved = is_moved.then(|| {
        View()
            .key("moved")
            .class("gap-1 p-2 rounded-md bg-red-50")
            .child(
                Text("The file has changed. Saving puts your words there instead of these:")
                    .class("text-sm leading-5 font-semibold text-red-900"),
            )
            .child(title(line, line.how.as_deref()))
            .child(Text(line.says.clone()).class("font-serif text-lg leading-7 text-stone-900"))
    });

    panel
        .child(title(line, None))
        .children(moved)
        // Enter saves from either field, and still presses a button.
        .child(
            View()
                // The keyboard stays in it when something is put above it.
                .key("fields")
                .class("w-full gap-3")
                .on_key(keys)
                .child(
                    View()
                        .class("w-full")
                        .child(
                            desk.words
                                .view()
                                .aria_label(format!("What {} says", line.speaker))
                                .class(format!("{FIELD} font-serif text-lg leading-7")),
                        )
                        // Canvist draws no ring of its own.
                        .child(
                            View()
                                .class("absolute left-0 top-0 bottom-0 w-1 rounded-md bg-teal-900")
                                .focus_indicator(FocusIndicator::WhileFocused),
                        ),
                )
                .child(
                    Text(move || {
                        says.with(|says| warning(says)).map(|warning| format!("{warning}.")).unwrap_or_default()
                    })
                    .aria_live(Live::Polite)
                    .class("text-sm leading-5 font-semibold text-amber-900"),
                )
                .child(
                    View().class("gap-1").child(Text("How it is said").id("how-label").class(QUIET)).child(
                        TextInput()
                            .id("how")
                            .aria_labelled_by(["how-label"])
                            .class(FIELD)
                            .bind_value(move || how.get())
                            .on_change(move |value| how.set(value.to_owned())),
                    ),
                ),
        )
        .child(
            View()
                .class("flex-row flex-wrap gap-2")
                .child(Button("Save").class(FIRST_BUTTON).enabled(!is_waiting).on_press(save))
                .child(put_back(desk, "Put it back"))
                .child(Button("Lock").class(BUTTON).enabled(!is_waiting).on_press(lock))
                .child(dislike(desk, line)),
        )
}

fn dislike(desk: &Desk, line: &Line) -> Element {
    let is_waiting = desk.news.get().is_some_and(|news| news.is_waiting());
    let (desk, id) = (desk.clone(), line.id.clone());

    Button("I don't like this").class(BUTTON).enabled(!is_waiting).on_press(move || desk.dislike(&id))
}

fn put_back(desk: &Desk, label: &'static str) -> Element {
    let is_waiting = desk.news.get().is_some_and(|news| news.is_waiting());
    let desk = desk.clone();

    Button(label).class(BUTTON).enabled(!is_waiting).on_press(move || desk.put_back())
}

fn escape(desk: &Desk, press: &KeyPress) -> EventOutcome {
    if press.key == "Escape" {
        desk.put_back();

        EventOutcome::Handled
    } else {
        EventOutcome::Unhandled
    }
}
