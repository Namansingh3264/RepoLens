"""Private, transactional source and vector snapshots for a single cloud worker."""
import asyncio
import gzip
import json
import tempfile
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import Column, ForeignKey, Integer, LargeBinary, String, delete, insert, select

from app.database import Base
from app.services.git_service import GitService
from app.services.vector_service import VectorService
from app.services.bm25_service import BM25Service


class SnapshotPart(Base):
    __tablename__ = "snapshot_parts"
    repo_id = Column(String(36), ForeignKey("repositories.id", ondelete="CASCADE"), primary_key=True)
    kind = Column(String(8), primary_key=True)
    part = Column(Integer, primary_key=True)
    payload = Column(LargeBinary, nullable=False)


_restore_lock = asyncio.Lock()
_loaded_indexes = {}


async def clear_parts(db, repo_id, kind):
    await db.execute(delete(SnapshotPart).where(SnapshotPart.repo_id == repo_id, SnapshotPart.kind == kind))


async def put_part(db, repo_id, kind, part, payload):
    await db.execute(insert(SnapshotPart).values(repo_id=repo_id, kind=kind, part=part, payload=payload))


async def parts(db, repo_id, kind):
    rows = await db.stream_scalars(select(SnapshotPart.payload).where(
        SnapshotPart.repo_id == repo_id, SnapshotPart.kind == kind
    ).order_by(SnapshotPart.part).execution_options(yield_per=1))
    try:
        async for payload in rows:
            yield payload
    finally:
        await rows.close()


async def save_source(db, repo_id, archive):
    await clear_parts(db, repo_id, "source")
    with open(archive, "rb") as src:
        part = 0
        while block := src.read(1024 * 1024):
            await put_part(db, repo_id, "source", part, block)
            part += 1


async def ensure_source(db, repo):
    target = Path(repo.storage_path)
    if target.is_dir():
        return
    async with _restore_lock:
        if target.is_dir():
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            archive = Path(tmp) / "source.zip"
            with archive.open("wb") as dst:
                async for block in parts(db, repo.id, "source"):
                    dst.write(block)
            staged = Path(tmp) / "checkout"
            ok, _ = await asyncio.to_thread(GitService.extract_zip, archive, staged)
            if not ok:
                raise HTTPException(503, "The saved source snapshot could not be restored.")
            staged.rename(target)


async def save_index(db, repo_id, service, heartbeat=None):
    await clear_parts(db, repo_id, "index")
    coll = service._client.get_collection(service.get_collection_name(repo_id))
    await put_part(db, repo_id, "index", 0, json.dumps(coll.metadata).encode())
    for offset in range(0, coll.count(), 16):
        batch = coll.get(limit=16, offset=offset, include=["metadatas", "embeddings", "documents"])
        payload = {key: batch[key] for key in ("ids", "documents", "embeddings", "metadatas")}
        await put_part(db, repo_id, "index", offset + 1, gzip.compress(json.dumps(payload).encode(), compresslevel=1))
        if heartbeat:
            heartbeat()


def forget_index(repo_id):
    _loaded_indexes.pop(repo_id, None)


def mark_loaded(repo):
    _loaded_indexes[repo.id] = repo.last_indexed_at


async def ensure_index(db, repo):
    if repo.status != "ready":
        raise HTTPException(409, "Repository indexing has not completed.")
    if not repo.total_chunks:
        return
    async with _restore_lock:
        if repo.id in _loaded_indexes and _loaded_indexes[repo.id] == repo.last_indexed_at:
            return
        service = VectorService()
        service.delete_collection(repo.id)
        BM25Service.delete_index(repo.id)
        coll = None
        async for payload in parts(db, repo.id, "index"):
            if coll is None:
                coll = service._client.create_collection(service.get_collection_name(repo.id), metadata=json.loads(payload))
            else:
                batch = json.loads(gzip.decompress(payload))
                await asyncio.to_thread(coll.add, **batch)
        if coll is None or coll.count() != repo.total_chunks:
            raise HTTPException(503, "The saved vector index could not be restored.")
        mark_loaded(repo)
