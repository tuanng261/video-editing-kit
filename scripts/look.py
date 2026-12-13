"""The room look: one colour setting for the whole picture, picked from stills and then matched on every take.

  look.py options TAKE [--at SECONDS] [--around k=v,...] [--step 1] [--out sheet.jpg]
        a sheet with the untouched picture first, then one step in each direction
  look.py save TAKE --set exposure=0.3,temp=0.2 [--at SECONDS]
        saves the pick in the settings file together with what the face measured under it (the reference)
  look.py match TAKE
        how far this take is from the reference, and the small trim that brings it there

The look is five numbers: exposure (stops), contrast (1 = none), temp (+ warmer, - cooler), tint (+ magenta,
- green), sat (1 = none). It is applied as a 3D colour table, so stills and video get exactly the same maths.
"""
import argparse, json, os, sys

import numpy as np

import kit, seeing

NEUTRAL = dict(exposure=0.0, contrast=1.0, temp=0.0, tint=0.0, sat=1.0)
STEPS = [("brighter", dict(exposure=+0.35)), ("darker", dict(exposure=-0.30)), ("warmer", dict(temp=+0.35)),
         ("cooler", dict(temp=-0.35)), ("more contrast", dict(contrast=+0.10)), ("softer", dict(contrast=-0.07)),
         ("richer colour", dict(sat=+0.12)), ("calmer colour", dict(sat=-0.12))]


def grade(lin, p):
    """The look on linear-light RGB (float array, last axis 3)."""
    p = {**NEUTRAL, **p}
    y0 = kit.luma(lin)[..., None]
    g = np.array([1 + 0.12 * p["temp"] + 0.04 * p["tint"], 1 - 0.06 * p["tint"], 1 - 0.16 * p["temp"] + 0.04 * p["tint"]], np.float32)
    out = lin * g
    y1 = kit.luma(out)[..., None]
    out = out * (y0 / np.maximum(y1, 1e-6))                     # a colour change, not a brightness change
    k = 2.0 ** p["exposure"]
    y = y0 * k / (1 + (k - 1) * y0)                             # lifts the middle, keeps white white
    c = p["contrast"]
    if c != 1.0:
        y = np.clip(0.18 * (np.maximum(y, 1e-6) / 0.18) ** c, 0, 1)
    out = out * (y / np.maximum(y0, 1e-6))
    out = y + (out - y) * p["sat"]
    return np.clip(out, 0, 1)


def on_still(img8, p):
    return kit.to_srgb8(grade(kit.to_linear(img8), p))


def write_cube(p, path, n=33):
    ax = np.linspace(0, 1, n, dtype=np.float32)
    b, g, r = np.meshgrid(ax, ax, ax, indexing="ij")           # .cube order: red changes fastest
    v = np.stack([r, g, b], -1).reshape(-1, 3)
    lin = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4).astype(np.float32)
    o = grade(lin, p)
    o = np.where(o <= 0.0031308, o * 12.92, 1.055 * np.maximum(o, 1e-9) ** (1 / 2.4) - 0.055)
    with open(path, "w") as f:
        f.write(f"LUT_3D_SIZE {n}\n")
        f.write("\n".join(f"{a:.6f} {b_:.6f} {c:.6f}" for a, b_, c in np.clip(o, 0, 1)))
        f.write("\n")
    return path


def parse_set(text):
    out = {}
    for part in filter(None, (text or "").split(",")):
        k, v = part.split("=")
        if k.strip() not in NEUTRAL:
            sys.exit(f"unknown setting '{k}'. Use: " + ", ".join(NEUTRAL))
        out[k.strip()] = float(v)
    return out


def plus(base, delta, step=1.0):
    p = {**NEUTRAL, **base}
    for k, v in delta.items():
        p[k] = round(p[k] + v * step, 4)
    return p


