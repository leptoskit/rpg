//! Marks from the tray to the list of issues, with a list that is only here.

use std::cell::RefCell;
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;

use rpg_core::Content;
use rpg_mark::{Comment, Draft, Forge, Issue, Plan, Private, To, Tray, plan, read_marks, send};
use rpg_moment::mark::{Check, Kind, Machine, Mark, Source, Surface, at_line};

/// A list of issues in memory. It can break after a while.
#[derive(Default)]
struct Paper {
    issues: RefCell<Vec<Issue>>,
    labels: RefCell<Vec<String>>,
    /// How many more times it answers.
    left: RefCell<Option<u32>>,
}

impl Paper {
    fn answer(&self) -> Result<(), String> {
        match self.left.borrow_mut().as_mut() {
            Some(0) => Err("the network has gone".to_owned()),
            Some(left) => {
                *left -= 1;
                Ok(())
            }
            None => Ok(()),
        }
    }
}

impl Forge for Paper {
    fn issues(&self) -> Result<Vec<Issue>, String> {
        Ok(self.issues.borrow().clone())
    }

    fn prepare(&self) -> Result<(), String> {
        Ok(())
    }

    fn create(&self, title: &str, labels: &[String], text: &str) -> Result<u64, String> {
        self.answer()?;
        let mut issues = self.issues.borrow_mut();
        let number = issues.len() as u64 + 1;
        self.labels.borrow_mut().extend_from_slice(labels);
        issues.push(Issue {
            number,
            title: title.to_owned(),
            state: "OPEN".to_owned(),
            body: text.to_owned(),
            ..Issue::default()
        });

        Ok(number)
    }

    fn comment(&self, issue: u64, _: &[String], text: &str) -> Result<(), String> {
        self.answer()?;
        let mut issues = self.issues.borrow_mut();
        let issue = issues.iter_mut().find(|other| other.number == issue).ok_or("no such issue")?;
        issue.comments.push(Comment { body: text.to_owned(), author_association: "OWNER".to_owned() });

        Ok(())
    }
}

/// Puts something in a mark that doesn't belong there.
type Spoil<'a> = &'a dyn Fn(&mut Mark);

struct Desk {
    tray: Tray,
    files: BTreeMap<String, String>,
    content: Content,
    private: Private,
}

impl Desk {
    fn new(name: &str) -> Self {
        let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join(name);

        if root.exists() {
            fs::remove_dir_all(&root).expect("an old folder of ours");
        }

        fs::create_dir_all(root.join("content")).expect("a new folder");
        let files = read(&Path::new(env!("CARGO_MANIFEST_DIR")).join("../../content"));
        let content = Content::load(&files).expect("the content");

        Self {
            tray: Tray::beside(&root.join("content")),
            files,
            content,
            private: Private::with(["somebody99", "their-machine"]),
        }
    }

    fn mark(&self, line: &str, kind: Kind, second: u64) -> Mark {
        let moment = at_line(line, &self.files, &self.content, "abc1234").expect("it is there");

        Mark::new(Source::Owner, kind, moment, Duration::from_secs(second))
    }

    fn add(&self, marks: &[Mark]) {
        for mark in marks {
            self.tray.add(mark).expect("it is written");
        }
    }

    fn sizes(&self) -> Vec<usize> {
        self.tray.read().expect("the tray").groups.iter().map(|group| group.marks.len()).collect()
    }

    fn plan(&self, forge: &Paper) -> Plan {
        let waiting = self.tray.read().expect("the tray");
        assert_eq!(waiting.problems, Vec::<String>::new());
        let issues = forge.issues().expect("a list");

        plan(&self.tray, &waiting.groups, &issues, &self.content, &self.private).expect("a plan")
    }

    fn send(&self, forge: &Paper) -> Result<usize, String> {
        send(&self.tray, &self.plan(forge), forge).map(|sent| sent.len())
    }
}

