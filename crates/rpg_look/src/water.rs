//! Draws the scene with the engine's water, as `look.json` asks for it.
//!
//! A picture of the bench needs the water to have run for a while, with things
//! that touch it, so this uses the renderer itself and not the game's wrapper.
//! A test in `time.rs` holds the two to the same picture.

use image::{ImageFormat, Rgba32FImage};
use leptoskit_game::glam::{Vec2, Vec3};
use leptoskit_game::leptoskit_3d::water::{Disturbance, Hull, Optics, Water};
use leptoskit_game::leptoskit_3d::wgpu;
use leptoskit_game::leptoskit_3d::{FrameStats, Gpu, RenderTarget, Renderer, World};

use crate::Size;
use crate::files::Files;
use crate::look::{Camera, Look, Surface, Tint};
use crate::stage::{self, Placed};

/// The engine's own step for ripples, in seconds.
pub(crate) const STEP: f32 = 1.0 / 60.0;

/// The most steps the engine takes in a frame.
const CATCH_UP: u32 = 4;

/// How far down the water goes where the ground stops, in metres.
const DEEP: f32 = 10.0;

/// Longer than any tide mark takes to dry, in seconds.
const DRY: f32 = 1e6;

/// The scene's sky picture, if it has water to reflect it.
pub(crate) fn sky(look: &Look, files: &mut Files) -> Result<Option<Rgba32FImage>, String> {
    if look.surface().is_none() {
        return Ok(None);
    }

    let path = look.folder.join(&look.file.sky.file);
    let failed = |error: &dyn std::fmt::Display| format!("{}: {error}", path.display());
    let bytes = files.read(&path).map_err(|error| failed(&error))?;
    let image = image::load_from_memory_with_format(&bytes, ImageFormat::OpenExr).map_err(|error| failed(&error))?;
    Ok(Some(image.into_rgba32f()))
}

/// Reusable GPU renderer and settled creek for drawing one or more cameras of
/// the same water scene without rebuilding the device, re-uploading assets, or
/// re-simulating ripples between cameras.
pub(crate) struct Stills {
    renderer: Renderer,
    creek: Creek,
}

impl Stills {
    /// Uploads the scene and sky once, then advances the water simulation to
    /// the moment asked for in `look.json`.
    pub(crate) fn new(
        look: &Look,
        models: &[Placed],
        sky: &Rgba32FImage,
        camera: &Camera,
        size: Size,
    ) -> Result<Self, String> {
        let gpu = Gpu::headless().map_err(|error| error.to_string())?;
        let mut renderer = stage::renderer(&gpu, look, models, camera)?;
        let mut creek = Creek::new(&gpu, &mut renderer, look, sky)?;
        {
            let texture = renderer.offscreen(size.width, size.height).map_err(|error| error.to_string())?;
            let view = texture.create_view(&wgpu::TextureViewDescriptor::default());
            let target = RenderTarget::new(&view, texture.format(), size.width, size.height);

            while creek.advance()? {
                creek.render(&mut renderer, &target)?;
                // No display holds the frames back, and they would pile up.
                gpu.device().poll(wgpu::PollType::wait_indefinitely()).map_err(|error| error.to_string())?;
            }
        }
        Ok(Self { renderer, creek })
    }

    /// Draws `camera` at `size` against the settled water state.
    pub(crate) fn draw(&mut self, camera: &Camera, size: Size) -> Result<Vec<u8>, String> {
        stage::set_camera(&mut self.renderer, camera);
        // The last frame is drawn as often as smooth edges take.
        self.renderer
            .render_to_rgba_with_water(size.width, size.height, &mut self.creek.water)
            .map_err(|error| error.to_string())
    }
}

/// Draws `camera` once, after the water has run for as long as `look.json` says.
#[cfg(test)]
fn still(look: &Look, models: &[Placed], sky: &Rgba32FImage, camera: &Camera, size: Size) -> Result<Vec<u8>, String> {
    Stills::new(look, models, sky, camera, size)?.draw(camera, size)
}

/// The engine's water, with what is still to touch it.
pub(crate) struct Creek {
    water: Water,
    /// The step each falls in, in order.
    contacts: Vec<(u32, Disturbance)>,
    /// Steps taken, and to take.
    step: u32,
    last: u32,
}

