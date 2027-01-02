//! A mark: a moment, what kind of fault it is, and a few words about it.
//!
//! The game, the studio and the command line all make the same record
//! (`docs/tools.md`, section 4). Until it is sent it waits in
//! `out/marks/<id>.json`, beside the content folder.

use std::collections::{BTreeMap, HashMap};
use std::fmt::{self, Write as _};
use std::io;
use std::time::Duration;

use rpg_core::Content;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::{Anchor, DEFAULT_PACK, Moment, Said, StoryIndex, VERSION, content_hash, words_hash};

/// The version of the record that this crate reads and writes.
pub const MARK_VERSION: u32 = 1;

/// How far apart the same thing can be in two marks, in metres, and still be
/// the same fault.
const NEAR: f64 = 5.0;

/// Something that is wrong, or could be better, at one moment of the game.
///
/// Its words can be changed until it is sent, and nothing in it after that.
/// Whether anybody is working on it isn't in here: that belongs to the list of
/// issues.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Mark {
    /// [`MARK_VERSION`].
    pub version: u32,
    /// Made where the mark is made, so that it exists with no network.
    pub id: MarkId,
    /// Who made it.
    pub from: Source,
    /// What it is about.
    pub kind: Kind,
    /// Their words. There may be none.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub note: String,
    /// Where it is.
    pub moment: Moment,
    /// What it was seen on. Only for a [`Kind::Picture`] or a [`Kind::Bug`],
    /// and never made public.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub on: Option<Machine>,
    /// What failed, when nobody saw it but a check did.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub check: Option<Check>,
    /// When it was made, in seconds since 1970. It puts them in order, and is
    /// never made public.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub made: Option<u64>,
}

/// Sixteen hexadecimal digits. It is the name of a file too, so nothing else is
/// an id.
#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct MarkId(String);

/// Who made a mark.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Source {
    /// The owner of the game.
    Owner,
    /// Somebody playing it.
    Player,
    /// A check that failed.
    Check,
}

/// What a mark is about.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    /// How it sounds.
    Audio,
    /// The lips don't match.
    Lips,
    /// How it looks.
    Picture,
    /// The words.
    Text,
    /// Something is broken.
    Bug,
    /// Something new.
    Idea,
}

/// What a fault was seen on.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Machine {
    /// Where the game was running.
    pub surface: Surface,
    /// The operating system, such as `"linux"`. Never the machine's name.
    pub system: String,
    /// What the graphics card calls itself.
    pub gpu: String,
    /// How many pixels were drawn, across and down.
    pub size: [u32; 2],
}

/// Where the game was running.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Surface {
    /// In a window of its own.
    Desktop,
    /// In a browser.
    Web,
}

/// A check that failed.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Check {
    /// The command that does it again.
    pub command: String,
    /// The last things it said.
    pub said: Vec<String>,
}

/// Marks that are one piece of work.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Group {
    /// In the order they were made. There is always one.
    pub marks: Vec<Mark>,
}

/// Which marks the owner has put together or taken apart. Marks with the same
/// name are a group, whatever they are about.
pub type Moved = BTreeMap<MarkId, MarkId>;

impl MarkId {
    /// The id as text.
    #[must_use]
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl TryFrom<String> for MarkId {
    type Error = String;

    fn try_from(text: String) -> Result<Self, String> {
        let is_hex = |byte: u8| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte);

        if text.len() == 16 && text.bytes().all(is_hex) {
            Ok(Self(text))
        } else {
            Err(format!("\"{text}\" is not the id of a mark, which is 16 of 0-9 and a-f"))
        }
    }
}

impl std::str::FromStr for MarkId {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, String> {
        text.to_owned().try_into()
    }
}

impl From<MarkId> for String {
    fn from(id: MarkId) -> Self {
        id.0
    }
}

impl fmt::Display for MarkId {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(&self.0)
    }
}

impl Kind {
    /// All of them, in the order of the number keys in the game.
    pub const ALL: [Self; 6] = [Self::Audio, Self::Lips, Self::Picture, Self::Text, Self::Bug, Self::Idea];

