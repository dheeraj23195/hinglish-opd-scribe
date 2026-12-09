"""Build the 'hint + fallback' arm offline from two caches (no re-transcription).

For each clip: use the drug-hinted transcript unless it collapsed (too few
characters for the clip's duration; rule in opdscribe.asr.hints), then use the
plain transcript.

    python scripts/hint_fallback.py PLAIN.jsonl HINTED.jsonl AUDIO_DIR --out MERGED.jsonl
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from opdscribe.asr.hints import collapsed, prefer_plain  # noqa: E402


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout
    return float(out or 0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("plain")
    ap.add_argument("hinted")
    ap.add_argument("audio_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--exploratory", action="store_true",
                    help="also fall back on foreign script or a drug lost vs the plain decode (rule made after seeing held-out v2)")
    a = ap.parse_args()
    load = lambda f: {json.loads(l)["id"]: json.loads(l)["text"] for l in Path(f).read_text(encoding="utf-8").splitlines() if l.strip()}  # noqa: E731
    plain, hinted = load(a.plain), load(a.hinted)
    n_fb, rows = 0, []
    for k, t in hinted.items():
        clip = next((Path(a.audio_dir) / f"{k}{e}" for e in (".m4a", ".wav", ".mp3", ".aiff", ".flac") if (Path(a.audio_dir) / f"{k}{e}").exists()), None)
        rule = (lambda h, p, sec: prefer_plain(h, p, sec)) if a.exploratory else (lambda h, p, sec: collapsed(h, sec))
        if clip is not None and k in plain and rule(t, plain[k], duration(clip)):
            t, n_fb = plain[k], n_fb + 1
        rows.append(json.dumps({"id": k, "text": t}, ensure_ascii=False))
    Path(a.out).write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"{len(rows)} clips, {n_fb} collapsed hinted transcripts replaced by plain ones -> {a.out}")


if __name__ == "__main__":
    main()
