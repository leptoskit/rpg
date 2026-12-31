//! What would be sent, and sending it.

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

impl Parcel {
    /// Changes when anything in it does. Whoever has read it says so with this.
    #[must_use]
    pub fn digest(&self) -> String {
        let mut hasher = Sha256::new();
        // Written out with its lengths and quotes, so no two are the same.
        hasher.update(format!("{:?}{:?}", self.to, self.draft));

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
    let known: Vec<_> = issues.iter().map(|issue| (issue, issue.marks().0)).collect();
    let mut plan = Plan::default();

    for group in groups {
        let place = |id: &MarkId| {
            known.iter().find(|(_, marks)| marks.iter().any(|mark| mark.id == *id)).map(|(issue, _)| issue.number)
        };
        let (there, marks): (Vec<_>, Vec<_>) = group.marks.iter().cloned().partition(|mark| place(&mark.id).is_some());
        let was_sent =
            |marks: &[rpg_moment::mark::Mark]| marks.iter().any(|mark| there.iter().any(|sent| sent.id == mark.id));

        plan.there.extend(there.iter().filter_map(|mark| Some((mark.id.clone(), place(&mark.id)?))));

        if marks.is_empty() {
            continue;
        }

        // The owner has said what these belong with, so nothing is guessed.
        let is_placed = marks.iter().any(|mark| moved.contains_key(&mark.id));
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
/// Something in it is refused, and nothing is sent. Or something goes wrong on
/// the way, and it says what was sent before that.
pub fn send(tray: &Tray, plan: &Plan, forge: &dyn Forge) -> Result<Vec<Sent>, String> {
    if let Some(Refused { group, why }) = plan.refused.first() {
        return Err(format!("nothing was sent, because of group {group}: {why}"));
    }

    for (id, issue) in &plan.there {
        tray.sent(id, *issue)?;
    }

    if plan.parcels.is_empty() {
        return Ok(Vec::new());
    }

    forge.prepare()?;

    let mut sent: Vec<Sent> = Vec::new();

    for parcel in &plan.parcels {
        match send_one(tray, parcel, forge) {
            Ok(done) => sent.push(done),
            Err(problem) => {
                let before: Vec<String> = sent.iter().map(|sent| format!("#{}", sent.issue)).collect();
                let before = if before.is_empty() { "nothing".to_owned() } else { before.join(", ") };

                return Err(format!("{problem}\nBefore that, this was sent: {before}. The rest still waits"));
            }
        }
    }

    Ok(sent)
}

fn send_one(tray: &Tray, parcel: &Parcel, forge: &dyn Forge) -> Result<Sent, String> {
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
        post.marks.iter().try_for_each(|id| tray.sent(id, number))?;
    }

    Ok(Sent {
        group: parcel.group.clone(),
        issue: issue.ok_or("there was nothing to send")?,
        marks: posts.iter().map(|post| post.marks.len()).sum(),
    })
}
