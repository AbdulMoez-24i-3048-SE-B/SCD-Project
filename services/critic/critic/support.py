"""Fallback support check when the critic model is unavailable: share of the claim's words found in the evidence."""
from __future__ import annotations

import re

WORD = re.compile(r"[a-z0-9]+")
STOP = set("a an the and or for to of in on with by is are be this that it as at from has have there no not".split())


def overlap_supported(claim: str, evidence: str, threshold: float = 0.5) -> bool:
    c = {w for w in WORD.findall(claim.lower()) if w not in STOP and len(w) > 2}
    e = set(WORD.findall(evidence.lower()))
    return bool(c) and len(c & e) / len(c) >= threshold
