"""Cutting: takes out the dead air, the long pauses and the retakes, and joins takes. Done from what was said.

  cut.py plan TAKE [--pause 0.9] [--leave 0.35]     proposes cuts -> TAKE.cuts.json, and prints them to read
  cut.py apply TAKE [--out FILE]                    makes the cut video from the cuts that are switched on
  cut.py check CUT_VIDEO TAKE                       a sheet with the frame before and after every join
  cut.py join A B [C ...] --out FILE                puts takes one after another

Run 'graphics.py words TAKE' first. Cut before colour, graphics and publishing: all of those are timed to the result.

The plan proposes; a person or Claude decides. Open TAKE.cuts.json, read each proposed cut against the transcript,
and set "on" to false for any that would remove something wanted. Add your own cuts with "from" and "to" in seconds.
"""
import argparse, json, os, re, subprocess, sys

import kit, seeing

HEAD, TAIL = 0.35, 0.6           # sound kept before the first word and after the last
FADE = 0.012                     # a 12 ms fade on each side of a join: no click


def norm(w):
    return re.sub(r"[^a-z0-9']+", "", w.lower())


def paths(take):
    stem = os.path.splitext(take)[0]
    return dict(words=stem + ".words.json", cuts=stem + ".cuts.json")


def find_retakes(words, min_words=3, look=40, gap=0.25):
    """A retake: the speaker starts a phrase, stops, and starts the same phrase again. The first try is the cut.
    Found as min_words or more words that come again within the next `look` words, the second start after a small gap."""
    n = [norm(w["w"]) for w in words]
    out, i = [], 0
    while i < len(words) - min_words:
        hit = None
        for j in range(i + 1, min(i + look, len(words) - min_words + 1)):
            if n[j] != n[i] or not n[i]:
                continue
            k = 0
            while j + k < len(words) and i + k < j and n[i + k] == n[j + k]:
                k += 1
            if k >= min_words and words[j]["s"] - words[j - 1]["e"] >= gap:
                hit = (j, k)                                   # keep looking: the last restart is the keeper
        if hit:
            j, k = hit
            out.append(dict(kind="retake", **{"from": round(max(0, words[i]["s"] - 0.08), 3), "to": round(max(0, words[j]["s"] - 0.08), 3)},
                            said=" ".join(w["w"] for w in words[i:j]), reason=f"starts again with \"{' '.join(w['w'] for w in words[j:j + k])}\"", on=True, check=True))
            i = j
        else:
            i += 1
    return out


