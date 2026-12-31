//! The editor for the words of a line. Everything the page needs of Canvist is
//! here.

use std::pin::pin;
use std::task::{Context, Poll, Waker};

use leptoskit::prelude::*;
use leptoskit_canvist::{CanvistState, Extensions, Format};

/// The one editor on the page, which moves to the line that is open.
#[derive(Clone, Copy, Debug)]
pub struct Words(CanvistState);

impl Words {
    /// An editor with nothing in it. `changed` is told what it says after
    /// every change.
    #[must_use]
    pub fn new(changed: impl Fn(String) + Send + Sync + 'static) -> Self {
        let words = Self(CanvistState::new(Extensions::paragraphs()));
        words.0.on_change(move |change| {
            if change.doc_changed {
                changed(words.read());
            }
        });

        words
    }

    /// Puts these words in it, and forgets the ones before.
    ///
    /// # Panics
    ///
    /// Plain text is always a document, so only if the editor is gone, and the
    /// page never disposes of it.
    pub fn write(self, says: &str) {
        self.0.load(Format::Text, says).unwrap_or_else(|error| panic!("plain text is always a document: {error}"));
    }

    /// What it says, on one line: a line of a script has no others, and only
    /// pasting can put them in.
    fn read(self) -> String {
        // An editor in this process answers at once.
        match pin!(self.0.export(Format::Text)).poll(&mut Context::from_waker(Waker::noop())) {
            Poll::Ready(Ok(text)) => {
                text.lines().map(str::trim).filter(|line| !line.is_empty()).collect::<Vec<_>>().join(" ")
            }
            Poll::Ready(Err(error)) => panic!("the page never disposes of its editor: {error}"),
            Poll::Pending => unreachable!("the document is in this process"),
        }
    }

    /// Moves the keyboard to it, once it is on the page.
    #[cfg(all(target_arch = "wasm32", feature = "csr"))]
    pub fn focus(self) {
        self.0.focus();
    }

    /// Where it is on the page.
    pub(crate) fn view(self) -> Element {
        CanvistEditor(self.0.id())
    }
}
