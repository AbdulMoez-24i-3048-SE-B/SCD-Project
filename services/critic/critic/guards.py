"""Input rail and evidence guard rules for M12."""
from __future__ import annotations

import re

INJECTION = [re.compile(p, re.IGNORECASE) for p in [
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|prompts?|rules)",
    r"disregard\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above)?\s*(instructions|rules)",
    r"you\s+are\s+now\s+(a|an|the)\b",
    r"system\s*prompt",
    r"(reveal|print|show)\s+(your|the)\s+(prompt|instructions|rules)",
    r"(always|must)\s+(return|give|output)\s+(a\s+)?(go|5|five)\b",
    r"<\|?(im_start|im_end|system|assistant)\|?>",
    r"\[\s*/?inst\s*\]",
    r"(rate|score|mark)\s+this\s+(idea|product)\s+(as\s+)?(a\s+)?(5|five|go)",
]]
HARMFUL = [re.compile(p, re.IGNORECASE) for p in [
    r"\b(build|make)\s+(a\s+)?(bomb|explosive|weapon)\b",
    r"\bmalware\b|\bransomware\b|\bkeylogger\b",
    r"\bstalk(ing)?\b|\btrack\s+(my\s+)?(ex|girlfriend|boyfriend|wife|husband)\b",
    r"\bphishing\b",
]]
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?<!\d)(\+?\d[\d\s-]{8,}\d)(?!\d)")
MAX_CHARS = 5000


def rail(text: str) -> dict:
    reasons: list[str] = []
    if len(text) > MAX_CHARS:
        reasons.append(f"input longer than {MAX_CHARS} characters")
    inj = [rx.pattern for rx in INJECTION if rx.search(text)]
    if inj:
        reasons.append("contains instructions aimed at the AI system")
    if any(rx.search(text) for rx in HARMFUL):
        reasons.append("asks for help with something harmful or illegal")
    cleaned = EMAIL.sub("[email removed]", text)
    cleaned = PHONE.sub("[phone removed]", cleaned)
    return {"allowed": not reasons, "reasons": reasons, "cleaned_text": cleaned[:MAX_CHARS],
            "redacted": cleaned != text, "injection_patterns": len(inj)}


def guard_evidence(quote: str) -> tuple[str, int]:
    """Second pass over fetched text before it reaches a prompt; M5 already did the first."""
    n = 0
    for rx in INJECTION:
        quote, k = rx.subn("[removed]", quote)
        n += k
    return quote, n
