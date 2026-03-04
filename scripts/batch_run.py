from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import requests

from extract_memo import extract_memo_from_transcript, save_memo
from generate_agent_spec import build_agent_artifacts, save_agent_artifacts
from transcribe import SUPPORTED_AUDIO_EXTENSIONS, transcribe_input
from update_agent import process_onboarding_update
from utils.db import init_db, log_processing_end, log_processing_start, upsert_account
from utils.file_io import read_text, write_json, write_text

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
OUTPUTS_DIR = ROOT_DIR / "outputs" / "accounts"
SUMMARY_PATH = ROOT_DIR / "changelog" / "summary.json"


def run_batch(
    *,
    pipeline: str,
    force: bool,
    db_path: Path,
    whisper_model: str,
    case_id: str | None,
    use_webhooks: bool,
    n8n_base_url: str,
    require_llm: bool = False,
    offline_only: bool = False,
) -> dict[str, Any]:
    init_db(db_path)
    summary: dict[str, Any] = {
        "pipeline": pipeline,
        "force": force,
        "total_demo_processed": 0,
        "total_onboarding_processed": 0,
        "errors": [],
        "accounts": [],
    }

    if pipeline in {"a", "all"}:
        demo_dir = DATA_DIR / "demo"
        for demo_case in _iter_cases(demo_dir, case_id):
            try:
                result = _process_demo_case(
                    demo_case,
                    force=force,
                    db_path=db_path,
                    whisper_model=whisper_model,
                    use_webhooks=use_webhooks,
                    n8n_base_url=n8n_base_url,
                    require_llm=require_llm,
                    offline_only=offline_only,
                )
                if result.get("status") == "processed":
                    summary["total_demo_processed"] += 1
                summary["accounts"].append(result)
            except Exception as exc:  # noqa: BLE001
                summary["errors"].append({"case_id": demo_case.name, "pipeline": "A", "error": str(exc)})

    if pipeline in {"b", "all"}:
        onboarding_dir = DATA_DIR / "onboarding"
        for onboarding_case in _iter_cases(onboarding_dir, case_id):
            try:
                result = _process_onboarding_case(
                    onboarding_case,
                    force=force,
                    db_path=db_path,
                    whisper_model=whisper_model,
                    use_webhooks=use_webhooks,
                    n8n_base_url=n8n_base_url,
                    require_llm=require_llm,
                    offline_only=offline_only,
                )
                if result.get("status") == "processed":
                    summary["total_onboarding_processed"] += 1
                summary["accounts"].append(result)
            except Exception as exc:  # noqa: BLE001
                summary["errors"].append({"case_id": onboarding_case.name, "pipeline": "B", "error": str(exc)})

    write_json(SUMMARY_PATH, summary)
    return summary


def _process_demo_case(
    case_dir: Path,
    *,
    force: bool,
    db_path: Path,
    whisper_model: str,
    use_webhooks: bool,
    n8n_base_url: str,
    require_llm: bool = False,
    offline_only: bool = False,
) -> dict[str, Any]:
    case_id = case_dir.name
    mapped_account = _read_case_account_id(case_dir)
    if mapped_account:
        v1_memo_path = OUTPUTS_DIR / mapped_account / "v1" / "account_memo.json"
        if v1_memo_path.exists() and not force:
            return {"pipeline": "A", "case_id": case_id, "account_id": mapped_account, "status": "skipped"}

    transcript_path = _require_demo_transcript(case_dir)

    if use_webhooks:
        payload = {
            "case_id": case_id,
            "audio_path": str(_first_audio(case_dir)) if _first_audio(case_dir) else None,
            "transcript_path": str(transcript_path),
        }
        response = _post_with_retry(f"{n8n_base_url.rstrip('/')}/webhook/pipeline-a", payload)
        return {"pipeline": "A", "case_id": case_id, "status": "processed", "webhook_response": response}

    transcript_text = read_text(transcript_path)
    # Track original audio file if it exists, otherwise use transcript name
    audio_file = _first_audio(case_dir)
    source_file = audio_file.name if audio_file else transcript_path.name
    memo = extract_memo_from_transcript(
        transcript_text,
        case_id=case_id,
        source_file=source_file,
        require_llm=require_llm,
        offline_only=offline_only,
    )
    account_id = memo["account_id"]

    log_id = log_processing_start(
        account_id,
        pipeline="A",
        version="v1",
        source_file=source_file,
        db_path=db_path,
    )
    try:
        memo_path = save_memo(memo)
        agent_spec = build_agent_artifacts(memo)
        save_agent_artifacts(agent_spec)

        upsert_account(
            account_id,
            memo["company_name"],
            current_version="v1",
            status="demo_processed",
            db_path=db_path,
        )
        write_text(case_dir / "account_id.txt", account_id + "\n")
        write_text(OUTPUTS_DIR / account_id / "case_id.txt", case_id + "\n")

        log_processing_end(log_id, status="completed", db_path=db_path)
    except Exception as exc:  # noqa: BLE001
        log_processing_end(log_id, status="failed", error_message=str(exc), db_path=db_path)
        raise

    return {
        "pipeline": "A",
        "case_id": case_id,
        "account_id": account_id,
        "status": "processed",
        "memo_path": str(memo_path),
    }


