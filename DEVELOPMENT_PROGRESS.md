# RepoLens development progress

Working branch: `repolens-development`. Reference: Saurabh2005695/Code_Chat_AI. The upstream README states MIT License and attributes the project to Saurabh. This checkout contained no separate license file. The attribution is preserved in README.md.

## Phase record

| Phase | Outcome |
| --- | --- |
| 1. Source audit | Inspected routes, storage models, indexing and model services, React screens, PWA, environment, build and deployment files. API inventory and architecture are in INTERVIEW_GUIDE.md. |
| 2. Windows setup | Managed Python 3.11 environment, dependencies, private JWT key, MiniLM weights, SQLite, persistent Chroma, Vite and FastAPI configured. Native services run on loopback. |
| 3. Baseline | The eight original tests passed after baseline repairs. Before visual redesign, a separate live workflow passed in 120.50 seconds using a ZIP and two public GitHub repositories. |
| 4. Backend | Repaired Unicode AST slices, sparse tokenization, tiny corpora, sparse cache restoration, bounded downloads and archive expansion, independent storage IDs, source containment, threaded embedding, failed/retried indexing, citation range checks, exact-path benchmark scoring and Windows cleanup. |
| 5. Branding | RepoLens title, navigation, logo, manifest, icons, account screens, CI, package metadata and documentation updated. Legacy browser storage keys and native SQLite filename preserve existing data. |
| 6. Interface | GSAP hero and ScrollTrigger card reveals, responsive wireframe illustration, local fonts, workspace surfaces, collapsible chat sidebar, source cards, graph styling, saved benchmark runs, loading states and reduced motion. |
| 7. QA | Native API, real ingestion, live browser checks and the production build executed. Results below. |
| 8. Deployment | README, architecture guide, Vercel routes and Compose configuration prepared. Both Linux x86-64 images built and started. The live workflow passed through Nginx into the containerized API. |

## Executed verification

| Area | Evidence |
| --- | --- |
| Authentication | Signup, OAuth2 form login, current user, profile, logout and JWT verification passed. A second account was denied access to source, conversation history and evaluation history owned by the first. |
| Repository lifecycle | Authenticated ZIP and GitHub ingestion, progress, indexed source reads, reindex, invalid URL rejection, empty ZIP failure and deletion passed. Public sources were octocat/Hello-World and pallets/markupsafe. |
| RAG | Real local 384-dimensional MiniLM embeddings, Chroma, BM25, fused retrieval, streaming excerpts, exact source-range checks, symbol explanation, session history and deletion exercised. |
| Architecture | Checked a resolved import edge, generated source inventory and inspected a node in React Flow. |
| Benchmarks | Ran user-defined queries, checked exact precision arithmetic and saved run history. Submitted a benchmark from Chrome. |
| Provider adapters | Four transport-level tests passed for Gemini SSE, Groq SSE, Ollama NDJSON and provider failure reporting. Live cloud and local-model generation remain unverified. |
| Browser | Chrome production workflow passed at 1440×900, 768×1024 and 390×844 for landing layout. Mobile signup/upload, desktop chat, citation viewer, graph, benchmark submission, service-worker activation and offline landing passed. The expanded workflow also passed Ctrl+K, generating documentation from the command palette, switching themes, opening the profile and signing out. Zero captured console errors or uncaught page errors in the passing workflow. |
| Build | Vite production build passed. The lazy-loaded chat chunk is approximately 662 kB minified and triggers a bundle-size warning. Native dev landing also rendered with animation enabled. |
| Test runs | Final combined suite: 18 passed in 38.95 s, three dependency deprecation warnings. Pytest ran on Windows and the live integration test targeted the rebuilt Docker stack through Nginx. The earlier native run passed 14 tests before the additional provider tests. |
| Deployment | Compose configuration validated. Both local images built and both containers started. A ZIP larger than 2 MiB passed the proxy; the API indexed the two source files and excluded the binary member. Vercel and the proposed cloud VM were not deployed. |

## Known limits and open verification

- Credentials and model installation are pending user direction for live provider verification. Local mode returns source excerpts. Generated paragraphs are filtered by citation range; semantic faithfulness still requires review.
- Free hosting on existing local hardware is verified. Oracle's Always Free VM is a documented cloud option; account eligibility, regional capacity and ARM deployment were not tested.
- Device-specific install prompts, actual iOS home-screen installation and cloud deployment remain unverified.
- Use one backend worker and persistent storage. Per-account disk quotas and distributed work scheduling are outside this implementation.
- Chat shows provider-unavailable feedback; snippet explanations explicitly identify local fallback output. Historical upstream evaluation runs retain their original metric definition.


