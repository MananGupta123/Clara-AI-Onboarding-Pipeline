from __future__ import annotations

import argparse
import json
from pathlib import Path

from utils.file_io import read_text, write_text

SUPPORTED_AUDIO_EXTENSIONS = {".m4a", ".mp4", ".wav", ".mp3", ".aac", ".flac", ".m4v"}


def transcribe_input(input_path: str | Path, *, output_path: str | Path | None = None, model_name: str = "base") -> Path:
    source = Path(input_path)
    if not source.exists():
        raise FileNotFoundError(f"Input file does not exist: {source}")

    if source.suffix.lower() == ".txt":
        transcript_text = read_text(source).strip()
    else:
        if source.suffix.lower() not in SUPPORTED_AUDIO_EXTENSIONS:
            raise ValueError(f"Unsupported input type '{source.suffix}'.")
        transcript_text = _run_whisper(source, model_name=model_name)

    destination = Path(output_path) if output_path else source.with_name("transcript.txt")
    write_text(destination, transcript_text + "\n")
    return destination


def _run_whisper(source: Path, model_name: str) -> str:
    try:
        import whisper  # type: ignore
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "openai-whisper is not installed. Run 'pip install -r requirements.txt' first."
        ) from exc

    model = whisper.load_model(model_name)
    result = model.transcribe(str(source))
    text = str(result.get("text", "")).strip()
    if not text:
        raise RuntimeError("Whisper returned an empty transcript.")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Transcribe audio/video with Whisper.")
    parser.add_argument("input", help="Input audio/video or transcript file.")
    parser.add_argument("--output", help="Output transcript path.")
    parser.add_argument("--model", default="base", help="Whisper model name (base|small|medium).")
    args = parser.parse_args()

    transcript_path = transcribe_input(args.input, output_path=args.output, model_name=args.model)
    payload = {
        "status": "success",
        "transcript_path": str(transcript_path),
        "chars": len(read_text(transcript_path)),
    }
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
