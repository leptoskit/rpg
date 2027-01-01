//! The marks that wait: say more about one, put those together that are the
//! same fault, throw away what no longer matters, and send the rest.

use leptoskit::native::Role;
use leptoskit::prelude::*;
use rpg_moment::mark::{Group, Mark, MarkId};

use crate::ask::{Ask, Preview};
use crate::page::{BUTTON, Desk, FIELD, FIRST_BUTTON, News, QUIET, Tone, news};

const PANEL: &str = "w-full gap-3 p-3 rounded-lg border border-stone-300 bg-white";

/// The marks, and what is being done with them.
#[derive(Clone, Debug)]
pub(crate) struct Pile {
    pub(crate) groups: RwSignal<Vec<Group>>,
    pub(crate) problems: RwSignal<Vec<String>>,
    /// The mark that the keyboard is on.
    here: RwSignal<Option<MarkId>>,
    pub(crate) to_here: FocusRequest,
    /// The one that is being joined with another.
    joining: RwSignal<Option<MarkId>>,
    preview: RwSignal<Option<Preview>>,
    to_preview: FocusRequest,
    /// Whether anything may be sent from here.
    pub(crate) sends: RwSignal<bool>,
}

impl Pile {
    pub(crate) fn new() -> Self {
        Self {
            groups: RwSignal::new(Vec::new()),
            problems: RwSignal::new(Vec::new()),
            here: RwSignal::new(None),
            to_here: FocusRequest::new(),
            joining: RwSignal::new(None),
            preview: RwSignal::new(None),
            to_preview: FocusRequest::new(),
            sends: RwSignal::new(false),
        }
    }

    /// In the order they are on the page.
    fn ids(&self) -> Vec<MarkId> {
        self.groups
            .with_untracked(|groups| groups.iter().flat_map(|group| &group.marks).map(|mark| mark.id.clone()).collect())
    }

    /// Shows them as they are now. If the one that the keyboard is on has gone,
    /// it goes to the one that took its place.
    pub(crate) fn read(&self, groups: Vec<Group>, problems: Vec<String>) {
        let place = self.here.get_untracked().and_then(|here| self.ids().iter().position(|id| *id == here));
        self.groups.set(groups);
        self.problems.set(problems);
        let ids = self.ids();

        if !self.here.get_untracked().is_some_and(|here| ids.contains(&here)) {
            self.here.set(ids.get(place.unwrap_or(0).min(ids.len().saturating_sub(1))).cloned());
        }

        if self.joining.get_untracked().is_some_and(|joining| !ids.contains(&joining)) {
            self.joining.set(None);
        }
    }

    /// Nothing is being done with them any more.
    pub(crate) fn leave(&self) {
        self.joining.set(None);
        self.preview.set(None);
    }

    pub(crate) fn show(&self, preview: Preview) {
        self.preview.set(Some(preview));
        self.to_preview.request();
    }

    /// Whether a mark with this id still waits.
    pub(crate) fn has(&self, id: &str) -> bool {
        self.groups
            .with_untracked(|groups| groups.iter().flat_map(|group| &group.marks).any(|mark| mark.id.as_str() == id))
    }

    fn group(&self, mark: &MarkId) -> Option<Group> {
        self.groups
            .with(|groups| groups.iter().find(|group| group.marks.iter().any(|other| other.id == *mark)).cloned())
    }
}

impl Desk {
    fn step_mark(&self, from: &MarkId, by: isize) {
        let ids = self.pile.ids();
        let place = ids.iter().position(|id| id == from).and_then(|place| place.checked_add_signed(by));

        if let Some(to) = place.and_then(|place| ids.get(place)) {
            self.pile.here.set(Some(to.clone()));
            self.pile.to_here.request();
        }
    }

    /// Asks for something about a mark, and stays on it.
    fn sort(&self, mark: &MarkId, ask: Ask) {
        self.pile.here.set(Some(mark.clone()));
        self.pile.preview.set(None);
        self.ask(ask);
    }

