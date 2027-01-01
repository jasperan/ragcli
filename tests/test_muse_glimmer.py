"""Tests for the preconfigured Muse-Glimmer chat option."""

from copy import deepcopy
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from ragcli.api.server import create_app
from ragcli.config.defaults import DEFAULT_CONFIG
from ragcli.core.chat import (
    ChatBackendError,
    config_with_chat_backend,
    get_chat_backend,
    get_chat_model,
    get_muse_glimmer_settings,
)
from ragcli.core.embedding import generate_response
from tests.conftest import API_TEST_CONFIG


def _ollama_config(**chat_overrides):
    config = {
        "ollama": {
            "endpoint": "http://localhost:11434",
            "embedding_model": "nomic-embed-text",
            "chat_model": "gemma3:270m",
            "timeout": 30,
        }
    }
    if chat_overrides:
        config["chat"] = chat_overrides
    return config


MUSE_CONFIG = _ollama_config(
    backend="muse-glimmer",
    base_url="http://127.0.0.1:8020/v1",
    model="muse-glimmer",
    timeout=600,
    max_tokens=4096,
    reasoning_effort="low",
)


def _muse_response(content="42", finish_reason="stop", reasoning="thinking..."):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {
        "choices": [
            {
                "message": {"role": "assistant", "content": content, "reasoning_content": reasoning},
                "finish_reason": finish_reason,
            }
        ]
    }
    return response


# --- configuration and presets -----------------------------------------------------


def test_default_backend_remains_ollama():
    config = _ollama_config()
    assert get_chat_backend(config) == "ollama"
    assert get_chat_model(config) == "gemma3:270m"


def test_default_config_preset_is_opt_in():
    assert DEFAULT_CONFIG["chat"]["backend"] == "ollama"
    assert get_muse_glimmer_settings(DEFAULT_CONFIG) == {
        "model": "muse-glimmer",
        "base_url": "http://127.0.0.1:8020/v1",
        "timeout": 600.0,
        "max_tokens": 4096,
        "reasoning_effort": "low",
    }


def test_muse_backend_uses_preset_model_and_overrides():
    config = _ollama_config(backend="muse-glimmer", base_url="http://127.0.0.1:9999/v1/")
    assert get_chat_backend(config) == "muse-glimmer"
    assert get_chat_model(config) == "muse-glimmer"
    settings = get_muse_glimmer_settings(config)
    assert settings["base_url"] == "http://127.0.0.1:9999/v1"
    assert settings["timeout"] == 600.0
    assert settings["max_tokens"] == 4096
    assert settings["reasoning_effort"] == "low"


def test_config_with_chat_backend_overrides_only_that_request():
    config = _ollama_config()
    overridden = config_with_chat_backend(config, "muse-glimmer")
    assert overridden["chat"]["backend"] == "muse-glimmer"
    assert "chat" not in config
    assert config_with_chat_backend(config, None) is config
    assert config_with_chat_backend(config, "") is config


def test_invalid_backend_and_reasoning_effort_are_rejected():
    with pytest.raises(ChatBackendError, match="Unsupported chat.backend"):
        get_chat_backend(_ollama_config(backend="something-else"))
    with pytest.raises(ChatBackendError, match="reasoning_effort"):
        get_muse_glimmer_settings(_ollama_config(backend="muse-glimmer", reasoning_effort="minimal"))


# --- transport ---------------------------------------------------------------------


@patch("ragcli.core.embedding._get_http_session")
def test_muse_nonstream_returns_content_only_and_uses_preset_settings(mock_session):
    session = MagicMock()
    session.post.return_value = _muse_response(content="The answer is 42.")
    mock_session.return_value = session

    answer = generate_response(
        [{"role": "user", "content": "What is 13+29?"}],
        "gemma3:270m",
        MUSE_CONFIG,
        stream=False,
    )

    assert answer == "The answer is 42."
    args, kwargs = session.post.call_args
    assert args[0] == "http://127.0.0.1:8020/v1/chat/completions"
    payload = kwargs["json"]
    assert payload["model"] == "muse-glimmer"
    assert payload["max_tokens"] == 4096
    assert payload["reasoning_effort"] == "low"
    assert payload["stream"] is False
    assert "temperature" not in payload
    assert "top_p" not in payload
    assert kwargs["timeout"] == 600.0


