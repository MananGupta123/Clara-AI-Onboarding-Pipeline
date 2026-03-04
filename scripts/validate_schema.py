from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from jsonschema import ValidationError, validate

from utils.file_io import read_json

ROOT_DIR = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = ROOT_DIR / "templates"
SCHEMA_ALIASES = {
    "account_memo": TEMPLATES_DIR / "account_memo_schema.json",
    "agent_spec": TEMPLATES_DIR / "agent_spec_schema.json",
}


def resolve_schema(schema: str | Path) -> Path:
    candidate = SCHEMA_ALIASES.get(str(schema), Path(schema))
    if not candidate.is_absolute():
        candidate = ROOT_DIR / candidate
    return candidate


def validate_data(payload: dict[str, Any], schema: str | Path) -> None:
    schema_path = resolve_schema(schema)
    schema_obj = read_json(schema_path)
    validate(instance=payload, schema=schema_obj)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate JSON file against schema.")
    parser.add_argument("--schema", required=True, help="Schema alias (account_memo|agent_spec) or path.")
    parser.add_argument("--input", required=True, help="JSON file to validate.")
    args = parser.parse_args()

    payload = read_json(args.input)
    try:
        validate_data(payload, args.schema)
    except ValidationError as exc:
        print(f"INVALID: {exc.message}")
        return 1

    print("VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
