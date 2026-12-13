"""Applies the saved picture settings to a take in one pass: face size and place, room look (matched to the
reference), person look, background.

  render.py TAKE [--out FILE] [--still SECONDS] [--only face,look,person,background] [--no-match]
            [--from S --to S] [--settings FILE]

--still writes one picture instead of a video: look at stills before spending minutes on a render.
The result is never written over an older file: that one moves to '_previous versions/'.
"""
import argparse, json, os, shutil, subprocess, sys

import numpy as np
from PIL import Image

import background, kit, look, person, seeing


def plan(take, s, only, match=True):
    info = kit.probe(take)
    kit.hdr_note(info)
    P = dict(info=info, notes=[], vf=None, cube=None, person=None, bg=None, face=None)
    face = seeing.face_of_take(take) if (only & {"face", "person", "background"}) else None
    if "face" in only and s["face"].get("w"):
        if face is None:
            P["notes"].append("face size: no face found, step skipped")
        else:
            P["vf"], notes = person.fit_filter(face, s["face"], info["w"], info["h"])
            P["notes"] += ["face size: " + n for n in notes]
            if P["vf"]:
                face = seeing.face_of_take(take, P["vf"])
    P["face"] = face
    if "look" in only and s["look"].get("set"):
        p = s["look"]["set"]
        if match:
            trim, note = look.match_trim(take, s["look"], P["vf"])
            p = look.plus(p, trim)
            P["notes"].append(f"room look: matched to the reference with trim {trim}" + (f" ({note})" if note else ""))
        P["look_set"] = p
        P["cube"] = look.write_cube(p, os.path.join(kit.cache("cubes"), kit.key_of(take) + ".cube"))
    if "person" in only and any(s["person"].get(k) for k in person.NEUTRAL):
        if face is None:
            P["notes"].append("person look: no face found, step skipped")
        else:
            P["person"] = s["person"]
    if "background" in only and s["background"].get("mode", "keep") != "keep":
        P["bg"] = s["background"]
    return P


def chain(P, extra=None):
    parts = [P["vf"], f"lut3d=file='{P['cube']}':interp=tetrahedral" if P["cube"] else None, extra]
    return ",".join(p for p in parts if p) or None


def still(take, t, P):
    img = kit.grab(take, t, vf=P["vf"])
    if P["cube"]:
        img = look.on_still(img, P["look_set"])
    matte = seeing.matte_of(img) if (P["person"] or P["bg"]) else None
    if (P["person"] or P["bg"]) and matte is None:
        P["notes"].append("person and background steps skipped: the person could not be cut out on this machine")
        return img
    if P["person"]:
        img = person.apply(img, P["person"], person.skin_model(img, P["face"]), matte)
    if P["bg"]:
        h, w = img.shape[:2]
        img = background.compose(img, matte, P["bg"], background.plate(P["bg"], w, h))
    return img


