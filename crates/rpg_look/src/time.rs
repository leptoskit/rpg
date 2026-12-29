//! Times the scene on the GPU, and says how far to trust the numbers.
//!
//! Other programs share this GPU, and it changes its own speed to save power.
//! So a fixed piece of work, the ruler, runs after every frame. Where the ruler
//! ran slow, the frame beside it is dropped.

use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::sync::{Arc, mpsc};
use std::time::{Duration, Instant};

use leptoskit_game::GlobalTransform;
use leptoskit_game::leptoskit_3d::wgpu;
use leptoskit_game::leptoskit_3d::{
    AssetId, FrameStats, Gpu, Light, NodeId, Op, PunctualLight, RenderTarget, Renderer, SceneLimits, World,
};

use crate::Size;
use crate::look::{Camera, Look};
use crate::stage::{self, Placed, Switches};

/// Always timed, so that runs can be compared: the sizes the plan draws the
/// game at before it scales the picture up.
const ALWAYS: [Size; 2] = [Size { width: 1707, height: 960 }, Size { width: 1280, height: 720 }];

/// A frame counts if the ruler on both sides of it is this close to its usual.
const DRIFT: f64 = 0.05;

/// How often to come back to each size. A busy spell then falls on all of them,
/// and every other visit can be held against the rest.
const ROUNDS: usize = 12;

/// Frames in a row with one setting, before the other one's turn.
const TURN: usize = 8;

/// Frames thrown away when a setting or a size changes.
const SETTLE: usize = 2;

/// Something to turn off, to see what it costs.
#[derive(Debug, Clone, Copy, clap::ValueEnum)]
pub(crate) enum Part {
    /// The sun's shadows.
    Shadows,
    /// The HDR picture and its tone curve.
    Post,
}

impl Part {
    const fn off(self) -> Switches {
        match self {
            Self::Shadows => Switches { shadows: false, ..Switches::ALL },
            Self::Post => Switches { post: false, ..Switches::ALL },
        }
    }
}

/// `rpg-look time`.
pub(crate) fn time(look: &Look, name: &str, asked: &[Size], without: Option<Part>, seconds: u64) -> Result<(), String> {
    let camera = look.camera(name)?;
    let gpu = Gpu::headless().map_err(|error| error.to_string())?;
    let (models, files) = stage::load(look)?;
    let mut renderer = scene(&gpu, look, &models, camera)?;

    if !renderer.set_gpu_timing(true) {
        return Err("this GPU cannot time its passes".to_owned());
    }

    let mut sizes = asked.to_vec();
    sizes.extend(ALWAYS);
    sizes.sort_by_key(|size| std::cmp::Reverse(u64::from(size.width) * u64::from(size.height)));
    sizes.dedup();
    let mut settings = vec![Switches::ALL];
    settings.extend(without.map(Part::off));

    let load = load_average();
    let mut bench = Bench { ruler: Ruler::new(&gpu), renderer, gpu, frames: BTreeMap::new(), busy: Duration::ZERO };
    let start = Instant::now();

    for visit in 0..ROUNDS * sizes.len() {
        let (round, size) = (visit / sizes.len(), visit % sizes.len());
        // By the clock of the whole run, so that a visit that ran over is made up for.
        let share = (visit + 1) as f64 / (ROUNDS * sizes.len()) as f64;
        let until = start + Duration::from_secs(seconds).mul_f64(share);
        bench.run(look, sizes[size], &settings, until, |setting| Kind { setting, size, half: round % 2 })?;
    }

    let wall = start.elapsed();
    let caps = bench.gpu.capabilities();
    println!("Times for `{name}`, on {} with {:?}.", caps.adapter_name, caps.backend);
    println!("Export: {}", look.export()?);
    println!("Loaded: {files}");
    println!(
        "Drawn off screen, so no display holds it back. One dim lamp stands at the camera's target: without a lamp \
         the engine skips its lamp pass."
    );
    let table = Table::new(bench.frames.into_values().collect(), &sizes, &settings);
    println!("\nMilliseconds on the GPU:\n{}", table.show(0));

    if let Some(part) = without {
        println!("Without {part:?}:\n{}", table.show(1));
        println!("What it costs:\n{}", table.costs());
    }

    println!("Triangles are what the camera sees. The engine does not report the ones its shadow passes draw.");
    println!(
        "A pass counts from its first vertex to its last pixel, and may start while the one before still draws. So \
         passes can add up to more than the frame, and hdr_composite here is mostly a wait for scene_main."
    );
    println!("\nCan it be trusted?\n{}", table.trust());
    println!(
        "  The GPU was busy for {:.0}% of the {:.0} s. Load average {load} before and {} after, on {} CPU cores.",
        bench.busy.as_secs_f64() / wall.as_secs_f64() * 100.0,
        wall.as_secs_f64(),
        load_average(),
        std::thread::available_parallelism().map_or(0, usize::from),
    );
    Ok(())
}