@patch("ragcli.core.embedding._get_http_session")
def test_muse_stream_yields_content_not_reasoning(mock_session):
    session = MagicMock()
    response = MagicMock()
    response.status_code = 200
    response.iter_lines.return_value = [
        b'data: {"choices":[{"delta":{"reasoning_content":"secret thought"},"finish_reason":null}]}',
        b"",
        b'data: {"choices":[{"delta":{"content":"The answer "},"finish_reason":null}]}',
        b'data: {"choices":[{"delta":{"content":"is 42."},"finish_reason":"stop"}]}',
        b"data: [DONE]",
    ]
    session.post.return_value = response
    mock_session.return_value = session

    tokens = list(
        generate_response(
            [{"role": "user", "content": "What is 13+29?"}],
            "gemma3:270m",
            MUSE_CONFIG,
            stream=True,
        )
    )

    assert tokens == ["The answer ", "is 42."]
    assert "secret thought" not in "".join(tokens)
    assert session.post.call_args.kwargs["json"]["stream"] is True
    assert session.post.call_args.kwargs["stream"] is True


@patch("ragcli.core.embedding._get_http_session")
def test_muse_finish_reason_length_with_null_content_is_a_clear_error(mock_session):
    session = MagicMock()
    session.post.return_value = _muse_response(content=None, finish_reason="length")
    mock_session.return_value = session
    config = deepcopy(MUSE_CONFIG)
    config["chat"]["max_tokens"] = 16

    with pytest.raises(ChatBackendError) as exc:
        generate_response(
            [{"role": "user", "content": "What is 13+29?"}],
            "gemma3:270m",
            config,
            stream=False,
        )

    message = str(exc.value)
    assert "max_tokens" in message
    assert "16" in message
    assert "thinking" in message


@patch("ragcli.core.embedding._get_http_session")
def test_muse_stream_finish_reason_length_without_content_raises(mock_session):
    session = MagicMock()
    response = MagicMock()
    response.status_code = 200
    response.iter_lines.return_value = [
        b'data: {"choices":[{"delta":{"reasoning_content":"thinking..."},"finish_reason":null}]}',
        b'data: {"choices":[{"delta":{},"finish_reason":"length"}]}',
        b"data: [DONE]",
    ]
    session.post.return_value = response
    mock_session.return_value = session
    config = deepcopy(MUSE_CONFIG)
    config["chat"]["max_tokens"] = 16

    with pytest.raises(ChatBackendError, match="max_tokens"):
        list(
            generate_response(
                [{"role": "user", "content": "What is 13+29?"}],
                "gemma3:270m",
                config,
                stream=True,
            )
        )


@patch("ragcli.core.embedding._get_http_session")
def test_muse_http_error_includes_server_detail(mock_session):
    session = MagicMock()
    response = MagicMock()
    response.status_code = 400
    response.json.return_value = {
        "error": {"message": "context_length_exceeded", "code": "context_length_exceeded"}
    }
    session.post.return_value = response
    mock_session.return_value = session

    with pytest.raises(ChatBackendError, match="32,768"):
        generate_response(
            [{"role": "user", "content": "too long"}],
            "gemma3:270m",
            MUSE_CONFIG,
            stream=False,
        )


@patch("ragcli.core.embedding._get_http_session")
def test_ollama_chat_path_is_unchanged(mock_session):
    session = MagicMock()
    response = MagicMock()
    response.json.return_value = {"message": {"content": "ollama answer"}}
    session.post.return_value = response
    mock_session.return_value = session

    answer = generate_response(
        [{"role": "user", "content": "hi"}],
        "gemma3:270m",
        _ollama_config(),
        stream=False,
    )

    assert answer == "ollama answer"
    args, kwargs = session.post.call_args
    assert args[0] == "http://localhost:11434/api/chat"
    assert kwargs["json"]["model"] == "gemma3:270m"
    assert kwargs["json"]["temperature"] == 0.7


