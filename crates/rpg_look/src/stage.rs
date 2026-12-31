//! Turns a [`Look`] into a game world, and says what is lost on the way.
//!
//! This is the one place that decides what the engine is asked for. When the
//! engine learns to draw something, ask for it here and take its line out of
//! [`not_drawn`].

use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{
    self, AntiAliasing, Asset, AssetId, Backdrop, ContactShadows, Gpu, LiftCurve, Light, LocalExposure, NodeId, Op,
    Play, PostProcessConfig, Renderer, SceneLimits, ShadowConfig, Sky, ToneMapper,
};
use leptoskit_game::{
    Animation3d, Camera3d, DirectionalLight3d, Entity, GlobalTransform, Mesh3d, PointLight3d, Render3dSettings,
    Transform3d, World,
};

use crate::files::Files;
use crate::look::{Camera, Hold, Lift, Look};
use crate::nodes;

/// Luminance of the light the engine's built-in studio puts on level ground, in
/// the engine's units, with `ambient` at 1. Integrated from `radiance` in
/// `leptoskit_3d/src/environment.rs`.
const STUDIO_ON_LEVEL_GROUND: f32 = 2.575;

/// What one of Blender's units of sun strength is worth, by `docs/engine-steps.md`.
const LUX: f32 = 2170.0;

/// Middle grey, linear. It stands behind a scene without a sky, and is meant to
/// look like nothing at all.
const NO_SKY: [f32; 4] = [0.18, 0.18, 0.18, 1.0];

/// What the engine lets us turn off.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) struct Switches {
    /// Cascaded sun shadows.
    pub(crate) shadows: bool,
    /// The HDR picture and its tone curve. Without it the engine tone maps in
    /// the material shader, with another curve.
    pub(crate) post: bool,
    /// Edges, hair and nets smoothed over many frames. Without it, four samples in each pixel, and none with water.
    pub(crate) over_time: bool,
    /// Shade lifted and bright parts held back, where the scene has that.
    pub(crate) local_exposure: bool,
    /// The water, where the scene has any to draw.
    pub(crate) water: bool,
    /// The sky behind the scene, where it has one to draw. It lights the scene all the same.
    pub(crate) sky: bool,
    /// All that a sky brings: itself, its light, its reflections and its haze.
    pub(crate) outdoors: bool,
}

impl Switches {
    pub(crate) const ALL: Self = Self {
        shadows: true,
        post: true,
        over_time: true,
        local_exposure: true,
        water: true,
        sky: true,
        outdoors: true,
    };
}

/// A model, and where it stands.
#[derive(Debug)]
pub(crate) struct Placed {
    pub(crate) asset: Arc<Asset>,
    pub(crate) place: Transform3d,
    /// The clip that poses it, stopped at one moment.
    pub(crate) pose: Option<Play>,
}

/// `hold`, as a clip that starts at its moment and does not move on.
fn pose(asset: &Asset, hold: &Hold) -> Result<Play, String> {
    let Hold { clip, seconds } = hold;
    let duration = asset.clip_duration(clip).ok_or_else(|| {
        let names: Vec<_> = asset.clip_names().collect();
        format!("no clip `{clip}`: there is {}", if names.is_empty() { "none".to_owned() } else { names.join(", ") })
    })?;

    if !(0.0..=duration).contains(seconds) {
        return Err(format!("`{clip}` is {duration} s long, and has no moment at {seconds} s"));
    }

    // A clip of one key has no length to be part way through.
    let phase = if duration > 0.0 { seconds / duration } else { 0.0 };
    Ok(Play::new(clip).once().speed(0.0).phase(phase))
}

/// Reads the scene's model, its figures, and the files beside them.
pub(crate) fn load(look: &Look) -> Result<(Vec<Placed>, Files), String> {
    let mut files = Files::default();
    let (scene, asset) = files.model(&look.model())?;
    let mut models = vec![Placed { asset: Arc::new(asset), place: Transform3d::IDENTITY, pose: None }];

    for figure in &look.file.figures {
        let path = look.folder.join(&figure.model);
        let (_, asset) = files.model(&path)?;
        let pose = figure.hold.as_ref().map(|hold| pose(&asset, hold)).transpose();
        let pose = pose.map_err(|error| format!("{}: {error}", path.display()))?;
        let (_, turn, at) = nodes::place(&scene, &figure.at)?.to_scale_rotation_translation();
        let mut place = Transform3d::IDENTITY;
        place.translation = at + Vec3::from(figure.offset);
        place.rotation = turn * Quat::from_rotation_y(figure.turn_degrees.to_radians());
        models.push(Placed { asset: Arc::new(asset), place, pose });
    }

    Ok((models, files))
}

