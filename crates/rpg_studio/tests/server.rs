//! The server, over a real connection, with a copy of the real quests.

use std::fs;
use std::net::Ipv4Addr;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{Arc, Mutex};

use leptoskit_axum::axum;
use leptoskit_axum::tokio::io::{AsyncReadExt as _, AsyncWriteExt as _};
use leptoskit_axum::tokio::net::{TcpListener, TcpStream};
use leptoskit_axum::tokio::{self, spawn};
use rpg_mark::{Forge, Issue};
use rpg_moment::mark::MarkId;
use rpg_script::Refusal;
use rpg_studio::ask::{Answer, Ask, DESK, Papers, Preview};
use rpg_studio::server::{self, Gate, router};

const QUEST: &str = "quests/q2_the_goat_on_the_roof.toml";

/// A list of issues that is only here.
#[derive(Clone, Default)]
struct Paper(Arc<Mutex<Vec<Issue>>>);

impl Paper {
    fn count(&self) -> usize {
        self.0.lock().expect("nothing has panicked").len()
    }
}

impl Forge for Paper {
    fn issues(&self) -> Result<Vec<Issue>, String> {
        Ok(self.0.lock().expect("nothing has panicked").clone())
    }

    fn prepare(&self) -> Result<(), String> {
        Ok(())
    }

    fn create(&self, title: &str, _: &[String], text: &str) -> Result<u64, String> {
        let mut issues = self.0.lock().expect("nothing has panicked");
        let number = issues.len() as u64 + 1;
        let (title, state, body) = (title.to_owned(), "OPEN".to_owned(), text.to_owned());
        issues.push(Issue { number, title, state, body, ..Issue::default() });

        Ok(number)
    }

    fn comment(&self, issue: u64, _: &[String], _: &str) -> Result<(), String> {
        Err(format!("nothing here goes under {issue}"))
    }
}

/// A server of its own for one test.
struct Studio {
    content: PathBuf,
    issues: Paper,
    port: u16,
    /// Where the page is, without the host: `/token/`.
    root: String,
}

/// What came back.
struct Reply {
    status: u16,
    body: String,
}

impl Studio {
    async fn open(name: &str) -> Self {
        Self::open_with(name, false).await
    }

    async fn open_with(name: &str, sends: bool) -> Self {
        Self::serve(name, sends, None).await
    }

    async fn serve(name: &str, sends: bool, compare: Option<&str>) -> Self {
        let from = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
        let desk = Path::new(env!("CARGO_TARGET_TMPDIR")).join(name);

        if desk.exists() {
            fs::remove_dir_all(&desk).expect("an old folder of ours");
        }

        for file in [
            "content/cast.toml",
            "content/items.toml",
            "content/places/village.toml",
            "content/quests/q1_the_shy_leaf.toml",
            "content/quests/q2_the_goat_on_the_roof.toml",
            "content/scenarios/quest1-start.json",
            "docs/story/prologue.md",
        ] {
            fs::create_dir_all(desk.join(file).parent().expect("a folder")).expect("a new folder");
            fs::copy(from.join(file), desk.join(file)).expect(file);
        }

        fs::create_dir_all(desk.join("dist")).expect("a new folder");
        fs::write(desk.join("dist/index.html"), "the page").expect("a page");
        fs::write(desk.join("secret.txt"), "a secret").expect("a file next to the page");

        let content = desk.join("content");

        if let Some(branch) = compare {
            commit(&desk, branch);
        }

        let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0)).await.expect("a free port");
        let port = listener.local_addr().expect("an address").port();
        let gate = Gate::new(port).expect("random numbers");
        let root = gate.address().split_once(&format!(":{port}")).expect("a port").1.to_owned();
        let issues = Paper::default();
        let studio = server::Studio {
            content: content.clone(),
            compare: compare.map(str::to_owned),
            sends,
            forge: Box::new(issues.clone()),
        };
        let router = router(gate, studio, &desk.join("dist"));
        spawn(async move { axum::serve(listener, router).await });

        Self { content, issues, port, root }
    }

    fn host(&self) -> String {
        format!("127.0.0.1:{}", self.port)
    }

    fn desk(&self) -> String {
        format!("{}{DESK}", self.root)
    }

    /// Sends exactly this, as anybody could.
    async fn send(&self, method: &str, path: &str, headers: &[(&str, &str)], body: &str) -> Reply {
        let mut request =
            format!("{method} {path} HTTP/1.1\r\nConnection: close\r\nContent-Length: {}\r\n", body.len());

        for (name, value) in headers {
            request.push_str(&format!("{name}: {value}\r\n"));
        }

        request.push_str(&format!("\r\n{body}"));

        let mut stream = TcpStream::connect((Ipv4Addr::LOCALHOST, self.port)).await.expect("it is listening");
        stream.write_all(request.as_bytes()).await.expect("it listens to the end");
        let mut reply = Vec::new();
        stream.read_to_end(&mut reply).await.expect("an answer");
        let reply = String::from_utf8(reply).expect("text");
        let (head, body) = reply.split_once("\r\n\r\n").expect("a head and a body");
        let status = head.split(' ').nth(1).and_then(|status| status.parse().ok()).expect("a status");

        Reply { status, body: body.to_owned() }
    }

    async fn get(&self, path: &str) -> Reply {
        self.send("GET", path, &[("Host", &self.host())], "").await
    }

    /// What the page itself sends.
    async fn ask(&self, ask: &Ask) -> Reply {
        let origin = format!("http://{}", self.host());
        let headers = [("Host", &*self.host()), ("Origin", &origin), ("Content-Type", "application/json")];

        self.send("POST", &self.desk(), &headers, &serde_json::to_string(ask).expect("JSON")).await
    }

    async fn revision(&self) -> String {
        self.papers().await.script.quests[1].revision.clone()
    }

    async fn papers(&self) -> Papers {
        serde_json::from_str(&self.get(&self.desk()).await.body).expect("everything")
    }

    async fn answer(&self, ask: &Ask) -> Answer {
        let reply = self.ask(ask).await;
        assert_eq!(reply.status, 200, "{ask:?}: {}", reply.body);

        serde_json::from_str(&reply.body).expect("an answer")
    }

    fn quest(&self) -> String {
        fs::read_to_string(self.content.join(QUEST)).expect("a quest")
    }
}

