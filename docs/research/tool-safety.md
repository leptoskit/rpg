# Tool safety: Sculta and vork

Whether two outside 3D programs are safe to use on this project, and how to use them. Reviewed on 29 December 2026 by reading the source, checking the downloads and running both programs in isolation. It covers these versions only.

## Decision

| Tool | What it does | Version | Decision |
| --- | --- | --- | --- |
| [Sculta](https://github.com/wrong-nebula/sculta) | Models parts from a script. A command and an MCP server. | 0.6.0 | **Use it, only in the sandbox** |
| [vork](https://github.com/voyager-so/vork) | Renders stills and video from a scene file on the GPU | 0.9.7 | **Use it, only in the sandbox** |

We found no sign of harmful behaviour in either. The sandbox is there because both are young, change every few days, and read files made by other people.

## How to run them

[`tools/sandbox/run`](../../tools/sandbox/run) starts a tool with no network, one folder of files and none of your environment variables. It needs macOS.

```sh
tools/sandbox/run sculta out/part eval --strict --out part.glb --render part.png part.sculta
tools/sandbox/run vork out/shot render scene.json --profile std/previs --out still.png
```

The tool starts inside the folder you name, so give paths relative to it. Use a small folder under `out/` that holds only this piece of work. Set `TOOL_BIN` when the program is not on your `PATH`.

For an agent that needs Sculta's MCP server, make this the server's command. It passes `--root` for you:

```sh
tools/sandbox/run sculta-mcp <folder>
```

[`tools/sandbox/test`](../../tools/sandbox/test) proves the sandbox works. Run it after changing a profile, a tool version or macOS. It tries the network, a local socket, the home folder, a file elsewhere, another program and an environment variable. The network and file probes also run outside the sandbox, where they must succeed.

On Linux there is no profile yet. Run Sculta there only in a container with no network and one mounted folder. Do not run vork there until someone has tried it that way.

### What the sandbox does not do

- It does not limit memory, processor time or disk space.
- A tool can still learn whether a path exists, but not list a folder or read a file.
- vork can reach the graphics driver and the shader compiler, because it cannot render without them.
- It does not make the output safe. Check a model or picture like any other asset before it ships.
- Apple marks `sandbox-exec` as deprecated. If a macOS update removes it, stop using these tools until there is a replacement.

Harmless side effects: a `.sandbox` folder with the tool's caches, and, from vork's denoiser, lines saying `Error creating directory` and an empty folder called `(null)`.

## Rules for both

- **Never** use `curl … | sh`, `npx`, or a setup prompt that tells an agent to fetch and follow a page. They run whatever is newest, not what was reviewed.
- **Never** run either tool outside the sandbox, or name your home folder or the whole repository as its folder.
- **Never** put a secret in the folder.
- **Treat a scene, script or shader from someone else as a program.** Read it first, and give it a folder of its own.
- **Pin the version and the hash.** Do not update because the tool suggests it.
- **Do not copy their code or programs into this repository.** Use what they make.

## Sculta 0.6.0

**Get it** from the [v0.6.0 release](https://github.com/wrong-nebula/sculta/releases/tag/v0.6.0), through Nix with a pinned hash or by hand. Tag `v0.6.0` was commit `b7079ac750f59270f8466f65af9dbf2e28db71de`.

| Archive | SHA-256 |
| --- | --- |
| `sculta-macos-aarch64.tar.gz` | `11931dc683487fd4a494975b23c4d63b44dd5b50ab285766d333528525a4b148` |
| `sculta-linux-x86_64-musl.tar.gz` | `60230f20dfc6f1474a45084d6529aa972d3f99ad74d78e13446e5ce0f9fa7345` |
| `sculta-linux-aarch64-musl.tar.gz` | `2edbd316c7a6b708b5ac2cd50cb06b39f0a119665d3c587fabc2d779fdab9ecf` |

**Verify it** with `shasum -a 256 <file>`. The programs carry no developer signature, so the hash is the only check. The project [says](https://github.com/wrong-nebula/sculta/issues/821) the site `sculta.cc` is not theirs. Download nothing from it.

**Run it** with these limits:

- Export GLB. For `.blend` and `.fbx` Sculta starts Blender, which the sandbox blocks. Open the GLB in Blender yourself.
- Always give the MCP server a `--root`. Without one it can read and write anywhere you can. The runner sets it.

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
| Sculta 0.6.0 | MIT. Versions 0.5.1 and earlier are GPL-3.0-or-later. | Free to use, also commercially. Use 0.6.0 or later. |
| vork 0.9.7 | MIT or Apache-2.0, since 0.9.3. Earlier versions have a source-available licence. | Free to use, also commercially. |
| Inside vork | A build of ffmpeg under LGPL 2.1 or later, some CSS code under MPL 2.0, and other permissive parts | Matters only if we hand vork to someone else. |

What we make with them is ours. Neither licence claims the output. Example scenes that come with vork have their own licences, some of them CC BY, so do not ship one without recording it in the [asset catalogue](../../assets/catalog.toml).

Both licences changed in December 2026. If we ever want to ship either tool's code or programs, review the licence again first. This is a reading of the licences, not legal advice.

## Review again when

- we want any other version of either tool. vork 0.9.8 came out on the day of this review and is not covered;
- either project publishes a security advisory, or changes its owner, licence or way of releasing;
- we want something this review left out: the npm packages, `vork setup`, the optional readers, or Linux;
- `tools/sandbox/test` fails;
- three months have passed, so by 29 March 2027.

For a new version: compare its source with the reviewed one, check the new hash, run `tools/sandbox/test`, then update this page.
