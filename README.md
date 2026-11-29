# RFP Workbench

Turns IT-services RFPs into a structured workspace (Overview, Scope, Eligibility, Pricing, Penalties, SLAs, Q&A, Case Studies) with citations,
search and a case study knowledge base. See `requirements.md`, `spec.md`, `design.md` and `ai-models.md`.

**Build status:** Phases 1–4 of 10 done — see [Phases](#phases).

## Prerequisites

- Docker Desktop (or Docker Engine + Compose v2) with **at least 8 GB** memory allocated.
- [Ollama](https://ollama.com) installed **natively** on the host (not in Docker), so it can use the GPU.
- Node 20+ only if you want to run the frontend outside Docker.
- Linux hosts: `sudo sysctl -w vm.max_map_count=262144` (OpenSearch).

## First run

```bash
cp .env.example .env
ollama pull qwen3:8b                     # laptop LLM (see "Choosing the laptop model" below)
docker compose up --build -d             # db, opensearch, valkey, api, workers, beat, frontend
docker compose exec api alembic upgrade head          # also runs automatically when the api starts
docker compose exec api python -m app.search.setup    # also runs automatically when the api starts
docker compose exec api python -m app.seed            # starter departments, users, common questions (also retires removed ones)
docker compose exec api python -m app.ai.prefetch     # download Docling + embedding + rerank models (~3.5 GB, once)
docker compose exec api python -m app.ai.check        # verify every AI purpose responds
```

Open:

| What | URL |
|---|---|
| App | http://localhost:5173 |
| API docs (OpenAPI) | http://localhost:8000/api/v1/docs |
| Health | http://localhost:8000/api/v1/health |
| OpenSearch | http://localhost:9200 (security disabled — laptop only) |
| OpenSearch Dashboards (optional) | `docker compose --profile tools up -d opensearch-dashboards` → http://localhost:5601 |

The first `docker compose up --build` builds the backend image (LibreOffice, CPU PyTorch, Docling: ~4 GB) and
the frontend container runs `npm install` on first start. Both take a few minutes.

## Choosing the laptop model

The `laptop` profile in `config/models.yaml` uses **`qwen3:8b` with a 16K context** (~7.6 GB in Ollama), which
fits a 24 GB laptop alongside Docker. On 32 GB+ machines, `ollama pull qwen3:14b` and point the five text
purposes (`extract`, `answer`, `suggest`, `rationale`, `fast`) at `qwen3-14b-local` (~12 GB; better accuracy on
complex tables). On 16 GB machines keep `qwen3:8b` but set its `context_window` to 8192. Restart the workers after
changing the file. No code changes are needed (ai-models.md §11).

## AI models

All AI calls go through `backend/app/ai/` by **purpose** (`extract`, `answer`, `suggest`, `rationale`, `fast`,
`embed`, `rerank`); `config/models.yaml` maps each purpose to a model. Setup → **AI models** shows the active
profile, the model per purpose, whether any data leaves the network, the embedding spaces and the search outbox.

- **Switch a model for one purpose:** add it under `overrides:` (e.g. `overrides: { answer: claude-sonnet }`) or
  edit the profile. The API and workers re-read the file on their next call; run `python -m app.ai.check`.
- **Switch profile:** set `MODEL_PROFILE=cloud-gpu|cloud-api` (+ endpoints / API keys) in `.env`, then
  `docker compose up -d`.
- **Switch the embedding model to a different space** (e.g. Qwen3-Embedding): point `embed` at it. Within a minute the
  embed worker creates new indexes and re-indexes everything in the background (progress in Setup → AI models);
  search keeps using the current indexes until both aliases swap in one step. The old indexes are kept 7 days
  (rollback = swap the aliases back: `POST /_aliases`). Re-check `QA_DUP_HIGH` / `QA_DUP_LOW` afterwards.
- Local models (`MongoDB/voyage-4-nano` embedder, `cross-encoder/ms-marco-MiniLM-L12-v2` reranker) run inside the API and workers on CPU and are
  cached in `../pps-data/hf` (the `DATA_DIR` folder). `python -m app.ai.check` interpretation: **FAIL** = the purpose can't serve requests;
  **WARN** = it responds, but the test answer looks wrong (a quality signal for the chosen model).

### Walkthrough: switching models by configuration only (AC-10)

1. **One purpose, locally:** `config/models.yaml` has an optional `llama31-8b-local` entry (`ollama pull llama3.1:8b`).
   Set `overrides: { answer: llama31-8b-local }`, restart `api` and `worker-llm`
   (`docker compose restart api worker-llm`), and check **Setup → AI models**: `answer` shows the override.
   `docker compose exec api python -m app.ai.check` tests every purpose; an **Ask** in Search now answers with
   Llama (the answer's model is shown). Set `overrides: {}` to go back. No code changes.
2. **Production in the cloud, API models** (`cloud-api`): set `MODEL_PROFILE=cloud-api`, `ANTHROPIC_API_KEY` and
   `VOYAGE_API_KEY` in `.env`, then `docker compose up -d`. Setup → AI models marks purposes whose data leaves the
   network. Embedding moves to a new space (`voyage4-cloud`): the embed worker re-indexes everything in the
   background and swaps the search aliases when done; search keeps working meanwhile.
3. **Production in the cloud, own GPUs** (`cloud-gpu`): set `MODEL_PROFILE=cloud-gpu` and `VLLM_URL` (and
   `VLLM_API_KEY`), plus `EMBED_URL` / `RERANK_URL` if you serve the GPU embedder and reranker; `docker compose up -d`.
4. After any switch: run `python -m app.ai.check`; if the embedding model changed, re-check `QA_DUP_HIGH` /
   `QA_DUP_LOW` (question duplicate thresholds) once the re-index finishes.

## Everyday commands

```bash
docker compose up -d                                  # start everything
docker compose logs -f api worker-embed               # follow logs
docker compose exec api alembic upgrade head          # apply migrations
docker compose exec api alembic revision --autogenerate -m "..."   # new migration after model changes
docker compose exec api python -m app.search.setup    # templates, indexes, aliases, RRF pipeline (idempotent)
docker compose exec api python -m app.search.rebuild  # rebuild the search index from PostgreSQL
docker compose exec api python -m app.seed            # idempotent seed
docker compose exec api python -m app.ai.check        # ping every AI purpose (or: app.ai.check extract embed)
docker compose restart worker-ingest worker-embed worker-llm beat   # after backend code changes (Celery doesn't hot-reload)
docker compose down                                   # stop (add -v to delete all data)
```

### Frontend

The `frontend` container runs Vite on port 5173 and proxies `/api` to the `api` service. API types are
generated from FastAPI's OpenAPI schema — never hand-write them:

```bash
# inside Docker (no local Node needed)
docker compose exec -e API_URL=http://api:8000 frontend npm run gen:api
docker compose exec frontend npx tsc -b --noEmit      # type check

# or locally, with the API on localhost:8000
cd frontend && npm install && npm run gen:api && npm run dev
```

Run `gen:api` after any change to backend request/response schemas and commit `src/api/schema.d.ts`.

Checks (no automated test suite this phase):

```bash
cd frontend
npm run lint          # ESLint + lint:styles
npm run lint:styles   # "styling only through tokens": no literal colours/px/fonts outside src/styles/tokens.css
npx tsc -b --noEmit   # type check
```

UI rules: every screen starts from its mapped pattern in `style-guide/STYLE_NOTES.md` §3 and uses only the base
components in `frontend/src/components/` and the tokens in `frontend/src/styles/tokens.css`. The live showcase is at
http://localhost:5173/dev/styleguide.

## Users and roles (dev)

There is no login in this phase. Users are managed in **Setup › Users** (seeded from `config/users.yaml`) and are chosen with the **Switch user**
control in the header, which sends `X-User-Id` on every request. The API enforces the permission matrix in
`backend/app/auth/permissions.py` (spec §2.2); the UI hides actions the user can't perform.

| User | Roles |
|---|---|
| Asha Rao (`u-asha`) | Bid Team |
| Vikram Shah (`u-vikram`) | Delivery |
| Meera Iyer (`u-meera`) | Practice + Delivery |

## Architecture in one paragraph

FastAPI (`api`) and Celery workers (`worker-ingest`, `worker-embed`, `worker-llm`, `beat`) share one image and
codebase. PostgreSQL is the source of truth. OpenSearch is a derived index: services write `search_outbox` rows in
the same transaction as their change, and the `embed` worker drains them (embed → bulk index) every 5 seconds.
Aliases `rfpw-chunks` / `rfpw-questions` point at the active embedding space's physical indexes. All AI calls go
through `backend/app/ai/` by purpose; models are chosen in `config/models.yaml`.

## Layout

```
config/            models.yaml, users.yaml, seed/
backend/app/       main.py, settings.py, auth/, api/, schemas/, db/, services/, search/, ai/, workers/, ...
backend/alembic/   migrations (schema changes only through Alembic)
frontend/src/      api/ (generated types + client), auth/, components/, layout/, features/, styles/tokens.css
style-guide/       style-guide.pdf, reference-screens/, STYLE_NOTES.md (rules, patterns, screen mapping, decisions)
samples/           sample RFPs and case studies (git-ignored)
../pps-data/       local object storage and model caches, outside the repo (DATA_DIR in .env)
```

## Phases

| # | Phase | Status |
|---|---|---|
| 1 | Foundation: compose stack, DB schema, search setup, outbox/indexer skeleton, auth + permissions, Celery + jobs, React shell, seed | **Done** |
| 2 | Style guide → `STYLE_NOTES.md`, tokens, base components, `/dev/styleguide` | **Done** |
| 3 | AI layer: registry, gateway, embedders, rerankers, `python -m app.ai.check`, Setup → AI models | **Done** |
| 4 | Document ingestion + viewer | **Done** |
| 5 | Search + Key Considerations | **Done** |
| 6 | Extracted screens: Overview, Scope, Eligibility, Pricing, Penalties, SLAs | **Done** |
| 7 | Setup + Q&A: common questions, departments, users; answering, manual + AI-suggested questions, duplicates, Word export | **Done** |
| 8 | Case study library: zip batches, duplicates/versions, cards with practice departments, library + detail, archive | **Done** |
| 9 | Case Studies tab: matching, coverage, rationale, map/dismiss, re-run | **Done** |
| 10 | Hardening: restart policies, stale-job clean-up, search-outage messages, progress for Q&A/matching, role (AC-11), model-switch (AC-10), search/KC (AC-7) and style (AC-12) checks. Laptop memory/performance tuning skipped: the laptop is for development and demos; production runs in the cloud | **Done** |

### Checking phase 1

1. `docker compose up -d` and open http://localhost:5173.
2. **Switching users changes visible actions:** as Asha (Bid Team) the Proposals page shows **New proposal** and
   Setup → Common questions shows **Add common question**; as Vikram (Delivery) neither appears; as Meera
   (Bid Team) Setup → Departments and Users show their edit actions; (Practice) the Library shows its Practice-only actions. The API rejects the
   same actions: `curl -X POST -H 'X-User-Id: u-vikram' -H 'content-type: application/json' -d '{"name":"x"}' localhost:8000/api/v1/proposals` → 403.
3. **A dummy job shows progress:** Developer tools → **Run dummy job**; the progress bar advances every 3 s to Done.
4. **OpenSearch indexes and aliases exist:** `curl localhost:9200/_cat/aliases?v` lists `rfpw-chunks` and
   `rfpw-questions`; `curl localhost:9200/_search/pipeline/rfpw-hybrid-rrf` returns the RRF pipeline;
   `/api/v1/health` reports all of them as `true`.

### Checking phase 2

1. Open http://localhost:5173/dev/styleguide (sidebar → **Design system**) next to `style-guide/style-guide.pdf`:
   the six brand colours, the type scale (28/34, 18/24, 15/20, 14/22, 12/18), the spacing scale (4–48), radii,
   buttons, citation chips and the five status badges match pages 1–3; the evidence patterns match page 5.
2. Open `style-guide/reference-screens/index.html` in a browser next to the app: the shell (232 px dark nav, 68 px
   header with user switcher), page header, metric cards, filter toolbar, tables and tabs match.
3. Try the overlays on the showcase page: dialog, citation drawer (Esc closes), toasts, tooltip; Tab through the
   page to see the 3 px focus outline.
4. `cd frontend && npm run lint:styles` reports `styles: OK (tokens only)`.

## Documents and processing

Upload PDF, DOCX or DOC files on a proposal's **Documents** tab (Bid Team). One combined PDF works as well as
separate files: the document *kind* (Main RFP, Annexure, Pricing format, Contract, Addendum, Other) is suggested
automatically, can be changed, and is only a label and a ranking hint — every step searches all documents.

Each document runs **convert → parse → chunk → index → classify** in the background (Processing details shows each
step; failed steps can be retried on their own):

- **convert:** DOC/DOCX → PDF with LibreOffice (stable page numbers for citations); PDFs are copied.
- **parse:** page text from the PDF text layer (pypdfium2) + structure from Docling with **OCR off**, in 20-page
  batches. Documents averaging < 10 characters per page are flagged *No text (possibly scanned)* and skipped; the
  structure is saved as `parsed.json` so chunking can be re-run without re-parsing.
- **chunk:** ~500-token passages under their heading path (derived from section numbers, so Part B / annexure
  numbering restarts are handled), tables as compact Markdown (header row repeated when split); page
  headers/footers and table-of-contents lines dropped. Unchanged chunks keep their id and aren't re-embedded.
- **index:** chunks go to OpenSearch through the outbox; the step completes when they're searchable.
- **classify:** the `fast` model suggests the kind from the filename + first two pages (never overrides a user's choice).

Timing on the 333-page sample (CPU in Docker, laptop): parse ~12 min, chunk seconds, index ~4 min.
**Reprocess** (workspace header) re-runs all documents from a chosen step; "Split into passages" takes seconds.

The viewer (eye icon, or any citation chip later) opens the canonical PDF at a page and highlights the quoted text;
"Full page" opens `/documents/{id}/view?page=…&q=…`.

### Checking phase 4

1. Create a proposal, open **Documents**, upload `samples/ITMS for Bihar_RFP Part A.pdf` plus any DOCX (e.g. a
   pricing annexure). Processing details shows each step; the PDF reaches *Searchable* (~15 min), the DOCX in < 1 min.
2. Chunks are in OpenSearch: `curl 'localhost:9200/rfpw-chunks/_count?q=proposal_id:<id>'` equals
   `select count(*) from chunks where proposal_id='<id>'`.
3. Upload an image-only PDF: it is flagged *No text* with a banner on the proposal; the others continue.
4. Open D1 in the viewer, type a page number; open `…/view?page=55&q=The Successful Bidder shall furnish a
   Performance Security` → *Quote found on this page* with the clause highlighted.
5. `docker compose exec api python -m app.search.rebuild` → indexes recreated; counts return after the embed
   worker catches up (watch Setup → AI models → Search index sync).

### Checking phase 6

Extraction starts by itself when a proposal's documents finish processing (or **Reprocess → Extraction only**).
Progress is under **Processing details → Extraction**: six steps, one per screen, ~42 minutes for the
333-page sample on `qwen3:8b` (21 focused model calls of 10–160 s each; output length is the bottleneck).

1. **Overview**: client, technical score card (total, cut-off, estimated), submission mode and POC/demo, EMD and
   performance guarantee, key dates (each once, colour-coded, List/Chart), departments and team, each with
   citation chips; *Not found in RFP* where the RFP is silent (AC-1, AC-2). **Evaluation**: method, weightage,
   criteria; enter estimated marks → **Save estimates** updates the score on both screens. **Timelines**:
   chart of contract periods and milestones (per T-anchor) or the milestones list, plus implementation and O&M
   details. **Key Considerations** is its own section. Service locations and remote/offshore delivery are Q&A
   common questions (phase 7).
2. **Scope, Eligibility, Pricing, Penalties, SLAs** are filled the same way (the sample gives ~20 scope items,
   12 eligibility criteria, 19 SLA parameters; Penalties also lists the SLA deductions read-only from SLAs). Pricing shows per-phase payment
   totals and flags a total other than 100% (AC-5); **Export to Excel** gives one sheet per section and per
   pricing template.
3. Edit a value (pencil) → *Edited*. **Reprocess → Extraction only**: edited
   values are kept, and *New AI value* appears where the AI now reads differently; **Use new AI
   value** accepts it (AC-4, AC-5a). Delete an item → it stays deleted after re-extraction; restore it from
   "n deleted".
4. Upload an addendum that changes the submission deadline → after re-extraction the key date shows the new
   value with the original struck through as superseded (AC-3).
5. On the Overview, **Assign** (Bid Team) departments and people; the Proposals list shows them and filters by department. Setup › Departments and Setup › Users manage the lists.

Memory: the API and `llm` worker load the query embedder in bfloat16 (`EMBED_ROLE=query`, `models.yaml`
`query_dtype`), so search, extraction and indexing fit in Docker's 8 GB together.

### Checking phase 10

1. **Restarts:** quit and reopen Docker Desktop (or change its memory): every service comes back by itself
   (`restart: unless-stopped`). Stale queued/running jobs replaced by newer runs are marked cancelled at API start.
2. **Search outage:** `docker compose stop opensearch`. Search says it's temporarily unavailable; Overview, editing,
   uploads and the library keep working; matching/suggestions fail with a plain message; the Q&A duplicate check
   just shows no matches. `docker compose start opensearch`: queued index updates catch up by themselves.
3. **Processing details** lists answering, suggestions and matching with progress, errors and retry.
4. **Roles (AC-11):** switch between Asha (Bid Team), Vikram (Delivery) and Meera (Practice): actions outside the
   role are hidden, and the API answers 403.
5. **Model switch (AC-10):** see *Walkthrough: switching models by configuration only* above.

### Checking phase 9

1. With active case studies in the library and a proposal whose Scope has in-scope items, open **Case Studies**.
   Matching runs automatically after scope extraction; **Re-run matching** runs it again (~1–3 min on the laptop:
   one search + rerank per requirement, then a rationale for the top 10).
2. Left: each requirement shows how many case studies cover it; click one to filter. Toggle **Must-have** (Bid Team
   / Delivery) and re-run: must-haves count double in coverage.
3. Right: ranked case studies with relevance, coverage chips, evidence snippets (the **CS · p. n** chip opens the
   case study PDF) and the rationale. **Map** one (optionally to requirements), **Dismiss** another, then
   **Re-run matching**: both states persist, and case studies new since the last run show **New** (AC-9).
4. Archive a case study in the Library and re-run: it no longer appears.

### Checking phase 8

1. Switch to **Meera Iyer · Practice**. **Library → Upload ZIP** with PDF, PPTX, PPT, DOCX and DOC case studies plus a
   duplicate and an unsupported file. The batch screen shows each file: Ready, Duplicate (same content), Skipped
   (with the reason), Failed (e.g. scanned, with Retry), and *New version?* for a known filename with different
   content (**Replace** archives the old one; **Keep both**) (AC-8).
2. Conversion and reading take ~1 min per file; each card ~1 min on the laptop model. Files describing several
   engagements land in **Needs review** ("Keep as one case study" or re-upload split).
3. **Library**: filter by practice, industry, technology, region and year; open a case study → card, **View PDF**,
   **Original**, text by page. **Edit card** (practices included) → *Edited* marks; **Rebuild card** keeps your edits.
   **Archive** removes it from matching; **Restore** brings it back.

### Checking phase 7

1. **Setup → Common questions** (Bid Team): add one that rephrases an existing question (e.g. "How long will the
   knowledge transfer phase last?") → the *Possible duplicate* warning lists the original with its similarity (AC-6).
   Reorder with the arrows; deactivate/activate.
2. **Q&A** on a processed proposal: common questions are added and answered automatically after processing; on an
   older proposal use **Sync common**. Answers take ~30 s each on the laptop model (the `llm` worker runs one at a
   time, after extraction). Each answer has citation chips; *Not found in RFP* when the RFP is silent.
3. **Add question** shows similar existing questions as you type; the new one is answered in the background.
4. **Suggest with AI** (~1–2 min): suggestions specific to the RFP; any that repeat a common or existing question are
   removed automatically ("n duplicates removed — why?") (AC-6). Accept → answered; Reject.
5. Edit an answer (pencil) → *Edited*; **Regenerate** keeps your edit and shows *A new answer is ready* with **Use new
   answer / Keep mine** (FR-24). **Mark reviewed** records who reviewed. Owner roles: Delivery/Practice users can
   change only their role's questions; the Bid Team any.
6. **Export to Word** → one section per category with status, owner, review, answer and sources.

### Checking phase 5

1. Open the proposal → **Search**, type `earnest money deposit amount`, press **Search**: ~1.5–2 s, ten passages
   with highlighted terms; the top ones are *12. Earnest Money Deposit* (D1 · p. 22). Click a chip → the viewer
   opens at that page.
2. Type `What is the EMD amount and in what form must it be paid?` and press **Ask**: passages appear in ~2 s, the
   answer in ~15–30 s (`qwen3:8b`) with a **D1 · p. 22** chip (solid border = verified against the page text).
   `Is offshore delivery allowed?` returns *Not found in RFP* rather than a guess.
3. **Save as Key Consideration** → the category is pre-filled by the `fast` model → Save → the item is on
   **Overview** with its citation, author and time. As Vikram, items by others show no edit/delete; as Asha
   (Bid Team) every item is editable.
4. **Global search** (left nav) searches all non-archived proposals and links each passage to its proposal; Save
   asks which proposal.
5. `docker compose stop opensearch` → search shows *Search is temporarily unavailable*; Key Considerations still
   load. `docker compose start opensearch` and search works again.

Search runs the query embedder and reranker inside the API (loaded at start, ~5 s). The laptop reranker is
`ms-marco-MiniLM-L12-v2`: bge-reranker-v2-m3 took ~19 s per search on Docker's CPU (`ai-models.md` §3.1).

### Checking phase 3

1. `docker compose exec api python -m app.ai.check` → every purpose `PASS` (exit code 0). Example (laptop profile,
   qwen3:8b): LLM purposes ~2 s each after a first load of ~8 s; embed and rerank a few seconds on CPU.
2. Open Setup → **AI models**: `laptop profile`, every purpose local, the active embedding space and an empty outbox
   (the 6 seeded questions are indexed: `curl localhost:9200/rfpw-questions/_count` → 6).
3. Edit `config/models.yaml`: `overrides: { answer: qwen3-14b-local }` → reload the page: `answer` shows
   `ollama_chat/qwen3:14b · override`. Revert the line.


## Troubleshooting

- **OpenSearch exits on start (Linux):** set `vm.max_map_count=262144`.
- **`api` can't reach Ollama (Linux):** the compose file already maps `host.docker.internal` to the host gateway;
  make sure Ollama listens on `0.0.0.0` (`OLLAMA_HOST=0.0.0.0 ollama serve`).
- **Model download stuck at 0 bytes:** set `HF_HUB_DISABLE_XET=1` in `.env` (the Xet protocol hangs on some
  networks), `docker compose up -d`, then `python -m app.ai.prefetch`.
- **`ai.check` fails for LLM purposes:** is Ollama running and the model pulled (`ollama list`)? From a container:
  `docker compose exec api python -c "import httpx;print(httpx.get('http://host.docker.internal:11434/api/version').text)"`.
- **Search is unavailable:** uploads and edits keep working; outbox rows wait and are retried with backoff.
