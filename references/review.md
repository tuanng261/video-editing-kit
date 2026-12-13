# Checking a render

A render that "finished without errors" has not been checked. Look at it.

    sheet.py VIDEO --every 3                          the whole file, one frame every 3 seconds
    sheet.py VIDEO --spans 12-20:1,45-50:0.5          the parts that changed, at closer steps
    sheet.py VIDEO --every 3 --against ORIGINAL       each frame beside the same moment before the change

Tiles are 640 px wide, six to a sheet, so text and faces can be read. Open every sheet. A strip of small thumbnails
is not a check: a cut word, a halo around hair or a grey face do not show at that size.

What to look for, by step:

- **Cut:** the joins sheet from `cut.py check`; listen across three joins for a clipped word or a click.
- **Mix:** each zoom at its closest, each B-roll piece's first and last frame, the music level against the voice.
- **Look and person:** skin the same from start to end; no banding in a plain wall; whites still white; the last
  frames (light often changes as someone leans in to stop the camera).
- **Background:** hair, the shoulders, the gap between arm and body, a fast hand.
- **Graphics:** every cue's first, middle and last frame; nothing touching the face; nothing cut; the picture clean
  again between cues.
- **Voice:** listen to the first ten seconds, one stretch in the middle and the end. Read the report's numbers.

Say what you checked and what you found, including what you did not check.
