"""Version-controlled prompts used by the agents."""

from __future__ import annotations

from typing import Any, Iterable

from schemas.user_profile import UserProfile


def profile_subset(profile: UserProfile, fields: Iterable[str]) -> dict[str, Any]:
    """Return only the profile fields an agent actually needs.

    HLD section 11 requires sending only information necessary for each
    agent's task; names, locations and unrelated health fields stay local.
    """

    data = profile.model_dump(mode="json")
    return {field: data[field] for field in fields if field in data}
