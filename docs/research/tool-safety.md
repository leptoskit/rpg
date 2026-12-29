# Tool safety: Sculta and vork

What we found when we checked whether two outside 3D programs are safe to use. Reviewed on 29 December 2026 by reading the source, checking the downloads and running both programs in isolation. It covers these versions only.

## Decision

**Neither tool is used on this game.** Blender makes every model and offline render. The owner chose it [for how its renders look](toolchain.md#decision), not because of anything on this page.

| Tool | What it does | Version reviewed | Now |
| --- | --- | --- | --- |
| [Sculta](https://github.com/wrong-nebula/sculta) | Models parts from a script. A command and an MCP server. | 0.6.0 | **Not used.** What we checked is kept below as a record |
| [vork](https://github.com/voyager-so/vork) | Renders stills and video from a scene file on the GPU | 0.9.7 | **Not used on this game.** Its sandbox stays here for the owner's other work |

We found no sign of harmful behaviour in either.

## How to run vork for other work

Use the sandbox, because vork is young, changes every few days, and reads files made by other people. [`tools/sandbox/run`](../../tools/sandbox/run) starts it with no network, one folder of files and none of your environment variables. It needs macOS.

```sh
tools/sandbox/run vork out/shot render scene.json --profile std/previs --out still.png
```

vork starts inside the folder you name, so give paths relative to it. Use a small folder under `out/` that holds only this piece of work. Set `TOOL_BIN` when the program is not on your `PATH`.

[`tools/sandbox/test`](../../tools/sandbox/test) proves the sandbox works. Run it after changing the profile, the version of vork or macOS. It tries the network, a local socket, the home folder, a file elsewhere, another program and an environment variable. The network and file probes also run outside the sandbox, where they must succeed.

On Linux there is no profile yet. Do not run vork there until someone has tried it in a container with no network and one mounted folder.

### What the sandbox does not do

- It does not limit memory, processor time or disk space.
- vork can still learn whether a path exists, but not list a folder or read a file.
- It can reach the graphics driver and the shader compiler, because it cannot render without them.
- It does not make the output safe. Check a model or picture like any other asset before it ships.
- Apple marks `sandbox-exec` as deprecated. If a macOS update removes it, stop using vork until there is a replacement.

Harmless side effects: a `.sandbox` folder with vork's caches, and, from its denoiser, lines saying `Error creating directory` and an empty folder called `(null)`.

### Rules

- **Never** use `curl … | sh`, `npx`, or a setup prompt that tells an agent to fetch and follow a page. They run whatever is newest, not what was reviewed.
- **Never** run vork outside the sandbox, or name your home folder or the whole repository as its folder.
- **Never** put a secret in the folder.
- **Treat a scene, script or shader from someone else as a program.** Read it first, and give it a folder of its own.
- **Pin the version and the hash.** Do not update because vork suggests it.
- **Do not copy its code or programs into this repository.** The same goes for Sculta's.

## Sculta 0.6.0, for the record

We do not use Sculta, so this section does not say how to get it or run it.

**What we reviewed** was the makers' own [v0.6.0 release](https://github.com/wrong-nebula/sculta/releases/tag/v0.6.0) on GitHub. Tag `v0.6.0` was commit `b7079ac750f59270f8466f65af9dbf2e28db71de`.

| Archive | SHA-256 |
| --- | --- |
| `sculta-macos-aarch64.tar.gz` | `11931dc683487fd4a494975b23c4d63b44dd5b50ab285766d333528525a4b148` |
| `sculta-linux-x86_64-musl.tar.gz` | `60230f20dfc6f1474a45084d6529aa972d3f99ad74d78e13446e5ce0f9fa7345` |
| `sculta-linux-aarch64-musl.tar.gz` | `2edbd316c7a6b708b5ac2cd50cb06b39f0a119665d3c587fabc2d779fdab9ecf` |

The programs carry no developer signature, so the hash was our only check.

**A different website, `sculta.cc`, is not Sculta's.** The makers [say it is not theirs](https://github.com/wrong-nebula/sculta/issues/821). In the same place, one user reported that the program they downloaded from that website mines cryptocurrency. We did not test that download. The report is about that website and not about Sculta's own release, which is what we reviewed. Download nothing from `sculta.cc`.

**What we checked**

- The command and the MCP server have no network code and use four outside libraries. The locked versions have no known security advisory. One, `serde` 1.0.229, has since been withdrawn from crates.io, with no reason given.
- No network call was seen in any run, on macOS or Linux.
- The macOS arm64 archive did not come from the project's public build, whose job for it never started. We rebuilt both programs from the tag. The instructions match except for addresses, and the text and constants are identical. A small part of the writable data differs, and we did not explain all of it.
- 9,714 damaged model files in 16 formats caused no crash or hang. That was one short run.

**Not checked:** the npm and WebAssembly package, the separate server, CAD and print programs, and a rebuild of the Linux archives.

## vork 0.9.7

**Get it** from the [v0.9.7 release](https://github.com/voyager-so/vork/releases/tag/v0.9.7), through Nix with a pinned hash or by hand.

| Archive | SHA-256 |
| --- | --- |
| `vork-0.9.7-darwin-arm64.tar.xz` | `b17f508a7c08d248a0c6b575d65c561a435ddaae922e36419bcc551fdd94d20b` |
| `vork-0.9.7-linux-x64.tar.xz` | `beb5354838c0ef0893e4beba157d24a2c46b33dd63e2c3d9064badd21896bd23` |

**Verify it** with `shasum -a 256 <file>`. On macOS also check the signature, which must name team `L7DCHF42SD` and be notarised:

```sh
codesign --verify --strict vork && codesign -dv --verbose=2 vork
spctl -a -t install -vv vork
```

**Never install `vork` from npm.** That name belongs to an unrelated package from 2012. The project's own is `@voyager-so/vork`, which we do not need.

**Run it** with these limits:

- Keep the update check and the shader download off. The runner sets `VORK_NO_UPDATE_NOTIFIER=1` and an empty `VORK_NATIVE_CACHE_URL`. If you leave them on, vork contacts `registry.npmjs.org` and `github.com`.
- Do not run `vork setup`. It can download more programs. Everything we tried works without it, though the first render is slower.
- Video needs an `ffmpeg` from Nix on your `PATH`. The one inside vork cannot encode.

**What we checked**

- With the update check and download left on, the sandbox let no request out. The same commands made two when we allowed a local listener.
- In the sandbox it rendered `std/previs`, `std/final` and `std/path` stills, a glTF model with a compute shader, and an MP4. The glTF scene also worked from empty caches.
- 467 locked Rust packages have no known vulnerability. Three are marked unmaintained.

**Not checked:** whether the released program matches the public source. The public repository does not build it, and the program names a commit that is not there. The signature shows who signed it, not what it was built from. We did not run it on Linux or Windows, or try the optional OpenUSD and OpenVDB readers.

## Licences

| | Licence | What it means here |
| --- | --- | --- |
| Sculta 0.6.0 | MIT. Versions 0.5.1 and earlier are GPL-3.0-or-later. | 0.6.0 is free to use, also commercially. |
| vork 0.9.7 | MIT or Apache-2.0, since 0.9.3. Earlier versions have a source-available licence. | Free to use, also commercially. |
| Inside vork | A build of ffmpeg under LGPL 2.1 or later, some CSS code under MPL 2.0, and other permissive parts | Matters only if we hand vork to someone else. |

What we make with them is ours. Neither licence claims the output. Example scenes that come with vork have their own licences, some of them CC BY, so do not ship one without recording it in the [asset catalogue](../../assets/catalog.toml).

Both licences changed in December 2026. If we ever want to ship either tool's code or programs, review the licence again first. This is a reading of the licences, not legal advice.

## Review again when

Review Sculta again only if the owner decides to use it.

Review vork again, for the owner's other work, when:

- we want any other version. vork 0.9.8 came out on the day of this review and is not covered;
- the project publishes a security advisory, or changes its owner, licence or way of releasing;
- we want something this review left out: the npm package, `vork setup`, the optional readers, or Linux;
- `tools/sandbox/test` fails;
- three months have passed, so by 29 March 2027.

For a new version: compare its source with the reviewed one, check the new hash, run `tools/sandbox/test`, then update this page.