def _process_onboarding_case(
    case_dir: Path,
    *,
    force: bool,
    db_path: Path,
    whisper_model: str,
    use_webhooks: bool,
    n8n_base_url: str,
    require_llm: bool = False,
    offline_only: bool = False,
) -> dict[str, Any]:
    case_id = case_dir.name
    account_id = _resolve_onboarding_account_id(case_dir)
    if not account_id:
        raise RuntimeError(f"Could not map onboarding case '{case_id}' to an account_id.")

    v2_memo_path = OUTPUTS_DIR / account_id / "v2" / "account_memo.json"
    if v2_memo_path.exists() and not force:
        return {"pipeline": "B", "case_id": case_id, "account_id": account_id, "status": "skipped"}

    transcript_path = _transcribe_onboarding_audio(case_dir, whisper_model=whisper_model)
    # Track original audio file if it exists, otherwise use transcript name
    audio_file = _first_audio(case_dir)
    source_file = audio_file.name if audio_file else transcript_path.name

    if use_webhooks:
        payload = {
            "case_id": case_id,
            "account_id": account_id,
            "audio_path": str(_first_audio(case_dir)) if _first_audio(case_dir) else None,
            "transcript_path": str(transcript_path),
        }
        response = _post_with_retry(f"{n8n_base_url.rstrip('/')}/webhook/pipeline-b", payload)
        return {
            "pipeline": "B",
            "case_id": case_id,
            "account_id": account_id,
            "status": "processed",
            "webhook_response": response,
        }

    log_id = log_processing_start(
        account_id,
        pipeline="B",
        version="v2",
        source_file=source_file,
        db_path=db_path,
    )
    try:
        result = process_onboarding_update(
            account_id=account_id,
            transcript_path=transcript_path,
            source_file=source_file,
            db_path=db_path,
            require_llm=require_llm,
            offline_only=offline_only,
        )
        log_processing_end(log_id, status="completed", db_path=db_path)
    except Exception as exc:  # noqa: BLE001
        log_processing_end(log_id, status="failed", error_message=str(exc), db_path=db_path)
        raise

    return {"pipeline": "B", "case_id": case_id, "account_id": account_id, "status": "processed", **result}


def _iter_cases(base_dir: Path, specific_case_id: str | None) -> list[Path]:
    if not base_dir.exists():
        return []
    cases = [path for path in base_dir.iterdir() if path.is_dir()]
    if specific_case_id:
        cases = [path for path in cases if path.name == specific_case_id]
    return sorted(cases)


def _require_demo_transcript(case_dir: Path) -> Path:
    transcript_path = case_dir / "transcript.txt"
    if not transcript_path.exists():
        raise FileNotFoundError(
            f"Demo transcript is required for {case_dir}. "
            "Place the provided demo call transcript at data/demo/<case_id>/transcript.txt."
        )
    return transcript_path


def _transcribe_onboarding_audio(case_dir: Path, *, whisper_model: str) -> Path:
    transcript_path = case_dir / "transcript.txt"
    if transcript_path.exists():
        return transcript_path  # already transcribed, skip Whisper

    audio_path = _first_audio(case_dir)
    if not audio_path:
        raise FileNotFoundError(
            f"Onboarding audio is required for {case_dir}. "
            "Place onboarding recording at data/onboarding/<case_id>/audio.<ext>."
        )
    return transcribe_input(audio_path, output_path=transcript_path, model_name=whisper_model)


def _first_audio(case_dir: Path) -> Path | None:
    for child in sorted(case_dir.iterdir()):
        if child.is_file() and child.suffix.lower() in SUPPORTED_AUDIO_EXTENSIONS:
            return child
    return None


def _resolve_onboarding_account_id(case_dir: Path) -> str | None:
    explicit = _read_case_account_id(case_dir)
    if explicit:
        return explicit

    case_id = case_dir.name
    for account_path in OUTPUTS_DIR.iterdir() if OUTPUTS_DIR.exists() else []:
        marker = account_path / "case_id.txt"
        if marker.exists() and read_text(marker).strip() == case_id:
            return account_path.name

    account_dirs = [path for path in OUTPUTS_DIR.iterdir() if path.is_dir()] if OUTPUTS_DIR.exists() else []
    if len(account_dirs) == 1:
        return account_dirs[0].name
    return None


def _read_case_account_id(case_dir: Path) -> str | None:
    marker = case_dir / "account_id.txt"
    if marker.exists():
        value = read_text(marker).strip()
        return value or None
    return None


def _post_with_retry(url: str, payload: dict[str, Any], retries: int = 3) -> dict[str, Any]:
    wait_seconds = 1.0
    last_error: Exception | None = None
    for _ in range(retries):
        try:
            response = requests.post(url, json=payload, timeout=60)
            response.raise_for_status()
            return response.json() if response.text else {"status": "ok"}
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            time.sleep(wait_seconds)
            wait_seconds *= 2
    raise RuntimeError(f"Webhook call failed for {url}: {last_error}") from last_error


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Clara onboarding pipelines in batch.")
    parser.add_argument("--pipeline", choices=["a", "b", "all"], default="all")
    parser.add_argument("--force", action="store_true", help="Reprocess even if outputs already exist.")
    parser.add_argument("--case-id", help="Optional single case id to process.")
    parser.add_argument("--whisper-model", default=os.getenv("WHISPER_MODEL", "base"))
    parser.add_argument("--db-path", default=str(ROOT_DIR / "db" / "clara.db"))
    parser.add_argument("--use-webhooks", action="store_true", help="Trigger n8n webhooks instead of local scripts.")
    parser.add_argument("--n8n-base-url", default=os.getenv("N8N_BASE_URL", "http://localhost:5678"))
    parser.add_argument(
        "--require-llm",
        action="store_true",
        help="Fail if Groq API is unavailable; do not use local heuristic fallback.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Skip Groq and use the deterministic heuristic local pipeline.",
    )
    args = parser.parse_args()

    summary = run_batch(
        pipeline=args.pipeline,
        force=args.force,
        db_path=Path(args.db_path),
        whisper_model=args.whisper_model,
        case_id=args.case_id,
        use_webhooks=args.use_webhooks,
        n8n_base_url=args.n8n_base_url,
        require_llm=args.require_llm,
        offline_only=args.offline,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