    /// Chooses the first of two groups, and then the second.
    fn join(&self, mark: &MarkId) {
        self.pile.here.set(Some(mark.clone()));
        let joining = self.pile.joining.get_untracked();
        let is_same = |joining: &MarkId| {
            self.pile.group(joining).as_ref().map(Group::id) == self.pile.group(mark).as_ref().map(Group::id)
        };

        match joining {
            Some(joining) if is_same(&joining) => self.stop(mark),
            Some(joining) => {
                self.pile.joining.set(None);
                self.sort(mark, Ask::Join { mark: joining, with: mark.clone() });
            }
            None if self.pile.groups.with_untracked(Vec::len) > 1 => {
                self.pile.preview.set(None);
                self.pile.joining.set(Some(mark.clone()));
                self.news.set(None);
                self.pile.to_here.request();
            }
            None => self.tell(Some(mark.to_string()), Tone::Bad, "There is nothing to join it with.".to_owned()),
        }
    }

    fn stop(&self, mark: &MarkId) {
        self.pile.leave();
        self.writing.set(None);
        self.pile.here.set(Some(mark.clone()));
        self.pile.to_here.request();
    }

    fn write_note(&self, mark: &Mark) {
        if self.is_free() {
            self.pile.leave();
            self.pile.here.set(Some(mark.id.clone()));
            self.write_about(mark.id.as_str(), &mark.note);
        }
    }

    /// Goes to the line that a mark is about.
    fn visit(&self, line: &str) {
        let quest = self.script.with_untracked(|script| {
            let quests = script.iter().flat_map(|script| &script.quests);

            quests.into_iter().position(|quest| quest.lines().iter().any(|other| other.id == line))
        });

        if let Some(quest) = quest.filter(|_| self.is_free()) {
            self.show(crate::page::Tab::Quest(quest));
            self.here.set(Some(line.to_owned()));
            self.to_here.request();
        }
    }
}

pub(crate) fn page(desk: &Desk) -> Element {
    let groups = desk.pile.groups.get();
    let marks: usize = groups.iter().map(|group| group.marks.len()).sum();
    let many = match (marks, groups.len()) {
        (0, _) => "Nothing is marked. In a quest, D on a line says that you don't like it.".to_owned(),
        (1, _) => "One mark.".to_owned(),
        (marks, 1) => format!("{marks} marks about one thing."),
        (marks, groups) => format!("{marks} marks about {groups} things. What stops the game comes first."),
    };
    let keys = "Enter changes what a mark says. ↑ and ↓ move, J joins two groups, O takes a mark out of its group, \
                Delete throws it away, and S shows what would be sent.";
    let problems = desk.pile.problems.get();

    View()
        .class("w-full gap-4")
        .child(Text(many).class("text-base text-stone-900"))
        .children((marks > 0).then(|| Text(keys).class(QUIET)))
        .children(
            problems.into_iter().map(|problem| Alert(format!("Not a mark: {problem}")).class("text-sm text-red-900")),
        )
        .children(groups.iter().map(|group| self::group(desk, group)))
}

fn group(desk: &Desk, group: &Group) -> Element {
    let first = &group.marks[0];
    let (id, joining) = (first.id.clone(), desk.pile.joining.get());
    let is_joining = joining.as_ref().is_some_and(|joining| group.marks.iter().any(|mark| mark.id == *joining));
    let join = match (&joining, is_joining) {
        (None, _) => "Join with…",
        (Some(_), true) => "Don't join",
        (Some(_), false) => "Join here",
    };
    let press = |act: fn(&Desk, &MarkId)| {
        let (desk, id) = (desk.clone(), id.clone());

        move || act(&desk, &id)
    };
    let title = title(desk, first);
    let named = |label: &str| format!("{label}: {title}");
    let visit = first.line().map(|line| {
        let (desk, line) = (desk.clone(), line.to_owned());

        Button("Go to the line").aria_label(named("Go to the line")).class(BUTTON).on_press(move || desk.visit(&line))
    });
    let preview = desk.pile.preview.get().filter(|preview| group.marks.iter().any(|mark| mark.id == preview.mark));
    let class = if is_joining { format!("{PANEL} border-teal-900") } else { PANEL.to_owned() };

    View()
        .key(group.id().as_str())
        .role(Role::Group)
        .aria_label(title.clone())
        .class(class)
        .child(Heading(2, title.clone()).class("text-base leading-6 font-bold text-stone-900"))
        .children(is_joining.then(|| Text("Go to the group that this belongs with, and press J.").class(QUIET)))
        .children(group.marks.iter().map(|mark| self::mark(desk, mark, group.marks.len() > 1)))
        .child(
            View()
                .class("flex-row flex-wrap gap-2 pt-2 border-t border-stone-300")
                .child(
                    Button("See what is sent")
                        .aria_label(named("See what is sent"))
                        .class(BUTTON)
                        .on_press(press(|desk, id| desk.sort(id, Ask::Preview { mark: id.clone() }))),
                )
                .child(Button(join).aria_label(named(join)).class(BUTTON).on_press(press(Desk::join)))
                .children(visit),
        )
        .children(preview.map(|preview| self::preview(desk, &preview)))
}

