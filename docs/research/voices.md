# Voices

How to voice this game with ElevenLabs. Read from ElevenLabs' documentation, pricing and terms on 29 December 2026, and tried on a small audition of six roles. Prices and terms change, so check the links before spending money.

## Recommendation

1. **Village: `eleven_v4`**, with West African library voices recorded in English.
2. **Lisbon: decide by ear between `eleven_v4` and `eleven_v3`.** ElevenLabs says v4 can make a foreign accent in English [sound more native](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/eleven-v4). That is the opposite of what Lisbon needs. The audition has the same lines in v4, v3 and Multilingual v2.
3. **The boy: an adult woman's voice**, as animation often does it. Do not clone, design or remix a child's voice.
4. **Live conversation later: `eleven_v4_turbo`**, or `eleven_v3_conversational` if v4 loses the Portuguese accents.
5. **Record ahead and ship files.** Only live conversation should call ElevenLabs while someone plays.
6. **Keep the game for adults.** ElevenLabs bans products directed at under-18s without its written approval. The owner has set the game at 18+, so this holds only while the game is really made, rated and marketed that way. See [Terms](#terms).

### Voices to start from

The owner listened on 29 December 2026 and approved the first choices as the starting cast. They may change, and no Portuguese or regional West African listener has checked the accents.

| Role | First choice | Alternative | Model |
| --- | --- | --- | --- |
| The boy | Chidinma `XVojHScPRyKGat2R29w7` | Ifeoma `C0KiHtVXjYRdjHRQE461` | v4 |
| Mother | Mama Adunni `QZLbid8N3SmCTwflu4O4` | Nana `QQswKXAu7aQVNxKFmOP8` | v4 |
| Father | Ola `8P18CIVcRlwP98FOjZDm` | Steven `F18yf5BixLZCvKiiW0yJ` | v4 |
| Elder | Mama Ifeanyi `Pg4XZ3nM8IaqsRQCbV23` | Ghanaba `uDIZibXFTMARZYTPJhMF` | v4 |
| Ship's officer | Filipe Vidal `uKrIE6rRnTbWQegQc2T4` | Tiago `DLb4C7ecnzrNZ1S9IOuo` | v4 for Filipe, v3 for Tiago |
| Lisbon teacher | Leonor `2mo25xfFwekt7NXl441d` | NPG `IFVzyL99EIKUYG49VeAd` | v3 for Leonor, v4 for NPG |

- Filipe Vidal and NPG are Portuguese speakers **recorded in English**, so their accent is part of the voice v4 copies. Tiago and Leonor were recorded in Portuguese, where v4 aims for fluent English instead.
- NPG measured high background noise on v3 (about -43 dB) and some on Multilingual v2 (-57 dB). Its v4 take was clean (-72 dB).
- Almost every West African voice found is Nigerian. The library's accent filter returned none for Ghana, though some descriptions mention it. **Choose the village's culture before casting it**, or the accent will choose the culture.

## Models

| Model | Use here | Delivery control | USD per 1,000 characters |
| --- | --- | --- | --- |
| `eleven_v4` | Recorded dialogue | Audio tags, stability, similarity | 0.08 |
| `eleven_v3` | Recorded Lisbon dialogue, if it keeps the accent better | Audio tags, stability, similarity | 0.08 |
| `eleven_multilingual_v2` | Fallback; steady but not directable | Settings only, no tags | 0.08 |
| `eleven_v4_turbo` | Live conversation, about 100 ms before network time | Audio tags | 0.04 |
| `eleven_v3_conversational` | Live conversation with v3's accents | Audio tags | 0.04 |
| `eleven_flash_v2_5` | Cheap live speech | Settings only | 0.04 |

Sources: [models](https://elevenlabs.io/docs/overview/models), [API pricing](https://elevenlabs.io/pricing/api).

- **Emotion.** Write directions in square brackets: `[softly]`, `[low, urgent]`. Tags are natural language, not a fixed list, and are billed as characters. v4 has no style or speed slider and no SSML. See [best practices](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/best-practices).
- **Repeatability.** The same seed usually gives the same take, but this is not guaranteed. The model also changes over time. Keep the audio; do not plan to regenerate it.
- **Names.** v4 reads IPA between slashes in the text. [Pronunciation dictionaries](https://elevenlabs.io/docs/eleven-api/guides/how-to/text-to-speech/pronunciation-dictionaries) take phonemes on v4, v4 Turbo and v3, and plain respellings on every model, with up to three dictionaries per request. Keep one versioned dictionary for the whole game. Not tried here.
- **Scenes.** [Text to Dialogue](https://elevenlabs.io/docs/overview/capabilities/text-to-dialogue) performs several speakers together on v4 or v3, which suits cutscenes. Single lines are easier to replace.
- **Formats.** MP3, PCM, Opus, μ-law and A-law. 192 kbps MP3 needs the Creator plan and 44.1 kHz PCM needs Pro. Keep the best master available and encode the shipped Opus from it once.
- **Timing.** The [timestamps endpoint](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps) returns a start and end for each *character*. There are no visemes.

## Getting and keeping a voice

| Way | West African English | European Portuguese in English |
| --- | --- | --- |
| **Library voice** | Best start: many Nigerian voices tuned for v4 | Few recorded in English. Many recorded in Portuguese, so test v3 |
| **[Voice design](https://elevenlabs.io/docs/eleven-creative/voices/voice-design)** from a description | Worth trying for minor characters | Documented weakness on v4 |
| **[Remixing](https://elevenlabs.io/docs/overview/capabilities/voice-remixing)** a voice | Only voices you own, or library voices with an infinite notice period | The same accent weakness on v4 |
| **A hired actor's professional clone** | Best long-term option for the main cast | **The documented fix:** v4's Clone Strength setting preserves more of a foreign accent |

For an actor, ElevenLabs requires that [they create and verify the clone on their own account](https://elevenlabs.io/docs/help-center/product/voices/voice-cloning/can-i-create-a-professional-voice-clone-of-someone-elses-voice), then share it privately. Agree in a contract how long and where it may be used.

To keep a character the same across thousands of lines:

- Pin the voice ID, model, settings and dictionary version per character, not per line.
- Approve five reference clips per character (calm, angry, whispering, laughing, afraid) and compare new takes with them.
- Record a character's lines in as few sessions as possible.
- Never switch model for part of a character. The same voice sounds different in v3 and v4.
- Do not use the old *Default* voices: they [expire on 31 December 2026](https://elevenlabs.io/docs/overview/capabilities/voices).

## What 10,000 lines cost

Assumptions: 100 characters per line including tags, 2.5 takes per finished line, about 16 characters a second. The last figure comes from the audition; the other two are guesses.

| Item | Amount | Cost before tax |
| --- | --- | --- |
| One take of everything, v4 or v3 | 1,000,000 characters | $80 |
| **Realistic, 2.5 takes** | 2,500,000 characters | **$200** |
| Heavy direction, 5 takes | 5,000,000 characters | $400 |
| Transcript check of 2.5 takes at $0.20 an hour | about 43 hours | $9 |

Against [plans](https://elevenlabs.io/pricing/api), 2.5 million characters is about two months of Pro ($99 a month, 1,238,000 v4 characters each), or one month of Scale ($299, 3,738,000). Creator ($22, 275,000) covers about 1,100 finished lines a month. The first village slice, at perhaps 300 lines, needs about 75,000 characters: the whole monthly allowance of Starter ($6). Some library voices carry a [credit multiplier](https://elevenlabs.io/docs/help-center/product/voices/voice-library/what-are-custom-rates-and-credit-multipliers); none of the twelve above does. An actor's fee is extra.

**Size matters more than price.** 10,000 lines is about 17 hours, or 250 MB at 32 kbps Opus. The plan allows 20 to 120 MB before play, so voices must stream by scene.

## Terms

This is a reading, not legal advice.

| Question | Answer | Source |
| --- | --- | --- |
| Can we ship the speech in a public game? | Yes, if it was generated on a **paid** plan. You keep your rights in the output, and content made during a paid subscription can be used commercially and indefinitely. Free-plan output cannot, even after upgrading. | [Terms](https://elevenlabs.io/terms-of-use), [publishing](https://elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform) |
| Does that cover beta models? | No. Beta services may not be used "for any commercial purposes or in any production environment". The addendum does not mention their output separately, so treat it as unusable. The models above are not labelled beta. | [Beta addendum](https://elevenlabs.io/bsa) |
| Can the game be for children? | **Not without written approval.** Products "directed at individuals under 18 are prohibited unless we have assessed and approved them in writing". | [Prohibited Use Policy](https://elevenlabs.io/use-policy), section 1 |
| Can we clone a child's voice? | No. No recordings of anyone under 18, and nothing designed to be recognised as a specific real child. | Same |
| Can we use a childlike voice? | The library bans children's voices **and adult voices designed to sound like children**. The policy does not name private voice design, but the reason given covers it, so we do not do it. | [Library rule](https://elevenlabs.io/docs/help-center/product/voices/voice-library/can-childrens-or-child-like-voices-be-added-to-the-voice-library) |
| What if a library voice is withdrawn? | Finished audio stays usable. New lines are possible only until the notice period ends, and only if we had already saved the voice. | [Library addendum](https://elevenlabs.io/vla), [notice periods](https://elevenlabs.io/docs/help-center/product/voices/voice-library/what-is-a-notice-period) |
| How long is the notice? | 30 days to 2 years, or none. *Infinity* voices have no end date. ElevenLabs can still remove any voice at its discretion. | Same |
| Must we say it is AI? | Where the law requires it, or where silence would materially mislead. Do not strip watermarks. Credit it anyway. | Policy, section 10 |

NPG is listed with one year's notice and the other eleven with two years or more. Tiago and Leonor show 4,015 days, which appears to be how the API marks Infinity voices.

### The boy

The game is for adults, but a boy hero in a warm, sunlit village can look like a children's product. Keep store pages, trailers and the age gate plainly adult. For his voice:

- Use an ordinary adult woman's voice that is naturally light and quick.
- Get youth from the writing: short sentences, questions, breathlessness. Direct the feeling (`[excited, out of breath]`), never the age (`[childlike]`).
- If ElevenLabs refuses, or the result does not convince, hire an adult voice actor who plays children and record them directly. That needs no synthetic voice at all.

## Lip movement

The engine already draws morph targets, so a mouth needs about eight shapes and a short timed list.

1. **Recorded lines: [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync), offline.** It is free, MIT-licensed and turns a WAV into timed mouth shapes as JSON. Give it the line's text with the tags removed. Ship the shapes with the audio. In the game this is a table lookup against the *audio* clock, blended over roughly 60 to 80 ms.
2. **Fallback: ElevenLabs' character timings.** Map letters to shapes. This is rougher, because English spelling is not sound. Remove tag characters first: in the audition, `[excited, out of breath]` was given its own 0.15 seconds.
3. **Live speech: [wLipSync](https://github.com/mrxz/wLipSync)** (MIT, WebAssembly) or [HeadAudio](https://github.com/met4citizen/HeadAudio) (MIT). Both read mouth shapes from the sound in the browser.
4. **Distant characters:** open the jaw with the loudness.

Avoid Eleven Lipsync: it edits video and starts at $3.30 a minute. None of these was run here. Test Rhubarb on these accents first, since its default recogniser is built for English.

## Line manifest (proposal)

One JSON object per line, one file per scene, for example `voices/village/herb_errand.jsonl`. It is spread out here to be readable.

```json
{
  "id": "village.herb_errand.mother.001",
  "character": "mother",
  "text": "Look at these feet. Did you bring the whole beach home with you? Come, sit. Eat something. The sea will still be there tomorrow, my son.",
  "delivery": "Teasing, then soft. She was worried and will not say so.",
  "prompt": "[teasing, warm] Look at these feet. Did you bring the whole beach home with you? [softly] Come, sit. Eat something. The sea will still be there tomorrow, my son.",
  "voice": { "provider": "elevenlabs", "id": "QZLbid8N3SmCTwflu4O4", "name": "Mama Adunni" },
  "model": "eleven_v4",
  "settings": { "stability": 0.5, "similarity_boost": 0.75 },
  "seed": 1601,
  "pronunciation": null,
  "input_sha256": "0630db507b0e4839740e48590c89c1c25e8d06e695190dd2b8967f0bfc77f123",
  "audio": {
    "url": null,
    "sha256": "f45ddda74ea101288b4ceb96faadd122d9b48ee521fe9e54fd43079119d2cfe4",
    "format": "mp3_44100_128"
  },
  "licence": "Made for this game with ElevenLabs on a paid plan",
  "status": "audition"
}
```

- `text` is the subtitle and what the transcript is checked against. `prompt` is what the model receives.
- `input_sha256` covers `model`, `pronunciation`, `prompt` (as `text`), `seed`, `settings` and `voice_id`, as JSON with sorted keys and no spaces. If it changes, the audio is out of date.
- `audio.sha256` is the master file. `url` stays empty until the file is stored.
- `status` is `draft`, `audition`, `approved` or `retired`. Only `approved` lines ship.
- Voice, model and settings should come from a cast file. They are repeated here so each line records what really made it.

## Risks

| Risk | What to do |
| --- | --- |
| ElevenLabs treats the game as directed at under-18s | It is rated 18+. Market it that way, and ask for approval in writing if that ever changes |
| v4 flattens Portuguese accents | Compare the models by ear; use v3, or a Portuguese actor's clone |
| "West African" becomes generic Nigerian | Choose the culture first; have a listener from there approve the cast |
| A voice is withdrawn halfway | Save it, prefer long notice, watch `disable_at_unix`, finish a character in one go |
| The model says the wrong words | Transcribe every take. In 24 audition takes, one repeated a sentence, one contracted "you are", and three turned "Hm" into a laugh |
| The key leaks from the browser | Live speech goes through our server; the game never holds the key |
| Players dislike AI voices | Say it openly, and use actors for the main cast if the budget allows |

## What the audition did not show

- **Accents.** Approved by the owner as a start, not yet checked by a Portuguese or regional West African listener.
- **Acting range.** Shouting, pain, fear and dying were not tried, and combat needs all of them.
- **Consistency over many lines.** Each voice said one line.
- Names in IPA, voice design, remixing, live speech and lip sync were read about, not run.