impl Creek {
    /// `renderer` holds the scene already.
    pub(crate) fn new(gpu: &Gpu, renderer: &mut Renderer, look: &Look, sky: &Rgba32FImage) -> Result<Self, String> {
        let (level, surface) = look.surface().ok_or("look.json: water: there is no `draw`")?;
        // Puts the models in their places, so that a ray can find the bed.
        renderer.advance(0.0);
        let bed = Bed { world: renderer.world(), name: &surface.bed };

        if !bed.is_there(surface) {
            return Err(format!("look.json: water.draw.bed: no part `{}…` in the water's square", surface.bed));
        }

        let water = Water::new(&upload(gpu, sky, stage::exposed(look)));
        let water = as_asked(water, (level, surface), |at| bed.hit(at))?;

        let mut contacts: Vec<_> = surface
            .contacts
            .iter()
            .map(|contact| {
                let touch = Disturbance {
                    position: contact.at.into(),
                    radius: contact.radius,
                    speed: contact.speed,
                    velocity: contact.velocity.into(),
                };
                (steps(contact.seconds.min(surface.seconds - STEP)), touch)
            })
            .collect();
        contacts.sort_by_key(|(step, _)| *step);
        Ok(Self { water, contacts, step: 0, last: steps(surface.seconds) })
    }

    /// Moves on to the next frame to draw, and says whether there is another.
    /// Nothing marks the water until its first contact, so it hurries there.
    fn advance(&mut self) -> Result<bool, String> {
        let first = self.contacts.first().map_or(self.last, |(step, _)| *step);
        let stride = if self.step < first { (first - self.step).min(CATCH_UP) } else { 1 };

        // Each stands with the step it falls in, and the engine takes them at the start of a frame.
        let due = self.contacts.iter().filter(|(step, _)| *step == self.step).map(|(_, touch)| *touch);
        let due: Vec<_> = due.collect();

        if self.water.disturb(&due) < due.len() {
            return Err(format!(
                "look.json: water.draw.contacts: at {:.2} s one is outside the water's square, or there are over 64",
                self.step as f32 * STEP
            ));
        }

        let stride = stride.min(self.last.saturating_sub(self.step));
        self.step += stride;
        self.water.advance(stride as f32 * STEP);
        Ok(self.step < self.last)
    }

    /// Lets it run, for as long as the frames are timed.
    pub(crate) fn run(&mut self) {
        self.water.advance(STEP);
    }

    pub(crate) fn render(&mut self, renderer: &mut Renderer, target: &RenderTarget<'_>) -> Result<FrameStats, String> {
        renderer.render_with_water(target, &mut self.water).map_err(|error| error.to_string())
    }
}

/// `water` with what `look.json` says of it: its level, how it moves, what it does to light, and what stands in it.
/// `bed` is how high the ground under it is, where there is any.
pub(crate) fn as_asked(
    water: Water,
    (level, surface): (f32, &Surface),
    bed: impl Fn(Vec2) -> Option<f32>,
) -> Result<Water, String> {
    let mut water = water
        .motion(surface.current.into(), surface.wind.into(), surface.swell)
        .optics(optics(&surface.optics))
        .interactions(surface.centre.into(), surface.span, |at| bed(at).unwrap_or(level - DEEP));
    let posts: Vec<_> = surface.posts.iter().map(|post| (Vec2::from(post.at), post.radius)).collect();
    water.set_posts(&posts).map_err(|error| format!("look.json: water.draw.posts: {error}"))?;
    let hulls = surface.hulls.iter().map(|outline| {
        let outline: Vec<_> = outline.iter().copied().map(Vec2::from).collect();
        Hull::new(&outline)
    });
    hulls
        .collect::<Result<Vec<_>, _>>()
        .and_then(|hulls| water.set_hulls(&hulls))
        .map_err(|error| format!("look.json: water.draw.hulls: {error}"))?;
    water.set_level(level);
    // The engine's tide mark starts at a height of 0, and would wet a bank below that.
    water.advance(DRY);
    Ok(water)
}

#[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "`look.json` is held to a minute")]
fn steps(seconds: f32) -> u32 {
    (seconds / STEP).round() as u32
}

/// The engine's creek, with what `look.json` changes.
fn optics(tint: &Tint) -> Optics {
    let creek = Optics::TIDAL_CREEK;
    let or = |given: Option<[f32; 3]>, creek: Vec3| given.map_or(creek, Vec3::from);
    Optics {
        absorption: or(tint.absorption, creek.absorption),
        scatter: or(tint.scatter, creek.scatter),
        sediment: or(tint.sediment, creek.sediment),
        foam: or(tint.foam, creek.foam),
        scum: or(tint.scum, creek.scum),
        bed_tint: or(tint.bed_tint, creek.bed_tint),
        sky_tint: or(tint.sky_tint, creek.sky_tint),
        grazing_tint: or(tint.grazing_tint, creek.grazing_tint),
    }
}

/// The ground under the water: the parts of the scene whose names start alike.
struct Bed<'a> {
    world: &'a World,
    name: &'a str,
}

