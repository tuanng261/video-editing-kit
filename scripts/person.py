"""The person look: skin only, and the size and place of the face. The room is left alone.

  person.py options TAKE [--at S] [--around k=v,...] [--out sheet.jpg]    untouched first, then one step each way
  person.py save --set light=0.3,warm=0.2,shine=0.4,smooth=0.1            saves the pick in the settings file
  person.py face TAKE                                                      measures the face in this take
  person.py face-save TAKE                                                 makes this take's face size and place the target
  person.py face-fit TAKE                                                  the crop that brings this take to the target

Skin settings: light (+ lighter, - darker), warm (+ warmer, - cooler), shine (0-1, how much the bright shine on
forehead and nose comes down), smooth (0-0.3; keep it low, this is not a beauty filter).
There is no default direction: what is right for one skin is wrong for another, so the sheet shows both ways.
"""
import argparse, json, os, sys

import numpy as np
from PIL import Image, ImageFilter

import kit, look, seeing

NEUTRAL = dict(light=0.0, warm=0.0, shine=0.0, smooth=0.0)
STEPS = [("lighter", dict(light=+0.35)), ("darker", dict(light=-0.35)), ("warmer", dict(warm=+0.35)),
         ("cooler", dict(warm=-0.35)), ("less shine", dict(shine=+0.5)), ("a little smoother", dict(smooth=+0.12))]
TOL_SIZE, TOL_PLACE, MAX_ZOOM = 0.02, 0.015, 1.35


def chroma(img8):
    f = img8.astype(np.float32)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    return -0.169 * r - 0.331 * g + 0.5 * b, 0.5 * r - 0.419 * g - 0.081 * b


def skin_model(img8, face):
    """Where this person's skin sits in colour, read from the middle of the face."""
    h, w = img8.shape[:2]
    x0, x1 = int((face["x"] + 0.25 * face["w"]) * w), int((face["x"] + 0.75 * face["w"]) * w)
    y0, y1 = int((face["y"] + 0.30 * face["h"]) * h), int((face["y"] + 0.80 * face["h"]) * h)
    patch = img8[y0:y1, x0:x1]
    cb, cr = chroma(patch)
    y = kit.luma(kit.to_linear(patch))
    return dict(cb=float(np.median(cb)), cr=float(np.median(cr)), spread=float(max(6.0, 2.2 * np.std(cb) + 2.2 * np.std(cr))),
                y_hi=float(np.percentile(y, 80)), y_lo=float(np.percentile(y, 5)))


