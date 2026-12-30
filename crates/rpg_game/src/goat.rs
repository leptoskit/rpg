//! The doe faces +X. Her four meshes have the same clips, including the fitted ridge poses.

use std::path::Path;
use std::sync::Arc;

use leptoskit_game::glam::{Quat, Vec3};
use leptoskit_game::leptoskit_3d::{Asset, Play};
use leptoskit_game::{Animation3d, Entity, Mesh3d, Parts3d, Transform3d, World};
use rpg_core::{Event, HERO, Heading, Pace};
use rpg_look::read_model;

use crate::camera::{Camera, turn_between};
use crate::ground::Ground;
use crate::map::Map;
use crate::people::{DAD, put, stand};
use crate::play::TICK;
use crate::rules::Rules;

pub(crate) const GOAT: &str = "goat";
const FOLDER: &str = "goat-real/shipping-3";

pub(crate) struct Goat {
    entity: Entity,
    levels: Vec<Arc<Asset>>,
    level: usize,
    pub(crate) head: Option<Vec3>,
    yard: f32,
    yaw: f32,
    glance: Quat,
    clip: &'static str,
    elapsed: f32,
    pulling: bool,
    waiting: bool,
}

impl Goat {
    pub(crate) fn new(world: &mut World, art: &Path, yard: f32) -> Result<Self, String> {
        let mut levels = Vec::new();
        for level in 0..4 {
            let file = art.join(FOLDER).join(format!("village_doe_lod{level}.bc7.glb"));
            let model = read_model(&file)?;
            for clip in [
                "idle",
                "trot",
                "walk",
                "run",
                "chew",
                "trot_chew",
                "ridge",
                "roof_walk",
                "roof_trot",
                "bleat",
                "roof_brace",
            ] {
                if model.clip_duration(clip).is_none() {
                    return Err(format!("{}: missing {clip}", file.display()));
                }
            }
            levels.push(model);
        }
        let entity = world.spawn((
            Transform3d::IDENTITY,
            Mesh3d::new(Arc::clone(&levels[3])),
            Animation3d(Play::new("idle")),
            Parts3d::default(),
        ));
        Ok(Self {
            entity,
            levels,
            level: 3,
            head: None,
            yard,
            yaw: f32::NAN,
            glance: Quat::IDENTITY,
            clip: "idle",
            elapsed: 0.0,
            pulling: false,
            waiting: false,
        })
    }

