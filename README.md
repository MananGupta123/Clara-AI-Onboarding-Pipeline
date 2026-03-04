# Clara AI Onboarding Pipeline

Zero-cost automation pipeline for converting demo and onboarding call recordings into structured, versioned Retell AI agent configurations.

## Architecture

```
Python-based Pipeline (Zero-Cost)
├─ Whisper (local transcription)
├─ Groq API (free tier: llama-3.3-70b-versatile for LLM extraction)
├─ n8n (optional orchestration via Docker)
└─ SQLite + local file storage

Python scripts
├─ transcribe.py            (audio -> transcript via Whisper)
├─ extract_memo.py          (transcript -> v1 account memo via Groq)
├─ generate_agent_spec.py   (memo -> Retell spec/config)
├─ update_agent.py          (v1 + onboarding -> v2 + changelog)
├─ batch_run.py             (idempotent end-to-end execution)
├─ diff_viewer.py           (v1 vs v2 HTML diff)
└─ generate_changelog_md.py (changelog.json -> changes.md)
```

## Prerequisites

- Python 3.11+
- **Groq API key** (free tier: 30 requests/minute) - [Get one here](https://console.groq.com)
- FFmpeg (for Whisper audio processing)

## Quick Start

1. **Install dependencies:**
```bash
pip install -r requirements.txt
```

2. **Set up Groq API key:**
```bash
cp .env.example .env
# Edit .env and add your GROQ_API_KEY
```

3. **Run the pipeline:**
```bash
python scripts/batch_run.py --pipeline all
```

### Optional: n8n Setup (for visual workflows)

If you want to use n8n orchestration:

```bash
docker compose up -d
# n8n will be available at http://localhost:5678
# Import workflows from workflows/*.json
```

## Dataset Layout

Place input files under:

- `data/demo/case_XXX/` for demo calls
- `data/onboarding/case_XXX/` for onboarding calls

Each case should contain either:

- `transcript.txt`, or
- an audio/video file (`.m4a`, `.mp4`, `.wav`, `.mp3`, etc.)

`case_001` is pre-seeded from the provided assignment assets.

Pipeline input policy in this repo:
- Demo pipeline (`data/demo/...`): uses only `transcript.txt` (provided demo transcript).
- Onboarding pipeline (`data/onboarding/...`): uses onboarding audio and auto-generates/refreshes `transcript.txt` via Whisper before processing.

## Pipeline Commands

- Pipeline A only: `python scripts/batch_run.py --pipeline a`
- Pipeline B only: `python scripts/batch_run.py --pipeline b`
- Full run: `python scripts/batch_run.py --pipeline all`
- Force reprocess: `python scripts/batch_run.py --pipeline all --force`
- Use n8n webhooks: `python scripts/batch_run.py --pipeline all --use-webhooks`
- Require LLM (fail if Groq unavailable): `python scripts/batch_run.py --pipeline all --require-llm`
- Offline mode (rule-based extraction only): `python scripts/batch_run.py --pipeline all --offline`

## n8n Workflows (Optional)

**Note**: n8n is **optional** for this assignment. The Python CLI works standalone and provides full functionality. n8n is included as a bonus for visual workflow orchestration.

### To Use n8n (Optional):

1. Start n8n:
```bash
docker compose up -d
# Access UI at http://localhost:5678
```

2. Import workflows:
   - `workflows/pipeline_a_demo.json` (Demo → v1)
   - `workflows/pipeline_b_onboarding.json` (Onboarding → v2)

3. See [N8N_SETUP_GUIDE.md](N8N_SETUP_GUIDE.md) for detailed setup instructions

Webhook endpoints (when n8n is running):
- `POST http://localhost:5678/webhook/pipeline-a`
- `POST http://localhost:5678/webhook/pipeline-b`

## Outputs

Per-account artifacts are written to:

- `outputs/accounts/<account_id>/v1/account_memo.json`
- `outputs/accounts/<account_id>/v1/agent_spec.json`
- `outputs/accounts/<account_id>/v1/retell_llm_config.json`
- `outputs/accounts/<account_id>/v2/account_memo.json`
- `outputs/accounts/<account_id>/v2/agent_spec.json`
- `outputs/accounts/<account_id>/changelog.json` (machine-readable)
- `outputs/accounts/<account_id>/changes.md` (human-readable diff)

Global summary:

- `changelog/summary.json`
- `tasks.json` (task tracker integration)

SQLite tracking:

- `db/clara.db`

## Validation

Validate outputs against schemas:

```bash
python scripts/validate_schema.py --schema account_memo --input outputs/accounts/<id>/v1/account_memo.json
python scripts/validate_schema.py --schema agent_spec --input outputs/accounts/<id>/v1/agent_spec.json
```

Generate HTML diff:

```bash
python scripts/diff_viewer.py --account-id <id>
```

## Known Limitations

- Groq free tier has rate limits (30 req/min); pipeline includes retry logic with exponential backoff.
- Whisper `base` may mishear proper nouns; use `--whisper-model small` or `medium` for higher accuracy.
- Retell API agent creation is represented as JSON output only (manual upload to Retell dashboard required).
- Assignment provided only 1 demo + 1 onboarding recording; pipeline is designed for 5+5 but tested on available data.

## What's Included

This implementation demonstrates:
- ✅ **Pipeline A**: Demo call → v1 account memo + agent spec
- ✅ **Pipeline B**: Onboarding → v2 updates + changelog
- ✅ **Enhanced Changelog**: v1_value/v2_value format with fields_unchanged, questions_resolved/open
- ✅ **Sensible Defaults**: Call transfer rules (timeout, retries, fallback) auto-populated
- ✅ **Zero-Cost**: Groq free tier + local Whisper
- ✅ **Task Tracker**: JSON-based tracking system
- ✅ **Diff Viewer**: HTML visualization of v1 → v2 changes
- ✅ **Human-Readable Changelog**: Auto-generated changes.md

## Key Features

### 1. Prompt Hygiene
- **Business hours flow**: greeting → purpose → collect info → route/transfer → fallback → close
- **After-hours flow**: greeting → emergency triage → immediate collection → transfer → fallback → close
- Never mentions "function calls" to caller
- Only collects information needed for routing

### 2. Data Quality
- No hallucination: uses `questions_or_unknowns` for missing data
- Sensible defaults for call_transfer_rules and non_emergency_routing_rules
- Schema validation on all outputs
- Retell API-compatible JSON formats

### 3. Versioning & Changelog
Enhanced changelog format includes:
```json
{
  "changes": [{"field": "...", "v1_value": "...", "v2_value": "...", "reason": "..."}],
  "fields_unchanged": ["field1", "field2"],
  "questions_resolved": ["resolved question"],
  "questions_still_open": ["open question"]
}
```

Plus human-readable `changes.md` with diff visualization.

### 4. Automation
- Idempotent: safe to run multiple times
- Batch processing: handles multiple cases
- Task tracking: logs all processing
- Error handling: retries with exponential backoff

## File Structure

```
clara-onboarding-pipeline/
├── scripts/              # Python automation scripts
├── templates/            # Schemas, prompts, and Jinja2 templates
├── workflows/            # n8n workflow exports (optional)
├── data/                 # Input: demo and onboarding recordings
├── outputs/accounts/     # Generated: v1, v2, changelog, changes.md
├── db/                   # SQLite tracking database
└── README.md             # This file
```

See [N8N_SETUP_GUIDE.md](N8N_SETUP_GUIDE.md) for optional n8n orchestration.

## Testing & Verification

Run the complete pipeline:
```bash
python scripts/batch_run.py --pipeline all
```

Verify sensible defaults are applied:
```bash
cat outputs/accounts/ben-s-electric-solutions/v1/account_memo.json | jq .call_transfer_rules
```

Expected output:
```json
{
  "timeout_seconds": 30,
  "retries": 1,
  "fallback_action": "Collect caller information and assure callback within 2 hours"
}
```

Check enhanced changelog format:
```bash
cat outputs/accounts/ben-s-electric-solutions/changelog.json | jq '{
  changes: .changes | length,
  fields_unchanged: .fields_unchanged | length,
  questions_open: .questions_still_open | length
}'
```

Expected: 11 changes, 15 fields unchanged, 2 questions still open.

## Troubleshooting

**"No module named 'whisper'"**
```bash
pip install openai-whisper
```

**"GROQ_API_KEY not found"**
Make sure `.env` file exists with:
```
GROQ_API_KEY=gsk_your_key_here
```

**"Rate limit exceeded"**
Groq free tier: 30 req/min. Pipeline includes automatic retry with exponential backoff.

**"Transcription failed"**
Install FFmpeg:
- Windows: https://ffmpeg.org/download.html
- Mac: `brew install ffmpeg`
- Linux: `apt install ffmpeg`

## With Production Access

Potential improvements with production resources:
- Live Retell API integration for agent create/update
- ServiceTrade CRM/webhook integration
- Production LLM (GPT-4o or Claude) for higher extraction accuracy
- Real-time monitoring dashboard
- Automated testing suite
