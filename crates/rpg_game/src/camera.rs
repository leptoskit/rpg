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

/// With less behind him than this, in metres, it looks for a better place.
const ENOUGH: f32 = 1.1;

/// How quickly it comes after him as he sets off. Slow enough that he gets a little ahead.
const TRAILS: f32 = 5.0;

/// How long before he is somewhere it makes room for him there, in seconds.
const AHEAD: f32 = 0.4;

/// How high the middle of the picture is over his feet, for the camera to be at his ear.
const PIVOT: f32 = EAR + BEHIND * PITCH;

/// A post with nothing beside it can pass between them. It doesn't make the camera come nearer than this, in metres.
const PAST: f32 = 2.2;

/// How far down it looks at what he bends for, in radians.
const DOWN: f32 = -0.6;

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

/// How often it looks for a better place, in steps.
const LOOKS: u8 = 6;

/// How far ahead of his walk it looks for posts, in seconds.
const FORESEES: f32 = 0.7;

/// Half of how wide a face is, and how far a chest is below the top of the head, in metres.
const FACE: f32 = 0.12;
const CHEST: f32 = 0.5;

/// How much each quarter of somebody that is hidden behind a post counts against a place, in radians that it would rather
/// turn.
const HIDDEN: f32 = 0.3;

/// How much each metre that it would have to be nearer to him counts against a place, in the same.
const TIGHT: f32 = 0.8;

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
    /// The top of the head of somebody near him, whether they talk or not. It keeps posts from hiding them, so that it
    /// is in its place before a talk begins.
    pub(crate) near: Option<Vec3>,
    /// The work he is watching. Leave room for the hands as well as the face.
    pub(crate) work: Option<Vec3>,
    /// What he bends down for. It looks down far enough to see it.
    pub(crate) low: Option<Vec3>,
    /// A target above him that he has chosen to look at.
    pub(crate) high: Option<Vec3>,
}

