import asyncio
import uuid
from pathlib import Path
import os
import shutil
import hashlib
import tempfile
from time import monotonic
from datetime import datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.database import get_db, AsyncSessionLocal
from app.models.user import User
from app.models.repository import Repository, RepoFile
from app.schemas.repository import (
    IndexGithubRequest,
    RepositoryResponse,
    RepoStatusResponse,
    FileTreeNode,
    FileContentResponse,
    ExplainSymbolRequest
)
from app.core.dependencies import get_current_user
from app.services.git_service import GitService, MAX_ZIP_SIZE_BYTES, remove_checkout
from app.services.parser_service import ParserService
from app.services.vector_service import VectorService
from app.services.bm25_service import BM25Service
from app.services import cloud_snapshots
from app.services.llm_provider import LLMProvider, ProviderUnavailable
from app.utils.file_filters import is_ignored_path, detect_language, is_binary_file, is_generated_asset

router = APIRouter(prefix="/repos", tags=["Repositories"])

# In-memory progress tracker for real-time status polling
indexing_progress = {}
indexing_slot = asyncio.Semaphore(1)
admission_lock = asyncio.Lock()
active_inputs = {}
job_metrics = {}

async def process_repository_indexing(repo_id: str, input_key=None):
    try:
        async with indexing_slot:
            await index_repository(repo_id)
    finally:
        if input_key is not None:
            active_inputs.pop(input_key, None)


