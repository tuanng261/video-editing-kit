"""On-camera graphics: the words, lists and name card that appear beside the person while they talk.

  graphics.py words TAKE                       what was said and when (Whisper) -> words.json next to the take
  graphics.py plan TAKE CUES.json              times every cue to the spoken words, picks a side, checks spacing
  graphics.py draw TAKE                        draws the planned cues and makes a check sheet
  graphics.py apply TAKE [--out FILE]          lays the drawn cues over the take

The rules the plan enforces (they are the point of this tool, see references/graphics.md):
  beside the person, never over the face; sides alternate; one block on screen at a time; text large enough for a
  phone; timing follows what was actually said; no word may be cut off by the edge of the picture.
"""
import argparse, json, os, re, shutil, subprocess, sys, wave

import numpy as np
from PIL import Image

import kit, seeing

GAP, MARGIN, MIN_ZONE = 0.035, 0.05, 0.20          # fractions of the width
ROWS = (0.13, 0.57)                                # the band of the picture the blocks live in (fractions of the height)
LEAD, BREATH, MIN_SHOW = 0.12, 0.35, 1.2           # seconds


def paths(take):
    d = kit.cache("graphics", kit.key_of(take))
    return dict(dir=d, words=os.path.splitext(take)[0] + ".words.json", timed=os.path.join(d, "timed.json"),
                frames=os.path.join(d, "frames"), sheet=os.path.join(d, "cues_check.jpg"))


# ---------------------------------------------------------------- what was said, and when
def find_model(s):
    for p in (s.get("whisper_model"), os.environ.get("WHISPER_MODEL")):
        if p and os.path.exists(os.path.expanduser(p)):
            return os.path.expanduser(p)
    for d in ("~/.cache/whisper.cpp", "~/.cache/whisper", "/opt/homebrew/share/whisper-cpp", "/usr/local/share/whisper-cpp", "~/models"):
        d = os.path.expanduser(d)
        if os.path.isdir(d):
            for root, _, files in os.walk(d):
                for f in sorted(files):
                    if f.startswith("ggml-") and f.endswith(".bin"):
                        return os.path.join(root, f)
    return None


