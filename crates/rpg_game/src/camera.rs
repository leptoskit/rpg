//! The camera behind the boy: low, close and smooth, and never inside anything.

use leptoskit_game::glam::{EulerRot, Quat, Vec2, Vec3};

use crate::ground::Ground;

/// As high as the boy's ear and forehead, over his right shoulder, looking a little down: he is
/// in the left third, and what he looks at is beside him and not behind him.
const EAR: f32 = 1.15;
const FOREHEAD: f32 = 1.27;
const PITCH: f32 = -0.07;
const BEHIND: f32 = 2.7;
const ASIDE: f32 = 0.6;

/// How far back it steps for somebody who speaks, and how much wider it then sees.
const FURTHEST: f32 = 4.4;
const WIDEST: f32 = 1.2;

/// How much of the picture's half their head has to be inside, across and up. The rest is for the words.
const INSIDE: Vec2 = Vec2::new(0.9, 0.84);

/// Half the picture's height at a metre, and how much wider than high it is. Near enough for any window.
pub(crate) const LENS: f32 = 0.366;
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

/// Radius of the swept camera sphere against solid walls, trunks and fence rails, in metres.
const SWEEP: f32 = CLEAR * 0.75;

/// Anything (fence rails, posts, grass blades, foliage) within this distance in front of the lens
/// is kept out of the way by moving the camera rather than dithering in the shader.
const LENS_CLEAR: f32 = 0.65;

/// Thin posts (`HARD`) and hung nets (`NETS`) within 1 m of the lens covering more than a fifth of the frame
/// trigger sliding sideways or pulling in so neither fills the view.
const FOREGROUND_RANGE: f32 = 1.0;
const FOREGROUND_MAX: f32 = 0.20;

/// Distance ahead of the lens over which dense lower-third grass (`BRUSH`) triggers lifting or steering clear.
const LOWER_BRUSH_RANGE: f32 = 1.15;

/// Maximum gentle vertical lift to rise above waist-high grass blades when stepping in is not enough, in metres.
const MAX_LIFT: f32 = 0.72;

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
const HIDDEN: f32 = 2.6;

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
    /// Where an item changes hands during a talk or handover, so posts never block the hands either.
    pub(crate) hands: Option<Vec3>,
    /// What he bends down for. It looks down far enough to see it.
    pub(crate) low: Option<Vec3>,
    /// A target above him that he has chosen to look at.
    pub(crate) high: Option<Vec3>,
}

/// Framing chosen once at the start of a talk or handover and held steady so the camera does not drift across posts.
#[derive(Clone, Copy, Debug)]
struct Exchange {
    yaw: f32,
    side: f32,
    distance: f32,
    anchor: Vec3,
    partner: Vec3,
    /// Ticks remaining before re-checking whether the locked framing was invalidated.
    hold: u8,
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
    /// Locked side, angle and distance for the current conversation or handover.
    exchange: Option<Exchange>,
    /// Gentle vertical lift used to clear waist-high grass blades in front of the lens.
    lift: f32,
    /// Lateral dodge in camera-local X used to slide off a near post or hung net covering > 1/5 of the frame.
    slide: f32,
    /// Whether the camera just cut (teleported or snapped) and the renderer should reset temporal history.
    cut: bool,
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
            exchange: None,
            lift: 0.0,
            slide: 0.0,
            cut: true,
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

    /// Returns whether the camera just cut and clears the flag.
    pub(crate) fn take_cut(&mut self) -> bool {
        std::mem::take(&mut self.cut)
    }

    /// How far behind him it is. It comes close when his back is to something.
    pub(crate) fn distance(&self) -> f32 {
        self.distance
    }

    /// Turns by hand, left and up.
    pub(crate) fn turn(&mut self, by: Vec2, seconds: f32) {
        if by.length() > 1e-4 {
            self.since = 0.0;
            self.exchange = None;
        } else {
            self.since += seconds;
        }
        self.yaw += by.x;
        self.pitch = (self.pitch + by.y).clamp(LOWEST, HIGHEST);
    }