def video(take, out, P, t0=None, t1=None):
    info = P["info"]
    w, h = info["w"], info["h"]
    cut = (["-ss", f"{t0:.3f}"] if t0 is not None else []) + (["-to", f"{t1:.3f}"] if t1 is not None else [])
    part = os.path.splitext(out)[0] + ".part.mp4"
    if not (P["person"] or P["bg"]):                          # colour and crop only: ffmpeg does it alone, fast
        vf = chain(P)
        cmd = ["ffmpeg", "-y", "-v", "error", *cut, "-i", take]
        cmd += (["-vf", vf] if vf else []) + ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
                                              "-c:a", "copy", "-movflags", "+faststart", part]
        kit.sh(cmd)
    else:
        if seeing.vision_bin() is None:
            sys.exit("the person and background steps need a Mac with Xcode's command line tools. Run with --only face,look")
        key = kit.key_of(take) + (f"_{t0}_{t1}" if t0 is not None or t1 is not None else "")
        fin, fout = kit.cache("mattes", key, "in"), kit.cache("mattes", key, "out")
        if not os.listdir(fin):
            print("1/3 small copies of every frame, for the cut-out...")
            kit.sh(["ffmpeg", "-y", "-v", "error", *cut, "-i", take, "-vf", ",".join(x for x in (P["vf"], "scale=1024:-2") if x),
                    "-q:v", "3", os.path.join(fin, "%06d.jpg")])
        print("2/3 cutting the person out of every frame (the slow step)...")
        seeing.mattes(fin, fout, "accurate")
        names = sorted(os.listdir(fin))
        print(f"3/3 colour and background on {len(names)} frames...")
        first = np.asarray(Image.open(os.path.join(fin, names[len(names) // 3])).convert("RGB"))
        if P["cube"]:
            first = look.on_still(first, P["look_set"])
        model = person.skin_model(first, P["face"]) if P["person"] else None
        pl = background.plate(P["bg"], w, h) if P["bg"] else None
        src = take
        if cut:                                               # the sound of the same stretch
            src = os.path.join(kit.cache("mattes", key), "cut.mov")
            kit.sh(["ffmpeg", "-y", "-v", "error", *cut, "-i", take, "-vn", "-c:a", "copy", src])
        wr = kit.writer(part, w, h, info["fps_s"], audio_from=src)
        reader_cmd_vf = chain(P)
        frames = kit.reader(take if not cut else take, vf=reader_cmd_vf, size=(w, h)) if not cut else _cut_reader(take, cut, reader_cmd_vf, w, h)
        for i, frame in enumerate(frames):
            if i >= len(names):
                break
            m = Image.open(os.path.join(fout, os.path.splitext(names[i])[0] + ".png")).convert("L").resize((w, h), Image.BILINEAR)
            matte = np.asarray(m, np.float32) / 255.0
            if P["person"]:
                frame = person.apply(frame, P["person"], model, matte)
            if P["bg"]:
                frame = background.compose(frame, matte, P["bg"], pl)
            wr.stdin.write(np.ascontiguousarray(frame).tobytes())
            if i % 150 == 0:
                print(f"   frame {i} of {len(names)}", flush=True)
        wr.stdin.close()
        if wr.wait() != 0:
            sys.exit("the encoder failed")
    old = kit.keep_previous(out)
    os.replace(part, out)
    return old


def _cut_reader(take, cut, vf, w, h):
    cmd = ["ffmpeg", "-v", "error", *cut, "-i", take] + (["-vf", vf] if vf else []) + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = w * h * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    p.stdout.close(); p.wait()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("take")
    ap.add_argument("--out"); ap.add_argument("--still", type=float)
    ap.add_argument("--only", default="face,look,person,background")
    ap.add_argument("--no-match", action="store_true")
    ap.add_argument("--from", dest="t0", type=float); ap.add_argument("--to", dest="t1", type=float)
    ap.add_argument("--settings")
    a = ap.parse_args()
    kit.need("ffmpeg", "ffprobe")
    s = kit.load_settings(a.settings)
    P = plan(a.take, s, set(a.only.split(",")), match=not a.no_match)
    stem = os.path.splitext(a.take)[0]
    if a.still is not None:
        out = a.out or os.path.join(kit.cache("stills"), kit.key_of(a.take) + f"_{a.still:.1f}.png")
        before = kit.grab(a.take, a.still)
        after = still(a.take, a.still, P)
        Image.fromarray(after).save(out)
        kit.sheet([("untouched", before), ("with your settings", after)], os.path.splitext(out)[0] + "_compare.jpg", cols=2, tile_w=960)
        print("still:", out, "| side by side:", os.path.splitext(out)[0] + "_compare.jpg")
    else:
        out = a.out or stem + " - graded.mp4"
        old = video(a.take, out, P, a.t0, a.t1)
        print("wrote", out + (f" (the older file moved to {old})" if old else ""))
    for n in P["notes"]:
        print("note:", n)


if __name__ == "__main__":
    main()
