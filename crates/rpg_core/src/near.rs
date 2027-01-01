//! What is close to a point, out of everything that there is.
//!
//! Whoever looks for a way asks that thousands of times, all over the place. So it
//! is worked out once for every square metre that they come to.

use std::cell::OnceCell;

use crate::Vec3;
use crate::bodies::Body;
use crate::geometry::Shape;

/// From one side of a cell to the other, in metres.
const A_CELL: f64 = 1.0;

/// From its middle to its corners, in metres, and a little for rounding.
const TO_ITS_CORNERS: f64 = 0.708;

/// Something that can be close.
pub(crate) trait Apart {
    /// How far it is from there to its edge, in metres. Nothing, when that is inside.
    fn apart(&self, at: Vec3) -> f64;
}

impl Apart for Body {
    fn apart(&self, at: Vec3) -> f64 {
        (self.at.distance(at) - self.radius).max(0.0)
    }
}

impl Apart for Shape {
    fn apart(&self, at: Vec3) -> f64 {
        if self.contains(at) { 0.0 } else { self.nearest_to(at).distance(at) }
    }
}

impl<T: Apart> Apart for &T {
    fn apart(&self, at: Vec3) -> f64 {
        (*self).apart(at)
    }
}

/// Everything, and what is close to each place.
pub(crate) struct Near<T> {
    all: Vec<T>,
    /// How close counts.
    reach: f64,
    /// The corner of the first cell.
    from: Vec3,
    /// How many cells there are in a row.
    row: usize,
    cells: Vec<OnceCell<Vec<T>>>,
}

impl<T: Apart + Copy> Near<T> {
    /// For points that are no further from the middle than `far`, east or north.
    pub(crate) fn new(all: Vec<T>, reach: f64, middle: Vec3, far: f64) -> Self {
        let from = Vec3::new(middle.x - far, middle.y - far, 0.0);
        let row = (1..usize::from(u8::MAX)).zip(1..u8::MAX).find(|(_, cells)| f64::from(*cells) * A_CELL >= 2.0 * far);
        let row = row.map_or(0, |(row, _)| row);

        Self { all, reach, from, row, cells: (0..row * row).map(|_| OnceCell::new()).collect() }
    }

    /// At least everything that is as close to there as counts.
    pub(crate) fn to(&self, at: Vec3) -> &[T] {
        let (east, north) = ((at.x - self.from.x) / A_CELL, (at.y - self.from.y) / A_CELL);

        if east < 0.0 || north < 0.0 {
            return &self.all;
        }

        #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "it is not below nothing")]
        let (east, north) = (east as usize, north as usize);

        if east >= self.row || north >= self.row {
            return &self.all;
        }

        self.cells[east * self.row + north].get_or_init(|| {
            #[expect(clippy::cast_precision_loss, reason = "there are no more than 255 in a row")]
            let middle = |nth: usize, from: f64| from + (nth as f64 + 0.5) * A_CELL;
            let middle = Vec3::new(middle(east, self.from.x), middle(north, self.from.y), 0.0);
            let is_close = |it: &&T| it.apart(middle) <= self.reach + TO_ITS_CORNERS;

            self.all.iter().filter(is_close).copied().collect()
        })
    }
}
