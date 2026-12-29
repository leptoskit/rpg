//! Writes words on pictures. Every picture says what drew it.

use ab_glyph::{Font as _, FontRef, PxScale, ScaleFont as _, point};
use image::{Rgba, RgbaImage};

const INK: [u8; 3] = [255, 246, 220];
const PLATE: Rgba<u8> = Rgba([18, 23, 18, 255]);

/// A face and a size.
pub(crate) struct Pen {
    font: FontRef<'static>,
    size: f32,
}

impl Pen {
    pub(crate) fn new(size: f32) -> Result<Self, String> {
        let font = FontRef::try_from_slice(epaint_default_fonts::UBUNTU_LIGHT).map_err(|error| error.to_string())?;
        Ok(Self { font, size })
    }

    /// From one line to the next, in pixels.
    pub(crate) fn line(&self) -> u32 {
        pixels(self.size * 1.45)
    }

    fn width(&self, text: &str) -> f32 {
        let font = self.font.as_scaled(PxScale::from(self.size));
        text.chars().map(|letter| font.h_advance(font.glyph_id(letter))).sum()
    }

    /// Breaks `text` between words, to fit `width` pixels.
    pub(crate) fn wrap(&self, text: &str, width: u32) -> Vec<String> {
        let mut lines = vec![String::new()];

        for word in text.split(' ') {
            let last = lines.len() - 1;
            let longer = if lines[last].is_empty() { word.to_owned() } else { format!("{} {word}", lines[last]) };

            if lines[last].is_empty() || self.width(&longer) <= width as f32 {
                lines[last] = longer;
            } else {
                lines.push(word.to_owned());
            }
        }

        lines
    }

    /// Writes one line with its top left corner at (`x`, `y`).
    pub(crate) fn write(&self, image: &mut RgbaImage, x: u32, y: u32, text: &str) {
        let font = self.font.as_scaled(PxScale::from(self.size));
        let (mut across, base) = (x as f32, y as f32 + self.size);

        for letter in text.chars() {
            let id = font.glyph_id(letter);
            let glyph = id.with_scale_and_position(self.size, point(across, base));
            across += font.h_advance(id);

            if let Some(outline) = font.outline_glyph(glyph) {
                let corner = outline.px_bounds().min;
                outline.draw(|dx, dy, cover| {
                    let (x, y) = (corner.x + dx as f32, corner.y + dy as f32);

                    if x >= 0.0
                        && y >= 0.0
                        && let Some(pixel) = image.get_pixel_mut_checked(pixels(x), pixels(y))
                    {
                        for (under, ink) in pixel.0.iter_mut().zip(INK) {
                            *under = byte(f32::from(*under) + (f32::from(ink) - f32::from(*under)) * cover.min(1.0));
                        }
                    }
                });
            }
        }
    }

    /// Writes `text` on a dark plate in the picture's top left corner.
    pub(crate) fn stamp(&self, image: &mut RgbaImage, text: &str) {
        let pad = pixels(self.size * 0.6);
        let (width, height) = (pixels(self.width(text)) + pad * 2, self.line() + pad / 2);
        fill(image, 0, 0, width, height, PLATE);
        self.write(image, pad, pad / 4, text);
    }
}

/// Fills a rectangle, as far as it lies in the picture.
fn fill(image: &mut RgbaImage, x: u32, y: u32, width: u32, height: u32, color: Rgba<u8>) {
    for y in y..(y + height).min(image.height()) {
        for x in x..(x + width).min(image.width()) {
            image.put_pixel(x, y, color);
        }
    }
}

/// An empty sheet.
pub(crate) fn plate(width: u32, height: u32) -> RgbaImage {
    RgbaImage::from_pixel(width, height, PLATE)
}

#[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "positions in a picture are small")]
fn pixels(value: f32) -> u32 {
    value as u32
}

#[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "clamped to a byte")]
fn byte(value: f32) -> u8 {
    value.round().clamp(0.0, 255.0) as u8
}
