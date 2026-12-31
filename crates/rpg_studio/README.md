# `rpg-studio`

The quests as a script, in a browser. Read them, change a line, and lock it when it is finished. Your words go into the quest file, marked as yours.

```sh
mbx run --release --manifest-path crates/rpg_studio/Cargo.toml
```

It builds the page, prints an address, and waits. Open the address. It is new each time, and `Ctrl+C` stops it.

It needs [`leptoskit`](https://leptoskit.dev) 0.5.2 to build the page.

| Key | On a line | In a line that is open |
| --- | --- | --- |
| `Enter` | Opens it | Saves it |
| `Esc` | | Puts it back |
| `↑` `↓` | Go to the next one | Move in the words |
| `N` | Goes to the next draft | |
| `L` | Locks it, or unlocks it | |

A **draft** is a line that nobody has said they wrote. Saving a line makes it yours. Locking one says that it is finished, whoever wrote it.

Every edit is checked before it is written, which takes a few seconds, because the story is played to see that it still works. If the file has changed since the page read it, nothing is written, and the page shows both versions.

`docs/story/prologue.md` has the same lines. The studio doesn't write there. It says which row has to change, and `rpg check` fails until it has.

## How it is made

| Where | What |
| --- | --- |
| `src/page.rs` | The page, and what its keys do |
| `src/words.rs` | The editor for the words, which is Canvist |
| `src/web.rs` | The page in a browser, and how it asks the server |
| `src/ask.rs` | What it can ask |
| `src/server.rs` | The server, and who it lets in |

It has no rules of its own. [`rpg_script`](../rpg_script) decides what may be written, and [`rpg script`](../rpg_cli/README.md) does the same from the command line.

## Who it lets in

The server writes files, so another website that is open in another tab must not be able to reach it.

- It listens on `127.0.0.1`, so nobody on the network can.
- The address starts with 128 random bits, made when it starts. Without them it refuses everything, the page included. They are not in a cookie, so a browser never adds them for somebody else.
- A request that changes something has to come from this page's own origin. One that only reads may leave the origin out, because browsers do.
- It has to have been sent to `127.0.0.1` by that name. A website can't point a name of its own here.
- It writes `content/quests/*.toml` and `content/lines.toml`, and nothing else. A link that leads out of the folder is refused.

It doesn't protect you from a program on your own machine that runs as you. That can change the files without asking.

## Tests

```sh
cd crates/rpg_studio && mbx test
```