/// The scene as the game would hold it, with one camera.
pub(crate) fn world(look: &Look, models: &[Placed], camera: &Camera, switches: Switches) -> Result<World, String> {
    let mut world = World::new();
    fill(&mut world, look, models, switches)?;
    let _ = world.spawn(eye(camera));
    Ok(world)
}

/// Puts the scene in a world that is there already, without a camera. Gives the place itself, then its figures.
pub(crate) fn fill(
    world: &mut World,
    look: &Look,
    models: &[Placed],
    switches: Switches,
) -> Result<Vec<Entity>, String> {
    world.insert(settings(look, switches)?);
    let _ = world.spawn((sun(look),));
    let mut entities = Vec::new();

    for model in models {
        let entity = world.spawn((model.place, Mesh3d::new(Arc::clone(&model.asset))));
        entities.push(entity);

        if let Some(pose) = &model.pose {
            world.insert_component(entity, Animation3d(pose.clone()));
        }
    }

    Ok(entities)
}

/// The scene in the renderer under the game's, asked for directly: the game's
/// own wrapper has no call for water, and keeps the timings to itself. A test in
/// `time.rs` checks that both draw the same picture.
pub(crate) fn renderer(gpu: &Gpu, look: &Look, models: &[Placed], camera: &Camera) -> Result<Renderer, String> {
    let limits = SceneLimits { nodes: usize::MAX, assets: usize::MAX };
    let mut renderer = Renderer::with_world(gpu, leptoskit_3d::World::with_limits(limits));
    let world = renderer.world_mut();

    for (number, model) in (1..).zip(models) {
        let (asset, node) = (AssetId(number), NodeId(number));
        world.apply([Op::LoadAsset { asset, path: format!("{number}.glb") }]);
        let _ = world.take_loads();
        world.asset_loaded(asset, Ok(Arc::clone(&model.asset)));
        let transform = GlobalTransform(model.place.to_matrix()).to_3d_transform();
        world.apply([Op::Spawn { node, asset: Some(asset), parent: None }, Op::SetTransform { node, transform }]);
        world.apply(model.pose.clone().map(|play| Op::Play { node, play }));
    }

    let (sun, (place, lens)) = (sun(look), eye(camera));
    let light = Light {
        direction: sun.direction,
        color: sun.color,
        intensity: sun.intensity,
        ambient: sun.ambient,
        shadow: 0.0,
        ..Light::default()
    };
    world.apply([
        Op::SetCamera {
            transform: GlobalTransform(place.to_matrix()).to_3d_transform(),
            fov_y: lens.fov_y,
            near: lens.near,
            far: lens.far,
        },
        Op::SetLight(light),
    ]);
    switch(&mut renderer, look, Switches::ALL)?;
    Ok(renderer)
}

pub(crate) fn switch(renderer: &mut Renderer, look: &Look, switches: Switches) -> Result<(), String> {
    let settings = settings(look, switches)?;
    renderer.world_mut().apply([
        Op::SetSky(settings.sky),
        Op::SetBackdrop(settings.backdrop),
        Op::SetExposure(settings.exposure),
        Op::SetShadows(settings.shadows),
        Op::SetPostProcess(settings.post_process),
    ]);
    Ok(())
}

/// The sun's shadows: three maps, which end 5, 18 and 120 m ahead.
pub const SHADOWS: ShadowConfig = ShadowConfig {
    enabled: true,
    cascades: 3,
    resolution: 1024,
    max_distance: 120.0,
    split_lambda: 0.9,
    depth_bias: 0.0,
    normal_bias: 0.0,
    pcf_radius: 1.5,
    sun_width: 0.53,
};

/// Keep the report in step with the settings, including the reduced timing passes.
pub(crate) fn contacts(look: &Look, switches: Switches) -> (Option<ContactShadows>, &'static str) {
    if !look.contact_shadows {
        (None, "Contact shadows off.")
    } else if !switches.post {
        (None, "Contact shadows inactive because HDR is off.")
    } else if !switches.over_time {
        (None, "Contact shadows inactive because smoothing over time is off.")
    } else {
        (Some(ContactShadows::natural()), "Contact shadows on.")
    }
}