/// The scene in the renderer the game uses, asked for directly: the game's own
/// wrapper around it keeps the timings to itself. A test checks that both
/// draw the same picture.
fn scene(gpu: &Gpu, look: &Look, models: &[Placed], camera: &Camera) -> Result<Renderer, String> {
    let limits = SceneLimits { nodes: usize::MAX, assets: usize::MAX };
    let mut renderer = Renderer::with_world(gpu, World::with_limits(limits));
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

    let (sun, (place, lens)) = (stage::sun(look), stage::eye(camera));
    let light = Light {
        direction: sun.direction,
        color: sun.color,
        intensity: sun.intensity,
        ambient: sun.ambient,
        shadow: 0.0,
        ..Light::default()
    };
    let lamp = stage::dim_lamp();
    world.apply([
        Op::SetCamera {
            transform: GlobalTransform(place.to_matrix()).to_3d_transform(),
            fov_y: lens.fov_y,
            near: lens.near,
            far: lens.far,
        },
        Op::SetLight(light),
        Op::SetPunctualLights(vec![PunctualLight::point(camera.target, lamp.color, lamp.intensity, lamp.range)]),
    ]);
    switch(&mut renderer, look, Switches::ALL)?;
    Ok(renderer)
}

fn switch(renderer: &mut Renderer, look: &Look, switches: Switches) -> Result<(), String> {
    let settings = stage::settings(look, switches)?;
    renderer.world_mut().apply([
        Op::SetBackdrop(settings.backdrop),
        Op::SetExposure(settings.exposure),
        Op::SetShadows(settings.shadows),
        Op::SetPostProcess(settings.post_process),
    ]);
    Ok(())
}

/// Which measurement a frame belongs to.
#[derive(Debug, Clone, Copy)]
struct Kind {
    setting: usize,
    size: usize,
    /// Even visits to the size, or odd ones.
    half: usize,
}

/// One frame, with the ruler's time on each side of it.
#[derive(Debug, Clone)]
struct Frame {
    kind: Kind,
    settling: bool,
    stats: FrameStats,
    /// From the first pass starting to the last one ending, in milliseconds.
    whole: Option<f64>,
    passes: Vec<(String, f64)>,
    ruler: [Option<f64>; 2],
}

struct Bench {
    gpu: Gpu,
    renderer: Renderer,
    ruler: Ruler,
    /// By the renderer's own frame number: timings come back late.
    frames: BTreeMap<u64, Frame>,
    busy: Duration,
}

impl Bench {
    /// Times `size` until `until`, taking turns between `settings`.
    fn run(
        &mut self,
        look: &Look,
        size: Size,
        settings: &[Switches],
        until: Instant,
        kind: impl Fn(usize) -> Kind,
    ) -> Result<(), String> {
        let texture = self.renderer.offscreen(size.width, size.height).map_err(|error| error.to_string())?;
        let view = texture.create_view(&wgpu::TextureViewDescriptor::default());
        let target = RenderTarget::new(&view, texture.format(), size.width, size.height);
        let mut turn = 0;

        while turn < settings.len() || turn % settings.len() != 0 || Instant::now() < until {
            let setting = turn % settings.len();
            switch(&mut self.renderer, look, settings[setting])?;

            for index in 0..TURN + SETTLE {
                self.frame(&target, &view, kind(setting), index < SETTLE)?;
            }

            turn += 1;
        }

        // The last timings are still on their way.
        for _ in 0..SETTLE {
            self.frame(&target, &view, kind(0), true)?;
        }

        Ok(())
    }

