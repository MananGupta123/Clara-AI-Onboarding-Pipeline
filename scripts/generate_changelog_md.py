"""Generate a human-readable changes.md from changelog.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def format_value(value: Any) -> str:
    """Format a value for markdown display."""
    if value is None:
        return "*not set*"
    if isinstance(value, list):
        if not value:
            return "*empty list*"
        return "\n".join(f"  - {item}" for item in value)
    if isinstance(value, dict):
        return json.dumps(value, indent=2)
    if isinstance(value, str) and len(value) > 100:
        return f"{value[:100]}..."
    return str(value)


def generate_changes_md(changelog: dict[str, Any]) -> str:
    """Generate markdown content from changelog JSON."""
    lines = []
    lines.append(f"# Changelog: v1 → v2")
    lines.append(f"")
    lines.append(f"**Account**: `{changelog.get('account_id', 'unknown')}`  ")
    lines.append(f"**Updated**: {changelog.get('changed_at', 'unknown')}  ")
    lines.append(f"")

    changes = changelog.get("changes", [])
    if changes:
        lines.append(f"## Changes ({len(changes)})")
        lines.append(f"")

        for change in changes:
            field = change.get("field", "unknown")
            v1_value = change.get("v1_value")
            v2_value = change.get("v2_value")
            reason = change.get("reason", "")

            lines.append(f"### `{field}`")
            lines.append(f"")

            # Determine change type
            if v1_value == v2_value:
                lines.append(f"✅ **Confirmed** (no change)")
            elif v1_value is None or v1_value == [] or v1_value == "":
                lines.append(f"➕ **Added**")
            else:
                lines.append(f"✏️ **Modified**")

            lines.append(f"")

            # Show diff
            if v1_value != v2_value:
                lines.append(f"**Before (v1):**")
                lines.append(f"```")
                lines.append(format_value(v1_value))
                lines.append(f"```")
                lines.append(f"")
                lines.append(f"**After (v2):**")
                lines.append(f"```")
                lines.append(format_value(v2_value))
                lines.append(f"```")
            else:
                lines.append(f"**Value:**")
                lines.append(f"```")
                lines.append(format_value(v2_value))
                lines.append(f"```")

            if reason:
                lines.append(f"")
                lines.append(f"*Reason: {reason}*")

            lines.append(f"")
            lines.append(f"---")
            lines.append(f"")

    fields_unchanged = changelog.get("fields_unchanged", [])
    if fields_unchanged:
        lines.append(f"## Unchanged Fields ({len(fields_unchanged)})")
        lines.append(f"")
        lines.append("The following fields were not modified during onboarding:")
        lines.append(f"")
        for field in fields_unchanged:
            lines.append(f"- `{field}`")
        lines.append(f"")

    questions_resolved = changelog.get("questions_resolved", [])
    if questions_resolved:
        lines.append(f"## ✅ Questions Resolved ({len(questions_resolved)})")
        lines.append(f"")
        lines.append("These unknowns from v1 were addressed during onboarding:")
        lines.append(f"")
        for question in questions_resolved:
            lines.append(f"- {question}")
        lines.append(f"")

    questions_open = changelog.get("questions_still_open", [])
    if questions_open:
        lines.append(f"## ❓ Questions Still Open ({len(questions_open)})")
        lines.append(f"")
        lines.append("These items still need clarification:")
        lines.append(f"")
        for question in questions_open:
            lines.append(f"- {question}")
        lines.append(f"")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate changes.md from changelog.json")
    parser.add_argument("changelog_path", help="Path to changelog.json")
    parser.add_argument(
        "-o",
        "--output",
        help="Output path for changes.md (default: same directory as changelog.json)",
    )
    args = parser.parse_args()

    changelog_path = Path(args.changelog_path)
    if not changelog_path.exists():
        print(f"Error: {changelog_path} not found")
        return 1

    with open(changelog_path, "r", encoding="utf-8") as f:
        changelog = json.load(f)

    md_content = generate_changes_md(changelog)

    output_path = Path(args.output) if args.output else changelog_path.parent / "changes.md"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(md_content)

    print(f"Generated: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