pub(crate) fn settings(look: &Look, switches: Switches) -> Result<Render3dSettings, String> {
    let anti_aliasing = if switches.over_time { AntiAliasing::OverTime } else { AntiAliasing::Samples };
    let local_exposure = local_exposure(look).filter(|_| switches.local_exposure);
    let post_process = PostProcessConfig {
        hdr: true,
        tonemap: curve(look)?,
        anti_aliasing,
        local_exposure,
        contact_shadows: contacts(look, switches).0,
        ..PostProcessConfig::default()
    };
    let sky = sky(look).filter(|_| switches.outdoors);
    Ok(Render3dSettings {
        backdrop: if sky.is_some() && switches.sky { Backdrop::Sky } else { Backdrop::Color(NO_SKY) },
        sky,
        shadows: ShadowConfig { enabled: switches.shadows, ..SHADOWS },
        post_process: if switches.post { post_process } else { PostProcessConfig::default() },
        // A sky brings its own, and the engine then leaves this out.
        exposure: look.file.exposure_ev.exp2(),
        ..Render3dSettings::default()
    })
}

/// The local exposure that the scene's pictures have, if any: the engine's usual, or with the scene's own curve.
pub(crate) fn local_exposure(look: &Look) -> Option<LocalExposure> {
    let usual = LocalExposure::natural();

    match &look.file.local_exposure {
        Some(Lift::Own(own)) => Some(LocalExposure { lift: LiftCurve::new(&own.curve), limits: own.limits, ..usual }),
        Some(Lift::Usual(on)) => on.then_some(usual),
        None => look.file.sky.draw.is_some().then_some(usual),
    }
}

/// Whether the scene's pictures have local exposure.
pub(crate) fn is_exposed_locally(look: &Look) -> bool {
    local_exposure(look).is_some()
}

/// Blender's name for the contrast that the engine has a fit of.
const CONTRAST: &str = "AgX - Medium High Contrast";

/// The engine's curve for Blender's.
fn curve(look: &Look) -> Result<ToneMapper, String> {
    match look.file.view_transform.as_str() {
        "AgX" if look.file.look == CONTRAST => Ok(ToneMapper::AgXMediumHighContrast),
        "AgX" => Ok(ToneMapper::AgX),
        "Khronos PBR Neutral" => Ok(ToneMapper::PbrNeutral),
        other => {
            Err(format!("look.json: view_transform: the engine has `AgX` and `Khronos PBR Neutral`, not `{other}`"))
        }
    }
}

pub(crate) fn sun(look: &Look) -> DirectionalLight3d {
    let sun = &look.file.sun;
    DirectionalLight3d {
        color: sun.colour,
        intensity: sun.power_cycles,
        direction: (-Vec3::from(sun.direction_to_sun)).normalize().to_array(),
        ambient: sun_luminance(look) / sun.sun_to_sky_ratio / STUDIO_ON_LEVEL_GROUND,
    }
}

/// The engine's sky, in lux. It takes the place of [`sun`] and of the studio.
pub(crate) fn sky(look: &Look) -> Option<Sky> {
    let (sun, air) = (&look.file.sun, look.file.sky.draw.as_ref()?);
    Some(Sky {
        toward_sun: sun.direction_to_sun,
        sun_radius: sun.angle_degrees.to_radians() / 2.0,
        sun_illuminance: (Vec3::from(sun.colour) * sun.power_cycles * LUX).to_array(),
        sky_illuminance: sun_luminance(look) * LUX / sun.sun_to_sky_ratio,
        zenith: air.zenith,
        horizon: air.horizon,
        zenith_height: air.zenith_height,
        cloud: air.cloud,
        blend: air.blend,
        glow: air.glow,
        ground: air.ground,
        visibility: air.visibility,
        haze_start: air.haze_start,
        haze_light: air.haze_light,
        ev100: (LUX / 1.2).log2() - look.file.exposure_ev,
    })
}

/// What a light in Blender's units is multiplied by before the engine shades
/// with it. Without a sky, the finished picture is exposed instead.
pub(crate) fn exposed(look: &Look) -> f32 {
    sky(look).map_or(1.0, |sky| LUX * sky.pre_exposure())
}