    /// Draws a frame and then the ruler, and waits for both, so that no two
    /// frames share the GPU.
    fn frame(
        &mut self,
        target: &RenderTarget<'_>,
        view: &wgpu::TextureView,
        kind: Kind,
        settling: bool,
    ) -> Result<(), String> {
        let before = self.ruler.begin_read();
        // As the game does every frame: this is what puts each model in its place.
        self.renderer.advance(0.0);
        let stats = self.renderer.render(target).map_err(|error| error.to_string())?;
        let number = self.renderer.frames();
        self.ruler.measure(view);

        // Asked over and over, because a wait sleeps. The GPU would idle, and slow down to save power.
        while !self.gpu.device().poll(wgpu::PollType::Poll).map_err(|error| error.to_string())?.is_queue_empty() {
            std::hint::spin_loop();
        }

        // What has come back belongs to earlier frames.
        let last = before.and_then(|mapped| self.ruler.finish_read(&mapped));
        self.busy += Duration::from_secs_f64(last.unwrap_or(0.0) / 1000.0);

        if let Some(previous) = number.checked_sub(1).and_then(|number| self.frames.get_mut(&number)) {
            previous.ruler[1] = last;
        }

        self.frames
            .insert(number, Frame { kind, settling, stats, whole: None, passes: Vec::new(), ruler: [last, None] });

        if let Some(time) = self.renderer.gpu_time()
            && let Some(frame) = self.frames.get_mut(&time.frame)
            && frame.whole.is_none()
        {
            frame.whole = Some(time.duration.as_secs_f64() * 1000.0);
            let timings = &self.renderer.last_frame_profile().gpu_timings;
            frame.passes = timings.iter().map(|pass| (pass.name.clone(), pass.duration_ms)).collect();
            self.busy += time.duration;
        }

        Ok(())
    }
}

/// The fixed piece of work, and how long it took.
struct Ruler {
    gpu: Gpu,
    pipeline: wgpu::ComputePipeline,
    output: wgpu::Buffer,
    stamps: wgpu::QuerySet,
    resolved: wgpu::Buffer,
    readable: wgpu::Buffer,
    used: bool,
}

/// It reads the frame's picture, so that it cannot start before the frame ends.
const RULER: &str = "
@group(0) @binding(0) var picture: texture_2d<f32>;
@group(0) @binding(1) var<storage, read_write> output: array<f32>;

@compute @workgroup_size(8, 8)
fn main(@builtin(global_invocation_id) id: vec3<u32>) {
    let start = textureLoad(picture, vec2<i32>(0, 0), 0).r;
    var value = start + f32(id.x * 256u + id.y);
    for (var i = 0u; i < 6000u; i++) {
        value = fract(value * 1.6180339 + 0.31415);
    }
    output[id.y * 256u + id.x] = value;
}
";

type Mapped = mpsc::Receiver<Result<(), wgpu::BufferAsyncError>>;

impl Ruler {
    /// Two timestamps.
    const BYTES: u64 = 16;

