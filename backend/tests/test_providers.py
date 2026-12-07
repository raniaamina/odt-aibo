import pytest
from unittest.mock import AsyncMock, patch, MagicMock


def test_base_provider_interface():
    from backend.services.providers.base import BaseLLMProvider
    assert hasattr(BaseLLMProvider, "translate")
    assert hasattr(BaseLLMProvider, "stream_translate")
    assert hasattr(BaseLLMProvider, "list_models")
    assert hasattr(BaseLLMProvider, "health_check")


@pytest.mark.asyncio
async def test_lmstudio_list_models_parses_response():
    from backend.services.providers.lmstudio import LMStudioProvider
    provider = LMStudioProvider(base_url="http://localhost:1234", api_key="")
    mock_response = MagicMock()
    mock_response.json.return_value = {"models": [{"key": "llama-3", "type": "llm"}, {"key": "mistral", "type": "llm"}, {"key": "embed", "type": "embeddings"}]}
    mock_response.raise_for_status = MagicMock()
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_response)):
        models = await provider.list_models()
    assert "llama-3" in models
    assert "mistral" in models


@pytest.mark.asyncio
async def test_ollama_list_models_parses_response():
    from backend.services.providers.ollama import OllamaProvider
    provider = OllamaProvider(base_url="http://localhost:11434")
    mock_response = MagicMock()
    mock_response.json.return_value = {"models": [{"name": "llama3:8b"}, {"name": "phi3"}]}
    mock_response.raise_for_status = MagicMock()
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_response)):
        models = await provider.list_models()
    assert "llama3:8b" in models
    assert "phi3" in models


@pytest.mark.asyncio
async def test_lmstudio_health_check_true_on_2xx():
    from backend.services.providers.lmstudio import LMStudioProvider
    provider = LMStudioProvider(base_url="http://localhost:1234")
    mock_response = MagicMock(status_code=200)
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=mock_response)):
        assert await provider.health_check() is True


@pytest.mark.asyncio
async def test_lmstudio_health_check_false_on_exception():
    from backend.services.providers.lmstudio import LMStudioProvider
    provider = LMStudioProvider(base_url="http://localhost:1234")
    with patch("httpx.AsyncClient.get", new=AsyncMock(side_effect=Exception("connect"))):
        assert await provider.health_check() is False


def test_set_active_rejects_provider_without_model(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    config.save_settings({"providers": [{"id": "p1", "type": "lmstudio", "label": "x", "base_url": "", "api_key": "", "model": ""}]})

    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    r = client.post("/api/providers/active/p1")
    assert r.status_code == 400


def test_delete_active_provider_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    config.save_settings({
        "providers": [
            {"id": "p1", "type": "lmstudio", "label": "a", "base_url": "", "api_key": "", "model": "m1"},
            {"id": "p2", "type": "lmstudio", "label": "b", "base_url": "", "api_key": "", "model": "m2"},
        ],
        "active_provider": "p1",
    })
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    r = client.delete("/api/providers/p1")
    assert r.status_code == 200
    assert config.load_settings()["active_provider"] == "p2"


def test_list_providers_promotes_lone_provider_with_model(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    config.save_settings({
        "providers": [{"id": "p1", "type": "lmstudio", "label": "x", "base_url": "", "api_key": "", "model": "m1"}],
        "active_provider": None,
    })
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    r = client.get("/api/providers/")
    assert r.status_code == 200
    assert config.load_settings()["active_provider"] == "p1"


def test_save_provider_auto_promotes_first_with_model(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    body = {"id": "p1", "type": "lmstudio", "label": "x", "base_url": "http://x", "api_key": "", "model": "m1"}
    r = client.post("/api/providers/", json=body)
    assert r.status_code == 200
    assert config.load_settings()["active_provider"] == "p1"


def test_save_provider_no_promote_without_model(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    body = {"id": "p1", "type": "lmstudio", "label": "x", "base_url": "http://x", "api_key": "", "model": ""}
    r = client.post("/api/providers/", json=body)
    assert r.status_code == 200
    assert config.load_settings().get("active_provider") in (None, "")


def test_set_model_auto_promotes_when_no_active(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    config.save_settings({
        "providers": [{"id": "p1", "type": "lmstudio", "label": "x", "base_url": "", "api_key": "", "model": ""}],
        "active_provider": None,
    })
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    r = client.patch("/api/providers/p1/model", json={"model": "qwen"})
    assert r.status_code == 200
    assert config.load_settings()["active_provider"] == "p1"


def test_build_provider_drops_unknown_kwargs():
    """Settings may carry fields a provider's __init__ doesn't accept (e.g. base_url
    on googleai/openai/anthropic, or test_results). build_provider must filter them."""
    from backend.services.providers import build_provider
    cfg = {
        "id": "p1", "type": "googleai", "label": "g",
        "base_url": "", "api_key": "fake",
        "model": "gemini-2.0-flash",
        "test_results": {"gemini-2.0-flash": {"ok": True}},
    }
    p = build_provider(cfg)
    assert p.api_key == "fake"


def test_test_provider_persists_success(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    config.save_settings({
        "providers": [{"id": "p1", "type": "lmstudio", "label": "x", "base_url": "http://x", "api_key": "", "model": "qwen"}],
        "active_provider": "p1",
    })
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.services.providers import lmstudio as lm

    async def fake_translate(self, system, text, model):
        return "OK"
    monkeypatch.setattr(lm.LMStudioProvider, "translate", fake_translate)

    client = TestClient(app)
    r = client.post("/api/providers/p1/test", json={"model": "qwen"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["model"] == "qwen"
    assert body["response"] == "OK"
    saved = config.load_settings()["providers"][0]["test_results"]["qwen"]
    assert saved["ok"] is True


def test_test_provider_persists_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    config.save_settings({
        "providers": [{"id": "p1", "type": "lmstudio", "label": "x", "base_url": "http://x", "api_key": "", "model": "qwen"}],
        "active_provider": "p1",
    })
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.services.providers import lmstudio as lm

    async def fake_translate(self, system, text, model):
        raise RuntimeError("connection refused")
    monkeypatch.setattr(lm.LMStudioProvider, "translate", fake_translate)

    client = TestClient(app)
    r = client.post("/api/providers/p1/test", json={"model": "qwen"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert "connection refused" in body["error"]
    saved = config.load_settings()["providers"][0]["test_results"]["qwen"]
    assert saved["ok"] is False


def test_test_provider_requires_model(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    config.save_settings({
        "providers": [{"id": "p1", "type": "lmstudio", "label": "x", "base_url": "http://x", "api_key": "", "model": ""}],
    })
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    r = client.post("/api/providers/p1/test", json={})
    assert r.status_code == 400


def test_delete_last_provider_clears_active(tmp_path, monkeypatch):
    monkeypatch.setenv("ODT_AIBO_DATA_DIR", str(tmp_path))
    import importlib, backend.config as config
    importlib.reload(config)
    config.save_settings({
        "providers": [{"id": "only", "type": "lmstudio", "label": "x", "base_url": "", "api_key": "", "model": "m"}],
        "active_provider": "only",
    })
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    r = client.delete("/api/providers/only")
    assert r.status_code == 200
    assert config.load_settings()["active_provider"] is None
