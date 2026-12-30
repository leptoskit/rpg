//! What frames take, as the engine counts it in the window.

use std::time::{Duration, Instant};

use leptoskit_game::RenderStats;

/// Frames left out once the cover is off.
const WARM: u64 = 60;

/// What the game itself does in a tick.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Part {
    Rules,
    People,
    Camera,
    /// Not the game's any more.
    Rest,
}

const PARTS: [(Part, &str); 3] =
    [(Part::Rules, "The rules"), (Part::People, "Everybody's place"), (Part::Camera, "The camera")];

#[derive(Debug, Default)]
pub(crate) struct Timing {
    /// What each of [`PARTS`] has taken since the last frame, and in every frame before.
    ours: [Duration; PARTS.len()],
    parts: [Vec<Duration>; PARTS.len()],
    now: Option<(Part, Instant)>,
    /// How long the picture was covered at the start, and whether it was in the last frame.
    covered: Duration,
    was_covered: bool,
    /// How many frames there have been since.
    seen: u64,
    /// What the first frame took, with everything that is loaded in it.
    first: Duration,
    /// The longest of the first ones without a cover, and which it was.
    longest: (Duration, u64),
    gpu: Vec<Duration>,
    cpu: Vec<Duration>,
    apart: Vec<Duration>,
    /// The last frame whose time on the GPU is in `gpu`.
    counted: u64,
    picture: (u32, u32),
    triangles: u64,
}

impl Timing {
    pub(crate) fn add(&mut self, stats: &RenderStats, is_covered: bool) {
        self.picture = stats.picture;
        self.triangles = stats.triangles;

        let ours = std::mem::take(&mut self.ours);

        if stats.frames == 2 {
            self.first = stats.interval;
        }

        // The cover stays on the screen until the first frame without it is there.
        if std::mem::replace(&mut self.was_covered, is_covered) || is_covered {
            self.covered += stats.interval;
            return;
        }

        self.seen += 1;

        if self.seen <= WARM {
            self.longest = self.longest.max((stats.interval, self.seen));
            return;
        }

        for (times, took) in self.parts.iter_mut().zip(ours) {
            times.push(took);
        }

        self.cpu.push(stats.cpu);
        self.apart.push(stats.interval);

        // It comes a few frames late, and stays until there is another.
        if let Some(gpu) = stats.gpu.filter(|gpu| gpu.frame > self.counted) {
            self.counted = gpu.frame;
            self.gpu.push(gpu.duration);
        }
    }

    /// Says what the game does from now on.
    pub(crate) fn begin(&mut self, part: Part) {
        let now = Instant::now();

        if let Some((before, since)) = self.now.replace((part, now))
            && let Some(at) = PARTS.iter().position(|(one, _)| *one == before)
        {
            self.ours[at] += now - since;
        }
    }

    /// The last second or so.
    pub(crate) fn lines(&self) -> Vec<String> {
        let last = |times: &[Duration]| middle(&times[times.len().saturating_sub(60)..]);
        let ms = |time: Option<f64>| time.map_or_else(|| "?".to_owned(), |time| format!("{time:.1}"));
        vec![
            format!(
                "GPU {} ms  CPU {} ms  {} ms a frame",
                ms(last(&self.gpu)),
                ms(last(&self.cpu)),
                ms(last(&self.apart))
            ),
            format!("{}x{}  {}k triangles", self.picture.0, self.picture.1, self.triangles / 1000),
        ]
    }

    /// Everything since it opened.
    pub(crate) fn report(&self) -> Vec<String> {
        let (width, height) = self.picture;
        let (longest, which) = self.longest;
        let mut lines = vec![
            format!("{} frames at {width}×{height}", self.apart.len()),
            format!("The first took {:.1} ms", self.first.as_secs_f64() * 1e3),
            format!("It was covered for {:.1} s", self.covered.as_secs_f64()),
            format!("The longest of the next {WARM} was {:.1} ms, before frame {which}", longest.as_secs_f64() * 1e3),
        ];
        let all = [("GPU", &self.gpu), ("CPU", &self.cpu), ("From one frame to the next", &self.apart)];
        let ours = PARTS.iter().zip(&self.parts).map(|((_, what), times)| (*what, times));

        for (what, times) in all.into_iter().chain(ours) {
            if let (Some(middle), Some(slow)) = (middle(times), at(times, 0.95)) {
                lines.push(format!("{what}: {middle:.2} ms in the middle, {slow:.2} ms for the slowest twentieth"));
            }
        }

        lines
    }
}

fn middle(times: &[Duration]) -> Option<f64> {
    at(times, 0.5)
}

/// The time that `share` of them are under, in milliseconds.
#[expect(
    clippy::cast_possible_truncation,
    clippy::cast_sign_loss,
    clippy::cast_precision_loss,
    reason = "a place in a list"
)]
fn at(times: &[Duration], share: f64) -> Option<f64> {
    let mut times = times.to_vec();
    times.sort_unstable();
    let last = times.len().checked_sub(1)?;
    times.get((last as f64 * share).round() as usize).map(|time| time.as_secs_f64() * 1000.0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_middle_is_the_middle() {
        let times: Vec<_> = [9, 1, 3].map(Duration::from_millis).into();
        assert_eq!(middle(&times), Some(3.0));
        assert_eq!(at(&times, 0.95), Some(9.0));
        assert_eq!(middle(&[]), None);
    }
}
