from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from generate_prompt import render_system_prompt
from validate_schema import validate_data
from utils.file_io import read_json, utc_now_iso, write_json

ROOT_DIR = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = ROOT_DIR / "outputs" / "accounts"


def build_agent_artifacts(memo: dict[str, Any]) -> dict[str, Any]:
    memo_for_prompt = _normalize_prompt_inputs(memo)
    system_prompt = render_system_prompt(memo_for_prompt)
    company_name = memo["company_name"]
    begin_message = f"Thank you for calling {company_name}. This is Clara, how can I help you today?"
    timezone = _extract_timezone(memo)
    business_hours_text = _format_business_hours(memo.get("business_hours"))

    transfer_rules = memo.get("call_transfer_rules") or {}
    timeout_seconds = int(transfer_rules.get("timeout_seconds") or 60)
    retries = int(transfer_rules.get("retries") or 1)
    fallback_message = transfer_rules.get("fallback_message") or transfer_rules.get("fallback_action") or (
        "I was not able to reach anyone right now. I have your details and someone will call you back shortly."
    )

    emergency_rules = memo.get("emergency_routing_rules") or {}
    if isinstance(emergency_rules, dict):
        primary_contact = emergency_rules.get("primary_contact") or {}
        if isinstance(primary_contact, dict):
            emergency_contact = primary_contact.get("phone")
        else:
            emergency_contact = None

    tools = [
        {
            "type": "end_call",
            "name": "end_call",
            "description": "End the call once the flow is complete.",
        },
        {
            "type": "transfer_call",
            "name": "transfer_emergency",
            "description": "Transfer emergency callers to on-call contact.",
            "destination_number": emergency_contact,
        },
    ]

    call_transfer_protocol = {
        "method": "warm_transfer",
        "timeout_seconds": timeout_seconds,
        "announce_transfer": True,
        "transfer_announcement": "Please hold while I connect you with our on-call technician.",
    }
    fallback_protocol = {
        "on_transfer_fail": "apologize_and_collect",
        "script": fallback_message,
    }

    retell_llm_config = {
        "model": "gpt-4o",
        "begin_message": begin_message,
        "general_prompt": system_prompt,
        "general_tools": tools,
        "states": [
            {"name": "greeting"},
            {"name": "emergency_triage"},
            {"name": "info_collection"},
            {"name": "transfer"},
            {"name": "closing"},
        ],
        "starting_state": "greeting",
    }

    retell_agent_config = {
        "agent_name": f"Clara - {company_name}",
        "voice_id": "retell-Cimo",
        "language": "en-US",
        "begin_message": begin_message,
        "response_engine": {"type": "retell-llm", "config": retell_llm_config},
    }

    agent_spec: dict[str, Any] = {
        "account_id": memo["account_id"],
        "agent_name": f"Clara - {company_name}",
        "version": memo["version"],
        "created_at": memo.get("updated_at") or memo.get("created_at") or utc_now_iso(),
        "voice_id": "retell-Cimo",
        "voice_style": "professional, calm, friendly",
        "language": "en-US",
        "timezone": timezone,
        "business_hours": business_hours_text,
        "begin_message": begin_message,
        "system_prompt": system_prompt,
        "key_variables": {
            "company_name": company_name,
            "timezone": timezone,
            "business_hours_human_readable": business_hours_text,
            "emergency_contacts": _to_emergency_contact_list(memo.get("emergency_routing_rules")),
            "office_address": memo.get("office_address"),
            "timezone": timezone,
        },
        "tools": tools,
        "call_transfer_protocol": call_transfer_protocol,
        "fallback_protocol": fallback_protocol,
        "tool_invocation_placeholders": ["transfer_call", "log_call_details", "send_dispatch_notification"],
        "notes": memo.get("notes"),
        "retell_agent_config": retell_agent_config,
        "retell_llm_config": retell_llm_config,
    }

    validate_data(agent_spec, "agent_spec")
    return agent_spec


def _normalize_prompt_inputs(memo: dict[str, Any]) -> dict[str, Any]:
    normalized = deepcopy(memo)
    bh = normalized.get("business_hours")
    if isinstance(bh, dict):
        if not any(bh.get(key) for key in ["days", "start", "end", "timezone"]):
            normalized["business_hours"] = None
    else:
        normalized["business_hours"] = None
    # Always inject the human-readable string so StrictUndefined doesn't throw
    normalized["business_hours_human_readable"] = _format_business_hours(memo.get("business_hours"))
    return normalized


def _format_business_hours(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    days = value.get("days")
    start = value.get("start")
    end = value.get("end")
    if isinstance(days, list):
        day_text = ", ".join(days)
    else:
        day_text = str(days) if days else None
    if day_text and start and end:
        return f"{day_text}, {start}-{end}"
    if day_text and start:
        return f"{day_text}, starts {start}"
    if day_text:
        return day_text
    return None


def _extract_timezone(memo: dict[str, Any]) -> str | None:
    business_hours = memo.get("business_hours")
    if isinstance(business_hours, dict):
        tz = business_hours.get("timezone")
        if tz:
            return str(tz)
    if isinstance(memo.get("office_address"), str):
        lower = memo["office_address"].lower()
        if "alberta" in lower or "calgary" in lower:
            return "America/Edmonton"
    return None


def _to_emergency_contact_list(value: Any) -> list[dict[str, Any]]:
    contacts: list[dict[str, Any]] = []
    if not isinstance(value, dict):
        return contacts
    primary = value.get("primary_contact")
    if isinstance(primary, dict):
        contacts.append(
            {
                "name": primary.get("name"),
                "phone": primary.get("phone"),
                "role": "primary",
            }
        )
    fallback = value.get("fallback_contact")
    if isinstance(fallback, dict):
        contacts.append(
            {
                "name": fallback.get("name"),
                "phone": fallback.get("phone"),
                "role": "fallback",
            }
        )
    return contacts


def save_agent_artifacts(agent_spec: dict[str, Any], *, output_dir: str | Path | None = None) -> Path:
    account_id = agent_spec["account_id"]
    version = agent_spec["version"]
    base_dir = Path(output_dir) if output_dir else OUTPUTS_DIR / account_id / version

    write_json(base_dir / "agent_spec.json", agent_spec)
    write_json(base_dir / "retell_agent_config.json", agent_spec["retell_agent_config"])
    write_json(base_dir / "retell_llm_config.json", agent_spec["retell_llm_config"])
    return base_dir


def generate_from_memo_path(memo_path: str | Path, *, output_dir: str | Path | None = None) -> tuple[dict[str, Any], Path]:
    memo = read_json(memo_path)
    agent_spec = build_agent_artifacts(memo)
    base_dir = save_agent_artifacts(agent_spec, output_dir=output_dir)
    return agent_spec, base_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate agent spec and Retell config from account memo.")
    parser.add_argument("--memo", required=True, help="Path to account_memo.json")
    parser.add_argument("--output-dir", help="Optional output directory")
    args = parser.parse_args()

    agent_spec, output_dir = generate_from_memo_path(args.memo, output_dir=args.output_dir)
    print(
        json.dumps(
            {
                "status": "success",
                "account_id": agent_spec["account_id"],
                "version": agent_spec["version"],
                "output_dir": str(output_dir),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
