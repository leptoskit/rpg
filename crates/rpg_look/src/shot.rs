//! Draws one frame, or a sheet of them beside what they have to match.

use std::path::{Path, PathBuf};

use image::imageops::{self, FilterType};
use image::{ImageFormat, Rgba32FImage, RgbaImage};
use leptoskit_game::{Camera3d, CameraCut, Entity, GameRenderer3d, Transform3d, World};

use crate::Size;
use crate::files::Files;
use crate::label::{Pen, plate};
use crate::look::{Camera, Look, is_named};
use crate::stage::{self, Placed, Switches};
use crate::water;

/// How wide each picture is on a sheet. Cycles draws at this size.
const PANEL: u32 = 960;
const MARGIN: u32 = 16;

/// Draws `camera` once with the renderer the game uses.
fn draw(
    look: &Look,
    models: &[Placed],
    sky: Option<Rgba32FImage>,
    camera: &Camera,
    size: Size,
) -> Result<RgbaImage, String> {
    let pixels = if let Some(sky) = sky {
        let mut stills = water::Stills::new(look, models, &sky, camera, size)?;
        drop(sky);
        stills.draw(camera, size)?
    } else {
        let mut world = stage::world(look, models, camera, Switches::ALL)?;
        GameRenderer3d::new()
            .and_then(|mut renderer| renderer.render_frame(&mut world, None, size.width, size.height))
            .map_err(|error| error.to_string())?
    };
    RgbaImage::from_raw(size.width, size.height, pixels).ok_or_else(|| "the renderer returned half a picture".into())
}

/// `rpg-look shot`.
pub(crate) fn shot(look: &Look, name: &str, size: Size, out: &Path, plain: bool) -> Result<(), String> {
    must_be_named(out, "engine_")?;
    let camera = look.camera(name)?;
    let (models, mut files) = stage::load(look)?;
    let sky = water::sky(look, &mut files)?;
    let mut image = draw(look, &models, sky, camera, size)?;

    if !plain {
        stamp(&mut image, look, name)?;
    }

    save(&image, out)?;
    stage::report(look, &files)
}

/// `rpg-look sheet`: one for each camera, or for the one named.
pub(crate) fn sheet(
    look: &Look,
    only: Option<&str>,
    round: Option<&str>,
    size: Size,
    before: &[Before],
    out: &Path,
) -> Result<(), String> {
    if let Some(name) = only {
        look.camera(name)?;
    }

    for old in before {
        look.camera(&old.camera)?;
        must_be_named(&old.image, "engine_")?;
    }

    let (models, mut files) = stage::load(look)?;
    let sky = water::sky(look, &mut files)?;
    let round = round.map_or_else(String::new, |round| format!("{round}_"));
    let cameras: Vec<(&String, &Camera)> =
        look.file.cameras.iter().filter(|(name, _)| only.is_none_or(|only| only == *name)).collect();

    // Reuse one GPU renderer and uploaded scene across all cameras in the sheet,
    // including the settled water simulation when the scene has water.
    enum Shared {
        Dry(Box<(GameRenderer3d, World, Entity)>),
        Water(Box<water::Stills>),
    }

    let mut shared = match (sky, cameras.first()) {
        (Some(sky), Some((_, first))) => {
            let stills = water::Stills::new(look, &models, &sky, first, size)?;
            drop(sky);
            Some(Shared::Water(Box::new(stills)))
        }
        (None, Some(_)) => {
            let mut world = World::new();
            stage::fill(&mut world, look, &models, Switches::ALL)?;
            let eye = world.spawn((Transform3d::IDENTITY, Camera3d::default()));
            let renderer = GameRenderer3d::new().map_err(|error| error.to_string())?;
            Some(Shared::Dry(Box::new((renderer, world, eye))))
        }
        _ => None,
    };

    for (name, camera) in cameras {
        let new = out.join(format!("engine_{round}{name}.png"));
        let picture = match &mut shared {
            Some(Shared::Dry(dry)) => {
                let (renderer, world, eye) = &mut **dry;
                let (place, lens) = stage::eye(camera);
                if let Some(transform) = world.get_component_mut::<Transform3d>(*eye) {
                    *transform = place;
                }
                if let Some(cam) = world.get_component_mut::<Camera3d>(*eye) {
                    *cam = lens;
                }
                world.insert(CameraCut);
                let pixels =
                    renderer.render_frame(world, None, size.width, size.height).map_err(|error| error.to_string())?;
                RgbaImage::from_raw(size.width, size.height, pixels)
                    .ok_or_else(|| "the renderer returned half a picture".to_owned())?
            }
            Some(Shared::Water(stills)) => {
                let pixels = stills.draw(camera, size)?;
                RgbaImage::from_raw(size.width, size.height, pixels)
                    .ok_or_else(|| "the renderer returned half a picture".to_owned())?
            }
            None => unreachable!("cameras is non-empty when iterating"),
        };
        let mut panels = Vec::new();

        for (made_by, image) in
            [("TARGET, generated", &camera.target_image), ("CYCLES, offline in Blender", &camera.cycles_image)]
        {
            if let Some(image) = image {
                panels.push(Panel::open(made_by, &look.folder.join(image))?);
            }
        }

        for old in before.iter().filter(|old| old.camera == *name) {
            panels.push(Panel::open("ENGINE, before", &old.image)?);
        }

        panels.push(Panel::new("ENGINE, the game", &new, picture.clone()));
        let mut stamped = picture;
        stamp(&mut stamped, look, name)?;
        save(&stamped, &new)?;
        save(&compose(look, &files, name, &panels)?, &out.join(format!("engine_{round}{name}_sheet.png")))?;
    }

    stage::report(look, &files)
}