/// Makes a folder a repository, with everything in it on one branch.
fn commit(folder: &Path, branch: &str) {
    let git = |arguments: &[&str]| {
        let said = Command::new("git")
            .arg("-C")
            .arg(folder)
            .args(arguments)
            .envs(["AUTHOR", "COMMITTER"].map(|who| (format!("GIT_{who}_NAME"), "A test")))
            .envs(["AUTHOR", "COMMITTER"].map(|who| (format!("GIT_{who}_EMAIL"), "test@example.invalid")))
            .output()
            .expect("git");
        assert!(said.status.success(), "{arguments:?}: {}", String::from_utf8_lossy(&said.stderr));

        String::from_utf8(said.stdout).expect("text").trim().to_owned()
    };

    git(&["init", "--quiet", &format!("--initial-branch={branch}")]);
    git(&["add", "content"]);
    let tree = git(&["write-tree"]);
    let commit = git(&["commit-tree", &tree, "-m", "a test"]);
    git(&["update-ref", &format!("refs/heads/{branch}"), &commit]);
}

fn save(says: &str, revision: String) -> Ask {
    Ask::Save { line: "Q2-310".to_owned(), says: says.to_owned(), how: String::new(), revision }
}

fn refusal(reply: &Reply) -> Refusal {
    serde_json::from_str(&reply.body).unwrap_or_else(|error| panic!("{error}: {}", reply.body))
}

#[tokio::test]
async fn it_serves_the_page_and_the_script_at_its_own_address() {
    let studio = Studio::open("serves").await;

    let page = studio.get(&studio.root).await;
    assert_eq!((page.status, page.body.as_str()), (200, "the page"));
    let papers = studio.papers().await;
    assert_eq!((papers.script.lines().count(), papers.marks.len(), papers.compared), (202, 0, None));
}

#[tokio::test]
async fn it_refuses_a_request_without_the_token() {
    let studio = Studio::open("token").await;
    let before = studio.quest();
    let ask = serde_json::to_string(&save("Mine now.", studio.revision().await)).expect("JSON");
    let origin = format!("http://{}", studio.host());
    let headers = [("Host", &*studio.host()), ("Origin", &origin), ("Content-Type", "application/json")];
    let wrong = format!("/{}/", "0".repeat(32));

    for root in ["/", "//", wrong.as_str(), &studio.root[..20], &studio.root.to_uppercase()] {
        for path in [root.to_owned(), format!("{root}{DESK}"), format!("{root}index.html")] {
            assert_eq!(studio.send("GET", &path, &headers, "").await.status, 403, "{path}");
            assert_eq!(studio.send("POST", &path, &headers, &ask).await.status, 403, "{path}");
        }
    }

    // It isn't enough to have it somewhere else.
    let token = studio.root.trim_matches('/');
    let path = format!("/{DESK}?token={token}");
    assert_eq!(studio.send("GET", &path, &[&headers[..], &[("Cookie", token)]].concat(), "").await.status, 403);
    assert_eq!(studio.quest(), before);
}

