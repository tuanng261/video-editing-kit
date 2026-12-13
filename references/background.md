# Background

No green screen is needed: the person is cut out of each frame by Apple's Vision (on the machine, nothing uploaded).
Green screen keying is not part of this kit.

## Modes

| Mode | What it does | Good for |
|---|---|---|
| `keep` | nothing | a room that already looks fine. The default, and often the right answer |
| `clean` | the real wall with creases, seams and small shadows evened out | a plain wall or a hung cloth |
| `blur` | the real room, out of focus (`--amount` 0 to 1) | a busy room behind the person |
| `color` | one flat colour (`--color`) | a brand colour, a studio look |
| `gradient` | `--color` at the top to `--to` at the bottom | the same, softer; hides uneven light best |
| `image` | a still photo, scaled to cover (`--image`) | a wall or room they like |

## What goes wrong, and what to tell the person

**Everything that is not the person is background.** A desk, a laptop, a plant, a chair back: all of it is blurred or
replaced along with the wall. Hands resting on a desk are left floating. The options sheet prints a note when it sees
more than a wall. If there is furniture in front of them, `keep` or a light `blur` are the honest choices.

**Light that does not match.** A person lit warmly from the left on a cool, even grey looks pasted on. The tool
checks three things and prints a warning for each: the person much darker than the new background, a bright person on
near-black, and a face lit from one side on a flat background. Pass the warnings on with the sheet. A soft gradient
or a blurred version of the real room forgives the most.

**Hair.** Loose or curly hair against a new background is where a cut-out shows. Look at the hair first on every
options sheet. Going from a bright room to a dark background is the hardest case: the tool tightens the edge and
repairs its colour, and a thin line can still remain on dark clothes.

**Movement.** Fast hands blur, and a blurred hand has no clean edge. Check a moment with a gesture, not only a still
pose: `background.py options TAKE --at <a moment with movement>`.

When two rounds have not produced a background they like, say plainly that the room is the limit, and suggest `keep`
with a good room look, or a reshoot against a plain wall with space behind them.
