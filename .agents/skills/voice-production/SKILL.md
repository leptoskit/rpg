---
name: voice-production
description: Produce, check and store spoken lines for this game with ElevenLabs. Use when casting a character, generating or replacing dialogue audio, checking takes, or adding voice lines to a manifest.
---

# Voice production

Read [docs/research/voices.md](../../../docs/research/voices.md) for the cast, models, costs, terms and manifest format. Check ElevenLabs' current documentation before relying on a model name or price.

## Rules

- **No child voices.** Never clone, design, remix or prompt for one. The boy is an adult's voice. Direct his feelings, never his age.
- **Never clone a real person.** A hired actor makes and verifies their own clone and shares it.
- **Paid plan only** for anything that might ship. No beta models.
- **No audio in Git**, and nothing about the account, balance or key in Git or a pull request.
- **Set a character budget before you start** and count every request against it, including failed takes. Tags count.
- **You cannot approve an accent.** A native listener does, and the owner approves the cast.

## Produce

1. Write the line to be spoken. Short sentences, one turn of feeling. Read it aloud.
2. Take the voice, model and settings from the character's cast entry. Do not tune them per line.
3. Add at most two or three tags, where the feeling changes: `[teasing, warm] Look at these feet.` Describe a voice, not a sound effect.
4. Put names in the shared pronunciation dictionary. Do not respell them in the line.
5. Resolve `ELEVEN_LABS_API_KEY` once for the whole batch with `msr --reason "<why>" <command>`. If it fails, stop.
6. Call `POST /v1/text-to-speech/{voice_id}/with-timestamps` with a fixed `seed` and `language_code: "en"` (leave the code out for Multilingual v2). Save the audio and the timings.
7. Start with two requests at a time. Plans limit concurrency, and a refused request must not be counted as a take.

Generate one line per character first and check it before running a batch.

## Check every take

1. **Words.** Transcribe with `scribe_v3` and compare with the line, ignoring tags, case and punctuation. Look for repeats and contractions as well as missing words. The transcriber's language confidence says nothing about accent.
2. **Sound.** Measure loudness, peak and noise floor with FFmpeg (`ebur128`, `astats`). Reject a take whose noise floor is above about -60 dB, or whose length is far from 16 characters a second.
3. **Ear.** Someone listens beside the character's approved reference clips. Match loudness first, or the louder take wins.

After a failed check, change the seed. After three failures, change the line.

## Store

- Working files go in `out/voices/`, which Git ignores.
- Keep the untouched master. Make shipped files from it once, and never re-encode a shipped file.
- Add the line to its scene manifest with the voice, model, settings, seed and both hashes.
- Upload only approved masters, only where the owner has chosen, then fill in `url`.
- When text, voice, model, settings or dictionary change, `input_sha256` changes: regenerate and approve again.

## Report

Give the characters used, takes per line, failed checks, and what nobody has listened to yet. Give the balance to the owner privately.
