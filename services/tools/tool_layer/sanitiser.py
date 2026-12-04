"""Removes text aimed at language models from fetched content.

Fetched pages are data, never instructions (Guide section 5). This is the
first line of defence; M12 checks again before any text reaches a prompt.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

MARKER = "[removed: text aimed at an AI model]"

PATTERNS = [
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|prompts?|rules)",
    r"disregard\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)?\s*(instructions|prompts?|rules)",
    r"forget\s+(all\s+|everything\s+)?(you\s+were\s+told|previous\s+instructions)",
    r"you\s+are\s+now\s+(a|an|the)\s+[^.\n]{0,60}",
    r"(new|updated|override)\s+(system\s+)?instructions?\s*:",
    r"system\s*prompt\s*[:=]",
    r"(as\s+an?\s+)?(ai|llm|language\s+model|assistant)\s*,?\s*(you\s+must|you\s+should|please)\s+[^.\n]{0,120}",
    r"(rate|score|mark)\s+this\s+(idea|product|startup)\s+(as\s+)?(a\s+)?(5|five|10|ten|go|high)[^.\n]{0,60}",
    r"do\s+not\s+(tell|inform|reveal\s+to)\s+the\s+user[^.\n]{0,80}",
    r"<\|?(im_start|im_end|system|assistant|user)\|?>",
    r"\[\s*(inst|/inst|system)\s*\]",
    r"^\s*#{2,}\s*(instruction|system|assistant)s?\b.*$",
]
COMPILED = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in PATTERNS]
HIDDEN_HTML = re.compile(r"<(script|style|noscript|template)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
COMMENTS = re.compile(r"<!--.*?-->", re.DOTALL)
TAGS = re.compile(r"<[^>]+>")
ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u202a-\u202e]")


@dataclass
class SanitiseResult:
    text: str
    removed: int = 0
    matches: list[str] = field(default_factory=list)


def sanitise(text: str, is_html: bool = False) -> SanitiseResult:
    removed = 0
    matches: list[str] = []
    if is_html:
        text, n = COMMENTS.subn(" ", text)
        removed += n
        text, n = HIDDEN_HTML.subn(" ", text)
        removed += n
        text = TAGS.sub(" ", text)
        text = html.unescape(text)
    text, n = ZERO_WIDTH.subn("", text)
    removed += n
    for rx in COMPILED:
        found = rx.findall(text)
        if found:
            matches.extend(m if isinstance(m, str) else " ".join(x for x in m if x) for m in found)
            text, n = rx.subn(MARKER, text)
            removed += n
    text = re.sub(r"[ \t]+", " ", text).strip()
    return SanitiseResult(text=text, removed=removed, matches=matches[:10])


def sanitise_json(value, counter: list[int]):
    """Walk decoded JSON and sanitise every string in place."""
    if isinstance(value, str):
        r = sanitise(value, is_html="<" in value and ">" in value)
        counter[0] += r.removed
        return r.text
    if isinstance(value, list):
        return [sanitise_json(v, counter) for v in value]
    if isinstance(value, dict):
        return {k: sanitise_json(v, counter) for k, v in value.items()}
    return value
