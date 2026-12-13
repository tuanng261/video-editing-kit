# Video editing kit

A skill for Claude that edits a talking-to-camera video from raw take to ready-to-publish, in code, with no editing app.

- **Cut:** dead air, long pauses and retakes out, found from what was said; takes joined
- **Mix:** push-in zooms, a second-camera effect on the cuts, B-roll, your own music ducked under the voice, fades
- **Look:** one colour setting for the room, picked from stills, then matched on every later take
- **Person:** skin lighter or darker, warmer or cooler, less shine; the face the same size in every video
- **Background:** keep, clean, blur or replace it, without a green screen
- **Voice:** a cleaned and levelled voice for free; optionally, with your own ElevenLabs account, re-voiced in your cloned voice in exact lip sync
- **Graphics:** key words, lists and a name card that appear beside you as you say them
- **Publish kit:** title, description with chapters, captions, tags and thumbnail for YouTube

Your name, colours, font, voice and links live in one settings file. Nothing in the kit belongs to a brand.

## Install

Put this folder in `~/.claude/skills/video-editing-kit`, then ask Claude, for example: "edit this take", "cut the pauses"
or "prepare this video for YouTube".

What each part needs:

| Part | Needs |
|---|---|
| everything | `ffmpeg`, Python 3.9+ with `numpy` and `pillow` |
| person, background, graphics placement | a Mac with Xcode's command line tools (`xcode-select --install`) |
| graphics | Node 18+, then in this folder `npm install` and `npx playwright install chromium`; Whisper (`brew install whisper-cpp`) and a model file |
| voice | nothing extra for cleaning and levelling (`--master-only`). Optional re-voicing: an ElevenLabs account with your own cloned voice, and `uv` for Demucs |

Parts you have no tools for are skipped with a message; the others still work.

## Use without Claude

    cp settings.example.json /path/to/your/videos/video-settings.json     # then edit it
    cd /path/to/your/videos
    python3 ~/.claude/skills/video-editing-kit/scripts/look.py options take.mp4
    python3 ~/.claude/skills/video-editing-kit/scripts/render.py take.mp4 --still 12

`SKILL.md` is the full walk-through; `references/` explains each part and its limits.

## What it does not do

Green screen keying, intro and outro cards, wipes between shots, screen recordings. It ships no music or footage: bring your own. One person in the frame.
It does not upload to YouTube: that stays with you.

## Privacy

Face finding and the cut-out run on your machine (Apple's Vision). Speech recognition runs on your machine (Whisper).
Only the voice step sends anything out: the soundtrack goes to ElevenLabs, on your account, when you run it.

## Licence

MIT. See `LICENSE`.

## Before you publish a fork

`python3 tools/leak_scan.py . --words /path/to/your-private-words.txt` checks the folder for your own names, paths,
keys and media before it leaves your machine. Keep the word list outside the repository.