async def index_repository(repo_id: str):
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Repository).where(Repository.id == repo_id))
        repo = result.scalars().first()
        if not repo:
            return
        if repo.status != "pending":
            return
        started = monotonic()
        metrics = job_metrics[repo_id] = {"started": started, "heartbeat": started, "processed": 0, "total": 0}

        try:
            indexing_progress[repo_id] = {"status": "indexing", "progress": 10, "step": "Setting up directory..."}
            repo.status = "indexing"
            await db.commit()

            # Step 1: Clone or extract
            if repo.source_type == "github":
                indexing_progress[repo_id] = {"status": "indexing", "progress": 25, "step": "Downloading repository snapshot..."}
                with tempfile.TemporaryDirectory() as tmp:
                    archive = Path(tmp) / "source.zip" if settings.CLOUD_PILOT else None
                    success, msg = await asyncio.to_thread(GitService.clone_repository, repo.source_url, repo.storage_path, repo.default_branch, archive)
                    if not success:
                        raise Exception(msg)
                    if archive is not None:
                        await cloud_snapshots.save_source(db, repo.id, archive)
            elif settings.CLOUD_PILOT:
                await cloud_snapshots.ensure_source(db, repo)
            
            # Step 2: Scan files and filter
            indexing_progress[repo_id] = {"status": "indexing", "progress": 45, "step": "Scanning and parsing codebase..."}
            
            all_chunks = []
            file_records = []
            max_files = 500
            max_total_chunks = 1500
            
            for root, dirs, files in os.walk(repo.storage_path):
                # Filter out ignored directories
                dirs[:] = [d for d in dirs if not is_ignored_path(d)]
                
                for file_name in files:
                    if len(file_records) >= max_files:
                        break

                    full_path = os.path.join(root, file_name)
                    rel_path = os.path.relpath(full_path, repo.storage_path).replace("\\", "/")

                    if Path(full_path).is_symlink() or not Path(full_path).resolve().is_relative_to(Path(repo.storage_path).resolve()):
                        continue
                    if is_ignored_path(rel_path) or is_binary_file(full_path):
                        continue

                    try:
                        # Skip oversized files (> 500 KB)
                        if os.path.getsize(full_path) > 500 * 1024:
                            continue

                        with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()

                        if not content.strip():
                            continue

                        lang = detect_language(rel_path)
                        lines = content.splitlines()
                        file_hash = hashlib.md5(content.encode("utf-8")).hexdigest()
                        imports = ParserService.extract_imports(content, lang)

                        # Chunk file
                        if len(all_chunks) < max_total_chunks and not is_generated_asset(rel_path):
                            chunks = ParserService.chunk_file(full_path, content, rel_path)
                            all_chunks.extend(chunks[:max_total_chunks - len(all_chunks)])

                        file_records.append(RepoFile(
                            repo_id=repo.id,
                            file_path=rel_path,
                            language=lang,
                            line_count=len(lines),
                            size_bytes=len(content.encode("utf-8")),
                            file_hash=file_hash,
                            imports=imports
                        ))
                    except Exception:
                        continue

            if not file_records:
                raise Exception("No readable source code files found in this repository.")

            # Step 3: Insert file metadata
            indexing_progress[repo_id] = {"status": "indexing", "progress": 70, "step": "Storing metadata and files..."}
            
            # Remove old file records if reindexing
            old_files = await db.execute(select(RepoFile).where(RepoFile.repo_id == repo.id))
            for f in old_files.scalars().all():
                await db.delete(f)
            
            for f_rec in file_records:
                db.add(f_rec)

            # Step 4: Generate dense embeddings & BM25 index
            total = len(all_chunks)
            metrics.update(total=total, heartbeat=monotonic())
            def report(processed, timings):
                metrics.update(processed=processed, timings=timings, heartbeat=monotonic())
                indexing_progress[repo_id] = {"progress": 70 + int(24 * processed / max(1, total)), "step": "Embedding and indexing source"}
            report(0, {})
            
            vector_service = VectorService()
            if all_chunks:
                await asyncio.to_thread(vector_service.index_chunks, repo.id, all_chunks, report)
                BM25Service.index_chunks(repo.id, all_chunks)
            else:
                vector_service.delete_collection(repo.id)
                BM25Service.delete_index(repo.id)
                if settings.CLOUD_PILOT:
                    await cloud_snapshots.clear_parts(db, repo.id, "index")
            if settings.CLOUD_PILOT and all_chunks:
                indexing_progress[repo_id] = {"progress": 95, "step": "Saving vector snapshot"}
                snapshot_start = monotonic()
                await cloud_snapshots.save_index(db, repo.id, vector_service, lambda: metrics.update(heartbeat=monotonic()))
                metrics["timings"]["index_snapshot_seconds"] = monotonic() - snapshot_start

            # Update repository state
            repo.status = "ready"
            repo.total_files = len(file_records)
            repo.total_chunks = len(all_chunks)
            repo.last_indexed_at = datetime.utcnow()
            repo.error_message = None
            await db.commit()

            if settings.CLOUD_PILOT:
                cloud_snapshots.mark_loaded(repo)
            indexing_progress[repo_id] = {"status": "ready", "progress": 100, "step": "Repository ready for chat!"}

        except Exception as e:
            await db.rollback()
            await db.refresh(repo)
            repo.status = "failed"
            repo.error_message = "Indexing failed. Check storage capacity and retry." if settings.CLOUD_PILOT else str(e)
            await db.commit()
            indexing_progress[repo_id] = {"status": "failed", "progress": 0, "step": repo.error_message}
        finally:
            metrics["finished"] = monotonic()


@router.get("", response_model=List[RepositoryResponse])
async def list_repositories(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Repository).where(Repository.user_id == current_user.id).order_by(Repository.created_at.desc()))
    return result.scalars().all()


