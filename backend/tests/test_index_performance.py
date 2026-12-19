from types import SimpleNamespace

import numpy as np

from app.api.repositories import job_metrics, progress_metrics
from app.services.vector_service import VectorService
from app.utils.file_filters import is_generated_asset


def test_embedding_cache_is_scoped_and_keeps_order():
    class Model:
        def encode(self, texts):
            return np.array([[len(text)] for text in texts], dtype=np.float32)
    service = object.__new__(VectorService)
    for repo in ("fixture-a", "fixture-b"):
        service.forget_cached_vectors(repo)
    model = Model()
    assert service._cached_vectors("fixture-a", ["xx", "y", "xx"], model) == ([[2], [1], [2]], 1)
    assert service._cached_vectors("fixture-a", ["y", "xx"], model)[1] == 2
    assert service._cached_vectors("fixture-b", ["xx"], model)[1] == 0
    service.forget_cached_vectors("fixture-a")
    assert service._cached_vectors("fixture-a", ["xx"], model)[1] == 0
    service.forget_cached_vectors("fixture-a")
    service.forget_cached_vectors("fixture-b")


def test_stall_detection_and_generated_file_scope(monkeypatch):
    repo = SimpleNamespace(id="test", status="indexing", total_chunks=0)
    monkeypatch.setattr("app.api.repositories.monotonic", lambda: 220)
    monkeypatch.setitem(job_metrics, repo.id, dict(started=10, heartbeat=20, processed=50, total=70))
    result = progress_metrics(repo)
    assert result["stalled"] and result["elapsed_seconds"] == 210
    assert (result["processed_chunks"], result["total_chunks"]) == (50, 70)
    repo.status = "pending"
    assert not progress_metrics(repo)["stalled"]
    for path in ["web/package-lock.json", "dist/app.min.js", "pnpm-lock.yaml"]:
        assert is_generated_asset(path)
    for path in ["package.json", "src/min.js", "README.md"]:
        assert not is_generated_asset(path)
