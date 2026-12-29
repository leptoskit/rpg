//! The camera behind the boy: low, close and smooth, and never inside anything.

use leptoskit_game::glam::{EulerRot, Quat, Vec2, Vec3};

use crate::ground::Ground;

/// As high as the boy's ear, over his right shoulder, looking a little down: he is
/// in the left third, and what he looks at is beside him and not behind him.
const EAR: f32 = 1.15;
const PITCH: f32 = -0.07;
const BEHIND: f32 = 2.7;
const ASIDE: f32 = 0.6;

/// How far back it steps for somebody who speaks, and how much wider it then sees.
const FURTHEST: f32 = 4.4;
const WIDEST: f32 = 1.2;

/// How much of the picture's half their head has to be inside, across and up. The rest is for the words.
const INSIDE: Vec2 = Vec2::new(0.9, 0.84);

/// Half the picture's height at a metre, and how much wider than high it is. Near enough for any window.
const LENS: f32 = 0.366;
const ASPECT: f32 = 16.0 / 9.0;

/// How quickly it comes after him as he sets off. Slow enough that he gets a little ahead.
const TRAILS: f32 = 5.0;

/// How high the middle of the picture is over his feet, for the camera to be at his ear.
const PIVOT: f32 = EAR + BEHIND * PITCH;

/// How far up and down it looks, in radians. Any lower and it is under the ground.
const LOWEST: f32 = -1.2;
const HIGHEST: f32 = 0.6;

/// How close it comes to anything, in metres. The engine draws nothing nearer than 0.1.
const CLEAR: f32 = 0.22;

/// How far from the middle of somebody the camera keeps, in metres.
const ELBOWS: f32 = 0.5;

/// How long after the player last turned it before it goes back behind him, in seconds.
const PATIENCE: f32 = 1.5;

/// How quickly it goes back there. A higher number is quicker.
const SWING: f32 = 1.7;

/// How fast it flies when it is free, in metres a second. Running is four times that.
const FLY: f32 = 2.0;

/// Where he is and what he is up to, for the camera to follow.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Subject {
    pub(crate) at: Vec3,
    /// The way he faces, level.
    pub(crate) facing: Vec3,
    /// Whether to go round behind him by itself.
    pub(crate) leads: bool,
    /// The top of the head of somebody who is talking with him, to be kept in the picture.
    pub(crate) partner: Option<Vec3>,
}

#[derive(Debug)]
pub(crate) struct Camera {
    /// Turned left from the model's far side, and up from level, in radians.
    yaw: f32,
    pitch: f32,
    /// How fast it is swinging round by itself.
    swing: f32,
    /// What it turns about, a little behind where he is.
    pivot: Vec3,
    distance: f32,
    /// How far it is to the right of him. Less when a post is there.
    aside: f32,
    /// How much wider than its own the lens is.
    pub(crate) wide: f32,
    /// Seconds since the player turned it.
    since: f32,
    pub(crate) eye: Vec3,
    /// Whether it has left him.
    pub(crate) is_free: bool,
}

impl Camera {
    pub(crate) fn new(subject: Subject) -> Self {
        let mut camera = Self {
            yaw: yaw_of(subject.facing),
            pitch: PITCH,
            swing: 0.0,
            pivot: subject.at + Vec3::Y * PIVOT,
            distance: BEHIND,
            aside: ASIDE,
            wide: 1.0,
            since: PATIENCE,
            eye: Vec3::ZERO,
            is_free: false,
        };
        camera.eye = camera.shoulder() - camera.ahead() * BEHIND;
        camera
    }

    /// What is in the middle of the picture, beside him.
    fn shoulder(&self) -> Vec3 {
        self.pivot + self.rotation() * Vec3::X * self.aside
    }

    pub(crate) fn rotation(&self) -> Quat {
        Quat::from_euler(EulerRot::YXZ, self.yaw, self.pitch, 0.0)
    }

    /// The way it looks.
    pub(crate) fn ahead(&self) -> Vec3 {
        self.rotation() * Vec3::NEG_Z
    }

    /// Turns right and ahead on the player's side of the screen into a level direction in the model.
    pub(crate) fn level(&self, way: Vec2) -> Vec3 {
        Quat::from_rotation_y(self.yaw) * Vec3::new(way.x, 0.0, -way.y)
    }

    /// Whether the player is turning it now.
    pub(crate) fn is_turning(&self) -> bool {
        self.since < 0.1
    }