## Current local entry points

- Native development workspace: http://127.0.0.1:5173
- Native production preview: http://127.0.0.1:4173
- Local Docker deployment: http://127.0.0.1:8080
- Native and container API docs: http://127.0.0.1:8000/docs and http://127.0.0.1:8001/docs

The native and container installations use separate databases and repository indexes. Local test accounts and fixtures reside in ignored application data. No cloud account, billing change or production deployment was made.

## December 18 release work

Configured Groq in the ignored backend/.env. Live verification requires a valid free-tier credential.

Verified exclusive container, mount and image references. Removed repolens-qa-ollama, repolens-qa-models and ollama/ollama:latest. Both RepoLens containers were retained. Previous bundle verification reduced the chat route to 103.86 kB minified (27.75 kB gzip). The Vercel Hobby project repolens exists, with frontend as its root.

Published release 492ea5f to Namansingh3264/RepoLens main. GitHub returned the same commit SHA. Gitleaks scanned all four upstream commits and the staged release with zero findings.

The final Windows pytest run against the local Docker API passed 21 tests in 44.62 seconds with two Tree-Sitter deprecation warnings. The live-workflow fixture explicitly opts into external generation for its synthetic and public inputs. The ignored environment file has no Groq key. Generated Groq text, live provider streaming and semantic citation accuracy remain unverified.

Vercel Hobby production deployment dpl_J6eWXzKF2WoMVbKhWCxiBDR3u8WE is Ready at https://repolens-black.vercel.app. At 390 by 844 pixels Chrome rendered / and /login with HTTP 200, no horizontal overflow, no page errors and no console errors. The manifest returned JSON with HTTP 200. /api/health returned the configured JSON with HTTP 503. Public end-to-end API workflows await a backend.

The observed local backend peak was approximately 888 MiB. Render Free has ephemeral disk and a 512 MiB instance limit. Smaller ONNX model weights alone cannot preserve SQLite, Chroma and repository snapshots across restarts. The existing local Docker deployment retains those files. No compatible persistent cloud host was provisioned and no billing or paid services were activated.

### Live Groq verification

Groq accepted the locally configured credential. Its model endpoint did not list the previous Llama model, and generation returned HTTP 404 for that model. Switched the environment and example model to openai/gpt-oss-20b, rebuilt the backend, and verified container health. The credential stays in backend/.env.

The paced Docker smoke run on pallets/markupsafe and pallets/itsdangerous completed nine questions. Four answers were generated by Groq (library purpose, escape execution flow, Signer.sign and data authentication). Each streamed three paragraph events. Four questions received a grounding abstention (architecture, dependencies, running the project and private billing). One bug query had no retrieved evidence. All supplied citation previews matched the file viewer at the cited lines, and all generated inline references were within the supplied ranges. An earlier unpaced run had a provider error.

Manual review confirmed the main escape branches and signed-value round trip. Some assertions were broader than their evidence. In particular, the model conflated a payload decoding exception with a signature verification failure. The prompt now asks for sentence-level evidence, but semantic accuracy still requires review. Final regression against the Groq-configured Docker stack passed 21 tests in 32.83 seconds with two Tree-Sitter deprecation warnings. Live generation was exercised locally. The public Vercel site still requires a persistent API host.

### Grounding follow-up and production checks

Groq integration was already published in cc14f14. The chat stream now checks recognized exception-behaviour statements against text inside the actual cited line ranges before emitting or saving a paragraph. Two targeted regression tests passed, including rejection of the signature/payload mix-up and a correct statement attributed to the wrong line. On the rebuilt local Docker backend, a live ItsDangerous authentication query streamed three Groq paragraphs with valid source references and no erroneous BadPayload claim. It still overstated replay protection. The exception check does not validate arbitrary security conclusions.

The public landing, login and manifest returned HTTP 200. The public health probe returned the configured HTTP 503. Public login, indexing, streaming and persistence tests remain blocked. No backend URL or billing account was configured.

