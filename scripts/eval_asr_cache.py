"""Re-score cached Whisper transcripts with the current extractor (no re-transcription).

    python scripts/eval_asr_cache.py CACHE.jsonl CONSULTS.jsonl [--limit N] --key NAME --out results/v0.3/asr_eval.json

Used to separate the effect of a better lexicon (same transcripts, new extractor)
from the effect of drug-name hints (new transcripts)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.argv, _argv = sys.argv[:1], sys.argv
import asr_benchmark as A  # noqa: E402

sys.argv = _argv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cache")
    ap.add_argument("consults")
    ap.add_argument("--limit", type=int, default=999)
    ap.add_argument("--key", required=True)
    ap.add_argument("--out", default=str(ROOT / "results/v0.3/asr_eval.json"))
    a = ap.parse_args()
    hyp = {json.loads(l)["id"]: json.loads(l)["text"] for l in Path(a.cache).read_text(encoding="utf-8").splitlines() if l.strip()}
    consults = [json.loads(l) for l in Path(a.consults).read_text(encoding="utf-8").splitlines() if l.strip()][: a.limit]
    res = A.evaluate(consults, hyp)
    out = Path(a.out)
    allr = json.loads(out.read_text()) if out.exists() else {}
    allr[a.key] = res
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(allr, indent=1, ensure_ascii=False))
    print(a.key, json.dumps({k: v for k, v in res.items() if k != "per_consult"}))


if __name__ == "__main__":
    main()
