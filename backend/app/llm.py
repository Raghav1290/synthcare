"""
llm.py — Ollama REST API client.

Design: we talk to Ollama via its /api/generate endpoint (non-streaming, simple).
deepseek-r1 wraps reasoning in <think>...</think> before the final answer —
we strip that block so callers always get clean output.
"""

import json
import re

import requests
from flask import current_app

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _strip_think(text: str) -> str:
    """Remove <think>…</think> reasoning blocks emitted by DeepSeek-R1."""
    return _THINK_RE.sub("", text).strip()


def generate(prompt: str, system: str = "", temperature: float = 0.2) -> str:
    """
    Call Ollama /api/generate and return the cleaned response text.
    Raises RuntimeError if the server is unreachable or returns an error.
    """
    base = current_app.config["OLLAMA_BASE_URL"].rstrip("/")
    model = current_app.config["OLLAMA_MODEL"]

    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if system:
        payload["system"] = system

    try:
        r = requests.post(f"{base}/api/generate", json=payload, timeout=300)
        r.raise_for_status()
    except requests.exceptions.ConnectionError:
        raise RuntimeError(f"Ollama not reachable at {base}. " "Start it with: ollama serve")
    except requests.HTTPError as exc:
        raise RuntimeError(f"Ollama error {exc.response.status_code}: {exc.response.text[:200]}")

    raw = r.json().get("response", "")
    return _strip_think(raw)


def extract_json(text: str) -> dict | list:
    """
    Parse JSON from LLM output, handling markdown code fences and
    double-brace artefacts some reasoning models produce.
    Raises ValueError if no valid JSON is found.
    """
    # Try a JSON code block first
    fence = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL)
    if fence:
        candidate = fence.group(1)
    else:
        bare = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
        if not bare:
            raise ValueError(f"No JSON found in LLM output: {text[:200]!r}")
        candidate = bare.group(1)

    # First attempt: parse as-is
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass

    # Fallback: some reasoning models echo {{ }} from prompt examples
    cleaned = candidate.replace("{{", "{").replace("}}", "}")
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    raise ValueError(f"Could not parse JSON from LLM output: {candidate[:200]!r}")
