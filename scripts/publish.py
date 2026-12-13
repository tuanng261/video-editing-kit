"""The publish kit: everything to paste into YouTube, checked against the platform's limits and your own word rules.

  publish.py captions VIDEO [--out FILE.srt]            captions from what was said (run 'graphics.py words' first)
  publish.py kit VIDEO META.json [--out FOLDER]         title, description, tags, captions, thumbnail, checklist
  publish.py thumbnail VIDEO --text "..." [--at S] [--out FILE.jpg]

META.json is written for each video (see references/publish.md for how to write a good one):
  {"title": "...", "lede": "...", "body": "...", "chapters": [{"t": "0:00", "title": "..."}], "learn": ["..."],
   "questions": [{"q": "...", "a": "..."}], "links": [{"label": "...", "url": "..."}], "hashtags": ["#..."],
   "tags": ["..."], "thumbnail": {"at": 12.0, "text": "..."}}
The tool does not write the text. It assembles it, adds your standing blocks from the settings file, and refuses
what YouTube would reject or silently drop.
"""
import argparse, json, os, re, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import kit, seeing

LIMITS = dict(title=100, title_good=70, description=5000, tags=500, hashtags=15)


def secs(t):
    p = [float(x) for x in str(t).split(":")]
    return sum(v * 60 ** i for i, v in enumerate(reversed(p)))


def clock(t):
    t = int(round(t))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


# ---------------------------------------------------------------- captions
def captions(words, max_chars=42, max_lines=2, max_dur=6.0):
    cues, cur = [], []
    def flush():
        if not cur:
            return
        lines, line = [], ""
        for w in cur:
            if line and len(line) + 1 + len(w["w"]) > max_chars:
                lines.append(line); line = w["w"]
            else:
                line = (line + " " + w["w"]).strip()
        lines.append(line)
        cues.append(dict(s=cur[0]["s"], e=max(cur[-1]["e"], cur[0]["s"] + 1.0), text="\n".join(lines)))
        cur.clear()
    for i, w in enumerate(words):
        text_len = sum(len(x["w"]) + 1 for x in cur) + len(w["w"])
        gap = w["s"] - cur[-1]["e"] if cur else 0
        if cur and (text_len > max_chars * max_lines or gap > 0.7 or w["e"] - cur[0]["s"] > max_dur):
            flush()
        cur.append(w)
        if re.search(r"[.!?]$", w["w"]) and sum(len(x["w"]) + 1 for x in cur) > max_chars * 0.6:
            flush()
    flush()
    for a, b in zip(cues, cues[1:]):
        a["e"] = min(a["e"], b["s"] - 0.04)
    def ts(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"
    return "\n".join(f"{i + 1}\n{ts(c['s'])} --> {ts(c['e'])}\n{c['text']}\n" for i, c in enumerate(cues)), len(cues)


def words_of(video):
    p = os.path.splitext(video)[0] + ".words.json"
    if not os.path.exists(p):
        sys.exit("no words file for this video: run 'graphics.py words VIDEO' first")
    return json.load(open(p, encoding="utf-8"))


# ---------------------------------------------------------------- thumbnail
def thumb_font(s, px):
    f = s["style"].get("font_file")
    if f and os.path.exists(os.path.expanduser(f)):
        return ImageFont.truetype(os.path.expanduser(f), px)
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, px)
    return ImageFont.load_default()


