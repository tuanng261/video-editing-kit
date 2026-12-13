"""What is behind the person. Needs the person cut out (Apple Vision, so a Mac). No green screen needed.

  background.py options TAKE [--at S] [--image FILE] [--out sheet.jpg]    untouched first, then every mode
  background.py save --mode keep|clean|blur|color|gradient|image [--color #hex] [--to #hex] [--image FILE] [--amount 0-1]
  background.py check TAKE                                                 does the light on the person fit the new background?

Modes: keep (the real room), clean (the real wall, creases and shadows evened out: for a plain wall or cloth),
blur (the real room, out of focus), color, gradient (color at the top to --to at the bottom), image (a still photo).
"""
import argparse, json, os, sys

import numpy as np
from PIL import Image, ImageFilter

import kit, look, seeing

MODES = ("keep", "clean", "blur", "color", "gradient", "image")


def alpha_of(matte, tight=False):
    """The cut-out's edge. Tight when the new background is much darker than the old room: there a thin rim of the old
    bright wall shows as a light line around the person, which reads worse than losing a hair's width."""
    lo, span = (0.38, 0.55) if tight else (0.10, 0.80)
    return np.clip((matte - lo) / span, 0, 1)[..., None]


def edge_repair(lin, matte):
    """On the person's outline the camera has mixed in the old bright wall. There the colour is taken from just inside the
    person (a blur that only counts pixels well inside the cut-out), so no light line is left on a dark background."""
    h, w = matte.shape
    inside = np.clip((matte - 0.9) / 0.1, 0, 1)
    def blur(a):
        im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).resize((w // 2, h // 2), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3))
        return np.asarray(im.resize((w, h), Image.BILINEAR), np.float32) / 255.0
    den = blur(inside)[..., None]
    num = np.stack([blur(np.sqrt(lin[..., c]) * inside) for c in range(3)], -1)
    inner = (num / np.maximum(den, 1e-3)) ** 2
    band = ((1 - inside) * np.clip(den[..., 0] * 4, 0, 1))[..., None]      # only where there is an inside nearby
    return lin + (inner - lin) * band


def behind(img8, alpha, radius):
    """The room without the person: a blur that ignores the person's pixels, so no halo of skin or shirt leaks into the wall."""
    h, w = img8.shape[:2]
    sw, sh = max(2, w // 8), max(2, h // 8)
    keep = 1 - alpha[..., 0]
    lin = kit.to_linear(img8) * keep[..., None]
    def blur(a):
        im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).resize((sw, sh), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius))
        return np.asarray(im.resize((w, h), Image.BILINEAR), np.float32) / 255.0
    num = np.stack([blur(lin[..., c] ** 0.5) for c in range(3)], -1) ** 2       # blurred in a gentler curve: fewer bands in dark walls
    den = blur(keep)[..., None]
    return np.clip(num / np.maximum(den ** 2, 1e-3), 0, 1)


def plate(spec, w, h):
    """The new background as linear-light RGB, made once per take."""
    mode = spec["mode"]
    if mode == "color":
        return np.broadcast_to(kit.to_linear(np.array(kit.hexrgb(spec.get("color", "#FFFFFF")), np.uint8)), (h, w, 3)).copy()
    if mode == "gradient":
        a = kit.to_linear(np.array(kit.hexrgb(spec.get("color", "#FFFFFF")), np.uint8))
        b = kit.to_linear(np.array(kit.hexrgb(spec.get("to", "#E6EBF2")), np.uint8))
        t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        return np.broadcast_to(a + (b - a) * t, (h, w, 3)).copy()
    if mode == "image":
        im = Image.open(spec["image"]).convert("RGB")
        k = max(w / im.width, h / im.height)
        im = im.resize((int(im.width * k + 0.5), int(im.height * k + 0.5)), Image.LANCZOS)
        x, y = (im.width - w) // 2, (im.height - h) // 2
        return kit.to_linear(np.asarray(im.crop((x, y, x + w, y + h))))
    return None


def compose(img8, matte, spec, pl=None):
    mode = spec.get("mode", "keep")
    if mode == "keep" or matte is None:
        return img8
    lin = kit.to_linear(img8)
    tight = False
    if pl is not None:
        room = lin[matte < 0.05]
        tight = len(room) > 0 and float(kit.luma(pl.reshape(-1, 3).mean(0))) < 0.5 * float(kit.luma(room.mean(0)))
    a = alpha_of(matte, tight)
    if tight:
        lin = edge_repair(lin, matte)
    amount = float(spec.get("amount", 1.0))
    if mode == "blur":
        bg = behind(img8, a, 1.5 + 4.5 * amount)
    elif mode == "clean":
        flat = behind(img8, a, 14)
        bg = lin + (flat - lin) * amount
    else:
        bg = pl
    return kit.to_srgb8(lin * a + bg * (1 - a))


def light_check(img8, matte, face, pl):
    """Plain warnings when the person's light and the new background will not look like one picture."""
    notes = []
    if pl is None or face is None:
        return notes
    h, w = img8.shape[:2]
    x0, x1 = int((face["x"] + 0.25 * face["w"]) * w), int((face["x"] + 0.75 * face["w"]) * w)
    y0, y1 = int((face["y"] + 0.30 * face["h"]) * h), int((face["y"] + 0.80 * face["h"]) * h)
    skin = kit.to_linear(img8[y0:y1, x0:x1]).reshape(-1, 3).mean(0)
    bg = pl.reshape(-1, 3).mean(0)
    if kit.luma(bg) > 0 and kit.luma(skin) / max(kit.luma(bg), 1e-4) < 0.22:
        notes.append("the person is much darker than this background: they will look cut out. Pick a darker background or brighten the person.")
    if kit.luma(bg) < 0.03 and kit.luma(skin) > 0.35:
        notes.append("a bright person on a near-black background shows every edge of the cut-out, hair most of all.")
    half = kit.to_linear(img8[y0:y1, x0:(x0 + x1) // 2]).mean(), kit.to_linear(img8[y0:y1, (x0 + x1) // 2:x1]).mean()
    if max(half) / max(min(half), 1e-4) > 1.6 and spec_is_flat(pl):
        notes.append("the face is lit clearly from one side; a flat, even background can make that look odd. A soft gradient hides it better.")
    return notes


def objects_note(img8, matte):
    """Everything that is not the person counts as background. Says so when there is clearly more than a wall."""
    g = kit.luma(kit.to_linear(img8))
    edges = (np.abs(np.diff(g, axis=1))[:-1, :] + np.abs(np.diff(g, axis=0))[:, :-1]) * (matte[:-1, :-1] < 0.05)
    busy = float((edges > 0.06).mean())
    if busy > 0.004:
        return ("there is more than a wall behind the person (a desk, a laptop, shelves): every mode except 'keep' blurs or "
                "removes those too, and hands resting on a desk will float. 'clean' is for a bare wall or cloth.")
    return None


def spec_is_flat(pl):
    return float(pl.std()) < 0.02 * max(float(pl.mean()), 1e-3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["options", "save", "check"])
    ap.add_argument("take", nargs="?")
    ap.add_argument("--at", type=float)
    ap.add_argument("--mode", choices=MODES)
    ap.add_argument("--color"); ap.add_argument("--to"); ap.add_argument("--image")
    ap.add_argument("--amount", type=float)
    ap.add_argument("--out"); ap.add_argument("--settings")
    a = ap.parse_args()
    s = kit.load_settings(a.settings)
    if a.cmd == "save":
        if not a.mode:
            sys.exit("give --mode")
        spec = {"mode": a.mode}
        for k in ("color", "to", "amount"):
            if getattr(a, k) is not None:
                spec[k] = getattr(a, k)
        if a.image:
            spec["image"] = os.path.abspath(a.image)
        if a.mode == "image" and not a.image:
            sys.exit("--mode image needs --image FILE")
        s["background"] = spec
        print("saved in", kit.save_settings(s, a.settings), spec)
        return
    info = kit.probe(a.take)
    t = a.at if a.at is not None else info["dur"] * 0.4
    img = kit.grab(a.take, t, width=1280)
    if s["look"].get("set"):
        img = look.on_still(img, s["look"]["set"])
    matte = seeing.matte_of(img)
    if matte is None:
        sys.exit("the person could not be cut out (this step needs a Mac with Xcode's command line tools)")
    h, w = img.shape[:2]
    face = seeing.face_of_take(a.take)
    if a.cmd == "options":
        st = s["style"]
        specs = [("clean wall", {"mode": "clean"}), ("room, out of focus", {"mode": "blur", "amount": 0.7}),
                 ("your paper colour", {"mode": "color", "color": st["paper"]}),
                 ("gradient", {"mode": "gradient", "color": st["paper"], "to": "#DDE3EC"}),
                 ("dark", {"mode": "gradient", "color": "#20242B", "to": "#0E1014"})]
        if a.image:
            specs.append(("your picture", {"mode": "image", "image": a.image}))
        tiles = [("untouched room", img)]
        if objects_note(img, matte):
            print("all modes:", objects_note(img, matte))
        for name, spec in specs:
            pl = plate(spec, w, h)
            warn = light_check(img, matte, face, pl)
            tiles.append((name + ("  (!) see notes" if warn else ""), compose(img, matte, spec, pl)))
            for n in warn:
                print(f"{name}: {n}")
        out = a.out or os.path.join(kit.cache("sheets"), kit.key_of(a.take) + "_background.jpg")
        print(kit.sheet(tiles, out, cols=3, title="Background. First tile: the untouched room. Look at the hair and the shoulders."))
    else:
        spec = s["background"]
        print(json.dumps(dict(mode=spec.get("mode"), notes=light_check(img, matte, face, plate(spec, w, h)))))


if __name__ == "__main__":
    main()
