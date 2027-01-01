//! The same answers, in words.

use rpg_core::{
    Content, Event, HERO, Happened, Near, Pace, PersonView, Ripple, State, TICKS_PER_SECOND, TimeOfDay, Vec3,
};

/// How far off a thing can be and still be worth a mention, in metres.
const NEARBY: f64 = 12.0;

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
        Event::ChoiceOffered { prompt, options, .. } => format!("{prompt}\n{}", list(content, options)),
        Event::Chose { picked, .. } => match content.words(picked) {
            Some(words) => format!("He picks \"{words}\""),
            None => format!("He picks {}.", content.name(picked)),
        },
        Event::QuestStep { quest, step } => format!("Quest {quest} is now at \"{step}\"."),
        Event::Remembered { flag } => format!("The world will remember: {}", content.flags.get(flag)?),
        Event::Gained { item } => format!("He now has {}.", content.name(item)),
        Event::Lost { item } => format!("He no longer has {}.", content.name(item)),
        Event::LeavesShut { plant, by } => {
            format!("SHUT: {}. It was {}.", content.name(plant), content.name(by))
        }
        Event::LeafOpened { plant } => format!("OPEN: one leaf ({plant})."),
        Event::Did { who, verb, on, is, .. } => {
            let now = is.as_ref().map(|is| format!(", now {is}")).unwrap_or_default();
            let by = if who == HERO { "DONE".to_owned() } else { format!("{} DOES IT TOO", name(who)) };

            format!("{by}: {verb}, {}{now}.", content.name(on))
        }
        Event::Began { verb, on } => format!("HOLDING: {verb}, {}.", content.name(on)),
        Event::LetGo { verb, on } => format!("LET GO: {verb}, {}. Too soon, so nothing has changed.", content.name(on)),
        Event::Became { on, is, .. } => format!("{} is now {is}.", name(on)),
        Event::JumpedDown { from, .. } => format!("He jumps down from {}.", content.name(from)),
        Event::CameToRest { thing, at } => format!("{} comes to rest at {:.1}, {:.1}.", name(thing), at.x, at.y),
        Event::Slid { thing, at, by, .. } => {
            format!("{} scrapes along to {:.1}, {:.1}{}.", name(thing), at.x, at.y, because_of(content, by))
        }
        Event::WentOver { thing, at, way, seconds, by, .. } => format!(
            "{} goes over to the {}{}. It lands at {:.1}, {:.1} after {seconds:.2} s.",
            name(thing),
            bearing(*way),
            because_of(content, by),
            at.x,
            at.y
        ),
        Event::StoodUp { thing, by: Some(by), .. } => format!("{} sets {} up again.", name(by), content.name(thing)),
        Event::StoodUp { thing, by: None, .. } => format!("{} stands again.", name(thing)),
        Event::Heard { from, sound } => format!("SOUND: {sound}. Look to {}.", content.name(from)),
        Event::LightChanged { to } => format!("The light turns to {}.", light(*to)),
        Event::Ordered { who, doing, why } => format!("{} is {doing}. {why}", name(who)),
        Event::Arrived { who, at } if who == HERO => format!("He gets to {}.", content.name(at)),
        Event::Seen { at, sight } => format!("SIGHT: {sight}. Look to {}.", content.name(at)),
        Event::SceneBroken { .. } => "He is too far off. They will wait for him.".to_owned(),
        Event::SceneResumed { .. } => "He is back, and they go on.".to_owned(),
        Event::Refused { action, why } => format!("Cannot \"{action}\": {why}"),
        Event::Arrived { .. } | Event::SceneStarted { .. } | Event::SceneEnded { .. } | Event::Rippled { .. } => {
            return None;
        }
    })
}

/// Who or what pushed it.
fn because_of(content: &Content, by: &Option<String>) -> String {
    by.as_ref().map(|by| format!(", because of {}", content.name(by))).unwrap_or_default()
}

/// The closest of the eight directions.
fn bearing(way: Vec3) -> String {
    let part = |metres: f64, one, other| match metres {
        ..-0.38 => other,
        0.38.. => one,
        _ => "",
    };

    format!("{}{}", part(way.y, "north", "south"), part(way.x, "east", "west"))
}

/// Options in words get the number that `choose` takes. The rest are to look at.
fn list(content: &Content, options: &[String]) -> String {
    let lines = options.iter().enumerate().map(|(index, id)| match content.words(id) {
        Some(words) => format!("             {}. {words}{}", index + 1, or_look(content.marks(id))),
        None => format!("             look at {id:<9} {}", content.name(id)),
    });

    lines.collect::<Vec<_>>().join("\n")
}

