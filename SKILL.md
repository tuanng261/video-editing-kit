---
name: video-editing-kit
description: Edit a talking-to-camera video from raw take to ready-to-publish, all in code with no editing app. Cuts dead air, long pauses and retakes from the transcript and joins takes; sets one colour look for the room and one for the person's skin and matches every later take to them; keeps the face the same size in every video; cleans, blurs or replaces the background without a green screen; cleans and levels the voice (optionally re-voices it in the speaker's own cloned voice in exact lip sync); adds on-camera graphics (key words, lists and a name card that appear beside the speaker as they say them); and builds the YouTube kit (title, description with chapters, captions, tags, thumbnail). Use this whenever someone has a recording of a person talking to camera and wants it edited, tightened, polished or published - "edit my video", "cut the pauses", "remove my mistakes", "make it look professional", "fix the colour", "my skin looks shiny", "change the background", "clean up the audio", "add text when I say X", "captions", "prepare this for YouTube" - even if they never say "editing" or "talking head".
---

# Video editing kit

Turns a raw take of one person talking to camera into a finished video and its publish kit. Eight parts, each usable
on its own. Everything personal (name, colours, font, voice, links, words to avoid) lives in one settings file, so the same
tools serve any person, room and brand.

| Part | What it gives | Tool | Read |
|---|---|---|---|
| Setup | the settings file | `settings.example.json` | below |
| Cut | dead air, long pauses and retakes out; takes joined | `cut.py` | `references/cutting.md` |
| Mix | zooms, B-roll, music, fades | `mix.py` | `references/mix.md` |
| Look | room colour, picked once and matched on every take | `look.py` | `references/look.md` |
| Person | skin lighter or darker, warmer or cooler, less shine; face size and place | `person.py` | `references/look.md` |
| Background | keep, clean, blur or replace, no green screen | `background.py` | `references/background.md` |
| Voice | cleaned and levelled voice; optional re-voicing with ElevenLabs | `voice.py` | `references/voice.md` |
| Graphics | words, lists, name card beside the speaker | `graphics.py` | `references/graphics.md` |
| Publish | title, description, captions, tags, thumbnail | `publish.py` | `references/publish.md` |

`render.py` applies the saved picture settings (face, look, person, background) in one pass. `sheet.py` makes the
review sheets. All scripts are in `scripts/` next to this file; call them by full path with the system Python that
has numpy and Pillow (on a Mac, `/usr/bin/python3`).

## How to work with the person

These habits matter as much as the tools. They come from many rounds of real feedback.

- **Stills before renders.** A render of a five minute take can run half an hour. A still takes seconds. Show a still
  or an options sheet, get a pick, and only then render.
- **Always show the untouched picture next to the options.** Without it, each round drifts a little further from the
  real person and nobody notices until it looks wrong. Every options sheet puts it first; keep it there.
- **Offer both directions, assume none.** Lighter is right for one skin and wrong for another. The same holds for
  warmer and cooler. Never start from "this is the usual fix".
- **One step at a time.** When they say "a bit warmer", move one step from their pick (`--around`), show it, ask again.
- **Look at your own render before you say it is done.** Run `sheet.py` and read the sheets at full size. A strip of
  thumbnails shows nothing; text and faces must be readable. Say what you checked.
- **Ask before spending their credits.** Speech-to-speech costs money on their own account. Run `--estimate`, tell
  them the number, wait for a yes.
- **Never write over or delete their files.** Every tool moves an older output to `_previous versions/`.
- **Report plainly.** Done or not done, which file, where. If a step was skipped (no face found, not a Mac), say so.

## First time: setup

1. Check the machine: `ffmpeg` and `ffprobe`, Python with numpy and Pillow. For the person, background and graphics
   placement: a Mac with Xcode's command line tools (Apple's Vision finds the face and cuts out the person; nothing
   leaves the machine). For graphics: Node with Playwright (`npm install && npx playwright install chromium` in this
   folder) and Whisper (`brew install whisper-cpp` plus a model file). Optional, for re-voicing only: an ElevenLabs account with
   their own cloned voice, and `uv`. Tell them what is missing and what each missing piece switches off; the rest still works.
2. Copy `settings.example.json` to `video-settings.json` in the folder where their videos are, and fill it in with
   them: channel name, their name and role, site and links, the words they never use, the spellings that must be
   right, font, three colours (ink, paper, accent), corner roundness. Leave what they do not know yet.
3. Tools find the settings file in the current folder, or take `--settings FILE`.

## The order

Cut first, then the picture, then the mix (zooms, B-roll, music), then graphics, then the publish kit. The
optional re-voicing goes before the music. Graphics and captions are timed to
the words of the cut video, and the colour match is cheaper on a shorter file. Any part can be skipped.

