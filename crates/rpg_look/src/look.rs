//! Reads `look.json`: everything about a scene that is not in its model.
//!
//! A scene is a folder with that file in it. Another scene, or another camera,
//! is another file or another entry, and no code.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use indexmap::IndexMap;
use leptoskit_game::glam::{Vec2, Vec3};
use leptoskit_game::leptoskit_3d::MAX_LIFT_POINTS;
use serde::de::value::MapAccessDeserializer;
use serde::de::{MapAccess, Visitor};
use serde::{Deserialize, Deserializer};

/// A scene, checked and ready to draw.
#[derive(Debug)]
pub(crate) struct Look {
    /// The folder `look.json` is in. Paths in the file start here.
    pub(crate) folder: PathBuf,
    pub(crate) file: LookFile,
    /// The bench chooses this on the command line. The game sets it in play.
    pub(crate) contact_shadows: bool,
    /// Fields the bench does not know, by their paths in the file.
    pub(crate) unknown: Vec<String>,
}

/// `look.json` as written. Directions and positions are glTF's: +Y is up.
#[derive(Debug, Deserialize)]
pub(crate) struct LookFile {
    pub(crate) model: PathBuf,
    /// Models that stand in it.
    #[serde(default)]
    pub(crate) figures: Vec<Figure>,
    pub(crate) cameras: IndexMap<String, Camera>,
    pub(crate) sun: Sun,
    pub(crate) sky: Sky,
    /// Stops over the scene as lit.
    pub(crate) exposure_ev: f32,
    /// Blender's name for the tone curve, and for the contrast on top of it.
    pub(crate) view_transform: String,
    pub(crate) look: String,
    /// Whether shade is lifted and bright parts are held back, each by its surroundings, as in the Cycles pictures of our
    /// places. Without a word on it, that is so under a sky, and not in the studio. A scene that the usual curve does
    /// not suit gives its own.
    pub(crate) local_exposure: Option<Lift>,
    pub(crate) water: Option<Water>,
    /// What a reader must know to judge the pictures. Printed as written.
    #[serde(default)]
    pub(crate) notes: Vec<String>,
    /// What the Cycles picture has and the model does not.
    #[serde(default)]
    pub(crate) not_in_export: Vec<String>,
    /// What each material in the model is to the game's camera, keyed by glTF material name.
    #[serde(default)]
    pub(crate) materials: BTreeMap<String, MaterialKind>,
    /// Trunks within reach of the walk, measured from the finished mesh.
    #[serde(default)]
    pub(crate) trunks: Vec<Trunk>,
}

/// `local_exposure` in `look.json`: `true`, `false`, or the scene's own curve and limits.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Lift {
    /// On with the engine's usual curve, or off.
    Usual(bool),
    Own(OwnLift),
}

/// A scene's own local exposure. The usual one was fitted to open ground, and holds bright parts back by an eighth of
/// a stop. A forest floor has a patch of sun sixteen times as bright as the shade round it.
#[derive(Clone, Debug, PartialEq, Deserialize)]
pub(crate) struct OwnLift {
    /// From the darkest surroundings to the brightest: how many stops they are above middle grey, and how many stops
    /// things are lifted by there.
    pub(crate) curve: Vec<[f32; 2]>,
    /// The most stops by which anything is changed: how far down, and how far up.
    pub(crate) limits: [f32; 2],
}

impl<'de> Deserialize<'de> for Lift {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        struct Either;

        impl<'de> Visitor<'de> for Either {
            type Value = Lift;

            fn expecting(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
                formatter.write_str("true, false, or a curve and its limits")
            }

            fn visit_bool<E>(self, on: bool) -> Result<Lift, E> {
                Ok(Lift::Usual(on))
            }

            // Read through the map as it stands, so that a field nobody reads is still named.
            fn visit_map<A: MapAccess<'de>>(self, map: A) -> Result<Lift, A::Error> {
                OwnLift::deserialize(MapAccessDeserializer::new(map)).map(Lift::Own)
            }
        }

        deserializer.deserialize_any(Either)
    }
}

