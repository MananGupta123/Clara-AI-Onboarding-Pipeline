from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from validate_schema import validate_data
from utils.file_io import read_text, write_json, utc_now_iso
from utils.heuristic_extractor import extract_demo_fields, merge_with_entities
from utils.id_generator import generate_account_id
from utils.groq_client import GroqClient

ROOT_DIR = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = ROOT_DIR / "templates"
OUTPUTS_DIR = ROOT_DIR / "outputs" / "accounts"


def extract_memo_from_transcript(
    transcript_text: str,
    *,
    case_id: str,
    source_file: str,
    client: GroqClient | None = None,
    offline_only: bool = False,
    require_llm: bool = False,
) -> dict[str, Any]:
    extracted: dict[str, Any]
    if offline_only:
        extracted = extract_demo_fields(transcript_text)
    else:
        prompt_template = read_text(TEMPLATES_DIR / "extraction_prompt.txt")
        prompt = prompt_template.replace("{transcript}", transcript_text)
        client = client or GroqClient()

        try:
            raw = client.generate(prompt, format_json=True, retries=1)
            extracted = client.parse_json_response(raw)
        except Exception:
            try:
                strict_prompt = (
                    f"{prompt}\n\nIMPORTANT: Return one JSON object only. No markdown. No prose. No code fences."
                )
                raw = client.generate(strict_prompt, format_json=True, retries=1)
                extracted = client.parse_json_response(raw)
            except Exception:
                if require_llm:
                    raise
                extracted = extract_demo_fields(transcript_text)

    extracted = merge_with_entities(extracted, transcript_text)
    memo = _normalize_memo(extracted, case_id=case_id, source_file=source_file)
    validate_data(memo, "account_memo")
    return memo


def save_memo(memo: dict[str, Any], output_path: str | Path | None = None) -> Path:
    destination = Path(output_path) if output_path else _default_memo_path(memo["account_id"], version="v1")
    write_json(destination, memo)
    return destination


def _default_memo_path(account_id: str, *, version: str) -> Path:
    return OUTPUTS_DIR / account_id / version / "account_memo.json"


def _normalize_memo(raw: dict[str, Any], *, case_id: str, source_file: str) -> dict[str, Any]:
    company_name = _to_text(raw.get("company_name")) or f"Unknown Company ({case_id})"
    account_id = generate_account_id(company_name, fallback=generate_account_id(case_id))
    now = utc_now_iso()

    memo: dict[str, Any] = {
        "account_id": account_id,
        "company_name": company_name,
        "contact_name": _to_text(raw.get("contact_name")),
        "contact_email": _to_text(raw.get("contact_email")),
        "contact_phone": _to_text(raw.get("contact_phone")),
        "schema_version": "1.0",
        "memo_version": "v1",
        "version": "v1",
        "source": "demo_call",
        "source_file": source_file,
        "business_hours": _normalize_business_hours(raw.get("business_hours")),
        "office_address": _to_text(raw.get("office_address")),
        "services_supported": _to_string_list(raw.get("services_supported")),
        "emergency_definition": _to_string_list(raw.get("emergency_definition")),
        "emergency_routing_rules": _normalize_emergency_routing(raw.get("emergency_routing_rules")),
        "non_emergency_routing_rules": _normalize_non_emergency(raw.get("non_emergency_routing_rules")),
        "call_transfer_rules": _normalize_transfer_rules(raw.get("call_transfer_rules")),
        "integration_constraints": _to_string_list(raw.get("integration_constraints")),
        "after_hours_flow_summary": _to_text(raw.get("after_hours_flow_summary")),
        "office_hours_flow_summary": _to_text(raw.get("office_hours_flow_summary")),
        "questions_or_unknowns": _to_string_list(raw.get("questions_or_unknowns")),
        "notes": _to_text(raw.get("notes")),
        "created_at": now,
        "updated_at": now,
    }
    return memo


