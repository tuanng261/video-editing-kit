"""Shared core of the video editing kit: settings, video in and out, colour maths, review sheets.

Every tool in this folder imports this file. Nothing here is specific to one person, brand or room:
all of that lives in the user's settings file (see settings.example.json).
"""
import datetime, hashlib, json, os, shutil, subprocess, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_NAME = "video-settings.json"

DEFAULTS = {
    "channel": {"name": "", "presenter": "", "role": "", "site": "", "links": [], "hashtags": [], "about": "", "utm": ""},
    "words": {"never": [], "always": {}},
    "style": {"font": "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif", "font_file": "",
              "ink": "#111418", "paper": "#FFFFFF", "accent": "#2F6BFF", "radius": 18},
    "look": {},            # room look, written by look.py save
    "person": {},          # person look, written by person.py save
    "face": {},            # face size and place, written by person.py face-save
    "background": {"mode": "keep"},
    "voice": {"voice_id": "", "lufs": -16},
    "graphics": {"first_side": "left", "sound": False, "min_text_px": 0.04},
}


# ---------------------------------------------------------------- settings
def find_settings(path=None):
    for p in (path, os.environ.get("VEK_SETTINGS"), os.path.join(os.getcwd(), SETTINGS_NAME)):
        if p and os.path.exists(p):
            return os.path.abspath(p)
    return None


def load_settings(path=None):
    s = json.loads(json.dumps(DEFAULTS))
    p = find_settings(path)
    if p:
        user = json.load(open(p, encoding="utf-8"))
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(s.get(k), dict):
                s[k].update(v)
            else:
                s[k] = v
    s["_path"] = p
    return s


def save_settings(s, path=None):
    p = path or s.get("_path") or os.path.join(os.getcwd(), SETTINGS_NAME)
    out = {k: v for k, v in s.items() if not k.startswith("_")}
    tmp = p + ".part"
    json.dump(out, open(tmp, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    os.replace(tmp, p)
    return p


def cache(*parts):
    root = os.environ.get("VEK_CACHE") or os.path.expanduser(
        "~/Library/Caches/video-editing-kit" if sys.platform == "darwin" else "~/.cache/video-editing-kit")
    d = os.path.join(root, *parts)
    os.makedirs(d, exist_ok=True)
    return d


def key_of(path):
    """A short stable name for one input file (its path, size and date), for cache folders."""
    st = os.stat(path)
    h = hashlib.md5(f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:10]
    stem = "".join(c if c.isalnum() else "_" for c in os.path.splitext(os.path.basename(path))[0])[:40]
    return f"{stem}_{h}"


def keep_previous(path):
    """Never overwrite a finished file: an existing one moves to '_previous versions/' next to it."""
    if not os.path.exists(path):
        return None
    d = os.path.join(os.path.dirname(os.path.abspath(path)), "_previous versions")
    os.makedirs(d, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(path))
    stamp = datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H%M%S")
    old = os.path.join(d, f"{stem} [{stamp}]{ext}")
    shutil.move(path, old)
    return old


def sh(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def need(*tools):
    missing = [t for t in tools if not shutil.which(t)]
    if missing:
        sys.exit("missing: " + ", ".join(missing) + ". See the README's install section.")


# ---------------------------------------------------------------- video in and out
def probe(video):
    need("ffprobe")
    j = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate,color_transfer,pix_fmt:stream_side_data=rotation:format=duration",
         "-of", "json", video]))
    st = j["streams"][0]
    a, b = st["r_frame_rate"].split("/")
    rot = 0
    for sd in st.get("side_data_list", []):
        rot = int(sd.get("rotation", 0) or 0)
    w, h = st["width"], st["height"]
    if abs(rot) in (90, 270):
        w, h = h, w
    info = dict(w=w, h=h, fps=float(a) / float(b), fps_s=st["r_frame_rate"], dur=float(j["format"]["duration"]),
                transfer=st.get("color_transfer", ""), pix_fmt=st.get("pix_fmt", ""))
    info["hdr"] = info["transfer"] in ("arib-std-b67", "smpte2084")
    return info


