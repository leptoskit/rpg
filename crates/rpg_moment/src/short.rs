//! One-line short form of a [`Moment`], under 500 characters.
//!
//! Example from `docs/tools.md`:
//! `/m1/era-1@3f9c21ab04de/q2_the_goat_on_the_roof/Q2-310+84/c41.2,90.8,1.5,38.9,94.5,1.3,38/r0.41,0.22,0.18,0.25`

use crate::{Anchor, CameraPose, Moment, VERSION, validate_region};

/// Maximum allowed length of a short-form moment string, in bytes.
pub const MAX_SHORT_LEN: usize = 500;

/// Whether `text` looks like a one-line short-form moment (`/m...`).
#[must_use]
pub fn is_short(text: &str) -> bool {
    text.trim_start().starts_with("/m")
}

impl Moment {
    /// Encodes this moment into its one-line short form (always under 500 chars).
    ///
    /// Carries version, pack, content hash, quest, line + tick offset, and any
    /// camera, region, picks, or scene-only anchor. Drops the snapshot so it
    /// fits in a chat line or issue title.
    #[must_use]
    pub fn to_short(&self) -> String {
        let quest = if self.at.quest.is_empty() { "-" } else { &self.at.quest };
        let anchor = match (&self.at.line, self.at.plus) {
            (Some(line), 0) => line.clone(),
            (Some(line), plus) => format!("{line}+{plus}"),
            (None, 0) => "-".to_owned(),
            (None, plus) => format!("+{plus}"),
        };

        let mut out = format!("/m{}/{}@{}/{quest}/{anchor}", self.version, self.pack, self.content);

        if let Some(camera) = &self.camera {
            let nums = [
                fmt_num(camera.eye[0], 3),
                fmt_num(camera.eye[1], 3),
                fmt_num(camera.eye[2], 3),
                fmt_num(camera.target[0], 3),
                fmt_num(camera.target[1], 3),
                fmt_num(camera.target[2], 3),
                fmt_num(camera.fov_degrees, 2),
            ];
            out.push_str("/c");
            out.push_str(&nums.join(","));
        }

        if let Some(region) = self.region {
            let nums = [fmt_num(region[0], 4), fmt_num(region[1], 4), fmt_num(region[2], 4), fmt_num(region[3], 4)];
            out.push_str("/r");
            out.push_str(&nums.join(","));
        }

        if !self.picks.is_empty() {
            let seg = format!("/p{}", self.picks.join(","));
            if out.len() + seg.len() < MAX_SHORT_LEN {
                out.push_str(&seg);
            }
        }

        if self.at.line.is_none()
            && let Some(scene) = &self.at.scene
        {
            let seg = format!("/s{scene}");
            if out.len() + seg.len() < MAX_SHORT_LEN {
                out.push_str(&seg);
            }
        }

        out
    }

    /// Parses a one-line short-form moment back into a [`Moment`].
    ///
    /// # Errors
    ///
    /// Describes any malformed segment, unknown tag, or invalid numeric field.
    pub fn from_short(text: &str) -> Result<Self, String> {
        let trimmed = text.trim();
        if trimmed.len() >= MAX_SHORT_LEN {
            return Err(format!("short moment is {} bytes; must be under {MAX_SHORT_LEN}", trimmed.len()));
        }
        let rest =
            trimmed.strip_prefix("/m").ok_or_else(|| format!("short moment must start with /m: \"{trimmed}\""))?;
        let parts: Vec<&str> = rest.split('/').collect();
        if parts.len() < 4 {
            return Err(format!(
                "short moment needs /m<ver>/<pack>@<content>/<quest>/<line>[+<ticks>], got \"{trimmed}\""
            ));
        }

        let version: u32 = parts[0].parse().map_err(|_| format!("invalid moment version \"{}\"", parts[0]))?;
        if version != VERSION {
            return Err(format!("moment is version {version}, and this build reads version {VERSION}"));
        }

        let (pack, content) =
            parts[1].split_once('@').ok_or_else(|| format!("expected <pack>@<content>, got \"{}\"", parts[1]))?;
        if pack.is_empty() || content.is_empty() {
            return Err(format!("pack and content must be non-empty in \"{}\"", parts[1]));
        }

        let quest = if parts[2] == "-" { String::new() } else { parts[2].to_owned() };
        let (line, plus) = parse_anchor_part(parts[3])?;

        let mut camera = None;
        let mut region = None;
        let mut picks = Vec::new();
        let mut scene = None;
        let mut build = "unknown".to_owned();

        for seg in &parts[4..] {
            if seg.is_empty() {
                continue;
            }
            let (tag, body) = seg.split_at(1);
            match tag {
                "c" => {
                    let values = parse_f64s(body, 7, "camera")?;
                    let pose = CameraPose {
                        eye: [values[0], values[1], values[2]],
                        target: [values[3], values[4], values[5]],
                        fov_degrees: values[6],
                    };
                    pose.validate()?;
                    camera = Some(pose);
                }
                "r" => {
                    let values = parse_f64s(body, 4, "region")?;
                    let rect = [values[0], values[1], values[2], values[3]];
                    validate_region(rect)?;
                    region = Some(rect);
                }
                "p" => {
                    picks = body.split(',').map(str::trim).filter(|s| !s.is_empty()).map(str::to_owned).collect();
                }
                "s" => {
                    if body.is_empty() {
                        return Err("empty scene segment /s".to_owned());
                    }
                    scene = Some(body.to_owned());
                }
                "b" => {
                    if !body.is_empty() {
                        build = body.to_owned();
                    }
                }
                other => return Err(format!("unknown short-moment segment \"/{other}{body}\"")),
            }
        }

        let moment = Self {
            version,
            pack: pack.to_owned(),
            content: content.to_owned(),
            build,
            at: Anchor { quest, scene, line, plus },
            picks,
            before: None,
            since: None,
            from_start: None,
            camera,
            region,
            subject: None,
            said: None,
            deed: None,
            picture: None,
            clip: None,
        };
        moment.validate()?;
        Ok(moment)
    }
}

