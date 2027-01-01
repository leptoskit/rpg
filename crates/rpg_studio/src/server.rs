//! The server. It listens on this machine alone, and answers one page.
//!
//! It writes files, so the danger is another website, open in another tab,
//! that sends requests to it. Every address starts with a token made when the
//! server starts, which that website can't know. On top of that, the request
//! has to come from this page, and has to have been sent to this address: a
//! website can point a name of its own at `127.0.0.1`.
//!
//! It has no rules of its own. [`rpg_script`] decides what may be written about
//! a line, and writes it: the quests and `lines.toml` in the content folder,
//! and `docs/story/prologue.md` beside it, which repeats the quests.
//! [`rpg_mark`] keeps the marks, in `out/marks` beside it. No request can name
//! a file: the id of a mark is sixteen hexadecimal digits or nothing.
//!
//! It makes a mark public only when it was started with leave to, and only what
//! was shown first, word for word.

use std::net::Ipv4Addr;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError};
use std::time::{SystemTime, UNIX_EPOCH};

use leptoskit_axum::axum::extract::{Request, State};
use leptoskit_axum::axum::http::{HeaderMap, HeaderValue, Method, StatusCode, header};
use leptoskit_axum::axum::middleware::{self, Next};
use leptoskit_axum::axum::response::{IntoResponse, Response};
use leptoskit_axum::axum::routing::get;
use leptoskit_axum::axum::{Json, Router};
use leptoskit_axum::static_files;
use leptoskit_axum::tokio::task::spawn_blocking;
use rpg_mark::{Draft, Forge, Private, To, Tray};
use rpg_moment::mark::{Group, Kind, Mark, MarkId, Source, at_line};
use rpg_script::{Author, Edit, Library, Lines, Refusal, Script, compare, lock, set, unlock, version};
use subtle::ConstantTimeEq;

use crate::ask::{Answer, Ask, DESK, Papers, Preview};

/// Who may talk to the server.
#[derive(Clone, Debug)]
pub struct Gate {
    token: String,
    /// The address without its scheme, such as `127.0.0.1:4100`.
    host: String,
}

impl Gate {
    /// A gate for the server on this port, with a token that nobody has had.
    ///
    /// # Errors
    ///
    /// The machine has no random numbers to give.
    pub fn new(port: u16) -> Result<Self, String> {
        let mut bytes = [0; 16];
        getrandom::fill(&mut bytes).map_err(|error| format!("no random numbers: {error}"))?;

        Ok(Self {
            token: bytes.iter().map(|byte| format!("{byte:02x}")).collect(),
            host: format!("{}:{port}", Ipv4Addr::LOCALHOST),
        })
    }

    /// Where the page is.
    #[must_use]
    pub fn address(&self) -> String {
        format!("http://{}/{}/", self.host, self.token)
    }

    /// Why a request is not let in, if it isn't.
    fn refuse(&self, method: &Method, path: &str, headers: &HeaderMap) -> Option<&'static str> {
        let text = |name| headers.get(name).map(HeaderValue::as_bytes);
        let token = path.trim_start_matches('/').split('/').next().unwrap_or_default();

        if !bool::from(token.as_bytes().ct_eq(self.token.as_bytes())) {
            return Some("That isn't the address that rpg-studio printed when it started. It is new each time.");
        }

        if text(header::HOST) != Some(self.host.as_bytes()) {
            return Some("This was sent to another address.");
        }

        // A browser always says where a request that can change something comes
        // from. It needn't for one that only reads.
        let is_ours = match text(header::ORIGIN) {
            Some(origin) => origin.strip_prefix(b"http://") == Some(self.host.as_bytes()),
            None => matches!(*method, Method::GET | Method::HEAD),
        };

        (!is_ours).then_some("This comes from another website.")
    }
}

/// What the server looks after.
pub struct Studio {
    /// The content folder.
    pub content: PathBuf,
    /// The version of the repository that the lines are compared with.
    pub compare: Option<String>,
    /// Whether a mark may be made public from here.
    pub sends: bool,
    /// Where that goes.
    pub forge: Box<dyn Forge + Send + Sync>,
}

/// One change at a time.
type Shared = Arc<Mutex<Studio>>;

