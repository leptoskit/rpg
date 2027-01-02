//! What would be sent, and sending it.

use std::collections::{HashMap, HashSet};

use rpg_core::Content;
use rpg_moment::mark::{Group, MarkId};
use sha2::{Digest, Sha256};

use crate::{Draft, Forge, Issue, Private, Tray};

/// Everything that sending would do.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Plan {
    /// What would be written, the most pressing first.
    pub parcels: Vec<Parcel>,
    /// Marks that are in an issue already, because the last time was cut
    /// short. They are only put away.
    pub there: Vec<(MarkId, u64)>,
    /// What can't be sent as it is.
    pub refused: Vec<Refused>,
    /// Marks in issues that can't be read. What is waiting could be in one of
    /// them already.
    pub unread: Vec<Unread>,
}

/// A mark in an issue that can't be read.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Unread {
    /// The number of the issue.
    pub issue: u64,
    /// Whether there is still something to do about it.
    pub is_open: bool,
    /// What is wrong with it.
    pub why: String,
}

/// One group.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Parcel {
    /// The id of the group.
    pub group: MarkId,
    /// Where it goes.
    pub to: To,
    /// Everything that it would make public.
    pub draft: Draft,
}

/// Where a group goes.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum To {
    /// Into an issue of its own.
    New,
    /// Under an open one about the same thing.
    Issue(u64),
}

/// A group that can't be sent.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Refused {
    /// The id of the group.
    pub group: MarkId,
    /// What is wrong with it.
    pub why: String,
}

/// A group that was sent.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Sent {
    /// The id of the group.
    pub group: MarkId,
    /// The issue it is in.
    pub issue: u64,
    /// How many marks it had.
    pub marks: usize,
}

impl Unread {
    /// All of them in these issues.
    #[must_use]
    pub fn all(issues: &[Issue]) -> Vec<Self> {
        let of = |issue: &Issue| {
            let (number, is_open) = (issue.number, issue.is_open());

            issue.marks().1.into_iter().map(move |why| Self { issue: number, is_open, why })
        };

        issues.iter().flat_map(of).collect()
    }
}

impl std::fmt::Display for Unread {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(formatter, "#{} has a mark that can't be read: {}", self.issue, self.why)
    }
}

impl Plan {
    /// Changes when anything that it would do does. Whoever has read it says so
    /// with this.
    #[must_use]
    pub fn digest(&self) -> String {
        let mut hasher = Sha256::new();
        // Written out with its lengths and quotes, so no two are the same.
        hasher.update(format!("{:?}{:?}", self.parcels, self.there));

        hasher.finalize().iter().take(16).map(|byte| format!("{byte:02x}")).collect()
    }
}