    /// The word for it in a file, and the label of its issue.
    #[must_use]
    pub const fn name(self) -> &'static str {
        match self {
            Self::Audio => "audio",
            Self::Lips => "lips",
            Self::Picture => "picture",
            Self::Text => "text",
            Self::Bug => "bug",
            Self::Idea => "idea",
        }
    }
}

impl std::str::FromStr for Kind {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, String> {
        let known = || Self::ALL.map(Self::name).join(", ");

        Self::ALL.into_iter().find(|kind| kind.name() == text).ok_or_else(|| format!("a mark is one of {}", known()))
    }
}

impl Source {
    /// The word for it in a file.
    #[must_use]
    pub const fn name(self) -> &'static str {
        match self {
            Self::Owner => "owner",
            Self::Player => "player",
            Self::Check => "check",
        }
    }
}

impl Mark {
    /// A mark with no words yet. `now` is the time since 1970: this crate has no
    /// clock.
    #[must_use]
    pub fn new(from: Source, kind: Kind, moment: Moment, now: Duration) -> Self {
        let mut hasher = Sha256::new();
        hasher.update(now.as_nanos().to_le_bytes());
        hasher.update(kind.name());
        serde_json::to_writer_pretty(HashWriter(&mut hasher), &moment).expect("a moment is plain data");
        let digest = hasher.finalize();
        let mut id = String::with_capacity(16);
        for byte in &digest[..8] {
            let _ = write!(id, "{byte:02x}");
        }

        Self {
            version: MARK_VERSION,
            id: MarkId(id),
            from,
            kind,
            note: String::new(),
            moment,
            on: None,
            check: None,
            made: Some(now.as_secs()),
        }
    }

    /// Reads one.
    ///
    /// # Errors
    ///
    /// It isn't a mark, or it is one of another version.
    pub fn from_json(text: &str) -> Result<Self, String> {
        #[derive(Deserialize)]
        struct Version {
            version: u32,
        }

        // A newer one can have fields that nobody here has heard of, so what it
        // is comes before what is in it.
        if let Ok(Version { version }) = serde_json::from_str(text) {
            check_version(version)?;
        }

        let mark: Self = serde_json::from_str(text).map_err(|error| error.to_string())?;
        mark.validate()?;

        Ok(mark)
    }

    /// The text of its file.
    ///
    /// # Panics
    ///
    /// Never: a mark is plain data.
    #[must_use]
    pub fn to_json(&self) -> String {
        serde_json::to_string_pretty(self).expect("a mark is plain data")
    }

    /// Whether it says what a mark can say.
    ///
    /// # Errors
    ///
    /// It doesn't, and this is why.
    pub fn validate(&self) -> Result<(), String> {
        check_version(self.version)?;

        if self.on.is_some() && !matches!(self.kind, Kind::Picture | Kind::Bug) {
            return Err(format!("`on` is for a picture or a bug, and this is {}", self.kind.name()));
        }

        if self.check.is_some() != (self.from == Source::Check) {
            return Err("`check` is there when a check made the mark, and only then".to_owned());
        }

        self.moment.validate()
    }

    /// What anybody may read of it: all but when it was made, what it was seen
    /// on, and the hashes of pictures that nobody else has. How the game went from the very start is
    /// only there for a bug, or when nothing else leads to the moment.
    #[must_use]
    pub fn public(&self) -> Self {
        let mut mark = self.clone();
        mark.made = None;
        mark.on = None;
        mark.moment.picture = None;
        mark.moment.clip = None;

        if mark.kind != Kind::Bug && mark.moment.before.is_some() {
            mark.moment.from_start = None;
        }

        mark
    }

    /// The line it is about, and not only the last one that was said before it.
    #[must_use]
    pub fn line(&self) -> Option<&str> {
        let is_about_a_line = match self.kind {
            Kind::Audio | Kind::Lips | Kind::Text => true,
            Kind::Picture | Kind::Bug | Kind::Idea => self.moment.at.scene.is_some() && self.moment.subject.is_none(),
        };

        self.moment.at.line.as_deref().filter(|_| is_about_a_line)
    }