/// How the game's camera treats a material in a place model.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MaterialKind {
    /// Stops camera rays and swept-sphere clearance.
    Solid,
    /// Ignored by distant sight rays, cleared near the lens.
    Brush,
    /// Ignored by the camera.
    Debris,
    /// Looked through from afar, cleared near the lens via net-cell tests.
    Net,
}

/// One measured trunk record from `look.json`: its node name, foot position, chest radius, and low root reach.
#[derive(Clone, Debug, PartialEq, Deserialize)]
pub struct Trunk {
    /// The glTF node name of the tree.
    pub node: String,
    /// Foot of the trunk in glTF coordinates (+Y up), directly below its chest-height centre.
    pub at: [f32; 3],
    /// Trunk radius at chest height, in metres.
    pub radius: f32,
    /// Furthest horizontal reach of stilt or buttress roots below 1 m, in metres.
    pub roots: f32,
}

/// Another model, put at a node of the scene's.
#[derive(Debug, Deserialize)]
pub(crate) struct Figure {
    pub(crate) model: PathBuf,
    /// The name of the node.
    pub(crate) at: String,
    /// Turned left from the node, about its own upright.
    #[serde(default)]
    pub(crate) turn_degrees: f32,
    /// Metres from the node, along the scene's axes.
    #[serde(default)]
    pub(crate) offset: [f32; 3],
    /// How it is posed. Without this, as the file has it at rest.
    pub(crate) hold: Option<Hold>,
}

/// One moment of a model's clip.
#[derive(Debug, Deserialize)]
pub(crate) struct Hold {
    pub(crate) clip: String,
    pub(crate) seconds: f32,
}

#[derive(Debug, Clone, Deserialize)]
pub(crate) struct Camera {
    pub(crate) eye: [f32; 3],
    pub(crate) target: [f32; 3],
    /// From the top of the picture to the bottom.
    pub(crate) fov_degrees: f32,
    /// What it has to match, where there is one yet.
    pub(crate) target_image: Option<PathBuf>,
    pub(crate) cycles_image: Option<PathBuf>,
}

#[derive(Debug, Deserialize)]
pub(crate) struct Sun {
    pub(crate) direction_to_sun: [f32; 3],
    /// Linear red, green and blue.
    pub(crate) colour: [f32; 3],
    /// Blender's sun strength: W/m² on a surface that faces it.
    pub(crate) power_cycles: f32,
    /// The sun's light on a surface that faces it, over the sky's on level ground.
    pub(crate) sun_to_sky_ratio: f32,
    /// How wide the sun is, from edge to edge.
    pub(crate) angle_degrees: f32,
}

/// What Blender says about it that is not named here shows up in [`Look::unknown`].
#[derive(Debug, Deserialize)]
pub(crate) struct Sky {
    /// The picture that the engine's water mirrors.
    pub(crate) file: PathBuf,
    /// How the engine draws it, and lights the scene from it. Without this, it does not.
    pub(crate) draw: Option<Air>,
}

/// The sky's own colours and its haze, by the names of the fields of the
/// engine's `Sky`. Colours are linear, and only how they compare matters. How
/// bright it all is comes from [`Sun`] and [`LookFile::exposure_ev`].
#[derive(Debug, Deserialize)]
pub(crate) struct Air {
    pub(crate) zenith: [f32; 3],
    pub(crate) horizon: [f32; 3],
    pub(crate) zenith_height: f32,
    pub(crate) cloud: [f32; 3],
    pub(crate) blend: f32,
    pub(crate) glow: [f32; 3],
    pub(crate) ground: [f32; 3],
    /// How far one can see, in metres.
    pub(crate) visibility: f32,
    /// How far away the haze begins, in metres. Real air has it at 0.
    #[serde(default)]
    pub(crate) haze_start: f32,
    /// How much of the sky's light reaches the haze close by, from 0 to 1.
    pub(crate) haze_light: f32,
}

#[derive(Debug, Deserialize)]
pub(crate) struct Water {
    pub(crate) height: f32,
    /// Corners of the surface, as x and z.
    pub(crate) outline_xz: Vec<[f32; 2]>,
    /// How the engine draws it. Without this, it does not.
    pub(crate) draw: Option<Surface>,
}

