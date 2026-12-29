//! A map made of letters.

use std::collections::BTreeMap;

use rpg_core::{Content, Leaf, State, Vec3};

/// How many letters across.
const COLUMNS: u32 = 72;

/// How many rows. A letter is about twice as tall as it is wide, so each row
/// covers twice the ground of a column.
const ROWS: u32 = 30;

/// The part of the ground being drawn.
struct Window {
    west: f64,
    north: f64,
    column: f64,
    row: f64,
}

impl Window {
    /// The column and row a point falls in.
    fn cell(&self, at: Vec3) -> Option<(u32, u32)> {
        let index = |from: f64, size: f64, count: u32| (0..count).find(|index| from < f64::from(index + 1) * size);
        let (east, south) = (at.x - self.west, self.north - at.y);

        if east < 0.0 || south < 0.0 {
            return None;
        }

        Some((index(east, self.column, COLUMNS)?, index(south, self.row, ROWS)?))
    }

    fn middle(&self, column: u32, row: u32) -> Vec3 {
        let east = (f64::from(column) + 0.5) * self.column;
        let south = (f64::from(row) + 0.5) * self.row;

        Vec3::new(self.west + east, self.north - south, 0.0)
    }
}

/// Draws the ground around a point, `width` metres across, or the whole map.
pub(crate) fn draw(state: &State, content: &Content, around: Option<(Vec3, f64)>) -> String {
    let place = content.place(state);
    let whole = (Vec3::new(place.size[0] / 2.0, place.size[1] / 2.0, 0.0), place.size[0].max(place.size[1]) * 1.2);
    let (middle, width) = around.unwrap_or(whole);
    let column = width / f64::from(COLUMNS);
    let row = column * 2.0;
    let window = Window { west: middle.x - width / 2.0, north: middle.y + row * f64::from(ROWS) / 2.0, column, row };

    let mut cells = ground(place, &window);
    let mut legend = Vec::new();

    for spots in place.paths.values() {
        draw_path(spots.iter().filter_map(|spot| Some(place.spots.get(spot)?.at)), &window, &mut cells);
    }

    let landmarks: BTreeMap<u32, _> = place.spots.values().filter_map(|spot| Some((spot.number?, spot))).collect();

    for (number, spot) in landmarks {
        if let Some(cell) = window.cell(spot.at) {
            // 10 and 11 have to be one letter, so they are A and B.
            let mark = char::from_digit(number, 36).unwrap_or('?').to_ascii_uppercase();
            cells.insert(cell, mark);
            legend.push(format!("{mark} {}", spot.name));
        }
    }

    for (id, plants) in &state.plants {
        let Some(patch) = place.patches.get(id) else {
            continue;
        };

        for (leaf, root) in plants.leaves.iter().zip(&patch.leaves) {
            let mark = match leaf {
                Leaf::Open => '*',
                Leaf::Shut => ',',
                Leaf::Taken => continue,
            };

            if let Some(cell) = window.cell(*root) {
                cells.insert(cell, mark);
            }
        }
    }

    for (who, person) in &state.cast {
        if let (Some(cell), Some(entry)) = (window.cell(person.at), content.cast.get(who)) {
            cells.insert(cell, entry.glyph);
            legend.push(format!("{} {}", entry.glyph, entry.name));
        }
    }

    let rows: Vec<String> = (0..ROWS)
        .map(|row| (0..COLUMNS).map(|column| cells.get(&(column, row)).copied().unwrap_or(' ')).collect::<String>())
        .map(|row| row.trim_end().to_owned())
        .collect();

    format!(
        "{}\n\n{}\n~ water   # solid   . path   * open leaf   , shut leaf\nOne letter is {column:.1} m wide and {row:.1} m tall. North is up.",
        rows.join("\n"),
        legend.join("   "),
    )
}

fn ground(place: &rpg_core::Place, window: &Window) -> BTreeMap<(u32, u32), char> {
    let mut cells = BTreeMap::new();

    for row in 0..ROWS {
        for column in 0..COLUMNS {
            let at = window.middle(column, row);
            let is_off_the_map = at.x < 0.0 || at.y < 0.0 || at.x > place.size[0] || at.y > place.size[1];

            if is_off_the_map {
                continue;
            }

            if let Some(obstacle) = place.obstacles.iter().find(|obstacle| obstacle.shape.contains(at)) {
                cells.insert((column, row), if obstacle.water { '~' } else { '#' });
            }
        }
    }

    cells
}

/// Dots along a line of spots, half a column apart, wherever nothing is solid.
fn draw_path(spots: impl Iterator<Item = Vec3>, window: &Window, cells: &mut BTreeMap<(u32, u32), char>) {
    let spots: Vec<Vec3> = spots.collect();

    for pair in spots.windows(2) {
        let [mut at, to] = [pair[0], pair[1]];

        while let Some(direction) = at.direction_to(to).filter(|_| at.distance(to) > window.column) {
            at = at.along(direction, window.column / 2.0);

            if let Some(cell) = window.cell(at) {
                cells.entry(cell).or_insert('.');
            }
        }
    }
}
