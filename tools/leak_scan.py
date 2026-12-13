"""Checks a folder for things that must not be published: private words, home paths, key-shaped strings, media.

  leak_scan.py FOLDER [--words FILE]

--words is a text file with one private word or phrase per line (names, companies, ids). Keep that file outside the
folder you scan, or the scan finds its own list. Exit code 1 when anything is found.
"""
import argparse, os, re, sys

MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mov", ".wav", ".mp3", ".m4a", ".ttf", ".otf", ".woff", ".woff2", ".cube", ".psd", ".pdf"}
SKIP = {"node_modules", ".git", "__pycache__"}
KEYS = [("key-shaped string", re.compile(r"\b(sk|pk|xi|ghp|gho|xox[bap])[-_][A-Za-z0-9_\-]{16,}")),
        ("long secret-like string", re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"][^'\"\s]{12,}['\"]")),
        ("home path", re.compile(r"/Users/[A-Za-z0-9._-]+/|/home/[A-Za-z0-9._-]+/|C:\\\\Users\\\\")),
        ("email address", re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9.-]+\.[A-Za-z]{2,}"))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder"); ap.add_argument("--words")
    a = ap.parse_args()
    words = [w.strip() for w in open(a.words, encoding="utf-8") if w.strip() and not w.startswith("#")] if a.words else []
    found, files = [], 0
    for dp, dn, fn in os.walk(a.folder):
        dn[:] = [d for d in dn if d not in SKIP]
        for f in fn:
            p = os.path.join(dp, f); rel = os.path.relpath(p, a.folder); files += 1
            ext = os.path.splitext(f)[1].lower()
            if ext in MEDIA:
                found.append((rel, 0, "media or font file", f)); continue
            if f.startswith(".env"):
                found.append((rel, 0, "environment file", f)); continue
            for w in words:
                if w.lower() in rel.lower():
                    found.append((rel, 0, "private word in the file name", w))
            try:
                text = open(p, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                found.append((rel, 0, "file that is not text", f)); continue
            for i, line in enumerate(text.splitlines(), 1):
                low = line.lower()
                for w in words:
                    if w.lower() in low:
                        found.append((rel, i, "private word", w))
                for name, rx in KEYS:
                    m = rx.search(line)
                    if m:
                        found.append((rel, i, name, m.group(0)[:6] + "..." if "secret" in name or "key" in name else m.group(0)))
    print(f"scanned {files} files, {len(words)} private words")
    for rel, i, kind, what in found:
        print(f"  {rel}{':' + str(i) if i else ''}  {kind}: {what}")
    print("CLEAN" if not found else f"{len(found)} finding(s)")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
