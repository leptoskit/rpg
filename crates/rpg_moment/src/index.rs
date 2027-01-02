//! In-memory story index mapping every line, scene, and choice option to its quest.
//!
//! Built directly from the `quests/*.toml` entries in the content map so
//! `rpg_core` needs no extra public internals.

use std::collections::{BTreeMap, VecDeque};
use std::sync::{Arc, LazyLock, Mutex};

use serde::Deserialize;
use sha2::{Digest, Sha256};

const INDEX_CACHE_CAPACITY: usize = 8;

type IndexCacheEntry = ([u8; 32], Arc<StoryIndex>);

static INDEX_CACHE: LazyLock<Mutex<VecDeque<IndexCacheEntry>>> =
    LazyLock::new(|| Mutex::new(VecDeque::with_capacity(INDEX_CACHE_CAPACITY)));

/// Where a line lives in the quest files.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LineLocation {
    /// File stem under `content/quests/` (e.g. `"q2_the_goat_on_the_roof"`).
    pub quest_stem: String,
    /// Quest id inside the file (e.g. `"q2"`).
    pub quest_id: String,
    /// Scene id containing the line (e.g. `"q2_the_parcel"`).
    pub scene_id: String,
    /// Choice option ids enclosing this line, if it sits inside a choice branch.
    pub required_picks: Vec<String>,
}

/// Lookup tables built from the in-memory quest TOML files.
#[derive(Clone, Debug, Default)]
pub struct StoryIndex {
    lines: BTreeMap<String, LineLocation>,
    scenes: BTreeMap<String, (String, String)>,
    option_quests: BTreeMap<String, String>,
    quest_stems: BTreeMap<String, String>,
}

#[derive(Deserialize)]
struct RawQuestFile {
    quest: RawQuest,
    #[serde(default, rename = "scene")]
    scenes: Vec<RawScene>,
}

#[derive(Deserialize)]
struct RawQuest {
    id: String,
}

#[derive(Deserialize)]
struct RawScene {
    id: String,
    #[serde(default)]
    beats: Vec<RawBeat>,
}

#[derive(Default, Deserialize)]
#[serde(default)]
struct RawBeat {
    line: Option<String>,
    options: Vec<RawOption>,
    nudge: Option<RawNudge>,
}

#[derive(Default, Deserialize)]
#[serde(default)]
struct RawOption {
    id: Option<String>,
    look: Vec<String>,
    beats: Vec<RawBeat>,
}

#[derive(Default, Deserialize)]
#[serde(default)]
struct RawNudge {
    turns: Vec<Vec<RawBeat>>,
}

impl StoryIndex {
    /// Parses every `quests/*.toml` entry in `files` to index lines, scenes, and options.
    ///
    /// # Errors
    ///
    /// Returns an error if a quest TOML file fails to parse.
    pub fn from_files(files: &BTreeMap<String, String>) -> Result<Self, String> {
        Self::cached_from_files(files).map(|index| (*index).clone())
    }

    pub(crate) fn cached_from_files(files: &BTreeMap<String, String>) -> Result<Arc<Self>, String> {
        let key = quest_files_digest(files);
        if let Ok(cache) = INDEX_CACHE.lock()
            && let Some((_, index)) = cache.iter().rev().find(|(cached_key, _)| *cached_key == key)
        {
            return Ok(Arc::clone(index));
        }

        let index = Arc::new(Self::parse_files(files)?);
        if let Ok(mut cache) = INDEX_CACHE.lock()
            && !cache.iter().any(|(cached_key, _)| *cached_key == key)
        {
            if cache.len() >= INDEX_CACHE_CAPACITY {
                cache.pop_front();
            }
            cache.push_back((key, Arc::clone(&index)));
        }
        Ok(index)
    }