    /// How far behind him it is. It comes close when his back is to something.
    pub(crate) fn distance(&self) -> f32 {
        self.distance
    }

    /// Turns by hand, left and up.
    pub(crate) fn turn(&mut self, by: Vec2, seconds: f32) {
        self.since = if by.length() > 1e-4 { 0.0 } else { self.since + seconds };
        self.yaw += by.x;
        self.pitch = (self.pitch + by.y).clamp(LOWEST, HIGHEST);
    }

    /// Follows him for one step.
    pub(crate) fn follow(&mut self, subject: Subject, ground: &Ground, others: &[Vec3], seconds: f32) {
        self.swing_behind(subject, ground, seconds);
        let pivot = subject.at + Vec3::Y * PIVOT;
        self.pivot = pivot + (self.pivot - pivot) * (-TRAILS * seconds).exp();

        // He was put somewhere else.
        if self.pivot.distance(pivot) > 1.0 {
            self.pivot = pivot;
        }

        let ease = |from: f32, to: f32, rate: f32| to + (from - to) * (-rate * seconds).exp();
        let right = self.rotation() * Vec3::X;
        let beside = ground.blocked(self.pivot, self.pivot + right * (ASIDE + CLEAR)).unwrap_or(ASIDE + CLEAR);
        let beside = (beside - CLEAR).max(0.0);
        // Less of it from near, or he would be out of the picture.
        let aside = beside.min(ASIDE * (self.distance / BEHIND).min(1.0));
        self.aside = ease(self.aside, aside, 6.0).min(beside);

        let (back, wide) = subject.partner.map_or((BEHIND, 1.0), |head| self.fit(head));
        self.wide = ease(self.wide, wide, 2.0);

        // In at once, so that it is never inside anything, and out again gently.
        let room = room(ground, others, self.shoulder(), self.rotation());
        let back = self.in_front(ground, room.min(back));
        self.distance = ease(self.distance, back, if back < self.distance { 5.0 } else { 2.5 }).min(room);
        self.eye = self.shoulder() - self.ahead() * self.distance;

        if let Some(floor) = ground.height(self.eye) {
            self.eye.y = self.eye.y.max(floor + CLEAR);
        }
    }

    /// How far back it can be without a post between it and him. Never so near that there is only his ear to see.
    fn in_front(&self, ground: &Ground, back: f32) -> f32 {
        const NEAR: f32 = 0.9;
        let eye = self.shoulder() - self.ahead() * back;
        let part = ground.blocked(self.pivot, eye).map(|far| (far - CLEAR) / self.pivot.distance(eye));
        part.map_or(back, |part| (back * part).max(NEAR.min(back)))
    }

    /// How far back, and how wide, to have all of a head in the picture.
    fn fit(&self, head: Vec3) -> (f32, f32) {
        const STEP: f32 = 0.1;
        let from = self.rotation().inverse() * (head - self.shoulder());
        // Behind the camera there is no picture to be in.
        if from.z > FURTHEST - 0.5 {
            return (BEHIND, 1.0);
        }

        let is_inside = |back: f32, wide: f32| {
            let half = (back - from.z) * LENS * wide;
            half > 0.0 && from.x.abs() < half * ASPECT * INSIDE.x && from.y < half * INSIDE.y
        };
        let mut back = BEHIND;

        while back < FURTHEST && !is_inside(back, 1.0) {
            back += STEP;
        }

        (back, if is_inside(back, 1.0) { 1.0 } else { WIDEST })
    }

    /// Swings round behind him like a weight on a spring, without going past.
    fn swing_behind(&mut self, subject: Subject, ground: &Ground, seconds: f32) {
        if !subject.leads || self.since < PATIENCE {
            self.swing = 0.0;
            return;
        }

        let mut left = turn_between(self.yaw, yaw_of(subject.facing));

        // Somebody who talks with him pulls it part of the way round to them.
        if let Some(partner) = subject.partner {
            let to = turn_between(yaw_of(subject.facing), yaw_of(partner - subject.at));
            left += (to * 0.5).clamp(-0.9, 0.9);
        }

        left += self.way_round(ground, self.yaw + left);
        self.swing += (SWING * SWING * left - 2.0 * SWING * self.swing) * seconds;
        self.yaw += self.swing * seconds;
        self.pitch += (PITCH - self.pitch) * (1.0 - (-SWING * seconds).exp());
    }