fn sun_luminance(look: &Look) -> f32 {
    let sun = &look.file.sun;
    sun.power_cycles * Vec3::from(sun.colour).dot(Vec3::new(0.2126, 0.7152, 0.0722))
}

pub(crate) fn eye(camera: &Camera) -> (Transform3d, Camera3d) {
    let [x, y, z] = camera.eye;
    (
        Transform3d::from_xyz(x, y, z).looking_at(camera.target.into(), Vec3::Y),
        Camera3d { fov_y: camera.fov_degrees.to_radians(), ..Camera3d::default() },
    )
}

/// A lamp too dim to see, to keep the engine's lamp pass running.
pub(crate) const fn dim_lamp() -> PointLight3d {
    PointLight3d { color: [1.0; 3], intensity: 1e-3, range: 1.0 }
}

/// The scene's notes, then how the numbers in `look.json` became the engine's.
pub(crate) fn conversions(look: &Look) -> Vec<String> {
    let file = &look.file;
    let mut lines = file.notes.clone();
    lines.push(contacts(look, Switches::ALL).1.to_owned());
    lines.extend(sky(look).map_or_else(|| studio_light(look), |sky| outdoor_light(look, &sky)));
    lines.push(if file.look == CONTRAST {
        format!("Curve: the engine's fit of Blender's “{CONTRAST}”. Greys agree, and pure blues and reds the least.")
    } else {
        format!("Curve: the engine's own {}. Blender's is a separate fit.", file.view_transform)
    });

    lines.push(match (local_exposure(look), &file.local_exposure) {
        (Some(LocalExposure { lift, limits: [down, up], .. }), Some(Lift::Own(_))) => {
            let lifts = || lift.points().iter().map(|point| point[1]);
            format!(
                "Local exposure: on, with the scene's own curve. Shade is lifted by up to {} stops and bright parts are \
                 held back by up to {} stops, as `local_exposure.py` does with a Cycles picture and this look.json.",
                lifts().fold(0.0, f32::max).min(up),
                -lifts().fold(0.0, f32::min).max(down)
            )
        }
        (Some(_), _) => {
            "Local exposure: on. Shade is lifted by up to 1.5 stops, as `local_exposure.py` does with a Cycles picture."
                .to_owned()
        }
        (None, _) => "Local exposure: off. Compare it only with a Cycles picture that has none.".to_owned(),
    });

    if let Some((level, surface)) = look.surface() {
        lines.push(format!(
            "Water: at {level} m, {} s after it started, with {} contacts.",
            surface.seconds,
            surface.contacts.len(),
        ));
    }

    lines
}

fn outdoor_light(look: &Look, sky: &Sky) -> Vec<String> {
    let (sun, [red, green, blue]) = (&look.file.sun, sky.sun_illuminance);
    vec![
        format!(
            "Sun: {red:.0}, {green:.0}, {blue:.0} lux on a surface facing it. power_cycles {} times {LUX} lux, which is \
             one of Blender's units.",
            sun.power_cycles,
        ),
        format!(
            "Sky: {:.0} lux on level, open ground, which is 1/{:.1} of the sun's. It gives the shade and the reflections.",
            sky.sky_illuminance, sun.sun_to_sky_ratio,
        ),
        format!(
            "Haze: {:.0} m of visibility, from {:.0} m on. {:.0}% of the sky's light reaches the haze close by.",
            sky.visibility,
            sky.haze_start,
            sky.haze_light * 100.0,
        ),
        format!("Exposure: ev100 {:.2}, which is Blender's {:+} EV.", sky.ev100, look.file.exposure_ev),
    ]
}

fn studio_light(look: &Look) -> Vec<String> {
    let (file, sun) = (&look.file, sun(look));
    let height = (-sun.direction[1]).asin();
    vec![
        format!(
            "Sun: power_cycles {} W/m² is engine intensity {}, one to one. Both are light on a surface facing the \
             sun, and both divide by π for a matte one. Not lux.",
            file.sun.power_cycles, sun.intensity,
        ),
        format!(
            "Shade: ambient {:.3}. The sky gives level ground 1/{:.1} of what the sun gives a card that faces it. The sun \
             is {:.1}° up and gives level ground only {:.1}% of that itself.",
            sun.ambient,
            file.sun.sun_to_sky_ratio,
            height.to_degrees(),
            height.sin() * 100.0,
        ),
        format!("Exposure: {:+} EV is a factor of {:.3}.", file.exposure_ev, file.exposure_ev.exp2()),
    ]
}