    fn parse_files(files: &BTreeMap<String, String>) -> Result<Self, String> {
        let mut index = Self::default();

        for (path, text) in files {
            let Some(rest) = path.strip_prefix("quests/") else {
                continue;
            };
            let Some(stem) = rest.strip_suffix(".toml") else {
                continue;
            };
            let parsed: RawQuestFile = toml::from_str(text).map_err(|error| format!("{path}: {error}"))?;
            let quest_stem = stem.to_owned();
            let quest_id = parsed.quest.id;
            index.quest_stems.insert(quest_id.clone(), quest_stem.clone());

            for scene in parsed.scenes {
                index.scenes.insert(scene.id.clone(), (quest_stem.clone(), quest_id.clone()));
                index.collect_beats(&scene.beats, &quest_stem, &quest_id, &scene.id, &[]);
            }
        }

        Ok(index)
    }

    fn collect_beats(
        &mut self,
        beats: &[RawBeat],
        quest_stem: &str,
        quest_id: &str,
        scene_id: &str,
        enclosing_picks: &[String],
    ) {
        for beat in beats {
            if let Some(line) = &beat.line {
                self.lines.insert(
                    line.clone(),
                    LineLocation {
                        quest_stem: quest_stem.to_owned(),
                        quest_id: quest_id.to_owned(),
                        scene_id: scene_id.to_owned(),
                        required_picks: enclosing_picks.to_vec(),
                    },
                );
            }
            for option in &beat.options {
                let mut branch_picks = enclosing_picks.to_vec();
                if let Some(id) = &option.id {
                    self.option_quests.insert(id.clone(), quest_id.to_owned());
                    branch_picks.push(id.clone());
                } else if let Some(first_look) = option.look.first() {
                    branch_picks.push(first_look.clone());
                }
                for look in &option.look {
                    self.option_quests.insert(look.clone(), quest_id.to_owned());
                }
                self.collect_beats(&option.beats, quest_stem, quest_id, scene_id, &branch_picks);
            }
            if let Some(nudge) = &beat.nudge {
                for turn in &nudge.turns {
                    self.collect_beats(turn, quest_stem, quest_id, scene_id, enclosing_picks);
                }
            }
        }
    }

    /// Location of a line id, if present in the quest files.
    #[must_use]
    pub fn line(&self, id: &str) -> Option<&LineLocation> {
        self.lines.get(id)
    }

    /// Quest stem and quest id of a scene, if present in the quest files.
    #[must_use]
    pub fn scene(&self, id: &str) -> Option<(&str, &str)> {
        self.scenes.get(id).map(|(stem, quest_id)| (stem.as_str(), quest_id.as_str()))
    }

    /// Quest stem for a quest id (e.g. `"q2"` -> `"q2_the_goat_on_the_roof"`).
    #[must_use]
    pub fn quest_stem(&self, quest_id: &str) -> Option<&str> {
        self.quest_stems.get(quest_id).map(String::as_str)
    }

    /// Quest id that offers a given choice option, if known.
    #[must_use]
    pub fn option_quest(&self, option_id: &str) -> Option<&str> {
        self.option_quests.get(option_id).map(String::as_str)
    }

    /// Every indexed line id in deterministic order.
    pub fn line_ids(&self) -> impl Iterator<Item = &str> {
        self.lines.keys().map(String::as_str)
    }
}

fn quest_files_digest(files: &BTreeMap<String, String>) -> [u8; 32] {
    let mut hasher = Sha256::new();
    for (path, text) in files {
        if path.starts_with("quests/") && path.ends_with(".toml") {
            hasher.update(path.as_bytes());
            hasher.update([0]);
            hasher.update(text.as_bytes());
            hasher.update([0]);
        }
    }
    hasher.finalize().into()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::tests::load_repo_content;

    #[test]
    fn indexes_every_line_that_rpg_core_loads() {
        let (files, content) = load_repo_content();
        let index = StoryIndex::from_files(&files).expect("story index");
        let core_lines: Vec<&str> = content.lines().map(|line| line.id.as_str()).collect();
        assert!(!core_lines.is_empty());
        for line_id in &core_lines {
            assert!(index.line(line_id).is_some(), "missing line {line_id} in StoryIndex");
        }
        assert_eq!(index.line_ids().count(), core_lines.len());
        let q2_310 = index.line("Q2-310").expect("Q2-310");
        assert_eq!(q2_310.quest_stem, "q2_the_goat_on_the_roof");
        assert_eq!(q2_310.scene_id, "q2_the_parcel");
    }
}
