//! Films whoever plays, without a window and through the same code.

use std::io::Write as _;
use std::path::Path;
use std::process::{Child, Command, Stdio};

use image::RgbaImage;
use leptoskit_game::{CameraCut, GameApp, GameSession, propagate_transforms};
use leptoskit_native::components::View;
use rpg_core::{Content, Scenario};
use rpg_look::{Pen, Size};

use crate::play::Game;
use crate::words::{Words, words};

/// Frames a second.
const FPS: u16 = 30;

/// Writes `seconds` of it to `out`, starting `from` seconds in, or less if the player finishes. Then checks that the drawing changed nothing.
pub(crate) fn film(
    mut app: GameApp,
    (content, mut undrawn): (&Content, Scenario),
    size: Size,
    (from, seconds): (f32, f32),
    out: &Path,
) -> Result<(), String> {
    #[expect(clippy::cast_precision_loss, reason = "pictures are small")]
    let (aspect, high) = (size.width as f32 / size.height as f32, size.height as f32);
    let pens = Pens::for_height(high)?;
    #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "a film is a few minutes")]
    let frames = |seconds: f32| (seconds * f32::from(FPS)).round() as u32;

    for _ in 0..frames(from) {
        app.update(1.0 / f32::from(FPS));
        propagate_transforms(app.world_mut());
    }
    if from > 0.0 {
        app.world_mut().insert(CameraCut);
    }

    let mut session = GameSession::new(app, size.width, size.height);
    let mut projector = Projector::open(out, size)?;

    for _ in 0..frames(seconds) {
        let picture = session.step_and_render(1.0 / f32::from(FPS), |_| View()).map_err(|error| error.to_string())?;
        let mut picture = RgbaImage::from_raw(size.width, size.height, picture).ok_or("half a picture")?;
        let game = session.app().world().get::<Game>().ok_or("the game is gone")?;

        for words in words(game, aspect) {
            pens.write(&mut picture, &words);
        }

        projector.show(&picture)?;

        if game.rules.is_over() {
            break;
        }
    }

    projector.close()?;
    let game = session.app().world().get::<Game>().ok_or("the game is gone")?;
    let drawn = &game.rules.scenario.state;
    undrawn.replay(content, &game.rules.scenario.recording())?;

    let (drawn, tick, undrawn) = (drawn.hash(), drawn.tick, undrawn.state.hash());

    if drawn == undrawn {
        println!("{}: {tick} ticks. Hash {drawn}, the same as without drawing.", out.display());
        Ok(())
    } else {
        Err(format!("drawing changed the rules: after {tick} ticks the hash is {drawn}, and without drawing {undrawn}"))
    }
}

/// One for what is underneath, one for what is beside things, and one for what is said.
pub(crate) struct Pens {
    small: Pen,
    middle: Pen,
    large: Pen,
}

#[expect(
    clippy::cast_possible_truncation,
    clippy::cast_sign_loss,
    clippy::cast_precision_loss,
    reason = "inside a picture"
)]
impl Pens {
    pub(crate) fn for_height(high: f32) -> Result<Self, String> {
        Ok(Self {
            small: Pen::new((high / 48.0).max(9.0))?,
            middle: Pen::new((high / 36.0).max(10.0))?,
            large: Pen::new((high / 27.0).max(12.0))?,
        })
    }

    pub(crate) fn write(&self, picture: &mut RgbaImage, words: &Words) {
        let (width, height) = picture.dimensions();
        let Self { small, middle, large } = self;
        let pad = small.line() / 2;

        match words {
            // A film waits for each picture until it has everything.
            Words::Cover => {}
            Words::Label(lines) => {
                for (line, y) in lines.iter().zip((pad..).step_by(small.line() as usize)) {
                    small.write_over(picture, pad, y, line);
                }
            }
            Words::Panel(lines) => {
                let across = lines.iter().map(|line| small.width(line)).fold(0.0, f32::max).ceil() as u32;
                let left = width.saturating_sub(across + pad * 2);
                darken(
                    picture,
                    (left - pad.min(left), pad),
                    (across + pad * 2, small.line() * lines.len() as u32),
                    0.6,
                );

                for (line, y) in lines.iter().zip((pad..).step_by(small.line() as usize)) {
                    small.write(picture, left, y, line);
                }
            }
            Words::Prompt { at: (across, down), has_mark, line, is_left, held } => {
                let (x, y) = (across * width as f32, down * height as f32);
                let round = middle.line() as f32 / 6.0;

                if *has_mark {
                    dot(picture, (x, y), round);
                }

                let long = middle.width(line);
                let left = if *is_left { x - round * 3.0 - long } else { x + round * 3.0 }.max(0.0);
                let top = (y - middle.line() as f32 * 0.45).max(0.0);
                shade(picture, (left, top), (long, middle.line() as f32), 0.5);
                middle.write_over(picture, left as u32, top as u32, line);

                if let Some(held) = held {
                    let under = (left as u32, top as u32 + middle.line());
                    darken(picture, under, (long as u32, 3), 0.5);
                    lighten(picture, under, ((long * held) as u32, 3));
                }
            }
            Words::Spoken(lines) => {
                let top = height.saturating_sub(large.line() * lines.len() as u32 + large.line());
                let from = top.saturating_sub(large.line() * 2);

                for y in from..height {
                    let part = (y - from) as f32 / (height - from) as f32;
                    darken(picture, (0, y), (width, 1), part * part * (3.0 - part * 2.0) * 0.72);
                }

                for (line, y) in lines.iter().zip((top..).step_by(large.line() as usize)) {
                    let left = (width as f32 - large.width(line)).max(0.0) / 2.0;
                    large.write_over(picture, left as u32, y, line);
                }
            }
        }
    }
}