fn parse_anchor_part(part: &str) -> Result<(Option<String>, u64), String> {
    if part == "-" {
        return Ok((None, 0));
    }
    if let Some(plus) = part.strip_prefix('+') {
        let ticks = plus.parse::<u64>().map_err(|_| format!("invalid tick offset \"{part}\""))?;
        return Ok((None, ticks));
    }
    if let Some((line, plus)) = part.split_once('+') {
        if line.is_empty() {
            return Err(format!("empty line id in \"{part}\""));
        }
        let ticks = plus.parse::<u64>().map_err(|_| format!("invalid tick offset in \"{part}\""))?;
        return Ok((Some(line.to_owned()), ticks));
    }
    if part.is_empty() {
        return Err("empty anchor segment".to_owned());
    }
    Ok((Some(part.to_owned()), 0))
}

fn parse_f64s(body: &str, count: usize, what: &str) -> Result<Vec<f64>, String> {
    let values: Result<Vec<f64>, _> = body.split(',').map(|p| p.trim().parse::<f64>()).collect();
    let values = values.map_err(|_| format!("invalid {what} numbers \"{body}\""))?;
    if values.len() != count {
        return Err(format!("{what} expects {count} numbers, got {}", values.len()));
    }
    Ok(values)
}

fn fmt_num(value: f64, decimals: u8) -> String {
    let scale = 10_f64.powi(-i32::from(decimals));
    let rounded = if value.abs() < 0.5 * scale { 0.0 } else { value };
    let places = usize::from(decimals);
    let text = format!("{rounded:.places$}");
    let trimmed = text.trim_end_matches('0').trim_end_matches('.');
    if trimmed == "-0" || trimmed.is_empty() { "0".to_owned() } else { trimmed.to_owned() }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn docs_example_round_trips_byte_for_byte() {
        let literal = "/m1/era-1@3f9c21ab04de/q2_the_goat_on_the_roof/Q2-310+84/c41.2,90.8,1.5,38.9,94.5,1.3,38/r0.41,0.22,0.18,0.25";
        assert!(is_short(literal));
        let moment = Moment::from_short(literal).expect("parse docs short form");
        assert_eq!(moment.version, 1);
        assert_eq!(moment.pack, "era-1");
        assert_eq!(moment.content, "3f9c21ab04de");
        assert_eq!(moment.at.quest, "q2_the_goat_on_the_roof");
        assert_eq!(moment.at.line.as_deref(), Some("Q2-310"));
        assert_eq!(moment.at.plus, 84);
        assert_eq!(
            moment.camera,
            Some(CameraPose { eye: [41.2, 90.8, 1.5], target: [38.9, 94.5, 1.3], fov_degrees: 38.0 })
        );
        assert_eq!(moment.region, Some([0.41, 0.22, 0.18, 0.25]));

        let back = moment.to_short();
        assert_eq!(back, literal);
        assert!(back.len() < MAX_SHORT_LEN);
    }

    #[test]
    fn short_form_round_trips_picks_and_scene_only_anchors() {
        let mut moment = Moment::from_short("/m1/era-1@3f9c21ab04de/q2_the_goat_on_the_roof/Q2-740/ppit_good,extra")
            .expect("parse with picks");
        assert_eq!(moment.at.plus, 0);
        assert_eq!(moment.picks, vec!["pit_good", "extra"]);
        assert_eq!(moment.to_short(), "/m1/era-1@3f9c21ab04de/q2_the_goat_on_the_roof/Q2-740/ppit_good,extra");

        moment.at.line = None;
        moment.at.scene = Some("q2_the_parcel".to_owned());
        moment.picks.clear();
        let short = moment.to_short();
        assert_eq!(short, "/m1/era-1@3f9c21ab04de/q2_the_goat_on_the_roof/-/sq2_the_parcel");
        let parsed = Moment::from_short(&short).expect("parse scene-only");
        assert_eq!(parsed.at.line, None);
        assert_eq!(parsed.at.scene.as_deref(), Some("q2_the_parcel"));
    }

    #[test]
    fn short_form_rejects_bad_versions_and_overlong_strings() {
        assert!(Moment::from_short("/m9/era-1@abc/q2/Q2-310").is_err());
        let huge = format!("/m1/era-1@abc/{}/Q2-310", "q".repeat(500));
        assert!(Moment::from_short(&huge).is_err());
    }
}
