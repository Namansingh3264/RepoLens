from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.config import settings
from app.core.admission import guard_api
from app.core.upload_limit import UploadBodyLimit
from sqlalchemy import text, update
from app.database import engine, Base
from app.api import api_router
from app.models import User, Repository, RepoFile, ChatSession, ChatMessage, EvaluationRun, EvaluationResult

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables on startup
    async with engine.begin() as conn:
        if settings.CLOUD_PILOT:
            from app.services.cloud_snapshots import SnapshotPart
            await conn.execute(text("CREATE SCHEMA IF NOT EXISTS repolens_private"))
            await conn.execute(text("REVOKE ALL ON SCHEMA repolens_private FROM PUBLIC"))
            # This private schema is outside Supabase's default exposed Data API schemas.
            if await conn.scalar(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')")):
                await conn.execute(text("REVOKE ALL ON SCHEMA repolens_private FROM anon, authenticated"))
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(update(Repository).where(Repository.status.in_(["pending", "indexing"])).values(
            status="failed", error_message="Indexing was interrupted. Reindex to retry."
        ))
    yield
    # Cleanup on shutdown if needed
    await engine.dispose()

app = FastAPI(
    title="RepoLens API",
    description="RAG-based Developer Assistant - Chat with your Codebase with Hybrid Retrieval & Exact Citations",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(UploadBodyLimit)
app.middleware("http")(guard_api)

# Configure CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "app_env": settings.APP_ENV,
        "llm_provider": settings.LLM_PROVIDER,
        "embedding_model": settings.EMBEDDING_MODEL_NAME
    }

@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "Welcome to RepoLens API",
        "docs_url": "/docs",
        "health_url": "/health"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