# --- API ---------------------------------------------------------------------------


def test_api_models_lists_muse_as_preconfigured_option_not_ollama():
    config = deepcopy(API_TEST_CONFIG)
    config["chat"] = {"backend": "muse-glimmer"}
    app = create_app(config)
    ollama_models = {
        "models": [
            {"name": "gemma3", "size": 1, "modified_at": "", "details": {}},
            {"name": "nomic-embed-text", "size": 1, "modified_at": "", "details": {}},
        ]
    }
    with patch("ragcli.api.system.list_available_models", return_value=ollama_models), patch(
        "ragcli.core.chat.check_muse_glimmer",
        return_value={"status": "ok", "message": "ok", "models": ["muse-glimmer"], "base_url": "http://127.0.0.1:8020/v1"},
    ):
        response = TestClient(app).get("/api/models")

    assert response.status_code == 200
    data = response.json()
    assert [model["name"] for model in data["chat_models"]] == ["gemma3"]
    assert [model["name"] for model in data["embedding_models"]] == ["nomic-embed-text"]
    assert data["current_chat_model"] == "muse-glimmer"
    assert data["current_chat_backend"] == "muse-glimmer"
    options = {option["id"]: option for option in data["chat_options"]}
    assert options["muse-glimmer"]["current"] is True
    assert options["muse-glimmer"]["available"] is True
    assert options["ollama"]["current"] is False


def test_api_query_rejects_unknown_chat_backend():
    app = create_app(deepcopy(API_TEST_CONFIG))
    response = TestClient(app).post("/api/query", json={"query": "hi", "chat_backend": "unknown"})
    assert response.status_code == 422


@patch("ragcli.core.rag_engine.OracleClient")
@patch("ragcli.core.rag_engine.log_query")
@patch("ragcli.core.rag_engine.generate_response")
@patch("ragcli.core.rag_engine._search_chunks_internal")
def test_ask_query_chat_backend_override_reaches_generation(mock_search, mock_gen, mock_log, mock_client):
    from ragcli.core.rag_engine import ask_query

    config = _ollama_config()
    config["rag"] = {"top_k": 5, "min_similarity_score": 0.5}
    mock_search.return_value = {
        "results": [{"document_id": "doc1", "text": "sample", "similarity_score": 0.8}],
        "query_embedding": [0.1] * 768,
        "metrics": {"embedding_time_ms": 1, "search_time_ms": 2},
    }
    mock_gen.return_value = "42"
    mock_client.return_value.get_connection.return_value = MagicMock()

    result = ask_query("test query", config=config, chat_backend="muse-glimmer")

    assert result["response"] == "42"
    args, kwargs = mock_gen.call_args
    assert args[1] == "muse-glimmer"
    assert kwargs["stream"] is False
    assert args[2]["chat"]["backend"] == "muse-glimmer"
    assert "chat" not in config


def test_api_stream_query_uses_chat_backend_override():
    config = deepcopy(API_TEST_CONFIG)
    app = create_app(config)
    mock_db = MagicMock()
    mock_db.get_connection.return_value = MagicMock()
    app.state.db_client = mock_db
    captured = {}

    def fake_generate(messages, model, config, stream=False):
        captured["model"] = model
        captured["config"] = config
        yield "42"

    chunks = [{"chunk_id": "c1", "document_id": "d1", "text": "ctx", "similarity_score": 0.9, "chunk_number": 1}]
    with patch("ragcli.core.rag_engine.search_chunks", return_value=(chunks, [0.1])), patch(
        "ragcli.core.embedding.generate_response", side_effect=fake_generate
    ):
        response = TestClient(app).post(
            "/api/query",
            json={"query": "What is 13+29?", "stream": True, "chat_backend": "muse-glimmer"},
        )

    assert response.status_code == 200
    assert "event: token" in response.text
    assert captured["model"] == "muse-glimmer"
    assert captured["config"]["chat"]["backend"] == "muse-glimmer"


