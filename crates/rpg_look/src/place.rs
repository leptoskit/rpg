//! A scene for the game to happen in.

use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::Mat4;
use leptoskit_game::leptoskit_3d::Asset;
use leptoskit_game::{Camera3d, Transform3d, World};

use crate::files::Files;
use crate::look::Look;
use crate::stage::{self, Placed, Switches};
use crate::{cli, nodes};

/// A scene's model, light, sky and exposure, read from its `look.json`.
#[derive(Debug)]
pub struct Place {
    look: Look,
    models: Vec<Placed>,
    /// The model's own file, which names its nodes.
    file: Vec<u8>,
}

impl Place {
    /// Reads a scene by its name, or by the folder its `look.json` is in. `art`
    /// is where scenes are, and the nearest `out/art` without it.
    ///
    /// # Errors
    ///
    /// What is wrong with `look.json` or a file it names.
    pub fn read(scene: &str, art: Option<&Path>) -> Result<Self, String> {
        let mut look = cli::read(scene, art)?;

        // A game's world has no water yet. Without this, the list of what is missing would leave it out.
        if let Some(water) = &mut look.file.water {
            water.draw = None;
        }

        let (models, _) = stage::load(&look)?;
        let file = std::fs::read(look.model()).map_err(|error| error.to_string())?;
        Ok(Self { look, models, file })
    }

    /// Puts it in a world, with its light and sky, and no camera.
    ///
    /// # Errors
    ///
    /// What `look.json` asks for that the engine doesn't have.
    pub fn fill(&self, world: &mut World) -> Result<(), String> {
        stage::fill(world, &self.look, &self.models, Switches::ALL)
    }

    /// The place itself, without the figures in it.
    #[must_use]
    pub fn model(&self) -> &Arc<Asset> {
        &self.models[0].asset
    }

    /// Where the node called `name` is.
    ///
    /// # Errors
    ///
    /// There is no such node.
    pub fn node(&self, name: &str) -> Result<Mat4, String> {
        nodes::place(&self.file, name)
    }

    /// One of the cameras in `look.json`.
    ///
    /// # Errors
    ///
    /// There is no such camera.
    pub fn camera(&self, name: &str) -> Result<(Transform3d, Camera3d), String> {
        self.look.camera(name).map(stage::eye)
    }

    /// What `look.json` asks for that a game doesn't draw yet.
    #[must_use]
    pub fn not_drawn(&self) -> Vec<String> {
        stage::not_drawn(&self.look)
    }
}

/// Reads a model that is not part of a scene, with the files beside it.
///
/// # Errors
///
/// It is not there, or it is not a model.
pub fn read_model(path: &Path) -> Result<Arc<Asset>, String> {
    Files::default().model(path).map(|(_, asset)| Arc::new(asset))
}