    /// Follows him for one step.
    pub(crate) fn follow(&mut self, subject: Subject, ground: &Ground, others: &[Vec3], seconds: f32) {
        let pivot = subject.at + Vec3::Y * PIVOT;
        self.pace += ((pivot - self.pivot) * TRAILS - self.pace) * (1.0 - (-TRAILS * seconds).exp());
        self.pivot = pivot + (self.pivot - pivot) * (-TRAILS * seconds).exp();

        // Trail his stride horizontally, but keep his shoulders in frame on a descent.
        if self.pace.with_y(0.0).length() > 0.1 {
            self.pivot.y = self.pivot.y.clamp(pivot.y - 0.05, pivot.y + 0.05);
        }

        // He was put somewhere else, or the trailing pivot crossed a trunk or wall.
        if self.pivot.distance(pivot) > 1.0 || ground.swept_blocked(pivot, self.pivot, SWEEP * 0.6).is_some() {
            if self.pivot.distance(pivot) > 1.0 {
                self.cut = true;
            }
            (self.pivot, self.pace) = (pivot, Vec3::ZERO);
        }

        self.swing_behind(subject, pivot, ground, others, seconds);

        let ease = |from: f32, to: f32, rate: f32| to + (from - to) * (-rate * seconds).exp();
        let rotation = self.rotation();
        // If the boy stands close enough to a low root buttress or edge tree that `self.pivot` touches `HARD`,
        // nudge the ray origin clear along the surface normal or slightly upward so `room()` does not collapse to 0.
        let from = if let Some(normal) = ground.hard_normal(self.pivot, SWEEP) {
            [
                self.pivot + normal * (SWEEP + 0.04),
                self.pivot + Vec3::Y * 0.35,
                self.pivot + Vec3::Y * 0.65,
                self.pivot + normal * (SWEEP + 0.04) + Vec3::Y * 0.35,
            ]
            .into_iter()
            .find(|&pt| !ground.touches_hard(pt, SWEEP))
            .unwrap_or(self.pivot)
        } else {
            self.pivot
        };
        let room = |side: f32| room(ground, others, from, rotation, side);
        let ahead = pivot + self.pace.with_y(0.0) * (AHEAD * 2.2);
        let right_now = room(1.0);
        let left_now = room(-1.0);
        let cached_room = |side: f32| {
            if side == 1.0 {
                right_now
            } else if side == -1.0 {
                left_now
            } else {
                room(side)
            }
        };
        let right_soon = self::room(ground, others, ahead, rotation, 1.0);
        let left_soon = self::room(ground, others, ahead, rotation, -1.0);
        let right_wall_soon = right_soon < 1.9 && !passes(ground, ahead, rotation, 1.0, right_soon);
        let right_eye_probe = from + rotation * (line(1.0) * right_now.min(BEHIND));
        let left_eye_probe = from + rotation * (line(-1.0) * left_now.min(BEHIND));
        let right_grassy = ground.lower_brush_near(right_eye_probe, rotation, LOWER_BRUSH_RANGE)
            && !ground.lower_brush_near(left_eye_probe, rotation, LOWER_BRUSH_RANGE);
        let right_crowded = ground.foreground_exceeds(right_eye_probe, rotation, FOREGROUND_RANGE, FOREGROUND_MAX);
        let left_crowded = ground.foreground_exceeds(left_eye_probe, rotation, FOREGROUND_RANGE, FOREGROUND_MAX);
        let right_ok = right_now > ENOUGH && !right_wall_soon && !right_grassy && (!right_crowded || left_crowded);
        let left_ok = left_now > ENOUGH && left_soon > ENOUGH && !left_crowded;
        self.room_for = if right_ok { self.room_for + seconds } else { 0.0 };

        // During a conversation or handover the shoulder is locked once at the start of the exchange.
        // While walking, switch shoulders early when a trunk, post, net or wall crowds the right shoulder.
        if let Some(ex) = self.exchange {
            self.side = ex.side;
        } else if self.side > 0.0
            && self.room_for == 0.0
            && (left_ok || (!left_crowded && right_crowded) || left_now > right_now + 0.5)
        {
            self.side = -1.0;
        } else if self.side < 0.0 && (self.room_for > PATIENCE || !left_ok && self.room_for > 0.0) {
            self.side = 1.0;
        }

        let partner_blocked =
            subject.partner.is_some_and(|head| ground.blocked(self.eye, head - Vec3::Y * FACE).is_some());
        let old_aside = self.aside;
        let current_room = cached_room(self.aside);
        let side_room = cached_room(self.side);
        let aside_rate = if self.exchange.is_some() && partner_blocked {
            11.0
        } else if current_room < 0.9 && side_room > 1.2 {
            16.0
        } else if self.exchange.is_some() || current_room < ENOUGH {
            8.0
        } else {
            5.0
        };
        self.aside = ease(self.aside, self.side, aside_rate);
        let mut free = if self.aside == old_aside { current_room } else { cached_room(self.aside) };
        // Never collapse inside the boy's body while swinging around a trunk when the target shoulder is open.
        if free < 0.75 && side_room > 1.1 {
            for t in [0.35_f32, 0.65, 1.0] {
                let try_aside = self.aside + (self.side - self.aside) * t;
                let try_room = cached_room(try_aside);
                if try_room >= 0.85 {
                    self.aside = try_aside;
                    free = try_room;
                    break;
                }
            }
        }
        let (fit_back, wide) = subject.partner.map_or((BEHIND, 1.0), |head| self.fit(head));
        let back = self.exchange.map_or(fit_back, |ex| ex.distance);
        self.wide = ease(self.wide, wide, 2.0);

        // Where he will be in a moment. A post that is about to come between them is worth moving for now.
        let ahead_near = pivot + self.pace.with_y(0.0) * AHEAD;
        let soon = self::room(ground, others, ahead_near, rotation, self.aside);
        // What is as narrow as a post can go by between it and him while walking. Never during a talk or behind a wall.
        let beside = [-1.0, 1.0].into_iter().any(|side| cached_room(self.aside + side) > free + 0.5);
        let is_post = passes(ground, from, rotation, self.aside, free);
        let is_narrow = beside || is_post;
        // Give a passing post a moment when walking freely. Never let a post or horizontal rack rail
        // linger across the boy's face/forehead or obscure a conversation.
        let centre = from + rotation * line(self.aside) * back;
        let boy_face = subject.at + Vec3::Y * EAR;
        let boy_forehead = subject.at + Vec3::Y * FOREHEAD;
        let face_blocked = ground.blocked(pivot, centre).is_some()
            || ground.blocked(boy_face, centre).is_some()
            || ground.blocked(boy_forehead, centre).is_some();
        self.obscured = if face_blocked { self.obscured + seconds } else { 0.0 };
        let may_pass = subject.partner.is_none() && self.exchange.is_none() && self.obscured < 0.18;
        let free_for =
            |room: f32, is_post: bool| if is_post && may_pass && room < back - 0.7 { room.max(PAST) } else { room };
        let near = free_for(free, is_post).min(free_for(soon, passes(ground, ahead_near, rotation, self.aside, soon)));
        let allow_passing_post = is_post && may_pass;
        let (target, want_lift, want_slide) =
            self.clear_view(ground, others, from, near.min(back), allow_passing_post, subject);
        self.in_for = if target < self.distance - 0.02 { 0.0 } else { self.in_for + seconds };
        // Out again only once whatever it was has gone by, or it would go in and out along a row of posts.
        let waits = self.in_for < PATIENCE / 2.0 && self.distance > ENOUGH && self.exchange.is_none();
        let rate = if target < self.distance {
            if partner_blocked { 11.0 } else { 6.0 }
        } else if waits {
            0.0
        } else if self.exchange.is_some() {
            4.5
        } else {
            2.5
        };
        let distance = ease(self.distance, target, rate);
        let eye = from + rotation * line(self.aside) * distance;
        let is_in_somebody = others.iter().any(|person| (*person - eye).with_y(0.0).length() < ELBOWS);
        let is_past_it = may_pass
            && is_narrow
            && !is_in_somebody
            && !ground.touches_hard(eye, SWEEP)
            && !ground.foreground_exceeds(eye, rotation, FOREGROUND_RANGE, FOREGROUND_MAX)
            && distance > free + 0.7;
        self.distance = if is_past_it { distance } else { distance.min(free) };

        let lift_rate = if want_lift > self.lift { 10.0 } else { 2.5 };
        self.lift = ease(self.lift, want_lift, lift_rate);

        let slide_rate = if want_slide.abs() > self.slide.abs() { 11.0 } else { 4.0 };
        self.slide = ease(self.slide, want_slide, slide_rate);

        let mut base_eye = from + rotation * line(self.aside) * self.distance;
        if self.slide.abs() > 1.0e-3 {
            let right_axis = rotation * Vec3::X;
            let shift = right_axis * self.slide;
            let safe = ground
                .swept_blocked(base_eye, base_eye + shift, SWEEP)
                .map_or(self.slide.abs(), |d| (d - 0.02).max(0.0));
            let slid = base_eye + right_axis * (self.slide.signum() * safe);
            if ground.blocked(pivot, slid).is_none() && !ground.touches_hard(slid, SWEEP) {
                base_eye = slid;
            }
        }
        let lift = if self.lift > 1.0e-3 {
            ground.swept_blocked(base_eye, base_eye + Vec3::Y * self.lift, SWEEP).unwrap_or(self.lift)
        } else {
            0.0
        };
        self.eye = base_eye + Vec3::Y * lift;

        if let Some(floor) = ground.height(self.eye) {
            let lifted = self.eye.y.max(floor + CLEAR);
            if lifted > self.eye.y {
                let up = lifted - self.eye.y;
                let allowed = ground.swept_blocked(self.eye, self.eye + Vec3::Y * up, SWEEP).unwrap_or(up);
                self.eye.y += allowed;
            }
        }

        // Final invariant: never leave the lens inside or grazing solid geometry (`HARD`).
        if ground.touches_hard(self.eye, SWEEP * 0.7) || (!is_past_it && ground.blocked(pivot, self.eye).is_some()) {
            let to = self.eye - from;
            if let Some(hit) = ground.swept_blocked(from, self.eye, SWEEP) {
                let dir = to.normalize_or_zero();
                let safe = (hit - 0.02).max(0.0);
                self.eye = from + dir * safe;
                self.distance = (safe / line(self.aside).length()).min(self.distance);
            }
            // Iteratively push out along any remaining contact normal (catches oblique grazing surfaces).
            for _ in 0..4 {
                let Some(normal) = ground.hard_normal(self.eye, SWEEP * 0.75) else {
                    break;
                };
                self.eye += normal * 0.08;
            }
            if ground.touches_hard(self.eye, SWEEP * 0.7) {
                let dir = (rotation * line(self.aside)).normalize_or_zero();
                let right = rotation * Vec3::X;
                let candidates = [
                    self.eye + Vec3::Y * 0.30,
                    self.eye + Vec3::Y * 0.60,
                    from + Vec3::Y * 0.45,
                    from + Vec3::Y * 0.85,
                    from + right * 0.45 + Vec3::Y * 0.30,
                    from - right * 0.45 + Vec3::Y * 0.30,
                    from - dir * 0.45 + Vec3::Y * 0.30,
                    from + dir * 0.45 + Vec3::Y * 0.30,
                    from + dir * 0.90 + Vec3::Y * 0.30,
                    from + dir * 1.40 + Vec3::Y * 0.30,
                    from + right * 1.10 + Vec3::Y * 0.35,
                    from - right * 1.10 + Vec3::Y * 0.35,
                    from - dir * 1.10 + Vec3::Y * 0.35,
                    from + (dir + right).normalize_or_zero() * 1.25 + Vec3::Y * 0.35,
                    from + (dir - right).normalize_or_zero() * 1.25 + Vec3::Y * 0.35,
                    from + Vec3::Y * 1.15,
                    from + Vec3::Y * 1.65,
                ];
                if let Some(clear) = candidates
                    .into_iter()
                    .find(|&pt| !ground.touches_hard(pt, SWEEP) && ground.blocked(pivot, pt).is_none())
                    .or_else(|| {
                        candidates.into_iter().find(|&pt| {
                            !ground.touches_hard(pt, SWEEP) && ground.blocked(pivot + Vec3::Y * 0.3, pt).is_none()
                        })
                    })
                    .or_else(|| candidates.into_iter().find(|&pt| !ground.touches_hard(pt, SWEEP * 0.75)))
                {
                    self.eye = clear;
                }
            }
        }
    }

