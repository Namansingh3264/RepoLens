"""Low-volume, single-worker API admission and outbound data disclosure."""
from collections import OrderedDict
from time import monotonic
from urllib.parse import urlsplit

from fastapi import Request
from starlette.responses import JSONResponse

from app.config import settings


class WindowLimiter:
    def __init__(self, capacity=4096):
        self.entries = OrderedDict()
        self.capacity = capacity

    def allow(self, key, limit, now):
        window = int(now // 60)
        # Windows expire together. Refuse new keys when full instead of evicting active limits.
        while self.entries and next(iter(self.entries.values()))[0] < window:
            self.entries.popitem(last=False)
        if key not in self.entries and len(self.entries) >= self.capacity:
            return False
        _, count = self.entries.get(key, (window, 0))
        if count >= limit:
            return False
        self.entries[key] = (window, count + 1)
        return True


limiter = WindowLimiter()


def external_destinations(path):
    indexing = path.endswith(("/index-github", "/upload-zip", "/reindex"))
    retrieval = path.endswith(("/stream", "/eval/run"))
    generation = path.endswith(("/stream", "/explain-symbol", "/generate-readme"))
    destinations = []
    if (indexing or retrieval) and settings.GEMINI_API_KEY and settings.REMOTE_EMBEDDINGS:
        destinations.append("Google Gemini embeddings")
    provider = settings.LLM_PROVIDER.lower()
    remote_ollama = urlsplit(settings.OLLAMA_BASE_URL).hostname not in {"localhost", "127.0.0.1", "::1", "host.docker.internal"}
    if generation and (provider in {"groq", "gemini"} or provider == "ollama" and remote_ollama):
        destinations.append(provider.capitalize())
    return destinations


async def guard_api(request: Request, call_next):
    path = request.url.path.rstrip("/")
    if request.method == "POST" and path.startswith("/api/"):
        destinations = external_destinations(path)
        if destinations and request.headers.get("X-RepoLens-External") != "allow":
            detail = "This operation can send repository content or your question to " + ", ".join(destinations) + ". Allow this request?"
            return JSONResponse({"detail": detail}, status_code=428)
        if path.startswith("/api/auth/"):
            group, limit = "auth", 20
        elif path.endswith(("/index-github", "/upload-zip", "/reindex")):
            group, limit = "index", 12
        else:
            group, limit = "write", 60
        peer = request.client.host if request.client else "unknown"
        if not limiter.allow((peer, group), limit, monotonic()):
            return JSONResponse({"detail": "Request limit reached. Retry in one minute."}, 429, headers={"Retry-After": "60"})
    return await call_next(request)
