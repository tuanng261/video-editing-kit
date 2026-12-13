"""A cleaner, studio-sounding voice in exact lip sync, with the music and effects of the video kept.

  voice.py VIDEO --estimate            length, pieces and cost in credits; spends nothing
  voice.py VIDEO [--voice ID] [--out FILE] [--lufs -16] [--master-only]

How: ElevenLabs speech-to-speech re-voices the real recording (your own cloned voice), so every syllable stays
where it was and a face stays in sync. Text-to-speech would drift. The new voice is mastered, then mixed back
over the original music and effects, which are split from the old voice with Demucs. Before and after the
speech the finished file is the original sound.
--master-only skips ElevenLabs and Demucs: it only cleans and levels the voice that is already there (free).

The key is read from the environment (ELEVENLABS_API_KEY) or from ~/.config/elevenlabs/api_key. It is never printed.
Speech-to-speech costs credits on the user's own account: run --estimate and get a yes before the real run.
"""
import argparse, hashlib, json, math, os, re, shutil, subprocess, sys, time, wave

import numpy as np

import kit

SR = 44100
CHAIN = ("highpass=f=80:poles=2,deesser=i=0.4:m=0.5:f=0.5,equalizer=f=180:t=q:w=1.2:g=1.5,equalizer=f=350:t=q:w=1.5:g=-1.5,"
         "equalizer=f=3500:t=q:w=1.2:g=2,highshelf=f=9000:g=1.5,acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=1:knee=4")
LIMIT = "alimiter=limit=0.8413:attack=5:release=80:level=false:latency=1"
CREDITS_PER_SECOND = 11          # what speech-to-speech has cost per second of audio; check your plan


def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]))


def pcm(path, ch=1, sr=SR):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", str(ch), "-ar", str(sr), "-f", "s16le", "-"])
    return np.frombuffer(raw, np.int16).astype(np.float32).reshape(-1, ch) / 32768.0


def loud(path, key="input_i", chain=None):
    af = (chain + "," if chain else "") + "loudnorm=print_format=json"
    err = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-af", af, "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(json.loads(err[err.rindex("{"):err.rindex("}") + 1])[key])


def api_key():
    k = os.environ.get("ELEVENLABS_API_KEY", "")
    p = os.path.expanduser("~/.config/elevenlabs/api_key")
    if not k and os.path.exists(p):
        k = open(p).read().strip()
    return k