    pub(crate) fn follow(
        &mut self,
        world: &mut World,
        rules: &Rules,
        events: &[Event],
        map: &Map,
        ground: &Ground,
        (camera, fov): (&Camera, f32),
    ) {
        let state = &rules.scenario.state;
        let Some(doe) = state.cast.get(GOAT) else { return };
        let Some(edge) = state.locate(&rules.content, "roof_edge") else { return };
        let roof = doe.at.z >= edge.z - 0.001;
        // The route behind Home rises a full storey. The climb clip covers only a single 30 cm ledge.
        self.waiting |= !roof && doe.at.z > 0.0;
        if self.waiting {
            let feet = world.get_component::<Transform3d>(self.entity).expect("doe").translation;
            let ridge = map.point(doe.at) + Vec3::Y * self.yard;
            let aspect = world.get::<leptoskit_game::RenderStats>().map_or(2.4, |stats| {
                let (w, h) = stats.picture;
                #[expect(clippy::cast_precision_loss, reason = "window dimensions")]
                let ratio = w as f32 / h.max(1) as f32;
                ratio.max(2.4)
            });
            if !roof || !out_of_view(camera, fov, aspect, feet, ridge) {
                if self.head.is_none() {
                    let Some(back) = state.locate(&rules.content, "behind_home") else { return };
                    let at = stand(map, ground, back, f32::NAN, TICK);
                    put(world, self.entity, Transform3d::from_translation(at));
                    self.head = Some(at + Vec3::Y * 0.5);
                }
                if self.clip != "idle" {
                    self.clip = "idle";
                    self.elapsed = 0.0;
                    put(world, self.entity, Animation3d(Play::new("idle").fade(0.2)));
                }
                return;
            }
            self.waiting = false;
            self.yaw = f32::NAN;
        }
        let pace = doe.going.as_ref().map(|g| g.pace);
        let at_edge = roof && doe.at.distance(edge) <= 0.2;
        // An order may keep her eyes on the trees while her feet follow the ridge.
        let way = match doe.going.as_ref().map(|going| &going.heading) {
            _ if at_edge => rpg_core::Vec3::new(0.0, -1.0, 0.0),
            Some(Heading::Toward(id)) => {
                state.locate(&rules.content, id).and_then(|to| doe.at.direction_to(to)).unwrap_or(doe.facing)
            }
            _ => doe.facing,
        };
        let ahead = map.direction(way).with_y(0.0).normalize_or_zero();
        let yaw = (-ahead.z).atan2(ahead.x);
        self.yaw = if self.yaw.is_finite() { self.yaw + turn_between(self.yaw, yaw) * 0.25 } else { yaw };
        let rotation = Quat::from_rotation_y(self.yaw);
        let at = if roof {
            // The left hooves stand on the pole and the right pair roll down its side.
            // The call comes 20 cm before the rules stop her. Spread that last
            // step over the approach so she is planted for the first frame of the bleat.
            let to_edge = map.point(edge) - map.point(doe.at);
            let left = to_edge.length();
            let travel = ((left - 0.2) / 2.8).clamp(0.0, 1.0);
            let pole = map.point(doe.at) + to_edge.normalize_or_zero() * left.min(0.2 * (1.0 - travel));
            pole + Vec3::Y * (self.yard - 0.064) + rotation * Vec3::Z * 0.017
        } else {
            stand(map, ground, doe.at, f32::NAN, TICK)
        };
        put(world, self.entity, Transform3d { translation: at, rotation, ..Transform3d::IDENTITY });
        let head = at + rotation * Vec3::new(0.4, 0.5, 0.0);
        self.head = Some(head);

        let boy = state.cast.get(HERO).filter(|boy| boy.at.distance(doe.at) < 10.0);
        let glance = if let Some(boy) = boy.filter(|_| pace.is_none()) {
            let target = stand(map, ground, boy.at, f32::NAN, TICK) + Vec3::Y * 1.15;
            let to = rotation.inverse() * (target - head);
            // The ridge clip already looks down. Add just the sideways turn towards the boy.
            let turn = (-to.z).atan2(to.x).clamp(-0.85, 0.85);
            Quat::from_rotation_y(turn)
        } else {
            Quat::IDENTITY
        };
        self.glance = self.glance.slerp(glance, 0.09);
        if let Some(parts) = world.get_component_mut::<Parts3d>(self.entity) {
            parts.part("neck").rotation = self.glance;
        }

        let bleat = events
            .iter()
            .any(|e| matches!(e, Event::Heard { from, sound } if from == GOAT && sound.starts_with("a bleat")));
        let pulling = at_edge
            && state.cast.get(DAD).is_some_and(|dad| {
                dad.order.as_ref().and_then(|order| order.look.as_deref()) == Some(GOAT)
                    && state.distance(&rules.content, DAD, "under_the_roof").is_some_and(|d| d < 0.6)
            });
        let brace = pulling && !self.pulling;
        self.pulling = pulling;
        let chewing = state.things.get("fallen_leaf").and_then(|thing| thing.is.as_deref()) == Some("eaten")
            || state.in_hand(GOAT).is_some();
        let duration = self.levels[self.level].clip_duration(self.clip).expect("validated goat clip");
        let playing = matches!(self.clip, "bleat" | "roof_brace") && self.elapsed < duration;
        // The rules supply metres per second. Each in-place gait has its own stride.
        let rate = |pace: Pace, stride: f32| {
            #[expect(clippy::cast_possible_truncation, reason = "metres per second")]
            let speed = rules.content.cast[GOAT].speed(pace) as f32;
            speed / stride
        };
        let (clip, speed) = match (roof, pace) {
            (true, _) if bleat => ("bleat", 1.0),
            (true, _) if brace => ("roof_brace", 1.0),
            (true, _) if playing => (self.clip, 1.0),
            (true, Some(Pace::Walk)) => ("roof_walk", rate(Pace::Walk, 0.383)),
            (true, Some(pace)) => ("roof_trot", rate(pace, 0.861_667)),
            (true, None) => ("ridge", 1.0),
            (false, Some(Pace::Walk)) => ("walk", rate(Pace::Walk, 0.552_632)),
            (false, Some(Pace::Run)) => ("run", rate(Pace::Run, 2.04)),
            (false, Some(Pace::Trot)) if chewing => ("trot_chew", rate(Pace::Trot, 1.141_667)),
            (false, Some(Pace::Trot)) => ("trot", rate(Pace::Trot, 1.141_667)),
            (false, None) if chewing => ("chew", 1.0),
            (false, None) => ("idle", 1.0),
        };
        let level = [2.0, 6.0, 20.0].partition_point(|limit| *limit <= camera.eye.distance(at));
        if level != self.level || clip != self.clip {
            if clip != self.clip {
                self.elapsed = 0.0;
            }
            if level != self.level {
                if let Some(mesh) = world.get_component_mut::<Mesh3d>(self.entity) {
                    mesh.asset = Arc::clone(&self.levels[level]);
                }
                self.level = level;
            }
            let play = Play::new(clip).speed(speed).phase((self.elapsed / duration).fract()).fade(0.14);
            let play = if matches!(clip, "bleat" | "roof_brace") { play.once() } else { play };
            put(world, self.entity, Animation3d(play));
            self.clip = clip;
        }
        self.elapsed += TICK * speed;
    }

