//! The server. It listens on this machine alone, and answers one page.
//!
//! It writes files, so the danger is another website, open in another tab,
//! that sends requests to it. Every address starts with a token made when the
//! server starts, which that website can't know. On top of that, the request
//! has to come from this page, and has to have been sent to this address: a
//! website can point a name of its own at `127.0.0.1`.
//!
//! It has no rules of its own. [`rpg_script`] decides what may be written, and
//! writes it: the quests and `lines.toml` in the content folder, and one file
//! outside it, `docs/story/prologue.md`, which repeats the quests. No request
//! can name a file.

use std::net::Ipv4Addr;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError};

use leptoskit_axum::axum::extract::{Request, State};
use leptoskit_axum::axum::http::{HeaderMap, HeaderValue, Method, StatusCode, header};
use leptoskit_axum::axum::middleware::{self, Next};
use leptoskit_axum::axum::response::{IntoResponse, Response};
use leptoskit_axum::axum::routing::get;
use leptoskit_axum::axum::{Json, Router};
use leptoskit_axum::static_files;
use leptoskit_axum::tokio::task::spawn_blocking;
use rpg_script::{Author, Edit, Library, Lines, Refusal, Saved, Script, lock, set, unlock};
use subtle::ConstantTimeEq;

use crate::ask::{Ask, SCRIPT};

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

/// The content folder. One change at a time.
type Folder = Arc<Mutex<PathBuf>>;

/// Everything the server answers. `page` is the folder that `leptoskit build`
/// made.
pub fn router(gate: Gate, content: PathBuf, page: &Path) -> Router {
    let inside = Router::new()
        .route(&format!("/{SCRIPT}"), get(read).post(change))
        .with_state(Arc::new(Mutex::new(content)))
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

async fn read(State(folder): State<Folder>) -> Result<Json<Script>, Refused> {
    let read = |folder: &Path| {
        let library = Library::open(Some(folder.to_owned()))?;

        Script::read(&library, &Lines::read(folder)?)
    };

    with(folder, move |folder| read(folder).map_err(Refusal::Failed)).await.map(Json)
}

/// What a saved line has become, or nothing when only its lock has changed.
async fn change(State(folder): State<Folder>, Json(ask): Json<Ask>) -> Result<Json<Option<Saved>>, Refused> {
    let done = with(folder, move |folder| match ask {
        Ask::Save { line, says, how, revision } => {
            let edit = Edit { line, says: Some(says), how: Some(how), by: Author::Owner, unlock: false };

            set(folder, &edit, Some(&revision)).map(Some)
        }
        Ask::Lock { line, revision } => lock(folder, &line, Some(&revision)).map(|()| None),
        Ask::Unlock { line } => unlock(folder, &line).map(|()| None),
    });

    done.await.map(Json)
}

/// Does something slow with the content, while nobody else touches it.
async fn with<T: Send + 'static>(
    folder: Folder,
    work: impl FnOnce(&Path) -> Result<T, Refusal> + Send + 'static,
) -> Result<T, Refused> {
    // The path is never changed, so a panic can't have left it half done.
    let work = move || work(&folder.lock().unwrap_or_else(PoisonError::into_inner));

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