    /// Nearer, slid sideways, or gently lifted over waist-high grass if a post, net, person, fence rail or brush
    /// would crowd the lens (`LENS_CLEAR` or > 1/5 of the frame within `FOREGROUND_RANGE`).
    fn clear_view(
        &self,
        ground: &Ground,
        others: &[Vec3],
        from: Vec3,
        back: f32,
        allow_passing_post: bool,
        subject: Subject,
    ) -> (f32, f32, f32) {
        const STEP: f32 = 0.14;
        const NEAREST: f32 = 0.75;
        let rotation = self.rotation();
        let right_axis = rotation * Vec3::X;

        let boy_face = subject.at + Vec3::Y * EAR;
        let boy_forehead = subject.at + Vec3::Y * FOREHEAD;
        let has_brush = |eye: Vec3| {
            ground.brush_near_lens(eye, rotation, LENS_CLEAR)
                || ground.lower_brush_near(eye, rotation, LOWER_BRUSH_RANGE)
        };
        let blocked_at_with = |dist: f32, lift: f32, slide: f32, known_crowded: Option<bool>| {
            let offset = line(self.aside) * dist + Vec3::new(slide, 0.0, 0.0);
            let eye = from + rotation * offset + Vec3::Y * lift;
            if slide.abs() > 1.0e-3 {
                let unslid = from + rotation * (line(self.aside) * dist) + Vec3::Y * lift;
                if ground.swept_blocked(unslid, eye, SWEEP).is_some()
                    || ground.blocked(from, eye).is_some()
                    || ground.touches_hard(eye, SWEEP)
                {
                    return true;
                }
            }
            if known_crowded
                .unwrap_or_else(|| ground.foreground_exceeds(eye, rotation, FOREGROUND_RANGE, FOREGROUND_MAX))
            {
                return true;
            }
            if is_filled(ground, others, from + Vec3::Y * lift, rotation, offset) {
                return true;
            }
            if let Some(head) = subject.partner
                && ground.blocked(eye, head - Vec3::Y * FACE).is_some()
            {
                return true;
            }
            if let Some(at) = subject.hands
                && ground.blocked(eye, at).is_some()
            {
                return true;
            }
            if allow_passing_post {
                ground.touches_hard(eye, SWEEP) || has_brush(eye)
            } else {
                ground.near_lens(eye, rotation, LENS_CLEAR, SWEEP)
                    || ground.lower_brush_near(eye, rotation, LOWER_BRUSH_RANGE)
                    || ground.blocked(eye, boy_face).is_some()
                    || ground.blocked(eye, boy_forehead).is_some()
            }
        };
        let blocked_at = |dist: f32, lift: f32, slide: f32| blocked_at_with(dist, lift, slide, None);

        // First try keeping the current distance if clear.
        let eye_back = from + rotation * (line(self.aside) * back);
        let crowded_back = ground.foreground_exceeds(eye_back, rotation, FOREGROUND_RANGE, FOREGROUND_MAX);
        if !crowded_back && !blocked_at_with(back, 0.0, 0.0, Some(false)) {
            return (back, 0.0, 0.0);
        }

        // If a thin post or hung net crowds the frame at `back`, try sliding sideways first so we keep comfortable distance.
        if crowded_back {
            let slides = if self.aside >= 0.0 {
                [-0.45_f32, -0.85, -1.25, 0.45, 0.85]
            } else {
                [0.45_f32, 0.85, 1.25, -0.45, -0.85]
            };
            for slide in slides {
                if !blocked_at(back, 0.0, slide) {
                    return (back, 0.0, slide);
                }
            }
        }

        if has_brush(eye_back) && !crowded_back && !ground.touches_hard(eye_back, SWEEP) {
            for lift in [0.18_f32, 0.36, 0.52, MAX_LIFT] {
                if ground.swept_blocked(eye_back, eye_back + Vec3::Y * lift, SWEEP).is_none()
                    && !blocked_at(back, lift, 0.0)
                {
                    return (back, lift, 0.0);
                }
            }
        }

        // Pull in along the view ray until clear of the post/net/rail.
        let mut near = back;
        while near > NEAREST && blocked_at(near, 0.0, 0.0) {
            near = (near - STEP).max(NEAREST);
            if near <= NEAREST {
                break;
            }
        }
        if !blocked_at(near, 0.0, 0.0) {
            return (near, 0.0, 0.0);
        }

        // Combine pulling in with sliding sideways when a post or net crowds the frame (e.g. a hung net beside a post).
        if crowded_back {
            let slides = if self.aside >= 0.0 {
                [-0.45_f32, -0.85, 0.45, 0.85, -1.20, 1.20]
            } else {
                [0.45_f32, 0.85, -0.45, -0.85, 1.20, -1.20]
            };
            let mut try_d = back;
            while try_d >= NEAREST {
                for slide in slides {
                    if !blocked_at(try_d, 0.0, slide) {
                        return (try_d, 0.0, slide);
                    }
                }
                if try_d <= NEAREST {
                    break;
                }
                try_d = (try_d - 0.30).max(NEAREST);
            }
        }

        // Try combining stepped-in distance with a gentle lift over waist-high grass.
        for lift in [0.24_f32, 0.48, MAX_LIFT] {
            let mut try_d = back;
            while try_d > NEAREST {
                let eye = from + rotation * (line(self.aside) * try_d);
                if ground.swept_blocked(eye, eye + Vec3::Y * lift, SWEEP).is_none() && !blocked_at(try_d, lift, 0.0) {
                    return (try_d, lift, 0.0);
                }
                try_d -= STEP;
            }
        }
        // If waist-high grass still reaches the lower edge at every step, stay raised over the tips rather than sinking into them.
        if has_brush(eye_back)
            && !crowded_back
            && ground.swept_blocked(eye_back, eye_back + Vec3::Y * MAX_LIFT, SWEEP).is_none()
            && !ground.touches_hard(eye_back + Vec3::Y * MAX_LIFT, SWEEP)
        {
            return (back, MAX_LIFT, 0.0);
        }
        // Last resort when a post or net still crowds every standard distance: pick the least-covered clearable point.
        if crowded_back {
            let mut best = (back, 0.0_f32, 0.0_f32);
            let mut best_cov = ground.foreground_coverage(eye_back, rotation, FOREGROUND_RANGE);
            for dist in [back, 1.75_f32.min(back), 1.25_f32.min(back), NEAREST] {
                for slide in [0.0_f32, -0.5, 0.5, -0.95, 0.95] {
                    let unslid = from + rotation * (line(self.aside) * dist);
                    let eye = unslid + right_axis * slide;
                    if (slide.abs() <= 1.0e-3 || ground.swept_blocked(unslid, eye, SWEEP).is_none())
                        && ground.blocked(from, eye).is_none()
                        && !ground.touches_hard(eye, SWEEP)
                    {
                        let cov = ground.foreground_coverage(eye, rotation, FOREGROUND_RANGE);
                        if cov + 0.01 < best_cov {
                            best_cov = cov;
                            best = (dist, 0.0, slide);
                        }
                    }
                }
            }
            return best;
        }
        // It is obstructed all the way to him; stay clear of `HARD` at least.
        (back, 0.0, 0.0)
    }

