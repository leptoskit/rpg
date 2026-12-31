//! `rpg script`: reads the quests as a script, and changes a line of one.

use clap::{Subcommand, ValueEnum};
use rpg_script::{Author, Edit, Library, Line, Lines, Part, Quest, Refusal, Saved, Script, lock, set, unlock};
use serde_json::json;

use crate::commands::Answer;

#[derive(Subcommand)]
pub(crate) enum ScriptCommand {
    /// Print every quest as a script, or one of them.
    Show {
        /// Such as `q2`, or `q2_the_goat_on_the_roof`.
        quest: Option<String>,
    },
    /// Change what a line says, or how, and say whose words they are.
    #[command(group = clap::ArgGroup::new("change").args(["says", "how"]).required(true).multiple(true))]
    Set {
        /// Its id, such as `Q2-310`.
        line: String,
        /// The new words.
        #[arg(long, value_name = "WORDS")]
        says: Option<String>,
        /// The new direction. An empty one takes it away.
        #[arg(long, value_name = "DIRECTION")]
        how: Option<String>,
        /// Who wrote this.
        #[arg(long)]
        by: By,
        /// Change it even if it is locked, and leave it unlocked.
        #[arg(long)]
        unlock: bool,
    },
    /// Say that a line is finished, as it is now.
    Lock {
        /// Its id.
        line: String,
    },
    /// Let a line be changed again.
    Unlock {
        /// Its id.
        line: String,
    },
}

#[derive(Clone, Copy, ValueEnum)]
pub(crate) enum By {
    /// The owner of the game.
    Owner,
    /// A machine.
    Ai,
}

pub(crate) fn run(command: ScriptCommand, library: &Library) -> Result<Answer, String> {
    let folder = &library.folder;

    match command {
        ScriptCommand::Show { quest } => show(library, quest.as_deref()),
        ScriptCommand::Set { line, says, how, by, unlock } => {
            let by = match by {
                By::Owner => Author::Owner,
                By::Ai => Author::Ai,
            };
            let edit = Edit { line, says, how, by, unlock };

            answer(set(folder, &edit, None).map(|saved| (json!(saved), describe(&edit.line, &saved))))
        }
        ScriptCommand::Lock { line } => {
            answer(lock(folder, &line, None).map(|()| (json!({ "locked": line }), format!("{line} is locked."))))
        }
        ScriptCommand::Unlock { line } => answer(
            unlock(folder, &line).map(|()| (json!({ "unlocked": line }), format!("{line} can be changed again."))),
        ),
    }
}

/// A refusal is a no. A file that can't be read or written is a failure.
fn answer(done: Result<(serde_json::Value, String), Refusal>) -> Result<Answer, String> {
    match done {
        Ok((json, text)) => Ok(Answer { yes: true, json, text }),
        Err(Refusal::Failed(why)) => Err(why),
        Err(refusal) => {
            Ok(Answer { yes: false, json: json!(refusal), text: format!("{}. Nothing was written.", refusal.why()) })
        }
    }
}

fn describe(line: &str, saved: &Saved) -> String {
    let how = saved.how.as_ref().map(|how| format!("  ({how})")).unwrap_or_default();
    let mut text = format!("{line} said: {}\n     now says: {}{how}\nin {}", saved.said, saved.says, saved.file);

    if let Some(warning) = &saved.warning {
        text.push_str(&format!("\n{warning}."));
    }

    if let Some(prologue) = &saved.prologue {
        text.push_str(&format!("\nUntil the page says so too, `rpg check` will fail:\n{prologue}"));
    }

    text
}

fn show(library: &Library, wanted: Option<&str>) -> Result<Answer, String> {
    let mut script = Script::read(library, &Lines::read(&library.folder)?)?;
    let names = |quest: &Quest| [quest.id.clone(), stem(quest).to_owned()];

    if let Some(wanted) = wanted {
        let known: Vec<String> = script.quests.iter().map(|quest| names(quest).join(" or ")).collect();
        script.quests.retain(|quest| names(quest).iter().any(|name| name == wanted));

        if script.quests.is_empty() {
            return Err(format!("no quest is called \"{wanted}\". There are: {}", known.join(", ")));
        }
    }

    let text = script.quests.iter().map(print).collect::<Vec<_>>().join("\n\n");

    Ok(Answer { yes: true, json: json!(script), text })
}

fn stem(quest: &Quest) -> &str {
    quest.file.trim_start_matches("quests/").trim_end_matches(".toml")
}

fn print(quest: &Quest) -> String {
    let mut rows = vec![format!("{} ({})", quest.title.to_uppercase(), quest.file)];

    for scene in &quest.scenes {
        rows.push(format!("\n{}  [{}]", scene.id, scene.when.join(", ")));
        print_parts(&scene.parts, 1, &mut rows);
    }

    rows.join("\n")
}

fn print_parts(parts: &[Part], depth: usize, rows: &mut Vec<String>) {
    let margin = "    ".repeat(depth);

    for part in parts {
        match part {
            Part::Line(line) => rows.push(format!("{margin}{}", print_line(line))),
            Part::Stage(happens) => rows.push(format!("{margin}[{happens}]")),
            Part::Fork(fork) => {
                rows.push(format!("{margin}{}", fork.asks));

                for way in &fork.ways {
                    rows.push(format!("{margin}  > {}", way.label));
                    print_parts(&way.parts, depth + 1, rows);
                }
            }
        }
    }
}

fn print_line(line: &Line) -> String {
    let how = line.how.as_ref().map(|how| format!(" ({how})")).unwrap_or_default();
    let by = match (line.locked, line.by) {
        (true, _) => "  * locked",
        (_, Some(Author::Owner)) => "  * the owner's",
        _ => "",
    };
    let changed = if line.changed { ", and changed since" } else { "" };

    format!("{:<7} {}: {}{how}{by}{changed}", line.id, line.speaker, line.says)
}
