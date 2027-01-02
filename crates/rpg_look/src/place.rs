//! A scene for the game to happen in.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use leptoskit_game::glam::{Mat4, Vec2};
use leptoskit_game::leptoskit_3d::water::Water;
use leptoskit_game::leptoskit_3d::{Asset, LocalExposure};
use leptoskit_game::{Camera3d, Entity, Transform3d, World};

use crate::files::Files;
use crate::look::{Look, MaterialKind, Trunk};
use crate::stage::{self, Placed, Switches};
use crate::{cli, nodes, water};

/// A scene's model, light, sky and exposure, read from its `look.json`.
#[derive(Debug)]
pub struct Place {
    look: Look,
    models: Vec<Placed>,
    /// Pre-parsed node transforms from the scene's `.glb` (or why the file had none).
    nodes: Result<nodes::NodeIndex, String>,
}

impl Place {
    /// Reads a scene by its name, or by the folder its `look.json` is in. `art`
    /// is where scenes are, and the nearest `out/art` without it.
    ///
    /// # Errors
    ///
    /// What is wrong with `look.json` or a file it names.
    pub fn read(scene: &str, art: Option<&Path>) -> Result<Self, String> {
        let look = cli::read(scene, art)?;
        let (models, _, nodes) = stage::load_with_nodes(&look)?;
        Ok(Self { look, models, nodes })
    }

    /// Puts it in a world, with its light and sky, and no camera or water. Gives
    /// the place itself, whose parts can then be moved.
    ///
    /// # Errors
    ///
    /// What `look.json` asks for that the engine doesn't have.
    pub fn fill(&self, world: &mut World) -> Result<Entity, String> {
        stage::fill(world, &self.look, &self.models, Switches::ALL).map(|entities| entities[0])
    }

    /// Its water, if it has any. `bed` is how high the ground is at a point, right
    /// and back, where there is ground.
    ///
    /// # Errors
    ///
    /// What `look.json` asks for that the engine doesn't have.
    pub fn water(&self, bed: impl Fn(Vec2) -> Option<f32>) -> Result<Option<Water>, String> {
        self.look.surface().map(|surface| water::as_asked(Water::default(), surface, bed)).transpose()
    }

    /// The water's surface height, if the scene has water.
    #[must_use]
    pub fn water_level(&self) -> Option<f32> {
        self.look.surface().map(|(level, _)| level)
    }

    /// The place itself, without the figures in it.
    #[must_use]
    pub fn model(&self) -> &Arc<Asset> {
        &self.models[0].asset
    }

    /// Where the place's model file stands on disk.
    #[must_use]
    pub fn model_path(&self) -> PathBuf {
        self.look.model()
    }

    /// Where the node called `name` is.
    ///
    /// # Errors
    ///
    /// There is no such node.
    pub fn node(&self, name: &str) -> Result<Mat4, String> {
        self.nodes.as_ref().map_err(Clone::clone)?.get(name)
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

    /// Material classes declared in `look.json`, keyed by glTF material name.
    #[must_use]
    pub fn materials(&self) -> &BTreeMap<String, MaterialKind> {
        &self.look.file.materials
    }

    /// Per-node camera class overrides declared in `look.json`, keyed by exact glTF node name.
    #[must_use]
    pub fn nodes(&self) -> &BTreeMap<String, MaterialKind> {
        &self.look.file.nodes
    }

    /// Measured trunk positions and root radii declared in `look.json`.
    #[must_use]
    pub fn trunks(&self) -> &[Trunk] {
        &self.look.file.trunks
    }

    /// Local exposure configured for the place in `look.json`, if any.
    ///
    /// # Errors
    ///
    /// What `look.json` asks for that the engine doesn't have.
    pub fn local_exposure(&self) -> Result<Option<LocalExposure>, String> {
        Ok(stage::settings(&self.look, Switches::ALL)?.post_process.local_exposure)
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