#[tokio::test]
async fn it_refuses_a_request_from_another_website() {
    let studio = Studio::open("origin").await;
    let before = studio.quest();
    let ask = serde_json::to_string(&save("Mine now.", studio.revision().await)).expect("JSON");
    let host = studio.host();
    let next_door = "http://127.0.0.1:1";
    let not_quite = format!("http://{host}.example.com");
    let secure = format!("https://{host}");

    // Even with the token, if it ever got out.
    for origin in ["https://example.com", next_door, &not_quite, &secure, "null", ""] {
        let headers = [("Host", &*host), ("Origin", origin), ("Content-Type", "application/json")];
        assert_eq!(studio.send("POST", &studio.desk(), &headers, &ask).await.status, 403, "{origin}");
        assert_eq!(studio.send("GET", &studio.desk(), &headers, "").await.status, 403, "{origin}");
    }

    // A change that doesn't say where it comes from.
    let headers = [("Host", &*host), ("Content-Type", "application/json")];
    assert_eq!(studio.send("POST", &studio.desk(), &headers, &ask).await.status, 403);

    // A name of theirs that leads here.
    let theirs = format!("example.com:{}", studio.port);
    let origin = format!("http://{theirs}");
    let headers = [("Host", &*theirs), ("Origin", &origin), ("Content-Type", "application/json")];
    assert_eq!(studio.send("POST", &studio.desk(), &headers, &ask).await.status, 403);
    assert_eq!(studio.send("GET", &studio.root, &[("Host", &theirs)], "").await.status, 403);

    assert_eq!(studio.quest(), before);
}

#[tokio::test]
async fn it_serves_nothing_from_outside_the_page() {
    let studio = Studio::open("outside").await;

    for path in ["../secret.txt", "%2e%2e/secret.txt", "..%2fsecret.txt", "../content/lines.toml"] {
        let reply = studio.get(&format!("{}{path}", studio.root)).await;

        assert_ne!(reply.status, 200, "{path}");
        assert!(!reply.body.contains("a secret"), "{path}");
    }
}

