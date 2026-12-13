"""Zooms, B-roll, music and fades: what turns a clean talk into an edited video.

  mix.py plan VIDEO EDIT.json          times everything to the spoken words, checks the files, prints the timeline
  mix.py apply VIDEO [--out FILE]      makes the video

EDIT.json (every part is optional):
  {"zooms":  [{"say": "the one thing", "hold": 4, "scale": 1.12, "style": "push"}],
   "zoom_joins": 1.1,
   "broll":  [{"say": "the dashboard", "file": "dashboard.mp4", "hold": 4, "fit": "full"}],
   "music":  {"file": "bed.mp3", "under": 18, "duck": true, "fade_in": 1.5, "fade_out": 3},
   "fades":  {"in": 0.4, "out": 0.6}}

zooms: a move toward the face. style "push" eases in slowly and back out; "cut" jumps in and out.
zoom_joins: every second stretch between two joins of the cut is shown slightly closer, which turns a jump cut into
  what looks like a second camera. Needs the joins file that 'cut.py apply' wrote.
broll: a clip or a still shown while the voice carries on. fit "full" covers the picture, "window" shows it as a
  framed window in the free room beside the speaker, never over the face.
music: your own track, looped to length, set a number of loudness units under the voice and ducked while they talk.
The kit ships no music and no footage: bring files you have the right to use.

Run it after the cut and the picture steps and before the graphics, so graphics are not zoomed or covered.
"""
import argparse, json, os, re, subprocess, sys

import graphics, kit, seeing

IMAGES = (".png", ".jpg", ".jpeg", ".webp")
RAMP = 0.9                       # seconds a push takes to arrive and to leave


def paths(video):
    return dict(timed=os.path.join(kit.cache("mix", kit.key_of(video)), "timed.json"), words=os.path.splitext(video)[0] + ".words.json")


def joins_of(video, given=None):
    """The joins file of this video, or of the file it was made from ('X - cut - graded.mp4' -> 'X - cut.joins.json')."""
    if given:
        return json.load(open(given))
    stem = os.path.splitext(video)[0]
    while True:
        if os.path.exists(stem + ".joins.json"):
            return json.load(open(stem + ".joins.json"))
        if " - " not in os.path.basename(stem):
            return None
        stem = stem.rsplit(" - ", 1)[0]