def plan(take, pause, leave):
    P = paths(take)
    if not os.path.exists(P["words"]):
        sys.exit("run 'graphics.py words TAKE' first")
    words = json.load(open(P["words"], encoding="utf-8"))
    if not words:
        sys.exit("no speech found in this take")
    info = kit.probe(take)
    cuts = []
    if words[0]["s"] > HEAD + 0.3:
        cuts.append(dict(kind="start", **{"from": 0.0, "to": round(words[0]["s"] - HEAD, 3)}, reason="before the first word", on=True))
    retakes = find_retakes(words)
    cuts += retakes
    inside = lambda t: any(c["from"] <= t <= c["to"] for c in retakes)
    for a, b in zip(words, words[1:]):
        g = b["s"] - a["e"]
        if g > pause and not inside(a["e"]) and not inside(b["s"]):
            mid = leave / 2
            cuts.append(dict(kind="pause", **{"from": round(a["e"] + mid, 3), "to": round(b["s"] - mid, 3)},
                             reason=f"{g:.1f} s of silence after \"{a['w']}\"", on=True))
    if info["dur"] - words[-1]["e"] > TAIL + 0.3:
        cuts.append(dict(kind="end", **{"from": round(words[-1]["e"] + TAIL, 3), "to": round(info["dur"], 3)}, reason="after the last word", on=True))
    cuts.sort(key=lambda c: c["from"])
    json.dump(dict(take=os.path.basename(take), cuts=cuts), open(P["cuts"], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return cuts, info


def keeps(cuts, dur, fps):
    """The stretches that stay, snapped to whole frames."""
    on = sorted((c["from"], c["to"]) for c in cuts if c.get("on", True) and c["to"] > c["from"])
    merged = []
    for a, b in on:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    out, t = [], 0.0
    for a, b in merged:
        if a - t > 2 / fps:
            out.append((t, a))
        t = b
    if dur - t > 2 / fps:
        out.append((t, dur))
    snap = lambda x: round(round(x * fps) / fps, 4)
    return [(snap(a), snap(b)) for a, b in out if snap(b) > snap(a)]


def apply(take, out):
    P = paths(take)
    if not os.path.exists(P["cuts"]):
        sys.exit("run 'cut.py plan TAKE' first")
    info = kit.probe(take)
    cuts = json.load(open(P["cuts"], encoding="utf-8"))["cuts"]
    K = keeps(cuts, info["dur"], info["fps"])
    if not K:
        sys.exit("nothing would be left")
    parts, labels = [], ""
    for i, (a, b) in enumerate(K):
        d = b - a
        parts.append(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS,afade=t=in:d={FADE},afade=t=out:st={max(0, d - FADE):.4f}:d={FADE}[a{i}]")
        labels += f"[v{i}][a{i}]"
    parts.append(f"{labels}concat=n={len(K)}:v=1:a=1[v][a]")
    part = os.path.splitext(out)[0] + ".part.mp4"
    kit.sh(["ffmpeg", "-y", "-v", "error", "-i", take, "-filter_complex", ";".join(parts), "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", part])
    old = kit.keep_previous(out)
    os.replace(part, out)
    joins, t = [], 0.0
    for a, b in K[:-1]:
        t += b - a
        joins.append(round(t, 3))
    json.dump(dict(keeps=K, joins=joins), open(os.path.splitext(out)[0] + ".joins.json", "w"))
    return K, joins, old, info


def check(cut_video, take):
    """Before and after every join, side by side, with how far the face jumps."""
    jp = os.path.splitext(cut_video)[0] + ".joins.json"
    if not os.path.exists(jp):
        sys.exit("no joins file next to this video: it was not made by 'cut.py apply'")
    joins = json.load(open(jp))["joins"]
    info = kit.probe(cut_video)
    f = 1 / info["fps"]
    tiles, notes = [], []
    d = kit.cache("cut", "joins_" + kit.key_of(cut_video))
    from PIL import Image
    for i, t in enumerate(joins):
        a, b = kit.grab(cut_video, max(0, t - 2 * f), width=960), kit.grab(cut_video, t + f, width=960)
        pa, pb = os.path.join(d, f"{i}a.png"), os.path.join(d, f"{i}b.png")
        Image.fromarray(a).save(pa); Image.fromarray(b).save(pb)
        found = seeing.faces_in([pa, pb])
        lab = ""
        if found and found[pa] and found[pb]:
            fa, fb = found[pa][0], found[pb][0]
            jump = max(abs((fa["x"] + fa["w"] / 2) - (fb["x"] + fb["w"] / 2)), abs((fa["y"] + fa["h"] / 2) - (fb["y"] + fb["h"] / 2)))
            lab = f"  face moves {jump * 100:.1f} % of the picture"
            if jump > 0.03:
                notes.append(f"join at {t:.2f} s: the face jumps {jump * 100:.1f} %. It will show. Cover it with a graphic that starts just before, or cut at a different word.")
        tiles += [(f"join {i + 1} at {t:.2f} s: last frame before" + lab, a), ("first frame after", b)]
    if not tiles:
        return None, notes
    return kit.sheet(tiles, os.path.join(d, "joins.jpg"), cols=2, tile_w=800, title="Every join. A small jump of the head is normal; a large one needs covering."), notes


def join(takes, out):
    info = kit.probe(takes[0])
    w, h, fps = info["w"], info["h"], info["fps_s"]
    cmd, parts, labels = ["ffmpeg", "-y", "-v", "error"], [], ""
    for i, t in enumerate(takes):
        cmd += ["-i", t]
        parts.append(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps},setsar=1[v{i}]")
        parts.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
        labels += f"[v{i}][a{i}]"
    part = os.path.splitext(out)[0] + ".part.mp4"
    cmd += ["-filter_complex", ";".join(parts) + f";{labels}concat=n={len(takes)}:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
            "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", part]
    kit.sh(cmd)
    old = kit.keep_previous(out)
    os.replace(part, out)
    return old


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["plan", "apply", "check", "join"])
    ap.add_argument("takes", nargs="+")
    ap.add_argument("--pause", type=float, default=0.9)
    ap.add_argument("--leave", type=float, default=0.35)
    ap.add_argument("--out")
    a = ap.parse_args()
    kit.need("ffmpeg", "ffprobe")
    take = a.takes[0]
    clock = lambda t: f"{int(t // 60)}:{t % 60:05.2f}"
    if a.cmd == "plan":
        cuts, info = plan(take, a.pause, a.leave)
        gone = sum(c["to"] - c["from"] for c in cuts)
        for c in cuts:
            print(f"{clock(c['from'])} - {clock(c['to'])}  {c['kind']:7s} {c['to'] - c['from']:5.1f} s  {c['reason']}" + (f"\n             removes: \"{c['said']}\"   <- read this one" if c.get("check") else ""))
        print(f"{len(cuts)} cut(s), {gone:.1f} s of {info['dur']:.1f} s would go ({100 * gone / info['dur']:.0f} %). Edit: {paths(take)['cuts']}")
    elif a.cmd == "apply":
        out = a.out or os.path.splitext(take)[0] + " - cut.mp4"
        K, joins, old, info = apply(take, out)
        kept = sum(b - a_ for a_, b in K)
        print(f"wrote {out}: {kept:.1f} s kept of {info['dur']:.1f} s, {len(joins)} join(s)" + (f" (the older file moved to {old})" if old else ""))
        print("the words file belongs to the uncut take: run 'graphics.py words' again on the cut video before graphics or publishing")
    elif a.cmd == "check":
        sheet, notes = check(take, a.takes[1] if len(a.takes) > 1 else None)
        print("joins sheet:", sheet if sheet else "no joins in this video")
        for n in notes:
            print("note:", n)
    else:
        if len(a.takes) < 2 or not a.out:
            sys.exit("give two or more takes and --out FILE")
        old = join(a.takes, a.out)
        print("wrote", a.out + (f" (the older file moved to {old})" if old else ""))


if __name__ == "__main__":
    main()
