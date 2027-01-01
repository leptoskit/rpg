# `rpg-studio`

The quests as a script, in a browser. Read them, change a line, and lock it when it is finished. Your words go into the quest file, marked as yours. Say which lines are wrong, and sort everything that was marked.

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
| `D` | Says that you don't like it | |

A **draft** is a line that nobody has said they wrote. Saving a line makes it yours. Locking one says that it is finished, whoever wrote it.

Every edit is checked before it is written, which takes a few seconds, because the story is played to see that it still works. If the file has changed since the page read it, nothing is written, and the page shows both versions.

`docs/story/prologue.md` has the same lines, so saving changes that row too. The quest file, the page and `content/lines.toml` all change, or none of them does. A row that can't be changed safely stops the save, and you are told which one it is. That happens when it already says something else than the quest.

## Marks

**`D` on a line, or *I don't like this* in an open one,** asks what is wrong with it. That makes a mark, which waits under **Marks** with those that the game and the automatic player have left in `out/marks/`.

| Key on a mark | |
| --- | --- |
| `Enter` | Changes what it says |
| `J` | Joins its group with another. Press it on one, and then on the other |
| `O` | Takes it out of its group |
| `Delete` | Throws it away, into `out/marks/thrown/` |
| `S` | Shows, word for word, what sending its group would make public |

**Nothing is sent unless you start it with `--public`:**

```sh
mbx run --release --manifest-path crates/rpg_studio/Cargo.toml -- --public
```

Then what `S` shows has a button that sends exactly that, as an issue that anybody can read. If anything has changed since you read it, nothing is sent. If something in it is private, such as the place of a file, it isn't even shown, and you are told what it is. The system, the graphics card and the size of the window that a mark was made on are never sent, and stay in its file.

If a mark is in an issue already, because the answer never came back, `S` says which one, and the button only puts it away. If sending breaks half-way, the page says which issues anybody can read by then.

## What an AI rewrote

```sh
mbx run --release --manifest-path crates/rpg_studio/Cargo.toml -- --compare origin/main
```

That opens on **Changes**: only the lines that differ since this branch left `main`, the old above the new, with or without a commit. `K` keeps the new words, `P` puts the old ones back, and `Enter` opens the line to write it yourself. Keeping only takes a line off the page: its words are in the file already. It comes back if they change again, or when the page is opened again.

## How it is made

| Where | What |
| --- | --- |
| `src/page.rs` | The page, and what its keys do |
| `src/marks.rs` | The marks, and sorting them |
| `src/compare.rs` | The lines that differ |
| `src/words.rs` | The editor for the words, which is Canvist |
| `src/web.rs` | The page in a browser, and how it asks the server |
| `src/ask.rs` | What it can ask |
| `src/server.rs` | The server, and who it lets in |

It has no rules of its own. [`rpg_script`](../rpg_script) decides what may be written about a line, [`rpg_mark`](../rpg_mark) keeps and sends the marks, and [`rpg script` and `rpg mark`](../rpg_cli/README.md) do the same from the command line.

## Who it lets in

The server writes files, so another website that is open in another tab must not be able to reach it.

- It listens on `127.0.0.1`, so nobody on the network can.
- The address starts with 128 random bits, made when it starts. Without them it refuses everything, the page included. They are not in a cookie, so a browser never adds them for somebody else.
- A request that changes something has to come from this page's own origin. One that only reads may leave the origin out, because browsers do.
- It has to have been sent to `127.0.0.1` by that name. A website can't point a name of its own here.
- It writes `content/quests/*.toml`, `content/lines.toml`, and **one file outside `content/`: `docs/story/prologue.md`** beside it. In that one it only changes the row of the line that was saved. No request can name a file, and it writes nothing behind a link to another folder.

- It writes marks in `out/marks/` beside `content/`, which Git ignores. The id of a mark is sixteen of `0-9a-f` or it is refused, so it can't be the place of a file.
- It makes nothing public unless it was started with `--public`, and then only what the page has shown.

It doesn't protect you from a program on your own machine that runs as you. That can change the files without asking.

## Tests

```sh
cd crates/rpg_studio && mbx test
```