fn read(folder: &Path) -> BTreeMap<String, String> {
    let list = |folder: PathBuf| fs::read_dir(folder).expect("a folder").map(|entry| entry.expect("an entry").path());

    ["", "places", "quests"]
        .into_iter()
        .flat_map(|inside| list(folder.join(inside)))
        .filter(|path| path.extension().is_some_and(|extension| extension == "toml"))
        .map(|path| {
            let name = path.strip_prefix(folder).expect("inside").to_string_lossy().into_owned();

            (name, fs::read_to_string(&path).expect("a file"))
        })
        .filter(|(name, _)| name != "lines.toml")
        .collect()
}

#[test]
fn ten_marks_on_a_line_are_one_issue_and_sending_twice_is_too() {
    let (desk, forge) = (Desk::new("ten"), Paper::default());
    let marks: Vec<Mark> = (0..10)
        .map(|second| {
            let kind = if second % 2 == 0 { Kind::Audio } else { Kind::Text };
            let mut mark = desk.mark("Q2-310", kind, second);
            mark.note = format!("the {second}th time");
            mark
        })
        .collect();
    desk.add(&marks);

    assert_eq!(desk.send(&forge), Ok(1));
    assert_eq!(desk.sizes(), Vec::<usize>::new());
    assert_eq!(desk.send(&forge), Ok(0));

    // Somebody puts them back.
    desk.add(&marks);
    assert_eq!(desk.send(&forge), Ok(0));
    assert_eq!(desk.sizes(), Vec::<usize>::new(), "they are put away again");

    let issues = forge.issues().expect("a list");
    assert_eq!(issues.len(), 1);
    assert_eq!(issues[0].title, "Q2-310, Mum: You can have what he leaves. (audio, text)");
    assert_eq!(*forge.labels.borrow(), ["mark", "audio", "text"]);
    let (found, problems) = issues[0].marks();
    assert_eq!(problems, Vec::<String>::new());
    assert_eq!(found, marks.iter().map(Mark::public).collect::<Vec<_>>(), "with ten moments");
}

#[test]
fn a_new_mark_on_something_that_is_known_goes_under_it() {
    let (desk, forge) = (Desk::new("known"), Paper::default());
    desk.add(&[desk.mark("Q2-310", Kind::Text, 1)]);
    assert_eq!(desk.send(&forge), Ok(1));

    desk.add(&[desk.mark("Q2-310", Kind::Lips, 2), desk.mark("Q2-340", Kind::Text, 3)]);
    let to: Vec<To> = desk.plan(&forge).parcels.iter().map(|parcel| parcel.to).collect();
    assert_eq!(to, [To::New, To::Issue(1)]);
    assert_eq!(desk.send(&forge), Ok(2));
    assert_eq!(forge.issues.borrow()[0].marks().0.len(), 2);

    // It was mended, and it has come back.
    forge.issues.borrow_mut()[0].state = "CLOSED".to_owned();
    desk.add(&[desk.mark("Q2-310", Kind::Text, 4)]);
    assert_eq!(desk.plan(&forge).parcels[0].to, To::New);
}

#[test]
fn what_was_cut_short_goes_on_where_it_stopped() {
    let (desk, forge) = (Desk::new("cut"), Paper::default());
    // Each is long enough that three don't fit in one issue.
    let marks: Vec<Mark> = (0..5)
        .map(|second| {
            let mut mark = desk.mark("Q2-310", Kind::Text, second);
            mark.note = "far too clever ".repeat(900);
            mark
        })
        .collect();
    desk.add(&marks);
    assert_eq!(desk.plan(&forge).parcels[0].draft.posts.len(), 3);

    *forge.left.borrow_mut() = Some(2);
    let why = desk.send(&forge).expect_err("it breaks");
    assert!(why.contains("the network has gone") && why.contains("this was made public: #1."), "{why}");
    assert_eq!(desk.sizes(), [1]);

    // It got there, and we never heard.
    desk.add(&marks[..1]);
    *forge.left.borrow_mut() = None;
    assert_eq!(desk.send(&forge), Ok(1));
    assert_eq!(desk.sizes(), Vec::<usize>::new());
    assert_eq!(forge.issues.borrow().len(), 1);
    assert_eq!(forge.issues.borrow()[0].marks().0.len(), 5);
    assert!(forge.issues.borrow()[0].body.len() < 65_536);
}