@router.post("/index-github", response_model=RepositoryResponse, status_code=status.HTTP_202_ACCEPTED)
async def index_github_repo(
    req: IndexGithubRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Normalize repo URL & branch
    try:
        clean_url, branch = GitService.normalize_github_url(req.github_url, req.branch or "main")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    repo_name = clean_url.split("/")[-1].replace(".git", "")
    if not repo_name:
        repo_name = "github-repo"

    storage_path = os.path.join(settings.STORAGE_DIR, uuid.uuid4().hex)

    key = (current_user.id, "github", clean_url, branch)
    async with admission_lock:
        if key in active_inputs:
            return await db.get(Repository, active_inputs[key])
        repo = Repository(
            user_id=current_user.id,
            name=repo_name,
            source_type="github",
            source_url=clean_url,
            storage_path=storage_path,
            default_branch=branch,
            status="pending"
        )
        db.add(repo)
        await db.commit()
        await db.refresh(repo)

        active_inputs[key] = repo.id
        background_tasks.add_task(process_repository_indexing, repo.id, key)
    return repo


@router.post("/upload-zip", response_model=RepositoryResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_zip_repo(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip files are supported")

    repo_name = Path(file.filename).stem[:255]
    temp_zip_path = os.path.join(settings.STORAGE_DIR, f"{uuid.uuid4().hex}.zip")
    storage_path = os.path.join(settings.STORAGE_DIR, uuid.uuid4().hex)

    digest = hashlib.sha256()
    try:
        with open(temp_zip_path, "wb") as buffer:
            size = 0
            while block := await file.read(1024 * 1024):
                size += len(block)
                if size > MAX_ZIP_SIZE_BYTES:
                    raise HTTPException(413, "ZIP exceeds the 50 MiB upload limit.")
                digest.update(block)
                buffer.write(block)

        key = (current_user.id, "zip", digest.digest())
        async with admission_lock:
            if key in active_inputs:
                return await db.get(Repository, active_inputs[key])
            success, msg = await asyncio.to_thread(GitService.extract_zip, temp_zip_path, storage_path)
            if not success:
                raise HTTPException(status_code=400, detail=msg)
            repo = Repository(user_id=current_user.id, name=repo_name, source_type="zip", source_url=None,
                              storage_path=storage_path, status="pending")
            db.add(repo)
            await db.flush()
            if settings.CLOUD_PILOT:
                await cloud_snapshots.save_source(db, repo.id, temp_zip_path)
            await db.commit()
            active_inputs[key] = repo.id
    except Exception:
        if os.path.isdir(storage_path):
            remove_checkout(storage_path)
        raise
    finally:
        if os.path.exists(temp_zip_path):
            os.remove(temp_zip_path)

    await db.refresh(repo)

    background_tasks.add_task(process_repository_indexing, repo.id, key)
    return repo


@router.get("/{repo_id}/status", response_model=RepoStatusResponse)
async def get_repo_status(
    repo_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Repository).where(Repository.id == repo_id, Repository.user_id == current_user.id))
    repo = result.scalars().first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    prog = indexing_progress.get(repo_id, {
        "status": repo.status,
        "progress": 100 if repo.status == "ready" else (0 if repo.status == "failed" else 50),
        "step": "Ready" if repo.status == "ready" else repo.status
    })

    return {
        "id": repo.id,
        "status": repo.status,
        "progress_percentage": prog.get("progress", 0),
        "current_step": prog.get("step", ""),
        **progress_metrics(repo),
        "error_message": repo.error_message
    }


def progress_metrics(repo):
    metrics = job_metrics.get(repo.id, {}) if repo.status != "pending" else {}
    now = monotonic()
    completed = repo.total_chunks if repo.status == "ready" else 0
    return {
        "processed_chunks": metrics.get("processed", completed),
        "total_chunks": metrics.get("total", completed),
        "elapsed_seconds": round(metrics.get("finished", now) - metrics["started"], 2) if metrics else None,
        "stalled": repo.status == "indexing" and now - metrics.get("heartbeat", now) > 180,
        "timings": metrics.get("timings", {}),
    }


@router.post("/{repo_id}/reindex")
async def reindex_repository(
    repo_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Repository).where(Repository.id == repo_id, Repository.user_id == current_user.id))
    repo = result.scalars().first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    from sqlalchemy import update
    changed = await db.execute(update(Repository).where(
        Repository.id == repo.id, Repository.status.in_(["ready", "failed"])
    ).values(status="pending", error_message=None))
    if changed.rowcount != 1:
        raise HTTPException(409, "Indexing is already in progress.")
    await db.commit()
    indexing_progress.pop(repo.id, None)
    background_tasks.add_task(process_repository_indexing, repo.id)
    return {"message": "Re-indexing started in background"}


@router.get("/{repo_id}/tree", response_model=List[FileTreeNode])
async def get_file_tree(
    repo_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Repository).where(Repository.id == repo_id, Repository.user_id == current_user.id))
    repo = result.scalars().first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    files_res = await db.execute(select(RepoFile).where(RepoFile.repo_id == repo.id).order_by(RepoFile.file_path))
    files = files_res.scalars().all()

    tree_nodes = []
    for f in files:
        tree_nodes.append({
            "path": f.file_path,
            "name": os.path.basename(f.file_path),
            "type": "file",
            "size_bytes": f.size_bytes,
            "language": f.language
        })

    return tree_nodes


