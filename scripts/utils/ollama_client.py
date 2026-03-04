from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import requests


class OllamaClientError(RuntimeError):
    """Raised when Ollama requests fail or return invalid payloads."""


@dataclass
class OllamaConfig:
    base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    model: str = os.getenv("OLLAMA_MODEL", "mistral")
    timeout_seconds: int = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))


class OllamaClient:
    def __init__(self, config: OllamaConfig | None = None) -> None:
        self.config = config or OllamaConfig()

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
        payload: dict[str, Any] = {
            "model": model or self.config.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": num_predict,
            },
        }
        if format_json:
            payload["format"] = "json"

        endpoint = f"{self.config.base_url.rstrip('/')}/api/generate"
        last_error: Exception | None = None

        for _ in range(max(1, retries + 1)):
            try:
                response = requests.post(
                    endpoint,
                    json=payload,
                    timeout=self.config.timeout_seconds,
                )
                response.raise_for_status()
                data = response.json()
                if "response" not in data:
                    raise OllamaClientError("Ollama response did not include 'response' field.")
                return str(data["response"]).strip()
            except Exception as exc:  # noqa: BLE001 - preserve exact HTTP/JSON errors
                last_error = exc

        raise OllamaClientError(f"Ollama generation failed after retries: {last_error}") from last_error

    @staticmethod
    def parse_json_response(text: str) -> dict[str, Any]:
        candidate = text.strip()
        if candidate.startswith("```"):
            candidate = candidate.strip("`")
            if candidate.startswith("json"):
                candidate = candidate[4:].strip()

        try:
            parsed = json.loads(candidate)
            if not isinstance(parsed, dict):
                raise OllamaClientError("Expected JSON object response from Ollama.")
            return parsed
        except json.JSONDecodeError:
            start = candidate.find("{")
            end = candidate.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise OllamaClientError("Could not locate JSON object in Ollama response.")
            try:
                parsed = json.loads(candidate[start : end + 1])
                if not isinstance(parsed, dict):
                    raise OllamaClientError("Expected JSON object response from Ollama.")
                return parsed
            except json.JSONDecodeError as exc:
                raise OllamaClientError(f"Invalid JSON returned by Ollama: {exc}") from exc
