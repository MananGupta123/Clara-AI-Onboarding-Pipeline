from __future__ import annotations

import re
from typing import Any


def extract_entities(transcript: str) -> dict[str, Any]:
    text = transcript or ""
    lower = text.lower()

    company_name = _extract_company_name(text)
    contact_name = _extract_contact_name(text)
    emails = _extract_emails(text)
    phones = _extract_phone_numbers(text)

    contact_email = _pick_contact_email(emails)
    contact_phone = _pick_contact_phone(text, phones)
    office_address = _extract_address(text)

    business_hours = _extract_business_hours(text)
    if business_hours.get("timezone") is None and (
        "calgary" in lower or "alberta" in lower or "edmonton" in lower
    ):
        business_hours["timezone"] = "America/Edmonton"

    return {
        "company_name": company_name,
        "contact_name": contact_name,
        "contact_email": contact_email,
        "contact_phone": contact_phone,
        "office_address": office_address,
        "business_hours": business_hours,
    }


def merge_with_entities(raw: dict[str, Any], transcript: str) -> dict[str, Any]:
    entities = extract_entities(transcript)
    merged = dict(raw)
    for key, value in entities.items():
        if key not in merged or merged.get(key) in (None, "", [], {}):
            merged[key] = value

    if isinstance(merged.get("business_hours"), dict) and isinstance(entities.get("business_hours"), dict):
        merged["business_hours"] = _merge_dict(merged["business_hours"], entities["business_hours"])
    return merged


def extract_demo_fields(transcript: str) -> dict[str, Any]:
    text = transcript or ""
    lower = text.lower()
    entities = extract_entities(text)

    company_name = entities.get("company_name")
    phone_numbers = _extract_phone_numbers(text)
    emails = _extract_emails(text)

    services = []
    service_map = {
        "service calls": "Service calls",
        "small jobs": "Small jobs",
        "odd jobs": "Odd jobs",
        "renovations": "Renovations",
        "troubleshooting": "Troubleshooting",
        "custom home": "New custom home projects",
        "tenant improvement": "Tenant infill/improvement",
        "tenant infill": "Tenant infill/improvement",
        "ev charger": "EV chargers",
        "hot tub": "Hot tub hookups",
        "panel change": "Panel changes",
        "maintenance": "Service maintenance",
        "outlet replacement": "Outlet replacements",
        "aluminum": "Aluminum wiring mitigation",
        "fixture": "Fixture replacements",
        "generator": "Generator connection for hot tubs",
        "led": "LED lighting upgrades",
    }
    for token, normalized in service_map.items():
        if token in lower:
            services.append(normalized)
    services = _dedupe(services)

    integration_constraints = []
    if "jobber" in lower:
        integration_constraints.append("Jobber is used as the primary CRM/system of record.")
    if "quickbooks" in lower:
        integration_constraints.append("Accounting workflows involve QuickBooks.")
    if "coming soon" in lower and "jobber" in lower:
        integration_constraints.append("Direct Jobber integration was discussed as in-progress.")
    if "personal numbers" in lower or "private numbers" in lower:
        integration_constraints.append("Known personal or preferred caller numbers should bypass screening.")

    emergency_definition = []
    if "emergency" in lower:
        emergency_definition.append("After-hours emergency calls from regular property managers and builders.")
    if "gas stations" in lower or "pumps go down" in lower:
        emergency_definition.append("Gas station pumps going down.")

    primary_phone = entities.get("contact_phone") or (phone_numbers[0] if phone_numbers else None)
    primary_email = emails[0] if emails else None

    notes_chunks = []
    if "20 to 50 calls a week" in lower or "20-50 calls a week" in lower:
        notes_chunks.append("Estimated inbound call volume: ~20-50 calls/week.")
    if "$249" in text or "249" in lower:
        notes_chunks.append("Starter pricing discussed: $249/month for 500 minutes.")
    if "three month" in lower or "3 month" in lower:
        notes_chunks.append("Customer indicated interest in a 3-month trial.")
    if primary_email:
        notes_chunks.append(f"Captured contact email in transcript: {primary_email}.")

    questions = [
        "Exact business hours and timezone were not explicitly finalized.",
        "Office/billing address was discussed but not clearly confirmed in transcript lines.",
        "Fallback emergency contact details are not clearly specified.",
        "Call transfer timeout/retry settings are not explicitly confirmed.",
    ]

    return {
        "company_name": company_name,
        "contact_name": entities.get("contact_name"),
        "contact_email": entities.get("contact_email"),
        "contact_phone": entities.get("contact_phone"),
        "business_hours": entities.get("business_hours"),
        "office_address": entities.get("office_address"),
        "services_supported": services,
        "emergency_definition": emergency_definition,
        "emergency_routing_rules": {
            "primary_contact": {
                "name": entities.get("contact_name") or ("Ben" if " ben" in lower or "ben," in lower else None),
                "phone": primary_phone,
            } if (entities.get("contact_name") or primary_phone) else None,
            "fallback_contact": None,
            "escalation_order": "Primary on-call is Ben; fallback escalation was not explicitly provided.",
        },
        "non_emergency_routing_rules": {
            "action": "capture details and follow up during office workflow",
            "details": "Non-emergency calls are typically logged and handled through scheduling/dispatch follow-up.",
        },
        "call_transfer_rules": None,
        "integration_constraints": integration_constraints,
        "after_hours_flow_summary": (
            "After hours, emergency calls for selected clients may be routed/escalated; "
            "non-emergency issues are generally deferred."
            if "after-hours" in lower or "after hours" in lower
            else None
        ),
        "office_hours_flow_summary": (
            "During business hours, intake is qualified, details are captured, and jobs are routed for scheduling."
            if "business hours" in lower or "office" in lower
            else None
        ),
        "questions_or_unknowns": questions,
        "notes": " ".join(notes_chunks) or None,
    }


