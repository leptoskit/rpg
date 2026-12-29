//! What frames take, as the engine counts it in the window.

use std::time::Duration;

use leptoskit_game::RenderStats;

/// Frames left out at the start, while the engine makes its pipelines.
const WARM: u64 = 60;

#[derive(Debug, Default)]
pub(crate) struct Timing {
    gpu: Vec<Duration>,
    cpu: Vec<Duration>,
    apart: Vec<Duration>,
    /// The last frame whose time on the GPU is in `gpu`.
    counted: u64,
    picture: (u32, u32),
    triangles: u64,
}

impl Timing {
    pub(crate) fn add(&mut self, stats: &RenderStats) {
        self.picture = stats.picture;
        self.triangles = stats.triangles;

        if stats.frames < WARM {
            return;
        }

        self.cpu.push(stats.cpu);
        self.apart.push(stats.interval);

        // It comes a few frames late, and stays until there is another.
        if let Some(gpu) = stats.gpu.filter(|gpu| gpu.frame > self.counted) {
            self.counted = gpu.frame;
            self.gpu.push(gpu.duration);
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
        let mut lines = vec![format!("{} frames at {width}×{height}", self.apart.len())];

        for (what, times) in [("GPU", &self.gpu), ("CPU", &self.cpu), ("From one frame to the next", &self.apart)] {
            if let (Some(middle), Some(slow)) = (middle(times), at(times, 0.95)) {
                lines.push(format!("{what}: {middle:.1} ms in the middle, {slow:.1} ms for the slowest twentieth"));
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