/// What the engine's water needs to know. Pairs are x and z, in metres, or in
/// metres a second.
#[derive(Debug, Deserialize)]
pub(crate) struct Surface {
    /// What the names of the ground's parts start with.
    pub(crate) bed: String,
    /// The square where things mark the water, and how wide it is.
    pub(crate) centre: [f32; 2],
    pub(crate) span: f32,
    pub(crate) current: [f32; 2],
    pub(crate) wind: [f32; 2],
    /// How high the waves are, in metres.
    pub(crate) swell: f32,
    #[serde(default)]
    pub(crate) posts: Vec<Post>,
    /// Around each boat, where it meets the water.
    #[serde(default)]
    pub(crate) hulls: Vec<Vec<[f32; 2]>>,
    #[serde(default)]
    pub(crate) optics: Tint,
    /// How long the water has run when it is drawn.
    pub(crate) seconds: f32,
    #[serde(default)]
    pub(crate) contacts: Vec<Contact>,
}

#[derive(Debug, Deserialize)]
pub(crate) struct Post {
    pub(crate) at: [f32; 2],
    pub(crate) radius: f32,
}

/// The engine's `Optics`. What is left out is as in its tidal creek.
#[derive(Debug, Default, Deserialize)]
pub(crate) struct Tint {
    pub(crate) absorption: Option<[f32; 3]>,
    pub(crate) scatter: Option<[f32; 3]>,
    pub(crate) sediment: Option<[f32; 3]>,
    pub(crate) foam: Option<[f32; 3]>,
    pub(crate) scum: Option<[f32; 3]>,
    pub(crate) bed_tint: Option<[f32; 3]>,
    pub(crate) sky_tint: Option<[f32; 3]>,
    pub(crate) grazing_tint: Option<[f32; 3]>,
}

/// Something that touches the water.
#[derive(Debug, Deserialize)]
pub(crate) struct Contact {
    /// When, on the clock that `Surface::seconds` ends.
    pub(crate) seconds: f32,
    pub(crate) at: [f32; 2],
    pub(crate) radius: f32,
    /// Upwards. A foot that goes in is less than 0.
    pub(crate) speed: f32,
    #[serde(default)]
    pub(crate) velocity: [f32; 2],
}

impl Look {
    /// Reads the scene in `folder`.
    pub(crate) fn read(folder: &Path) -> Result<Self, String> {
        let path = folder.join("look.json");
        let text = std::fs::read_to_string(&path).map_err(|error| format!("{}: {error}", path.display()))?;
        let look = Self::parse(folder, &text).map_err(|error| format!("{}: {error}", path.display()))?;

        let missing = look.models().find(|model| !model.is_file());

        match missing {
            None => Ok(look),
            Some(model) => Err(format!("{}: model: no file {}", path.display(), model.display())),
        }
    }

    pub(crate) fn parse(folder: &Path, text: &str) -> Result<Self, String> {
        let mut unknown = Vec::new();
        let mut track = serde_path_to_error::Track::new();
        let mut json = serde_json::Deserializer::from_str(text);
        let json = serde_path_to_error::Deserializer::new(&mut json, &mut track);
        let file: Result<LookFile, _> =
            serde_ignored::deserialize(json, |path| unknown.push(path.to_string().replace(".?", "")));
        let file = file.map_err(|error| match track.path().to_string().as_str() {
            "." => error.to_string(),
            path => format!("{path}: {error}"),
        })?;
        file.check()?;
        Ok(Self { folder: folder.to_owned(), file, contact_shadows: false, unknown })
    }

    pub(crate) fn model(&self) -> PathBuf {
        self.folder.join(&self.file.model)
    }

    /// The scene's model, then its figures'.
    fn models(&self) -> impl Iterator<Item = PathBuf> {
        let figures = self.file.figures.iter().map(|figure| self.folder.join(&figure.model));
        std::iter::once(self.model()).chain(figures)
    }

    /// The water to draw, and its height.
    pub(crate) fn surface(&self) -> Option<(f32, &Surface)> {
        let water = self.file.water.as_ref()?;
        Some((water.height, water.draw.as_ref()?))
    }