    /// How much further to turn for there to be room behind him: nothing, unless he has his back to a post.
    fn way_round(&self, ground: &Ground, yaw: f32) -> f32 {
        const ENOUGH: f32 = 1.1;
        let has_room = |turn: &f32| {
            let rotation = Quat::from_euler(EulerRot::YXZ, yaw + turn, PITCH, 0.0);
            // It goes from behind him to beside him as it gets further away, so all of that has to be free. A post is narrow.
            let mut asides = [0.0, 0.25, 0.5, 0.75, 1.0].into_iter().map(|part| rotation * Vec3::X * ASIDE * part);
            asides.all(|aside| room(ground, &[], self.pivot + aside, rotation) > ENOUGH)
        };
        [0.0, 0.4, -0.4, 0.8, -0.8, 1.2, -1.2, 1.6, -1.6].into_iter().find(has_room).unwrap_or(0.0)
    }

    /// Flies where it looks.
    pub(crate) fn fly(&mut self, way: Vec2, up: f32, fast: bool, seconds: f32) {
        let speed = if fast { FLY * 4.0 } else { FLY };
        self.eye += (self.rotation() * Vec3::new(way.x, 0.0, -way.y) + Vec3::Y * up) * speed * seconds;
    }
}

/// How far back it can be from `pivot`. Looks along a few lines, because a post is narrower than what the camera sees.
fn room(ground: &Ground, others: &[Vec3], pivot: Vec3, rotation: Quat) -> f32 {
    let aside = [Vec3::ZERO, Vec3::X, Vec3::NEG_X, Vec3::Y, Vec3::NEG_Y];
    let nearest = aside.into_iter().filter_map(|aside| {
        let to = pivot + rotation * (Vec3::Z * (FURTHEST + CLEAR) + aside * CLEAR * 0.7);
        ground.blocked(pivot, to)
    });
    let back = rotation * Vec3::Z;
    let people = others.iter().filter_map(|person| meets(*person, pivot, back));
    (nearest.chain(people).fold(FURTHEST + CLEAR, f32::min) - CLEAR).max(0.0)
}

/// How far along `way` somebody standing there gets in the way. Nobody does who is beside `from` already.
fn meets(person: Vec3, from: Vec3, way: Vec3) -> Option<f32> {
    let to = (person - from).with_y(0.0);
    let level = way.with_y(0.0);
    let (flat, way) = (level.length().max(1e-3), level.normalize_or_zero());
    let (ahead, aside) = (to.dot(way), to.cross(way).length());
    (to.length() > ELBOWS && ahead > 0.0 && aside < ELBOWS)
        .then(|| (ahead - (ELBOWS * ELBOWS - aside * aside).sqrt()) / flat)
}

/// How far left of the model's far side a direction is.
pub(crate) fn yaw_of(direction: Vec3) -> f32 {
    (-direction.x).atan2(-direction.z)
}

