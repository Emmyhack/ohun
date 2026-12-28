"""Score the filled listening forms against the phase 0 gate.

Gate, per engine condition: at least 10 listeners; at least 70% of them say "that is them"
(a listener says yes when most of their answers for that condition are yes); mean naturalness
of at least 3.5 out of 5. Real controls are reported but never pass or fail.

  python3 evals/listening/score.py
"""

from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent
MIN_LISTENERS, MIN_YES_SHARE, MIN_NATURALNESS = 10, 0.7, 3.5


def main() -> None:
    with (EVALS / "blind" / "key.csv").open() as f:
        key = {r["clip"]: r["condition"] for r in csv.DictReader(f)}

    votes: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    ratings: dict[str, list[int]] = defaultdict(list)
    problems = []
    for form in sorted((EVALS / "forms").glob("*.csv")):
        with form.open() as f:
            for r in csv.DictReader(f):
                cond = key[r["clip"]]
                yes = r["that_is_them (yes/no)"].strip().lower()
                nat = r["naturalness (1-5)"].strip()
                if yes not in ("yes", "no") or nat not in ("1", "2", "3", "4", "5"):
                    problems.append(f"{form.stem} row {r['order']}")
                    continue
                votes[cond][form.stem].append(yes == "yes")
                ratings[cond].append(int(nat))

    report = {}
    for cond in sorted(votes):
        listeners = votes[cond]
        said_yes = sum(1 for v in listeners.values() if sum(v) > len(v) / 2)
        share = said_yes / len(listeners)
        nat = statistics.mean(ratings[cond])
        entry = {"listeners": len(listeners), "said_that_is_them": said_yes,
                 "yes_share": round(share, 2), "mean_naturalness": round(nat, 2)}
        if cond != "real":
            entry["gate"] = "PASS" if (len(listeners) >= MIN_LISTENERS and share >= MIN_YES_SHARE
                                       and nat >= MIN_NATURALNESS) else "FAIL"
        report[cond] = entry
    print(json.dumps(report, indent=2))
    if problems:
        print(f"skipped {len(problems)} incomplete rows: {', '.join(problems[:10])}")
    (EVALS / "blind" / "score.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