    pub(crate) fn camera(&self, name: &str) -> Result<&Camera, String> {
        self.file.cameras.get(name).ok_or_else(|| {
            let names: Vec<_> = self.file.cameras.keys().map(String::as_str).collect();
            format!("no camera `{name}`; look.json has {}", names.join(", "))
        })
    }

    /// Which exports are drawn: their names, sizes and times, because they change.
    pub(crate) fn export(&self) -> Result<String, String> {
        let about = self.models().map(|path| {
            let failed = |error: std::io::Error| format!("{}: {error}", path.display());
            let about = std::fs::metadata(&path).map_err(failed)?;
            Ok(format!(
                "{}, {:.1} MB, written {}",
                path.file_name().unwrap_or_default().display(),
                about.len() as f64 / 1e6,
                humantime::format_rfc3339_seconds(about.modified().map_err(failed)?),
            ))
        });
        Ok(about.collect::<Result<Vec<_>, String>>()?.join("; "))
    }
}

impl LookFile {
    /// Refuses values that would draw a wrong picture instead of none.
    fn check(&self) -> Result<(), String> {
        if self.cameras.is_empty() {
            return Err("cameras: there are none".to_owned());
        }

        for (name, camera) in &self.cameras {
            let field = |field| format!("cameras.{name}.{field}");
            let ahead = Vec3::from(camera.target) - Vec3::from(camera.eye);

            if !(ahead.is_finite() && ahead.length() > 1e-4) {
                return Err(format!("{}: must be away from `eye`", field("target")));
            }

            if !(camera.fov_degrees > 0.0 && camera.fov_degrees < 180.0) {
                return Err(format!("{}: must be between 0 and 180", field("fov_degrees")));
            }

            // A picture says what drew it in its name, so that none is taken for another.
            for (key, image, prefix) in
                [("target_image", &camera.target_image, "target_"), ("cycles_image", &camera.cycles_image, "cycles_")]
            {
                if let Some(image) = image.as_ref().filter(|image| !is_named(image, prefix)) {
                    return Err(format!("{}: {} must be named `{prefix}…`", field(key), image.display()));
                }
            }
        }

        let sun = &self.sun;
        let toward = Vec3::from(sun.direction_to_sun);

        for (field, good, rule) in [
            (
                "figures",
                self.figures
                    .iter()
                    .all(|figure| figure.turn_degrees.is_finite() && Vec3::from(figure.offset).is_finite()),
                "must be placed with numbers",
            ),
            ("sun.direction_to_sun", toward.is_finite() && toward.length() > 1e-4, "must point somewhere"),
            ("sun.colour", sun.colour.iter().all(|value| *value >= 0.0), "must not be negative"),
            ("sun.power_cycles", sun.power_cycles >= 0.0, "must not be negative"),
            ("sun.sun_to_sky_ratio", sun.sun_to_sky_ratio > 0.0, "must be more than 0"),
        ] {
            if !good {
                return Err(format!("{field}: {rule}"));
            }
        }

        if let Some(Lift::Own(own)) = &self.local_exposure {
            own.check()?;
        }

        self.sky.draw.as_ref().map_or(Ok(()), Air::check)?;
        self.water.as_ref().and_then(|water| water.draw.as_ref()).map_or(Ok(()), Surface::check)
    }
}

impl OwnLift {
    /// The engine would put these in order and within its limits, and say nothing.
    fn check(&self) -> Result<(), String> {
        let [down, up] = self.limits;
        let points = format!("must have from 2 to {MAX_LIFT_POINTS} points");

        for (field, good, rule) in [
            ("curve", (2..=MAX_LIFT_POINTS).contains(&self.curve.len()), points.as_str()),
            (
                "curve",
                self.curve.windows(2).all(|pair| pair[0][0] < pair[1][0]),
                "must run from the darkest to the brightest",
            ),
            (
                "curve",
                self.curve.iter().all(|[stops, _]| stops.abs() <= 20.0),
                "must stay within 20 stops of middle grey",
            ),
            ("curve", self.curve.iter().all(|[_, lift]| lift.abs() <= 8.0), "must lift by 8 stops at most"),
            ("limits", (-8.0..=0.0).contains(&down), "must start from -8 to 0"),
            ("limits", (0.0..=8.0).contains(&up), "must end from 0 to 8"),
        ] {
            if !good {
                return Err(format!("local_exposure.{field}: {rule}"));
            }
        }

        Ok(())
    }
}