async def indexed_file(db, repo, path):
    entry = await db.scalar(select(RepoFile.id).where(RepoFile.repo_id == repo.id, RepoFile.file_path == path))
    if entry and settings.CLOUD_PILOT:
        if repo.status != "ready":
            raise HTTPException(409, "Repository indexing has not completed.")
        await cloud_snapshots.ensure_source(db, repo)
    root = Path(repo.storage_path).resolve()
    target = (root / path).resolve()
    if not entry or not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(404, "File not found")
    return target


@router.get("/{repo_id}/file", response_model=FileContentResponse)
async def get_file_content(
    repo_id: str,
    path: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Repository).where(Repository.id == repo_id, Repository.user_id == current_user.id))
    repo = result.scalars().first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    full_path = await indexed_file(db, repo, path)
    normalized_path = path

    try:
        with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()

        lang = detect_language(normalized_path)
        return {
            "path": normalized_path,
            "content": content,
            "language": lang,
            "line_count": len(content.splitlines())
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read file: {str(e)}")


@router.post("/{repo_id}/explain-symbol")
async def explain_symbol(
    repo_id: str,
    req: ExplainSymbolRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Repository).where(Repository.id == repo_id, Repository.user_id == current_user.id))
    repo = result.scalars().first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    full_path = await indexed_file(db, repo, req.file_path)
    lines = full_path.read_text(encoding="utf8", errors="replace").splitlines()
    start_line, end_line = req.start_line, req.end_line
    if not 1 <= start_line <= end_line <= len(lines):
        raise HTTPException(422, "Select a valid range of source lines.")
    snippet = "\n".join(lines[start_line - 1:end_line])

    prompt = (
        f"Explain the following code snippet from `{req.file_path}` (Lines {start_line}-{end_line}) "
        f"clearly and concisely for a developer. Detail what it accomplishes, its inputs, outputs, and any important edge cases:\n\n"
        f"```\n{snippet}\n```"
    )

    explanation = ""
    try:
        async for token in LLMProvider.stream_completion(prompt=prompt, system_prompt="You are an expert code analyst."):
            explanation += token
    except ProviderUnavailable:
        explanation = "Model provider unavailable. Local source analysis follows.\n\n"
        async for token in LLMProvider._synthesize_snippet_explanation(req.file_path, start_line, end_line, snippet):
            explanation += token

    return {"explanation": explanation}


@router.delete("/{repo_id}")
async def delete_repository(
    repo_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Repository).where(Repository.id == repo_id, Repository.user_id == current_user.id))
    repo = result.scalars().first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    if repo.status in {"indexing", "pending"}:
        raise HTTPException(409, "Indexing is in progress.")

    # Clean disk files
    if os.path.exists(repo.storage_path):
        try:
            remove_checkout(repo.storage_path)
        except (OSError, ValueError) as exc:
            raise HTTPException(500, "Could not remove repository files.") from exc

    # Clean vector store and BM25
    VectorService().delete_collection(repo.id)
    BM25Service.delete_index(repo.id)
    VectorService.forget_cached_vectors(repo.id)
    job_metrics.pop(repo.id, None)
    indexing_progress.pop(repo.id, None)
    cloud_snapshots.forget_index(repo.id)

    await db.delete(repo)
    await db.commit()
    return {"message": "Repository and indexed vectors deleted successfully"}
