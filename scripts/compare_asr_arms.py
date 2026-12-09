"""Side-by-side table of ASR arms from results/v0.3/asr_eval.json.

    python scripts/compare_asr_arms.py "medium|clean|v0.3-lexicon|no-hint" "medium|clean|v0.3-lexicon|drug-hint" ...

Prints a markdown table: WER, CS-WER, critical and major errors per consult,
missed / hallucinated medicines per consult, dose and frequency errors, plus
the consults where an arm differs from the first arm on missed medicines.
Arms are compared only on consults present in all of them.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MED_KINDS = {"missed_medication", "hallucinated_medication"}
DOSE_KINDS = {"dose_changed", "frequency_changed", "course_duration_changed"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("arms", nargs="+")
    ap.add_argument("--file", default=str(ROOT / "results/v0.3/asr_eval.json"))
    a = ap.parse_args()
    data = json.loads(Path(a.file).read_text())
    per = {arm: {c["consult_id"]: c for c in data[arm]["per_consult"]} for arm in a.arms}
    common = sorted(set.intersection(*(set(p) for p in per.values())))
    n = len(common)

    def count(arm, kinds=None, sev=None):
        return sum(1 for cid in common for e in per[arm][cid]["errors"]
                   if (kinds is None or e[1] in kinds) and (sev is None or e[0] == sev)) / n

    def mean(arm, key):
        return sum(per[arm][cid][key] for cid in common) / n

    print(f"Consults compared: {n}\n")
    print("| Arm | WER | CS-WER | Critical / consult | Major / consult | Missed or extra medicines / consult | Dose, frequency, duration errors / consult |")
    print("|---|---|---|---|---|---|---|")
    for arm in a.arms:
        print(f"| {arm.split('|', 3)[-1]} | {mean(arm, 'wer'):.3f} | {mean(arm, 'cs_wer'):.3f} | {count(arm, sev='critical'):.2f} | "
              f"{count(arm, sev='major'):.2f} | {count(arm, MED_KINDS):.2f} | {count(arm, DOSE_KINDS):.2f} |")
    base = a.arms[0]
    for arm in a.arms[1:]:
        diffs = []
        for cid in common:
            b = sorted(e[2] for e in per[base][cid]["errors"] if e[1] in MED_KINDS)
            x = sorted(e[2] for e in per[arm][cid]["errors"] if e[1] in MED_KINDS)
            if b != x:
                diffs.append(f"{cid}: {b or '-'} -> {x or '-'}")
        print(f"\nMedicine errors that changed, {base.split('|')[-1]} -> {arm.split('|', 3)[-1]}:")
        print("\n".join(f"- {d}" for d in diffs) or "- none")


if __name__ == "__main__":
    main()