impl Bed<'_> {
    /// Looks from below, because the engine stops at 64 parts, and leaves hang over the water.
    fn hit(&self, at: Vec2) -> Option<f32> {
        const FAR: f32 = 1_000.0;
        let hits = self.world.raycast([at.x, -FAR, at.y], [0.0, 1.0, 0.0], 2.0 * FAR);
        hits.iter().filter(|hit| hit.part.starts_with(self.name)).map(|hit| hit.point[1]).reduce(f32::max)
    }

    /// Tried at a few places, so that a wrong name is not taken for the open sea.
    fn is_there(&self, surface: &Surface) -> bool {
        const ACROSS: u8 = 16;
        let place = |index: u8| (f32::from(index) + 0.5) / f32::from(ACROSS) - 0.5;
        let centre = Vec2::from(surface.centre);
        (0..ACROSS)
            .flat_map(|x| (0..ACROSS).map(move |z| (x, z)))
            .any(|(x, z)| self.hit(centre + Vec2::new(place(x), place(z)) * surface.span).is_some())
    }
}

/// The sky as the engine reads it, `exposed` times as bright, with a softer
/// copy at each level.
fn upload(gpu: &Gpu, sky: &Rgba32FImage, exposed: f32) -> wgpu::TextureView {
    let mut picture = turned(sky);
    let levels = picture.width().max(picture.height()).ilog2() + 1;
    let size = |picture: &Rgba32FImage| wgpu::Extent3d {
        width: picture.width(),
        height: picture.height(),
        depth_or_array_layers: 1,
    };
    let texture = gpu.device().create_texture(&wgpu::TextureDescriptor {
        label: Some("sky"),
        size: size(&picture),
        mip_level_count: levels,
        sample_count: 1,
        dimension: wgpu::TextureDimension::D2,
        format: wgpu::TextureFormat::Rgba16Float,
        usage: wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::COPY_DST,
        view_formats: &[],
    });

    for level in 0..levels {
        let texels: Vec<u8> = picture
            .as_raw()
            .iter()
            .flat_map(|value| half::f16::from_f32((value * exposed).clamp(0.0, half::f16::MAX.to_f32())).to_le_bytes())
            .collect();
        gpu.queue().write_texture(
            wgpu::TexelCopyTextureInfo { mip_level: level, ..texture.as_image_copy() },
            &texels,
            wgpu::TexelCopyBufferLayout { offset: 0, bytes_per_row: Some(picture.width() * 8), rows_per_image: None },
            size(&picture),
        );
        picture = halved(&picture);
    }

    texture.create_view(&wgpu::TextureViewDescriptor::default())
}

/// Blender's picture has north in the middle, and the engine's has west. So
/// each column moves a quarter of the way left.
fn turned(sky: &Rgba32FImage) -> Rgba32FImage {
    let width = sky.width();
    Rgba32FImage::from_fn(width, sky.height(), |x, y| *sky.get_pixel((x + width / 4) % width, y))
}

/// Each two by two pixels as one.
fn halved(picture: &Rgba32FImage) -> Rgba32FImage {
    let (width, height) = picture.dimensions();
    Rgba32FImage::from_fn((width / 2).max(1), (height / 2).max(1), |x, y| {
        let at =
            |right: u32, down: u32| picture.get_pixel((2 * x + right).min(width - 1), (2 * y + down).min(height - 1));
        let four = [at(0, 0), at(1, 0), at(0, 1), at(1, 1)];
        image::Rgba(std::array::from_fn(|channel| four.iter().map(|pixel| pixel.0[channel]).sum::<f32>() / 4.0))
    })
}

#[cfg(test)]
mod tests {
    use std::path::Path;
    use std::sync::Arc;

    use image::Rgba;
    use leptoskit_game::Transform3d;
    use leptoskit_game::leptoskit_3d::{Asset, ProceduralMaterial};

    use super::*;

