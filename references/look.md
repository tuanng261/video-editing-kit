# Room look, person look, face size

## Two settings, not one

The room and the person are set apart on purpose. One knob for both forces a trade: warm the picture until the skin
looks healthy and the white wall turns yellow. So `look.py` moves the whole picture, and `person.py` moves only skin.

Set the room first. The person sheet is drawn under the saved room look, because that is how the skin will be seen.

## The room look (`look.py`)

Five numbers: `exposure` (stops), `contrast` (1 = none), `temp` (+ warmer, - cooler), `tint` (+ magenta, - green),
`sat` (1 = none). Colour changes keep brightness and brightness changes keep colour, so the knobs do not fight.
It is written as a 3D colour table, so a still and the video get exactly the same result.

A round goes: `options` → they pick → `options --around <pick> --step 0.5` for finer steps → `save`.
Two rounds are usually enough. If a third round is needed, put the untouched picture and the first pick side by side
and ask which they prefer: small steps stop being visible and people start chasing nothing.

## One colour for every take

`save` measures the middle of the face under the chosen look and stores it as the reference. For every later take,
`render.py` measures the new take's face and adds a small trim (exposure and warmth only) so the face lands on the
reference. The render prints the trim.

- Trim near zero: same room, same light.
- Trim up to about 0.3: normal day-to-day drift (a cloud, a different hour).
- Trim at the limit (exposure 0.7, temp 0.6) with the note "lit very differently": do not trust the match. Show a
  still. A new room deserves its own look; save it under a second settings file.

The match is made on skin, so it holds when the wall or the clothes change. When no face is found it falls back to
the whole picture, which is weaker; the tool says which one it used.

## The person look (`person.py`)

`light`, `warm`, `shine`, `smooth`. "Skin" is: inside the cut-out of the person, and in the colour range read from
the middle of their own face. That keeps a wooden desk or a brick wall of a similar colour out of it.

- **shine** brings down only the brightest part of the skin (forehead, nose, cheek under a lamp). It is the change
  people notice least and like most. Start there.
- **smooth** is capped at 0.3 and should stay near 0.1. Past that, skin turns to plastic and the person stops
  recognising themselves.
- **light** and **warm** have no right direction. Show both.

If someone pushes back twice on the skin ("still not right"), stop adjusting and show the untouched picture large,
next to the current pick. Often the untouched one, or something very close to it, is what they wanted.

## Face size and place

`person.py face-save TAKE` stores the face's width and centre as fractions of the picture. `render.py` then crops
later takes so the face matches within 2 % in size and 1.5 % in place. Why it matters: in a playlist, a face that is
a little larger in one video and smaller in the next looks careless, and nobody can say why.

Limits the tool states itself:
- It can only zoom in. A take framed tighter than the target is left as it is.
- It zooms at most 1.35×, to keep the picture sharp.

## HDR takes

Phones often record HDR (HLG). Graded as if it were standard video it comes out grey and washed. The tools print a
note when a take is HDR. Convert first; on a Mac:

    avconvert --preset Preset1920x1080 --source IN.mov --output OUT.mov

## Speed

Colour and crop alone run in ffmpeg, faster than real time. With a person or background step every frame is cut out
and processed in Python: about 5 frames a second at 1080p on a recent laptop, so a five minute take is about half an
hour. Use `--from` and `--to` for a short test stretch, keep the laptop on its charger, and stop it sleeping
(`caffeinate -i` on a Mac).
