//! `rpg-studio`: builds the page, and serves it to this machine.

use std::net::Ipv4Addr;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};

use clap::Parser;
use leptoskit_axum::tokio;
use leptoskit_axum::{axum, tokio::net::TcpListener};
use rpg_script::{Library, compare};
use rpg_studio::server::{Gate, Studio, router};

/// Read the quests as a script in a browser, change a line, and sort the marks.
#[derive(Parser)]
#[command(name = "rpg-studio", version)]
struct Cli {
    /// The content folder. By default, the nearest one here or above.
    #[arg(long, value_name = "FOLDER")]
    content: Option<PathBuf>,

    /// The port to listen on, on this machine only. By default, any free one.
    #[arg(long, default_value_t = 0)]
    port: u16,

    /// Show only the lines that differ from a branch, a tag or a commit, such as
    /// `origin/main`.
    #[arg(long, value_name = "GIT REF")]
    compare: Option<String>,

    /// Let the page make marks public, as issues that anybody can read. It
    /// shows each one first.
    #[arg(long)]
    public: bool,
}

#[tokio::main]
async fn main() -> ExitCode {
    match run(Cli::parse()).await {
        Ok(()) => ExitCode::SUCCESS,
        Err(problem) => {
            eprintln!("{problem}");

            ExitCode::FAILURE
        }
    }
}

async fn run(cli: Cli) -> Result<(), String> {
    let library = Library::open(cli.content)?;

    if let Some(with) = &cli.compare {
        compare(&library, with)?;
    }

    let page = build()?;
    let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, cli.port))
        .await
        .map_err(|error| format!("can't listen on port {}: {error}", cli.port))?;
    let port = listener.local_addr().map_err(|error| error.to_string())?.port();
    let gate = Gate::new(port)?;

    let studio =
        Studio { content: library.folder, compare: cli.compare, sends: cli.public, forge: Box::new(rpg_mark::Gh) };

    println!("\nThe script is at {}\nCtrl+C stops it.", gate.address());

    axum::serve(listener, router(gate, studio, &page)).await.map_err(|error| error.to_string())
}

/// Builds the page, which takes a moment when nothing has changed.
fn build() -> Result<PathBuf, String> {
    let here = Path::new(env!("CARGO_MANIFEST_DIR"));
    let built = Command::new("leptoskit").args(["build", "--release"]).current_dir(here).status().map_err(|error| {
        format!(
            "`leptoskit` builds the page, and it can't be run: {error}. https://leptoskit.dev says how to install it"
        )
    })?;

    if built.success() { Ok(here.join("dist")) } else { Err("the page can't be built. The reason is above".to_owned()) }
}
