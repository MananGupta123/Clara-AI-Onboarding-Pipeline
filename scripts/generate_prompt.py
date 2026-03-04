from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from utils.file_io import read_json, write_text

ROOT_DIR = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = ROOT_DIR / "templates"


def render_system_prompt(
    memo: dict[str, Any],
    *,
    template_path: str | Path = TEMPLATES_DIR / "agent_system_prompt.jinja2",
) -> str:
    template_file = Path(template_path)
    env = Environment(
        loader=FileSystemLoader(str(template_file.parent)),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    template = env.get_template(template_file.name)
    return template.render(**memo).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Render agent system prompt from account memo.")
    parser.add_argument("--memo", required=True, help="Path to account_memo.json")
    parser.add_argument("--output", help="Optional output file for rendered prompt")
    args = parser.parse_args()

    memo = read_json(args.memo)
    prompt = render_system_prompt(memo)

    if args.output:
        write_text(args.output, prompt + "\n")
        print(args.output)
    else:
        print(prompt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
