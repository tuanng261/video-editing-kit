# Zooms, B-roll, music and fades

The part that makes a clean talk feel edited. Run it after the cut and the picture steps and before the graphics,
so graphics are never zoomed or covered. Everything is timed to the spoken words, like the graphics.

    graphics.py words VIDEO
    mix.py plan VIDEO edit.json        prints the timeline, checks every file and phrase
    mix.py apply VIDEO                 writes "VIDEO - mixed.mp4"

The kit ships no music and no footage. The person brings files they have the right to use; ask where the music
comes from before publishing, because a claimed track can block or demonetise the video.

## edit.json

```json
{"zooms":  [{"say": "the one thing", "hold": 4, "scale": 1.12, "style": "push"}],
 "zoom_joins": 1.1,
 "broll":  [{"say": "the dashboard", "file": "dashboard.mp4", "hold": 4, "fit": "full"},
            {"say": "our logo", "file": "logo.png", "hold": 3, "fit": "window"}],
 "music":  {"file": "bed.mp3", "under": 18, "duck": true},
 "fades":  {"in": 0.4, "out": 0.6}}
```

`say` is a phrase as spoken; `at` (seconds) replaces it. File paths are relative to the edit file.

## Zooms

A move toward the face, centred on where the face is.

- `push`: eases in over about a second, holds, eases back. For the sentence that matters. One or two a minute at
  most; a zoom on every sentence means none of them says anything.
- `cut`: jumps in and out. For a change of energy or an aside.
- `zoom_joins`: shows every second stretch between two joins of the cut slightly closer (1.08 to 1.12). A jump cut
  then reads as a change of camera, which is the oldest trick for hiding cuts. It needs the joins file from
  `cut.py apply`, which is found by name when the video is "X - cut.mp4" or was made from it.
- Scale: 1.08 to 1.2. A zoom enlarges pixels, so past about 1.3 on a 1080p take the picture goes soft; the tool
  caps the total at 1.35. A 4K take rendered to 1080p has room to spare.

## B-roll

A clip or a still over the picture while the voice carries on.

- `full` covers the picture. Use it when what is shown matters more than the face: the product, the place, the thing
  being described.
- `window` puts it in a framed window in the free room beside the speaker, measured like the graphics, so it never
  covers the face. When there is no room it falls back to `full` and says so.
- A video clip plays from its start (`"from": 12` starts 12 s in) without its own sound. A clip shorter than its
  hold is shown for its own length.
- Leave the speaker visible between two pieces. When B-roll covers more than half the video the plan says so: at
  that point it is a different kind of video.
- Do not put a graphic cue at the same time as a full B-roll piece; the graphic would sit over the B-roll.

## Music

One track under the whole video, looped to length.

- `under`: how many loudness units below the voice. 16 to 20 is a bed that is felt, not heard. Under 12 it competes
  with speech and the plan warns.
- `duck`: the music dips automatically while the person speaks and comes up in the gaps. On by default.
- Fades in at the start and out at the end. The voice's own level is not changed.
- If the video also goes through `voice.py`, do the voice first, then the music: the voice step treats everything
  that is not voice as the original bed.

## Fades

A fade from and to black at the two ends. Between shots the kit uses hard cuts and the punch-in, on purpose: wipes
and spins date a video fast, and nothing in a talk needs them.

## Check

`mix.py apply` prints the stretches it changed. Put them into `sheet.py --spans` and look at each: the zoom's
framing at its closest (hair and chin inside the picture), each B-roll piece's first and last frame, and listen to
ten seconds with music at the start, in the middle and at the end.
