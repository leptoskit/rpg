//! The page: a script to read, where any line can be opened and changed.

use std::sync::Arc;

use leptoskit::native::{FocusIndicator, Live, Role};
use leptoskit::prelude::*;
use rpg_script::{Author, Fork, Line, Part, Quest, Refusal, Saved, Scene, Script, Way, warning};

use crate::ask::Ask;
use crate::words::Words;

const QUIET: &str = "text-sm leading-5 text-stone-600";
const BUTTON: &str = "px-3 min-h-10 rounded-md text-sm font-semibold border border-stone-400 bg-white text-stone-900 \
                      hover:bg-stone-100 active:bg-stone-200 disabled:opacity-50";
const FIRST_BUTTON: &str = "px-3 min-h-10 rounded-md text-sm font-semibold border border-teal-900 bg-teal-900 \
                            text-white hover:bg-teal-800 active:bg-teal-950 disabled:opacity-50";
const FIELD: &str = "w-full min-h-10 px-3 py-2 rounded-md border border-stone-400 bg-white text-base text-stone-900";

/// The line that is open.
#[derive(Clone, Debug, PartialEq, Eq)]
struct Open {
    /// Its id.
    line: String,
    /// What it said when it was opened.
    says: String,
    /// How it was said then.
    how: String,
}

/// What the page tells the owner.
#[derive(Clone, Debug, PartialEq, Eq)]
struct News {
    /// The line it is about, which it is shown under. Anything else is shown at
    /// the top.
    line: Option<String>,
    tone: Tone,
    text: String,
}