/// Works out what would be sent, and sends nothing.
///
/// `issues` are the ones that are there. `tray` is only asked what the owner has
/// put together or taken apart.
///
/// # Errors
///
/// The tray can't be read.
pub fn plan(
    tray: &Tray,
    groups: &[Group],
    issues: &[Issue],
    content: &Content,
    private: &Private,
) -> Result<Plan, String> {
    let moved = tray.moved()?;
    let mut known: Vec<(&Issue, Vec<rpg_moment::mark::Mark>)> = Vec::with_capacity(issues.len());
    let mut unread = Vec::new();
    let mut mark_issue: HashMap<MarkId, u64> = HashMap::new();

    for issue in issues {
        let (marks, problems) = issue.marks();
        let (number, is_open) = (issue.number, issue.is_open());
        unread.extend(problems.into_iter().map(|why| Unread { issue: number, is_open, why }));
        for mark in &marks {
            mark_issue.entry(mark.id.clone()).or_insert(number);
        }
        known.push((issue, marks));
    }

    let mut plan = Plan { unread, ..Plan::default() };

    for group in groups {
        let mut there_ids: HashSet<MarkId> = HashSet::new();
        let mut marks = Vec::new();

        for mark in &group.marks {
            if let Some(&issue_number) = mark_issue.get(&mark.id) {
                plan.there.push((mark.id.clone(), issue_number));
                there_ids.insert(mark.id.clone());
            } else {
                marks.push(mark.clone());
            }
        }

        if marks.is_empty() {
            continue;
        }

        // The owner has said what these belong with, so nothing is guessed.
        let is_placed = marks.iter().any(|mark| moved.contains_key(&mark.id));
        let was_sent = |others: &[rpg_moment::mark::Mark]| {
            !there_ids.is_empty() && others.iter().any(|mark| there_ids.contains(&mark.id))
        };
        let is_like = |others: &[rpg_moment::mark::Mark]| {
            !is_placed && marks.iter().any(|mark| others.iter().any(|other| mark.is_like(other)))
        };
        let same = known.iter().find(|(issue, others)| issue.is_open() && (was_sent(others) || is_like(others)));
        let to = same.map_or(To::New, |(issue, _)| To::Issue(issue.number));
        let id = group.id().clone();

        match Draft::new(&Group { marks }, content, private) {
            Ok(draft) => plan.parcels.push(Parcel { group: id, to, draft }),
            Err(why) => plan.refused.push(Refused { group: id, why }),
        }
    }

    Ok(plan)
}

/// Sends a plan. Each mark is put away as soon as it is in an issue. If that is
/// cut short, the next [`plan`] finds it there.
///
/// # Errors
///
/// Something in it is refused, or an open issue has a mark in it that can't be
/// read, and nothing is sent. Or something goes wrong on the way, and it says
/// which issues anybody can read by then.
pub fn send(tray: &Tray, plan: &Plan, forge: &dyn Forge) -> Result<Vec<Sent>, String> {
    if let Some(Refused { group, why }) = plan.refused.first() {
        return Err(format!("nothing was sent, because of group {group}: {why}"));
    }

    if let Some(unread) = plan.unread.iter().find(|unread| unread.is_open && !plan.parcels.is_empty()) {
        return Err(format!("nothing was sent, because {unread}. What is waiting could be in there already"));
    }

    for (id, issue) in &plan.there {
        tray.sent(id, *issue).map_err(|problem| format!("nothing was sent: {problem}"))?;
    }

    if plan.parcels.is_empty() {
        return Ok(Vec::new());
    }

    forge.prepare().map_err(|problem| format!("nothing was sent: {problem}"))?;

    // Every issue that has something new in it.
    let mut public: Vec<u64> = Vec::new();
    let sent: Result<Vec<Sent>, String> =
        plan.parcels.iter().map(|parcel| send_one(tray, parcel, forge, &mut public)).collect();

    sent.map_err(|problem| {
        let before: Vec<String> = public.iter().map(|issue| format!("#{issue}")).collect();
        let before = if before.is_empty() { "nothing".to_owned() } else { before.join(", ") };

        format!(
            "{problem}\nBefore that, this was made public: {before}. What is still waiting can be sent again: what \
             got there without an answer is found first"
        )
    })
}

fn send_one(tray: &Tray, parcel: &Parcel, forge: &dyn Forge, public: &mut Vec<u64>) -> Result<Sent, String> {
    let Draft { title, labels, posts } = &parcel.draft;
    let mut issue = match parcel.to {
        To::New => None,
        To::Issue(number) => Some(number),
    };

    for post in posts {
        let number = match issue {
            None => forge.create(title, labels, &post.text)?,
            Some(number) => {
                forge.comment(number, labels, &post.text)?;

                number
            }
        };

        issue = Some(number);

        if !public.contains(&number) {
            public.push(number);
        }

        post.marks.iter().try_for_each(|id| tray.sent(id, number))?;
    }

    Ok(Sent {
        group: parcel.group.clone(),
        issue: issue.ok_or("there was nothing to send")?,
        marks: posts.iter().map(|post| post.marks.len()).sum(),
    })
}
