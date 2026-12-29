//! Turns a [`Look`] into a game world, and says what is lost on the way.
//!
//! This is the one place that decides what the engine is asked for. When the
//! engine learns to draw something, ask for it here and take its line out of
//! [`not_drawn`].

use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{
    self, Asset, AssetId, Backdrop, Gpu, Light, NodeId, Op, Play, PostProcessConfig, Renderer, SceneLimits,
    ShadowConfig, ToneMapper,
};
use leptoskit_game::{
    Animation3d, Camera3d, DirectionalLight3d, GlobalTransform, Mesh3d, PointLight3d, Render3dSettings, Transform3d,
    World,
};

use crate::files::Files;
use crate::look::{Camera, Hold, Look};
use crate::nodes;

/// Luminance of the light the engine's built-in studio puts on level ground, in
/// the engine's units, with `ambient` at 1. Integrated from `radiance` in
/// `leptoskit_3d/src/environment.rs`.
const STUDIO_ON_LEVEL_GROUND: f32 = 2.575;

/// What one of Blender's units of sun strength is worth, by `docs/engine-steps.md`.
const LUX: f32 = 2170.0;

/// Middle grey, linear. It stands where the sky should be, and is meant to look
/// like nothing at all.
const NO_SKY: [f32; 4] = [0.18, 0.18, 0.18, 1.0];

/// What the engine lets us turn off.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) struct Switches {
    /// Cascaded sun shadows.
    pub(crate) shadows: bool,
    /// The HDR picture and its tone curve. Without it the engine tone maps in
    /// the material shader, with another curve.
    pub(crate) post: bool,
    /// The water, where the scene has any to draw.
    pub(crate) water: bool,
}

impl Switches {
    pub(crate) const ALL: Self = Self { shadows: true, post: true, water: true };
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
    fill(&mut world, look, models, camera, switches)?;
    Ok(world)
}

/// Puts the scene in a world that is there already.
pub(crate) fn fill(
    world: &mut World,
    look: &Look,
    models: &[Placed],
    camera: &Camera,
    switches: Switches,
) -> Result<(), String> {
    world.insert(settings(look, switches)?);
    let _ = world.spawn((sun(look),));

    for model in models {
        let entity = world.spawn((model.place, Mesh3d::new(Arc::clone(&model.asset))));

        if let Some(pose) = &model.pose {
            world.insert_component(entity, Animation3d(pose.clone()));
        }
    }

    let _ = world.spawn(eye(camera));
    Ok(())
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
        Op::SetBackdrop(settings.backdrop),
        Op::SetExposure(settings.exposure),
        Op::SetShadows(settings.shadows),
        Op::SetPostProcess(settings.post_process),
    ]);
    Ok(())
}

pub(crate) fn settings(look: &Look, switches: Switches) -> Result<Render3dSettings, String> {
    let post_process = PostProcessConfig { hdr: true, tonemap: curve(look)?, ..PostProcessConfig::default() };
    Ok(Render3dSettings {
        backdrop: Backdrop::Color(NO_SKY),
        shadows: ShadowConfig { enabled: switches.shadows, ..ShadowConfig::default() },
        post_process: if switches.post { post_process } else { PostProcessConfig::default() },
        exposure: look.file.exposure_ev.exp2(),
        ..Render3dSettings::default()
    })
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

/// How the numbers in `look.json` became the engine's.
pub(crate) fn conversions(look: &Look) -> Vec<String> {
    let (file, sun) = (&look.file, sun(look));
    let height = (-sun.direction[1]).asin();
    let lux = Vec3::from(sun.color) * sun.intensity * LUX;
    let mut lines = vec![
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
        format!(
            "In lux, for the engine's coming sky: sun_illuminance [{:.0}, {:.0}, {:.0}], sun_radius {:.4}, ev100 {:.2}. \
             One of Blender's units is {LUX} lux. This picture does not use them.",
            lux.x,
            lux.y,
            lux.z,
            file.sun.angle_degrees.to_radians() / 2.0,
            (LUX / 1.2).log2() - file.exposure_ev,
        ),
        if file.look == CONTRAST {
            format!(
                "Curve: the engine's fit of Blender's “{CONTRAST}”. Greys agree, and pure blues and reds the least."
            )
        } else {
            format!("Curve: the engine's own {}. Blender's is a separate fit.", file.view_transform)
        },
    ];

    if let Some((level, surface)) = look.surface() {
        lines.push(format!(
            "Water: at {level} m, {} s after it started, with {} contacts. With water, the engine draws the whole scene \
             without MSAA, so every edge is rougher than in a picture without it.",
            surface.seconds,
            surface.contacts.len(),
        ));
    }

    lines
}

/// What `look.json` asks for that this picture does not have.
pub(crate) fn not_drawn(look: &Look) -> Vec<String> {
    let file = &look.file;
    let sky = file.sky.file.display();
    let mut missing = vec![
        if look.surface().is_some() {
            format!(
                "Sky: only the water draws {sky}, in itself and behind the scene. Shade and reflections on the rest come \
                 from the engine's built-in studio."
            )
        } else {
            format!(
                "Sky: {sky} is not loaded. Behind the scene is flat grey, and shade and reflections come from the \
                 engine's built-in studio."
            )
        },
        "Haze: the engine has none.".to_owned(),
        format!("Sun's width: {}°. Shadows have one softness, whatever cast them.", file.sun.angle_degrees),
    ];

    if file.look != CONTRAST && !matches!(file.look.as_str(), "" | "None") {
        missing.push(format!("Contrast: “{}”.", file.look));
    }

    if look.surface().is_some() {
        missing.push(
            "On the water: the sun's shadows, and the outline. The surface goes on to the horizon wherever the ground is \
             lower."
                .to_owned(),
        );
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

    /// Draws a matte white card that faces `normal`, from straight above it,
    /// and gives the linear light the camera gets, before exposure and curve.
    ///
    /// Nothing hands out the engine's HDR picture. So this asks for the
    /// Reinhard curve, which can be undone exactly, and exposes each channel so
    /// that `expected` lands where eight bits are finest.
    fn seen(renderer: &mut GameRenderer3d, normal: Vec3, sun: bool, ambient: bool, expected: Vec3) -> Vec3 {
        let mut look = Look::parse(Path::new(""), LIGHT).expect("it is whole");
        let above = (normal * 3.0).to_array();
        let camera = look.file.cameras.get_mut("card").expect("it is there");
        (camera.eye, camera.target) = (above, [0.0; 3]);
        let camera = look.camera("card").expect("it is there");

        let white = ProceduralMaterial::new().roughness(1.0).specular(0.0, [1.0; 3]);
        let mut place = Transform3d::IDENTITY;
        place.rotation = Quat::from_rotation_arc(Vec3::Y, normal);
        let card = Placed { asset: Arc::new(Asset::plane(4.0, 4.0, 1, white)), place, pose: None };
        let mut world = world(&look, &[card], camera, Switches::ALL).expect("the curve is known");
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

        assert_near("sun, card facing it", seen(&mut renderer, toward, true, false, facing), facing);
        let level = facing * toward.y;
        assert_near("sun, level card", seen(&mut renderer, Vec3::Y, true, false, level), level);

        let luminance = Vec3::new(0.2126, 0.7152, 0.0722);
        let sky = facing.dot(luminance) / look.file.sun.sun_to_sky_ratio;
        let shade = seen(&mut renderer, Vec3::Y, false, true, Vec3::splat(sky)).dot(luminance);
        assert_near("sky, level card, luminance", Vec3::splat(shade), Vec3::splat(sky));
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
