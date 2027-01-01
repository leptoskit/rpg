//! The server, over a real connection, with a copy of the real quests.

use std::fs;
use std::net::Ipv4Addr;
use std::path::{Path, PathBuf};

use leptoskit_axum::axum;
use leptoskit_axum::tokio::io::{AsyncReadExt as _, AsyncWriteExt as _};
use leptoskit_axum::tokio::net::{TcpListener, TcpStream};
use leptoskit_axum::tokio::{self, spawn};
use rpg_script::{Refusal, Saved, Script};
use rpg_studio::ask::{Ask, SCRIPT};
use rpg_studio::server::{Gate, router};

const QUEST: &str = "quests/q2_the_goat_on_the_roof.toml";

/// A server of its own for one test.
struct Studio {
    content: PathBuf,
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
        let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0)).await.expect("a free port");
        let port = listener.local_addr().expect("an address").port();
        let gate = Gate::new(port).expect("random numbers");
        let root = gate.address().split_once(&format!(":{port}")).expect("a port").1.to_owned();
        let router = router(gate, content.clone(), &desk.join("dist"));
        spawn(async move { axum::serve(listener, router).await });

        Self { content, port, root }
    }

    fn host(&self) -> String {
        format!("127.0.0.1:{}", self.port)
    }

    fn script(&self) -> String {
        format!("{}{SCRIPT}", self.root)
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

        self.send("POST", &self.script(), &headers, &serde_json::to_string(ask).expect("JSON")).await
    }

    async fn revision(&self) -> String {
        let script: Script = serde_json::from_str(&self.get(&self.script()).await.body).expect("a script");

        script.quests[1].revision.clone()
    }

    fn quest(&self) -> String {
        fs::read_to_string(self.content.join(QUEST)).expect("a quest")
    }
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
    let script: Script = serde_json::from_str(&studio.get(&studio.script()).await.body).expect("a script");
    assert_eq!(script.lines().count(), 202);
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
        for path in [root.to_owned(), format!("{root}{SCRIPT}"), format!("{root}index.html")] {
            assert_eq!(studio.send("GET", &path, &headers, "").await.status, 403, "{path}");
            assert_eq!(studio.send("POST", &path, &headers, &ask).await.status, 403, "{path}");
        }
    }

    // It isn't enough to have it somewhere else.
    let token = studio.root.trim_matches('/');
    let path = format!("/{SCRIPT}?token={token}");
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
        assert_eq!(studio.send("POST", &studio.script(), &headers, &ask).await.status, 403, "{origin}");
        assert_eq!(studio.send("GET", &studio.script(), &headers, "").await.status, 403, "{origin}");
    }

    // A change that doesn't say where it comes from.
    let headers = [("Host", &*host), ("Content-Type", "application/json")];
    assert_eq!(studio.send("POST", &studio.script(), &headers, &ask).await.status, 403);

    // A name of theirs that leads here.
    let theirs = format!("example.com:{}", studio.port);
    let origin = format!("http://{theirs}");
    let headers = [("Host", &*theirs), ("Origin", &origin), ("Content-Type", "application/json")];
    assert_eq!(studio.send("POST", &studio.script(), &headers, &ask).await.status, 403);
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
    let saved: Option<Saved> = serde_json::from_str(&reply.body).expect("what was saved");
    assert_eq!(saved.map(|saved| saved.says).as_deref(), Some("You can have whatever he leaves."));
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