#[tokio::test]
async fn a_line_is_saved_as_the_owners_and_can_be_locked() {
    let studio = Studio::open("saves").await;
    let read = studio.revision().await;

    let reply = studio.ask(&save("You can have whatever he leaves.", read.clone())).await;
    assert_eq!(reply.status, 200, "{}", reply.body);
    let answer: Answer = serde_json::from_str(&reply.body).expect("what was saved");
    assert!(matches!(answer, Answer::Saved(saved) if saved.says == "You can have whatever he leaves."));
    assert!(studio.quest().contains(r#"{ line = "Q2-310", who = "mum", says = "You can have whatever he leaves." },"#));
    let page = || fs::read_to_string(studio.content.join("../docs/story/prologue.md")).expect("the page");
    assert!(page().contains("- `Q2-310` · **Mum** · You can have whatever he leaves.\n"));
    let lines = || fs::read_to_string(studio.content.join("lines.toml")).expect("entries");
    assert!(lines().contains("[Q2-310]\nby = \"owner\"\nwords = "), "{}", lines());

    // The page still has the file as it was before that.
    let reply = studio.ask(&save("You can have nothing.", read.clone())).await;
    assert_eq!(reply.status, 409);
    assert!(matches!(refusal(&reply), Refusal::Stale(why) if why.contains("has changed since it was read")));

    let line = "Q2-310".to_owned();
    assert_eq!(studio.ask(&Ask::Lock { line: line.clone(), revision: read }).await.status, 409);
    let revision = studio.revision().await;
    assert_eq!(studio.ask(&Ask::Lock { line: line.clone(), revision: revision.clone() }).await.status, 200);
    let reply = studio.ask(&save("You can have nothing.", revision.clone())).await;
    assert!(matches!(refusal(&reply), Refusal::Locked(_)));
    assert_eq!(studio.ask(&Ask::Unlock { line }).await.status, 200);

    // `rpg check` wouldn't have it, and says why.
    let reply = studio.ask(&save("", revision)).await;
    assert_eq!(reply.status, 422);
    assert!(refusal(&reply).why().contains("has to say something"));
    assert!(studio.quest().contains("whatever he leaves"));

    // Nor would it have one that the page says in other words.
    let ahead = page().replace("whatever he leaves", "the bones");
    fs::write(studio.content.join("../docs/story/prologue.md"), &ahead).expect("our own copy");
    let quest = studio.quest();
    let reply = studio.ask(&save("You can have nothing.", studio.revision().await)).await;
    assert_eq!(reply.status, 422);
    assert!(refusal(&reply).why().contains("docs/story/prologue.md:"), "{}", reply.body);
    assert_eq!((studio.quest(), page()), (quest, ahead));
}

fn dislike(line: &str, note: &str) -> Ask {
    Ask::Dislike { line: line.to_owned(), note: note.to_owned() }
}

#[tokio::test]
async fn a_line_that_nobody_likes_is_marked_and_sorted() {
    let studio = Studio::open("marks").await;
    let quest = studio.quest();

    for note in ["too clever for a boy of eight", "  and too long\n"] {
        assert_eq!(studio.answer(&dislike("Q2-310", note)).await, Answer::Done);
    }

    studio.answer(&dislike("Q2-340", "")).await;
    let marks = studio.papers().await.marks;
    assert_eq!(marks.iter().map(|group| group.marks.len()).collect::<Vec<_>>(), [2, 1]);
    let (one, other) = (marks[0].marks[0].id.clone(), marks[1].marks[0].id.clone());
    assert!(studio.content.join(format!("../out/marks/{one}.json")).is_file());
    assert_eq!(studio.quest(), quest, "no words have changed");

    studio.answer(&Ask::Split { mark: one.clone() }).await;
    assert_eq!(studio.papers().await.marks.len(), 3);
    studio.answer(&Ask::Join { mark: one.clone(), with: other.clone() }).await;
    studio.answer(&Ask::Note { mark: other.clone(), note: "she wouldn't say that".to_owned() }).await;
    let marks = studio.papers().await.marks;
    let group = marks.iter().find(|group| group.marks.len() == 2).expect("the two together");
    assert!(group.marks.iter().any(|mark| mark.id == other && mark.note == "she wouldn't say that"));
    studio.answer(&Ask::Throw { mark: other.clone() }).await;
    assert_eq!(studio.ask(&Ask::Throw { mark: other }).await.status, 422, "it has gone");
    assert_eq!(studio.ask(&dislike("Q2-999", "")).await.status, 422);
}

#[tokio::test]
async fn the_id_of_a_mark_is_never_a_path() {
    let studio = Studio::open("path").await;
    let secret = studio.content.join("../secret.txt");
    let origin = format!("http://{}", studio.host());
    let headers = [("Host", &*studio.host()), ("Origin", &origin), ("Content-Type", "application/json")];

    for id in ["../../secret.txt", "../../../secret", "/etc/hostname", "", "0011223344556/ff"] {
        for ask in [
            format!(r#"{{"throw":{{"mark":"{id}"}}}}"#),
            format!(r#"{{"note":{{"mark":"{id}","note":"x"}}}}"#),
            format!(r#"{{"dislike":{{"line":"Q2-310","note":"x","file":"{id}"}}}}"#),
        ] {
            let status = studio.send("POST", &studio.desk(), &headers, &ask).await.status;
            assert_eq!(status, 422, "{ask}");
        }
    }

    assert!(secret.is_file() && !studio.content.join("../out").exists());
}

async fn preview(studio: &Studio, mark: &MarkId) -> Preview {
    match studio.answer(&Ask::Preview { mark: mark.clone() }).await {
        Answer::Preview(preview) => preview,
        other => panic!("{other:?}"),
    }
}

#[tokio::test]
async fn nothing_is_sent_unless_it_was_started_to() {
    let studio = Studio::open("quiet").await;
    studio.answer(&dislike("Q2-310", "shorter")).await;
    let papers = studio.papers().await;
    let mark = papers.marks[0].marks[0].id.clone();
    let digest = preview(&studio, &mark).await.digest;

    let reply = studio.ask(&Ask::Send { mark, digest }).await;
    assert_eq!((papers.sends, reply.status), (false, 422));
    assert!(refusal(&reply).why().contains("without --public"));
    assert_eq!((studio.issues.count(), studio.papers().await.marks.len()), (0, 1));
}

#[tokio::test]
async fn only_what_was_read_is_sent() {
    let studio = Studio::open_with("sends", true).await;
    studio.answer(&dislike("Q2-310", "shorter")).await;
    let mark = studio.papers().await.marks[0].marks[0].id.clone();
    let read = preview(&studio, &mark).await;
    assert_eq!((read.issue, &read.labels[..]), (None, &["mark".to_owned(), "text".to_owned()][..]));
    assert!(read.posts[0].contains("shorter"));

    // Somebody adds to it after that.
    studio.answer(&dislike("Q2-310", "much shorter")).await;
    let reply = studio.ask(&Ask::Send { mark: mark.clone(), digest: read.digest }).await;
    assert_eq!((reply.status, studio.issues.count()), (409, 0));

    studio.answer(&Ask::Note { mark: mark.clone(), note: "it is in /home/ada/notes".to_owned() }).await;
    let reply = studio.ask(&Ask::Preview { mark: mark.clone() }).await;
    assert_eq!(reply.status, 422);
    assert!(refusal(&reply).why().contains("a file's place on a computer: /home/ada/notes"));

    studio.answer(&Ask::Note { mark: mark.clone(), note: String::new() }).await;
    let read = preview(&studio, &mark).await;
    assert_eq!(studio.answer(&Ask::Send { mark, digest: read.digest }).await, Answer::Sent(1));
    assert_eq!((studio.issues.count(), studio.papers().await.marks.len()), (1, 0));
    assert_eq!(studio.issues.0.lock().expect("nothing has panicked")[0].body, read.posts[0]);
}

#[tokio::test]
async fn a_mark_that_is_in_an_issue_already_is_put_away() {
    let studio = Studio::open_with("there", true).await;
    studio.answer(&dislike("Q2-310", "shorter")).await;
    let mark = studio.papers().await.marks[0].marks[0].id.clone();
    let digest = preview(&studio, &mark).await.digest;
    assert_eq!(studio.answer(&Ask::Send { mark: mark.clone(), digest }).await, Answer::Sent(1));

    // As if nobody had heard that it got there.
    let folder = studio.content.join("../out/marks");
    fs::rename(folder.join(format!("sent/1/{mark}.json")), folder.join(format!("{mark}.json"))).expect("it is back");
    let read = preview(&studio, &mark).await;
    assert_eq!((read.issue, read.title, read.posts), (Some(1), None, Vec::new()));
    assert_eq!(studio.papers().await.marks.len(), 1, "looking changes nothing");
    assert_eq!(studio.answer(&Ask::Send { mark, digest: read.digest }).await, Answer::Sent(1));
    assert_eq!((studio.issues.count(), studio.papers().await.marks.len()), (1, 0));
}

#[tokio::test]
async fn what_got_there_is_named_when_the_rest_does_not() {
    let studio = Studio::open_with("half", true).await;

    // Too much for an issue, so the rest goes under it, and here nothing can.
    for _ in 0..5 {
        studio.answer(&dislike("Q2-310", &"far too clever ".repeat(900))).await;
    }

    let mark = studio.papers().await.marks[0].marks[0].id.clone();
    let digest = preview(&studio, &mark).await.digest;
    let reply = studio.ask(&Ask::Send { mark, digest }).await;
    let why = refusal(&reply);
    assert!(matches!(&why, Refusal::Failed(why) if why.contains("this was made public: #1.")), "{why:?}");
    assert_eq!((reply.status, studio.issues.count()), (500, 1));
}

#[tokio::test]
async fn a_line_that_was_rewritten_can_be_put_back() {
    let studio = Studio::serve("compare", false, Some("before")).await;
    let before = studio.quest();
    let changes = async || studio.papers().await.compared.expect("a comparison").changes;
    assert_eq!(changes().await, []);

    studio.answer(&save("You can have whatever he leaves.", studio.revision().await)).await;
    let found = changes().await;
    assert_eq!(found.iter().map(|change| &*change.line).collect::<Vec<_>>(), ["Q2-310"]);

    let line = "Q2-310".to_owned();
    let stale = Ask::PutBack { line: line.clone(), revision: "another".to_owned() };
    assert_eq!(studio.ask(&stale).await.status, 409);
    let revision = studio.revision().await;
    studio.answer(&Ask::PutBack { line: line.clone(), revision }).await;
    assert_eq!((studio.quest(), changes().await), (before, Vec::new()));
    let lines = fs::read_to_string(studio.content.join("lines.toml")).expect("entries");
    assert!(lines.contains("[Q2-310]\nby = \"ai\""), "it isn't the owner's any more: {lines}");

    let again = Ask::PutBack { line, revision: studio.revision().await };
    assert_eq!(studio.ask(&again).await.status, 422);
}