def plan(video, edit_path, joins_path=None):
    P = paths(video)
    info = kit.probe(video)
    edit = json.load(open(edit_path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(edit_path))
    words = json.load(open(P["words"], encoding="utf-8")) if os.path.exists(P["words"]) else []
    problems, notes = [], []

    def when(c, label):
        if "at" in c:
            return float(c["at"])
        if not words:
            problems.append(f"{label}: uses 'say' but there is no words file for this video. Run 'graphics.py words' on it.")
            return None
        hit = graphics.find_said(words, c.get("say", ""))
        if hit is None:
            problems.append(f"{label}: \"{c.get('say')}\" was not said in this video. Use the spoken words, or 'at' in seconds.")
            return None
        return hit[0]

    def file_of(c, label):
        p = c.get("file", "")
        p = p if os.path.isabs(p) else os.path.join(base, p)
        if not os.path.exists(p):
            problems.append(f"{label}: file not found: {c.get('file')}")
            return None
        return p

    zooms = []
    for i, z in enumerate(edit.get("zooms", [])):
        t = when(z, f"zoom {i + 1}")
        if t is None:
            continue
        s = float(z.get("scale", 1.12))
        if s > 1.3:
            notes.append(f"zoom {i + 1}: scale {s} softens the picture; 1.08 to 1.2 is the useful range.")
        zooms.append(dict(a=round(max(0, t - 0.1), 3), b=round(min(info["dur"], t + float(z.get("hold", 4))), 3), s=s, style=z.get("style", "push")))
    if edit.get("zoom_joins"):
        J = joins_of(video, joins_path)
        if not J or not J["joins"]:
            notes.append("zoom_joins: no joins file found for this video (it comes from 'cut.py apply'); skipped.")
        else:
            edges = [0.0] + J["joins"] + [info["dur"]]
            for k in range(1, len(edges) - 1, 2):                     # every second stretch
                zooms.append(dict(a=edges[k], b=edges[k + 1], s=float(edit["zoom_joins"]), style="cut"))
    zooms.sort(key=lambda z: z["a"])                                  # a push inside a closer stretch adds to it (capped in the filter)

    broll = []
    for i, c in enumerate(edit.get("broll", [])):
        label = f"b-roll {i + 1}"
        t, f = when(c, label), file_of(c, label)
        if t is None or f is None:
            continue
        still = f.lower().endswith(IMAGES)
        hold = float(c.get("hold", 4))
        if not still:
            d = kit.probe(f)["dur"]
            if d < hold:
                notes.append(f"{label}: the clip is {d:.1f} s, shorter than its {hold} s; shown for {d:.1f} s.")
                hold = d
        q = dict(a=round(t, 3), b=round(min(info["dur"], t + hold), 3), file=f, still=still, fit=c.get("fit", "full"), start=float(c.get("from", 0)))
        if q["fit"] == "window":                                      # a window sits beside the speaker, never over the face
            left, right, _ = graphics.zones_at(video, t + hold / 2, info)
            zone = max((left, right), key=lambda z: z["w"])
            if zone["w"] < 0.20 * info["w"]:
                notes.append(f"{label}: no room beside the speaker for a window here; shown full picture instead.")
                q["fit"] = "full"
            else:
                bw = int(zone["w"] / 2) * 2
                bh = int(bw * info["h"] / info["w"] / 2) * 2
                q["box"] = dict(w=bw, h=bh, x=zone["x"] + (zone["w"] - bw if zone is left else 0), y=zone["y"] + max(0, (zone["h"] - bh) // 2))
        broll.append(q)
    broll.sort(key=lambda c: c["a"])
    for a, b in zip(broll, broll[1:]):
        if b["a"] < a["b"] + 0.3:
            problems.append(f"two b-roll pieces overlap or touch around {b['a']:.1f} s. Leave the speaker visible in between, or merge them.")
    covered = sum(c["b"] - c["a"] for c in broll if c["fit"] == "full")
    if covered > 0.5 * info["dur"]:
        notes.append(f"b-roll covers {100 * covered / info['dur']:.0f} % of the video: at that point it is no longer a talk to camera.")

    music = None
    if edit.get("music"):
        f = file_of(edit["music"], "music")
        if f:
            m = edit["music"]
            music = dict(file=f, under=float(m.get("under", 18)), duck=bool(m.get("duck", True)), fade_in=float(m.get("fade_in", 1.5)), fade_out=float(m.get("fade_out", 3.0)))
            if music["under"] < 12:
                notes.append("music: less than 12 units under the voice competes with speech. 16 to 20 is a bed; say so if they want it louder.")
    fades = edit.get("fades") or {}
    face = seeing.face_of_take(video) if zooms else None
    if zooms and face is None:
        notes.append("zooms: no face found; they zoom toward the middle of the picture.")
    timed = dict(zooms=zooms, broll=broll, music=music, fades=dict(i=float(fades.get("in", 0)), o=float(fades.get("out", 0))),
                 face=dict(cx=face["cx"], cy=face["cy"]) if face else dict(cx=0.5, cy=0.42))
    json.dump(timed, open(P["timed"], "w"), indent=1)
    return timed, problems, notes, info


def zoom_filter(zooms, face, info):
    """One zoompan over the whole video. The picture is enlarged first so the move is smooth (whole-pixel steps would shake)."""
    terms = []
    for z in zooms:
        if z["style"] == "cut":
            terms.append(f"{z['s'] - 1:.4f}*between(it,{z['a']},{z['b']})")
        else:
            r = min(RAMP, (z["b"] - z["a"]) / 2)
            terms.append(f"{z['s'] - 1:.4f}*clip((it-{z['a']})/{r:.3f},0,1)*clip(({z['b']}-it)/{r:.3f},0,1)")
    zexpr = "min(1.35,1+" + "+".join(terms) + ")"
    w, h = info["w"], info["h"]
    return (f"scale={w * 2}:{h * 2}:flags=bicubic,zoompan=z='{zexpr}':x='{face['cx']:.4f}*iw*(1-1/zoom)':y='{face['cy']:.4f}*ih*(1-1/zoom)'"
            f":d=1:s={w}x{h}:fps={info['fps_s']}")


def loudness(path):
    err = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-vn", "-af", "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(json.loads(err[err.rindex("{"):err.rindex("}") + 1])["input_i"])


def apply(video, out):
    P = paths(video)
    if not os.path.exists(P["timed"]):
        sys.exit("run 'mix.py plan VIDEO EDIT.json' first")
    T = json.load(open(P["timed"]))
    info = kit.probe(video)
    w, h, dur = info["w"], info["h"], info["dur"]
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", video]
    chain, last, n = [], "0:v", 1
    if T["zooms"]:
        chain.append(f"[0:v]{zoom_filter(T['zooms'], T['face'], info)}[z]")
        last = "z"
    for i, c in enumerate(T["broll"]):
        d = c["b"] - c["a"]
        cmd += (["-loop", "1", "-t", f"{d:.3f}", "-i", c["file"]] if c["still"] else ["-ss", f"{c['start']:.3f}", "-t", f"{d:.3f}", "-i", c["file"]])
        fd = min(0.2, d / 4)
        fade = f"format=yuva420p,fade=t=in:st=0:d={fd}:alpha=1,fade=t=out:st={d - fd:.3f}:d={fd}:alpha=1,setpts=PTS-STARTPTS+{c['a']}/TB"
        if c["fit"] == "window":
            bw, bh = c["box"]["w"] - 12, c["box"]["h"] - 12
            chain.append(f"[{n}:v]fps={info['fps_s']},scale={bw}:{bh}:force_original_aspect_ratio=increase,crop={bw}:{bh},pad={bw + 12}:{bh + 12}:6:6:color=white,{fade}[b{i}]")
            pos = f"x={c['box']['x']}:y={c['box']['y']}"
        else:
            chain.append(f"[{n}:v]fps={info['fps_s']},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},{fade}[b{i}]")
            pos = "x=0:y=0"
        chain.append(f"[{last}][b{i}]overlay={pos}:eof_action=pass:enable='between(t,{c['a']},{c['b']})'[o{i}]")
        last, n = f"o{i}", n + 1
    fi, fo = T["fades"]["i"], T["fades"]["o"]
    if fi or fo:
        f = ",".join(x for x in (f"fade=t=in:st=0:d={fi}" if fi else "", f"fade=t=out:st={dur - fo:.3f}:d={fo}" if fo else "") if x)
        chain.append(f"[{last}]{f}[f]")
        last = "f"
    amap = ["-map", "0:a:0?", "-c:a", "copy"]
    m = T["music"]
    report = ""
    if m:
        cmd += ["-stream_loop", "-1", "-i", m["file"]]
        gain = (loudness(video) - m["under"]) - loudness(m["file"])
        bed = f"[{n}:a]atrim=0:{dur:.3f},aresample=48000,aformat=channel_layouts=stereo,volume={gain:.2f}dB,afade=t=in:d={m['fade_in']},afade=t=out:st={max(0, dur - m['fade_out']):.3f}:d={m['fade_out']}[bed]"
        chain.append(bed)
        chain.append("[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit[voice][key]")
        if m["duck"]:
            chain.append("[bed][key]sidechaincompress=threshold=0.03:ratio=5:attack=40:release=450[ducked]")
            chain.append("[voice][ducked]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.8413:level=false[a]")
        else:
            chain.append("[key]anullsink")
            chain.append("[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.8413:level=false[a]")
        amap = ["-map", "[a]", "-c:a", "aac", "-b:a", "256k"]
        report = f"music {gain:+.1f} dB to sit {m['under']:.0f} units under the voice" + (", ducked under speech" if m["duck"] else "")
    part = os.path.splitext(out)[0] + ".part.mp4"
    vmap = ["-map", f"[{last}]", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p"] if chain and last != "0:v" else ["-map", "0:v:0", "-c:v", "copy"]
    if chain:
        cmd += ["-filter_complex", ";".join(chain)]
    cmd += [*vmap, *amap, "-t", f"{dur:.3f}", "-movflags", "+faststart", part]
    kit.sh(cmd)
    old = kit.keep_previous(out)
    os.replace(part, out)
    spans = [(z["a"], z["b"]) for z in T["zooms"]] + [(c["a"], c["b"]) for c in T["broll"]]
    return old, spans, report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["plan", "apply"])
    ap.add_argument("video")
    ap.add_argument("edit", nargs="?")
    ap.add_argument("--joins"); ap.add_argument("--out")
    a = ap.parse_args()
    kit.need("ffmpeg", "ffprobe")
    if a.cmd == "plan":
        if not a.edit:
            sys.exit("give the EDIT.json")
        T, problems, notes, info = plan(a.video, a.edit, a.joins)
        for z in T["zooms"]:
            print(f"{z['a']:7.2f} - {z['b']:6.2f}  zoom {z['s']}x ({z['style']})")
        for c in T["broll"]:
            print(f"{c['a']:7.2f} - {c['b']:6.2f}  b-roll {os.path.basename(c['file'])} ({c['fit']})")
        if T["music"]:
            print(f"   whole video    music {os.path.basename(T['music']['file'])}, {T['music']['under']:.0f} units under the voice")
        for n in notes:
            print("note:", n)
        for p in problems:
            print("PROBLEM:", p)
        sys.exit(1 if problems else 0)
    out = a.out or os.path.splitext(a.video)[0] + " - mixed.mp4"
    old, spans, report = apply(a.video, out)
    print("wrote", out + (f" (the older file moved to {old})" if old else ""))
    if report:
        print(report)
    if spans:
        print("check these parts closely:", ",".join(f"{max(0, a_ - 0.4):.1f}-{b + 0.4:.1f}:0.5" for a_, b in sorted(spans)))


if __name__ == "__main__":
    main()
