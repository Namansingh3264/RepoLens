from app.core.admission import WindowLimiter, external_destinations
from app.config import settings


def test_limiter_resets_and_bounds_clients():
    guard = WindowLimiter(capacity=2)
    assert guard.allow("first", 1, 10)
    assert not guard.allow("first", 1, 11)
    assert guard.allow("second", 1, 11)
    assert not guard.allow("third", 1, 12)
    assert guard.allow("third", 1, 60)


def test_cloud_consent_applies_to_every_external_operation(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(settings, "REMOTE_EMBEDDINGS", False)
    assert external_destinations("/api/repos/upload-zip") == []
    assert external_destinations("/api/chat/sessions/id/stream") == ["Groq"]
    assert external_destinations("/api/repos/id/generate-readme") == ["Groq"]
    monkeypatch.setattr(settings, "REMOTE_EMBEDDINGS", True)
    assert external_destinations("/api/repos/id/reindex") == ["Google Gemini embeddings"]
    assert external_destinations("/api/repos/id/eval/run") == ["Google Gemini embeddings"]


def test_password_byte_limit_and_production_settings():
    import pytest
    from pydantic import ValidationError
    from app.schemas.auth import UserCreate
    from app.config import Settings
    with pytest.raises(ValidationError):
        UserCreate(email="qa@example.com", password="a"*73)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, APP_ENV="production", SECRET_KEY="x"*40, ALLOWED_ORIGINS="*")
