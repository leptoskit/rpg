//! Compares the things in the content with the models they are.
//!
//! The models are not in the repository. `docs/places.md` has a table of every
//! part of the Landing that can move, with the names of its nodes and where each
//! one is, and that is what the content is held to.

use std::collections::BTreeMap;

use rpg_core::{Model, Place, Vec3};

use crate::files::{self, Library};

/// The page with the table, from the content folder.
const PAGE: &str = "../docs/places.md";

/// The heading that the table is under, and the model it is about.
const HEADING: &str = "### What moves at the Landing";
const MODEL: &str = "landing";

/// How far from its model a thing can be, in metres. What he reaches for is
/// rarely right at the point it turns about.
const CLOSE: f64 = 0.5;

/// Where each node is: metres right, up and back from the model's origin, as in
/// glTF. `None` when the table doesn't say.
type Nodes = BTreeMap<String, Option<[f64; 3]>>;

/// Everything about the things' nodes that doesn't agree with the table.
pub(crate) fn check(library: &Library) -> Vec<String> {
    let places = library.content.places.values();
    let is_modelled = |place: &&Place| place.things.values().any(|thing| thing.node.is_some());
    let places: Vec<&Place> = places.filter(is_modelled).collect();

    if places.is_empty() {
        return Vec::new();
    }

    // Without the table nobody can tell, and that is not the same as being right.
    let nodes = match files::read_text(&library.folder.join(PAGE)).and_then(|page| read_table(&page)) {
        Ok(nodes) => nodes,
        Err(problem) => return vec![problem],
    };

    places.into_iter().flat_map(|place| check_place(place, &nodes)).collect()
}

fn check_place(place: &Place, nodes: &Nodes) -> Vec<String> {
    let mut problems = Vec::new();
    let origin = place.models.get(MODEL).and_then(|model| Some((model, place.spots.get(&model.origin)?.at)));

    let Some((model, origin)) = origin else {
        return vec![format!("{} has things with a `node`, and no [model.{MODEL}] to find them in", place.name)];
    };

    for (id, thing) in &place.things {
        let shown = thing.shows.values().flatten().filter_map(|shown| shown.node.as_ref());

        for node in thing.node.iter().chain(shown).filter(|node| !nodes.contains_key(*node)) {
            problems.push(format!("{id}: the table in docs/places.md has no \"{node}\""));
        }

        let Some((node, at)) = thing.node.as_ref().and_then(|node| nodes.get_key_value(node)) else {
            continue;
        };

        let Some(at) = at else {
            problems.push(format!("{id}: the table in docs/places.md doesn't say where \"{node}\" is"));
            continue;
        };

        let at = on_the_map(model, origin, *at);
        let far = thing.at.distance(at);

        if far > CLOSE {
            problems.push(format!(
                "{id} is {far:.2} m from its model, \"{node}\", which is at [{:.2}, {:.2}]. {CLOSE} m is the most",
                at.x, at.y
            ));
        }
    }

    problems
}

/// Turns a point in a model into a point on the map.
fn on_the_map(model: &Model, origin: Vec3, [right, up, back]: [f64; 3]) -> Vec3 {
    let (sin, cos) = model.bearing.to_radians().sin_cos();
    // Its far side is at (sin, cos), and its right is a quarter turn on from there.
    Vec3::new(origin.x + right * cos - back * sin, origin.y - right * sin - back * cos, origin.z + up)
}

/// Reads the table under [`HEADING`].
fn read_table(page: &str) -> Result<Nodes, String> {
    let section = page.split_once(HEADING).map(|(_, rest)| rest.split("\n## ").next().unwrap_or(rest));
    let section = section.ok_or_else(|| format!("docs/places.md has no \"{HEADING}\""))?;
    let mut rows = section.lines().filter(|line| line.starts_with('|')).map(cells);
    let header = rows.next().unwrap_or_default();
    let column = |name: &str| header.iter().position(|cell| *cell == name);

    let (Some(node), Some(pivot)) = (column("Root node"), column("Pivot")) else {
        return Err(format!("the table under \"{HEADING}\" in docs/places.md needs \"Root node\" and \"Pivot\""));
    };

    let mut nodes = Nodes::new();

    for row in rows {
        let (Some(names), Some(pivot)) = (row.get(node), row.get(pivot)) else {
            continue;
        };

        // A name is between backquotes, and a row can have several.
        nodes.extend(names.split('`').skip(1).step_by(2).map(|name| (name.to_owned(), last_point(pivot))));
    }

    Ok(nodes)
}

fn cells(row: &str) -> Vec<&str> {
    row.trim_matches('|').split('|').map(str::trim).collect()
}

/// The last three numbers in brackets. If there are others before them, those
/// are from somewhere nearer than the model's origin.
fn last_point(text: &str) -> Option<[f64; 3]> {
    let in_brackets = text.split('(').skip(1).filter_map(|part| part.split_once(')'));
    let numbers = in_brackets.map(|(inside, _)| {
        let numbers = inside.split(',').map(|number| number.trim().replace('−', "-").parse().ok());

        numbers.collect::<Option<Vec<f64>>>()?.try_into().ok()
    });

    numbers.flatten().last()
}