    /// Whether two marks are likely to be the same fault: the same line, the
    /// same thing in about the same place, or the same check.
    #[must_use]
    pub fn is_like(&self, other: &Self) -> bool {
        let is_same_line = self.line().is_some() && self.line() == other.line();
        let is_same_check = match (&self.check, &other.check) {
            (Some(check), Some(others)) => check.command == others.command,
            _ => false,
        };
        let is_same_thing = self.line().is_none()
            && other.line().is_none()
            && self.moment.subject.is_some()
            && self.moment.subject == other.moment.subject
            && match (&self.moment.camera, &other.moment.camera) {
                (Some(here), Some(there)) => distance(here.target, there.target) <= NEAR,
                // Without a camera, what it is on is all there is to go by.
                _ => true,
            };

        is_same_line || is_same_check || is_same_thing
    }
}

/// The marks as pieces of work, the most pressing first.
#[must_use]
pub fn group(mut marks: Vec<Mark>, moved: &Moved) -> Vec<Group> {
    marks.sort_by(|a, b| (a.made, &a.id).cmp(&(b.made, &b.id)));

    // What the owner has decided comes first, so that a new mark finds it.
    let (placed, free): (Vec<_>, Vec<_>) = marks.into_iter().partition(|mark| moved.contains_key(&mark.id));
    let mut groups: Vec<Group> = Vec::new();
    let mut placed_groups: HashMap<Option<&MarkId>, usize> = HashMap::new();

    for mark in placed {
        let name = moved.get(&mark.id);

        if let Some(&idx) = placed_groups.get(&name) {
            groups[idx].marks.push(mark);
        } else {
            let idx = groups.len();
            placed_groups.insert(name, idx);
            groups.push(Group { marks: vec![mark] });
        }
    }

    for mark in free {
        match groups.iter_mut().find(|group| group.marks.iter().any(|other| other.is_like(&mark))) {
            Some(group) => group.marks.push(mark),
            None => groups.push(Group { marks: vec![mark] }),
        }
    }

    for group in &mut groups {
        group.marks.sort_by(|a, b| (a.made, &a.id).cmp(&(b.made, &b.id)));
    }

    groups.sort_by_key(Group::urgency);
    groups
}

impl Group {
    /// The id of its first mark, which is what the group is called.
    ///
    /// # Panics
    ///
    /// Never: [`group`] makes none without a mark.
    #[must_use]
    pub fn id(&self) -> &MarkId {
        &self.marks.first().expect("a group has a mark").id
    }

    /// The kinds of its marks, each once.
    #[must_use]
    pub fn kinds(&self) -> Vec<Kind> {
        let mut kinds: Vec<Kind> = self.marks.iter().map(|mark| mark.kind).collect();
        kinds.sort_unstable();
        kinds.dedup();

        kinds
    }

    /// What decides the order, smallest first: what stops the game, then what
    /// was marked most, then the owner's, then the newest.
    #[must_use]
    pub fn urgency(&self) -> impl Ord + use<> {
        use std::cmp::Reverse;

        let is_bug = self.marks.iter().any(|mark| mark.kind == Kind::Bug);
        let is_owners = self.marks.iter().any(|mark| mark.from == Source::Owner);
        let newest = self.marks.iter().filter_map(|mark| mark.made).max();

        (Reverse(is_bug), Reverse(self.marks.len()), Reverse(is_owners), Reverse(newest))
    }
}

/// The moment a line begins, for a fault that is there wherever you stand. It
/// has no snapshot, so it costs nothing to make.
///
/// # Errors
///
/// There is no such line, or a quest file can't be read.
pub fn at_line(line: &str, files: &BTreeMap<String, String>, content: &Content, build: &str) -> Result<Moment, String> {
    let index = StoryIndex::cached_from_files(files)?;
    let (Some(place), Some(words)) = (index.line(line), content.line(line)) else {
        return Err(format!("there is no line {line}"));
    };

    Ok(Moment {
        version: VERSION,
        pack: DEFAULT_PACK.to_owned(),
        content: content_hash(files),
        build: build.to_owned(),
        at: Anchor {
            quest: place.quest_stem.clone(),
            scene: Some(place.scene_id.clone()),
            line: Some(line.to_owned()),
            plus: 0,
        },
        picks: place.required_picks.clone(),
        before: None,
        since: None,
        from_start: None,
        camera: None,
        region: None,
        subject: Some(words.who.clone()),
        said: Some(Said { words: words_hash(&words.says), take: None }),
        deed: None,
        picture: None,
        clip: None,
    })
}

