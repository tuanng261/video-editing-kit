"""Review sheets: the finished video as rows of frames at a size where text and faces can be read.

  sheet.py VIDEO [--every 3] [--spans 12-20:1,45-50:0.5] [--out FOLDER] [--against ORIGINAL]

--every: one frame every N seconds over the whole file. --spans: closer steps over the parts that changed.
--against: puts the same moment of another file (the take before the change) beside each frame.
A thumbnail strip is not a check: each tile is 640 px wide, six to a sheet.
"""
import argparse, os

import kit


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--every", type=float, default=3.0)
    ap.add_argument("--spans", default="")
    ap.add_argument("--against")
    ap.add_argument("--out")
    a = ap.parse_args()
    info = kit.probe(a.video)
    times = []
    t = 0.5
    while t < info["dur"]:
        times.append(t); t += a.every
    for sp in filter(None, a.spans.split(",")):
        rng, step = sp.split(":")
        b, e = map(float, rng.split("-"))
        t = b
        while t <= min(e, info["dur"] - 0.05):
            times.append(t); t += float(step)
    times = sorted(set(round(x, 2) for x in times))
    out = a.out or kit.cache("review", kit.key_of(a.video))
    per = 3 if a.against else 6
    sheets = []
    for i in range(0, len(times), per):
        tiles = []
        for t in times[i:i + per]:
            lab = f"{int(t // 60)}:{t % 60:05.2f}"
            if a.against:
                tiles.append((lab + " before", kit.grab(a.against, t, width=640)))
            tiles.append((lab, kit.grab(a.video, t, width=640)))
        sheets.append(kit.sheet(tiles, os.path.join(out, f"sheet_{i // per + 1:03d}.jpg"), cols=2 if a.against else 3))
    print(f"{len(sheets)} sheet(s), {len(times)} frames, in {out}")
    for p in sheets:
        print(p)


if __name__ == "__main__":
    main()