/// What `look.json` asks for that this picture does not have.
pub(crate) fn not_drawn(look: &Look) -> Vec<String> {
    let file = &look.file;
    let picture = file.sky.file.display();
    let mut missing = match (file.sky.draw.is_some(), look.surface().is_some()) {
        (true, _) => Vec::new(),
        (false, true) => vec![
            format!(
                "Sky: only the water draws {picture}, in itself and behind the scene. Shade and reflections on the rest \
                 come from the engine's built-in studio."
            ),
            "Haze: look.json has no `sky.draw` to say how much.".to_owned(),
        ],
        (false, false) => vec![
            format!(
                "Sky: {picture} is not loaded. Behind the scene is flat grey, and shade and reflections come from the \
                 engine's built-in studio."
            ),
            "Haze: look.json has no `sky.draw` to say how much.".to_owned(),
        ],
    };
    missing.push(format!("Sun's width: {}°. Shadows have one softness, whatever cast them.", file.sun.angle_degrees));

    if file.sky.draw.is_some() {
        missing.push(
            "Shade under things: the sky lights the ground under a roof, or inside a boat, as if it stood in the open."
                .to_owned(),
        );
    }

    if file.look != CONTRAST && !matches!(file.look.as_str(), "" | "None") {
        missing.push(format!("Contrast: “{}”.", file.look));
    }

    if look.surface().is_some() {
        missing
            .push("The water's outline. The surface goes on to the horizon wherever the ground is lower.".to_owned());
    } else if let Some(water) = &file.water {
        missing.push(format!(
            "Water: at {} m, inside {} corners. The bed shows dry.",
            water.height,
            water.outline_xz.len()
        ));
    }

    missing.extend(file.not_in_export.iter().map(|thing| format!("Not in the model: {thing}.")));

    if !look.unknown.is_empty() {
        missing.push(format!("In look.json and not read: {}.", look.unknown.join(", ")));
    }

    missing
}

/// Prints what was drawn, how, and what was not.
pub(crate) fn report(look: &Look, files: &Files) -> Result<(), String> {
    println!("Export: {}", look.export()?);
    println!("Loaded: {files}");

    for line in conversions(look) {
        println!("{line}");
    }

    println!("Not drawn:");

    for line in not_drawn(look) {
        println!("  - {line}");
    }

    Ok(())
}

/// The file's own name, for a label.
pub(crate) fn name(path: &Path) -> String {
    path.file_name().map_or_else(String::new, |name| name.to_string_lossy().into_owned())
}

#[cfg(test)]
pub(crate) mod tests {
    use leptoskit_game::GameRenderer3d;
    use leptoskit_game::leptoskit_3d::ProceduralMaterial;

    use super::*;