def transcribe(take, s):
    P = paths(take)
    wav = os.path.join(P["dir"], "speech.wav")
    kit.sh(["ffmpeg", "-y", "-v", "error", "-i", take, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])
    words = []
    if shutil.which("whisper-cli"):
        model = find_model(s)
        if not model:
            sys.exit("no Whisper model found. Download one (for example ggml-small.en.bin) and set \"whisper_model\" in the settings file.")
        base = os.path.join(P["dir"], "w")
        kit.sh(["whisper-cli", "-m", model, "-f", wav, "-ml", "1", "-sow", "-oj", "-of", base], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for seg in json.load(open(base + ".json", encoding="utf-8"))["transcription"]:
            tx = seg["text"].strip()
            if not tx or tx.startswith("["):
                continue
            if words and not re.search(r"\w", tx):
                words[-1]["w"] += tx                              # punctuation belongs to the word before it
                continue
            if words and not seg["text"].startswith(" "):
                words[-1]["w"] += tx; words[-1]["e"] = seg["offsets"]["to"] / 1000   # a word split in two pieces
                continue
            words.append(dict(w=tx, s=seg["offsets"]["from"] / 1000, e=seg["offsets"]["to"] / 1000))
    elif shutil.which("whisper"):
        kit.sh(["whisper", wav, "--word_timestamps", "True", "--output_format", "json", "--output_dir", P["dir"]], stdout=subprocess.DEVNULL)
        for seg in json.load(open(os.path.join(P["dir"], "speech.json"), encoding="utf-8"))["segments"]:
            for w in seg.get("words", []):
                words.append(dict(w=w["word"].strip(), s=w["start"], e=w["end"]))
    else:
        sys.exit("Whisper is not installed. On a Mac: brew install whisper-cpp. See the README.")
    json.dump(words, open(P["words"], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return words


def norm(t):
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def find_said(words, phrase, after=0.0):
    """When a phrase was said: (start, end) of its first occurrence after a time, else anywhere, else None."""
    joined, starts = "", []
    for i, w in enumerate(words):
        n = norm(w["w"])
        starts += [i] * len(n)
        joined += n
    target = norm(phrase)
    if not target:
        return None
    first = None
    pos = joined.find(target)
    while pos != -1:
        a, b = words[starts[pos]], words[starts[pos + len(target) - 1]]
        if first is None:
            first = (a["s"], b["e"])
        if a["s"] >= after - 0.01:
            return a["s"], b["e"]
        pos = joined.find(target, pos + 1)
    return first


# ---------------------------------------------------------------- the plan
def zones_at(take, t, info):
    """Free room left and right of the person at one moment, in pixels."""
    img = kit.grab(take, t, width=960)
    matte = seeing.matte_of(img)
    ext = seeing.person_extent(matte, ROWS) if matte is not None else None    # beside the head and shoulders, where the room is
    note = None
    if ext is None:
        ext, note = (0.34, 0.66), "the person could not be found; assumed in the middle of the picture"
    W, H = info["w"], info["h"]
    y, h = int(ROWS[0] * H), int((ROWS[1] - ROWS[0]) * H)
    left = dict(x=int(MARGIN * W), y=y, w=int((ext[0] - GAP - MARGIN) * W), h=h)
    right = dict(x=int((ext[1] + GAP) * W), y=y, w=int((1 - MARGIN - ext[1] - GAP) * W), h=h)
    return left, right, note


def plan(take, cues_path, s):
    P = paths(take)
    info = kit.probe(take)
    if not os.path.exists(P["words"]):
        sys.exit("run 'graphics.py words' first")
    words = json.load(open(P["words"], encoding="utf-8"))
    cues = json.load(open(cues_path, encoding="utf-8"))["cues"]
    W, H = info["w"], info["h"]
    out, problems, notes, cursor = [], [], [], 0.0
    side = s["graphics"].get("first_side", "left")
    face = seeing.face_of_take(take)

    def anchor(c, label):
        if "at" in c:
            return float(c["at"])
        hit = find_said(words, c.get("say", c.get("text", "")), cursor)
        if hit is None:
            problems.append(f"{label}: \"{c.get('say', c.get('text'))}\" was not said in this take. Use the words that were spoken, or give 'at' in seconds.")
            return None
        return hit[0]

    for i, c in enumerate(cues):
        label = f"cue {i + 1} ({c['type']})"
        t = anchor(c, label)
        if t is None:
            continue
        q = dict(type=c["type"], start=max(0.0, t - LEAD))
        if c["type"] == "lower_third":
            q.update(name=c.get("name") or s["channel"]["presenter"], role=c.get("role", s["channel"]["role"]), side="left")
            if not q["name"]:
                problems.append(f"{label}: no name. Set channel.presenter in the settings file or give 'name'.")
                continue
            q["zone"] = dict(x=int(MARGIN * W), y=int(0.70 * H), w=int(0.42 * W), h=int(0.22 * H))
            if face and face["y"] + face["h"] > 0.66:
                notes.append(f"{label}: the face sits low in the picture; check that the name card is clear of the chin.")
            reading = q["name"] + " " + q["role"]
        else:
            if c["type"] == "list":
                items = []
                for it in c["items"]:
                    ti = anchor(it, label + " item") if ("say" in it or "at" in it) else None
                    items.append(dict(text=it["text"], t=ti if ti is not None else (items[-1]["t"] + 1.2 if items else t)))
                items[0]["t"] = max(items[0]["t"], q["start"])
                q.update(title=c.get("title", ""), items=items)
                reading = q["title"] + " " + " ".join(x["text"] for x in items)
                last = items[-1]["t"]
            else:
                q.update(text=c["text"], note=c.get("note", ""))
                reading = c["text"] + " " + q["note"]
                last = t
            left, right, zn = zones_at(take, t + 0.5, info)
            if zn:
                notes.append(f"{label}: {zn}")
            want = c.get("side") or side
            zone = left if want == "left" else right
            if zone["w"] < MIN_ZONE * W:
                other = right if want == "left" else left
                if other["w"] >= MIN_ZONE * W:
                    notes.append(f"{label}: not enough room on the {want}; placed on the other side.")
                    want, zone = ("right" if want == "left" else "left"), other
                else:
                    problems.append(f"{label}: the person fills the picture here, there is no room beside them. Move the cue to a wider moment or drop it.")
                    continue
            q.update(side=want, zone=zone)
            side = "right" if want == "left" else "left"          # the next block goes to the other side
        n = len(reading.split())
        hold = float(c.get("hold", 1.6 + 0.33 * n))
        q["end"] = (last if c["type"] == "list" else q["start"]) + hold
        q["label"] = label
        out.append(q)
        cursor = t + 0.2

    out.sort(key=lambda q: q["start"])
    for a, b in zip(out, out[1:]):                               # one block at a time
        if a["end"] > b["start"] - BREATH:
            a["end"] = b["start"] - BREATH
            if a["end"] - a["start"] < MIN_SHOW:
                problems.append(f"{a['label']} and {b['label']} are {b['start'] - a['start']:.1f} s apart: too close for both to be read. Drop one or merge them.")
    for q in out:
        q["end"] = min(q["end"], info["dur"] - 0.1)
        q["start"], q["end"] = round(q["start"], 3), round(q["end"], 3)
    st = dict(s["style"])
    if st.get("font_file"):
        st["font_file"] = os.path.abspath(os.path.expanduser(st["font_file"]))
    timed = dict(W=W, H=H, fps=round(info["fps"], 3), style=st, minPx=int(round(s["graphics"]["min_text_px"] * H)), margin=int(0.03 * W), cues=out)
    json.dump(timed, open(P["timed"], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return timed, problems, notes


# ---------------------------------------------------------------- draw, check, apply
def draw(take):
    P = paths(take)
    kit.need("node")
    shutil.rmtree(P["frames"], ignore_errors=True)
    os.makedirs(P["frames"])
    kit.sh(["node", os.path.join(kit.HERE, "popups.mjs"), P["timed"], P["frames"]], stdout=subprocess.DEVNULL)
    timed = json.load(open(P["timed"]))
    fit = json.load(open(os.path.join(P["frames"], "fit.json")))
    tiles, bad = [], []
    for f, q in zip(fit, timed["cues"]):
        mid = min(f["frames"] - 1, int(0.6 * f["frames"]))
        base = Image.fromarray(kit.grab(take, q["start"] + mid / timed["fps"])).convert("RGBA")
        over = Image.open(os.path.join(f["dir"], f"{mid:05d}.png")).convert("RGBA")
        tiles.append((f"{q['label']}  {q['start']:.1f}-{q['end']:.1f} s  {f['px']} px" + ("" if f["ok"] else "  DOES NOT FIT"), Image.alpha_composite(base, over).convert("RGB")))
        if not f["ok"]:
            bad.append(f"{q['label']}: {f['reason']}. Shorten the text or split it into two cues.")
    kit.sheet(tiles, P["sheet"], cols=2, tile_w=960, title="Every cue over its own moment. Check: nothing on the face, no cut words, readable.")
    return P["sheet"], bad


def taps(times, dur, path, sr=48000):
    """A soft tick as each block lands: two short sine bursts, made here, no sound file needed."""
    x = np.zeros(int(dur * sr) + sr, np.float32)
    n = int(0.09 * sr)
    t = np.arange(n) / sr
    tick = (np.sin(2 * np.pi * 880 * t) * 0.6 + np.sin(2 * np.pi * 1320 * t) * 0.4) * np.exp(-t * 55) * 0.10
    for tt in times:
        i = int(tt * sr)
        x[i:i + n] += tick[: len(x[i:i + n])]
    with wave.open(path, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


def apply(take, out, s):
    P = paths(take)
    timed = json.load(open(P["timed"]))
    fit = json.load(open(os.path.join(P["frames"], "fit.json")))
    if any(not f["ok"] for f in fit):
        sys.exit("a cue does not fit (see 'graphics.py draw'). Fix the cues first: a cut word in a finished video is worse than no graphic.")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", take]
    chain, last = [], "0:v"
    for i, (f, q) in enumerate(zip(fit, timed["cues"])):
        cmd += ["-itsoffset", f"{q['start']:.3f}", "-framerate", str(timed["fps"]), "-i", os.path.join(f["dir"], "%05d.png")]
        chain.append(f"[{last}][{i + 1}:v]overlay=eof_action=pass:enable='between(t,{q['start']:.3f},{q['end']:.3f})'[v{i}]")
        last = f"v{i}"
    amap = ["-map", "0:a:0?", "-c:a", "copy"]
    if s["graphics"].get("sound"):
        tap = os.path.join(P["dir"], "taps.wav")
        times = [q["start"] + 0.05 for q in timed["cues"]] + [it["t"] for q in timed["cues"] if q["type"] == "list" for it in q["items"][1:]]
        taps(times, kit.probe(take)["dur"], tap)
        cmd += ["-i", tap]
        chain.append(f"[0:a][{len(fit) + 1}:a]amix=inputs=2:duration=first:normalize=0[a]")
        amap = ["-map", "[a]", "-c:a", "aac", "-b:a", "256k"]
    part = os.path.splitext(out)[0] + ".part.mp4"
    cmd += ["-filter_complex", ";".join(chain), "-map", f"[{last}]", *amap, "-c:v", "libx264", "-preset", "medium", "-crf", "16",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", part]
    kit.sh(cmd)
    old = kit.keep_previous(out)
    os.replace(part, out)
    return old, [(q["start"], q["end"]) for q in timed["cues"]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["words", "plan", "draw", "apply"])
    ap.add_argument("take")
    ap.add_argument("cues", nargs="?")
    ap.add_argument("--out"); ap.add_argument("--settings")
    a = ap.parse_args()
    s = kit.load_settings(a.settings)
    if a.cmd == "words":
        w = transcribe(a.take, s)
        print(f"{len(w)} words ->", paths(a.take)["words"])
        print(" ".join(x["w"] for x in w))
    elif a.cmd == "plan":
        timed, problems, notes = plan(a.take, a.cues, s)
        for q in timed["cues"]:
            print(f"{q['start']:7.2f} - {q['end']:6.2f}  {q.get('side', ''):5s}  {q['label']}")
        for n in notes:
            print("note:", n)
        for p in problems:
            print("PROBLEM:", p)
        sys.exit(1 if problems else 0)
    elif a.cmd == "draw":
        sheet, bad = draw(a.take)
        print("check sheet:", sheet)
        for b in bad:
            print("PROBLEM:", b)
        sys.exit(1 if bad else 0)
    else:
        out = a.out or os.path.splitext(a.take)[0] + " - with graphics.mp4"
        old, spans = apply(a.take, out, s)
        print("wrote", out + (f" (the older file moved to {old})" if old else ""))
        print("check these parts closely:", ",".join(f"{max(0, b - 0.3):.1f}-{e + 0.3:.1f}:0.5" for b, e in spans))


if __name__ == "__main__":
    main()