fn or_look(marks: &[String]) -> String {
    if marks.is_empty() { String::new() } else { format!("  (or look at {})", marks.join(" or ")) }
}

fn light(time: TimeOfDay) -> String {
    serde_json::json!(time).as_str().unwrap_or_default().replace('_', " ")
}

/// What a player needs to know to take the next step.
pub(crate) fn moment(content: &Content, state: &State) -> String {
    let view = state.view(content);
    let mut lines = Vec::new();

    lines.push(format!(
        "--- {:.1} s, day {}, {}, in {}",
        view.seconds,
        view.day,
        light(view.time_of_day),
        content.place(state).name
    ));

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

    // There are too many to list all of them. `--json` does.
    let is_near = |at: Vec3| at.distance(state.hero().at) <= NEARBY;

    for thing in view.things.iter().filter(|thing| is_near(thing.at)) {
        let is = thing.is.as_ref().map(|is| format!(" is {is}")).unwrap_or_default();
        let lies = thing.over.map(|way| format!(", with its top to the {}", bearing(way))).unwrap_or_default();
        lines.push(format!("{}{is}, at {:.1}, {:.1}{lies}", name(content, &thing.id), thing.at.x, thing.at.y));
    }

    for quest in &view.quests {
        lines.push(format!("Quest: {}, at \"{}\". {}", quest.title, quest.step, quest.journal.join(" ")));
    }

    if let Some(scene) = &view.scene {
        lines.extend(
            content.line(&scene.at).map(|line| format!("{} is saying: \"{}\"", name(content, &line.who), line.says)),
        );

        lines.extend(scene.options.iter().enumerate().map(|(index, option)| {
            let mark = if option.current { '>' } else { ' ' };

            match &option.words {
                Some(words) => format!("  {mark} {}. {words}{}", index + 1, or_look(&option.looks)),
                None => format!("  {mark} look at {}", option.id),
            }
        }));
    }

    if let Some([held, whole]) = view.held_seconds {
        lines.push(format!("The button is down: {held:.1} of {whole:.1} s. `release` lets go."));
    }

    // Naming the verb only helps when there is more than one.
    let several = view.prompts.len() > 1;

    lines.extend(view.prompts.iter().map(|prompt| {
        let button = if prompt.hold_ticks > 0 { "hold" } else { "use" };
        let is_shared = view.prompts.iter().filter(|other| other.verb == prompt.verb).count() > 1;
        let verb = if is_shared { &prompt.id } else { &prompt.verb };
        let verb = if several { format!(" {verb}") } else { String::new() };

        format!("[{button}{verb}] {}  ({})", prompt.text, prompt.target)
    }));

    if let Some(id) = state.in_hand(HERO) {
        lines.push(format!("He has {} in his hand. `put down` leaves it here.", content.name(id)));
    }

    if view.away {
        lines.push("They have stopped talking. They are waiting for him to come back.".to_owned());
    }

    if !view.free {
        lines.push("He has to stay for this. He can look.".to_owned());
    }

    lines.join("\n")
}

/// Everything that can be done, and what the hands do.
pub(crate) fn doings(content: &Content) -> String {
    let doings = content.doings();
    let entries = doings.iter().map(|doing| {
        let things: Vec<&str> = doing.on.iter().map(|on| content.name(on)).collect();
        let held =
            if doing.hold_seconds > 0.0 { format!(", held for {:.1} s", doing.hold_seconds) } else { String::new() };
        let water = if doing.ripples.is_empty() {
            String::new()
        } else {
            format!("\n    water    {}", doing.ripples.iter().map(|touch| ripple(touch)).collect::<Vec<_>>().join("; "))
        };
        let hers = doing.copied.map(|hands| format!("\n    copied   {hands}")).unwrap_or_default();

        format!(
            "{} ({}{held})\n    button   {}\n    on       {}\n    hands    {}{water}{hers}",
            doing.id,
            doing.verb,
            doing.prompt,
            things.join(", "),
            doing.hands
        )
    });

    entries.collect::<Vec<_>>().join("\n\n")
}

/// One touch on the water.
fn ripple(ripple: &Ripple) -> String {
    let Ripple { radius, speed, away, short, after, .. } = ripple;
    let mut parts = vec![format!("{radius} m")];

    if *speed != 0.0 {
        parts.push(format!("{} at {} m/s", if *speed > 0.0 { "up" } else { "down" }, speed.abs()));
    }

    if *away != 0.0 {
        parts.push(format!("{} him at {} m/s", if *away > 0.0 { "away from" } else { "towards" }, away.abs()));
    }

    if *short > 0.0 {
        parts.push(format!("{short} m short"));
    }

    if *after > 0.0 {
        parts.push(format!("after {after} s"));
    }

    parts.join(", ")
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