    fn new(gpu: &Gpu) -> Self {
        let device = gpu.device();
        let module = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("ruler"),
            source: wgpu::ShaderSource::Wgsl(RULER.into()),
        });
        let buffer = |label, size, usage| {
            device.create_buffer(&wgpu::BufferDescriptor { label: Some(label), size, usage, mapped_at_creation: false })
        };
        Self {
            gpu: gpu.clone(),
            pipeline: device.create_compute_pipeline(&wgpu::ComputePipelineDescriptor {
                label: Some("ruler"),
                layout: None,
                module: &module,
                entry_point: Some("main"),
                compilation_options: wgpu::PipelineCompilationOptions::default(),
                cache: None,
            }),
            output: buffer("ruler output", 256 * 256 * 4, wgpu::BufferUsages::STORAGE),
            stamps: device.create_query_set(&wgpu::QuerySetDescriptor {
                label: Some("ruler"),
                ty: wgpu::QueryType::Timestamp,
                count: 2,
            }),
            resolved: buffer(
                "ruler times",
                Self::BYTES,
                wgpu::BufferUsages::QUERY_RESOLVE | wgpu::BufferUsages::COPY_SRC,
            ),
            readable: buffer(
                "ruler readback",
                Self::BYTES,
                wgpu::BufferUsages::MAP_READ | wgpu::BufferUsages::COPY_DST,
            ),
            used: false,
        }
    }

    /// Runs it after the picture in `view` is drawn.
    fn measure(&mut self, view: &wgpu::TextureView) {
        let device = self.gpu.device();
        let group = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some("ruler"),
            layout: &self.pipeline.get_bind_group_layout(0),
            entries: &[
                wgpu::BindGroupEntry { binding: 0, resource: wgpu::BindingResource::TextureView(view) },
                wgpu::BindGroupEntry { binding: 1, resource: self.output.as_entire_binding() },
            ],
        });
        let mut encoder = device.create_command_encoder(&wgpu::CommandEncoderDescriptor { label: Some("ruler") });
        let mut pass = encoder.begin_compute_pass(&wgpu::ComputePassDescriptor {
            label: Some("ruler"),
            timestamp_writes: Some(wgpu::ComputePassTimestampWrites {
                query_set: &self.stamps,
                beginning_of_pass_write_index: Some(0),
                end_of_pass_write_index: Some(1),
            }),
        });
        pass.set_pipeline(&self.pipeline);
        pass.set_bind_group(0, &group, &[]);
        pass.dispatch_workgroups(32, 32, 1);
        drop(pass);
        self.gpu.queue().submit([encoder.finish()]);
        self.used = true;
    }

    /// Asks for the last time. It goes in with the next frame's work, because
    /// Metal misses the end of a pass that is read in the submission it ran in.
    fn begin_read(&self) -> Option<Mapped> {
        if !self.used {
            return None;
        }

        let mut encoder =
            self.gpu.device().create_command_encoder(&wgpu::CommandEncoderDescriptor { label: Some("ruler") });
        encoder.resolve_query_set(&self.stamps, 0..2, &self.resolved, 0);
        encoder.copy_buffer_to_buffer(&self.resolved, 0, &self.readable, 0, Self::BYTES);
        self.gpu.queue().submit([encoder.finish()]);
        let (sender, receiver) = mpsc::channel();
        self.readable.map_async(wgpu::MapMode::Read, 0..Self::BYTES, move |result| {
            let _ = sender.send(result);
        });
        Some(receiver)
    }

    /// The time asked for, in milliseconds, once the GPU has been waited for.
    fn finish_read(&self, mapped: &Mapped) -> Option<f64> {
        mapped.try_recv().ok()?.ok()?;
        let ticks = {
            let bytes = self.readable.get_mapped_range(0..Self::BYTES).ok()?;
            let mut stamps = bytes.as_chunks::<8>().0.iter().map(|chunk| u64::from_le_bytes(*chunk));
            let start = stamps.next()?;
            stamps.next()?.checked_sub(start)
        };
        self.readable.unmap();
        ticks.map(|ticks| ticks as f64 * f64::from(self.gpu.queue().get_timestamp_period()) / 1e6)
    }
}

/// What the frames add up to.
struct Table {
    sizes: Vec<Size>,
    /// By setting, then size.
    cells: Vec<Vec<Cell>>,
    /// The ruler's usual time, in milliseconds.
    ruler: f64,
}

/// One setting at one size.
#[derive(Debug, Default)]
struct Cell {
    /// Whole frames, in milliseconds, from even visits and odd ones.
    halves: [Vec<f64>; 2],
    /// In the order they ran.
    passes: Vec<(String, Vec<f64>)>,
    dropped: usize,
    stats: FrameStats,
}

impl Cell {
    fn kept(&self) -> Vec<f64> {
        self.halves.concat()
    }

    fn median(&self) -> Option<f64> {
        percentile(self.kept(), 0.5)
    }

    /// How far apart the halves came out, as a share of the median.
    fn spread(&self) -> Option<f64> {
        let [even, odd] = self.halves.clone().map(|half| percentile(half, 0.5));
        Some((even? - odd?).abs() / self.median()?)
    }
}