/// An older engine picture, and the camera it was taken with.
#[derive(Debug, Clone)]
pub(crate) struct Before {
    camera: String,
    image: PathBuf,
}

impl std::str::FromStr for Before {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, String> {
        let (camera, image) = text.split_once('=').unwrap_or(("wide", text));
        Ok(Self { camera: camera.to_owned(), image: image.into() })
    }
}

/// A picture on a sheet, with what drew it.
struct Panel {
    caption: String,
    image: RgbaImage,
}

impl Panel {
    fn new(made_by: &str, path: &Path, image: RgbaImage) -> Self {
        let caption = format!("{made_by}   ·   {}   ·   {}×{}", stage::name(path), image.width(), image.height());
        Self { caption, image }
    }

    fn open(made_by: &str, path: &Path) -> Result<Self, String> {
        let image = image::open(path).map_err(|error| format!("{}: {error}", path.display()))?;
        Ok(Self::new(made_by, path, image.into_rgba8()))
    }

    /// The picture at the width of a panel, keeping its shape.
    fn fitted(&self) -> RgbaImage {
        let height = (self.image.height() * PANEL).div_ceil(self.image.width().max(1)).max(1);

        if (PANEL, height) == self.image.dimensions() {
            self.image.clone()
        } else {
            imageops::resize(&self.image, PANEL, height, FilterType::Triangle)
        }
    }
}

/// Lays the panels out in twos, over the list of what is missing.
fn compose(look: &Look, files: &Files, camera: &str, panels: &[Panel]) -> Result<RgbaImage, String> {
    let (title, text) = (Pen::new(22.0)?, Pen::new(17.0)?);
    let fitted: Vec<_> = panels.iter().map(Panel::fitted).collect();
    let tallest = fitted.iter().map(RgbaImage::height).max().unwrap_or(0);
    let columns = if panels.len() == 4 { 2 } else { u32::try_from(panels.len()).unwrap_or(3).min(3) };
    let cell = (PANEL + MARGIN, title.line() + tallest + MARGIN);
    let width = cell.0 * columns + MARGIN;

    let mut notes = vec![format!("Camera `{camera}`. Export: {}. Loaded: {files}.", look.export()?)];
    notes.extend(stage::conversions(look));
    notes.push("NOT DRAWN by the engine picture:".to_owned());
    notes.extend(stage::not_drawn(look).into_iter().map(|line| format!("–  {line}")));
    let lines: Vec<_> = notes.iter().flat_map(|note| text.wrap(note, width - MARGIN * 2)).collect();

    let rows = u32::try_from(panels.len()).map_err(|error| error.to_string())?.div_ceil(columns);
    let under = cell.1 * rows + MARGIN;
    let depth = u32::try_from(lines.len()).map_err(|error| error.to_string())? * text.line();
    let mut sheet = plate(width, under + depth + MARGIN);

    for (index, (panel, picture)) in (0..).zip(panels.iter().zip(&fitted)) {
        let (x, y) = (MARGIN + cell.0 * (index % columns), MARGIN / 2 + cell.1 * (index / columns));
        title.write(&mut sheet, x, y, &panel.caption);
        imageops::replace(&mut sheet, picture, x.into(), (y + title.line()).into());
    }

    for (index, line) in (0..).zip(&lines) {
        text.write(&mut sheet, MARGIN, under + text.line() * index, line);
    }

    Ok(sheet)
}

/// Marks a picture as the engine's.
fn stamp(image: &mut RgbaImage, look: &Look, camera: &str) -> Result<(), String> {
    let size = (image.height() as f32 / 45.0).max(12.0);
    let local = if stage::is_exposed_locally(look) { "local exposure" } else { "no local exposure" };
    Pen::new(size)?.stamp(image, &format!("ENGINE   ·   {camera}   ·   {local}"));
    Ok(())
}

/// A picture says what made it, in its name too.
///
/// # Errors
///
/// The name of `path` does not start with `prefix`.
pub fn must_be_named(path: &Path, prefix: &str) -> Result<(), String> {
    if is_named(path, prefix) {
        Ok(())
    } else {
        Err(format!("{}: an engine picture must be named `{prefix}…`", path.display()))
    }
}

fn save(image: &RgbaImage, path: &Path) -> Result<(), String> {
    image.save_with_format(path, ImageFormat::Png).map_err(|error| format!("{}: {error}", path.display()))?;
    println!("Wrote {}", path.display());
    Ok(())
}