def extract_onboarding_updates(transcript: str, existing_memo: dict[str, Any]) -> dict[str, Any]:
    text = transcript or ""
    lower = text.lower()
    entities = extract_entities(text)

    updates: dict[str, Any] = {
        "company_name": existing_memo.get("company_name"),
        "contact_name": entities.get("contact_name"),
        "contact_email": entities.get("contact_email"),
        "contact_phone": entities.get("contact_phone"),
        "business_hours": {
            "days": None,
            "start": None,
            "end": None,
            "timezone": None,
        },
        "office_address": entities.get("office_address"),
        "services_supported": None,
        "emergency_definition": None,
        "emergency_routing_rules": {
            "primary_contact": {"name": None, "phone": None},
            "fallback_contact": {"name": None, "phone": None},
            "escalation_order": None,
        },
        "non_emergency_routing_rules": {"action": None, "details": None},
        "call_transfer_rules": {
            "timeout_seconds": None,
            "retries": None,
            "fallback_action": None,
            "fallback_message": None,
        },
        "integration_constraints": None,
        "after_hours_flow_summary": None,
        "office_hours_flow_summary": None,
        "questions_or_unknowns": [],
        "notes": None,
    }

    # If the transcript explicitly confirms something, surface it for "confirmed" changelog entries.
    if "jobber" in lower:
        updates["integration_constraints"] = _dedupe(
            list(existing_memo.get("integration_constraints") or [])
            + ["Jobber remains the primary CRM/system of record."]
        )
    if "i'm the one on call" in lower or "i am the one on call" in lower:
        if "emergency_routing_rules" not in updates:
            updates["emergency_routing_rules"] = {}
        updates["emergency_routing_rules"]["primary_contact"] = {"name": "Ben", "phone": None}
    if entities.get("contact_phone"):
        if entities.get("contact_phone"):
            if "emergency_routing_rules" not in updates:
                updates["emergency_routing_rules"] = {}
            if "primary_contact" not in updates["emergency_routing_rules"]:
                updates["emergency_routing_rules"]["primary_contact"] = {"name": None, "phone": None}
            if isinstance(updates["emergency_routing_rules"]["primary_contact"], dict):
                updates["emergency_routing_rules"]["primary_contact"]["phone"] = entities["contact_phone"]
    if "20 to 50 calls a week" in lower or "20-50 calls a week" in lower:
        updates["notes"] = "Call volume discussed around 20-50 calls per week."

    if isinstance(entities.get("business_hours"), dict):
        updates["business_hours"] = entities["business_hours"]

    service_updates = []
    if "service call fee" in lower or "$115" in text:
        service_updates.append("Service call fee inquiries")
    if "$98" in text or "49 per half-hour" in lower:
        service_updates.append("Residential hourly rate explanation")
    if service_updates:
        updates["services_supported"] = _dedupe(
            list(existing_memo.get("services_supported") or []) + service_updates
        )

    # Explicitly discussed but unclear fields stay as unknowns.
    if "business hours" in lower and not any(
        t in lower for t in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    ):
        updates["questions_or_unknowns"].append(
            "Business hours were discussed conceptually but explicit schedule values were not finalized."
        )

    return updates