/// Everything the server answers. `page` is the folder that `leptoskit build`
/// made.
pub fn router(gate: Gate, studio: Studio, page: &Path) -> Router {
    let inside = Router::new()
        .route(&format!("/{DESK}"), get(read).post(change))
        .with_state(Arc::new(Mutex::new(studio)))
        .fallback_service(static_files(page));

    // `nest` doesn't answer at the address itself, with its slash at the end.
    Router::new().nest_service(&format!("/{}", gate.token), inside).layer(middleware::from_fn_with_state(gate, guard))
}

async fn guard(State(gate): State<Gate>, request: Request, next: Next) -> Response {
    if let Some(why) = gate.refuse(request.method(), request.uri().path(), request.headers()) {
        return (StatusCode::FORBIDDEN, why).into_response();
    }

    let mut response = next.run(request).await;
    // The address is the key, so it goes nowhere else, and nothing of it is kept.
    response.headers_mut().insert(header::REFERRER_POLICY, HeaderValue::from_static("no-referrer"));
    response.headers_mut().insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));

    response
}

async fn read(State(studio): State<Shared>) -> Result<Json<Papers>, Refused> {
    with(studio, |studio| studio.read().map_err(Refusal::Failed)).await.map(Json)
}

async fn change(State(studio): State<Shared>, Json(ask): Json<Ask>) -> Result<Json<Answer>, Refused> {
    with(studio, move |studio| studio.change(ask)).await.map(Json)
}

impl Studio {
    fn library(&self) -> Result<Library, String> {
        Library::open(Some(self.content.clone()))
    }

    fn read(&self) -> Result<Papers, String> {
        let library = self.library()?;
        let waiting = Tray::beside(&self.content).read()?;

        Ok(Papers {
            script: Script::read(&library, &Lines::read(&self.content)?)?,
            compared: self.compare.as_deref().map(|with| compare(&library, with)).transpose()?,
            marks: waiting.groups,
            problems: waiting.problems,
            sends: self.sends,
        })
    }

    fn change(&self, ask: Ask) -> Result<Answer, Refusal> {
        let folder = &self.content;
        let tray = Tray::beside(folder);
        // The tray only refuses what isn't there any more, or never was.
        let sorted = |done: Result<(), String>| done.map(|()| Answer::Done).map_err(Refusal::Wrong);

        match ask {
            Ask::Save { line, says, how, revision } => {
                let edit = Edit { line, says: Some(says), how: Some(how), by: Author::Owner, unlock: false };

                set(folder, &edit, Some(&revision)).map(Answer::Saved)
            }
            Ask::Lock { line, revision } => lock(folder, &line, Some(&revision)).map(|()| Answer::Done),
            Ask::Unlock { line } => unlock(folder, &line).map(|()| Answer::Done),
            Ask::PutBack { line, revision } => self.put_back(line, &revision),
            Ask::Dislike { line, note } => self.dislike(&tray, &line, &note),
            Ask::Note { mark, note } => sorted(tray.note(&mark, &note)),
            Ask::Join { mark, with } => sorted(tray.join(&mark, &with)),
            Ask::Split { mark } => sorted(tray.split(&mark)),
            Ask::Throw { mark } => sorted(tray.throw(&mark)),
            Ask::Preview { mark } => {
                let (_, preview) = self.plan(&tray, mark)?;

                Ok(Answer::Preview(preview))
            }
            Ask::Send { mark, digest } => self.send(&tray, mark, &digest),
        }
    }

    fn put_back(&self, line: String, revision: &str) -> Result<Answer, Refusal> {
        let with = self.compare.as_deref().ok_or_else(|| Refusal::Wrong("nothing is compared".to_owned()))?;
        let compared = compare(&self.library().map_err(Refusal::Failed)?, with).map_err(Refusal::Failed)?;
        let old = compared.changes.into_iter().find(|change| change.line == line).and_then(|change| change.old);
        let old = old.ok_or_else(|| Refusal::Wrong(format!("{line} says the same as in {with}, or wasn't there")))?;
        let edit = Edit {
            line,
            says: Some(old.says),
            how: Some(old.how.unwrap_or_default()),
            // Nobody has said who wrote a draft, and that is what "ai" means too.
            by: old.by.unwrap_or(Author::Ai),
            unlock: false,
        };

        set(&self.content, &edit, Some(revision)).map(Answer::Saved)
    }