# --- CLI, doctor, model validation -------------------------------------------------


def test_models_validate_muse_does_not_suggest_ollama_pull():
    from ragcli.cli.commands import models as models_cmd

    results = {
        "embedding_model_valid": True,
        "chat_model_valid": False,
        "chat_backend": "muse-glimmer",
        "warnings": ["Muse-Glimmer server at http://127.0.0.1:8020/v1 is not reachable"],
        "suggestions": {},
    }
    output = []
    with patch.object(models_cmd, "load_config", return_value=deepcopy(MUSE_CONFIG)), patch.object(
        models_cmd, "validate_config_models", return_value=results
    ), patch.object(
        models_cmd.console, "print", side_effect=lambda *args, **kwargs: output.append(" ".join(str(a) for a in args))
    ):
        models_cmd.validate_models()

    text = "\n".join(output)
    assert "muse-glimmer" in text
    assert "ollama pull" not in text.lower()
    assert "ExLlamaV3" in text


def test_models_check_muse_checks_its_own_server():
    from ragcli.cli.commands import models as models_cmd

    output = []
    with patch.object(models_cmd, "load_config", return_value=deepcopy(MUSE_CONFIG)), patch.object(
        models_cmd,
        "check_muse_glimmer",
        return_value={"status": "ok", "message": "ok", "models": [], "base_url": "http://127.0.0.1:8020/v1"},
    ), patch.object(
        models_cmd.console, "print", side_effect=lambda *args, **kwargs: output.append(" ".join(str(a) for a in args))
    ):
        models_cmd.check_model("muse-glimmer")

    text = "\n".join(output)
    assert "available" in text
    assert "not Ollama" in text
    assert "ollama pull" not in text.lower()


def test_doctor_does_not_check_muse_as_an_ollama_model():
    from ragcli.cli.commands import doctor as doctor_module

    rows = []
    response = MagicMock()
    response.json.return_value = {"models": [{"name": "nomic-embed-text"}]}
    with patch.object(doctor_module.requests, "get", return_value=response), patch.object(
        doctor_module, "check_muse_glimmer", return_value={"status": "ok", "message": "ok", "models": [], "base_url": "http://127.0.0.1:8020/v1"}
    ):
        doctor_module._check_ollama(rows, deepcopy(MUSE_CONFIG))
        doctor_module._check_chat_backend(rows, deepcopy(MUSE_CONFIG))

    components = {row["component"]: row for row in rows}
    assert "chat model" not in components
    assert components["embedding model"]["status"] == "ok"
    assert components["chat backend"]["status"] == "ok"
    assert "muse-glimmer" in components["chat backend"]["detail"]


def test_validate_config_models_uses_muse_server_not_ollama():
    from ragcli.core.ollama_manager import validate_config_models

    with patch("ragcli.core.ollama_manager.validate_model", return_value=True), patch(
        "ragcli.core.ollama_manager.check_muse_glimmer",
        return_value={"status": "ok", "message": "ok", "models": [], "base_url": "http://127.0.0.1:8020/v1"},
    ):
        results = validate_config_models(deepcopy(MUSE_CONFIG))

    assert results["chat_backend"] == "muse-glimmer"
    assert results["chat_model_valid"] is True
    assert results["warnings"] == []

    with patch("ragcli.core.ollama_manager.validate_model", return_value=True), patch(
        "ragcli.core.ollama_manager.check_muse_glimmer",
        return_value={"status": "error", "message": "Muse-Glimmer server not reachable", "models": [], "base_url": "http://127.0.0.1:8020/v1"},
    ):
        results = validate_config_models(deepcopy(MUSE_CONFIG))

    assert results["chat_model_valid"] is False
    assert all("Ollama" not in warning for warning in results["warnings"])
