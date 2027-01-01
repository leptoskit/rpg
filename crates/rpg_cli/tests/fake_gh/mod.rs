//! A `gh` for the tests, which keeps its issues in a file and has no network.
//!
//! It is called `gh` in a folder of the test's own, which comes first in the
//! path. It knows what `rpg mark` asks for, and fails on anything else.
//!
//! It is as awkward as GitHub: a list with `--label` comes from a search that
//! hasn't heard of anything yet, and a list has a hundred comments of each
//! issue at most. `fails` in its file says which command stops working, and
//! from which time on.

use std::io::Read as _;
use std::process::ExitCode;
use std::{env, fs};

use serde_json::{Value, json};

/// How many comments a list has of each issue.
const FIRST_COMMENTS: usize = 100;

pub(crate) fn main() -> ExitCode {
    let list = env::var("FAKE_GH").expect("where the issues are");
    let read = || fs::read_to_string(&list).ok().and_then(|text| serde_json::from_str(&text).ok());
    let mut all: Value =
        read().unwrap_or_else(|| json!({ "issues": [], "labels": [{ "name": "bug" }], "asked": [], "fails": {} }));
    let arguments: Vec<String> = env::args().skip(1).collect();
    let after = |name: &str| {
        let at = arguments.iter().position(|argument| argument == name).unwrap_or_else(|| panic!("no {name}"));

        arguments[at + 1].clone()
    };
    let text = || {
        assert_eq!(after("--body-file"), "-");
        let mut text = String::new();
        std::io::stdin().read_to_string(&mut text).expect("text");

        text
    };

    // With only the name of the repository, `GH_HOST` decides where it is.
    assert_eq!(after("--repo"), "github.com/leptoskit/rpg");
    let asked = format!("{} {}", arguments[0], arguments[1]);
    all["asked"].as_array_mut().expect("a list").push(json!(asked));
    let times = all["asked"].as_array().expect("a list").iter().filter(|other| **other == *asked).count() as u64;

    if all["fails"][&asked].as_u64().is_some_and(|from| times >= from) {
        fs::write(list, all.to_string()).expect("the issues are kept");
        eprintln!("the network has gone");

        return ExitCode::FAILURE;
    }

    match asked.as_str() {
        "issue list" if arguments.iter().any(|argument| argument == "--label") => println!("[]"),
        "issue list" => {
            let mut issues = all["issues"].clone();

            for issue in issues.as_array_mut().expect("a list") {
                issue["comments"].as_array_mut().expect("a list").truncate(FIRST_COMMENTS);
            }

            println!("{issues}");
        }
        "issue view" => {
            let nth: usize = arguments[2].parse().expect("a number");
            println!("{}", json!({ "comments": all["issues"][nth - 1]["comments"] }));
        }
        "label list" => println!("{}", all["labels"]),
        "label create" => {
            let labels = all["labels"].as_array_mut().expect("a list");
            assert!(!labels.iter().any(|label| label["name"] == arguments[2]), "it is there already");
            labels.push(json!({ "name": arguments[2] }));
        }
        "issue create" => {
            let issues = all["issues"].as_array_mut().expect("a list");
            let number = issues.len() + 1;
            issues.push(json!({
                "number": number,
                "title": after("--title"),
                "state": "OPEN",
                "body": text(),
                "labels": labels(&after("--label")),
                "assignees": [],
                "comments": [],
            }));
            println!("https://github.com/leptoskit/rpg/issues/{number}");
        }
        "issue comment" => {
            let nth: usize = arguments[2].parse().expect("a number");
            let comments = all["issues"][nth - 1]["comments"].as_array_mut().expect("an issue");
            comments.push(json!({ "body": text(), "authorAssociation": "OWNER" }));
        }
        "issue edit" => {
            let nth: usize = arguments[2].parse().expect("a number");
            let there = all["issues"][nth - 1]["labels"].as_array_mut().expect("an issue");

            for label in labels(&after("--add-label")) {
                if !there.contains(&label) {
                    there.push(label);
                }
            }
        }
        other => panic!("rpg asked for `gh {other}`"),
    }

    fs::write(list, all.to_string()).expect("the issues are kept");

    ExitCode::SUCCESS
}

fn labels(names: &str) -> Vec<Value> {
    names.split(',').map(|name| json!({ "name": name })).collect()
}