    /// A square of water over a floor, seen from the south, with `more` in its section.
    fn look(more: &str) -> Look {
        let water = format!(
            r#""look": "", "water": {{ "height": -0.5, "outline_xz": [], "draw": {{
                "bed": "plane", "centre": [0, 0], "span": 4, "current": [0.1, 0], "wind": [1, 0], "swell": 0.004,
                "seconds": 0.5{more} }} }}"#
        );
        Look::parse(Path::new(""), &stage::tests::LIGHT.replace(r#""look": """#, &water)).expect("it is whole")
    }

    fn floor() -> Placed {
        let mut place = Transform3d::IDENTITY;
        place.translation.y = -0.9;
        Placed { asset: Arc::new(Asset::plane(6.0, 6.0, 1, ProceduralMaterial::new())), place, pose: None }
    }

    fn camera() -> Camera {
        Camera {
            eye: [0.0, 0.6, 2.5],
            target: [0.0, -0.5, 0.0],
            fov_degrees: 50.0,
            target_image: None,
            cycles_image: None,
        }
    }

    /// Skipped where there is no GPU.
    #[test]
    fn a_contact_marks_the_water_the_same_way_each_time() {
        if let Err(error) = Gpu::headless() {
            return println!("skipped: {error}");
        }

        let sky = Rgba32FImage::from_pixel(8, 4, Rgba([0.6, 0.7, 0.9, 1.0]));
        let draw = |look: &Look| still(look, &[floor()], &sky, &camera(), Size { width: 160, height: 90 });
        let stone = look(r#", "contacts": [{ "seconds": 0.3, "at": [0, 0.5], "radius": 0.1, "speed": -2 }]"#);
        let drawn = draw(&stone).expect("it draws");
        assert!(drawn == draw(&stone).expect("it draws"), "two pictures of one scene differ");
        assert!(drawn != draw(&look("")).expect("it draws"), "the stone left no mark");

        let far = look(r#", "contacts": [{ "seconds": 0.3, "at": [9, 0], "radius": 0.1, "speed": -2 }]"#);
        assert!(draw(&far).expect_err("it is outside").contains("water.draw.contacts: at 0.30 s"));
        let mut lost = look("");
        lost.file.water.as_mut().and_then(|water| water.draw.as_mut()).expect("it is there").bed = "mud".to_owned();
        assert!(draw(&lost).expect_err("there is none").contains("no part `mud…`"));
    }

    /// Reusing one renderer and simulated creek across multiple cameras must match
    /// independent fresh stills byte for byte (both when the eye moves and when only
    /// the gaze direction turns). Skipped where there is no GPU.
    #[test]
    fn reusing_a_creek_across_cameras_matches_fresh_stills() {
        if let Err(error) = Gpu::headless() {
            return println!("skipped: {error}");
        }

        let sky = Rgba32FImage::from_pixel(8, 4, Rgba([0.6, 0.7, 0.9, 1.0]));
        let stone = look(r#", "contacts": [{ "seconds": 0.3, "at": [0, 0.5], "radius": 0.1, "speed": -2 }]"#);
        let models = [floor()];
        let size = Size { width: 160, height: 90 };
        let cameras = [
            camera(),
            // Different eye position.
            Camera {
                eye: [-1.8, 0.9, 2.2],
                target: [0.2, -0.5, 0.1],
                fov_degrees: 45.0,
                target_image: None,
                cycles_image: None,
            },
            // Same eye as the second camera, turned to a different target.
            Camera {
                eye: [-1.8, 0.9, 2.2],
                target: [0.6, -0.5, -0.4],
                fov_degrees: 45.0,
                target_image: None,
                cycles_image: None,
            },
        ];

        let mut shared = Stills::new(&stone, &models, &sky, &cameras[0], size).expect("shared stills");
        for (index, cam) in cameras.iter().enumerate() {
            let reused = shared.draw(cam, size).expect("reused draws");
            let fresh = still(&stone, &models, &sky, cam, size).expect("fresh draws");
            assert!(reused == fresh, "camera {index} differed when reusing renderer and creek");
        }
    }

    #[test]
    fn the_sky_faces_the_way_the_engine_looks_for_it() {
        // Blender's, seen from inside: north in the middle, and east to its right.
        let [south, west, north, east] = [1.0, 2.0, 3.0, 4.0];
        let sky = Rgba32FImage::from_fn(8, 4, |x, _| {
            Rgba([[south, west, west, north, north, east, east, south][x as usize], 0.0, 0.0, 1.0])
        });
        let sky = turned(&sky);
        // As `sky_radiance` does in the engine's `water/lighting.wgsl`.
        let seen = |x: f32, z: f32| {
            let across = z.atan2(x + 1e-3) / std::f32::consts::TAU + 0.5;
            let column = (0..8_u8).min_by(|a, b| {
                let far = |column: u8| ((f32::from(column) + 0.5) / 8.0 - across).abs();
                far(*a).total_cmp(&far(*b))
            });
            sky.get_pixel(column.expect("there are eight").into(), 0).0[0]
        };
        assert_eq!([seen(0.0, -1.0), seen(1.0, 0.0), seen(0.0, 1.0), seen(-1.0, 0.1)], [north, east, south, west]);
    }

    #[test]
    fn a_softer_sky_is_as_bright() {
        let sky = Rgba32FImage::from_fn(8, 4, |x, y| Rgba([(x + 8 * y) as f32; 4]));
        let last = halved(&halved(&halved(&sky)));
        assert_eq!((last.dimensions(), last.get_pixel(0, 0).0), ((1, 1), [15.5; 4]));
    }
}
