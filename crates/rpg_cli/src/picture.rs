//! Puts two pictures of one moment side by side, and says which is which.

use std::fs::File;
use std::io::{BufReader, BufWriter};
use std::path::Path;

use png::{BitDepth, ColorType, Decoder, Encoder, Transformations};

const INK: [u8; 3] = [255, 246, 220];
const PLATE: [u8; 3] = [18, 23, 18];

/// The letters that the two labels need, five dots across and seven down. A
/// face for ten letters would be more than all the rest of this.
const LETTERS: [(char, [u8; 7]); 12] = [
    ('_', [0, 0, 0, 0, 0, 0, 0b11111]),
    ('a', [0, 0, 0b01110, 0b00001, 0b01111, 0b10001, 0b01111]),
    ('b', [0b10000, 0b10000, 0b10110, 0b11001, 0b10001, 0b10001, 0b11110]),
    ('e', [0, 0, 0b01110, 0b10001, 0b11111, 0b10000, 0b01110]),
    ('f', [0b00110, 0b01001, 0b01000, 0b11100, 0b01000, 0b01000, 0b01000]),
    ('g', [0, 0, 0b01111, 0b10001, 0b01111, 0b00001, 0b01110]),
    ('i', [0b00100, 0, 0b01100, 0b00100, 0b00100, 0b00100, 0b01110]),
    ('n', [0, 0, 0b10110, 0b11001, 0b10001, 0b10001, 0b10001]),
    ('o', [0, 0, 0b01110, 0b10001, 0b10001, 0b10001, 0b01110]),
    ('r', [0, 0, 0b10110, 0b11001, 0b10000, 0b10000, 0b10000]),
    ('t', [0b01000, 0b01000, 0b11100, 0b01000, 0b01000, 0b01001, 0b00110]),
    (' ', [0; 7]),
];

struct Picture {
    width: usize,
    height: usize,
    /// Three bytes for each dot, from the top left.
    dots: Vec<u8>,
}

/// Writes one picture with both in it, the old one on the left. Both are
/// labelled as the engine's.
pub(crate) fn side_by_side(before: &Path, after: &Path, out: &Path) -> Result<(), String> {
    let (old, new) = (Picture::read(before)?, Picture::read(after)?);

    if (old.width, old.height) != (new.width, new.height) {
        return Err(format!(
            "one picture is {} × {} and the other {} × {}, so they aren't of the same moment",
            old.width, old.height, new.width, new.height
        ));
    }

    let size = (old.height / 270).max(1);
    let (band, gap) = (size * 13, size * 4);
    let mut both = Picture::plain(old.width * 2 + gap, old.height + band);

    for (picture, left, label) in [(&old, 0, "engine_ before"), (&new, old.width + gap, "engine_ after")] {
        both.put(picture, left, band);
        both.write(label, left + size * 3, size * 3, size);
    }

    both.save(out)
}

impl Picture {
    fn plain(width: usize, height: usize) -> Self {
        Self { width, height, dots: PLATE.repeat(width * height) }
    }

    fn read(path: &Path) -> Result<Self, String> {
        let wrong = |error: &dyn std::fmt::Display| format!("{}: {error}", path.display());
        let file = File::open(path).map_err(|error| wrong(&error))?;
        let mut decoder = Decoder::new(BufReader::new(file));
        decoder.set_transformations(Transformations::normalize_to_color8());
        let mut reader = decoder.read_info().map_err(|error| wrong(&error))?;
        let mut bytes = vec![0; reader.output_buffer_size().ok_or_else(|| wrong(&"it is too large"))?];
        let info = reader.next_frame(&mut bytes).map_err(|error| wrong(&error))?;
        let each = match info.color_type {
            ColorType::Rgb => 3,
            ColorType::Rgba => 4,
            other => return Err(wrong(&format!("it has colours as {other:?}, and the engine's have not"))),
        };
        let dots = bytes[..info.buffer_size()].chunks_exact(each).flat_map(|dot| &dot[..3]).copied().collect();

        Ok(Self { width: info.width as usize, height: info.height as usize, dots })
    }

    fn put(&mut self, other: &Self, left: usize, top: usize) {
        for (nth, row) in other.dots.chunks_exact(other.width * 3).enumerate() {
            let at = ((top + nth) * self.width + left) * 3;
            self.dots[at..at + row.len()].copy_from_slice(row);
        }
    }

    fn write(&mut self, text: &str, left: usize, top: usize, size: usize) {
        for (nth, letter) in text.chars().enumerate() {
            let rows = LETTERS.iter().find(|(known, _)| *known == letter).map_or([0; 7], |(_, rows)| *rows);

            for (down, across) in (0..7 * size).flat_map(|down| (0..5 * size).map(move |across| (down, across))) {
                let x = left + nth * 6 * size + across;
                let is_ink = rows[down / size] >> (4 - across / size) & 1 == 1;

                // A label that is wider than its picture is cut short.
                if is_ink && x < self.width {
                    let at = ((top + down) * self.width + x) * 3;
                    self.dots[at..at + 3].copy_from_slice(&INK);
                }
            }
        }
    }

    fn save(&self, path: &Path) -> Result<(), String> {
        let wrong = |error: &dyn std::fmt::Display| format!("{}: {error}", path.display());
        let size = |side: usize| u32::try_from(side).map_err(|error| wrong(&error));
        let file = File::create(path).map_err(|error| wrong(&error))?;
        let mut encoder = Encoder::new(BufWriter::new(file), size(self.width)?, size(self.height)?);
        encoder.set_color(ColorType::Rgb);
        encoder.set_depth(BitDepth::Eight);
        let mut writer = encoder.write_header().map_err(|error| wrong(&error))?;
        writer.write_image_data(&self.dots).map_err(|error| wrong(&error))?;

        writer.finish().map_err(|error| wrong(&error))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn two_pictures_become_one_with_both_labels() {
        let folder = std::env::temp_dir().join(format!("rpg-side-by-side-{}", std::process::id()));
        std::fs::create_dir_all(&folder).expect("a folder");
        let paint = |name: &str, colour: [u8; 3], width: usize| {
            let path = folder.join(name);
            Picture { width, height: 90, dots: colour.repeat(width * 90) }.save(&path).expect("a picture");

            path
        };
        let (old, new, out) =
            (paint("a.png", [200, 0, 0], 160), paint("b.png", [0, 0, 200], 160), folder.join("c.png"));

        side_by_side(&old, &new, &out).expect("they fit");
        let both = Picture::read(&out).expect("a picture");
        let dot = |x: usize, y: usize| &both.dots[(y * both.width + x) * 3..][..3];
        assert_eq!((both.width, both.height), (324, 103));
        assert_eq!((dot(0, 13), dot(159, 102)), (&[200, 0, 0][..], &[200, 0, 0][..]));
        assert_eq!((dot(164, 13), dot(323, 102)), (&[0, 0, 200][..], &[0, 0, 200][..]));
        assert!((0..160).any(|x| dot(x, 6) == INK) && (164..324).any(|x| dot(x, 6) == INK), "both have a label");

        let small = paint("d.png", [0, 0, 200], 80);
        assert!(side_by_side(&old, &small, &out).expect_err("they differ").contains("the same moment"));
        std::fs::remove_dir_all(&folder).expect("our own folder");
    }
}
