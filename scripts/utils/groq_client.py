from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

# Load .env from project root so GROQ_API_KEY is available
load_dotenv(Path(__file__).resolve().parents[2] / ".env")



class GroqClientError(RuntimeError):
    """Raised when Groq API requests fail or return invalid payloads."""


@dataclass
class GroqConfig:
    api_key: str = os.getenv("GROQ_API_KEY", "")
    model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    timeout_seconds: int = int(os.getenv("GROQ_TIMEOUT_SECONDS", "60"))
    base_url: str = "https://api.groq.com/openai/v1"


class GroqClient:
    """Thin Groq API client with the same interface as OllamaClient."""

    def __init__(self, config: GroqConfig | None = None) -> None:
        self.config = config or GroqConfig()
        if not self.config.api_key:
            raise GroqClientError(
                "GROQ_API_KEY is not set. Add it to your .env file.\n"
                "Get a free key at https://console.groq.com"
            )

    def generate(
        self,
        prompt: str,
        *,
        model: str | None = None,
        temperature: float = 0.1,
        num_predict: int = 4096,
        format_json: bool = False,
        retries: int = 1,
    ) -> str:
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a precise data extraction assistant. "
                    "Always respond with a single valid JSON object only — no markdown, no prose, no code fences."
                    if format_json
                    else "You are a helpful assistant."
                ),
            },
            {"role": "user", "content": prompt},
        ]

        payload: dict[str, Any] = {
            "model": model or self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": num_predict,
        }
        if format_json:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

        endpoint = f"{self.config.base_url}/chat/completions"
        last_error: Exception | None = None

        for _ in range(max(1, retries + 1)):
            try:
                response = requests.post(
                    endpoint,
                    json=payload,
                    headers=headers,
                    timeout=self.config.timeout_seconds,
                )
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                return str(content).strip()
            except Exception as exc:  # noqa: BLE001
                last_error = exc

        raise GroqClientError(f"Groq generation failed after retries: {last_error}") from last_error

    @staticmethod
    def parse_json_response(text: str) -> dict[str, Any]:
        """Parse a JSON object from the model response. Same interface as OllamaClient."""
        candidate = text.strip()
        # Strip markdown code fences if present
        if candidate.startswith("```"):
            candidate = candidate.strip("`")
            if candidate.startswith("json"):
                candidate = candidate[4:].strip()

        try:
            parsed = json.loads(candidate)
            if not isinstance(parsed, dict):
                raise GroqClientError("Expected JSON object response from Groq.")
            return parsed
        except json.JSONDecodeError:
            start = candidate.find("{")
            end = candidate.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise GroqClientError("Could not locate JSON object in Groq response.")
            try:
                parsed = json.loads(candidate[start : end + 1])
                if not isinstance(parsed, dict):
                    raise GroqClientError("Expected JSON object response from Groq.")
                return parsed
            except json.JSONDecodeError as exc:
                raise GroqClientError(f"Invalid JSON returned by Groq: {exc}") from exc
