//! A `gh` for the tests, which keeps its issues in a file and has no network.
//!
//! It is called `gh` in a folder of the test's own, which comes first in the
//! path. It knows what `rpg mark` asks for, and fails on anything else.

use std::io::Read as _;
use std::{env, fs};

use serde_json::{Value, json};

fn main() {
    let list = env::var("FAKE_GH").expect("where the issues are");
    let read = || fs::read_to_string(&list).ok().and_then(|text| serde_json::from_str(&text).ok());
    let mut all: Value = read().unwrap_or_else(|| json!({ "issues": [], "labels": [{ "name": "bug" }], "asked": [] }));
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

    assert_eq!(after("--repo"), "leptoskit/rpg");
    let asked = format!("{} {}", arguments[0], arguments[1]);
    all["asked"].as_array_mut().expect("a list").push(json!(asked));

    match asked.as_str() {
        "issue list" => println!("{}", all["issues"]),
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
                "labels": after("--label"),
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
        "issue edit" => assert!(!after("--add-label").is_empty()),
        other => panic!("rpg asked for `gh {other}`"),
    }

    fs::write(list, all.to_string()).expect("the issues are kept");
}
