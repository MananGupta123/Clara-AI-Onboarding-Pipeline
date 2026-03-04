from __future__ import annotations

import re

try:
    from slugify import slugify  # type: ignore
except ImportError:  # pragma: no cover - fallback for minimal environments
    def slugify(value: str) -> str:
        normalized = value.lower().strip()
        normalized = re.sub(r"[^a-z0-9]+", "-", normalized)
        normalized = re.sub(r"-{2,}", "-", normalized)
        return normalized.strip("-")


def generate_account_id(company_name: str | None, fallback: str = "unknown-account") -> str:
    if company_name:
        candidate = slugify(company_name)
        if candidate:
            return candidate
    return fallback