    /// How far back, and how wide, to have all of a head in the picture.
    fn fit(&self, head: Vec3) -> (f32, f32) {
        fit_for(self.pivot, self.rotation(), self.side, head)
    }

    /// Swings round behind him like a weight on a spring, without going past.
    /// During a talk or handover, chooses a clear side and angle once at the start and holds steady without drifting.
    fn swing_behind(&mut self, subject: Subject, pivot: Vec3, ground: &Ground, others: &[Vec3], seconds: f32) {
        if !subject.leads || self.since < PATIENCE {
            self.swing = 0.0;
            self.exchange = None;
            return;
        }

        let target_yaw = if let Some(partner) = subject.partner {
            let ex = match self.exchange {
                Some(mut ex) if ex.hold > 0 => {
                    ex.hold -= 1;
                    ex
                }
                Some(mut ex) if self.exchange_still_clear(ex, subject, pivot, partner, ground, others) => {
                    ex.hold = LOOKS;
                    ex
                }
                _ => self.choose_exchange(subject, pivot, partner, ground, others),
            };
            self.exchange = Some(ex);
            ex.yaw
        } else {
            self.exchange = None;
            let base = yaw_of(subject.facing);
            if self.settled == 0 {
                let soon = self.pivot + self.pace.with_y(0.0) * FORESEES;
                self.round = self.way_round((subject, soon), ground, others, base);
                self.settled = LOOKS;
            }
            self.settled -= 1;
            base + self.round
        };

        let left = turn_between(self.yaw, target_yaw);
        // Constant spring rate during a locked exchange guarantees critical damping with zero overshoot or drift.
        let spring = if self.exchange.is_some() {
            6.0
        } else if subject.near.is_some() {
            3.0
        } else {
            SWING
        };
        self.swing += (spring * spring * left - 2.0 * spring * self.swing) * seconds;
        self.yaw += self.swing * seconds;

        // What he bends for is inside the lower half of the picture.
        let low = subject.low.map_or(PITCH, |low| {
            let to = low - self.eye;
            to.y.atan2(to.with_y(0.0).length()) + (LENS * self.wide * INSIDE.y).atan()
        });
        let lift_tilt = if subject.high.is_none() && self.lift > 1.0e-3 {
            -(self.lift / self.distance.max(1.0)).atan() * 0.6
        } else {
            0.0
        };
        let pitch = subject.high.map_or_else(
            || (low + lift_tilt).clamp(DOWN, PITCH),
            |high| {
                let to = high - self.eye;
                (to.y.atan2(to.with_y(0.0).length()) - 0.12).clamp(PITCH, HIGHEST)
            },
        );
        self.pitch += (pitch - self.pitch) * (1.0 - (-SWING * 1.5 * seconds).exp());
    }