## Cutting

1. `graphics.py words TAKE`, then `cut.py plan TAKE`.
2. Read every proposed cut against the transcript. Pauses and the dead air at both ends are safe. A proposed
   `retake` shows the words it would remove: keep it only when the speaker really started over. Repeating a phrase
   for emphasis looks the same to the finder; switch those off in `TAKE.cuts.json`.
3. When a cut removes spoken words, tell the person what goes before applying.
4. `cut.py apply TAKE`, then `cut.py check "TAKE - cut.mp4"` and look at the joins sheet. A join where the face jumps
   far needs a graphic over it or a different cut point; `references/cutting.md` has the options.
5. Run `graphics.py words` again on the cut video.

## The mix: zooms, B-roll, music

Write an `edit.json` from the transcript (format and judgement in `references/mix.md`), then `mix.py plan` and
`mix.py apply`. Keep it sparing: a push-in on the one sentence that matters, `zoom_joins` to hide the cuts, B-roll
only where there is something to show, music well under the voice. The kit carries no music or footage; the person
brings their own, and it is worth asking whether they have the right to use it.

## The picture: look, person, background

Work in this order, because each step is judged under the one before it.

1. **Room look.** `look.py options TAKE` gives a sheet: untouched, then one step each way. They pick or name a mix.
   Refine with `--around exposure=0.3,temp=0.2 --step 0.5`. Then `look.py save TAKE --set ...`. Saving also measures
   their face under the look: that is the reference every later take is matched to.
2. **Person look.** `person.py options TAKE`, same loop, then `person.py save --set ...`. Skin only; the room does
   not move. Keep `smooth` low: the aim is the person on a good day, not a filter.
3. **Face size.** On the take whose framing they like: `person.py face-save TAKE`. Later takes are cropped to the
   same face size and place, so a series does not jump between videos.
4. **Background.** `background.py options TAKE` shows every mode and prints warnings; `background.py save --mode ...`.
   Read `references/background.md` first: a replaced background fails on light that does not match, and the tool's
   warnings are there to be passed on, not hidden.
5. **A still of everything together:** `render.py TAKE --still 12`. It writes the picture and a side-by-side with the
   untouched frame. Get a yes.
6. **Render:** `render.py TAKE`. Then `sheet.py OUT --every 3 --against TAKE` and read the sheets.

For every later take from the same person: steps 5 and 6 only. The render matches the new take to the reference and
says how far it had to move (`trim`). A large trim means the room or the light changed; show a still and ask whether
to keep the old look or pick a new one for this shoot.

## The voice

Start with `voice.py VIDEO --master-only`: free, no account, it cleans and levels the voice that is there. That is
the default. Re-voicing is an option for people who use ElevenLabs and have their own cloned voice there: only then
`voice.py VIDEO --estimate`, and with their yes `voice.py VIDEO`. Do not suggest signing up for it unprompted. Read the report it prints: lip sync, loudness, length, picture untouched.
Details and failure cases: `references/voice.md`.

Do the voice on the finished picture (after render and graphics), or on the take first: either order works, because
the voice step copies the picture bit for bit.

## On-camera graphics

1. `graphics.py words TAKE`: what was said and when.
2. Read the words. Write a `cues.json` (format and judgement in `references/graphics.md`): a few cues, each tied to
   the phrase that was actually spoken. Fewer is better; a cue for every sentence is noise.
3. `graphics.py plan TAKE cues.json`: times each cue, alternates sides, enforces one block at a time. Fix every
   PROBLEM it prints.
4. `graphics.py draw TAKE`: draws them and makes a check sheet with every cue over its own moment. Look at it: nothing
   on the face, no word cut, readable. Show it to the person.
5. `graphics.py apply TAKE`, then `sheet.py` on the spans it prints.

## The publish kit

1. `graphics.py words VIDEO` if not done yet.
2. Write `meta.json` for this video, following `references/publish.md` (how titles, chapters and the questions block
   are written so both search and AI answers pick them up).
3. `publish.py kit VIDEO meta.json`. Fix every PROBLEM. The folder holds numbered text files, `captions.srt`,
   `thumbnail.jpg` and `checklist.md`.
4. Read the captions once: names and product words are where speech recognition goes wrong.

The kit does not upload. Uploading and pressing Publish stay with the person.

## What this kit does not do

Say so early when someone expects it: no green screen keying, no intro or outro cards, no bundled music or stock
footage, no wipes or spins between shots, no screen recordings or product demos. It works on one person in the frame. The person and background steps
need a Mac.
