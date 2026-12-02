"""Cache keys shared by M2 and M3. Keys always include the profile and rubric versions,
so a profile edit or a rubric change never serves an old verdict (Guide section 12)."""
from __future__ import annotations

import hashlib


def verdict_key(idea_text: str, user_id: str, profile_version: int, rubric_version: str) -> str:
    digest = hashlib.sha256(idea_text.strip().lower().encode()).hexdigest()[:16]
    return f"verdict:{digest}:{user_id}:p{profile_version}:{rubric_version}"