    fn dislike(&self, tray: &Tray, line: &str, note: &str) -> Result<Answer, Refusal> {
        let library = self.library().map_err(Refusal::Failed)?;
        let moment =
            at_line(line, &library.files, &library.content, &version(&self.content)).map_err(Refusal::Wrong)?;
        let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default();
        let mut mark = Mark::new(Source::Owner, Kind::Text, moment, now);
        note.trim().clone_into(&mut mark.note);

        tray.add(&mark).map(|_| Answer::Done).map_err(Refusal::Failed)
    }

    /// What sending the group of a mark would do.
    fn plan(&self, tray: &Tray, mark: MarkId) -> Result<(rpg_mark::Plan, Preview), Refusal> {
        let library = self.library().map_err(Refusal::Failed)?;
        let groups = tray.read().map_err(Refusal::Failed)?.groups;
        let is_in = |group: &Group| group.marks.iter().any(|other| other.id == mark);
        let group = groups.into_iter().find(is_in);
        let group = group.ok_or_else(|| Refusal::Wrong(format!("no mark called {mark} is waiting")))?;
        let issues = self.forge.issues().map_err(Refusal::Failed)?;
        let private = Private::here(library.files.values());
        let plan = rpg_mark::plan(tray, &[group], &issues, &library.content, &private).map_err(Refusal::Failed)?;

        if let Some(refused) = plan.refused.first() {
            return Err(Refusal::Wrong(format!("It would make something private public. {}", refused.why)));
        }

        let digest = plan.digest();
        let preview = if let Some(parcel) = plan.parcels.first() {
            if let Some(unread) = plan.unread.iter().find(|unread| unread.is_open) {
                return Err(Refusal::Wrong(format!("This could be in an issue already: {unread}")));
            }

            let Draft { title, labels, posts } = &parcel.draft;
            let (issue, title) = match parcel.to {
                To::New => (None, Some(title.clone())),
                // A comment has no title, and the issue keeps its own.
                To::Issue(number) => (Some(number), None),
            };
            let posts = posts.iter().map(|post| post.text.clone()).collect();

            Preview { mark, issue, title, labels: labels.clone(), posts, digest }
        } else {
            // It got there, and nobody heard.
            let issue = plan.there.first().map(|(_, issue)| *issue);

            Preview { mark, issue, title: None, labels: Vec::new(), posts: Vec::new(), digest }
        };

        Ok((plan, preview))
    }

    fn send(&self, tray: &Tray, mark: MarkId, digest: &str) -> Result<Answer, Refusal> {
        if !self.sends {
            return Err(Refusal::Wrong("rpg-studio was started without --public, so it sends nothing".to_owned()));
        }

        let (plan, preview) = self.plan(tray, mark).map_err(|refusal| match refusal {
            Refusal::Failed(why) => Refusal::Failed(format!("Nothing was sent: {why}")),
            other => other,
        })?;

        if preview.digest != digest {
            return Err(Refusal::Stale("what would be sent has changed since you read it".to_owned()));
        }

        let sent = rpg_mark::send(tray, &plan, &*self.forge).map_err(Refusal::Failed)?;

        sent.first()
            .map(|sent| sent.issue)
            .or(preview.issue)
            .map(Answer::Sent)
            .ok_or_else(|| Refusal::Failed("Nothing was sent: there was nothing to send".to_owned()))
    }
}

/// Does something slow, while nobody else touches the files.
async fn with<T: Send + 'static>(
    studio: Shared,
    work: impl FnOnce(&Studio) -> Result<T, Refusal> + Send + 'static,
) -> Result<T, Refused> {
    // Nothing in it is ever changed, so a panic can't have left it half done.
    let work = move || work(&studio.lock().unwrap_or_else(PoisonError::into_inner));

    match spawn_blocking(work).await {
        Ok(done) => done.map_err(Refused),
        Err(panic) => Err(Refused(Refusal::Failed(panic.to_string()))),
    }
}

struct Refused(Refusal);

impl IntoResponse for Refused {
    fn into_response(self) -> Response {
        let status = match self.0 {
            Refusal::Wrong(_) | Refusal::Broken(_) => StatusCode::UNPROCESSABLE_ENTITY,
            Refusal::Locked(_) | Refusal::Stale(_) => StatusCode::CONFLICT,
            Refusal::Failed(_) => StatusCode::INTERNAL_SERVER_ERROR,
        };

        (status, Json(self.0)).into_response()
    }
}
