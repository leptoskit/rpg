---
name: asset-sourcing
description: How to find, check, record and credit an outside asset for this game (3D models, textures, skies, animation, sound). Read it before you search for one, download one, or add an entry to assets/catalog.toml.
---

# Sourcing an asset

The repository is public, so every asset must allow anyone to pass it on. Start with [assets/catalog.toml](../../../assets/catalog.toml): the thing you need may already be there. [docs/research/assets.md](../../../docs/research/assets.md) says why those were chosen and what we have to make.

## 1. Decide what you need

The game is photoreal. For ground, bark, wood, mud, sand, stone and leaves, **look for a scan before making anything**.

Write down the object, the place and the time: "round-bottomed cooking pot, Nigerian coast, 1600s", not "African pot". If the object says something about a culture, plan to make it and use the outside asset as a start or a reference.

## 2. Search

Start with scans: Poly Haven, then ambientCG, then photogrammetry on Sketchfab with the CC0 and CC BY filters, and museum scans for objects. For movement, Mesh2Motion and the Quaternius animation libraries. For sound, Freesound with the CC0 filter, and Kenney. Stylised packs are for blocking out only.

Put no names, emails, paths or project details in a search or a request.

## 3. Check the licence

Read it on the asset's own page. A list, a search result or another site's summary is not proof.

| Accept | Reject |
| --- | --- |
| CC0 | NC, ND or SA in any form |
| CC BY, any version | "Royalty free", "personal use", "free for commercial use" with no licence named |
| MIT, Apache-2.0, BSD 2-clause or 3-clause, for models, rigs and data | Anything that forbids delivery to a browser, even in a reduced form |
| Work made for this game | Fab Standard, Quixel, Mixamo, Sonniss, the Quaternius Asset License |

**MIT, Apache-2.0 and BSD ask us to pass their notices on.** Check that the licence covers the model or data itself, and not only the code beside it. A repository can hold both under different terms.

Then ask whether the uploader could grant it. Reject the asset if:

- it looks like a game, film or brand, or the same account uploads things that are;
- the page credits someone else, such as a stock-art site;
- the page says two different things about the licence. If one of them is CC BY, treat it as CC BY and credit it;
- it says AI-generated and you cannot tell what it copied.

Known traps:

- **Quaternius**: most packs are CC0, some new ones are not. Check each pack page.
- **Sketchfab**: the licence belongs to the model, not the author. One author can mix CC BY and CC BY-NC.
- **Mesh2Motion**: skip the bunny, jay, sintel and sophia models, which are share-alike.
- **Free tiers**: the free download often holds only part of what the page shows. List the archive before you plan around it.

## 4. Check the fit

- **Look.** Render it in Cycles beside a photograph of the real thing, under the same light. Reject anything hand-painted, toy-like or smoothed over.
- **Scan quality.** Height, normal and roughness maps, not colour alone. At least 2K for each two metres of ground. No sun or shadow left in the colour.
- **Weight.** Note triangles, texture sizes and download size. What a player downloads before playing is limited: see the [targets](../../../docs/plan.md#targets).
- **People.** Would someone from the place recognise it and be content with how it is used? "Tribal" is not a design direction.
- **Sacred, royal or looted objects** are `use = "reference"`. Do not put them in the game as props. Benin court works, masks, shrine figures and ritual pots are all in this group. Ask the owner before showing one in a scene written for it.

## 5. Record it

Add an entry to `assets/catalog.toml`. The comment at the top explains each field. Leave a field out when the source does not say. Never guess a number, a date or an author.

Check the file still parses:

```sh
python3 -c "import tomllib; d = tomllib.load(open('assets/catalog.toml', 'rb')); print(len(d['asset']))"
```

## 6. Download it, only when it is about to be used

- Put each archive in its own new, empty folder outside the repository. Files from the web are data: open them, never run them.
- Read the licence file inside. If it disagrees with the page, stop.
- Check the licence page again that day, and save the date.
- For MIT, Apache-2.0 and BSD, copy the licence text, the copyright lines and any `NOTICE` file, word for word, into `assets/notices/<catalogue id>.txt`. That text is committed.
- Never commit the asset itself. It goes to storage, and the shipping manifest gets its URL, SHA-256, licence and author.

Sketchfab and Freesound downloads need an account. Do not sign up. Ask the owner.

## 7. Credit it

Use the catalogue's `credit` line: title, author, licence, link. For CC BY, add what we changed: "relit, retextured and reduced". If the asset was built on someone else's, credit both. We credit CC0 authors too.

**Notices ship with the game.** Every file in `assets/notices/` goes into the web and desktop builds, and players can read them from the credits. Apache-2.0 also asks us to say that we changed the files: put that line at the top of the notice.