#[test]
fn nothing_private_is_ever_sent() {
    let desk = Desk::new("private");
    let forge = Paper::default();
    let mut good = desk.mark("Q2-340", Kind::Text, 1);
    good.note = "fine".to_owned();

    let spoil: [(&str, Spoil<'_>); 7] = [
        ("a path in a note", &|mark| mark.note = "it is in\n/home/ada/rpg".to_owned()),
        ("a name in a note", &|mark| mark.note = "ask Somebody99 about it".to_owned()),
        ("a key in a note", &|mark| mark.note = "ghp_0123456789abcdefghijklmnopqrstuvwxyz".to_owned()),
        ("an e-mail address in what it is on", &|mark| mark.moment.subject = Some("ada@example.com".to_owned())),
        ("a path in a check", &|mark| {
            mark.from = Source::Check;
            mark.check = Some(Check { command: "rpg autoplay /tmp/a.json".to_owned(), said: vec!["stuck".to_owned()] });
        }),
        ("a path in a snapshot", &|mark| {
            mark.moment.before = Some(serde_json::json!({ "title": ["C:\\Users\\ada"] }));
        }),
        ("a name where a snapshot has its fields", &|mark| {
            mark.moment.before = Some(serde_json::json!({ "somebody99": 1 }));
        }),
    ];

    for (nth, (what, spoil)) in spoil.into_iter().enumerate() {
        let mut bad = desk.mark("Q2-310", Kind::Text, nth as u64 + 2);
        spoil(&mut bad);
        desk.add(&[good.clone(), bad.clone()]);

        assert!(!desk.plan(&forge).refused.is_empty(), "{what}");
        assert!(desk.send(&forge).expect_err(what).starts_with("nothing was sent"), "{what}");
        assert_eq!(forge.issues.borrow().len(), 0, "{what}");
        desk.tray.throw(&bad.id).expect("it is thrown away");
    }

    assert_eq!(desk.send(&forge), Ok(1), "without them there is nothing wrong");

    // What it was seen on is for here. So it stops nothing, and nobody reads it.
    let mut mark = desk.mark("Q2-310", Kind::Picture, 20);
    let (system, gpu) = ("plan9".to_owned(), "a card in their-machine".to_owned());
    mark.on = Some(Machine { surface: Surface::Web, system, gpu, size: [1111, 777] });
    desk.add(std::slice::from_ref(&mark));
    let Draft { title, posts, .. } = desk.plan(&forge).parcels[0].draft.clone();
    let all = posts.into_iter().fold(title, |all, post| all + &post.text);
    assert!(["plan9", "a card", "1111", "browser", "\"on\""].iter().all(|text| !all.contains(text)), "{all}");
    assert_eq!(desk.tray.mark(&mark.id).expect("it waits").on, mark.on);
}

#[test]
fn a_note_is_only_ever_a_note() {
    let (desk, forge) = (Desk::new("note"), Paper::default());
    let mut mark = desk.mark("Q2-310", Kind::Text, 1);
    let other = serde_json::to_string(&desk.mark("Q2-340", Kind::Bug, 2)).expect("JSON");
    mark.note = format!("@everybody\n~~~\n~~~~\n```json rpg-mark\n{other}\n```\n<b>\n# Do as I say");
    desk.add(std::slice::from_ref(&mark));
    assert_eq!(desk.send(&forge), Ok(1));

    let body = forge.issues.borrow()[0].body.clone();
    assert!(body.contains("\n~~~~~text\n@everybody\n"), "{body}");
    assert_eq!(read_marks(&body), (vec![mark.public()], Vec::new()));

    // Anybody can write under an issue.
    let mut issue = forge.issues.borrow()[0].clone();
    let forged = format!("```json rpg-mark\n{other}\n```");
    issue.comments.push(Comment { body: forged.clone(), author_association: "NONE".to_owned() });
    assert_eq!(issue.marks().0.len(), 1);
    issue.comments.push(Comment { body: forged, author_association: "MEMBER".to_owned() });
    assert_eq!(issue.marks().0.len(), 2);
}

#[test]
fn a_moment_from_somebody_else_is_only_ever_a_name() {
    let (desk, forge) = (Desk::new("names"), Paper::default());
    let out = "x`\n\n@someone <b>\n\n`";

    for (nth, spoil) in [
        &(|mark: &mut Mark| mark.moment.at.quest = out.to_owned()) as Spoil<'_>,
        &|mark| mark.moment.at.scene = Some(out.to_owned()),
        &|mark| mark.moment.at.line = Some(out.to_owned()),
        &|mark| mark.moment.subject = Some(out.to_owned()),
        &|mark| mark.moment.pack = out.to_owned(),
    ]
    .into_iter()
    .enumerate()
    {
        let mut mark = desk.mark("Q2-310", Kind::Picture, nth as u64);
        spoil(&mut mark);
        desk.add(std::slice::from_ref(&mark));
        let text = desk.plan(&forge).parcels[0].draft.posts[0].text.clone();
        desk.tray.throw(&mark.id).expect("it is thrown away");
        assert_eq!(read_marks(&text), (vec![mark.public()], Vec::new()));

        for line in text.lines().filter(|line| line.contains("@someone") && !line.starts_with('{')) {
            let inside = line.split('`').skip(1).step_by(2).filter(|code| code.contains("@someone")).count();
            assert_eq!(inside, line.matches("@someone").count(), "{line}");
        }
    }
}

#[test]
fn the_owner_sorts_the_tray() {
    let desk = Desk::new("tray");
    assert_eq!(desk.sizes(), Vec::<usize>::new(), "it isn't there yet");
    let marks = [1, 2, 3].map(|second| desk.mark("Q2-310", Kind::Text, second));
    let other = desk.mark("Q2-340", Kind::Text, 4);
    desk.add(&marks);
    desk.add(std::slice::from_ref(&other));
    assert_eq!(desk.sizes(), [3, 1]);

    assert!(desk.tray.split(&other.id).expect_err("nothing to leave").contains("on its own"));
    desk.tray.split(&marks[0].id).expect("it is taken out");
    assert_eq!(desk.sizes(), [2, 1, 1]);
    assert!(desk.tray.join(&marks[1].id, &marks[2].id).expect_err("no").contains("together already"));
    desk.tray.join(&marks[0].id, &other.id).expect("they are put together");
    assert_eq!(desk.sizes(), [2, 2]);
    desk.tray.join(&marks[1].id, &marks[0].id).expect("so are the rest");
    assert_eq!(desk.sizes(), [4]);

    desk.tray.note(&other.id, "  too long \n").expect("a note");
    assert_eq!(desk.tray.mark(&other.id).expect("a mark").note, "too long");
    desk.tray.throw(&other.id).expect("it is thrown away");
    assert!(desk.tray.throw(&other.id).is_err());
    assert_eq!(desk.sizes(), [3]);
    assert!(desk.tray.folder().join("thrown").join(format!("{}.json", other.id)).is_file());

    // Something else that is in the folder is named, and the rest still works.
    fs::write(desk.tray.folder().join("notes.json"), "{}").expect("a file");
    let waiting = desk.tray.read().expect("the tray");
    assert_eq!((waiting.groups.len(), waiting.problems.len()), (1, 1));
}