def hdr_note(info):
    if info["hdr"]:
        print("NOTE: this take is HDR (" + info["transfer"] + "). Convert it to standard video first, or the colours come out "
              "washed. On a Mac: avconvert --preset Preset1920x1080 --source IN --output OUT.mov (see references/look.md).")


def grab(video, t, vf=None, width=None):
    """One frame at time t as an RGB array."""
    info = probe(video)
    chain = [f for f in (vf, f"scale={width}:-2" if width else None) if f]
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", video, "-frames:v", "1"]
    if chain:
        cmd += ["-vf", ",".join(chain)]
    cmd += ["-f", "image2pipe", "-vcodec", "png", "-"]
    raw = subprocess.check_output(cmd)
    import io
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"))


def sample_times(info, n=5, margin=0.08):
    d = info["dur"]
    return [d * (margin + (1 - 2 * margin) * (i + 0.5) / n) for i in range(n)]


def reader(video, vf=None, size=None):
    """Yield every frame as an RGB array. size = (w, h) after vf."""
    w, h = size
    cmd = ["ffmpeg", "-v", "error", "-i", video]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = w * h * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    p.stdout.close()
    p.wait()


def writer(out, w, h, fps_s, audio_from=None, crf=16):
    """A pipe that takes RGB frames and writes an H.264 file, sound copied from audio_from."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", fps_s, "-i", "-"]
    if audio_from:
        cmd += ["-i", audio_from, "-map", "0:v:0", "-map", "1:a:0?", "-c:a", "copy"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-movflags", "+faststart", "-shortest", out]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


# ---------------------------------------------------------------- colour maths
_L = np.arange(256, dtype=np.float32) / 255.0
S2L = np.where(_L <= 0.04045, _L / 12.92, ((_L + 0.055) / 1.055) ** 2.4).astype(np.float32)   # 8 bit picture value -> linear light
_Q = np.linspace(0, 1, 4096, dtype=np.float32)
L2S = np.clip(np.where(_Q <= 0.0031308, _Q * 12.92, 1.055 * _Q ** (1 / 2.4) - 0.055) * 255 + 0.5, 0, 255).astype(np.uint8)
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def to_linear(img8):
    return S2L[img8]


def to_srgb8(lin):
    return L2S[np.clip(lin * 4095 + 0.5, 0, 4095).astype(np.int32)]


def luma(lin):
    return lin[..., 0] * LUMA[0] + lin[..., 1] * LUMA[1] + lin[..., 2] * LUMA[2]


# ---------------------------------------------------------------- review sheets
def font(px):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, px)
            except OSError:
                pass
    return ImageFont.load_default()


def sheet(tiles, out, cols=3, tile_w=640, title=None):
    """tiles = [(label, RGB array or PIL image)]. Tiles stay at a readable size: a thumbnail is not a check."""
    ims = [(lab, im if isinstance(im, Image.Image) else Image.fromarray(im)) for lab, im in tiles]
    th = max(int(im.height * tile_w / im.width) for _, im in ims)
    pad, bar = 12, 34
    rows = (len(ims) + cols - 1) // cols
    top = 46 if title else 0
    W, H = cols * (tile_w + pad) + pad, top + rows * (th + bar + pad) + pad
    canvas = Image.new("RGB", (W, H), (24, 24, 26))
    d = ImageDraw.Draw(canvas)
    if title:
        d.text((pad, 10), title, fill=(235, 235, 235), font=font(24))
    f = font(20)
    for i, (lab, im) in enumerate(ims):
        x, y = pad + (i % cols) * (tile_w + pad), top + pad + (i // cols) * (th + bar + pad)
        canvas.paste(im.resize((tile_w, int(im.height * tile_w / im.width)), Image.LANCZOS), (x, y + bar))
        d.text((x + 2, y + 6), lab, fill=(235, 235, 235), font=f)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    canvas.save(out, quality=92)
    return out


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
