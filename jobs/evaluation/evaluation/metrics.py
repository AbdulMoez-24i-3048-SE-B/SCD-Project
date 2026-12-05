"""Agreement numbers for system verdicts against human labels."""
from __future__ import annotations

from typing import Any

CLASSES = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


def confusion(pairs: list[tuple[str, str]]) -> dict[str, dict[str, int]]:
    """Rows are the human label, columns the system verdict."""
    m = {h: dict.fromkeys(CLASSES, 0) for h in CLASSES}
    for human, system in pairs:
        m[human][system] += 1
    return m


def summary(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    n = len(pairs)
    agree = sum(h == s for h, s in pairs)
    # Cohen's kappa: agreement corrected for what two raters with these label rates would reach by chance
    p_o = agree / n if n else 0.0
    p_e = sum((sum(h == c for h, _ in pairs) / n) * (sum(s == c for _, s in pairs) / n) for c in CLASSES) if n else 0
    kappa = (p_o - p_e) / (1 - p_e) if n and p_e < 1 else 0.0
    return {
        "n": n,
        "agreement": round(p_o, 3),
        "kappa": round(kappa, 3),
        # Calling GO on an idea a human marked NO-GO is the worst error (Guide section 10)
        "go_on_nogo": sum(h == "NO-GO" and s == "GO" for h, s in pairs),
        "missed_go": sum(h == "GO" and s != "GO" for h, s in pairs),
        "confusion": confusion(pairs),
    }


def matrix_md(m: dict[str, dict[str, int]]) -> str:
    short = {"GO": "GO", "PIVOT": "PIVOT", "NO-GO": "NO-GO", "INSUFFICIENT_EVIDENCE": "INSUFF."}
    lines = ["| human \\ system | " + " | ".join(short[c] for c in CLASSES) + " |",
             "| --- |" + " --- |" * len(CLASSES)]
    for h in CLASSES:
        lines.append(f"| {short[h]} | " + " | ".join(str(m[h][s]) for s in CLASSES) + " |")
    return "\n".join(lines)