/// What a mark is about, in a line.
fn title(desk: &Desk, mark: &Mark) -> String {
    let at = &mark.moment.at;

    if let Some(id) = mark.line() {
        desk.line(id).map_or_else(
            || format!("{id}, which has gone"),
            |(line, _)| format!("{id}, {}: {}", line.speaker, line.says),
        )
    } else if let Some(check) = &mark.check {
        format!("{} fails", check.command)
    } else if let Some(subject) = &mark.moment.subject {
        format!("{subject}, in {}", at.quest)
    } else {
        format!("In {}", at.quest)
    }
}

fn mark(desk: &Desk, mark: &Mark, has_company: bool) -> Element {
    let id = mark.id.as_str();
    let who = match mark.from {
        rpg_moment::mark::Source::Owner => "yours",
        rpg_moment::mark::Source::Player => "from a player",
        rpg_moment::mark::Source::Check => "from a check",
    };
    let says = match &mark.check {
        Some(check) => check.said.last().cloned().unwrap_or_default(),
        None => mark.note.clone(),
    };
    let says = if says.is_empty() { "Nothing was said about it.".to_owned() } else { says };
    let is_written = desk.writing.with(|writing| writing.as_deref() == Some(id));
    let write = {
        let (desk, mark) = (desk.clone(), mark.clone());

        move || desk.write_note(&mark)
    };
    let press = |ask: Ask| {
        let (desk, id) = (desk.clone(), mark.id.clone());

        move || desk.sort(&id, ask.clone())
    };
    let named = |label: &str| format!("{label}: {}, {says}", mark.kind.name());
    let row = Pressable(format!("{}, {who}: {says}", mark.kind.name()))
        .test_id(id)
        .class("w-full gap-1 px-2 py-2 rounded-md hover:bg-stone-100 active:bg-stone-200 focus-visible:bg-stone-100")
        .on_press(write)
        .on_key(keys(desk, &mark.id, has_company))
        .child(Text(format!("{} · {who}", mark.kind.name())).class("text-xs text-stone-600"))
        .child(Text(says.clone()).class("text-base leading-6 text-stone-900"));
    let row =
        if desk.pile.here.with(|here| here.as_ref() == Some(&mark.id)) { row.focus_on(desk.pile.to_here) } else { row };

    View()
        .key(id)
        .class("w-full gap-1")
        .child(row)
        .child(if is_written {
            desk.note("What is wrong with it?", {
                let id = mark.id.clone();

                move |note| Ask::Note { mark: id.clone(), note }
            })
        } else {
            View()
                .class("flex-row flex-wrap gap-2 px-2")
                .children(has_company.then(|| {
                    Button("On its own")
                        .aria_label(named("On its own"))
                        .class(BUTTON)
                        .on_press(press(Ask::Split { mark: mark.id.clone() }))
                }))
                .child(
                    Button("Throw away")
                        .aria_label(named("Throw away"))
                        .class(BUTTON)
                        .on_press(press(Ask::Throw { mark: mark.id.clone() })),
                )
        })
        .children(news(desk, Some(id)))
}

fn keys(desk: &Desk, mark: &MarkId, has_company: bool) -> impl Fn(&KeyPress) -> EventOutcome + Send + Sync + 'static {
    let (desk, id) = (desk.clone(), mark.clone());

    move |press| {
        if press.ctrl || press.alt || press.meta {
            return EventOutcome::Unhandled;
        }

        match press.key.as_str() {
            "ArrowDown" => desk.step_mark(&id, 1),
            "ArrowUp" => desk.step_mark(&id, -1),
            "j" | "J" => desk.join(&id),
            "o" | "O" if has_company => desk.sort(&id, Ask::Split { mark: id.clone() }),
            "s" | "S" => desk.sort(&id, Ask::Preview { mark: id.clone() }),
            "Delete" => desk.sort(&id, Ask::Throw { mark: id.clone() }),
            "Escape" => desk.stop(&id),
            _ => return EventOutcome::Unhandled,
        }

        EventOutcome::Handled
    }
}

