"""Chat backend selection and the OpenAI-compatible Muse-Glimmer client."""

import json
from typing import Any, Dict, Generator, List, Optional

import requests

from ..utils.logger import get_logger

logger = get_logger(__name__)

OLLAMA_BACKEND = "ollama"
MUSE_GLIMMER_BACKEND = "muse-glimmer"
CHAT_BACKENDS = (OLLAMA_BACKEND, MUSE_GLIMMER_BACKEND)

MUSE_GLIMMER_PRESET = {
    "model": "muse-glimmer",
    "base_url": "http://127.0.0.1:8020/v1",
    "timeout": 600,
    "max_tokens": 4096,
    "reasoning_effort": "low",
}

MUSE_GLIMMER_NOTE = (
    "needs its own server (ExLlamaV3 through TabbyAPI, about 8.7 GB of free GPU memory): "
    "https://huggingface.co/oracomputing/Muse-Glimmer-1.5-30B-Ora-1.9bpw-OR"
)

_REASONING_EFFORTS = ("low", "medium", "high", "xhigh")


class ChatBackendError(RuntimeError):
    """Raised when the selected chat backend cannot produce an answer."""


def get_chat_backend(config: dict) -> str:
    """Return the configured chat backend name, defaulting to Ollama."""
    chat = config.get("chat") or {}
    backend = str(chat.get("backend") or OLLAMA_BACKEND).strip().lower()
    if backend not in CHAT_BACKENDS:
        raise ChatBackendError(
            f"Unsupported chat.backend '{backend}'. Use one of: {', '.join(CHAT_BACKENDS)}."
        )
    return backend


def is_muse_glimmer(config: dict) -> bool:
    """True when the Muse-Glimmer preset is the selected chat backend."""
    return get_chat_backend(config) == MUSE_GLIMMER_BACKEND


def config_with_chat_backend(config: dict, backend: Optional[str]) -> dict:
    """Return config with chat.backend overridden for one request, if given."""
    if backend is None or str(backend).strip() == "":
        return config
    normalized = str(backend).strip().lower()
    if normalized not in CHAT_BACKENDS:
        raise ChatBackendError(
            f"Unsupported chat backend '{backend}'. Use one of: {', '.join(CHAT_BACKENDS)}."
        )
    merged = dict(config)
    chat = dict(config.get("chat") or {})
    chat["backend"] = normalized
    merged["chat"] = chat
    return merged


def get_muse_glimmer_settings(config: dict) -> Dict[str, Any]:
    """Resolve the Muse-Glimmer preset plus any per-config overrides."""
    chat = config.get("chat") or {}
    preset = MUSE_GLIMMER_PRESET
    reasoning_effort = str(chat.get("reasoning_effort") or preset["reasoning_effort"]).strip().lower()
    if reasoning_effort not in _REASONING_EFFORTS:
        raise ChatBackendError(
            "chat.reasoning_effort for muse-glimmer must be one of: "
            f"{', '.join(_REASONING_EFFORTS)} (got '{reasoning_effort}')."
        )
    return {
        "model": str(chat.get("model") or preset["model"]),
        "base_url": str(chat.get("base_url") or preset["base_url"]).rstrip("/"),
        "timeout": float(chat.get("timeout") or preset["timeout"]),
        "max_tokens": int(chat.get("max_tokens") or preset["max_tokens"]),
        "reasoning_effort": reasoning_effort,
    }


def get_chat_model(config: dict) -> str:
    """Return the chat model name for the selected backend."""
    if is_muse_glimmer(config):
        return get_muse_glimmer_settings(config)["model"]
    return config["ollama"]["chat_model"]


def check_muse_glimmer(config: dict, timeout: float = 2) -> Dict[str, Any]:
    """Probe the Muse-Glimmer OpenAI-compatible server without loading a chat."""
    settings = get_muse_glimmer_settings(config)
    url = f"{settings['base_url']}/models"
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
        model_ids = [
            item.get("id")
            for item in payload.get("data", [])
            if isinstance(item, dict)
        ]
        return {
            "status": "ok",
            "message": f"Muse-Glimmer server answered at {settings['base_url']}",
            "models": model_ids,
            "base_url": settings["base_url"],
        }
    except (requests.RequestException, ValueError) as exc:
        return {
            "status": "error",
            "message": f"Muse-Glimmer server at {settings['base_url']} is not reachable: {exc}",
            "models": [],
            "base_url": settings["base_url"],
        }


