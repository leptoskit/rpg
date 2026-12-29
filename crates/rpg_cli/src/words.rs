//! The same answers, in words.

use rpg_core::{Content, Event, HERO, Happened, Near, Pace, PersonView, State, TICKS_PER_SECOND};

/// One line for each event.
pub(crate) fn events(content: &Content, events: &[Happened]) -> Vec<String> {
    events
        .iter()
        .filter_map(|happened| {
            let text = event(content, &happened.event)?;
            let seconds = happened.tick as f64 / f64::from(TICKS_PER_SECOND);

            Some(format!("{seconds:>7.1} s  {text}"))
        })
        .collect()
}

/// `None` for the few that only matter to a program. `--json` has them all.
fn event(content: &Content, event: &Event) -> Option<String> {
    let name = |id: &str| name(content, id);

    Some(match event {
        Event::Said { line, who } => {
            let line = content.line(line)?;
            let how = line.how.as_ref().map(|how| format!(" ({how})")).unwrap_or_default();

            format!("{}: \"{}\"{how}  [{}]", name(who), line.says, line.id)
        }
        Event::ChoiceOffered { prompt, options, .. } => {
            format!("Look at one of these, then use \"{prompt}\"\n{}", list(content, options))
        }
        Event::Chose { picked, .. } => format!("He picks {}.", content.name(picked)),
        Event::QuestStep { quest, step } => format!("Quest {quest} is now at \"{step}\"."),
        Event::Remembered { flag } => format!("The world will remember: {}", content.flags.get(flag)?),
        Event::Gained { item } => format!("He now has {}.", content.name(item)),
        Event::Lost { item } => format!("He gives up {}.", content.name(item)),
        Event::LeavesShut { plant, by } => {
            format!("SHUT: {}. It was {}.", content.name(plant), content.name(by))
        }
        Event::LeafOpened { plant } => format!("OPEN: one leaf ({plant})."),
        Event::Ordered { who, doing, why } => format!("{} is {doing}. {why}", name(who)),
        Event::Arrived { who, at } if who == HERO => format!("He gets to {}.", content.name(at)),
        Event::SceneBroken { .. } => "They look away. The scene will start again.".to_owned(),
        Event::Refused { action, why } => format!("Cannot \"{action}\": {why}"),
        Event::Arrived { .. } | Event::SceneStarted { .. } | Event::SceneEnded { .. } => return None,
    })
}

fn list(content: &Content, options: &[String]) -> String {
    let lines: Vec<String> = options.iter().map(|id| format!("             {id:<10} {}", content.name(id))).collect();

    lines.join("\n")
}

/// What a player needs to know to take the next step.
pub(crate) fn moment(content: &Content, state: &State) -> String {
    let view = state.view(content);
    let mut lines = Vec::new();

    let light = serde_json::json!(view.time_of_day).as_str().unwrap_or_default().replace('_', " ");
    lines.push(format!("--- {:.1} s, day {}, {light}, in {}", view.seconds, view.day, content.place(state).name));

    if let Some(hero) = view.cast.iter().find(|person| person.id == HERO) {
        let sees = hero.looking_at.as_deref().map_or("nothing in particular", |id| content.name(id));
        lines.push(format!("The boy: {}, {}, looking at {sees}.", moving(content, hero), whereabouts(content, hero)));
    }

    for plant in &view.plants {
        let waiting = plant.opens_in_seconds.map(|left| format!(". The first opens after {left:.1} still seconds"));
        lines.push(format!(
            "{}: {} open, {} shut{}",
            name(content, &plant.id),
            plant.open,
            plant.shut,
            waiting.unwrap_or_default()
        ));
    }

    for quest in &view.quests {
        lines.push(format!("Quest: {}, at \"{}\". {}", quest.title, quest.step, quest.journal.join(" ")));
    }

    if let Some(scene) = &view.scene {
        lines.extend(
            content.line(&scene.at).map(|line| format!("{} is saying: \"{}\"", name(content, &line.who), line.says)),
        );

        if !scene.options.is_empty() {
            lines.push(format!("Choose one by looking at it: {}", scene.options.join(", ")));
        }
    }

    if let Some(prompt) = view.prompt {
        lines.push(format!("[use] {}  ({})", prompt.text, prompt.target));
    }

    if !view.free {
        lines.push("He has to stay for this. He can look.".to_owned());
    }

    lines.join("\n")
}

/// Everything about one person.
pub(crate) fn person(content: &Content, person: &PersonView) -> String {
    let carrying: Vec<&str> = person.carrying.iter().map(|item| content.name(item)).collect();
    let looking_at = person.looking_at.as_deref().map_or("nothing in particular", |id| content.name(id));
    let mut lines = vec![
        format!("{} ({})", capitalised(&person.name), person.id),
        format!("    doing    {}", person.doing),
        format!("    why      {}", person.why),
        format!("    where    {:.1}, {:.1}: {}", person.at.x, person.at.y, whereabouts(content, person)),
        format!("    moving   {}", moving(content, person)),
        format!("    looking  at {looking_at}"),
    ];

    if !carrying.is_empty() {
        lines.push(format!("    has      {}", carrying.join(", ")));
    }

    lines.join("\n")
}

fn whereabouts(content: &Content, person: &PersonView) -> String {
    match &person.near {
        Some(Near { id, metres }) if *metres <= 0.5 => format!("at {}", content.name(id)),
        Some(Near { id, metres }) => format!("{metres:.1} m from {}", content.name(id)),
        None => "nowhere with a name".to_owned(),
    }
}

fn moving(content: &Content, person: &PersonView) -> String {
    let how = match person.pace {
        None => return format!("standing still for {:.1} s", person.still_seconds),
        Some(Pace::Walk) => "walking",
        Some(Pace::Trot) => "trotting",
        Some(Pace::Run) => "running",
    };
    let heading = person.heading.as_ref().map(ToString::to_string).unwrap_or_default();

    format!("{how} to {}", content.name(&heading))
}

/// What to call something, at the start of a sentence.
fn name(content: &Content, id: &str) -> String {
    capitalised(content.name(id))
}

fn capitalised(text: &str) -> String {
    let mut letters = text.chars();

    letters.next().map(|first| first.to_uppercase().collect::<String>() + letters.as_str()).unwrap_or_default()
}
