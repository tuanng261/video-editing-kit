# On-camera graphics

Words that appear beside the person as they say them. Done well, they make a talking video easy to follow with the
sound off and give the eye something to hold. Done badly, they cover the face and compete with the voice.

## The rules, and why

The planner enforces these. Do not work around them; change the cues.

1. **Beside the person, never over the face.** The face is why people watch. Blocks live in the free room left and
   right of the head and shoulders, measured from the cut-out at that moment.
2. **Sides alternate.** Left, then right. The eye gets a rhythm, and the picture does not lean to one side.
3. **One block at a time.** A block leaves before the next arrives, with a breath between. Two blocks make the
   viewer choose, and they stop listening while they choose.
4. **Readable on a phone.** Text never goes below 4 % of the picture's height (43 px at 1080p). If it does not fit at
   that size, the text is too long. Shorten it; the planner will not shrink it further.
5. **Timed to what was said.** Each cue is tied to the spoken phrase and lands just as the phrase starts. People
   ad-lib; the script is not the timing.
6. **No cut words.** A block must sit fully inside the picture with a margin. The check sheet shows every cue.
7. **Enough time to read.** A block stays about 1.6 s plus a third of a second per word.

## How it moves

Blocks rise a few pixels and fade in over under half a second, easing out. Lines of one block follow each other by a
few hundredths. The name card slides in from the side. Blocks fade out faster than they came in. Nothing bounces,
spins or overshoots: the graphic supports the speaker and should never be the most active thing in the frame.

The look (font, ink, paper, accent, corner roundness) comes from the settings file. The behaviour above does not.

## Writing cues.json

```json
{"cues": [
  {"type": "lower_third", "at": 1.0, "hold": 4},
  {"type": "words", "say": "three settings", "text": "Three settings\nthat matter", "note": "optional small line"},
  {"type": "list", "title": "Reminders", "say": "the first reminder", "items": [
     {"text": "When the first one goes out", "say": "the first reminder"},
     {"text": "How the tone changes", "say": "the tone"}]}
]}
```

- `say` is a phrase **as it was spoken** (read `graphics.py words` first). Matching ignores case and punctuation.
  The first match after the previous cue is used. `at` (seconds) replaces `say` when needed.
- `text` is what appears. It need not equal what was said: shorter is better. Break lines with `\n`.
- `lower_third` takes its name and role from the settings file unless given.
- A `list` appears with its title; each item arrives as its own phrase is said.
- Optional on any cue: `hold` (seconds), `side` (`left` or `right`, to override the alternation once).

## Choosing what gets a cue

- The one idea of a section, a number, a name, a list of two to four things.
- Not every sentence. As a guide: one cue every 15 to 30 seconds of talking.
- Three or four words per line, two lines. If you need more, it is two cues or a list.
- Never put a claim on screen that the person did not say.

## When the planner or the draw step complains

| Message | Fix |
|---|---|
| "was not said in this take" | use the words from the transcript, or `at` |
| "no room beside them" | the person fills the frame here; move the cue to a wider moment or drop it |
| "too close for both to be read" | merge the two cues or drop one |
| "does not fit beside the person at a readable size" | shorten the text, or split it |

## Sound

`"graphics": {"sound": true}` adds a soft tick as each block lands, made in code. Off by default: under a music bed
it is pleasant, on a bare voice it can sound like a notification.