/// All that would be public, word for word.
fn preview(desk: &Desk, preview: &Preview) -> Element {
    let is_there = preview.posts.is_empty();
    let place = match preview.issue {
        None => "This would be a new issue. Anybody can read it.".to_owned(),
        Some(number) if is_there => format!("It is in issue #{number} already. Nothing more would be sent."),
        Some(number) => format!("This would be a comment on issue #{number}. Anybody can read it."),
    };
    let label = if is_there { "Put it away" } else { "Send it, for anybody to read" };
    let is_waiting = desk.news.get().as_ref().is_some_and(News::is_waiting);
    let id = preview.mark.clone();
    let send = {
        let (desk, ask) = (desk.clone(), Ask::Send { mark: id.clone(), digest: preview.digest.clone() });

        // What is on the page stays there until it is sent.
        move || desk.ask(ask.clone())
    };
    let close = {
        let (desk, id) = (desk.clone(), id.clone());

        move || desk.stop(&id)
    };
    let escape = {
        let (desk, id) = (desk.clone(), id.clone());

        move |press: &KeyPress| {
            if press.key == "Escape" {
                desk.stop(&id);

                EventOutcome::Handled
            } else {
                EventOutcome::Unhandled
            }
        }
    };
    let send = desk.pile.sends.get().then(|| Button(label).class(FIRST_BUTTON).enabled(!is_waiting).on_press(send));
    let how = send.is_none().then(|| {
        let does = if is_there { "puts it away" } else { "sends it" };

        Text(format!(
            "Nothing is sent from here, because rpg-studio was started without --public. This {does} too: \
             rpg mark send {id} --public"
        ))
        .class(QUIET)
    });

    View()
        .key("preview")
        .role(Role::Group)
        .aria_label("What would be sent")
        .class("w-full gap-2 p-3 rounded-md bg-stone-100")
        .on_key(escape)
        .child(Text(place).class("text-sm leading-5 font-semibold text-stone-900"))
        .children(preview.title.clone().map(|title| Text(title).class("text-base font-bold text-stone-900")))
        .children((!is_there).then(|| Text(format!("Labels: {}", preview.labels.join(", "))).class(QUIET)))
        .children(preview.posts.iter().map(|post| {
            Text(post.clone()).class("w-full p-2 rounded-md bg-white font-mono text-xs leading-5 text-stone-900")
        }))
        .children(how)
        .child(
            View()
                .class("flex-row flex-wrap gap-2")
                .child(Button("Close").class(BUTTON).focus_on(desk.pile.to_preview).on_press(close))
                .children(send),
        )
}

impl Desk {
    /// A field for a few words, where Enter asks and Escape doesn't.
    pub(crate) fn note(&self, label: &str, ask: impl Fn(String) -> Ask + Clone + Send + Sync + 'static) -> Element {
        let is_waiting = self.news.get().as_ref().is_some_and(News::is_waiting);
        let done = {
            let desk = self.clone();

            move || desk.ask(ask(desk.note.get_untracked()))
        };
        let stop = {
            let desk = self.clone();

            move || desk.stop_writing()
        };
        let keys = {
            let (done, stop) = (done.clone(), stop.clone());

            move |press: &KeyPress| {
                match press.key.as_str() {
                    "Enter" => done(),
                    "Escape" => stop(),
                    _ => return EventOutcome::Unhandled,
                }

                EventOutcome::Handled
            }
        };
        let note = self.note;

        View()
            .key("note")
            .class("w-full gap-2 px-2 py-2")
            .child(Text(label.to_owned()).id("note-label").class(QUIET))
            .child(
                View().class("w-full").on_key(keys).child(
                    TextInput()
                        .id("note")
                        .aria_labelled_by(["note-label"])
                        .class(FIELD)
                        .bind_value(move || note.get())
                        .focus_on(self.to_note)
                        .on_change(move |value| note.set(value.to_owned())),
                ),
            )
            .child(
                View()
                    .class("flex-row flex-wrap gap-2")
                    .child(Button("Mark it").class(FIRST_BUTTON).enabled(!is_waiting).on_press(done))
                    .child(Button("Never mind").class(BUTTON).enabled(!is_waiting).on_press(stop)),
            )
    }
}