impl Air {
    /// The engine would bring these within its limits, and say nothing.
    fn check(&self) -> Result<(), String> {
        let share = |value: f32| (0.0..=1.0).contains(&value);
        let colour = |value: [f32; 3]| value.iter().all(|value| (0.0..=100.0).contains(value));

        for (field, good, rule) in [
            ("zenith", colour(self.zenith), "must be from 0 to 100"),
            ("horizon", colour(self.horizon), "must be from 0 to 100"),
            ("zenith_height", (0.01..=1.0).contains(&self.zenith_height), "must be from 0.01 to 1"),
            ("cloud", colour(self.cloud), "must be from 0 to 100"),
            ("blend", share(self.blend), "must be from 0 to 1"),
            ("glow", colour(self.glow), "must be from 0 to 100"),
            ("ground", self.ground.into_iter().all(share), "must be from 0 to 1"),
            ("visibility", self.visibility >= 1.0, "must be at least 1"),
            ("haze_start", self.haze_start >= 0.0, "can't be less than 0"),
            ("haze_light", share(self.haze_light), "must be from 0 to 1"),
        ] {
            if !good {
                return Err(format!("sky.draw.{field}: {rule}"));
            }
        }

        Ok(())
    }
}

impl Surface {
    /// The engine would bring these within its limits, or leave them out, and say nothing.
    fn check(&self) -> Result<(), String> {
        let contacts = || self.contacts.iter();

        for (field, good, rule) in [
            ("bed", !self.bed.is_empty(), "must name the ground"),
            ("span", (2.0..=256.0).contains(&self.span), "must be from 2 to 256"),
            ("current", Vec2::from(self.current).length() <= 5.0, "must be at most 5 m/s"),
            ("wind", Vec2::from(self.wind).length() <= 30.0, "must be at most 30 m/s"),
            ("swell", (0.0..=0.25).contains(&self.swell), "must be from 0 to 0.25"),
            ("seconds", (0.0..=60.0).contains(&self.seconds), "must be from 0 to 60"),
            (
                "contacts",
                contacts().all(|contact| contact.seconds >= 0.0 && contact.seconds < self.seconds),
                "must each fall before `seconds`",
            ),
            (
                "contacts",
                contacts().all(|contact| contact.radius > 0.0 && contact.radius <= 3.0),
                "must have a `radius` of up to 3",
            ),
            ("contacts", contacts().all(|contact| contact.speed.abs() <= 2.4), "must have a `speed` of up to 2.4"),
        ] {
            if !good {
                return Err(format!("water.draw.{field}: {rule}"));
            }
        }

        Ok(())
    }
}

/// Whether the file's own name starts with `prefix`.
pub(crate) fn is_named(path: &Path, prefix: &str) -> bool {
    path.file_name().is_some_and(|name| name.to_string_lossy().starts_with(prefix))
}

#[cfg(test)]
mod tests {
    use super::*;

