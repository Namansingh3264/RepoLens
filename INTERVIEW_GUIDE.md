# RepoLens system architecture

## Request flow

```mermaid
flowchart LR
    UI[React workspace] --> API[FastAPI + bearer JWT]
    API --> DB[(SQLite)]
    API --> Worker[In-process indexing task]
    Worker --> Source[Source snapshot]
    Source --> Parser[Tree-Sitter / line windows]
    Parser --> Dense[MiniLM or Gemini embeddings]
    Dense --> Vector[(Persistent Chroma)]
    Parser --> Sparse[BM25]
    Vector --> Fusion[Reciprocal rank fusion]
    Sparse --> Fusion
    Fusion --> Answer[Evidence excerpts or LLM]
    Answer --> Stream[SSE and saved messages]
    Stream --> UI
```

## Ingestion and indexing

An authenticated upload or public host URL produces a repository record and an independent storage directory. Remote ingestion downloads a bounded source snapshot. A missing branch can fall back to the default branch. Each compressed input is limited to 50 MiB, with at most 5,000 archive members and 150 MiB expanded. Paths, drive roots and symlinks are checked before extraction. The source scanner skips ignored paths, binaries and files larger than 500 KiB. One run indexes at most 500 files and 1,500 chunks. These limits can truncate large repositories. The server does not execute uploaded source.

Tree-Sitter queries identify functions and classes in Python, JavaScript, TypeScript, C++, Java and Go. Uncovered source is retained as module-level text. Other formats use 50-line windows with a 10-line overlap. Offsets into UTF-8 source bytes are decoded into text. Citations use one-based inclusive line ranges.

Metadata and imports are stored in SQLite. Chroma collections are scoped by repository ID. New collections record their embedding backend so searches use consistent dimensions. Dense search uses cosine similarity. BM25 tokenizes camel case and snake case. Both searches return ranked chunk IDs. Reciprocal rank fusion adds 1/(60 + rank) per matching ranked list, using one-based ranks. The chat path includes up to five fused chunks.

## Answers and source inspection

The default local mode streams direct evidence excerpts. Gemini, Groq and Ollama use their respective streaming protocols. In generated chat mode the server buffers paragraphs and checks citation paths and ranges against retrieval evidence before sending them to the browser. Range checks cannot establish the semantic truth of a claim. Weak dense matches are filtered, and missing evidence produces an abstention. Citation cards open the indexed source with highlighted lines. Symbol explanations read their selected range from the server copy.

## Graphs and evaluation

Python import strings resolve to repository-relative module files or package initializers. Relative JavaScript and TypeScript imports resolve against the importing file and supported index files. Static import patterns cannot reconstruct every runtime dependency. The graph supports pan, zoom, search and node inspection. README generation uses file metadata and a source inventory fallback.

Each benchmark query supplies full repository-relative expected paths. Precision@5 counts matching chunks across five slots, MRR uses the rank of the first match, and latency measures retrieval only. Results preserve retrieved filenames, individual hits, timing and expected paths. Runs saved by the upstream version retain that version's hit-rate calculation in the historical precision field.

## Data model

| Entity | Persistent data |
| --- | --- |
| User | Email, display name and bcrypt password hash |
| Repository | Owner, source, storage path, branch, status, index time and counts |
| RepoFile | Path, language, length, hash and extracted imports |
| ChatSession / ChatMessage | User and repository association, title, message order, text and citations |
| EvaluationRun / EvaluationResult | Repository, aggregate metrics, query-level rankings and latency |

## HTTP surface

All application routes below use the `/api` prefix. Signup and login are public. Protected handlers check the current user or the ownership of the associated repository/session.

| Group | Methods and paths |
| --- | --- |
| Auth | POST /auth/signup, POST /auth/login (form), GET /auth/me |
| Repository lifecycle | GET /repos, POST /repos/index-github, POST /repos/upload-zip, GET /repos/{id}/status, POST /repos/{id}/reindex, DELETE /repos/{id} |
| Source | GET /repos/{id}/tree, GET /repos/{id}/file?path=..., POST /repos/{id}/explain-symbol |
| Chat | GET and POST /chat/{repo}/sessions, GET /chat/sessions/{id}/messages, POST /chat/sessions/{id}/stream, DELETE /chat/sessions/{id} |
| Architecture | GET /repos/{id}/graph, POST /repos/{id}/generate-readme |
| Evaluation | POST /repos/{id}/eval/run, GET /repos/{id}/eval/history |

The root and /health endpoints describe the service and configuration. Run one API process with local storage. Progress and the sparse index cache are in process. Interrupted indexes are marked failed on startup and can be retried. Durable distributed jobs, shared multi-worker coordination and per-account disk quotas are outside the implementation.
