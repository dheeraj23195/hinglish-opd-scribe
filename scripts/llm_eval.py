"""Rules vs LLM vs hybrid extraction on held-out consults, scored like every other experiment.

    GEMINI_API_KEY=... python scripts/llm_eval.py --provider gemini
    python scripts/llm_eval.py --provider bedrock --model <bedrock model id>

Writes results/v0.3/llm_eval.json and prints a markdown table. A consult whose
LLM call fails is recorded under "failures" and skipped for the LLM arms.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from opdscribe.extract import extract  # noqa: E402
from opdscribe.llm_extract import bedrock_complete, gemini_complete, hybrid, llm_extract  # noqa: E402
from opdscribe.metrics import clinical_error_score, compare_notes  # noqa: E402
from opdscribe.sim.gold import gold_note, turns_of  # noqa: E402

MED = {"missed_medication", "hallucinated_medication"}


def score(gold, note) -> dict:
    errs = compare_notes(gold, note)
    s = clinical_error_score(errs)
    s["missed_meds"] = sum(e.kind in MED for e in errs)
    s["errors"] = [[e.severity, e.kind, e.detail] for e in errs if e.severity != "minor"]
    return s


def evaluate(consults: list[dict], complete) -> dict:
    complete = remember(complete)
    per, failures = [], []
    for c in consults:
        turns, gold = turns_of(c), gold_note(c)
        row = {"consult_id": c["consult_id"], "rules": score(gold, extract(turns))}
        try:
            note, dropped = llm_extract(turns, complete)
            row["llm"] = score(gold, note)
            row["llm"]["dropped"] = dropped
            # hybrid calls the model again; reuse this consult's answer instead of paying twice
            answer = _last[0]
            hnote, _ = hybrid(turns, lambda _p: answer)
            row["hybrid"] = score(gold, hnote)
        except Exception as e:  # record and continue
            failures.append({"consult_id": c["consult_id"], "error": str(e)[:300]})
        per.append(row)
    return {"per_consult": per, "failures": failures, "summary": summarise(per)}


_last: list[str] = [""]


def remember(complete):
    def wrapped(prompt: str) -> str:
        _last[0] = complete(prompt)
        return _last[0]
    return wrapped


def summarise(per: list[dict]) -> dict:
    out = {}
    for arm in ("rules", "llm", "hybrid"):
        rows = [r[arm] for r in per if arm in r and "llm" in r]  # same consults for every arm
        if not rows:
            continue
        n = len(rows)
        out[arm] = {"n": n,
                    "critical_per_consult": sum(r["critical"] for r in rows) / n,
                    "major_per_consult": sum(r["major"] for r in rows) / n,
                    "missed_meds_per_consult": sum(r["missed_meds"] for r in rows) / n,
                    "pct_consults_with_critical": 100 * sum(r["critical"] > 0 for r in rows) / n,
                    "score_per_consult": sum(r["score"] for r in rows) / n}
    return out


def table(name: str, s: dict) -> str:
    L = [f"\n**{name}**\n", "| Arm | n | Critical / consult | Major / consult | Missed meds / consult | % consults with critical |",
         "|---|---|---|---|---|---|"]
    for arm, v in s.items():
        L.append(f"| {arm} | {v['n']} | {v['critical_per_consult']:.2f} | {v['major_per_consult']:.2f} | "
                 f"{v['missed_meds_per_consult']:.2f} | {v['pct_consults_with_critical']:.0f}% |")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["gemini", "bedrock"], default="gemini")
    ap.add_argument("--model", default=None)
    ap.add_argument("--sets", nargs="+", default=["data/heldout/heldout.jsonl", "data/heldout/heldout_v2.jsonl"])
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", default=str(ROOT / "results/v0.3/llm_eval.json"))
    a = ap.parse_args()
    if a.provider == "gemini":
        model = a.model or "gemini-2.5-flash"
        complete = gemini_complete(model)
    else:
        model = a.model or "anthropic.claude-3-5-sonnet-20240620-v1:0"
        complete = bedrock_complete(model)
    result = {"provider": a.provider, "model": model, "date": time.strftime("%Y-%m-%d"), "sets": {}}
    for f in a.sets:
        consults = [json.loads(x) for x in (ROOT / f).read_text(encoding="utf-8").splitlines() if x.strip()][: a.limit]
        r = evaluate(consults, complete)
        result["sets"][Path(f).stem] = r
        print(table(f"{Path(f).stem} ({a.provider} {model})", r["summary"]))
        if r["failures"]:
            print(f"{len(r['failures'])} consult(s) failed: " + ", ".join(x["consult_id"] for x in r["failures"]))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {a.out}")


if __name__ == "__main__":
    main()