fn check_version(version: u32) -> Result<(), String> {
    if version == MARK_VERSION {
        Ok(())
    } else {
        Err(format!("the mark is version {version}, and this build reads version {MARK_VERSION}"))
    }
}

fn distance(a: [f64; 3], b: [f64; 3]) -> f64 {
    a.iter().zip(b).map(|(a, b)| (a - b).powi(2)).sum::<f64>().sqrt()
}

struct HashWriter<'a>(&'a mut Sha256);

impl io::Write for HashWriter<'_> {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        self.0.update(buf);
        Ok(buf.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::tests::load_repo_content;
    use crate::{CameraPose, FromStart};

    fn on_line(line: &str, kind: Kind, second: u64) -> Mark {
        let (files, content) = load_repo_content();
        let moment = at_line(line, &files, &content, "abc1234").expect("it is there");

        Mark::new(Source::Owner, kind, moment, Duration::from_secs(second))
    }

    /// Nobody is speaking, and the camera is on something.
    fn on_thing(subject: &str, east: f64, second: u64) -> Mark {
        let mut mark = on_line("Q2-010", Kind::Picture, second);
        mark.moment.at.scene = None;
        mark.moment.at.plus = 1460;
        mark.moment.subject = Some(subject.to_owned());
        mark.moment.camera =
            Some(CameraPose { eye: [east - 3.0, 101.5, 1.2], target: [east, 106.9, 4.0], fov_degrees: 50.0 });

        mark
    }

    fn sizes(marks: &[&Mark], moved: &Moved) -> Vec<usize> {
        group(marks.iter().copied().cloned().collect(), moved).iter().map(|group| group.marks.len()).collect()
    }

    #[test]
    fn a_mark_is_the_same_after_it_is_written_and_read() {
        let mut mark = on_line("Q2-310", Kind::Text, 1_798_700_000);
        mark.note = "too clever for a boy of eight".to_owned();
        assert_eq!(Mark::from_json(&mark.to_json()), Ok(mark.clone()));
        assert_eq!(mark.moment.at.scene.as_deref(), Some("q2_the_parcel"));

        // Only what has to be there.
        let least = r#"{ "version": 1, "id": "00112233445566ff", "from": "player", "kind": "idea",
            "moment": { "version": 1, "pack": "era-1", "content": "3f9c21ab04de", "build": "ecc0bed",
                        "at": { "quest": "q2_the_goat_on_the_roof" } } }"#;
        assert_eq!(Mark::from_json(least).map(|mark| mark.note), Ok(String::new()));
    }

    #[test]
    fn what_is_not_a_mark_is_refused() {
        let good = on_line("Q2-310", Kind::Text, 1).to_json();

        for (right, wrong) in [
            ("\"version\": 1,\n  \"id\"", "\"version\": 2,\n  \"id\""),
            ("\"kind\": \"text\"", "\"kind\": \"taste\""),
            ("\"from\": \"owner\"", "\"from\": \"check\""),
            ("\"made\": 1", "\"made\": 1, \"by\": \"somebody\""),
        ] {
            assert!(good.contains(right), "{right}");
            assert!(Mark::from_json(&good.replacen(right, wrong, 1)).is_err(), "{wrong}");
        }

        let newer = good.replacen("\"version\": 1", "\"version\": 2, \"mood\": \"cross\"", 1);
        let why = Mark::from_json(&newer).expect_err("it is newer");
        assert_eq!(why, "the mark is version 2, and this build reads version 1");

        for id in ["", "../../secret", "0011223344556677889", "00112233445566FF", "0011223344556/ff"] {
            assert!(MarkId::try_from(id.to_owned()).is_err(), "{id}");
        }

        let mut text = on_line("Q2-310", Kind::Text, 1);
        text.on = Some(Machine {
            surface: Surface::Desktop,
            system: "linux".to_owned(),
            gpu: "a card".to_owned(),
            size: [1920, 1080],
        });
        assert!(text.validate().is_err(), "words are the same on every machine");
        text.kind = Kind::Picture;
        assert_eq!(text.validate(), Ok(()));
    }

    #[test]
    fn two_marks_never_have_the_same_id() {
        let ids: std::collections::BTreeSet<_> =
            (0..100).map(|second| on_line("Q2-310", Kind::Text, second).id).collect();

        assert_eq!(ids.len(), 100);
    }

    #[test]
    fn what_is_only_for_us_is_not_public() {
        let mut mark = on_line("Q2-310", Kind::Picture, 1);
        let recording = rpg_core::Recording { until_tick: 9, actions: Vec::new() };
        mark.moment.picture = Some("a hash".to_owned());
        mark.on = Some(Machine {
            surface: Surface::Desktop,
            system: "linux".to_owned(),
            gpu: "a card".to_owned(),
            size: [1920, 1080],
        });
        mark.moment.from_start = Some(FromStart { scenario: "quest2-wall".to_owned(), recording });
        let public = mark.public();
        assert_eq!((public.made, &public.moment.picture, &public.on), (None, &None, &None));
        assert!(public.moment.from_start.is_some(), "nothing else leads there");

        mark.moment.before = Some(serde_json::json!({}));
        assert!(mark.public().moment.from_start.is_none());
        mark.kind = Kind::Bug;
        assert!(mark.public().moment.from_start.is_some());
    }

    #[test]
    fn marks_about_the_same_thing_are_one_piece_of_work() {
        let none = Moved::new();
        let (text, lips) = (on_line("Q2-310", Kind::Text, 1), on_line("Q2-310", Kind::Lips, 2));
        // Mum says this too.
        let other = on_line("Q2-340", Kind::Text, 3);
        assert_eq!(sizes(&[&text, &lips, &other], &none), [2, 1]);

        let (tree, near, far) = (
            on_thing("silk_cotton/bark", 50.0, 4),
            on_thing("silk_cotton/bark", 53.0, 5),
            on_thing("silk_cotton/bark", 90.0, 6),
        );
        // The same line was said last, and it isn't about that.
        let crab = on_thing("crab", 50.0, 7);
        assert_eq!(sizes(&[&tree, &near, &far, &crab, &on_line("Q2-010", Kind::Text, 8)], &none), [2, 1, 1, 1]);

        let stuck = |second, command: &str| Mark {
            from: Source::Check,
            check: Some(Check { command: command.to_owned(), said: Vec::new() }),
            ..on_thing(&format!("thing {second}"), 0.0, second)
        };
        assert_eq!(sizes(&[&stuck(1, "rpg check"), &stuck(2, "rpg check"), &stuck(3, "rpg bench")], &none), [2, 1]);
    }

    #[test]
    fn the_owner_has_the_last_word_about_groups() {
        let marks = [1, 2, 3].map(|second| on_line("Q2-310", Kind::Text, second));
        let other = on_line("Q2-340", Kind::Text, 4);
        let [first, second, third] = &marks;
        let mut moved = Moved::new();

        // One is taken out, and the others stay together.
        for (mark, name) in [(first, first), (second, second), (third, first)] {
            moved.insert(mark.id.clone(), name.id.clone());
        }
        assert_eq!(sizes(&[first, second, third, &other], &moved), [2, 1, 1]);

        // Two that are about different lines are put together, and a new one
        // about either line finds them.
        for mark in [first, &other] {
            moved.insert(mark.id.clone(), first.id.clone());
        }
        let new = on_line("Q2-340", Kind::Text, 5);
        assert_eq!(sizes(&[first, second, third, &other, &new], &moved), [4, 1]);
    }

    #[test]
    fn what_stops_the_game_comes_first() {
        let words = [1, 2, 9].map(|second| on_line("Q2-310", Kind::Text, second));
        let mut bug = on_line("Q2-340", Kind::Bug, 3);
        bug.from = Source::Player;
        let (old, new) = (on_line("Q2-350", Kind::Text, 4), on_line("Q2-360", Kind::Text, 5));
        let mut players = on_line("Q2-370", Kind::Text, 6);
        players.from = Source::Player;
        let marks: Vec<Mark> = words.into_iter().chain([old, new, players, bug]).collect();
        let order: Vec<String> = group(marks, &Moved::new())
            .iter()
            .map(|group| group.marks[0].moment.at.line.clone().expect("a line"))
            .collect();

        assert_eq!(order, ["Q2-340", "Q2-310", "Q2-360", "Q2-350", "Q2-370"]);
    }
}