#[derive(Debug)]
pub(crate) struct Camera {
    /// Turned left from the model's far side, and up from level, in radians.
    yaw: f32,
    pitch: f32,
    /// How fast it is swinging round by itself.
    swing: f32,
    /// How far from behind him it wants to be, and for how many more steps it doesn't ask again.
    round: f32,
    settled: u8,
    /// What it turns about, a little behind where he is.
    pivot: Vec3,
    /// How fast it goes after him, in metres a second.
    pace: Vec3,
    /// How far behind him it is. How far to the side goes with it, so that he stays where he is in the picture.
    distance: f32,
    /// Which shoulder it looks over: 1 is his right one, and -1 his left.
    side: f32,
    /// Where it is on its way from one to the other.
    aside: f32,
    /// Seconds since there was no room on his right.
    room_for: f32,
    /// Seconds since it had to come closer.
    in_for: f32,
    /// How long a narrow obstacle has stayed across his face.
    obscured: f32,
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
            round: 0.0,
            settled: 0,
            pivot: subject.at + Vec3::Y * PIVOT,
            pace: Vec3::ZERO,
            distance: BEHIND,
            side: 1.0,
            aside: 1.0,
            room_for: 0.0,
            in_for: 0.0,
            obscured: 0.0,
            wide: 1.0,
            since: PATIENCE,
            eye: Vec3::ZERO,
            is_free: false,
        };
        camera.eye = camera.pivot + camera.rotation() * line(1.0) * BEHIND;
        camera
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
        self.swing_behind(subject, ground, others, seconds);
        let pivot = subject.at + Vec3::Y * PIVOT;
        self.pace += ((pivot - self.pivot) * TRAILS - self.pace) * (1.0 - (-TRAILS * seconds).exp());
        self.pivot = pivot + (self.pivot - pivot) * (-TRAILS * seconds).exp();

        // He was put somewhere else.
        if self.pivot.distance(pivot) > 1.0 {
            (self.pivot, self.pace) = (pivot, Vec3::ZERO);
        }

        let ease = |from: f32, to: f32, rate: f32| to + (from - to) * (-rate * seconds).exp();
        let rotation = self.rotation();
        // It comes a little after him, through posts that he walks round. There is no room to be seen from inside one.
        let from = if ground.blocked(pivot, self.pivot).is_some() { pivot } else { self.pivot };
        let room = |side: f32| room(ground, others, from, rotation, side);
        self.room_for = if room(1.0) > ENOUGH { self.room_for + seconds } else { 0.0 };

        // Over the other shoulder if there is something at this one, and back once that has been gone for a while.
        if self.side > 0.0 && self.room_for == 0.0 && room(-1.0) > ENOUGH {
            self.side = -1.0;
        } else if self.side < 0.0 && (self.room_for > PATIENCE || room(-1.0) < ENOUGH && self.room_for > 0.0) {
            self.side = 1.0;
        }

        self.aside = ease(self.aside, self.side, 5.0);
        let (back, wide) = subject.partner.map_or((BEHIND, 1.0), |head| self.fit(head));
        self.wide = ease(self.wide, wide, 2.0);

        let free = room(self.aside);
        // Where he will be in a moment. A post that is about to come between them is worth moving for now.
        let ahead = pivot + self.pace.with_y(0.0) * AHEAD;
        let soon = self::room(ground, others, ahead, rotation, self.aside);
        // What is as narrow as a post can go by between it and him. Behind a wall it is never.
        let beside = [-1.0, 1.0].into_iter().any(|side| room(self.aside + side) > free + 0.5);
        let is_post = passes(ground, from, rotation, self.aside, free);
        let is_narrow = beside || is_post;
        // Give a passing post a moment. A post beside the lens fills the picture
        // sooner, so start coming in as soon as it lies on the predicted path.
        let centre = from + rotation * line(self.aside) * back;
        self.obscured =
            if is_narrow && ground.blocked(pivot, centre).is_some() { self.obscured + seconds } else { 0.0 };
        let may_pass = self.obscured < 0.18;
        let free_for =
            |room: f32, is_post: bool| if is_post && may_pass && room < back - 0.7 { room.max(PAST) } else { room };
        let near = free_for(free, is_post).min(free_for(soon, passes(ground, ahead, rotation, self.aside, soon)));
        let target = self.clear_view(ground, others, near.min(back));
        self.in_for = if target < self.distance - 0.02 { 0.0 } else { self.in_for + seconds };
        // Out again only once whatever it was has gone by, or it would go in and out along a row of posts.
        let waits = self.in_for < PATIENCE / 2.0 && self.distance > ENOUGH;
        let rate = if target < self.distance {
            6.0
        } else if waits {
            0.0
        } else {
            2.5
        };
        let distance = ease(self.distance, target, rate);
        let eye = self.pivot + rotation * line(self.aside) * distance;
        let is_in_somebody = others.iter().any(|person| (*person - eye).with_y(0.0).length() < ELBOWS);
        let is_past_it = may_pass && is_narrow && !is_in_somebody && distance > free + 0.7;
        self.distance = if is_past_it { distance } else { distance.min(free) };
        self.eye = self.pivot + rotation * line(self.aside) * self.distance;

        if let Some(floor) = ground.height(self.eye) {
            self.eye.y = self.eye.y.max(floor + CLEAR);
        }
    }

    /// Nearer if there would be a net or somebody right in front of it. From further away they are only in the picture.
    fn clear_view(&self, ground: &Ground, others: &[Vec3], back: f32) -> f32 {
        const STEP: f32 = 0.25;
        const NEAREST: f32 = 0.8;
        let rotation = self.rotation();
        let mut near = back;

        while near > NEAREST && is_filled(ground, others, self.pivot, rotation, line(self.aside) * near) {
            near -= STEP;
        }

        // It is like that all the way to him. Then it may as well see all of him.
        if near > NEAREST { near } else { back }
    }

    /// How far back, and how wide, to have all of a head in the picture.
    fn fit(&self, head: Vec3) -> (f32, f32) {
        const STEP: f32 = 0.1;
        let from = self.rotation().inverse() * (head - self.pivot);
        // Behind the camera there is no picture to be in.
        if from.z > FURTHEST - 0.5 {
            return (BEHIND, 1.0);
        }

        let is_inside = |back: f32, wide: f32| {
            let half = (back - from.z) * LENS * wide;
            let across = from.x - line(self.side).x * back;
            half > 0.0 && across.abs() < half * ASPECT * INSIDE.x && from.y < half * INSIDE.y
        };
        let mut back = BEHIND;

        while back < FURTHEST && !is_inside(back, 1.0) {
            back += STEP;
        }

        (back, if is_inside(back, 1.0) { 1.0 } else { WIDEST })
    }

    /// Swings round behind him like a weight on a spring, without going past.
    fn swing_behind(&mut self, subject: Subject, ground: &Ground, others: &[Vec3], seconds: f32) {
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

        if self.settled == 0 {
            let soon = self.pivot + self.pace.with_y(0.0) * FORESEES;
            self.round = self.way_round((subject, soon), ground, others, self.yaw + left);
            self.settled = LOOKS;
        }

        self.settled -= 1;
        left += self.round;
        self.swing += (SWING * SWING * left - 2.0 * SWING * self.swing) * seconds;
        self.yaw += self.swing * seconds;
        // What he bends for is inside the lower half of the picture.
        let low = subject.low.map_or(PITCH, |low| {
            let to = low - self.eye;
            to.y.atan2(to.with_y(0.0).length()) + (LENS * self.wide * INSIDE.y).atan()
        });
        let pitch = subject.high.map_or_else(
            || low.clamp(DOWN, PITCH),
            |high| {
                let to = high - self.eye;
                (to.y.atan2(to.with_y(0.0).length()) - 0.12).clamp(PITCH, HIGHEST)
            },
        );
        self.pitch += (pitch - self.pitch) * (1.0 - (-SWING * 1.5 * seconds).exp());
    }

    /// How much further to turn for the best place: with room behind him, nothing right in front of it, whoever he talks
    /// with not hidden behind him, and no post before either of them or what he bends for. It looks a little ahead of his walk, and stays with
    /// what it chose before unless another place is clearly better.
    fn way_round(&self, (subject, soon): (Subject, Vec3), ground: &Ground, others: &[Vec3], yaw: f32) -> f32 {
        const TURNS: [f32; 17] =
            [0.0, 0.2, -0.2, 0.4, -0.4, 0.6, -0.6, 0.8, -0.8, 1.2, -1.2, 1.6, -1.6, 2.0, -2.0, 2.4, -2.4];
        // His back is not what there is to see while he bends for something.
        let (dear, talks) = if subject.low.is_some() { (0.4, 1.0) } else { (1.0, 4.0) };
        let cost = |turn: f32| {
            let rotation = Quat::from_euler(EulerRot::YXZ, yaw + turn, PITCH, 0.0);
            let room = |side: f32| room(ground, others, self.pivot, rotation, side);
            let here = room(self.side);
            let back = line(self.side) * here.min(BEHIND);
            let eye = self.pivot + rotation * back;
            let sees = |head: Vec3| {
                let seen = rotation.inverse() * (head - eye);
                // He is a third of the way to one edge. They have the middle, and the rest of the other half.
                seen.z < 0.0 && (0.0..INSIDE.x).contains(&(seen.x * self.side / (-seen.z * LENS * ASPECT)))
            };
            let no_room = match here > ENOUGH {
                true => 0.0,
                false if room(-self.side) > ENOUGH => 4.0,
                false => 9.0,
            };
            let filled = if is_filled(ground, others, self.pivot, rotation, back) { 4.0 } else { 0.0 };
            let unseen = subject.partner.is_some_and(|head| !sees(head))
                || subject.work.is_some_and(|hands| !sees(hands) || subject.near.is_some_and(|head| !sees(head)));
            let unseen = if unseen { talks } else { 0.0 };
            let across = rotation * Vec3::X * FACE;
            let hidden = |pivot: Vec3, head: Vec3| {
                let eye = pivot + rotation * back;
                let points = [head - Vec3::Y * FACE, head - Vec3::Y * FACE + across, head - Vec3::Y * FACE - across];
                let points = points.into_iter().chain([head - Vec3::Y * CHEST]);
                points.map(|point| if ground.blocked(eye, point).is_some() { HIDDEN } else { 0.0 }).sum::<f32>()
            };
            let faces = |pivot: Vec3| {
                let his = hidden(pivot, pivot + Vec3::Y * (EAR + FACE - PIVOT));
                his + subject.near.map_or(0.0, |head| hidden(pivot, head))
            };
            let tight = (BEHIND - here).max(0.0) * TIGHT;
            let low = subject.low.is_some_and(|low| ground.blocked(eye, low + Vec3::Y * FACE).is_some());
            let low = if low { HIDDEN * 4.0 } else { 0.0 };
            let bad = no_room + filled + unseen + tight + low;
            bad + faces(self.pivot) + faces(soon) + turn.abs() * dear + (turn - self.round).abs() * 0.5
        };
        let costs = TURNS.map(|turn| (turn, cost(turn)));
        costs.into_iter().min_by(|one, other| one.1.total_cmp(&other.1)).map_or(0.0, |(turn, _)| turn)
    }

    /// Stands at `eye` and looks at `at`, whatever is between them.
    pub(crate) fn look_from(&mut self, eye: Vec3, at: Vec3) {
        let way = at - eye;
        self.eye = eye;
        self.yaw = yaw_of(way);
        self.pitch = way.y.atan2(way.with_y(0.0).length());
    }

    /// Flies where it looks.
    pub(crate) fn fly(&mut self, way: Vec2, up: f32, fast: bool, seconds: f32) {
        let speed = if fast { FLY * 4.0 } else { FLY };
        self.eye += (self.rotation() * Vec3::new(way.x, 0.0, -way.y) + Vec3::Y * up) * speed * seconds;
    }
}