    /// World transform of the doe's `leaf` mouth socket (child of `jaw`) at the current clip time.
    pub(crate) fn leaf_socket(&self, world: &World) -> Option<Transform3d> {
        let root = world.get_component::<Transform3d>(self.entity)?;
        let asset = &self.levels[0];
        let mut pose = asset.clip_pose(self.clip, self.elapsed)?;
        let parts: Vec<_> = asset.parts().collect();
        if let Some(neck) = parts.iter().position(|part| part.name == "neck") {
            pose[neck].rotation = (pose[neck].rotation * self.glance).normalize();
        }
        let leaf = parts.iter().position(|part| part.name == "leaf")?;
        let local = std::iter::successors(Some(leaf), |&index| parts[index].parent)
            .fold(leptoskit_game::glam::Mat4::IDENTITY, |acc, index| pose[index].to_matrix() * acc);
        let (_, rotation, translation) = (root.to_matrix() * local).to_scale_rotation_translation();
        Some(Transform3d { translation, rotation, ..Transform3d::IDENTITY })
    }
}

// Keep the whole transfer outside one plane of the picture, including
// the interpolated frame between the two positions. Allow for head and tail.
fn out_of_view(camera: &Camera, fov: f32, aspect: f32, feet: Vec3, ridge: Vec3) -> bool {
    let half = (fov * 0.5).tan();
    let side = half * aspect;
    let ends = [feet, ridge].map(|point| camera.rotation().inverse() * (point + Vec3::Y * 0.35 - camera.eye));
    [
        Vec3::Z,
        Vec3::new(1.0, 0.0, side),
        Vec3::new(-1.0, 0.0, side),
        Vec3::new(0.0, 1.0, half),
        Vec3::new(0.0, -1.0, half),
    ]
    .into_iter()
    .any(|plane| ends.iter().all(|point| plane.dot(*point) > 0.9 * plane.length()))
}
