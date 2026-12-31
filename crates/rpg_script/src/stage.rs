//! What happens between the lines, in plain words.

use rpg_core::Content;
use toml_edit::{InlineTable, Value};

use crate::script::words;

/// One beat that isn't spoken, as a sentence.
pub(crate) fn describe(content: &Content, beat: &InlineTable) -> String {
    let text = |key: &str| beat.get(key).and_then(Value::as_str);
    let name = |key: &str| text(key).map_or("", |id| content.name(id));
    let seconds = beat.get("seconds").and_then(number);
    // The writers always put what kind of beat it is first.
    let Some((kind, value)) = beat.iter().next() else {
        return String::new();
    };

    match kind {
        "order" => {
            let comes_in = if beat.contains_key("enters") { " comes in," } else { " is" };
            let carrying = text("carries").map(|item| format!(", with {}", content.name(item))).unwrap_or_default();

            format!("{}{comes_in} {}{carrying}.", capitalised(name("order")), text("doing").unwrap_or_default())
        }
        "wait" => {
            let until = words(beat.get("until").and_then(Value::as_array)).join(", ");

            match (until.is_empty(), seconds) {
                (false, Some(seconds)) => format!("Nothing more, until this has been true for {seconds} s: {until}."),
                (false, None) => format!("Nothing more, until: {until}."),
                (true, seconds) => format!("A pause of {} s.", seconds.unwrap_or_default()),
            }
        }
        "quest" => format!("The quest goes on to \u{201c}{}\u{201d}.", text("step").unwrap_or_default()),
        "set" => {
            let flag = text("set").unwrap_or_default();

            format!("The world remembers: {}", content.flags.get(flag).map_or(flag, String::as_str))
        }
        "give" => format!("He is given {}.", name("give")),
        "take" => match text("to") {
            Some(who) => format!("He hands over {}, to {}.", name("take"), content.name(who)),
            None => format!("He no longer has {}.", name("take")),
        },
        "becomes" => {
            let is = text("becomes").unwrap_or_default().replace('_', " ");

            format!("{} is now {is}.", capitalised(name("on")))
        }
        "hear" => format!("A sound, from {}: {}.", name("hear"), text("sound").unwrap_or_default()),
        "see" => format!("To see, at {}: {}.", name("see"), text("sight").unwrap_or_default()),
        "startle" => format!("Something frightens {}.", name("startle")),
        "ripple" => format!("The water stirs at {}.", name("ripple")),
        "light" => format!("The light turns to {}.", text("light").unwrap_or_default().replace('_', " ")),
        "holds" => match (value.as_bool(), value.as_str().and_then(|near| near.split_once(' '))) {
            (Some(false), _) => "He can go where he likes.".to_owned(),
            (_, Some((who, metres))) => format!("He can go {metres} m from {}, and no further.", content.name(who)),
            _ => "He has to stay for this. He can look.".to_owned(),
        },
        // Better the entry itself than a guess at what it means.
        _ => beat.to_string().trim().to_owned(),
    }
}

fn number(value: &Value) -> Option<f64> {
    value.as_float().or_else(|| value.as_integer().and_then(|whole| i32::try_from(whole).ok()).map(f64::from))
}

/// What to call something, at the start of a sentence.
pub(crate) fn capitalised(text: &str) -> String {
    let mut letters = text.chars();

    letters.next().map(|first| first.to_uppercase().collect::<String>() + letters.as_str()).unwrap_or_default()
}