Further hosting checks found that Northflank requires a payment method and explicitly advises against its Developer Sandbox for production. Modal Starter bills consumption beyond included credits. The ClawCloud Run console was unreachable. No production service with verified compatible resources, persistent storage and a zero-billing configuration was established. Reducing embedding memory alone would not resolve disk durability. [Northflank billing](https://northflank.com/docs/v1/application/billing/pricing-on-northflank) and [Modal pricing](https://modal.com/pricing).

### Cloud-only capacity evaluation

An isolated Linux Docker container ran with a 512 MiB memory limit, swap disabled, no host mounts, no published ports and no provider credentials. With the API modules imported, the AVX2 quantized MiniLM ONNX weights (23,046,789 bytes), a 256-token limit, batches of four, masked mean pooling and L2 normalization produced 384-dimensional embeddings. Chroma indexed 128 synthetic source chunks and retrieved the expected tax function. The kernel reported a 333 MiB peak for the container. This establishes CPU inference feasibility for that workload.

For a small cloud pilot, Supabase Free offers 500 MB of Postgres storage, 1 GB of object storage and 5 GB of egress. Render Free can suspend a service for high outbound traffic to external databases or storage. Supabase can pause inactive free projects after one week. Keep accounts and history in Postgres and use private, versioned objects for original source and index data. A deployment would need an async Postgres driver, atomic publication of the version after all objects exist, and verified recovery after local disk loss. No application data was transferred. [Supabase plans](https://supabase.com/pricing) and [Render Free limitations](https://render.com/docs/free).

The larger probe exercised RepoLens's index and hybrid search methods with 1,500 synthetic chunks across 500 logical files. It exported documents, IDs, metadata and computed vectors in batches, deleted the local collection and BM25 index, recreated Chroma, restored the vectors without re-embedding, and found the expected file through hybrid retrieval. The gzip export was 5,403,379 bytes and peak memory was 274.8 MiB in that independent run. The archive stayed in the disposable container. This was a logical round trip, not a remote upload, a cloud restart or a multi-user load test. From the repository root the probe can be reproduced with:

```powershell
Get-Content -Raw backend/tests/cloud_capacity_probe.py | docker run --rm -i --memory 512m --memory-swap 512m -e TOKENIZERS_PARALLELISM=false repolens-backend python -
```

### Cloud pilot implementation and deployment checkpoint

The cloud image embeds the pinned ONNX weights and tokenizer 0.22.2. Private PostgreSQL tables hold source archives in 1 MiB parts and compressed Chroma batches alongside ownership and chat records. Restores use stored vectors and original source bytes. The pilot uses Supabase's database quota for snapshots, without a separate Storage bucket.

Two isolated 512 MiB workers tested the deployment path against PostgreSQL 16 over TLS. The first registered a user, logged in, uploaded and indexed a ZIP, and returned an SSE response with a citation. Its filesystem was discarded. The second logged in, recovered chat history, restored source and vectors, returned the same source and citation, and deleted the fixture. Both phases passed using excerpt mode. This was an isolated database, not the hosted Supabase project.

On December 19 Render returned HTTP 200 with valid=true and no validation errors for render.yaml. The Groq credential is present locally. No Supabase pooler URI or management token was available in the deployment environment. Render deployment, Vercel cutover and public restart verification remain pending. The existing frontend URL is https://repolens-black.vercel.app. No payment method or billing was enabled.

The configured session-pooler endpoint was subsequently reached using full hostname verification and the public Supabase CA. PostgreSQL rejected the login because the URI still contained the example password. Added the official CA to the database TLS context. No database records were created by this check.

### Public pilot deployed and verified, December 19, 2026

Authenticated to the dedicated Supabase session pooler using full TLS verification. Created Render Free service srv-dcj1s8jtqb8s73b1aib0, deploying backend revision 5da6e0f with manual deploys. Health returned HTTP 200, production, Groq and quantized ONNX MiniLM. Supabase held the ready ZIP repository, one private source part and two private index parts. Runtime credentials were supplied only to the backend.

Frontend: https://repolens-black.vercel.app
Backend health: https://repolens-api-dadh.onrender.com/health
Vercel health proxy: https://repolens-black.vercel.app/api/health

Vercel deployment dpl_G95G6ZNKaVPRuvhvfLku3VnuRtfU was promoted to the existing production domain. VITE_API_URL points to the public Render API. The browser connects directly for normal requests and Vercel also forwards same-origin API routes.

The prepare phase of cloud_restart_smoke.py passed against Render with origin=model after signup, login, ZIP ingestion and ONNX indexing. Render accepted the restart and replaced instance mrnbt with 6jj6k. The verify phase passed against the Vercel API with origin=model: login, prior chat history, exact source, a new SSE answer and the fees.py line 1-2 citation. The restored fixture was deleted. A separate public GitHub ingestion through Vercel reached ready with nine files and was deleted. Landing, login and proxied health returned HTTP 200. A mobile Chrome login reached /chat and the dashboard displayed the saved repository; direct cross-origin login returned 200 and no console or page errors were captured. An earlier browser check incorrectly expected login to navigate directly to /dashboard; the corrected check used the application's /chat route.

Deployment expenditure was zero. No billing or payment method was enabled. A disposable smoke-test account remains. The earlier 21-test regression was not repeated.
