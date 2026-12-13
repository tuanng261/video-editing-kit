# Cutting

Removes what nobody should watch: the seconds before the first word, long pauses, and retakes where the speaker
starts a sentence, stops and starts it again. Also joins takes. All of it is decided from the transcript, so cut
first, before colour, graphics and the publish kit: those are timed to the result.

## The loop

1. `graphics.py words TAKE`
2. `cut.py plan TAKE` prints every proposed cut and writes `TAKE.cuts.json`.
3. **Read the proposals against the transcript.** The plan is a proposal, not a decision:
   - `start`, `end`, `pause`: safe almost always.
   - `retake`: marked "read this one", with the words it would remove. The finder looks for three or more words
     that are said again shortly after. That is also what a speaker does on purpose for emphasis ("it is fast, it is
     fast and it is cheap"). Keep those: set `"on": false`.
   - Add what the finder cannot know: a sentence the person asked to drop, a cough, a wrong fact. Give `from` and
     `to` in seconds, taken from the words file.
4. Tell the person what will go, in plain words and seconds, before applying when a cut removes spoken content.
5. `cut.py apply TAKE`, then `cut.py check "TAKE - cut.mp4"` and look at the joins sheet.
6. Run `graphics.py words` again on the cut video. The old words file belongs to the uncut take.

## Settings

- `--pause 0.9`: silences longer than this are shortened. Lower (0.6) for a fast, tight video; higher (1.3) for a
  calm one. Do not go under about 0.5: natural breaths disappear and the speaker sounds rushed.
- `--leave 0.35`: how much silence stays where a pause was. Zero sounds like a machine.

## Joins

Each join is a hard cut in the picture with a 12 ms fade in the sound, so there is no click. The speaker's head is
never in exactly the same place after a cut. The check sheet shows the frame before and after each join and how far
the face moved:

- Under about 3 % of the picture: reads as a normal jump cut. Fine in a talking video.
- More: it shows. Three ways out: start an on-camera graphic just before the join so the eye is elsewhere, move the
  cut to another word, or leave the pause in.

## Joining takes

`cut.py join A.mp4 B.mp4 --out whole.mp4` puts takes one after another at the first take's size and frame rate. Cut
each take first, then join, then run the picture steps on the joined file so one colour match covers it. If the
takes were shot on different days, grade each one before joining instead: each needs its own match.

## What it does not do

No music, no B-roll, no zooms, no transitions, no intro or outro. It makes a clean, tight single-camera talk.
