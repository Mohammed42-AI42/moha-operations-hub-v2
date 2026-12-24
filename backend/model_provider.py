# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

"""Replaceable model layer. The model only proposes; app.py authorizes and writes.

MOHA_AI_PROVIDER: none | local | openai
local = any OpenAI-compatible server (Ollama, vLLM, llama.cpp).
"""
import json
import logging
import os
import urllib.request

log = logging.getLogger("moha.ai")


def _settings():
    provider = os.environ.get("MOHA_AI_PROVIDER", "").strip().lower()
    key = os.environ.get("OPENAI_API_KEY", "")
    provider = provider or ("openai" if key else "none")
    if provider == "local":
        return (os.environ.get("MOHA_AI_BASE_URL", "http://127.0.0.1:11434/v1"),
                os.environ.get("MOHA_AI_MODEL", ""), "")
    if provider == "openai" and key:
        return ("https://api.openai.com/v1", os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"), key)
    return None


def propose(instructions, payload):
    """Return the model's JSON object, or None so the caller uses its rules."""
    settings = _settings()
    if not settings:
        return None
    base, model, key = settings
    body = {"model": model, "temperature": 0.1, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]}
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    try:
        req = urllib.request.Request(base.rstrip("/") + "/chat/completions",
                                     json.dumps(body).encode(), headers)
        with urllib.request.urlopen(req, timeout=30) as res:
            out = json.load(res)
        result = json.loads(out["choices"][0]["message"]["content"])
        return result if isinstance(result, dict) else None
    except Exception as exc:
        log.warning("AI provider failed: %s", type(exc).__name__)
        return None