impl News {
    fn is_waiting(&self) -> bool {
        self.tone == Tone::Waiting
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Tone {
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
    script: RwSignal<Option<Script>>,
    /// Which quest is shown.
    quest: RwSignal<usize>,
    open: RwSignal<Option<Open>>,
    /// The editor for the words of the open line, and what it says.
    words: Words,
    says: RwSignal<String>,
    how: RwSignal<String>,
    /// The line that the keyboard is on, or was before it was opened.
    here: RwSignal<Option<String>>,
    to_here: FocusRequest,
    to_unlock: FocusRequest,
    /// Changes when the keyboard has to go to the words.
    to_words: RwSignal<u32>,
    news: RwSignal<Option<News>>,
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
            quest: RwSignal::new(0),
            open: RwSignal::new(None),
            words: Words::new(move |text| says.set(text)),
            says,
            how: RwSignal::new(String::new()),
            here: RwSignal::new(None),
            to_here: FocusRequest::new(),
            to_unlock: FocusRequest::new(),
            to_words: RwSignal::new(0),
            news: RwSignal::new(Some(News {
                line: None, tone: Tone::Waiting, text: "Reading the quests…".to_owned()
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

    /// Shows the script as it is now. What is being written stays.
    pub fn read(&self, script: Script) {
        let open = self.open.get_untracked();
        let is_gone = open.is_some_and(|open| !script.lines().any(|line| line.id == open.line));

        if self.here.with_untracked(Option::is_none) {
            self.here.set(script.lines().next().map(|line| line.id.clone()));
        }

        self.script.set(Some(script));

        if is_gone {
            self.open.set(None);
            let text =
                format!("That line isn't in the quests any more. You had written: {}", self.says.get_untracked());
            self.tell(None, Tone::Bad, text);
        } else if self.news.with_untracked(|news| news.as_ref().is_some_and(|news| news.line.is_none())) {
            self.news.set(None);
        }
    }

    /// Says that something has gone wrong which isn't an answer.
    pub fn fail(&self, why: &str) {
        let line = self.news.get_untracked().and_then(|news| news.line);
        self.tell(line, Tone::Bad, why.to_owned());
    }

    fn tell(&self, line: Option<String>, tone: Tone, text: String) {
        self.news.set(Some(News { line, tone, text }));
        self.to_news.request();
    }

    fn is_waiting(&self) -> bool {
        self.news.get_untracked().is_some_and(|news| news.is_waiting())
    }

    /// Takes the answer to `ask`. [`Desk::read`] comes first, with the script
    /// as it is after it.
    pub fn answer(&self, ask: &Ask, answer: Result<Option<Saved>, Refusal>) {
        let (Ask::Save { line, .. } | Ask::Lock { line, .. } | Ask::Unlock { line }) = ask;
        let is_gone = self.open.with_untracked(Option::is_none) && self.line(line).is_none();
        let (tone, text) = match (answer, ask) {
            (Err(refusal), _) => (Tone::Bad, format!("{}. Nothing was saved.", refusal.why())),
            (Ok(saved), Ask::Save { .. }) => {
                self.close();

                let page = saved
                    .and_then(|saved| saved.prologue)
                    .map(|page| format!(" The story's own page has to say so too, or `rpg check` will fail. {page}"));

                (Tone::Good, format!("{line} is saved, and it is yours.{}", page.unwrap_or_default()))
            }
            (Ok(_), Ask::Lock { .. }) => {
                self.close();

                (Tone::Good, format!("{line} is locked. Nobody changes it until you unlock it."))
            }
            (Ok(_), Ask::Unlock { .. }) => {
                // The words are where the button was.
                if self.open.with_untracked(Option::is_some) {
                    self.to_words.update(|times| *times += 1);
                }

                (Tone::Good, format!("{line} is unlocked."))
            }
        };

        // What was written in a line that has gone is on the page already.
        if !is_gone {
            self.tell(Some(line.clone()), tone, text);
        }
    }

    /// The line with this id, and the revision of its quest.
    fn line(&self, id: &str) -> Option<(Line, String)> {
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
    fn is_free(&self) -> bool {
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

    fn open(&self, id: &str) {
        let Some((line, _)) = self.line(id).filter(|_| self.is_free()) else {
            return;
        };

        let how = line.how.unwrap_or_default();
        self.words.write(&line.says);
        self.says.set(line.says.clone());
        self.how.set(how.clone());
        self.here.set(Some(line.id.clone()));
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

    fn ask(&self, ask: Ask) {
        if !self.is_waiting() {
            let (Ask::Save { line, .. } | Ask::Lock { line, .. } | Ask::Unlock { line }) = &ask;
            self.tell(Some(line.clone()), Tone::Waiting, "Checking that the story still works…".to_owned());
            (self.courier)(self, ask);
        }
    }

    /// Goes to the line this many below, in the quest that is shown.
    fn step(&self, from: &str, by: isize) {
        let next = self.shown(|quest| {
            let lines = quest.lines();
            let place = lines.iter().position(|line| line.id == from)?.checked_add_signed(by)?;

            lines.get(place).map(|line| line.id.clone())
        });

        self.go(next);
    }

    /// Goes to the next line that nobody has passed, and round to the top.
    fn next_draft(&self) {
        let here = self.here.get_untracked();
        let next = self.shown(|quest| {
            let lines = quest.lines();
            let place = lines.iter().position(|line| Some(&line.id) == here.as_ref()).map_or(0, |place| place + 1);
            let (before, after) = lines.split_at(place);

            after.iter().chain(before).find(|line| line.by.is_none()).map(|line| line.id.clone())
        });

        self.go(next);
    }

    fn go(&self, to: Option<String>) {
        if to.is_some() {
            self.here.set(to);
            self.to_here.request();
        }
    }

    fn shown<T>(&self, look: impl FnOnce(&Quest) -> Option<T>) -> Option<T> {
        self.script.with_untracked(|script| script.as_ref()?.quests.get(self.quest.get_untracked()).and_then(look))
    }

    fn show(&self, quest: usize) {
        if self.is_free() {
            self.open.set(None);
            self.news.set(None);
            self.quest.set(quest);
            self.here.set(self.shown(|quest| quest.lines().first().map(|line| line.id.clone())));
        }
    }
}

/// The whole page.
#[component]
pub fn Page(desk: Desk) -> Element {
    let script = desk.script.get();
    let shown = script.as_ref().and_then(|script| script.quests.get(desk.quest.get()));

    View().class("w-full min-h-screen bg-stone-100").child(
        View()
            .role(Role::Main)
            .class("w-full max-w-3xl mx-auto gap-5 px-4 sm:px-8 py-5 sm:py-8")
            .child(Heading(1, "The script").class("text-2xl font-bold text-stone-900"))
            .children(script.as_ref().map(|script| tabs(&desk, script)))
            .children(shown.map(|quest| progress(&desk, quest)))
            .children(news(&desk, None))
            .children(shown.into_iter().flat_map(|quest| &quest.scenes).map(|scene| self::scene(&desk, scene))),
    )
}

fn tabs(desk: &Desk, script: &Script) -> Element {
    let shown = desk.quest.get();
    let tabs = script.quests.iter().enumerate().map(|(place, quest)| {
        let desk = desk.clone();
        let class = if place == shown { FIRST_BUTTON } else { BUTTON };

        Button(quest.title.clone()).class(class).aria_pressed(place == shown).on_press(move || desk.show(place))
    });

    View().role(Role::Group).aria_label("Quests").class("flex-row flex-wrap gap-2").children(tabs)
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
            Text("Enter opens a line. ↑ and ↓ move, N goes to the next draft, and L locks. In a line, Enter saves and Esc puts it back.")
                .class(QUIET),
        )
}

/// What there is to say about a line, or about nothing in particular.
fn news(desk: &Desk, line: Option<&str>) -> Option<Element> {
    let news = desk.news.get().filter(|news| news.line.as_deref() == line)?;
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

fn part(desk: &Desk, part: &Part) -> Element {
    match part {
        Part::Line(line) => {
            let open = desk.open.get().filter(|open| open.line == line.id);
            let shown = open.map_or_else(|| row(desk, line), |open| editor(desk, line, &open));

            View().key(&line.id).class("w-full").child(shown).children(news(desk, Some(&line.id)))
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
                .child(put_back(desk, "Close")),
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
                            .value(how.get_untracked())
                            .on_change(move |value| how.set(value.to_owned())),
                    ),
                ),
        )
        .child(
            View()
                .class("flex-row flex-wrap gap-2")
                .child(Button("Save").class(FIRST_BUTTON).enabled(!is_waiting).on_press(save))
                .child(put_back(desk, "Put it back"))
                .child(Button("Lock").class(BUTTON).enabled(!is_waiting).on_press(lock)),
        )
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