def skin_mask(img8, model, matte=None):
    cb, cr = chroma(img8)
    d2 = (cb - model["cb"]) ** 2 + (cr - model["cr"]) ** 2
    m = np.exp(-d2 / (2 * model["spread"] ** 2)).astype(np.float32)
    y = kit.luma(kit.to_linear(img8))
    m *= np.clip((y - 0.25 * model["y_lo"]) / max(0.75 * model["y_lo"], 1e-4), 0, 1)     # not the deep shadows
    if matte is not None:
        m *= matte                                                                   # only on the person, not on a skin-coloured wall
    small = Image.fromarray((m * 255).astype(np.uint8)).resize((img8.shape[1] // 4, img8.shape[0] // 4), Image.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(2))
    return np.asarray(small.resize((img8.shape[1], img8.shape[0]), Image.BILINEAR), np.float32) / 255.0


def apply(img8, p, model, matte=None):
    p = {**NEUTRAL, **p}
    if p == NEUTRAL:
        return img8
    m = skin_mask(img8, model, matte)[..., None]
    lin = kit.to_linear(img8)
    out = lin
    if p["smooth"] > 0:
        r = max(2, int(img8.shape[1] / 220))
        soft = kit.to_linear(np.asarray(Image.fromarray(img8).filter(ImageFilter.GaussianBlur(r))))
        out = out + (soft - out) * min(p["smooth"], 0.3)
    y = kit.luma(out)[..., None]
    if p["shine"] > 0:
        knee = model["y_hi"]
        y2 = np.where(y > knee, knee + (y - knee) * (1 - 0.75 * p["shine"]), y)
        out = out * (y2 / np.maximum(y, 1e-6))
        y = y2
    if p["warm"] != 0:
        g = np.array([1 + 0.10 * p["warm"], 1.0, 1 - 0.14 * p["warm"]], np.float32)
        w = out * g
        out = w * (y / np.maximum(kit.luma(w)[..., None], 1e-6))
    if p["light"] != 0:
        k = 2.0 ** (0.45 * p["light"])
        out = out * (k / (1 + (k - 1) * y))
    return kit.to_srgb8(lin + (np.clip(out, 0, 1) - lin) * m)


# ---------------------------------------------------------------- face size and place
def fit_filter(face, target, w, h):
    """The crop + scale that puts this take's face at the target size and place. Returns (filter or None, notes)."""
    k = target["w"] / face["w"]
    dx, dy = face["cx"] - target["cx"], face["cy"] - target["cy"]
    if abs(k - 1) <= TOL_SIZE and abs(dx) <= TOL_PLACE and abs(dy) <= TOL_PLACE:
        return None, ["face already at the target size and place"]
    notes = []
    if k < 1:
        notes.append(f"this take is framed {1 / k:.2f}x tighter than the target: a crop cannot make the face smaller. Left as it is.")
        return None, notes
    if k > MAX_ZOOM:
        notes.append(f"the face would need {k:.2f}x zoom; held at {MAX_ZOOM}x to keep the picture sharp. Reshoot closer if it matters.")
        k = MAX_ZOOM
    cw, ch = int(round(w / k / 2) * 2), int(round(h / k / 2) * 2)
    x = face["cx"] * w - target["cx"] * cw
    y = face["cy"] * h - target["cy"] * ch
    xc, yc = float(np.clip(x, 0, w - cw)), float(np.clip(y, 0, h - ch))
    if abs(xc - x) > 2 or abs(yc - y) > 2:
        notes.append("the face cannot reach the exact target place without leaving the picture; placed as near as the frame allows")
    return f"crop={cw}:{ch}:{int(xc)}:{int(yc)},scale={w}:{h}:flags=lanczos", notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["options", "save", "face", "face-save", "face-fit"])
    ap.add_argument("take", nargs="?")
    ap.add_argument("--at", type=float)
    ap.add_argument("--around", default="")
    ap.add_argument("--set", dest="set_", default="")
    ap.add_argument("--out")
    ap.add_argument("--settings")
    a = ap.parse_args()
    s = kit.load_settings(a.settings)

    def parse(text):
        out = {}
        for part in filter(None, text.split(",")):
            k, v = part.split("=")
            if k.strip() not in NEUTRAL:
                sys.exit(f"unknown setting '{k}'. Use: " + ", ".join(NEUTRAL))
            out[k.strip()] = float(v)
        return out

    if a.cmd == "save":
        s["person"] = {**NEUTRAL, **parse(a.set_)}
        print("saved in", kit.save_settings(s, a.settings))
        return
    if not a.take:
        sys.exit("give a take")
    info = kit.probe(a.take)
    face = seeing.face_of_take(a.take)
    if face is None:
        sys.exit("no face found (this step needs a Mac with Xcode's command line tools, and a face in the picture)")

    if a.cmd == "options":
        base = {**NEUTRAL, **(parse(a.around) if a.around else s["person"])}
        t = a.at if a.at is not None else info["dur"] * 0.4
        img = kit.grab(a.take, t, width=1280)
        if s["look"].get("set"):
            img = look.on_still(img, s["look"]["set"])              # the skin is judged under the room look, as it will be seen
        matte = seeing.matte_of(img)
        model = skin_model(img, face)
        tiles = [("untouched skin", img)]
        if base != NEUTRAL:
            tiles.append(("current pick", apply(img, base, model, matte)))
        for name, d in STEPS:
            p = {k: round(base[k] + d.get(k, 0), 3) for k in NEUTRAL}
            tiles.append((name + "  " + ",".join(f"{k}={v}" for k, v in p.items() if v), apply(img, p, model, matte)))
        out = a.out or os.path.join(kit.cache("sheets"), kit.key_of(a.take) + "_person.jpg")
        print(kit.sheet(tiles, out, cols=3, title="Person look (skin only). First tile: untouched. Both directions are shown on purpose."))
    elif a.cmd == "face":
        print(json.dumps({k: round(v, 4) for k, v in face.items()}))
    elif a.cmd == "face-save":
        s["face"] = dict(w=round(face["w"], 4), cx=round(face["cx"], 4), cy=round(face["cy"], 4), take=os.path.basename(a.take))
        print("saved in", kit.save_settings(s, a.settings), s["face"])
    else:
        if not s["face"].get("w"):
            sys.exit("no target saved yet: run 'person.py face-save' on the take whose framing you like")
        vf, notes = fit_filter(face, s["face"], info["w"], info["h"])
        print(json.dumps(dict(filter=vf, notes=notes)))


if __name__ == "__main__":
    main()