/// Where it is for each metre behind him, as it sees that: over a shoulder, which is 1 for the right one.
fn line(side: f32) -> Vec3 {
    Vec3::new(side * ASIDE / BEHIND, 0.0, 1.0)
}

/// How far back it can be from `pivot`. Looks along a few lines, because a post is narrower than what the camera sees.
fn room(ground: &Ground, others: &[Vec3], pivot: Vec3, rotation: Quat, side: f32) -> f32 {
    let around = [Vec3::ZERO, Vec3::X, Vec3::NEG_X, Vec3::Y, Vec3::NEG_Y];
    let way = line(side);
    let nearest = around.into_iter().filter_map(|around| {
        ground.blocked(pivot, pivot + rotation * (way * (FURTHEST + CLEAR) + around * CLEAR * 0.7))
    });
    let people = others.iter().filter_map(|person| meets(*person, pivot, rotation * way.normalize()));
    let nearest = nearest.chain(people).fold(f32::INFINITY, f32::min) / way.length();
    (nearest.min(FURTHEST + CLEAR) - CLEAR).max(0.0)
}

/// Whether what ends the room at `free` is only a post: past it on both sides, the camera would see him.
fn passes(ground: &Ground, pivot: Vec3, rotation: Quat, side: f32, free: f32) -> bool {
    const WIDE: f32 = 0.45;
    let way = rotation * line(side);
    free < BEHIND
        && [-WIDE, WIDE].into_iter().all(|aside| {
            let from = pivot + rotation * Vec3::X * aside;
            ground.blocked(from, from + way * BEHIND).is_none_or(|far| far / way.length() > free + CLEAR + 0.5)
        })
}

