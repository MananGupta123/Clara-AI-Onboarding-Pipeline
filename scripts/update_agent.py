from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from extract_memo import _normalize_business_hours, _normalize_emergency_routing, _normalize_transfer_rules
from generate_agent_spec import build_agent_artifacts, save_agent_artifacts
from validate_schema import validate_data
from utils.db import insert_changelog_entries, init_db, update_account_version
from utils.file_io import read_json, read_text, write_json, utc_now_iso
from utils.heuristic_extractor import (
    extract_onboarding_updates as heuristic_onboarding_updates,
    merge_with_entities,
)
from utils.groq_client import GroqClient

ROOT_DIR = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = ROOT_DIR / "templates"
OUTPUTS_DIR = ROOT_DIR / "outputs" / "accounts"


def extract_onboarding_updates(
    *,
    transcript_text: str,
    existing_memo: dict[str, Any],
    client: GroqClient | None = None,
    offline_only: bool = False,
    require_llm: bool = False,
) -> dict[str, Any]:
    if offline_only:
        return heuristic_onboarding_updates(transcript_text, existing_memo)

    client = client or GroqClient()
    prompt_template = read_text(TEMPLATES_DIR / "onboarding_extraction_prompt.txt")
    prompt = (
        prompt_template.replace("{existing_memo_json}", json.dumps(existing_memo, indent=2))
        .replace("{transcript}", transcript_text)
    )
    try:
        raw = client.generate(prompt, format_json=True, retries=1)
        parsed = client.parse_json_response(raw)
        return merge_with_entities(parsed, transcript_text)
    except Exception:
        if require_llm:
            raise
        return heuristic_onboarding_updates(transcript_text, existing_memo)