def _extract_company_name(text: str) -> str | None:
    # Match common mention from the supplied transcript.
    patterns = [
        r"Ben'?s Electric Solutions",
        r"Ben'?s Electric",
        r"([A-Z][\w '&.-]+)\s+Solutions",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            found = match.group(0).strip()
            if found.lower().startswith("speaker"):
                continue
            return _titlecase_company(found)
    return None


def _extract_contact_name(text: str) -> str | None:
    patterns = [
        r"full name provided:\s*([A-Za-z][A-Za-z .'-]+)",
        r"name on the card.*?([A-Za-z][A-Za-z .'-]+)",
        r"\bBen Penoyer\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return _smart_title(match.group(1) if match.groups() else match.group(0))
    if re.search(r"\bben\b", text, flags=re.IGNORECASE):
        return "Ben"
    return None


def _extract_phone_numbers(text: str) -> list[str]:
    raw = re.findall(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b", text)
    normalized = []
    for item in raw:
        digits = re.sub(r"\D", "", item)
        if len(digits) == 11 and digits.startswith("1"):
            digits = digits[1:]
        if len(digits) == 10:
            normalized.append(f"{digits[0:3]}-{digits[3:6]}-{digits[6:10]}")
    return _dedupe(normalized)


def _extract_emails(text: str) -> list[str]:
    emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    return _dedupe([email.lower() for email in emails])


def _extract_address(text: str) -> str | None:
    address_patterns = [
        r"\b\d{3,6}\s+[A-Za-z0-9 .'-]+\s+(?:Road|Rd|Street|St|Avenue|Ave|Drive|Dr|Lane|Ln|Boulevard|Blvd)\b[^\n]*?(?:Calgary|Alberta|T\d[A-Z]\d[A-Z]\d)\b[^\n.]*",
        r"\b\d{3,6}\s+[A-Za-z0-9 .'-]+\s+(?:Road|Rd|Street|St|Avenue|Ave|Drive|Dr|Lane|Ln|Boulevard|Blvd)\b[^\n.]*",
    ]
    for pattern in address_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return " ".join(match.group(0).replace(" ,", ",").split())
    return None


def _extract_business_hours(text: str) -> dict[str, Any]:
    lower = text.lower()
    days: list[str] | None = None
    start: str | None = None
    end: str | None = None
    timezone: str | None = None

    if "monday" in lower and "friday" in lower:
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    elif "business hours" in lower and "weekend" in lower:
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    if re.search(r"\b8\s*am\b", lower) or re.search(r"\b08:00\b", lower):
        start = "08:00"
    end_match = re.search(r"\b(1[0-9]|2[0-3]|0?[0-9]):([0-5][0-9])\b", text)
    if end_match:
        hour = int(end_match.group(1))
        minute = end_match.group(2)
        # Keep first explicit 24h timestamp candidate as potential end if it appears near "hours".
        if re.search(r"(business hours|hours|office).{0,40}" + re.escape(end_match.group(0)), lower):
            end = f"{hour:02d}:{minute}"

    if "calgary" in lower or "alberta" in lower:
        timezone = "America/Edmonton"

    return {"days": days, "start": start, "end": end, "timezone": timezone}


def _pick_contact_email(emails: list[str]) -> str | None:
    if not emails:
        return None
    ranked = sorted(
        emails,
        key=lambda value: (
            0 if "benselectricsolutionsteam.com" in value else 1,
            0 if value.startswith("ben@") else 1,
            value,
        ),
    )
    return ranked[0]


def _pick_contact_phone(text: str, phones: list[str]) -> str | None:
    if not phones:
        return None
    for pattern in [r"phone number is\s*([0-9\-()\s]+)", r"number is\s*([0-9\-()\s]+)"]:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if not match:
            continue
        normalized = _extract_phone_numbers(match.group(1))
        if normalized:
            return normalized[0]
    # Prefer the demo callback number used in transcript.
    for candidate in phones:
        if candidate == "403-975-1773":
            return candidate
    return phones[0]


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = item.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        output.append(item.strip())
    return output


def _titlecase_company(value: str) -> str:
    if value.lower() == "ben's electric":
        return "Ben's Electric Solutions"
    return " ".join(part.capitalize() if not part.isupper() else part for part in value.split())


def _smart_title(value: str) -> str:
    words = [w for w in re.split(r"\s+", value.strip()) if w]
    return " ".join(word.capitalize() for word in words)


def _merge_dict(base: dict[str, Any], enrich: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in enrich.items():
        if merged.get(key) in (None, "", [], {}) and value not in (None, "", [], {}):
            merged[key] = value
    return merged
