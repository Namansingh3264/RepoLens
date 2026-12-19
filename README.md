# RepoLens

**Intelligent Codebase Understanding Engine**

[Project repository](https://github.com/Namansingh3264/RepoLens)

![RepoLens landing page](docs/images/landing.png)

RepoLens turns a public source repository or local ZIP into a searchable workspace. Ask a question, inspect the retrieved lines, follow module imports, and evaluate retrieval against files you expect to find. Accounts, source files, embeddings and conversations live on your own backend.

## Run on Windows

Use Python 3.11, Node.js 20 or newer, and two PowerShell terminals. The first model download needs internet access. Allow several gigabytes for Python packages, model caches and indexes.

From the repository root in the first terminal:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For a **fresh checkout**, generate the ignored configuration once. Preserve the existing file and signing key when restarting an installation.

```powershell
if (-not (Test-Path .env)) {
    .\.venv\Scripts\python.exe -c "from pathlib import Path; import secrets; Path('.env').write_text(Path('.env.example').read_text().replace('SECRET_KEY=', 'SECRET_KEY='+secrets.token_urlsafe(48), 1))"
}
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

From the repository root in the second terminal:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1
```

Open [the workspace](http://127.0.0.1:5173). Create an account and choose **Connect Repository / Upload ZIP**. Once indexing reaches **ready**, open Chat, Architecture, Benchmarks or Docs. Interactive API schemas are available in [FastAPI docs](http://127.0.0.1:8000/docs).

This checkout already has a Python 3.11 environment, a generated local secret and MiniLM weights under `backend/data/models`. On this machine start Uvicorn directly using the environment above.

## Configuration

Read configuration relative to the backend working directory. Browser variables are public build inputs. Keep credentials exclusively in the backend environment.

| Variable | Purpose |
| --- | --- |
| APP_ENV | Environment label reported by the health endpoint |
| SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES | JWT signing secret, signing algorithm (HS256 by default) and token lifetime |
| ALLOWED_ORIGINS | Comma-separated exact browser origins for cross-origin clients |
| DATABASE_URL | Async SQLAlchemy connection URL. The verified configuration uses SQLite and aiosqlite |
| STORAGE_DIR, CHROMA_PERSIST_DIR | Persistent source checkout and dense index directories |
| EMBEDDING_MODEL_NAME | SentenceTransformer model identifier or local model directory |
| LLM_PROVIDER | `local`, `gemini`, `groq` or `ollama` |
| GEMINI_API_KEY, GEMINI_MODEL, GEMINI_EMBEDDING_MODEL | Google API credential and generation model. Remote embedding requests require REMOTE_EMBEDDINGS=true and explicit consent for each operation |
| GROQ_API_KEY, GROQ_MODEL | Groq API credential and generation model |
| OLLAMA_BASE_URL, OLLAMA_MODEL | Running Ollama service and installed model name |
| VITE_API_URL | API base including `/api`. Defaults to the same-origin proxy |

The credential-free local mode streams retrieved source excerpts. Generated natural-language answers require a working model provider. Chat reports provider failures and retains retrieved excerpts. Symbol explanations label local fallback output. A Gemini embedding request sends indexed text to Google. Keep REMOTE_EMBEDDINGS=false for local embeddings. With LLM_PROVIDER=groq, set GROQ_API_KEY only in backend/.env. The workspace requests confirmation before sending retrieved content to a remote provider. Accepted generated answers are labeled with the provider.

## Architecture and retrieval

React, Vite, GSAP, React Flow and the highlighted source viewer share one authenticated FastAPI service. SQLite stores ownership, inventory, sessions, messages and benchmark runs. Chroma persists chunk text, vectors and citation ranges. BM25 builds its sparse index from the same chunks and can restore it from Chroma after restart.

The [architecture guide](INTERVIEW_GUIDE.md) describes ingest limits, chunking, retrieval, source validation, graph resolution, scoring, routes and storage. The [development record](DEVELOPMENT_PROGRESS.md) contains executed checks and outstanding verification.

## Verification

In `backend`, run the unit suite with `.\.venv\Scripts\python.exe -m pytest`. To include the live workflow, start both development servers, set `$env:REPOLENS_LIVE_TESTS='1'` and rerun pytest. The workflow creates a disposable QA account and checks public downloads, ZIP ingestion, empty inputs, reindex, chat, citations, graph and benchmark history. Use a local test database.

In `frontend`, run `npm.cmd run build`, then `npm.cmd run preview -- --host 127.0.0.1 --port 4173`. With Chrome installed, install Playwright in the backend virtual environment and run `backend\.venv\Scripts\python.exe backend\tests\browser_workflow.py` from the repository root. The browser workflow creates local QA data. The production service worker supports offline shell navigation. Indexing, authentication and chat require the API.

## Deployment

The [RepoLens frontend](https://repolens-black.vercel.app) is deployed on Vercel Hobby. The [Render Free backend](https://repolens-api-dadh.onrender.com/health) serves the ONNX retrieval engine and Groq chat. Supabase Free stores accounts, chat and private repository snapshots. The [frontend health route](https://repolens-black.vercel.app/api/health) reaches the same worker. The [RepoLens source repository](https://github.com/Namansingh3264/RepoLens) retains the upstream history.

The local regression run on December 18 passed all 21 tests, including the Docker API workflow. Mobile Chrome loaded the public landing and login routes without horizontal overflow or console errors. The public PWA manifest returned HTTP 200. Live Groq generation through Docker has been verified using `openai/gpt-oss-20b`. The client receives source citations first, followed by generated paragraphs as they pass the citation check. From the repository root, run `backend\.venv\Scripts\python.exe backend\tests\live_model_review.py --base http://127.0.0.1:8080/api --smoke` for the opt-in public-source check. This uses the configured Groq account's token allowance. File and line checks verify the cited location. Chat withholds a paragraph if a sentence attributing exception behaviour cannot be found in its cited lines. Other explanations remain generated interpretations. For example, timestamp expiry alone does not establish replay prevention.

**Local Docker.** Configure `backend/.env` first, start the Docker engine and run `docker compose up --build` from the root. Nginx serves the frontend on localhost:8080 and proxies API streams to FastAPI. Compose mounts `backend/data` for SQLite, repository snapshots, Chroma and the model cache. The container API binds to localhost:8001 by default. Override REPOLENS_API_PORT if needed. Native Windows and Compose use separate default databases, checkouts and Chroma directories. Use a consistent backup of the database and data directories when moving an installation.

**Vercel frontend.** Select `frontend` as the root, Vite as the framework, `npm run build` as the build command and `dist` as the output. Set `VITE_API_URL` to your own HTTPS backend followed by `/api`, and add the frontend origin to `ALLOWED_ORIGINS`. Rebuild after changing the API address. The checked-in rewrite handles SPA navigation.

Render Free can sleep while idle and has ephemeral local disk. Supabase Free can pause after inactivity. The pilot shares its database quota between relational data and snapshot parts. The [capacity probe](backend/tests/cloud_capacity_probe.py) exercised 1,500 synthetic chunks within 512 MiB. Production concurrency and sustained throughput have not been measured. [Render limits](https://render.com/docs/free) and [Supabase quotas](https://supabase.com/pricing).

**Render and Supabase pilot.** The [Render blueprint](render.yaml) selects Free and builds the cloud-only ONNX image. Configure the database session-pooler URI as `SUPABASE_DB_URL` and the Groq credential as `GROQ_API_KEY` in the service's secret environment. The blueprint generates a signing secret. Keep it stable across deployments. Accounts, chat, original source archives and compressed vector batches use the private `repolens_private` PostgreSQL schema and share the database quota. The worker restores checkouts and indexes on demand.

**Production verification, December 19, 2026.** Registration, login, ZIP ingestion, Groq streaming and the citation to `fees.py` lines 1-2 passed on Render. After Render replaced the worker, the same account recovered its chat history and exact source bytes and received a new model-generated answer through Vercel. Public GitHub ingestion indexed nine files from `pypa/sampleproject`. Mobile Chrome reached chat and displayed the saved repository on the dashboard with zero console or page errors. Both test repositories were deleted.

## Maintainer

RepoLens is developed and maintained by [Naman Singh](https://github.com/Namansingh3264). Report issues in the [RepoLens issue tracker](https://github.com/Namansingh3264/RepoLens/issues).

## Attribution

Derived from [Code_Chat_AI](https://github.com/Saurabh2005695/Code_Chat_AI). The original repository states **“MIT License. Designed and developed by Saurabh.”** The cloned revision contains this statement in its README and no standalone license file.

## Workspace screenshots

![Source citation viewer](docs/images/citation-viewer.png)

![Repository architecture graph](docs/images/architecture.png)