def build_chat_options(config: dict, ollama_models: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Describe the chat backends a picker can offer."""
    backend = get_chat_backend(config)
    ollama = config.get("ollama") or {}
    ollama_model = str(ollama.get("chat_model") or "")
    ollama_names = list(ollama_models or [])
    ollama_available = bool(ollama_model) and (
        ollama_model in ollama_names or f"{ollama_model}:latest" in ollama_names
    )
    muse = get_muse_glimmer_settings(config)
    muse_check = check_muse_glimmer(config)

    return [
        {
            "id": OLLAMA_BACKEND,
            "label": "Ollama",
            "model": ollama_model,
            "backend": OLLAMA_BACKEND,
            "base_url": str(ollama.get("endpoint") or "http://localhost:11434").rstrip("/"),
            "available": ollama_available,
            "current": backend == OLLAMA_BACKEND,
            "detail": "Configured Ollama chat model; embeddings stay on Ollama.",
        },
        {
            "id": MUSE_GLIMMER_BACKEND,
            "label": "Muse-Glimmer",
            "model": muse["model"],
            "backend": "openai_compatible",
            "base_url": muse["base_url"],
            "available": muse_check["status"] == "ok",
            "current": backend == MUSE_GLIMMER_BACKEND,
            "detail": MUSE_GLIMMER_NOTE,
        },
    ]


def _http_error(response: Any, settings: Dict[str, Any]) -> ChatBackendError:
    detail = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                detail = str(error.get("message") or error.get("code") or json.dumps(error))
            elif error:
                detail = str(error)
            elif payload.get("detail"):
                detail = str(payload["detail"])
    except ValueError:
        detail = str(getattr(response, "text", "") or "").strip()
    if len(detail) > 500:
        detail = detail[:500] + "..."
    status = getattr(response, "status_code", "?")
    message = f"Muse-Glimmer request to {settings['base_url']} failed with HTTP {status}"
    if detail:
        message += f": {detail}"
    if "context_length_exceeded" in detail:
        message += " (the prompt exceeds the server's 32,768-token context)"
    return ChatBackendError(message)


def _empty_answer_error(finish_reason: Optional[str], settings: Dict[str, Any]) -> ChatBackendError:
    if finish_reason == "length":
        return ChatBackendError(
            "Muse-Glimmer returned no answer because thinking used up max_tokens "
            f"({settings['max_tokens']}, reasoning_effort={settings['reasoning_effort']}). "
            "Raise chat.max_tokens (4096 or more) or lower chat.reasoning_effort."
        )
    return ChatBackendError(
        "Muse-Glimmer returned an empty response "
        f"(finish_reason={finish_reason!r}) from {settings['base_url']}."
    )


def _stream_muse_glimmer(
    http: Any,
    url: str,
    payload: Dict[str, Any],
    settings: Dict[str, Any],
) -> Generator[str, None, None]:
    response = None
    try:
        response = http.post(url, json=payload, timeout=settings["timeout"], stream=True)
        if response.status_code >= 400:
            raise _http_error(response, settings)

        yielded = False
        finish_reason = None
        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = raw_line.decode("utf-8", errors="replace") if isinstance(raw_line, bytes) else raw_line
            line = line.strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
            except ValueError:
                continue
            choices = chunk.get("choices") or []
            if not choices:
                continue
            choice = choices[0] or {}
            if choice.get("finish_reason"):
                finish_reason = choice["finish_reason"]
            delta = choice.get("delta") or {}
            token = delta.get("content")
            if token:
                yielded = True
                yield str(token)

        if not yielded:
            raise _empty_answer_error(finish_reason, settings)
    except ChatBackendError:
        raise
    except requests.RequestException as exc:
        raise ChatBackendError(f"Muse-Glimmer request to {url} failed: {exc}") from exc
    finally:
        if response is not None:
            response.close()


def generate_muse_glimmer_response(
    messages: List[Dict[str, str]],
    config: dict,
    stream: bool = False,
    session: Any = None,
):
    """Generate a chat response through the Muse-Glimmer OpenAI-compatible endpoint."""
    settings = get_muse_glimmer_settings(config)
    http = session or requests
    url = f"{settings['base_url']}/chat/completions"
    payload = {
        "model": settings["model"],
        "messages": messages,
        "max_tokens": settings["max_tokens"],
        "reasoning_effort": settings["reasoning_effort"],
        "stream": bool(stream),
    }

    if stream:
        return _stream_muse_glimmer(http, url, payload, settings)

    try:
        response = http.post(url, json=payload, timeout=settings["timeout"])
        if response.status_code >= 400:
            raise _http_error(response, settings)
        data = response.json()
    except ChatBackendError:
        raise
    except requests.RequestException as exc:
        raise ChatBackendError(f"Muse-Glimmer request to {url} failed: {exc}") from exc
    except ValueError as exc:
        raise ChatBackendError(f"Muse-Glimmer returned invalid JSON from {url}: {exc}") from exc

    choices = data.get("choices") or []
    if not choices:
        raise ChatBackendError(f"Muse-Glimmer returned no choices from {url}.")
    choice = choices[0] or {}
    message = choice.get("message") or {}
    content = message.get("content")
    finish_reason = choice.get("finish_reason")
    if content is None or not str(content).strip():
        raise _empty_answer_error(finish_reason, settings)
    return str(content)
