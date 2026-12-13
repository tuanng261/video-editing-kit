"""Finding the face and the person in a take. Uses Apple's Vision through vision.swift, so it needs a Mac.

Other tools ask this file and get None back when Vision is not available; they then say what they skipped.
"""
import hashlib, json, os, shutil, subprocess, sys

import numpy as np
from PIL import Image

import kit


def vision_bin():
    """vision.swift, compiled once and kept in the cache."""
    if sys.platform != "darwin" or not shutil.which("swiftc"):
        return None
    src = os.path.join(kit.HERE, "vision.swift")
    tag = hashlib.md5(open(src, "rb").read()).hexdigest()[:8]
    out = os.path.join(kit.cache("bin"), f"vision_{tag}")
    if not os.path.exists(out):
        print("compiling the face and person finder (once, about a minute)...")
        r = subprocess.run(["swiftc", "-O", src, "-o", out], capture_output=True, text=True)
        if r.returncode != 0:
            print("could not compile vision.swift:\n" + r.stderr[-600:])
            return None
    return out


def faces_in(paths):
    """{path: [face boxes]} with boxes as fractions (x, y, w, h), largest first."""
    b = vision_bin()
    if not b:
        return None
    out = subprocess.check_output([b, "faces", *paths], text=True)
    return {j["file"]: j["faces"] for j in map(json.loads, out.strip().splitlines())}


def face_of_take(video, vf=None, n=7):
    """The face over a take: the median box of n samples. None when no face is found or Vision is missing."""
    info = kit.probe(video)
    d = kit.cache("faces", kit.key_of(video) + ("_" + hashlib.md5(vf.encode()).hexdigest()[:6] if vf else ""))
    paths = []
    for i, t in enumerate(kit.sample_times(info, n)):
        p = os.path.join(d, f"{i:02d}.png")
        if not os.path.exists(p):
            Image.fromarray(kit.grab(video, t, vf=vf, width=960)).save(p)
        paths.append(p)
    found = faces_in(paths)
    if found is None:
        return None
    boxes = [f[0] for f in found.values() if f]
    if len(boxes) < max(2, n // 2):
        return None
    med = {k: float(np.median([b[k] for b in boxes])) for k in "xywh"}
    med["spread"] = float(np.max([abs(b["w"] - med["w"]) / med["w"] for b in boxes]))   # how much the size moves in the take
    med["cx"], med["cy"] = med["x"] + med["w"] / 2, med["y"] + med["h"] / 2
    return med


def mattes(frames_dir, out_dir, level="accurate"):
    b = vision_bin()
    if not b:
        return False
    subprocess.run([b, "matte", frames_dir, out_dir, level], check=True, stdout=subprocess.DEVNULL)
    return True


def matte_of(img8, level="accurate"):
    """The person in one picture, as a float array 0-1 of the picture's size. None without Vision."""
    d = kit.cache("one_matte", hashlib.md5(img8.tobytes()[:200000]).hexdigest()[:12])
    src, dst = os.path.join(d, "in"), os.path.join(d, "out")
    os.makedirs(src, exist_ok=True)
    if not os.path.exists(os.path.join(dst, "f.png")):
        im = Image.fromarray(img8)
        im.resize((1024, max(2, int(im.height * 1024 / im.width))), Image.LANCZOS).save(os.path.join(src, "f.png"))
        if not mattes(src, dst, level):
            return None
    m = Image.open(os.path.join(dst, "f.png")).convert("L").resize((img8.shape[1], img8.shape[0]), Image.BILINEAR)
    return np.asarray(m, np.float32) / 255.0


def person_extent(matte, rows=(0.0, 1.0)):
    """Left and right edge of the person as fractions of the width, looking only at a band of rows (fractions of the height)."""
    h = matte.shape[0]
    cols = (matte[int(rows[0] * h):int(rows[1] * h)] > 0.5).mean(0)
    on = np.flatnonzero(cols > 0.04)
    if not len(on):
        return None
    return float(on[0] / matte.shape[1]), float((on[-1] + 1) / matte.shape[1])