/// Whether a net or somebody would fill the picture from `back` behind him, as the camera sees that.
fn is_filled(ground: &Ground, others: &[Vec3], pivot: Vec3, rotation: Quat, back: Vec3) -> bool {
    const NET: f32 = 1.2;
    /// Any nearer and a man's head is out of the picture.
    const SOMEBODY: f32 = 2.0;
    /// What is this close to him is beside him, and not in front of him.
    const BESIDE: f32 = 0.35;
    // Most of the way to each edge of the picture.
    const LOOKS: [[f32; 2]; 4] = [[0.5, 0.0], [-0.5, 0.0], [0.0, 0.25], [0.0, -0.25]];
    let eye = pivot + rotation * back;
    let ahead = (rotation * Vec3::NEG_Z).with_y(0.0).normalize_or_zero();
    let is_close = |person: &Vec3| {
        let to = (*person - eye).with_y(0.0);
        to.length() < SOMEBODY && to.normalize_or_zero().dot(ahead) > 0.75
    };
    let clear = (back.length() - BESIDE).max(0.0);
    let to_him = eye + (pivot - eye).normalize_or_zero() * clear;
    others.iter().any(is_close)
        || ground.has_net(eye, to_him)
        || LOOKS.into_iter().any(|[across, up]| {
            let way = rotation * Vec3::new(across, up, -1.0).normalize();
            ground.has_net(eye, eye + way * clear.min(NET))
        })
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
    use crate::play::tests::{yard, yard_with};

    const STEP: f32 = 1.0 / 60.0;

    fn at(at: Vec3, facing: Vec3) -> Subject {
        Subject { at, facing, leads: true, partner: None, near: None, work: None, low: None, high: None }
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
    fn a_post_does_not_bring_it_closer() {
        // He walks past it, so that for a moment it is right between them, and even at his shoulder.
        let ground = yard_with(Some((Vec3::new(0.2, 1.0, 0.0), Vec3::new(0.16, 2.0, 0.16))));
        let walks = |z: f32| at(Vec3::new(0.0, 0.0, z), Vec3::NEG_Z);
        let mut camera = Camera::new(walks(2.0));

        for tick in 0_u16..240 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(walks(2.0 - f32::from(tick) * STEP * 1.4), &ground, &[], STEP);
            assert!(camera.distance > PAST - 0.1, "{} after {tick} ticks", camera.distance);
        }
    }

    #[test]
    fn it_moves_in_if_a_post_stays_in_the_way() {
        let ground = yard_with(Some((Vec3::new(0.35, 1.0, 1.6), Vec3::new(0.16, 2.0, 0.16))));
        let subject = Subject { leads: false, ..at(Vec3::ZERO, Vec3::NEG_Z) };
        let mut camera = Camera::new(subject);
        for _ in 0..60 {
            camera.follow(subject, &ground, &[], STEP);
        }
        assert!(camera.distance < 1.6);
        assert!(ground.blocked(Vec3::Y, camera.eye).is_none());
    }

    #[test]
    fn it_looks_down_at_what_he_bends_for() {
        // Close behind him there is a wall, so that it can't step back.
        let ground = yard(Some(Vec3::new(0.0, 1.0, 1.2)));
        let low = Vec3::new(0.0, 0.05, -0.3);
        let subject = Subject { low: Some(low), ..at(Vec3::ZERO, Vec3::NEG_Z) };
        let mut camera = Camera::new(subject);

        for _ in 0..600 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(subject, &ground, &[], STEP);
        }

        let seen = camera.rotation().inverse() * (low - camera.eye);
        let half = -seen.z * LENS * camera.wide;
        assert!(seen.z < 0.0 && seen.y.abs() < half && seen.x.abs() < half * ASPECT, "{seen} in {half}");
    }

    #[test]
    fn it_goes_to_the_other_shoulder_for_what_is_at_this_one() {
        // A wall that ends in the middle of his back.
        let ground = yard(Some(Vec3::new(4.55, 1.0, 1.0)));
        let subject = Subject { leads: false, ..at(Vec3::ZERO, Vec3::NEG_Z) };
        let mut camera = Camera::new(subject);
        (0..300).for_each(|_| camera.follow(subject, &ground, &[], STEP));
        assert!(camera.eye.x < -0.4 && camera.distance > 2.0, "{} from {}", camera.eye, camera.distance);

        let ground = yard(None);
        (0..300).for_each(|_| camera.follow(subject, &ground, &[], STEP));
        assert!(camera.eye.x > 0.4, "{}", camera.eye);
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
    fn he_does_not_hide_whoever_he_talks_with() {
        let ground = yard(None);
        // Straight ahead of him, and lower, as on a seat.
        let head = Vec3::new(-0.1, 1.4, -1.0);
        let subject = Subject { partner: Some(head), ..at(Vec3::ZERO, Vec3::NEG_Z) };
        let mut camera = Camera::new(subject);

        for _ in 0..600 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(subject, &ground, &[head.with_y(0.0)], STEP);
        }

        let across = |point: Vec3| {
            let seen = camera.rotation().inverse() * (point - camera.eye);
            seen.x / (-seen.z * LENS * ASPECT)
        };
        assert!(across(head) - across(Vec3::Y) > 0.3, "{} and {}", across(head), across(Vec3::Y));
    }

    #[test]
    fn he_can_watch_the_carving_without_hiding_the_hands_or_the_face() {
        let ground = yard(None);
        let head = Vec3::new(-0.20, 1.40, -1.50);
        let hands = Vec3::new(-0.18, 0.72, -1.0);
        let subject = Subject { near: Some(head), work: Some(hands), ..at(Vec3::ZERO, Vec3::NEG_Z) };
        let mut camera = Camera::new(subject);
        for _ in 0..300 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(subject, &ground, &[head.with_y(0.0)], STEP);
        }
        let across = |at: Vec3| {
            let seen = camera.rotation().inverse() * (at - camera.eye);
            seen.x / (-seen.z * LENS * ASPECT)
        };
        for point in [hands, head] {
            assert!(across(point).abs() < INSIDE.x);
            assert!((across(point) - across(Vec3::Y)).abs() > 0.25);
        }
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