    /// Checks whether the framing chosen at the start of an exchange still keeps both faces, the hands, and the lens clear.
    fn exchange_still_clear(
        &self,
        ex: Exchange,
        subject: Subject,
        pivot: Vec3,
        partner: Vec3,
        ground: &Ground,
        others: &[Vec3],
    ) -> bool {
        if subject.at.distance(ex.anchor) > 0.75 || partner.distance(ex.partner) > 1.2 {
            return false;
        }
        let rotation = Quat::from_euler(EulerRot::YXZ, ex.yaw, PITCH, 0.0);
        let max_room = room(ground, others, pivot, rotation, ex.side);
        if max_room + 0.05 < ex.distance {
            return false;
        }
        let back = line(ex.side) * ex.distance;
        let eye = pivot + rotation * back;
        if ground.touches_hard(eye, SWEEP)
            || ground.blocked(pivot, eye).is_some()
            || ground.near_lens(eye, rotation, LENS_CLEAR, SWEEP)
            || ground.foreground_exceeds(eye, rotation, FOREGROUND_RANGE, FOREGROUND_MAX)
            || is_filled(ground, others, pivot, rotation, back)
        {
            return false;
        }
        let boy_face = subject.at + Vec3::Y * EAR;
        let boy_forehead = subject.at + Vec3::Y * FOREHEAD;
        let partner_face = partner - Vec3::Y * FACE;
        if ground.blocked(eye, partner_face).is_some()
            || ground.blocked(eye, boy_face).is_some()
            || ground.blocked(eye, boy_forehead).is_some()
        {
            return false;
        }
        if let Some(hands) = subject.hands
            && ground.blocked(eye, hands).is_some()
        {
            return false;
        }
        let seen = rotation.inverse() * (partner - eye);
        seen.z < -0.2 && (seen.x / (-seen.z * LENS * WIDEST * ASPECT)).abs() < INSIDE.x
    }