impl Table {
    fn new(frames: Vec<Frame>, sizes: &[Size], settings: &[Switches]) -> Self {
        let rulers: Vec<f64> = frames.iter().filter_map(|frame| frame.ruler[1]).collect();
        let ruler = usual(rulers.clone()).unwrap_or(f64::NAN);
        let steady = |time: f64| (time / ruler - 1.0).abs() <= DRIFT;
        let mut cells: Vec<Vec<Cell>> =
            settings.iter().map(|_| sizes.iter().map(|_| Cell::default()).collect()).collect();

        for frame in frames.into_iter().filter(|frame| !frame.settling) {
            let cell = &mut cells[frame.kind.setting][frame.kind.size];
            cell.stats = frame.stats;

            match frame.whole {
                Some(whole) if frame.ruler.iter().all(|time| time.is_some_and(steady)) => {
                    cell.halves[frame.kind.half].push(whole);

                    for (pass, time) in frame.passes {
                        match cell.passes.iter_mut().find(|(name, _)| *name == pass) {
                            Some((_, times)) => times.push(time),
                            None => cell.passes.push((pass, vec![time])),
                        }
                    }
                }
                _ => cell.dropped += 1,
            }
        }

        Self { sizes: sizes.to_vec(), cells, ruler }
    }

    /// A row for each number, a column for each size.
    fn show(&self, setting: usize) -> String {
        let cells = &self.cells[setting];
        let mut text = self.row("", |index| self.sizes[index].to_string());
        text += &self.row("Frame, median", |index| milliseconds(cells[index].median()));
        text += &self.row("Frame, 95th percentile", |index| milliseconds(percentile(cells[index].kept(), 0.95)));
        text += &self.row("Samples kept", |index| cells[index].kept().len().to_string());
        text += &self.row("Samples dropped", |index| cells[index].dropped.to_string());

        // Every size runs the same passes, and any of them may have kept no samples.
        let most = cells.iter().max_by_key(|cell| cell.passes.len());

        for (pass, _) in most.map(|cell| cell.passes.as_slice()).unwrap_or_default() {
            text += &self.row(&format!("  {pass}"), |index| {
                let times = cells[index].passes.iter().find(|(name, _)| name == pass);
                milliseconds(times.and_then(|(_, times)| percentile(times.clone(), 0.5)))
            });
        }

        text += &self.row("Triangles", |index| cells[index].stats.triangles.to_string());
        text += &self.row("Draw calls", |index| cells[index].stats.draws.to_string());
        text
    }

    /// The first setting's median less the second's.
    fn costs(&self) -> String {
        self.row("Frame, median", |index| {
            let [all, without] = [0, 1].map(|setting| self.cells[setting][index].median());
            milliseconds(all.zip(without).map(|(all, without)| all - without))
        })
    }

    fn row(&self, title: &str, value: impl Fn(usize) -> String) -> String {
        let mut row = format!("  {title:24}");

        for index in 0..self.sizes.len() {
            let _ = write!(row, "{:>12}", value(index));
        }

        row + "\n"
    }

    /// Says how well the numbers repeat, and when not to use them.
    fn trust(&self) -> String {
        let cells = || self.cells.iter().flatten();
        let dropped: usize = cells().map(|cell| cell.dropped).sum();
        let kept: usize = cells().map(|cell| cell.kept().len()).sum();
        let fewest = cells().map(|cell| cell.kept().len()).min().unwrap_or(0);
        let spread = cells().map(Cell::spread).try_fold(0.0_f64, |most, spread| Some(most.max(spread?)));
        let verdict = match spread {
            Some(spread) if spread <= 0.03 && fewest >= 50 => {
                format!("Yes. Read a difference under {:.0}% as none.", (spread * 200.0).max(2.0))
            }
            Some(spread) if spread <= 0.1 && fewest >= 20 => {
                format!("Roughly. Read a difference under {:.0}% as none.", (spread * 200.0).max(5.0))
            }
            _ => {
                "No. Too few steady frames, or they do not agree. Run it again when the machine is quieter.".to_owned()
            }
        };
        let halves = spread.map_or_else(
            || "Half of the visits to some size kept no frames.".to_owned(),
            |spread| {
                format!("Half of the visits to each size agree with the other half within {:.1}%.", spread * 100.0)
            },
        );
        format!(
            "  {verdict} {halves}\n  The ruler, a fixed piece of work after every frame, took {:.2} ms at the speed the \
             GPU ran at most. {:.0}% of frames had the ruler within {:.0}% of that on both sides. The rest were \
             dropped.\n  Compare with another run only if its ruler agrees. Or use --without, which compares inside one \
             run.",
            self.ruler,
            kept as f64 / (kept + dropped).max(1) as f64 * 100.0,
            DRIFT * 100.0,
        )
    }
}

