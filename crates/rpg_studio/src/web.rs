//! The page in a browser: it is put on the screen, and talks to the server it
//! came from.

use std::time::Duration;

use gloo_net::http::{Request, Response};
use leptoskit::prelude::*;
use leptoskit::reactive::{Effect, Owner};
use leptoskit::web::{mount_element_to_body, set_timeout};
use rpg_script::Refusal;
use wasm_bindgen::prelude::wasm_bindgen;
use wasm_bindgen_futures::spawn_local;

use crate::ask::{Answer, Ask, DESK, Papers};
use crate::page::{Desk, Page};

#[wasm_bindgen(start)]
pub fn start() {
    let owner = Owner::new();
    let desk = owner.with(|| {
        let desk = Desk::new(|desk, ask| spawn_local(send(desk.clone(), ask)));
        let (words, to_words) = (desk.words(), desk.to_words());

        // The editor is on the page once what opened it has been drawn.
        Effect::new(move |_| {
            if to_words.get() > 0 {
                set_timeout(move || words.focus(), Duration::ZERO);
            }
        });

        desk
    });

    spawn_local(open(desk.clone()));
    mount_element_to_body(move || Page(desk.clone())).forget();
    // What the page knows lasts as long as its tab.
    std::mem::forget(owner);
}

async fn open(desk: Desk) {
    match read().await {
        Ok(papers) => desk.read(papers),
        Err(why) => desk.fail(&why),
    }
}

/// Asks, and reads everything again: whatever the answer is, the files may have
/// changed.
async fn send(desk: Desk, ask: Ask) {
    let answer = post(&ask).await;

    match (answer, read().await) {
        (Ok(answer), Ok(papers)) => {
            desk.read(papers);
            desk.answer(&ask, answer);
        }
        (Err(why), _) | (_, Err(why)) => desk.fail(&why),
    }
}

/// What the server answers: what it did, or why it won't.
async fn post(ask: &Ask) -> Result<Result<Answer, Refusal>, String> {
    let request = Request::post(DESK).json(ask).map_err(|error| error.to_string())?;
    let response = request.send().await.map_err(gone)?;

    // 403 is the guard, which is in plain text.
    match response.status() {
        200 => response.json().await.map(Ok).map_err(|error| error.to_string()),
        409 | 422 | 500 => response.json().await.map(Err).map_err(|error| error.to_string()),
        _ => Err(refused(response).await),
    }
}

async fn read() -> Result<Papers, String> {
    let response = Request::get(DESK).send().await.map_err(gone)?;

    match response.status() {
        200 => response.json().await.map_err(|error| error.to_string()),
        500 => {
            let refusal: Refusal = response.json().await.map_err(|error| error.to_string())?;

            Err(refusal.why().to_owned())
        }
        _ => Err(refused(response).await),
    }
}

fn gone(error: gloo_net::Error) -> String {
    format!("rpg-studio doesn't answer. Is it still running? ({error})")
}

async fn refused(response: Response) -> String {
    let status = response.status();

    match response.text().await {
        Ok(why) => format!("rpg-studio refused ({status}): {why}"),
        Err(error) => format!("rpg-studio refused ({status}): {error}"),
    }
}