def _normalize_business_hours(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    return {
        "days": _normalize_days(value.get("days")),
        "start": _to_text(value.get("start")),
        "end": _to_text(value.get("end")),
        "timezone": _to_text(value.get("timezone")),
    }


def _normalize_emergency_routing(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {
            "primary_contact": None,
            "fallback_contact": None,
            "escalation_order": None,
        }

    def _to_contact(v: Any, phone_fallback: str | None = None) -> dict[str, Any] | None:
        if isinstance(v, dict):
            name = _to_text(v.get("name"))
            phone = _to_text(v.get("phone"))
        elif isinstance(v, str):
            name = _to_text(v)
            phone = phone_fallback
        else:
            return None
        if name or phone:
            return {"name": name, "phone": phone}
        return None

    primary_phone_fallback = _to_text(value.get("primary_phone"))
    fallback_phone_fallback = _to_text(value.get("secondary_phone"))

    # Support both old key names and new schema key names
    primary_raw = value.get("primary_contact")
    fallback_raw = (
        value.get("fallback_contact")
        or value.get("secondary_contact")
        or value.get("fallback")
    )
    escalation = _to_text(
        value.get("escalation_order")
        or value.get("order")
    )
    # If order is a list, join it to a string
    raw_order = value.get("escalation_order") or value.get("order")
    if isinstance(raw_order, list):
        escalation = "; ".join(raw_order) if raw_order else None

    return {
        "primary_contact": _to_contact(primary_raw, primary_phone_fallback),
        "fallback_contact": _to_contact(fallback_raw, fallback_phone_fallback),
        "escalation_order": escalation,
    }


def _normalize_contact(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    return {
        "name": _to_text(value.get("name")),
        "phone": _to_text(value.get("phone")),
    }


def _normalize_non_emergency(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {
            "action": None,
            "details": None,
        }
    details_list = _to_string_list(value.get("details")) or _to_string_list(value.get("collect_fields"))
    return {
        "action": _to_text(value.get("action")),
        "details": details_list[0] if details_list else _to_text(value.get("details")),
    }


def _normalize_transfer_rules(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    timeout = value.get("timeout_seconds") or value.get("transfer_timeout_seconds")
    retries = value.get("retries") or value.get("retry_count")
    return {
        "timeout_seconds": int(timeout) if isinstance(timeout, (int, float)) or (isinstance(timeout, str) and timeout.isdigit()) else None,
        "retries": int(retries) if isinstance(retries, (int, float)) or (isinstance(retries, str) and retries.isdigit()) else None,
        "fallback_action": _to_text(value.get("fallback_action") or value.get("on_transfer_fail")),
        "fallback_message": _to_text(value.get("fallback_message")),
    }


def _to_string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        filtered = []
        for item in value:
            t = _to_text(item)
            if t:
                filtered.append(t)
        return filtered
    if isinstance(value, str):
        t = _to_text(value)
        if t:
            return [t]
    return []


def _normalize_days(value: Any) -> list[str] | str | None:
    if value is None:
        return None
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()] or None
    text = _to_text(value)
    return text


def _to_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text.lower() in ("none", "null", "n/a", "", "undefined", "[business_hours_tbd]"):
        return None
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract v1 account memo from transcript.")
    parser.add_argument("--case-id", required=True, help="Case identifier (e.g. case_001).")
    parser.add_argument("--transcript-path", required=True, help="Transcript file path.")
    parser.add_argument(
        "--source-file",
        help="Original source file name. Defaults to transcript path name.",
    )
    parser.add_argument("--output", help="Optional output path for account memo JSON.")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Skip Ollama and use deterministic local extraction heuristics.",
    )
    parser.add_argument(
        "--require-ollama",
        action="store_true",
        help="Fail if Ollama extraction fails instead of using local fallback.",
    )
    args = parser.parse_args()

    transcript_path = Path(args.transcript_path)
    transcript_text = read_text(transcript_path)
    source_file = args.source_file or transcript_path.name

    memo = extract_memo_from_transcript(
        transcript_text,
        case_id=args.case_id,
        source_file=source_file,
        offline_only=args.offline,
        require_llm=args.require_llm,
    )
    output_path = save_memo(memo, output_path=args.output)

    # Track in task system
    try:
        from task_tracker import track_demo_processing, mark_demo_complete
        task_id = track_demo_processing(memo["account_id"], memo["company_name"])
        mark_demo_complete(task_id, {"memo_path": str(output_path), "agent_spec_path": str(output_path.parent / "agent_spec.json")})
    except Exception:
        pass  # Non-critical

    print(
        json.dumps(
            {
                "status": "success",
                "account_id": memo["account_id"],
                "version": memo["version"],
                "output": str(output_path),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