/// The middle of the largest group of times that are within [`DRIFT`] of one
/// another. The GPU runs at one of a few speeds, and the median of them all can
/// fall between two.
fn usual(mut times: Vec<f64>) -> Option<f64> {
    times.sort_by(f64::total_cmp);
    let near = |time: f64| {
        let start = times.partition_point(|other| *other < time * (1.0 - DRIFT));
        start..times.partition_point(|other| *other <= time * (1.0 + DRIFT))
    };
    let group = times.iter().map(|time| near(*time)).max_by_key(ExactSizeIterator::len)?;
    percentile(times[group].to_vec(), 0.5)
}

/// The value that `share` of the values are below.
fn percentile(mut values: Vec<f64>, share: f64) -> Option<f64> {
    values.sort_by(f64::total_cmp);
    let last = values.len().checked_sub(1)?;
    #[expect(clippy::cast_possible_truncation, clippy::cast_sign_loss, reason = "it is between 0 and `last`")]
    let index = (last as f64 * share).round() as usize;
    values.get(index).copied()
}

fn milliseconds(value: Option<f64>) -> String {
    value.map_or_else(|| "none".to_owned(), |value| format!("{value:.2}"))
}

/// How busy the machine was over the last minute.
fn load_average() -> String {
    std::process::Command::new("uptime")
        .output()
        .ok()
        .and_then(|output| String::from_utf8(output.stdout).ok())
        .and_then(|text| {
            let (_, loads) = text.split_once("load average")?;
            loads
                .split([' ', ','])
                .find(|word| word.starts_with(|first: char| first.is_ascii_digit()))
                .map(str::to_owned)
        })
        .unwrap_or_else(|| "unknown".to_owned())
}

#[cfg(test)]
mod tests {
    use std::path::Path;

    use leptoskit_game::leptoskit_3d::{Asset, ProceduralMaterial};
    use leptoskit_game::{GameRenderer3d, Transform3d};

    use super::*;

    /// `time` gives the renderer its scene by another road than the game does.
    /// Skipped where there is no GPU.
    #[test]
    fn it_times_the_picture_the_game_draws() {
        let (mut game, gpu) = match (GameRenderer3d::new(), Gpu::headless()) {
            (Ok(game), Ok(gpu)) => (game, gpu),
            (Err(error), _) => return println!("skipped: {error}"),
            (_, Err(error)) => return println!("skipped: {error}"),
        };
        let look = Look::parse(Path::new(""), stage::tests::LIGHT).expect("it is whole");
        let camera = Camera {
            eye: [2.0, 1.5, 3.0],
            target: [0.0; 3],
            fov_degrees: 40.0,
            target_image: None,
            cycles_image: None,
        };
        let block = |place| Placed {
            asset: Arc::new(Asset::box_mesh([1.0, 0.8, 1.2], ProceduralMaterial::new().roughness(0.4))),
            place,
            pose: None,
        };
        let models = [block(Transform3d::IDENTITY), block(Transform3d::from_xyz(0.3, 0.9, 0.1))];
        let mut timed = scene(&gpu, &look, &models, &camera).expect("it loads");

        for switches in [Switches::ALL, Part::Shadows.off(), Part::Post.off()] {
            let mut world = stage::world(&look, &models, &camera, switches).expect("the curve is known");
            let [x, y, z] = camera.target;
            let _ = world.spawn((Transform3d::from_xyz(x, y, z), stage::dim_lamp()));
            let expected = game.render_frame(&mut world, None, 160, 90).expect("it draws");

            switch(&mut timed, &look, switches).expect("the curve is known");
            timed.advance(0.0);
            let drawn = timed.render_to_rgba(160, 90).expect("it draws");
            assert!(drawn == expected, "{switches:?} draws another picture");
            assert!(drawn.as_chunks::<4>().0.iter().any(|pixel| pixel[..] != drawn[..4]), "{switches:?} draws nothing");
        }
    }

    #[test]
    fn the_usual_time_is_where_most_are() {
        assert_eq!(usual(vec![1.0, 1.01, 1.4, 1.41, 1.42, 9.0]), Some(1.41));
        assert_eq!(usual(Vec::new()), None);
        assert_eq!(percentile(vec![3.0, 1.0, 2.0], 0.5), Some(2.0));
        assert_eq!(percentile((0..=100).map(f64::from).collect(), 0.95), Some(95.0));
    }
}