/// The short way round from one to the other.
pub(crate) fn turn_between(from: f32, to: f32) -> f32 {
    let turn = (to - from).rem_euclid(std::f32::consts::TAU);
    if turn > std::f32::consts::PI { turn - std::f32::consts::TAU } else { turn }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::play::tests::yard;

    const STEP: f32 = 1.0 / 60.0;

    fn at(at: Vec3, facing: Vec3) -> Subject {
        Subject { at, facing, leads: true, partner: None }
    }

    #[test]
    fn he_is_in_the_left_third() {
        let camera = Camera::new(at(Vec3::ZERO, Vec3::NEG_Z));
        assert!((camera.eye.y - EAR).abs() < 0.01, "{}", camera.eye);
        let boy = camera.rotation().inverse() * (Vec3::Y - camera.eye);
        let across = 0.5 + boy.x / (-boy.z * LENS * ASPECT) / 2.0;
        assert!((across - 1.0 / 3.0).abs() < 0.02, "{across}");
    }

    #[test]
    fn it_swings_round_behind_him_and_no_further() {
        let ground = yard(None);
        let mut camera = Camera::new(at(Vec3::ZERO, Vec3::NEG_Z));
        let mut before = camera.yaw;

        for _ in 0..600 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(at(Vec3::ZERO, Vec3::X), &ground, &[], STEP);
            assert!(camera.yaw <= before + 1e-6, "it goes one way");
            before = camera.yaw;
        }

        assert!((camera.yaw - yaw_of(Vec3::X)).abs() < 0.01, "{}", camera.yaw);
    }

    #[test]
    fn a_hand_on_it_wins() {
        let ground = yard(None);
        let mut camera = Camera::new(at(Vec3::ZERO, Vec3::NEG_Z));
        camera.turn(Vec2::new(1.0, 0.0), STEP);
        camera.follow(at(Vec3::ZERO, Vec3::NEG_Z), &ground, &[], STEP);
        assert_eq!(camera.yaw, 1.0);
    }

    #[test]
    fn it_stays_out_of_a_wall_and_the_ground() {
        // A wall across what is behind him, a metre and a half away.
        let ground = yard(Some(Vec3::new(0.0, 1.0, 1.5)));

        for pitch in [-1.2_f32, -0.6, 0.0, 0.6] {
            let mut camera = Camera::new(at(Vec3::ZERO, Vec3::NEG_Z));
            camera.turn(Vec2::new(0.0, pitch - PITCH), STEP);
            camera.follow(Subject { leads: false, ..at(Vec3::ZERO, Vec3::NEG_Z) }, &ground, &[], STEP);
            assert!(camera.eye.y > 0.2, "{pitch}: {}", camera.eye);
            // Over it is fine. Through it is not.
            assert!(camera.eye.z < 1.4 || camera.eye.y > 2.0, "{pitch}: {}", camera.eye);
        }
    }

    #[test]
    fn it_goes_round_a_wall_at_his_back() {
        // The wall ends half a metre to the right of him.
        let ground = yard(Some(Vec3::new(-4.0, 1.0, 0.6)));
        let subject = at(Vec3::ZERO, Vec3::NEG_Z);
        let mut camera = Camera::new(subject);

        for _ in 0..600 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(subject, &ground, &[], STEP);
        }

        assert!(camera.distance > 1.4 && camera.yaw > 0.3, "{} at {}", camera.distance, camera.yaw);
    }

    #[test]
    fn he_stays_in_the_picture_from_near() {
        let ground = yard(Some(Vec3::new(0.0, 1.0, 1.2)));
        let subject = Subject { leads: false, ..at(Vec3::ZERO, Vec3::NEG_Z) };
        let mut camera = Camera::new(subject);
        (0..300).for_each(|_| camera.follow(subject, &ground, &[], STEP));
        let boy = camera.rotation().inverse() * (Vec3::Y - camera.eye);
        assert!(camera.distance < 1.1, "{}", camera.distance);
        assert!((boy.x / (-boy.z * LENS * ASPECT)).abs() < 0.6, "{boy}");
    }

    #[test]
    fn it_steps_back_for_the_head_of_somebody_who_speaks() {
        let ground = yard(None);
        let head = Vec3::new(0.7, 1.85, 0.2);
        let subject = Subject { partner: Some(head), leads: false, ..at(Vec3::ZERO, Vec3::NEG_Z) };
        let mut camera = Camera::new(subject);

        for _ in 0..300 {
            camera.follow(subject, &ground, &[head.with_y(0.0)], STEP);
        }

        let seen = camera.rotation().inverse() * (head - camera.eye);
        let half = -seen.z * LENS * camera.wide;
        assert!(seen.y < half && seen.x.abs() < half * ASPECT, "{seen} in {half}");
        assert!(camera.distance > BEHIND + 0.2, "{}", camera.distance);
    }

    #[test]
    fn it_stays_out_of_people() {
        let ground = yard(None);
        let mut camera = Camera::new(at(Vec3::ZERO, Vec3::NEG_Z));
        let dad = Vec3::new(0.2, 0.0, 2.6);
        camera.follow(at(Vec3::ZERO, Vec3::NEG_Z), &ground, &[dad], STEP);
        assert!(camera.eye.with_y(0.0).distance(dad) >= ELBOWS, "{}", camera.eye);
        // Beside the boy he is in the picture, and not in the way of it.
        assert_eq!(meets(Vec3::new(0.4, 0.0, 0.0), Vec3::ZERO, Vec3::Z), None);
    }

    #[test]
    fn the_short_way_round_is_never_more_than_half() {
        assert!((turn_between(3.0, -3.0) - 0.283).abs() < 1e-3);
        assert!((turn_between(-3.0, 3.0) + 0.283).abs() < 1e-3);
    }
}