# ---------------------------------------------------------------- measuring a take
def patch_stats(video, vf=None, n=5):
    """What the take looks like before any look: mean linear RGB of the middle of the face (or of the whole
    picture when no face can be found), over n moments."""
    info = kit.probe(video)
    face = seeing.face_of_take(video, vf)
    vals = []
    for t in kit.sample_times(info, n):
        lin = kit.to_linear(kit.grab(video, t, vf=vf, width=960))
        if face:
            h, w = lin.shape[:2]
            x0, x1 = int((face["x"] + 0.25 * face["w"]) * w), int((face["x"] + 0.75 * face["w"]) * w)
            y0, y1 = int((face["y"] + 0.30 * face["h"]) * h), int((face["y"] + 0.80 * face["h"]) * h)
            lin = lin[y0:y1, x0:x1]
        vals.append(lin.reshape(-1, 3).mean(0))
    return dict(rgb=[float(x) for x in np.mean(vals, 0)], on="face" if face else "whole picture")


def describe(rgb):
    rgb = np.asarray(rgb, np.float32)
    return dict(y=float(kit.luma(rgb)), rb=float(np.log(rgb[0] / rgb[2])))


def match_trim(video, look, vf=None):
    """The trim (exposure, temp) that makes this take's face measure like the saved reference under the saved look."""
    ref = look.get("reference")
    if not ref:
        return {}, "no reference saved"
    st = patch_stats(video, vf)
    if st["on"] != ref.get("on"):
        return {}, f"reference was measured on the {ref.get('on')}, this take on the {st['on']}: not matched"
    want = describe(ref["rgb"])
    trim = dict(exposure=0.0, temp=0.0)
    raw = np.asarray(st["rgb"], np.float32)
    for _ in range(8):
        got = describe(grade(raw[None], plus(look["set"], trim))[0])
        trim["exposure"] += 0.8 * float(np.log2(want["y"] / max(got["y"], 1e-6)))
        trim["temp"] += 0.8 * (want["rb"] - got["rb"]) / 0.29
    note = ""
    lim = dict(exposure=0.7, temp=0.6)
    for k in trim:
        if abs(trim[k]) > lim[k]:
            note = "this take was lit very differently from the reference: the match is partial, look at a still"
            trim[k] = float(np.clip(trim[k], -lim[k], lim[k]))
        trim[k] = round(trim[k], 3)
    return trim, note


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["options", "save", "match"])
    ap.add_argument("take")
    ap.add_argument("--at", type=float)
    ap.add_argument("--around", default="")
    ap.add_argument("--set", dest="set_", default="")
    ap.add_argument("--step", type=float, default=1.0)
    ap.add_argument("--out")
    ap.add_argument("--settings")
    a = ap.parse_args()
    s = kit.load_settings(a.settings)
    info = kit.probe(a.take)
    kit.hdr_note(info)
    t = a.at if a.at is not None else info["dur"] * 0.4

    if a.cmd == "options":
        base = parse_set(a.around) if a.around else s["look"].get("set", {})
        img = kit.grab(a.take, t, width=1280)
        tiles = [("untouched", img)]
        if base and plus(base, {}) != NEUTRAL:
            tiles.append(("current pick", on_still(img, base)))
        for name, d in STEPS:
            tiles.append((name + "  " + ",".join(f"{k}={v}" for k, v in plus(base, d, a.step).items() if v != NEUTRAL[k]), on_still(img, plus(base, d, a.step))))
        out = a.out or os.path.join(kit.cache("sheets"), kit.key_of(a.take) + "_look.jpg")
        print(kit.sheet(tiles, out, cols=3, title="Room look: pick one, or name a mix. The first tile is the untouched picture."))
    elif a.cmd == "save":
        p = plus(parse_set(a.set_), {})
        st = patch_stats(a.take)
        after = grade(np.asarray(st["rgb"], np.float32)[None], p)[0]
        s["look"] = dict(set=p, reference=dict(rgb=[round(float(x), 5) for x in after], on=st["on"], take=os.path.basename(a.take)))
        print("saved in", kit.save_settings(s, a.settings), "| reference measured on the", st["on"])
    else:
        if not s["look"].get("set"):
            sys.exit("no look saved yet: run 'look.py options', pick, then 'look.py save'")
        trim, note = match_trim(a.take, s["look"])
        print(json.dumps(dict(trim=trim, note=note)))


if __name__ == "__main__":
    main()