    const LANDING: &str = r#"{
        "model": "landing.glb",
        "cameras": { "wide": {
            "eye": [0, 1.34, 0], "target": [0, 0.76, -6], "fov_degrees": 40.2,
            "target_image": "../targets/target_01.png", "cycles_image": "cycles_wide.png"
        } },
        "sun": {
            "direction_to_sun": [0.15, 0.09, -0.98], "colour": [1, 0.6, 0.285],
            "power_cycles": 10.2, "sun_to_sky_ratio": 5, "angle_degrees": 0.64
        },
        "sky": { "file": "cycles_sky.exr", "strength": 1 },
        "exposure_ev": 0.62, "view_transform": "AgX", "look": "AgX - Medium High Contrast",
        "water": { "height": -0.82, "outline_xz": [[-110, 25], [110, 25], [110, -105]], "clip": "x" },
        "fog": 3
    }"#;

    fn parse(text: &str) -> Result<Look, String> {
        Look::parse(Path::new("scenes/landing"), text)
    }

    #[test]
    fn a_scene_is_read_and_its_unknown_fields_are_named() {
        let look = parse(LANDING).expect("it is whole");
        assert_eq!(look.model(), Path::new("scenes/landing/landing.glb"));
        assert_eq!(look.camera("wide").expect("it is there").eye, [0.0, 1.34, 0.0]);
        assert_eq!(look.unknown, ["sky.strength", "water.clip", "fog"]);
        assert_eq!(look.camera("roof").expect_err("it is not"), "no camera `roof`; look.json has wide");
    }

    #[test]
    fn materials_and_trunks_are_read_without_unknown_warnings() {
        let with_meta = LANDING.replacen(
            r#""fog": 3"#,
            r#""materials": { "palm bark PBR": "solid", "backlit leaves PBR": "brush", "spent leaves PBR": "debris" },
            "trunks": [{ "node": "mangrove", "at": [1.0, 0.0, -2.0], "radius": 0.45, "roots": 1.35 }]"#,
            1,
        );
        let look = parse(&with_meta).expect("valid materials and trunks");
        assert_eq!(look.unknown, ["sky.strength", "water.clip"]);
        assert_eq!(look.file.materials.get("palm bark PBR"), Some(&MaterialKind::Solid));
        assert_eq!(look.file.materials.get("backlit leaves PBR"), Some(&MaterialKind::Brush));
        assert_eq!(look.file.materials.get("spent leaves PBR"), Some(&MaterialKind::Debris));
        assert_eq!(look.file.trunks.len(), 1);
        assert_eq!(look.file.trunks[0].roots, 1.35);

        let broken = with_meta.replacen(r#""debris""#, r#""mist""#, 1);
        let error = parse(&broken).expect_err("unknown material kind must fail");
        assert!(error.contains("materials"), "{error}");
    }

    #[test]
    fn a_broken_scene_says_which_field_is_wrong() {
        for (was, is, says) in [
            (r#""model": "landing.glb","#, "", "missing field `model`"),
            (r#""eye": [0, 1.34, 0], "#, "", "cameras.wide: missing field `eye`"),
            (r#""power_cycles": 10.2, "#, "", "sun: missing field `power_cycles`"),
            ("[0, 1.34, 0]", "[0, 1.34]", "cameras.wide.eye"),
            ("40.2", "0", "cameras.wide.fov_degrees: must be between 0 and 180"),
            ("[0, 0.76, -6]", "[0, 1.34, 0]", "cameras.wide.target: must be away from `eye`"),
            (r#""sun_to_sky_ratio": 5"#, r#""sun_to_sky_ratio": 0"#, "sun.sun_to_sky_ratio: must be more than 0"),
            ("cycles_wide.png", "wide.png", "cameras.wide.cycles_image: wide.png must be named `cycles_…`"),
        ] {
            assert!(LANDING.contains(was), "{was}");
            let error = parse(&LANDING.replacen(was, is, 1)).expect_err(says);
            assert!(error.contains(says), "`{error}` does not say `{says}`");
        }
    }

    #[test]
    fn local_exposure_is_on_off_or_the_scenes_own() {
        let with = |value: &str| parse(&LANDING.replacen(r#""fog": 3"#, &format!(r#""local_exposure": {value}"#), 1));
        assert_eq!(parse(LANDING).expect("it is whole").file.local_exposure, None);
        assert_eq!(with("false").expect("it is whole").file.local_exposure, Some(Lift::Usual(false)));

        let own = r#"{ "curve": [[-2.75, 1.5], [-0.6, 0], [4, -1.5]], "limits": [-1.5, 1.5], "halo": 1 }"#;
        let look = with(own).expect("it is whole");
        assert_eq!(look.unknown, ["sky.strength", "water.clip", "local_exposure.halo"]);
        let lift = OwnLift { curve: vec![[-2.75, 1.5], [-0.6, 0.0], [4.0, -1.5]], limits: [-1.5, 1.5] };
        assert_eq!(look.file.local_exposure, Some(Lift::Own(lift)));

        for (value, says) in [
            (r#""on""#, "local_exposure: invalid type"),
            (r#"{ "curve": [[0, 0], [1, 0]] }"#, "local_exposure: missing field `limits`"),
            (r#"{ "curve": [[0, 0]], "limits": [-1, 1] }"#, "local_exposure.curve: must have from 2 to 8 points"),
            (
                r#"{ "curve": [[1, 0], [0, 0]], "limits": [-1, 1] }"#,
                "local_exposure.curve: must run from the darkest to the brightest",
            ),
            (
                r#"{ "curve": [[0, 0], [1, -9]], "limits": [-1, 1] }"#,
                "local_exposure.curve: must lift by 8 stops at most",
            ),
            (r#"{ "curve": [[0, 0], [1, 0]], "limits": [1, 1] }"#, "local_exposure.limits: must start from -8 to 0"),
        ] {
            let error = with(value).expect_err(says);
            assert!(error.contains(says), "`{error}` does not say `{says}`");
        }
    }

    #[test]
    fn a_sky_is_drawn_only_where_it_is_asked_for() {
        assert!(parse(LANDING).expect("it is whole").file.sky.draw.is_none());

        let draw = r#""draw": {
            "zenith": [0.15, 0.24, 0.42], "horizon": [1, 0.62, 0.25], "zenith_height": 0.19, "cloud": [0.9, 0.57, 0.33],
            "blend": 0, "glow": [1, 0.49, 0.06], "ground": [0.2, 0.16, 0.11], "visibility": 2810, "haze_light": 0.3
        }"#;
        let text = LANDING.replacen(r#""strength": 1"#, draw, 1);
        let look = parse(&text).expect("it is whole");
        assert_eq!(look.file.sky.draw.expect("it is asked for").visibility, 2810.0);

        for (was, is, says) in [
            (r#""blend": 0, "#, "", "sky.draw: missing field `blend`"),
            (r#""visibility": 2810"#, r#""visibility": 0"#, "sky.draw.visibility: must be at least 1"),
            (r#""haze_light""#, r#""haze_start": -1, "haze_light""#, "sky.draw.haze_start: can't be less than 0"),
            (r#""haze_light": 0.3"#, r#""haze_light": 3"#, "sky.draw.haze_light: must be from 0 to 1"),
        ] {
            assert!(text.contains(was), "{was}");
            let error = parse(&text.replacen(was, is, 1)).expect_err(says);
            assert!(error.contains(says), "`{error}` does not say `{says}`");
        }
    }

    #[test]
    fn water_is_drawn_only_where_it_is_asked_for() {
        assert!(parse(LANDING).expect("it is whole").surface().is_none());

        let draw = r#""clip": "x", "draw": {
            "bed": "landing_ground", "centre": [0, -24], "span": 12, "current": [0.2, 0], "wind": [1, 0],
            "swell": 0.006, "posts": [{ "at": [1, -23], "radius": 0.05 }], "hulls": [[[0, 0], [1, 0], [0, 1]]],
            "optics": { "foam": [1, 1, 1], "glow": 2 }, "seconds": 4,
            "contacts": [{ "seconds": 3, "at": [0, -23], "radius": 0.1, "speed": -1 }]
        }"#;
        let text = LANDING.replacen(r#""clip": "x""#, draw, 1);
        let look = parse(&text).expect("it is whole");
        let (level, surface) = look.surface().expect("it is asked for");
        assert_eq!((level, surface.posts.len(), surface.hulls[0].len()), (-0.82, 1, 3));
        assert_eq!((surface.optics.foam, surface.optics.scum), (Some([1.0; 3]), None));
        assert_eq!(look.unknown, ["sky.strength", "water.clip", "water.draw.optics.glow", "fog"]);

        for (was, is, says) in [
            (r#""swell": 0.006, "#, "", "water.draw: missing field `swell`"),
            (r#""span": 12"#, r#""span": 1"#, "water.draw.span: must be from 2 to 256"),
            (r#""seconds": 4"#, r#""seconds": 3"#, "water.draw.contacts: must each fall before `seconds`"),
        ] {
            assert!(text.contains(was), "{was}");
            let error = parse(&text.replacen(was, is, 1)).expect_err(says);
            assert!(error.contains(says), "`{error}` does not say `{says}`");
        }
    }
}
