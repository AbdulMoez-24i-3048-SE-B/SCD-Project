"""Labelled tuning set (Guide section 10).

The ideas live in eval/labelled_ideas.jsonl. Human verdicts live in one CSV per member
(eval/tuning/labels_<member>.csv), so each member labels on their own and commits their own file.

    python -m evaluation.labels init                 # write blank CSVs for both members
    python -m evaluation.labels merge                # agreement between members, conflicts, final labels

Final label per idea: the shared verdict when both members agree, the single verdict when only one
member labelled it, and the value in eval/tuning/resolved.csv when they disagree. The set is used for
tuning and measuring only; jobs/finetune excludes these ideas from training.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(os.getenv("EVAL_ROOT") or Path(__file__).resolve().parents[3])
IDEAS = ROOT / "eval" / "labelled_ideas.jsonl"
TUNING = ROOT / "eval" / "tuning"
MEMBERS = {"moez": "Abdul Moez (24i-3048)", "ali": "Ali Ajmal (24i-3049)"}
VERDICTS = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
# Short forms accepted in the CSV, so labelling in a spreadsheet is quick
ALIASES = {"GO": "GO", "PIVOT": "PIVOT", "NO-GO": "NO-GO", "NOGO": "NO-GO", "NO GO": "NO-GO", "NO": "NO-GO",
           "INSUFFICIENT_EVIDENCE": "INSUFFICIENT_EVIDENCE", "INSUFFICIENT EVIDENCE": "INSUFFICIENT_EVIDENCE",
           "IE": "INSUFFICIENT_EVIDENCE", "INSUFFICIENT": "INSUFFICIENT_EVIDENCE"}
FIELDS = ["id", "title", "idea", "profile", "verdict", "note"]
# Files the commands read or write must stay inside the repository or the reports volume
ALLOWED_ROOTS = [ROOT, Path(os.getenv("REPORTS_DIR", "/reports"))]


class LabelConflict(ValueError):
    """Members disagree on an idea and resolved.csv has no answer for it yet."""


def safe_path(path: Path) -> Path:
    """Resolves a path given on the command line and refuses one outside the allowed roots."""
    resolved = path.resolve()
    if not any(resolved.is_relative_to(r.resolve()) for r in ALLOWED_ROOTS):
        raise ValueError(f"{path} is outside {', '.join(str(r) for r in ALLOWED_ROOTS)}")
    return resolved


def load_ideas(path: Path = IDEAS) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def profile_line(p: dict[str, Any]) -> str:
    return (f"{p['team_size']} person(s), {p['hours_per_week']} h/week for {p['weeks_available']} weeks "
            f"({p['hours_per_week'] * p['weeks_available'] * p['team_size']:g} h); goal {p['goal']}; "
            f"skills {', '.join(p['skills'])}; compute {p['compute']}")


def normalise(value: str) -> str | None:
    v = value.strip().upper().replace("_", " ") if value else ""
    if not v:
        return None
    key = v if v in ALIASES else v.replace(" ", "_")
    if key not in ALIASES:
        raise ValueError(f"unknown verdict {value!r}; use one of {', '.join(VERDICTS)}")
    return ALIASES[key]


def init(out_dir: Path = TUNING, ideas: list[dict[str, Any]] | None = None) -> list[Path]:
    ideas = ideas if ideas is not None else load_ideas()
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for member in MEMBERS:
        path = out_dir / f"labels_{member}.csv"
        if path.exists():
            continue
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            w.writeheader()
            for i in ideas:
                if i.get("poisoned"):
                    continue  # injection cases are behaviour checks, not verdict labels
                w.writerow({"id": i["id"], "title": i["title"], "idea": i["text"],
                            "profile": profile_line(i["profile"]), "verdict": "", "note": ""})
        written.append(path)
    return written


def read_member(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        out = {}
        for row in csv.DictReader(fh):
            v = normalise(row.get("verdict", ""))
            if v:
                out[row["id"]] = v
        return out


def read_resolved(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return {r["id"]: v for r in csv.DictReader(fh) if (v := normalise(r.get("verdict", "")))}


def merge(tuning_dir: Path = TUNING) -> dict[str, Any]:
    by_member = {m: read_member(tuning_dir / f"labels_{m}.csv") for m in MEMBERS}
    resolved = read_resolved(tuning_dir / "resolved.csv")
    ids = sorted(set().union(*by_member.values()))
    final: dict[str, dict[str, Any]] = {}
    conflicts = []
    both = agree = 0
    for i in ids:
        votes = {m: lab[i] for m, lab in by_member.items() if i in lab}
        if len(votes) == 2:
            both += 1
            agree += len(set(votes.values())) == 1
        if len(set(votes.values())) == 1:
            final[i] = {"verdict": next(iter(votes.values())), "by": sorted(votes)}
        elif i in resolved:
            final[i] = {"verdict": resolved[i], "by": sorted(votes) + ["resolved"]}
        else:
            conflicts.append({"id": i, **votes})
    return {"final": final, "conflicts": conflicts, "labelled_by": {m: len(v) for m, v in by_member.items()},
            "double_labelled": both, "member_agreement": round(agree / both, 3) if both else None}


def final_labels(tuning_dir: Path = TUNING) -> dict[str, str]:
    m = merge(tuning_dir)
    if m["conflicts"]:
        ids = ", ".join(c["id"] for c in m["conflicts"])
        raise LabelConflict(f"Unresolved label conflicts: {ids}. Add them to {tuning_dir / 'resolved.csv'}.")
    return {i: f["verdict"] for i, f in m["final"].items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["init", "merge"])
    args = ap.parse_args(argv)
    if args.command == "init":
        for p in init():
            print("wrote", p.relative_to(ROOT))
        return 0
    m = merge()
    print(json.dumps({k: v for k, v in m.items() if k != "final"}, indent=2))
    counts: dict[str, int] = {}
    for f in m["final"].values():
        counts[f["verdict"]] = counts.get(f["verdict"], 0) + 1
    print("final labels:", len(m["final"]), counts)
    return 1 if m["conflicts"] else 0


if __name__ == "__main__":
    sys.exit(main())