/// Every pixel in a rectangle, as far as it lies in the picture.
fn each(picture: &mut RgbaImage, (x, y): (u32, u32), (across, down): (u32, u32), mut change: impl FnMut(&mut u8)) {
    for y in y..(y + down).min(picture.height()) {
        for x in x..(x + across).min(picture.width()) {
            picture.get_pixel_mut(x, y).0[..3].iter_mut().for_each(&mut change);
        }
    }
}

#[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "it gets smaller")]
fn darken(picture: &mut RgbaImage, at: (u32, u32), size: (u32, u32), by: f32) {
    each(picture, at, size, |part| *part = (f32::from(*part) * (1.0 - by)) as u8);
}

/// Darkens what is under a line, and less and less around it.
#[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, clippy::cast_precision_loss, reason = "it is small")]
fn shade(picture: &mut RgbaImage, (left, top): (f32, f32), (across, down): (f32, f32), by: f32) {
    let soft = down * 0.6;

    for y in (top - soft).max(0.0) as u32..=(top + down + soft) as u32 {
        for x in (left - soft).max(0.0) as u32..=(left + across + soft) as u32 {
            let (right, below) = (x as f32 + 0.5, y as f32 + 0.5);
            let aside = (left - right).max(right - left - across).max(0.0);
            let above = (top - below).max(below - top - down).max(0.0);
            let near = (1.0 - aside.hypot(above) / soft).clamp(0.0, 1.0);
            darken(picture, (x, y), (1, 1), by * near * near * (3.0 - 2.0 * near));
        }
    }
}

fn lighten(picture: &mut RgbaImage, at: (u32, u32), size: (u32, u32)) {
    each(picture, at, size, |part| *part = 245);
}

/// A light dot with a soft dark edge.
#[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, clippy::cast_precision_loss, reason = "it is small")]
fn dot(picture: &mut RgbaImage, (x, y): (f32, f32), round: f32) {
    let soft = round * 2.2;

    for down in (y - soft).max(0.0) as u32..=(y + soft) as u32 {
        for across in (x - soft).max(0.0) as u32..=(x + soft) as u32 {
            let far = (across as f32 + 0.5 - x).hypot(down as f32 + 0.5 - y);
            let light = (round + 0.5 - far).clamp(0.0, 1.0);
            let dark = (1.0 - far / soft).clamp(0.0, 1.0) * 0.6;
            each(picture, (across, down), (1, 1), |part| {
                *part = (f32::from(*part) * (1.0 - dark) * (1.0 - light) + 245.0 * light) as u8;
            });
        }
    }
}

/// Sends frames to `ffmpeg`, which has to be installed.
struct Projector(Child);

impl Projector {
    fn open(out: &Path, size: Size) -> Result<Self, String> {
        let ffmpeg = Command::new("ffmpeg")
            .args(["-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba"])
            .args(["-s", &format!("{}x{}", size.width, size.height), "-r", &FPS.to_string(), "-i", "-"])
            .args(["-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p"])
            .args(["-movflags", "+faststart"])
            .arg(out)
            .stdin(Stdio::piped())
            .spawn();
        ffmpeg.map(Self).map_err(|error| format!("ffmpeg: {error}"))
    }

    fn show(&mut self, picture: &RgbaImage) -> Result<(), String> {
        let pipe = self.0.stdin.as_mut().ok_or("ffmpeg takes no frames")?;
        pipe.write_all(picture).map_err(|error| format!("ffmpeg: {error}"))
    }

    fn close(mut self) -> Result<(), String> {
        drop(self.0.stdin.take());
        let status = self.0.wait().map_err(|error| error.to_string())?;
        if status.success() { Ok(()) } else { Err("ffmpeg could not write the film".to_owned()) }
    }
}