def thumbnail(video, text, at, out, s):
    W, H = 1280, 720
    info = kit.probe(video)
    t = at if at is not None else info["dur"] * 0.3
    im = Image.fromarray(kit.grab(video, t))
    k = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * k + 0.5), int(im.height * k + 0.5)), Image.LANCZOS)
    im = im.crop(((im.width - W) // 2, (im.height - H) // 2, (im.width - W) // 2 + W, (im.height - H) // 2 + H))
    face = seeing.face_of_take(video)
    left = not (face and face["cx"] < 0.45)                       # the text goes on the side the face is not on
    ink, accent = kit.hexrgb(s["style"]["ink"]), kit.hexrgb(s["style"]["accent"])
    ramp = np.clip((np.linspace(1.25, -0.25, W) if left else np.linspace(-0.25, 1.25, W)), 0, 1) ** 1.5
    scrim = Image.fromarray(np.tile((ramp * 215).astype(np.uint8), (H, 1)))
    im = Image.composite(Image.new("RGB", (W, H), ink), im, scrim)
    d = ImageDraw.Draw(im)
    box_w = int(W * 0.44)
    for px in range(104, 44, -4):
        f = thumb_font(s, px)
        lines, line = [], ""
        for w in text.split():
            if line and d.textlength(line + " " + w, font=f) > box_w:
                lines.append(line); line = w
            else:
                line = (line + " " + w).strip()
        lines.append(line)
        if len(lines) <= 3 and all(d.textlength(l, font=f) <= box_w for l in lines):
            break
    lh = int(px * 1.12)
    x = 72 if left else W - 72 - box_w
    y = (H - lh * len(lines)) // 2
    d.rounded_rectangle((x - 28, y + 6, x - 16, y + lh * len(lines) - 6), radius=6, fill=accent)
    for i, l in enumerate(lines):
        d.text((x, y + i * lh), l, font=f, fill=kit.hexrgb(s["style"]["paper"]))
    q = 92
    while True:
        im.save(out, quality=q)
        if os.path.getsize(out) < 2_000_000 or q < 60:
            break
        q -= 6
    return out, dict(px=px, lines=len(lines))


# ---------------------------------------------------------------- the kit
def check_words(s, name, text, problems):
    low = text.lower()
    for w in s["words"].get("never", []):
        if re.search(r"(?<!\w)" + re.escape(w.lower()) + r"(?!\w)", low):
            problems.append(f"{name}: contains \"{w}\", which your settings say never to use")
    plain = re.sub(r"https?://\S+", "", text)                    # a web address is spelled the way it is
    for wrong, right in s["words"].get("always", {}).items():
        if re.search(r"(?<!\w)" + re.escape(wrong) + r"(?!\w)", plain):
            problems.append(f"{name}: write \"{right}\", not \"{wrong}\"")


def with_utm(url, s, content):
    utm, site = s["channel"].get("utm", ""), s["channel"].get("site", "")
    if not utm or not site or site.split("//")[-1].split("/")[0] not in url:
        return url
    return url + ("&" if "?" in url else "?") + utm.lstrip("?&") + (f"&utm_content={content}" if content else "")


def build_kit(video, meta, out, s):
    info = kit.probe(video)
    problems, notes = [], []
    title = meta["title"].strip()
    if len(title) > LIMITS["title"]:
        problems.append(f"title is {len(title)} characters; YouTube allows {LIMITS['title']}")
    elif len(title) > LIMITS["title_good"]:
        notes.append(f"title is {len(title)} characters; past about {LIMITS['title_good']} it is cut off in search results")
    ch = meta.get("chapters", [])
    if ch:
        ts = [secs(c["t"]) for c in ch]
        if ts[0] != 0:
            problems.append("chapters: the first one must start at 0:00, or YouTube shows no chapters at all")
        if len(ch) < 3:
            problems.append("chapters: YouTube needs at least three")
        if any(b - a < 10 for a, b in zip(ts, ts[1:])):
            problems.append("chapters: each must be at least 10 seconds long and in rising order")
        if ts[-1] >= info["dur"]:
            problems.append(f"chapters: the last one starts after the video ends ({clock(info['dur'])})")
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40]
    L = [meta["lede"].strip()]
    if meta.get("body"):
        L += ["", meta["body"].strip()]
    if ch:
        L += ["", "CHAPTERS"] + [f"{clock(secs(c['t']))} {c['title']}" for c in ch]
    if meta.get("learn"):
        L += ["", "WHAT YOU'LL LEARN"] + ["- " + x for x in meta["learn"]]
    if meta.get("questions"):
        L += ["", "QUESTIONS THIS VIDEO ANSWERS"]
        for qa in meta["questions"]:
            L += [qa["q"], qa["a"], ""]
        L.pop()
    links = meta.get("links", []) + s["channel"].get("links", [])
    if links:
        L += ["", "LINKS"] + [f"{l['label']}: {with_utm(l['url'], s, slug)}" for l in links]
    if s["channel"].get("about"):
        L += ["", "ABOUT " + (s["channel"]["name"] or "US").upper(), s["channel"]["about"]]
    tags_h = meta.get("hashtags") or s["channel"].get("hashtags", [])
    if tags_h:
        L += ["", " ".join(tags_h)]
    desc = "\n".join(L)
    if len(desc) > LIMITS["description"]:
        problems.append(f"description is {len(desc)} characters; YouTube allows {LIMITS['description']}")
    if "<" in desc or ">" in desc:
        problems.append("description contains < or >, which YouTube rejects")
    if len(tags_h) > LIMITS["hashtags"]:
        problems.append("more than 15 hashtags: YouTube then ignores all of them")
    elif len(tags_h) > 3:
        notes.append("only the first three hashtags show above the title")
    tags = meta.get("tags", [])
    if sum(len(t) + 1 for t in tags) > LIMITS["tags"]:
        problems.append("tags are longer than 500 characters in total")
    for name, text in (("title", title), ("description", desc), ("tags", ", ".join(tags))):
        check_words(s, name, text, problems)
    first = desc.split("\n")[0]
    if len(first) > 160:
        notes.append("the first line of the description is over 160 characters; only its start shows in search")

    os.makedirs(out, exist_ok=True)
    files = {"1 title.txt": title, "2 description.txt": desc, "3 tags.txt": ", ".join(tags)}
    for name, text in files.items():
        open(os.path.join(out, name), "w", encoding="utf-8").write(text + "\n")
    srt, n = captions(words_of(video))
    open(os.path.join(out, "captions.srt"), "w", encoding="utf-8").write(srt)
    th = meta.get("thumbnail") or {}
    if th.get("text"):
        check_words(s, "thumbnail", th["text"], problems)
        _, fit = thumbnail(video, th["text"], th.get("at"), os.path.join(out, "thumbnail.jpg"), s)
        if fit["px"] <= 48:
            notes.append("thumbnail text is long: it had to shrink. Four or five words read best at phone size.")
    check = ["# Upload checklist", "", f"Video: {os.path.basename(video)} ({clock(info['dur'])})", "",
             "- [ ] Upload the video file (by hand: this kit does not upload)", "- [ ] Paste the title", "- [ ] Paste the description",
             "- [ ] Upload thumbnail.jpg" if th.get("text") else "- [ ] Thumbnail (none made: give a thumbnail text)",
             "- [ ] Upload captions.srt (Subtitles, Upload file, With timing)", "- [ ] Paste the tags", "- [ ] Audience: not made for kids, unless it is",
             "- [ ] Add to the playlist", "- [ ] Read captions.srt once: names and product words are where speech recognition goes wrong",
             "- [ ] Have someone else read the description before it goes public", ""]
    if problems:
        check += ["## Problems to fix first", *["- " + p for p in problems], ""]
    if notes:
        check += ["## Worth a look", *["- " + n for n in notes], ""]
    open(os.path.join(out, "checklist.md"), "w", encoding="utf-8").write("\n".join(check))
    return problems, notes, n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["captions", "kit", "thumbnail"])
    ap.add_argument("video")
    ap.add_argument("meta", nargs="?")
    ap.add_argument("--out"); ap.add_argument("--text"); ap.add_argument("--at", type=float); ap.add_argument("--settings")
    a = ap.parse_args()
    s = kit.load_settings(a.settings)
    stem = os.path.splitext(a.video)[0]
    if a.cmd == "captions":
        srt, n = captions(words_of(a.video))
        out = a.out or stem + ".srt"
        open(out, "w", encoding="utf-8").write(srt)
        print(f"{n} captions ->", out)
    elif a.cmd == "thumbnail":
        if not a.text:
            sys.exit("give --text")
        out, fit = thumbnail(a.video, a.text, a.at, a.out or stem + " - thumbnail.jpg", s)
        print(out, fit)
    else:
        meta = json.load(open(a.meta, encoding="utf-8"))
        out = a.out or stem + " - publish kit"
        problems, notes, n = build_kit(a.video, meta, out, s)
        print(f"kit in {out} ({n} captions)")
        for n_ in notes:
            print("note:", n_)
        for p in problems:
            print("PROBLEM:", p)
        sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