def merge_memo_with_updates(
    base_memo: dict[str, Any],
    updates: dict[str, Any],
    *,
    source_file: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    merged = deepcopy(base_memo)
    changes: list[dict[str, Any]] = []
    all_fields = _get_all_memo_fields(base_memo)

    for key, value in updates.items():
        if key in {"account_id", "version", "memo_version", "source", "created_at", "updated_at"}:
            continue
        if value is None:
            continue
        if key not in merged:
            merged[key] = value
            changes.append(_entry(key, None, value, "added"))
            continue
        _merge_value(merged, key, value, changes, path=key)

    merged["business_hours"] = _normalize_business_hours(merged.get("business_hours"))
    merged["emergency_routing_rules"] = _normalize_emergency_routing(merged.get("emergency_routing_rules"))
    merged["call_transfer_rules"] = _normalize_transfer_rules(merged.get("call_transfer_rules"))

    old_questions = list(base_memo.get("questions_or_unknowns") or [])
    questions_resolved, questions_still_open = _reconcile_questions(merged, updates, changes)

    merged["version"] = "v2"
    merged["memo_version"] = "v2"
    merged.setdefault("schema_version", "1.0")
    merged["source"] = "onboarding_call"
    merged["source_file"] = source_file
    merged["updated_at"] = utc_now_iso()
    merged.setdefault("created_at", utc_now_iso())

    validate_data(merged, "account_memo")

    # Build enhanced changelog format
    changed_fields = {entry["field"] for entry in changes}
    fields_unchanged = [field for field in all_fields if field not in changed_fields]

    changelog = {
        "account_id": merged["account_id"],
        "changed_at": utc_now_iso(),
        "changes": changes,
        "fields_unchanged": sorted(fields_unchanged),
        "questions_resolved": questions_resolved,
        "questions_still_open": questions_still_open,
    }

    return merged, changelog


def save_v2_outputs(
    memo_v2: dict[str, Any],
    changelog: dict[str, Any],
    *,
    output_dir: str | Path | None = None,
) -> Path:
    base_dir = Path(output_dir) if output_dir else OUTPUTS_DIR / memo_v2["account_id"] / "v2"
    write_json(base_dir / "account_memo.json", memo_v2)
    write_json(base_dir.parent / "changelog.json", changelog)

    # Generate human-readable changes.md
    try:
        from generate_changelog_md import generate_changes_md
        md_content = generate_changes_md(changelog)
        (base_dir.parent / "changes.md").write_text(md_content, encoding="utf-8")
    except Exception:
        pass  # Non-critical, skip if generation fails

    return base_dir


def process_onboarding_update(
    *,
    account_id: str,
    transcript_path: str | Path,
    source_file: str | None = None,
    db_path: str | Path = ROOT_DIR / "db" / "clara.db",
    v1_memo_path: str | Path | None = None,
    offline_only: bool = False,
    require_llm: bool = False,
) -> dict[str, Any]:
    init_db(db_path)
    transcript_file = Path(transcript_path)
    transcript_text = read_text(transcript_file)
    v1_path = Path(v1_memo_path) if v1_memo_path else OUTPUTS_DIR / account_id / "v1" / "account_memo.json"
    if not v1_path.exists():
        raise FileNotFoundError(f"v1 memo not found: {v1_path}")

    existing_memo = read_json(v1_path)
    updates = extract_onboarding_updates(
        transcript_text=transcript_text,
        existing_memo=existing_memo,
        offline_only=offline_only,
        require_llm=require_llm,
    )
    merged_memo, changelog = merge_memo_with_updates(
        existing_memo,
        updates,
        source_file=source_file or transcript_file.name,
    )
    merged_memo["account_id"] = account_id

    v2_dir = save_v2_outputs(merged_memo, changelog)
    agent_spec = build_agent_artifacts(merged_memo)
    save_agent_artifacts(agent_spec, output_dir=v2_dir)

    insert_changelog_entries(account_id, changelog.get("changes", []), db_path=db_path)
    update_account_version(
        account_id,
        current_version="v2",
        status="onboarding_processed",
        db_path=db_path,
    )

    # Track in task system
    try:
        from task_tracker import track_onboarding_processing, mark_onboarding_complete
        task_id = track_onboarding_processing(account_id, merged_memo.get("company_name", "Unknown"))
        mark_onboarding_complete(task_id, {
            "memo_path": str(v2_dir / "account_memo.json"),
            "agent_spec_path": str(v2_dir / "agent_spec.json"),
            "changes": len(changelog.get("changes", [])),
        })
    except Exception:
        pass  # Non-critical

    return {
        "account_id": account_id,
        "version": "v2",
        "memo_path": str(v2_dir / "account_memo.json"),
        "agent_spec_path": str(v2_dir / "agent_spec.json"),
        "changelog_path": str(v2_dir.parent / "changelog.json"),
        "changes": len(changelog.get("changes", [])),
    }


def _merge_value(
    merged: dict[str, Any],
    key: str,
    new_value: Any,
    changelog: list[dict[str, Any]],
    *,
    path: str,
) -> None:
    current_value = merged.get(key)

    if isinstance(current_value, dict) and isinstance(new_value, dict):
        for child_key, child_value in new_value.items():
            if child_value is None:
                continue
            child_path = f"{path}.{child_key}"
            if child_key not in current_value:
                current_value[child_key] = child_value
                changelog.append(_entry(child_path, None, child_value, "added"))
                continue
            _merge_value(current_value, child_key, child_value, changelog, path=child_path)
        return

    if isinstance(new_value, list):
        if not new_value:
            return
        if current_value == new_value:
            changelog.append(_entry(path, current_value, new_value, "confirmed"))
            return
        change_type = "added" if not current_value else "modified"
        merged[key] = new_value
        changelog.append(_entry(path, current_value, new_value, change_type))
        return

    if current_value == new_value:
        changelog.append(_entry(path, current_value, new_value, "confirmed"))
        return

    change_type = "added" if current_value is None else "modified"
    merged[key] = new_value
    changelog.append(_entry(path, current_value, new_value, change_type))


def _reconcile_questions(
    merged: dict[str, Any],
    updates: dict[str, Any],
    changelog: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    old_questions = list(merged.get("questions_or_unknowns") or [])
    update_questions = updates.get("questions_or_unknowns") if isinstance(updates, dict) else None
    incoming_questions = [q for q in (update_questions or []) if isinstance(q, str) and q.strip()]

    resolved_fields = {
        entry["field"].split(".")[0]
        for entry in changelog
        if entry["change_type"] in {"added", "modified", "confirmed"}
    }

    # Questions that were resolved (were in v1, now addressed)
    questions_resolved = [
        q
        for q in old_questions
        if any(token.replace("_", " ") in q.lower() for token in (field.lower() for field in resolved_fields))
    ]

    # Questions still open (were in v1, still not addressed)
    questions_still_open = [
        q
        for q in old_questions
        if not any(token.replace("_", " ") in q.lower() for token in (field.lower() for field in resolved_fields))
    ]

    # Add new questions from onboarding
    for question in incoming_questions:
        if question not in questions_still_open:
            questions_still_open.append(question)

    merged["questions_or_unknowns"] = questions_still_open
    return questions_resolved, questions_still_open


def _entry(field: str, old_value: Any, new_value: Any, change_type: str) -> dict[str, Any]:
    return {
        "field": field,
        "v1_value": old_value,
        "v2_value": new_value,
        "change_type": change_type,  # Keep for internal processing
        "reason": "confirmed during onboarding call" if change_type == "confirmed" else "confirmed during onboarding call",
    }


def _get_all_memo_fields(memo: dict[str, Any], prefix: str = "") -> list[str]:
    """Recursively extract all field paths from a memo dictionary."""
    fields = []
    for key, value in memo.items():
        if key in {"account_id", "version", "memo_version", "source", "source_file", "created_at", "updated_at", "schema_version", "questions_or_unknowns", "notes"}:
            continue
        field_path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict) and value:
            fields.extend(_get_all_memo_fields(value, prefix=field_path))
        else:
            fields.append(field_path)
    return fields


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge onboarding data into v1 memo and produce v2.")
    parser.add_argument("--account-id", required=True, help="Account identifier.")
    parser.add_argument("--transcript-path", required=True, help="Onboarding transcript path.")
    parser.add_argument("--source-file", help="Original onboarding audio/form file.")
    parser.add_argument("--db-path", default=str(ROOT_DIR / "db" / "clara.db"), help="SQLite database path.")
    parser.add_argument("--v1-memo-path", help="Optional override path for v1 account memo.")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Skip Ollama and use deterministic local onboarding extraction.",
    )
    parser.add_argument(
        "--require-llm",
        action="store_true",
        help="Fail if LLM extraction fails instead of using local fallback.",
    )
    args = parser.parse_args()

    result = process_onboarding_update(
        account_id=args.account_id,
        transcript_path=args.transcript_path,
        source_file=args.source_file,
        db_path=args.db_path,
        v1_memo_path=args.v1_memo_path,
        offline_only=args.offline,
        require_llm=args.require_llm,
    )
    print(json.dumps({"status": "success", **result}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
