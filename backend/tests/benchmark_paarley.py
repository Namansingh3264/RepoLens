"""Run inside a disposable 512 MiB cloud image with /input.zip and local SQLite."""
import asyncio
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from chromadb.api.models.Collection import Collection
from app.config import settings
from app.database import Base, engine, AsyncSessionLocal
from app.models import Repository
from app.api import repositories
from app.onnx_minilm import OnnxMiniLM
from app.services import cloud_snapshots
from app.services.git_service import GitService
from app.services.rag_service import RAGService


async def main():
    assert not settings.CLOUD_PILOT and engine.url.drivername == "sqlite+aiosqlite"
    assert Path("/sys/fs/cgroup/memory.max").read_text().strip() == str(512 * 1024**2)
    root = Path(settings.STORAGE_DIR) / "fixture"
    ok, message = GitService.extract_zip("/input.zip", root)
    assert ok, message
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as db:
        repo = Repository(name="Paarley", source_type="zip", user_id="fixture",
                          storage_path=str(root), status="pending")
        db.add(repo)
        await db.commit()
        rid = repo.id
    timings = {}

    def timed(name, fn):
        def measured(*args, **kwargs):
            start = perf_counter()
            result = fn(*args, **kwargs)
            timings[name] = timings.get(name, 0) + perf_counter() - start
            return result
        return measured

    save = cloud_snapshots.save_index
    async def snapshot(*args, **kwargs):
        start = perf_counter()
        await save(*args, **kwargs)
        timings["snapshot"] = perf_counter() - start

    settings.CLOUD_PILOT = True  # Exercise logical snapshot persistence against the disposable DB.
    start = perf_counter()
    with patch.object(OnnxMiniLM, "__init__", timed("init", OnnxMiniLM.__init__)), \
         patch.object(OnnxMiniLM, "encode", timed("embed", OnnxMiniLM.encode)), \
         patch.object(Collection, "add", timed("insert", Collection.add)), \
         patch.object(cloud_snapshots, "save_index", snapshot):
        await repositories.index_repository(rid)
    timings["total"] = perf_counter() - start
    async with AsyncSessionLocal() as db:
        repo = await db.get(Repository, rid)
        assert repo.status == "ready", repo.error_message
        print("chunks", repo.total_chunks, "seconds", {k: round(v, 2) for k,v in timings.items()})
    for term in ("useWebRTC", "Whiteboard", "lobby"):
        rows = RAGService().hybrid_search(rid, term, 5)
        assert rows
        for row in rows:
            lines = (root / row["file_path"]).read_text(encoding="utf8", errors="ignore").splitlines()
            assert 1 <= row["start_line"] <= row["end_line"] <= len(lines) + 1
            assert row["content"].strip() in "\n".join(lines[row["start_line"] - 1:row["end_line"]])
        print(term, [r["file_path"] for r in rows][:3])
    print("peak MiB", round(int(Path("/sys/fs/cgroup/memory.peak").read_text()) / 1024**2, 1))


if __name__ == "__main__":
    asyncio.run(main())
