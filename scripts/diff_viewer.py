from __future__ import annotations

import argparse
import difflib
import html
from pathlib import Path

from utils.file_io import read_json, write_text

ROOT_DIR = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = ROOT_DIR / "outputs" / "accounts"


def build_diff_page(account_id: str) -> str:
    account_dir = OUTPUTS_DIR / account_id
    v1_memo = read_json(account_dir / "v1" / "account_memo.json")
    v2_memo = read_json(account_dir / "v2" / "account_memo.json")
    v1_spec = read_json(account_dir / "v1" / "agent_spec.json")
    v2_spec = read_json(account_dir / "v2" / "agent_spec.json")
    changelog_path = account_dir / "changelog.json"
    changelog_data = read_json(changelog_path) if changelog_path.exists() else {}

    # Handle both old format (list) and new format (dict with 'changes' key)
    if isinstance(changelog_data, list):
        changelog_entries = changelog_data
    else:
        changelog_entries = changelog_data.get("changes", [])

    prompt_diff = difflib.HtmlDiff(wrapcolumn=100).make_table(
        v1_spec.get("system_prompt", "").splitlines(),
        v2_spec.get("system_prompt", "").splitlines(),
        fromdesc="v1 system_prompt",
        todesc="v2 system_prompt",
        context=True,
    )

    def format_change_type(entry: dict) -> str:
        """Determine change type from v1/v2 values."""
        v1 = entry.get("v1_value") or entry.get("old_value")
        v2 = entry.get("v2_value") or entry.get("new_value")
        if v1 == v2:
            return "confirmed"
        elif v1 is None or v1 == [] or v1 == "":
            return "added"
        elif v2 is None or v2 == [] or v2 == "":
            return "removed"
        else:
            return "modified"

    changelog_rows = "\n".join(
        [
            (
                f"<tr class='{format_change_type(item)}'>"
                f"<td>{html.escape(item.get('field', ''))}</td>"
                f"<td>{html.escape(format_change_type(item))}</td>"
                f"<td>{html.escape(str(item.get('v1_value') or item.get('old_value', '')))}</td>"
                f"<td>{html.escape(str(item.get('v2_value') or item.get('new_value', '')))}</td>"
                "</tr>"
            )
            for item in changelog_entries
        ]
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Clara Diff - {html.escape(account_id)}</title>
  <style>
    body {{
      font-family: "Segoe UI", Tahoma, sans-serif;
      margin: 24px;
      color: #222;
      background: linear-gradient(120deg, #f6fbff, #f4fff9);
    }}
    h1, h2 {{ margin: 0 0 12px; }}
    section {{
      background: #fff;
      border: 1px solid #dce6ef;
      border-radius: 12px;
      padding: 16px;
      margin-bottom: 16px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.04);
    }}
    table {{
      border-collapse: collapse;
      width: 100%;
      font-size: 14px;
    }}
    th, td {{
      border: 1px solid #d7e0e8;
      padding: 8px;
      vertical-align: top;
    }}
    th {{
      background: #f0f6fa;
      text-align: left;
    }}
    .added {{ background: #ebfff0; }}
    .modified {{ background: #fff8de; }}
    .removed {{ background: #ffecec; }}
    .json {{
      white-space: pre-wrap;
      background: #f7fbff;
      border: 1px dashed #bfd3e4;
      border-radius: 8px;
      padding: 12px;
      font-size: 13px;
    }}
  </style>
</head>
<body>
  <h1>Account Diff: {html.escape(account_id)}</h1>

  <section>
    <h2>Changelog Summary</h2>
    <p><strong>Updated:</strong> {html.escape(str(changelog_data.get('changed_at', 'N/A')))}</p>
    <p><strong>Changes:</strong> {len(changelog_entries)}</p>
    <p><strong>Fields Unchanged:</strong> {len(changelog_data.get('fields_unchanged', []))}</p>
    <p><strong>Questions Resolved:</strong> {len(changelog_data.get('questions_resolved', []))}</p>
    <p><strong>Questions Still Open:</strong> {len(changelog_data.get('questions_still_open', []))}</p>
  </section>

  <section>
    <h2>Changes</h2>
    <table>
      <thead>
        <tr><th>Field</th><th>Type</th><th>v1 Value</th><th>v2 Value</th></tr>
      </thead>
      <tbody>
        {changelog_rows or '<tr><td colspan="4">No changes found.</td></tr>'}
      </tbody>
    </table>
  </section>

  <section>
    <h2>Memo Snapshot</h2>
    <div class="json"><strong>v1</strong>\n{html.escape(str(v1_memo))}</div>
    <br />
    <div class="json"><strong>v2</strong>\n{html.escape(str(v2_memo))}</div>
  </section>

  <section>
    <h2>System Prompt Diff</h2>
    {prompt_diff}
  </section>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate HTML diff view for v1 vs v2 outputs.")
    parser.add_argument("--account-id", required=True, help="Account identifier to render.")
    parser.add_argument("--output", help="Output HTML path. Defaults to outputs/accounts/<id>/diff.html")
    args = parser.parse_args()

    html_page = build_diff_page(args.account_id)
    output_path = Path(args.output) if args.output else OUTPUTS_DIR / args.account_id / "diff.html"
    write_text(output_path, html_page)
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