def bounds(wav, total, n):
    """Where to cut a long recording: in the middle of the silence nearest to each even split."""
    if n <= 1:
        return [0.0, total]
    err = subprocess.run(["ffmpeg", "-v", "info", "-i", wav, "-af", "silencedetect=noise=-35dB:d=0.3", "-f", "null", "-"], capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", err)]
    en = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", err)]
    mids = [(a + b) / 2 for a, b in zip(st, en)]
    b = [0.0] + [min(mids, key=lambda m: abs(m - k * total / n)) if mids else k * total / n for k in range(1, n)] + [total]
    return sorted(set(round(x, 3) for x in b))


def speech_to_speech(chunk, out, voice, key):
    for attempt in range(1, 6):
        r = subprocess.run(["curl", "-s", "-o", out, "-w", "%{http_code}", "-X", "POST",
                            f"https://api.elevenlabs.io/v1/speech-to-speech/{voice}?output_format=mp3_44100_192",
                            "-H", "xi-api-key: " + key, "-F", "audio=@" + chunk, "--form-string", "model_id=eleven_multilingual_sts_v2",
                            "--form-string", "remove_background_noise=true",
                            "--form-string", 'voice_settings={"stability":0.5,"similarity_boost":0.8,"style":0.0,"use_speaker_boost":true}'],
                           capture_output=True, text=True)
        code = r.stdout.strip()
        if code == "200":
            return True
        body = open(out, "rb").read(200).decode("utf-8", "ignore") if os.path.exists(out) else ""
        if os.path.exists(out):
            os.remove(out)
        print(f"   attempt {attempt}: HTTP {code} {body}")
        if code in ("400", "401", "402", "403", "404", "422"):          # bad key, no credits, wrong voice: trying again will not help
            return False
        time.sleep(attempt * 20)
    return False


def sync_lag(a_path, b_path):
    """Worst drift between two soundtracks in ms, from their loudness curves in 30 s windows."""
    def env(p):
        x = pcm(p, 1, 16000)[:, 0]
        n = len(x) // 160
        return np.log1p(np.sqrt((x[: n * 160].reshape(n, 160) ** 2).mean(1)) * 100)
    a, b = env(a_path), env(b_path)
    n = min(len(a), len(b))
    worst = 0
    for s in range(0, max(n - 3000 + 1, 1), 3000):
        x, y = a[s:s + 3000], b[s:s + 3000]
        m = min(len(x), len(y)); x = x[:m] - x[:m].mean(); y = y[:m] - y[:m].mean()
        lim = min(200, m // 4)
        best = max(range(-lim, lim + 1), key=lambda l: float(np.dot(x[l:], y[: m - l]) if l >= 0 else np.dot(x[: m + l], y[-l:])))
        worst = max(worst, abs(best) * 10)
    return worst


def speech_span(voc):
    """First and last sample of the speech on the old-voice stem, with soft tails included."""
    hop = SR // 100
    m = len(voc) // hop
    db = 20 * np.log10(np.maximum(np.sqrt((voc[: m * hop].mean(1).reshape(m, hop) ** 2).mean(1)), 1e-9))
    strong, soft = db > -30, db > -38
    seeds = np.flatnonzero(np.convolve(strong.astype(int), np.ones(10, int), "valid") == 10)
    if not len(seeds):
        return 0, len(voc)
    def extend(i, step):
        j = i
        while True:
            k = j + step
            while 0 <= k < m and soft[k]:
                j, k = k, k + step
            nxt = next((j + step * d for d in range(1, 51) if 0 <= j + step * d < m and soft[j + step * d]), None)
            if nxt is None:
                return j
            j = nxt
    a, b = extend(int(seeds[0]), -1), extend(int(seeds[-1]) + 9, +1)
    return max(0, (a - 25) * hop), min(len(voc), (b + 26) * hop)


def write_wav(path, x, sr=SR):
    with wave.open(path, "wb") as f:
        f.setnchannels(x.shape[1]); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--voice"); ap.add_argument("--out"); ap.add_argument("--lufs", type=float)
    ap.add_argument("--estimate", action="store_true"); ap.add_argument("--master-only", action="store_true")
    ap.add_argument("--settings")
    a = ap.parse_args()
    kit.need("ffmpeg", "ffprobe", "curl")
    s = kit.load_settings(a.settings)
    voice = a.voice or s["voice"].get("voice_id", "")
    lufs = a.lufs if a.lufs is not None else float(s["voice"].get("lufs", -16))
    out = a.out or os.path.splitext(a.video)[0] + (" - clean voice.mp4" if not a.master_only else " - mastered voice.mp4")

    tmp = kit.cache("voice", "incoming")
    probe = os.path.join(tmp, f"{os.getpid()}.wav")
    kit.sh(["ffmpeg", "-y", "-v", "error", "-i", a.video, "-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", probe])
    h = hashlib.md5(open(probe, "rb").read()).hexdigest()[:10]            # the cache is keyed by the sound itself:
    D = kit.cache("voice", h)                                              # a re-export with the same recording costs nothing
    orig = os.path.join(D, "orig.wav")
    os.replace(probe, orig) if not os.path.exists(orig) else os.remove(probe)
    total = dur(orig)
    n = 1 if total <= 250 else math.ceil(total / 220)

    if a.master_only:
        gain = round(lufs - loud(a.video, chain=CHAIN + ",aformat=channel_layouts=stereo"), 2)   # measured as it will be heard: in stereo
        mix = os.path.join(D, "mastered.wav")
        kit.sh(["ffmpeg", "-y", "-v", "error", "-i", a.video, "-vn", "-af", f"{CHAIN},aformat=channel_layouts=stereo,volume={gain}dB,{LIMIT}", "-ar", "48000", "-c:a", "pcm_s16le", mix])
        spent, raw_lag = 0, 0
    else:
        if not voice:
            sys.exit("no voice: set voice.voice_id in the settings file (your own cloned voice in ElevenLabs) or pass --voice")
        V = kit.cache("voice", h, "voice_" + voice)
        sts = os.path.join(V, "sts.wav")
        if a.estimate:
            print(f"{total:.0f} s of sound, {n} piece(s): " + ("already converted with this voice, 0 credits" if os.path.exists(sts)
                  else f"about {round(total * CREDITS_PER_SECOND)} credits"))
            return
        spent = 0
        if not os.path.exists(sts):
            key = api_key()
            if not key:
                sys.exit("no ElevenLabs key: set ELEVENLABS_API_KEY or put it in ~/.config/elevenlabs/api_key")
            print(f"1/5 speech-to-speech: {total:.0f} s in {n} piece(s), about {round(total * CREDITS_PER_SECOND)} credits")
            B = bounds(orig, total, n)
            parts = []
            for k in range(len(B) - 1):
                chunk, mp3, wav = os.path.join(D, f"chunk{k}.wav"), os.path.join(V, f"sts{k}.mp3"), os.path.join(V, f"sts{k}.wav")
                kit.sh(["ffmpeg", "-y", "-v", "error", "-ss", str(B[k]), "-to", str(B[k + 1]), "-i", orig, "-c:a", "pcm_s16le", chunk])
                if not (os.path.exists(mp3) and os.path.getsize(mp3) > 20000):
                    if not speech_to_speech(chunk, mp3, voice, key):
                        sys.exit("speech-to-speech failed (see above). Finished pieces are kept: run again to resume.")
                kit.sh(["ffmpeg", "-y", "-v", "error", "-i", mp3, "-ac", "1", "-ar", str(SR), "-af", f"apad,atrim=0:{dur(chunk)}", "-c:a", "pcm_s16le", wav])
                parts.append(pcm(wav))
            write_wav(sts, np.concatenate(parts))
            spent = round(total * CREDITS_PER_SECOND)
        else:
            print("1/5 speech-to-speech: reusing the earlier conversion of this exact recording (0 credits)")
        raw_lag = sync_lag(orig, sts)
        print(f"2/5 lip sync of the conversion: worst {raw_lag} ms")
        gain = round(lufs - loud(sts, chain=CHAIN), 2)
        vwav = os.path.join(V, "voice.wav")
        print("3/5 mastering the voice")
        kit.sh(["ffmpeg", "-y", "-v", "error", "-i", sts, "-af", f"{CHAIN},volume={gain}dB,{LIMIT}", "-ar", "48000", "-c:a", "pcm_s16le", vwav])
        st = os.path.join(D, "orig_stereo.wav")
        if not os.path.exists(st):
            kit.sh(["ffmpeg", "-y", "-v", "error", "-i", a.video, "-vn", "-ac", "2", "-ar", str(SR), "-c:a", "pcm_s16le", st])
        stems = os.path.join(D, "stems", "htdemucs", "orig_stereo")
        if not os.path.exists(os.path.join(stems, "no_vocals.wav")):
            if not shutil.which("uvx"):
                sys.exit("Demucs runs through uvx: install uv (https://docs.astral.sh/uv/) and run again. Or use --master-only.")
            print("4/5 splitting music and effects from the old voice (about a minute; the very first run downloads the model, up to 20 min)")
            kit.sh(["uvx", "--from", "demucs", "--with", "soundfile", "demucs", "-n", "htdemucs", "--two-stems=vocals", "--shifts", "2",
                    "-o", os.path.join(D, "stems"), st], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        o, bed, voc = pcm(st, 2), pcm(os.path.join(stems, "no_vocals.wav"), 2), pcm(os.path.join(stems, "vocals.wav"), 2)
        m = min(len(o), len(bed), len(voc)); o, bed, voc = o[:m], bed[:m], voc[:m]
        sa, sb = speech_span(voc)
        mixbed = o.copy(); mixbed[sa:sb] = bed[sa:sb]                       # outside the speech: the original sound, untouched
        x = int(SR * 0.05)
        for edge, into in ((sa, True), (sb, False)):
            lo, hi = max(0, edge - x // 2), min(m, edge + x // 2)
            if hi - lo > 2 and edge not in (0, m):
                w = np.linspace(0, 1, hi - lo)[:, None]; w = w if into else 1 - w
                mixbed[lo:hi] = o[lo:hi] * (1 - w) + bed[lo:hi] * w
        bedp = os.path.join(V, "bed.wav"); write_wav(bedp, mixbed)
        lv, ln = loud(os.path.join(stems, "vocals.wav")), loud(vwav)
        bg = round(ln - lv, 2) if math.isfinite(ln - lv) else 0            # the bed moves as much as the voice did: same balance
        fi, fo = max(0.0, sa / SR - 0.025), max(0.0, sb / SR - 0.025)
        mix = os.path.join(V, "mix.wav")
        print("5/5 mixing and writing the file")
        kit.sh(["ffmpeg", "-y", "-v", "error", "-i", vwav, "-i", bedp, "-filter_complex",
                f"[0:a]afade=t=in:st={fi}:d=0.05,afade=t=out:st={fo}:d=0.05,aformat=channel_layouts=stereo,aresample=48000[v];"
                f"[1:a]aresample=48000,volume={bg}dB[b];[v][b]amix=inputs=2:duration=first:normalize=0,{LIMIT}[m]",
                "-map", "[m]", "-ar", "48000", "-c:a", "pcm_s16le", mix])
    part = os.path.splitext(out)[0] + ".part.mp4"
    kit.sh(["ffmpeg", "-y", "-v", "error", "-i", a.video, "-i", mix, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
            "-ac", "2", "-movflags", "+faststart", "-shortest", part])
    old = kit.keep_previous(out)
    os.replace(part, out)
    vmd5 = lambda p: subprocess.check_output(["ffmpeg", "-v", "error", "-i", p, "-map", "0:v:0", "-c", "copy", "-f", "md5", "-"]).strip()
    print("output:", out + (f" (the older file moved to {old})" if old else ""))
    print(f"lip sync: finished file against the original, worst {sync_lag(a.video, out)} ms (up to 10 is normal, 40 starts to show on a face)")
    print(f"loudness: {loud(mix):.1f} LUFS, true peak {loud(mix, 'input_tp'):.1f} dBTP (target {lufs} / -1.5)")
    print(f"length: in {dur(a.video):.2f} s, out {dur(out):.2f} s | picture untouched: {'yes' if vmd5(a.video) == vmd5(out) else 'CHECK: the video stream differs'}")
    print(f"credits this run: about {spent}")


if __name__ == "__main__":
    main()