    /// The Landing's light, with a card in place of its model.
    pub(crate) const LIGHT: &str = r#"{
        "model": "", "cameras": { "card": {
            "eye": [0, 0, 0], "target": [0, 0, -1], "fov_degrees": 20
        } },
        "sun": {
            "direction_to_sun": [0.14724695, 0.08715574, -0.98525236], "colour": [1, 0.6, 0.285],
            "power_cycles": 10.2, "sun_to_sky_ratio": 5, "angle_degrees": 0.64
        },
        "sky": { "file": "" }, "exposure_ev": 0, "view_transform": "AgX", "look": ""
    }"#;

    #[test]
    fn contact_shadows_require_hdr_and_temporal_smoothing() {
        let mut look = Look::parse(Path::new("."), LIGHT).expect("test scene");
        let post = |look: &Look, switches| settings(look, switches).expect("valid light").post_process;
        assert_eq!(post(&look, Switches::ALL).contact_shadows, None);
        look.contact_shadows = true;
        assert_eq!(post(&look, Switches::ALL).contact_shadows, Some(ContactShadows::natural()));
        for (switches, why) in [
            (Switches { post: false, ..Switches::ALL }, "HDR"),
            (Switches { over_time: false, ..Switches::ALL }, "smoothing over time"),
        ] {
            assert_eq!(post(&look, switches).contact_shadows, None);
            assert!(contacts(&look, switches).1.contains(why));
        }
    }

    #[test]
    fn a_scene_draws_with_its_own_local_exposure() {
        let lift = |value: &str| {
            let text = outdoors().replacen(r#""exposure_ev": 0"#, &format!(r#""exposure_ev": 0{value}"#), 1);
            let look = Look::parse(Path::new("."), &text).expect("test scene");
            settings(&look, Switches::ALL).expect("valid light").post_process.local_exposure
        };
        let usual = LocalExposure::natural();
        assert_eq!(lift(""), Some(usual));
        assert_eq!(lift(r#", "local_exposure": false"#), None);

        let own = lift(r#", "local_exposure": { "curve": [[-2.75, 1.5], [1, 0], [4, -1.5]], "limits": [-1.5, 1.5] }"#)
            .expect("it has its own");
        assert_eq!(own.lift.points(), [[-2.75, 1.5], [1.0, 0.0], [4.0, -1.5]]);
        assert_eq!(own, LocalExposure { lift: own.lift, limits: [-1.5, 1.5], ..usual });
    }

    #[test]
    fn the_note_says_how_far_a_scenes_own_curve_goes() {
        let own = r#""exposure_ev": 0, "local_exposure": { "curve": [[-2.75, 0.75], [1, 0], [4, -2]], "limits": [-1.5, 1.5] }"#;
        let look =
            Look::parse(Path::new("."), &outdoors().replacen(r#""exposure_ev": 0"#, own, 1)).expect("test scene");
        let notes = conversions(&look).join("\n");
        assert!(
            notes.contains("lifted by up to 0.75 stops and bright parts are held back by up to 1.5 stops"),
            "{notes}"
        );
    }

    /// [`LIGHT`] under a sky of its own, with next to no haze.
    pub(crate) fn outdoors() -> String {
        LIGHT.replace(
            r#""file": """#,
            r#""file": "", "draw": {
                "zenith": [0.15, 0.24, 0.42], "horizon": [1, 0.62, 0.25], "zenith_height": 0.19,
                "cloud": [0.9, 0.57, 0.33], "blend": 0, "glow": [1, 0.49, 0.06], "ground": [0.2, 0.16, 0.11],
                "visibility": 1e6, "haze_light": 1
            }"#,
        )
    }

    /// Draws a matte white card that faces `normal`, from straight above it,
    /// and gives the linear light the camera gets, before exposure and curve,
    /// in Blender's units.
    ///
    /// Nothing hands out the engine's HDR picture. So this asks for the
    /// Reinhard curve, which can be undone exactly, and exposes each channel so
    /// that `expected` lands where eight bits are finest.
    fn seen(
        renderer: &mut GameRenderer3d,
        light: &str,
        normal: Vec3,
        sun: bool,
        ambient: bool,
        expected: Vec3,
    ) -> Vec3 {
        let mut look = Look::parse(Path::new(""), light).expect("it is whole");
        let above = (normal * 3.0).to_array();
        let camera = look.file.cameras.get_mut("card").expect("it is there");
        (camera.eye, camera.target) = (above, [0.0; 3]);
        let camera = look.camera("card").expect("it is there");

        let white = ProceduralMaterial::new().roughness(1.0).specular(0.0, [1.0; 3]);
        let mut place = Transform3d::IDENTITY;
        place.rotation = Quat::from_rotation_arc(Vec3::Y, normal);
        let card = Placed { asset: Arc::new(Asset::plane(4.0, 4.0, 1, white)), place, pose: None };
        // It would change what is measured.
        let switches = Switches { local_exposure: false, ..Switches::ALL };
        let mut world = world(&look, &[card], camera, switches).expect("the curve is known");
        world.for_each::<&mut DirectionalLight3d>(|light| {
            light.intensity *= f32::from(u8::from(sun));
            light.ambient *= f32::from(u8::from(ambient));
        });

        let mut linear = [0.0; 3];

        for (channel, value) in linear.iter_mut().enumerate() {
            let exposure = 1.0 / expected[channel];
            let settings = world.get_mut::<Render3dSettings>().expect("they were inserted");
            settings.post_process.tonemap = ToneMapper::Reinhard;
            settings.exposure = exposure;

            if let Some(sky) = &mut settings.sky {
                sky.ev100 = (LUX / 1.2 / exposure).log2();
                sky.sun_illuminance = sky.sun_illuminance.map(|lux| if sun { lux } else { 0.0 });
                sky.sky_illuminance = if ambient { sky.sky_illuminance } else { 0.0 };
            }

            let pixels = renderer.render_frame(&mut world, None, 16, 16).expect("it draws");
            let encoded = f32::from(pixels[(8 * 16 + 8) * 4 + channel]) / 255.0;
            let curved = ((encoded + 0.055) / 1.055).powf(2.4);
            *value = curved / (1.0 - curved) / exposure;
        }

        linear.into()
    }

    fn assert_near(what: &str, seen: Vec3, expected: Vec3) {
        println!("{what}: seen {seen:.3}, expected {expected:.3}");
        // Half a step of eight bits is 0.6% here.
        assert!((seen / expected - 1.0).abs().max_element() < 0.03, "{what}: seen {seen}, expected {expected}");
    }

    /// Every comparison of colour rests on this. Skipped where there is no GPU.
    #[test]
    fn white_cards_get_the_light_look_json_asks_for() {
        let mut renderer = match GameRenderer3d::new() {
            Ok(renderer) => renderer,
            Err(error) => return println!("skipped: {error}"),
        };
        let look = Look::parse(Path::new(""), LIGHT).expect("it is whole");
        let toward = Vec3::from(look.file.sun.direction_to_sun).normalize();
        let facing = 10.2 / std::f32::consts::PI * Vec3::new(1.0, 0.6, 0.285);

        for light in [LIGHT, &outdoors()] {
            let level = facing * toward.y;
            assert_near("sun, level card", seen(&mut renderer, light, Vec3::Y, true, false, level), level);

            let luminance = Vec3::new(0.2126, 0.7152, 0.0722);
            let sky = facing.dot(luminance) / look.file.sun.sun_to_sky_ratio;
            let shade = seen(&mut renderer, light, Vec3::Y, false, true, Vec3::splat(sky)).dot(luminance);
            assert_near("sky, level card, luminance", Vec3::splat(shade), Vec3::splat(sky));
        }

        // The low sun lights the ground below the horizon, which lights this card a little.
        assert_near("sun, card facing it", seen(&mut renderer, LIGHT, toward, true, false, facing), facing);
    }

    /// A node that rises 4 m in 4 seconds, as a .glb.
    fn rising() -> Asset {
        let json = br#"{"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "nodes": [{"name": "lift"}],
            "buffers": [{"byteLength": 32}],
            "bufferViews": [{"buffer": 0, "byteLength": 8}, {"buffer": 0, "byteOffset": 8, "byteLength": 24}],
            "accessors": [
                {"bufferView": 0, "componentType": 5126, "count": 2, "type": "SCALAR", "min": [0], "max": [4]},
                {"bufferView": 1, "componentType": 5126, "count": 2, "type": "VEC3"}
            ],
            "animations": [{"name": "Rise", "samplers": [{"input": 0, "output": 1}],
                "channels": [{"sampler": 0, "target": {"node": 0, "path": "translation"}}]}]}"#;
        let mut json = json.to_vec();
        json.resize(json.len().next_multiple_of(4), b' ');
        let keys: Vec<u8> =
            [0.0_f32, 4.0, 0.0, 0.0, 0.0, 0.0, 4.0, 0.0].iter().flat_map(|key| key.to_le_bytes()).collect();
        let length = |bytes: usize| u32::try_from(bytes).expect("it is short").to_le_bytes();

        let mut glb = b"glTF\x02\0\0\0".to_vec();
        glb.extend(length(12 + 8 + json.len() + 8 + keys.len()));
        glb.extend(length(json.len()));
        glb.extend(b"JSON");
        glb.extend(json);
        glb.extend(length(keys.len()));
        glb.extend(b"BIN\0");
        glb.extend(keys);
        Asset::from_slice(&glb).expect("it is whole")
    }

    #[test]
    fn a_held_clip_stops_at_its_moment() {
        let asset = rising();
        let at = |clip: &str, seconds| pose(&asset, &Hold { clip: clip.to_owned(), seconds });

        let play = at("Rise", 1.0).expect("it is part way up");
        assert_eq!((play.speed, play.phase), (0.0, Some(0.25)));
        assert_eq!(at("Rise", 4.0).expect("it is at the top").phase, Some(1.0));
        assert_eq!(at("Fall", 1.0), Err("no clip `Fall`: there is Rise".to_owned()));
        assert!(at("Rise", 4.1).is_err());
        assert!(at("Rise", f32::NAN).is_err());
    }
}