    /// Picks one unobstructed shoulder, yaw and distance for the start of a talk or handover,
    /// keeping both faces, the hands and the 0.6 m lens cone clear of shelter posts and fences.
    fn choose_exchange(
        &self,
        subject: Subject,
        pivot: Vec3,
        partner: Vec3,
        ground: &Ground,
        others: &[Vec3],
    ) -> Exchange {
        let base_facing = yaw_of(subject.facing);
        let to_partner = turn_between(base_facing, yaw_of(partner - subject.at));
        let base = base_facing + (to_partner * 0.5).clamp(-0.9, 0.9);
        let boy_head = subject.at + Vec3::Y * (EAR + FACE);
        let default_hands = (subject.at + Vec3::Y * 0.95).lerp(partner - Vec3::Y * CHEST, 0.5);
        let hands = subject.hands.unwrap_or(default_hands);

        let mut best = Exchange { yaw: base, side: self.side, distance: BEHIND, anchor: subject.at, partner, hold: 18 };
        let mut best_cost = f32::INFINITY;

        // 24 angles around the circle (15° steps), finding open sightlines between shelter posts
        // and preferring at least a three-quarter view of the boy.
        const STEPS: i32 = 24;
        for side in [self.side, -self.side] {
            for step in 0..STEPS {
                let signed = if step == 0 {
                    0
                } else if step % 2 == 1 {
                    (step + 1) / 2
                } else {
                    -(step / 2)
                };
                let yaw = base + (signed as f32) * (std::f32::consts::TAU / STEPS as f32);
                let rotation = Quat::from_euler(EulerRot::YXZ, yaw, PITCH, 0.0);
                let max_room = room(ground, others, pivot, rotation, side);
                if max_room < 0.85 {
                    continue;
                }
                let (fit_back, _) = fit_for(pivot, rotation, side, partner);
                let raw_candidates = [fit_back.min(max_room), BEHIND.min(max_room), 1.60_f32.min(max_room)];
                let across_vec = rotation * Vec3::X * FACE;

                let mut prev_dist = -1.0_f32;
                for dist in raw_candidates {
                    if dist < 0.85 || (dist - prev_dist).abs() < 0.12 {
                        continue;
                    }
                    prev_dist = dist;
                    let back = line(side) * dist;
                    let eye = pivot + rotation * back;
                    let mut cost = 0.0_f32;

                    if ground.touches_hard(eye, SWEEP) || ground.blocked(pivot, eye).is_some() {
                        cost += 200.0;
                    }
                    if ground.near_lens(eye, rotation, LENS_CLEAR, SWEEP)
                        || ground.foreground_exceeds(eye, rotation, FOREGROUND_RANGE, FOREGROUND_MAX)
                        || is_filled(ground, others, pivot, rotation, back)
                    {
                        cost += 35.0;
                    }
                    // Penalise large near solid posts or trunks filling the edges or foreground of the frame.
                    cost += ground.near_frame_penalty(eye, rotation, dist);

                    // Partner face (center + cheeks + chest) must be clear of posts.
                    let partner_face = partner - Vec3::Y * FACE;
                    if ground.blocked(eye, partner_face).is_some() {
                        cost += 45.0;
                    }
                    for offset in [across_vec, -across_vec] {
                        if ground.blocked(eye, partner_face + offset).is_some() {
                            cost += 12.0;
                        }
                    }
                    if ground.blocked(eye, partner - Vec3::Y * CHEST).is_some() {
                        cost += 4.0;
                    }

                    // Boy face (center + forehead + cheeks) must be clear of posts.
                    let boy_face = boy_head - Vec3::Y * FACE;
                    if ground.blocked(eye, boy_face).is_some()
                        || ground.blocked(eye, subject.at + Vec3::Y * FOREHEAD).is_some()
                    {
                        cost += 45.0;
                    }
                    for offset in [across_vec, -across_vec] {
                        if ground.blocked(eye, boy_face + offset).is_some() {
                            cost += 10.0;
                        }
                    }

                    // Hands / parcel / fish exchange point must be clear of posts.
                    if ground.blocked(eye, hands).is_some() {
                        cost += 28.0;
                    }

                    // Both faces and hands framed cleanly without the boy overlapping his partner.
                    let screen_x = |pt: Vec3| {
                        let seen = rotation.inverse() * (pt - eye);
                        (seen.z < -0.2).then(|| seen.x / (-seen.z * LENS * ASPECT))
                    };
                    let partner_seen = rotation.inverse() * (partner - eye);
                    let half = -partner_seen.z * LENS * WIDEST;
                    let partner_in_frame = partner_seen.z < -0.2
                        && partner_seen.x.abs() < half * ASPECT * INSIDE.x
                        && partner_seen.y < half * INSIDE.y;
                    if !partner_in_frame {
                        cost += 26.0;
                    }
                    let separated = screen_x(partner)
                        .zip(screen_x(subject.at + Vec3::Y))
                        .is_some_and(|(px, bx)| (px - bx) * side > 0.34);
                    if !separated {
                        cost += 18.0;
                    }
                    if let Some(hx) = screen_x(hands) {
                        if hx.abs() > INSIDE.x * WIDEST {
                            cost += 8.0;
                        }
                    } else {
                        cost += 12.0;
                    }

                    // Prefer angles where the partner's face is turned toward the camera (over the boy's shoulder or
                    // a clear side two-shot) rather than behind the partner's back.
                    let partner_front = (subject.at - partner).with_y(0.0).normalize_or_zero();
                    let to_eye = (eye - partner).with_y(0.0).normalize_or_zero();
                    let facing_dot = to_eye.dot(partner_front);
                    if facing_dot < 0.0 {
                        cost += 14.0 + (-facing_dot) * 10.0;
                    } else if facing_dot < 0.25 {
                        cost += (0.25 - facing_dot) * 8.0;
                    }

                    // Prefer at least a three-quarter back view of the boy (~47° off pure rear) so part of
                    // his face shows during a talk instead of staring straight at the back of his head.
                    let boy_front = (partner - subject.at).with_y(0.0).normalize_or_zero();
                    let boy_to_eye = (eye - subject.at).with_y(0.0).normalize_or_zero();
                    let boy_dot = boy_to_eye.dot(boy_front);
                    if boy_dot < -0.68 {
                        cost += (-0.68 - boy_dot) * 18.0;
                    }

                    // Tie-breakers: smooth transition from current camera, natural two-shot framing, comfortable distance.
                    cost += turn_between(self.yaw, yaw).abs() * 0.45;
                    cost += turn_between(base, yaw).abs() * 0.15;
                    if (side - self.side).abs() > 0.5 {
                        cost += 0.35;
                    }
                    cost += (fit_back.min(FURTHEST) - dist).abs() * 0.28;
                    if dist < 1.5 {
                        cost += (1.5 - dist) * 2.5;
                    }

                    if cost < best_cost {
                        best_cost = cost;
                        best = Exchange { yaw, side, distance: dist, anchor: subject.at, partner, hold: 18 };
                    }
                }
            }
        }
        best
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
            let ahead_here = self::room(ground, others, soon, rotation, self.side);
            let back = line(self.side) * here.min(BEHIND);
            let eye = self.pivot + rotation * back;
            let eye_soon = soon + rotation * (line(self.side) * ahead_here.min(BEHIND));
            let sees = |head: Vec3| {
                let seen = rotation.inverse() * (head - eye);
                // He is a third of the way to one edge. They have the middle, and the rest of the other half.
                seen.z < 0.0 && (0.0..INSIDE.x).contains(&(seen.x * self.side / (-seen.z * LENS * ASPECT)))
            };
            let no_room = match here.min(ahead_here) > ENOUGH {
                true => 0.0,
                false if room(-self.side) > ENOUGH => 4.0,
                false => 9.0,
            };
            let filled = if is_filled(ground, others, self.pivot, rotation, back) { 4.0 } else { 0.0 };
            let brush_here = if subject.near.is_some() { 1.5 } else { 6.5 };
            let brush_soon = if subject.near.is_some() { 1.0 } else { 3.5 };
            let close_lens = if ground.near_lens_cone(eye, rotation, LENS_CLEAR, SWEEP) { 9.0 } else { 0.0 }
                + if ground.near_lens_cone(eye_soon, rotation, LENS_CLEAR, SWEEP) { 5.0 } else { 0.0 }
                + if ground.foreground_exceeds(eye, rotation, FOREGROUND_RANGE, FOREGROUND_MAX) { 14.0 } else { 0.0 }
                + if ground.foreground_exceeds(eye_soon, rotation, FOREGROUND_RANGE, FOREGROUND_MAX) {
                    8.0
                } else {
                    0.0
                }
                + if ground.lower_brush_near(eye, rotation, LOWER_BRUSH_RANGE) { brush_here } else { 0.0 }
                + if ground.lower_brush_near(eye_soon, rotation, LOWER_BRUSH_RANGE) { brush_soon } else { 0.0 };
            let unseen = subject.partner.is_some_and(|head| !sees(head))
                || subject.work.is_some_and(|hands| !sees(hands) || subject.near.is_some_and(|head| !sees(head)));
            let unseen = if unseen { talks } else { 0.0 };
            let across = rotation * Vec3::X * FACE;
            let hidden = |pivot: Vec3, head: Vec3, weight: f32| {
                let eye = pivot + rotation * back;
                let points = [head - Vec3::Y * FACE, head - Vec3::Y * FACE + across, head - Vec3::Y * FACE - across];
                let points = points.into_iter().chain([head - Vec3::Y * CHEST]);
                points.map(|point| if ground.blocked(eye, point).is_some() { weight } else { 0.0 }).sum::<f32>()
            };
            let faces = |pivot: Vec3| {
                let eye_at = pivot + rotation * back;
                let forehead_blocked =
                    if ground.blocked(eye_at, pivot + Vec3::Y * (FOREHEAD - PIVOT)).is_some() { 2.8 } else { 0.0 };
                let his = hidden(pivot, pivot + Vec3::Y * (EAR + FACE - PIVOT), 1.4) + forehead_blocked;
                let theirs = subject.near.map_or(0.0, |head| hidden(pivot, head, HIDDEN));
                let hands = subject
                    .hands
                    .map_or(0.0, |at| if ground.blocked(eye_at, at).is_some() { HIDDEN * 2.0 } else { 0.0 });
                his + theirs + hands
            };
            let tight = (BEHIND - here).max(0.0) * TIGHT;
            let low = subject.low.is_some_and(|low| ground.blocked(eye, low + Vec3::Y * FACE).is_some());
            let low = if low { HIDDEN * 4.0 } else { 0.0 };
            let bad = no_room + filled + close_lens + unseen + tight + low;
            bad + faces(self.pivot) + faces(soon) + turn.abs() * dear + (turn - self.round).abs() * 0.5
        };
        let costs = TURNS.map(|turn| (turn, cost(turn)));
        costs.into_iter().min_by(|one, other| one.1.total_cmp(&other.1)).map_or(0.0, |(turn, _)| turn)
    }

    /// Stands at `eye` and looks at `at`, whatever is between them.
    pub(crate) fn look_from(&mut self, eye: Vec3, at: Vec3) {
        let way = at - eye;
        if self.eye.distance(eye) > 0.25 {
            self.cut = true;
        }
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

/// How far back, and how wide, to have all of a head in the picture for a given pivot, rotation and shoulder.
fn fit_for(pivot: Vec3, rotation: Quat, side: f32, head: Vec3) -> (f32, f32) {
    const STEP: f32 = 0.1;
    let from = rotation.inverse() * (head - pivot);
    // Behind the camera there is no picture to be in.
    if from.z > FURTHEST - 0.5 {
        return (BEHIND, 1.0);
    }

    let is_inside = |back: f32, wide: f32| {
        let half = (back - from.z) * LENS * wide;
        let across = from.x - line(side).x * back;
        half > 0.0 && across.abs() < half * ASPECT * INSIDE.x && from.y < half * INSIDE.y
    };
    let mut back = BEHIND;

    while back < FURTHEST && !is_inside(back, 1.0) {
        back += STEP;
    }

    (back, if is_inside(back, 1.0) { 1.0 } else { WIDEST })
}

/// Where it is for each metre behind him, as it sees that: over a shoulder, which is 1 for the right one.
fn line(side: f32) -> Vec3 {
    Vec3::new(side * ASIDE / BEHIND, 0.0, 1.0)
}

/// How far back it can be from `pivot`. Sweeps a sphere so thin rays cannot slip between open fence rails or into bark.
fn room(ground: &Ground, others: &[Vec3], pivot: Vec3, rotation: Quat, side: f32) -> f32 {
    let way = line(side);
    let end = pivot + rotation * (way * (FURTHEST + CLEAR));
    let solid = ground.swept_blocked(pivot, end, SWEEP).map(|d| (d - 0.02).max(0.0));
    let people = others
        .iter()
        .filter_map(|person| meets(*person, pivot, rotation * way.normalize()))
        .map(|d| (d - CLEAR).max(0.0));
    let nearest = solid.into_iter().chain(people).fold(f32::INFINITY, f32::min) / way.length();
    nearest.min(FURTHEST)
}

/// Whether what ends the room at `free` is only a post: past it on both sides, the camera would see him.
fn passes(ground: &Ground, pivot: Vec3, rotation: Quat, side: f32, free: f32) -> bool {
    const WIDE: f32 = 0.55;
    let way = rotation * line(side);
    free < BEHIND
        && [-WIDE, WIDE].into_iter().all(|aside| {
            let from = pivot + rotation * Vec3::X * aside;
            ground
                .swept_blocked(from, from + way * BEHIND, SWEEP)
                .is_none_or(|far| far / way.length() > free + CLEAR + 0.5)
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
        Subject { at, facing, leads: true, partner: None, near: None, work: None, hands: None, low: None, high: None }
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

    #[test]
    fn an_exchange_clears_a_post_and_holds_steady() {
        // A shelter post stands directly between the starting camera and Dad's face / parcel hands.
        let ground = yard_with(Some((Vec3::new(0.25, 1.0, 1.25), Vec3::new(0.18, 2.2, 0.18))));
        let dad_head = Vec3::new(0.0, 1.4, -1.2);
        let hands = Vec3::new(0.0, 0.85, -0.6);
        let subject = Subject {
            partner: Some(dad_head),
            near: Some(dad_head),
            hands: Some(hands),
            ..at(Vec3::ZERO, Vec3::NEG_Z)
        };
        let mut camera = Camera::new(subject);
        let mut hidden = 0_u32;
        let mut locked_yaw = None;

        for tick in 0_u32..300 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(subject, &ground, &[dad_head.with_y(0.0)], STEP);
            assert!(!ground.touches_hard(camera.eye, 0.08), "tick {tick}: inside post");
            if ground.blocked(camera.eye, dad_head - Vec3::Y * FACE).is_some() {
                hidden += 1;
            }
            if tick == 90 {
                locked_yaw = Some(camera.yaw);
            } else if let Some(yaw) = locked_yaw {
                assert!(turn_between(yaw, camera.yaw).abs() < 0.02, "drifted after locking at tick {tick}");
            }
        }
        assert!(hidden <= 30, "speaker hidden for {hidden} ticks (> 0.5 s)");
        assert!(ground.blocked(camera.eye, dad_head - Vec3::Y * FACE).is_none());
        assert!(ground.blocked(camera.eye, Vec3::Y * EAR).is_none());
        assert!(ground.blocked(camera.eye, hands).is_none());
    }

    #[test]
    fn it_keeps_a_close_rail_out_of_the_lens() {
        // A horizontal fence rail 0.35 m in front of the starting lens.
        let ground = yard_with(Some((Vec3::new(0.6, 1.15, 2.35), Vec3::new(2.0, 0.08, 0.08))));
        let subject = Subject { leads: false, ..at(Vec3::ZERO, Vec3::NEG_Z) };
        let mut camera = Camera::new(subject);
        for _ in 0..90 {
            camera.follow(subject, &ground, &[], STEP);
        }
        assert!(
            !ground.near_lens(camera.eye, camera.rotation(), LENS_CLEAR, SWEEP),
            "rail stayed within {LENS_CLEAR} m of lens at {}",
            camera.eye
        );
    }

    #[test]
    fn an_exchange_avoids_edge_posts_and_prefers_three_quarter_view() {
        // Place a tall shelter post ~1.1 m ahead in the right eighth of the naive straight-behind shot.
        let ground = yard_with(Some((Vec3::new(1.15, 1.2, 1.60), Vec3::new(0.22, 2.6, 0.22))));
        let dad_head = Vec3::new(0.0, 1.65, -1.4);
        let hands = Vec3::new(0.0, 0.90, -0.7);
        let subject = Subject {
            partner: Some(dad_head),
            near: Some(dad_head),
            hands: Some(hands),
            ..at(Vec3::ZERO, Vec3::NEG_Z)
        };
        let mut camera = Camera::new(subject);
        for _ in 0..180 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(subject, &ground, &[dad_head.with_y(0.0)], STEP);
        }
        let penalty = ground.near_frame_penalty(camera.eye, camera.rotation(), camera.distance);
        assert!(penalty < 1.0, "post still intrudes in frame (penalty {penalty:.2}) at {:?}", camera.eye);
        let boy_front = (dad_head - subject.at).with_y(0.0).normalize();
        let boy_to_eye = (camera.eye - subject.at).with_y(0.0).normalize();
        let boy_dot = boy_to_eye.dot(boy_front);
        assert!(boy_dot > -0.72, "camera stayed straight behind boy (dot={boy_dot:.2}) at {:?}", camera.eye);
    }

    #[test]
    fn a_rack_rail_does_not_stay_across_his_forehead() {
        // A horizontal rack rail at forehead height (1.27 m) 1.0 m behind the boy.
        let ground = yard_with(Some((Vec3::new(0.2, FOREHEAD, 1.0), Vec3::new(3.0, 0.12, 0.12))));
        let subject = at(Vec3::ZERO, Vec3::NEG_Z);
        let mut camera = Camera::new(subject);
        let mut blocked = 0_u32;
        for _ in 0..120 {
            camera.turn(Vec2::ZERO, STEP);
            camera.follow(subject, &ground, &[], STEP);
            if ground.blocked(camera.eye, Vec3::Y * FOREHEAD).is_some() {
                blocked += 1;
            }
        }
        assert!(blocked <= 30, "rack rail stayed across forehead for {blocked} ticks at {:?}", camera.eye);
    }
}
