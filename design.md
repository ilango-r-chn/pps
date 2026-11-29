# Design — RFP Workbench

Architecture, tech stack, dependencies, project layout, interfaces and build phases. Behaviour is defined in `spec.md`; model choices and the model registry are in `ai-models.md`.

## 1. Architecture

```
┌──────────────────────────── Browser ─────────────────────────────┐
│  React + TypeScript SPA (Vite)  ·  PDF.js viewer  ·  user switcher │
└───────────────────────────────┬───────────────────────────────────┘
                                │ REST /api/v1 (JSON), X-User-Id (dev)
┌───────────────────────────────▼───────────────────────────────────┐
│ FastAPI app (api)                                                  │
│  routers → services → repositories · permissions · SearchService   │
└───┬───────────────────┬──────────────────┬──────────────────┬─────┘
    │ SQL (writes +     │ search queries   │ enqueue          │ files
    │ outbox rows)      │ (read only)      │                  │
┌───▼──────────────┐ ┌──▼───────────────┐ ┌▼──────────────┐ ┌─▼────────────────┐
│ PostgreSQL       │ │ OpenSearch       │ │ Valkey        │ │ Object storage   │
│ source of truth: │ │ search index:    │ │ Celery broker │ │ originals + PDFs │
│ proposals, docs, │ │ chunk text, BM25,│ └──────┬────────┘ │ (local dir / S3) │
│ pages, chunks,   │ │ k-NN vectors,    │        │          └─▲────────────────┘
│ extractions, Q&A,│ │ filters, hybrid  │        │            │
│ cases, outbox    │ │ + RRF pipeline   │        │            │
└───▲──────────────┘ └──▲───────────────┘        │            │
    │                   │ bulk index             │            │
    │      ┌────────────┴────────────────────────▼────────────┴───┐
    └──────┤ Celery workers (same codebase)                        │
           │  ingest: unzip · convert (LibreOffice) · parse        │
           │          (Docling, OCR off) · chunk                   │
           │  embed:  drain outbox → embed → bulk index · re-index │
           │          · reconciliation                             │
           │  llm:    extract · answer · suggest · match           │
           └────────────┬──────────────────────────────────────────┘
                        │ AI gateway (purpose → model, from models.yaml)
          ┌─────────────┼─────────────────────────────────────┐
  laptop  │ Ollama (native on host) · in-process embed/rerank │
cloud-gpu │ vLLM / TEI servers on GPU VMs                      │
cloud-api │ Anthropic API (or Bedrock / Vertex) · Voyage API   │
          └───────────────────────────────────────────────────┘
```

- **One Python backend.** The API and the workers share the same codebase and Pydantic schemas. Workers are the same image started with a different command.
- **Two stores with clear roles.**
  - **PostgreSQL** is the source of truth for all transactional data and content: proposals, documents, page text, chunks, extractions, overrides, Q&A, key considerations, case studies, matches, jobs and the search outbox.
  - **OpenSearch** is a derived search index: chunk and question text with BM25, 1024-d embeddings with k-NN, filter fields, and a hybrid query with Reciprocal Rank Fusion. It can be rebuilt entirely from PostgreSQL.
- **Writes reach OpenSearch only through the transactional outbox** (spec §3.2). Services write an outbox row in the same PostgreSQL transaction as the change; the `embed` worker embeds and bulk-indexes. Reads go directly to OpenSearch through `SearchService`.
- **All AI calls go through the AI gateway by purpose.** No other module imports a model SDK. This is what makes models replaceable (see `ai-models.md`).
- **Long work runs in Celery workers.** The API only enqueues jobs and reads job status from the `jobs` table.

## 2. Tech stack

| Concern | Choice | Notes |
|---|---|---|
| Backend language | Python 3.12 | |
| API framework | FastAPI, Uvicorn | OpenAPI schema generated automatically and used to generate frontend types |
| Data validation / schemas | Pydantic v2, pydantic-settings | One schema per concept: API, DB JSONB and LLM structured output |
| Transactional database | PostgreSQL 17 | Image `postgres:17` |
| ORM / migrations | SQLAlchemy 2 (sync, psycopg 3), Alembic | |
| Search engine | OpenSearch 3.x | Apache 2.0, run by the OpenSearch Software Foundation (Linux Foundation). BM25, `knn_vector` (faiss HNSW), `hybrid` query with `score-ranker-processor` (RRF), highlighting |
| Search client | opensearch-py | Bulk indexing, index templates, aliases, search pipelines |
| Background jobs | Celery 5 with Valkey as broker | Valkey is BSD-licensed and Redis-protocol compatible; Celery's `redis://` transport works unchanged |
| Document conversion | LibreOffice (headless) | DOC/DOCX/PPT/PPTX → PDF, giving stable page numbers |
| Document parsing | Docling | OCR disabled, table structure enabled |
| Fuzzy matching | rapidfuzz | Citation verification |
| AI gateway | LiteLLM (library) inside our own gateway | Chat/structured output across Ollama, vLLM, Anthropic, Bedrock, Vertex |
| Local embeddings / rerank | sentence-transformers (PyTorch, CPU or Apple MPS) | In-process in the `embed` and `llm` workers for the laptop profile |
| Cloud embeddings / rerank | `voyageai` SDK | Used only in the `cloud-api` profile |
| Local LLM serving | Ollama (laptop), vLLM (cloud-gpu) | Both OpenAI-compatible |
| Exports | openpyxl (Excel), python-docx (Word) | |
| Logging | structlog (JSON logs) | |
| Frontend | React 19, TypeScript, Vite | |
| Routing / data | React Router, TanStack Query | |
| Tables | TanStack Table | Rate cards, milestones, Q&A, lists |
| Forms | react-hook-form + zod | |
| UI primitives | Radix UI primitives, styled with design tokens | Headless components so the style guide fully controls the look |
| PDF viewer | react-pdf (PDF.js) | Page navigation and text highlighting |
| API client | openapi-typescript + openapi-fetch | Types generated from FastAPI's OpenAPI |
| Icons | lucide-react (unless the style guide specifies another set) | |
| Containers | Docker Compose | Laptop and pilot; Kubernetes-ready images |

## 3. Dependencies

### 3.1 Backend (`backend/pyproject.toml`)

```toml
[project]
name = "rfp-workbench"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115",
  "uvicorn[standard]>=0.30",
  "pydantic>=2.8",
  "pydantic-settings>=2.4",
  "python-multipart>=0.0.9",
  "sqlalchemy>=2.0",
  "psycopg[binary]>=3.2",
  "alembic>=1.13",
  "opensearch-py>=2.8",
  "celery[redis]>=5.4",          # redis transport, used with Valkey
  "docling>=2.50",
  "rapidfuzz>=3.9",
  "litellm>=1.50",
  "sentence-transformers>=3.3",
  "torch>=2.4",                   # CPU build in containers
  "voyageai>=0.3",
  "openpyxl>=3.1",
  "python-docx>=1.1",
  "jinja2>=3.1",
  "pyyaml>=6.0",
  "structlog>=24.4",
  "httpx>=0.27",
  "uuid-utils>=0.9",              # UUIDv7
]

[project.optional-dependencies]
s3 = ["boto3>=1.35"]
dev = ["ruff>=0.6"]
```

Pin exact versions in `backend/requirements.lock` (via `uv pip compile`) once phase 1 runs.

### 3.2 System packages (worker image)

`libreoffice-core libreoffice-writer libreoffice-impress` plus fonts so converted pages look like the originals: `fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea fonts-dejavu`. Docling's layout and table models are downloaded at image build time and cached in the image.

### 3.3 Frontend (`frontend/package.json`)

```text
react, react-dom, react-router, @tanstack/react-query, @tanstack/react-table,
react-hook-form, zod, @hookform/resolvers, @radix-ui/react-* (dialog, dropdown-menu,
tabs, tooltip, popover, select, toast), react-pdf, openapi-fetch, lucide-react, clsx
dev: typescript, vite, @vitejs/plugin-react, openapi-typescript, eslint, prettier
```

### 3.4 Host (laptop)

Docker Desktop (or Docker Engine + Compose v2) with at least 8 GB of memory allocated, Ollama installed **natively** (not in Docker, so it can use the Mac GPU), Node 20+ for frontend development. On Linux hosts, set `vm.max_map_count=262144` for OpenSearch.

## 4. Project layout

```
rfp-workbench/
├── CLAUDE.md  requirements.md  spec.md  design.md  ai-models.md
├── README.md                          # setup and run (written in phase 1, kept current)
├── docker-compose.yml
├── .env.example
├── config/
│   ├── models.yaml                    # model profiles and purposes (ai-models.md §5)
│   ├── users.yaml                     # starter users, seeded into the users table (spec §2.1)
│   └── seed/                          # starter departments and common questions
├── style-guide/
│   ├── style-guide.pdf                # provided
│   ├── reference-screens/             # provided: sample screens (images or PDF) showing the target look and feel
│   └── STYLE_NOTES.md                 # written in phase 2 from the PDF and the reference screens
├── samples/                           # git-ignored sample RFPs and case studies
├── backend/
│   ├── pyproject.toml  Dockerfile  alembic.ini
│   ├── alembic/versions/
│   └── app/
│       ├── main.py                    # FastAPI app factory; applies search setup on startup
│       ├── settings.py                # pydantic-settings, reads .env
│       ├── auth/                      # identity resolution, permissions matrix, require()
│       ├── api/                       # routers per area: proposals, documents, sections,
│       │                              #   questions, search, key_considerations,
│       │                              #   case_studies, matches, setup, jobs, me
│       ├── schemas/
│       │   ├── api/                   # request/response models
│       │   └── extraction/            # Overview, Pricing, Requirements (Scope), Eligibility, Penalties,
│       │                              #   ServiceLevels, Answer, CaseStudyCard
│       ├── db/                        # SQLAlchemy models, session, repositories
│       ├── services/                  # business logic per area (no HTTP, no Celery)
│       ├── documents/                 # storage, convert, parse, chunk, page text
│       ├── search/
│       │   ├── templates/             # index templates (chunks, questions) as JSON
│       │   ├── setup.py               # templates, physical indexes, aliases, RRF pipeline (idempotent)
│       │   ├── outbox.py              # enqueue helpers used by services (same transaction)
│       │   ├── indexer.py             # drain outbox: load from PG → embed → bulk index
│       │   ├── service.py             # SearchService: hybrid query, filters, highlight, rerank
│       │   ├── reconcile.py           # PG vs OpenSearch count checks and repair
│       │   └── rebuild.py             # `python -m app.search.rebuild`
│       ├── extraction/                # groups, context assembly, merge, citations, addenda
│       ├── qa/                        # answering, suggestions, duplicate checks
│       ├── matching/                  # requirements → case studies scoring + rationale
│       ├── ai/
│       │   ├── registry.py            # loads models.yaml, resolves purpose → model
│       │   ├── gateway.py             # complete_structured(), complete_text()
│       │   ├── embedders/             # local_st, openai_http, voyage
│       │   ├── rerankers/             # local_crossencoder, http, voyage
│       │   ├── prompts/               # *.md.j2 prompt templates, versioned
│       │   └── check.py               # `python -m app.ai.check`: ping every purpose
│       ├── exports/                   # pricing.xlsx, qa.docx
│       └── workers/
│           ├── celery_app.py          # queues: ingest, embed, llm; beat schedule (outbox, reconcile)
│           ├── tasks_*.py             # thin task wrappers calling services
│           └── pipelines.py           # proposal DAG and case study pipeline orchestration
└── frontend/
    ├── package.json  vite.config.ts  index.html
    └── src/
        ├── main.tsx  App.tsx  routes.tsx
        ├── api/                       # generated schema.d.ts + typed client + query hooks
        ├── auth/                      # current user, role checks, user switcher
        ├── styles/
        │   ├── tokens.css             # design tokens from the style guide (only source of colours, fonts, spacing)
        │   └── global.css
        ├── components/                # base components built on Radix + tokens
        ├── features/
        │   ├── proposals/             # list, create, workspace shell
        │   ├── overview/  scope/  eligibility/  pricing/  penalties/  slas/
        │   ├── qa/  case-studies-tab/  documents/  search/
        │   ├── viewer/                # PDF viewer with highlights
        │   ├── library/               # case study library and batches
        │   └── setup/
        └── dev/StyleGuidePage.tsx     # showcase of tokens and base components
```

Layering rules (backend): `api` → `services` → (`db`, `documents`, `search`, `extraction`, `qa`, `matching`, `ai`). `workers` call `services` and pipeline steps only. Nothing outside `ai/` imports LiteLLM, sentence-transformers, voyageai or any provider SDK. Nothing outside `search/` imports opensearch-py. Services change searchable data only by calling `search.outbox` inside their database transaction.

## 5. Key interfaces

```python
# documents/
class ObjectStore(Protocol):
    def put(self, key: str, data: BinaryIO) -> None: ...
    def get(self, key: str) -> BinaryIO: ...
    def delete(self, key: str) -> None: ...
# implementations: LocalDirStore (default), S3Store (optional extra)

def convert_to_pdf(src_key: str) -> str: ...            # returns pdf_key (LibreOffice)
def parse_pdf(pdf_key: str) -> ParsedDocument: ...       # Docling, OCR off → pages, elements, tables
def chunk(parsed: ParsedDocument, mode: Literal["document","slides"]) -> list[ChunkDraft]: ...

# ai/
class LLMGateway(Protocol):
    def complete_structured(self, purpose: str, prompt: str, schema: type[BaseModel],
                            *, system: str | None = None) -> BaseModel: ...
    def complete_text(self, purpose: str, prompt: str, *, system: str | None = None) -> str: ...
    def budget(self, purpose: str) -> int: ...               # input token budget (ai-models.md §8)

class Embedder(Protocol):
    space_name: str; dim: int
    def embed_documents(self, texts: list[str]) -> np.ndarray: ...   # (n, dim), L2-normalised
    def embed_queries(self, texts: list[str]) -> np.ndarray: ...

class Reranker(Protocol):
    def rerank(self, query: str, passages: list[str]) -> list[float]: ...  # 0–1, same order

# search/
def enqueue(session, op: Literal["upsert","delete","update_status"],
            entity_type: Literal["chunk","question","case_study"], entity_ids: list[UUID]) -> None: ...
    # writes search_outbox rows in the caller's transaction

class SearchIndexer(Protocol):
    def drain(self, batch_size: int) -> int: ...             # returns processed count
    def build_space(self, space_id: UUID) -> None: ...       # full re-index into a new space
    def reconcile(self) -> ReconcileReport: ...

class SearchService(Protocol):
    def hybrid(self, query: str, scope: SearchScope, *, top_k: int,
               rerank: bool = True) -> list[SearchHit]: ...
    def similar_questions(self, text: str, scope: QuestionScope, k: int = 5) -> list[QuestionHit]: ...
# implementation: OpenSearchSearchService (hybrid query + rrf pipeline + app-side rerank)

# auth/
def current_user(request) -> User: ...                   # dev: X-User-Id + users table; SSO later
def require(permission: Permission) -> Depends: ...     # FastAPI dependency using the matrix in spec §2.2
```

## 6. Keeping PostgreSQL and OpenSearch in sync

- **Outbox, not dual writes.** A service that creates, changes or deletes chunks, questions or case study status writes `search_outbox` rows in the same transaction. If the transaction rolls back, nothing reaches the index; if OpenSearch is down, rows wait.
- **Drain.** A Celery beat schedule triggers `embed` tasks every few seconds (and pipelines trigger them immediately). The indexer locks a batch (`FOR UPDATE SKIP LOCKED`), loads current rows from PostgreSQL, embeds texts that need it, sends one bulk request, and marks rows processed. Deletes and status updates don't need embedding.
- **Idempotent.** OpenSearch `_id` = chunk or question ID, so replays are harmless.
- **Ordering.** Rows for the same entity are processed in `created_at` order; a later delete wins over an earlier upsert.
- **Reconciliation** runs hourly and after restarts: per owner, compare chunk counts in PostgreSQL and OpenSearch and enqueue repairs.
- **Rebuild.** `python -m app.search.rebuild` recreates templates, indexes, aliases and the RRF pipeline and re-indexes everything from PostgreSQL. Use it after mapping changes.
- **Embedding model change** uses a new physical index pair and an alias swap (`ai-models.md` §9.2).

## 7. Deployment topologies

| | `laptop` (default) | `cloud-gpu` (pilot) | `cloud-api` |
|---|---|---|---|
| App (api, workers, db, opensearch, valkey, frontend) | Docker Compose on the laptop | Docker Compose or Kubernetes on cloud VMs; OpenSearch self-managed or a managed service (e.g. Amazon OpenSearch Service) | Same as cloud-gpu |
| LLM | Ollama on the host (`host.docker.internal:11434`) | vLLM on GPU VM(s), OpenAI-compatible endpoint | Anthropic API (or Bedrock / Vertex) |
| Embeddings / rerank | In-process (sentence-transformers) in workers | TEI or vLLM on a GPU VM, or in-process on GPU workers | Voyage API |
| Data leaves your network | No | No | Yes, to the AI providers (shown in Setup → AI models) |

Switching topology changes `.env` (`MODEL_PROFILE`, endpoints, API keys, `OPENSEARCH_URL`) and `config/models.yaml` only.

**Laptop notes**
- On macOS, Docker can't use the Apple GPU, so Ollama must run natively. In-process embedding and reranking inside Docker run on CPU, which is fine at this volume. For faster local development, workers can also run natively (`make worker-native`), which lets PyTorch use Apple MPS.
- On Linux, add `extra_hosts: ["host.docker.internal:host-gateway"]` to reach host Ollama.
- Approximate laptop memory: Ollama with `qwen3:8b` at 16K context ~7.6 GB (`qwen3:14b` ~10–12 GB); OpenSearch ~2 GB (1 GB heap); PostgreSQL, Valkey, API and workers with Docling and embed/rerank models ~4–5 GB. 24 GB is comfortable with the default `qwen3:8b`; 32 GB+ can run `qwen3:14b`; 16 GB needs an 8K context.

## 8. Docker Compose services

| Service | Image / build | Command / settings | Notes |
|---|---|---|---|
| `db` | `postgres:17` | | Volume `pgdata` |
| `opensearch` | `opensearchproject/opensearch:3` | `discovery.type=single-node`, `DISABLE_SECURITY_PLUGIN=true`, `DISABLE_INSTALL_DEMO_CONFIG=true`, `OPENSEARCH_JAVA_OPTS=-Xms1g -Xmx1g`, `bootstrap.memory_lock=true` with `memlock` and `nofile` ulimits | Volume `osdata`; security disabled **for laptop only** |
| `opensearch-dashboards` | `opensearchproject/opensearch-dashboards:3` | Compose profile `tools` (optional) | For inspecting indexes and trying queries |
| `valkey` | `valkey/valkey:8` | | No persistence needed for the broker in dev |
| `api` | `backend/Dockerfile` | `uvicorn app.main:app`, `EMBED_ROLE=query` | Runs `alembic upgrade head` and search setup on start; loads the query embedder (bf16) and reranker for search |
| `worker-ingest` | same image | `celery -A app.workers.celery_app worker -Q ingest -c 2` | Has LibreOffice + Docling models |
| `worker-embed` | same image | `celery ... -Q embed -c 1` | Outbox drain, re-index, reconciliation; loads the embedder once per process |
| `worker-llm` | same image | `celery ... -Q llm -c 1`, `EMBED_ROLE=query` | Concurrency from model profile; loads reranker and a query-only (bf16) embedder for extraction context |
| `beat` | same image | `celery -A app.workers.celery_app beat` | Outbox drain trigger, reconciliation schedule |
| `frontend` | `frontend/` | `vite` (dev) / nginx (pilot) | Proxies `/api` to `api` |

Shared volume `${DATA_DIR}` (default `../pps-data`, outside the source tree) mounted at `/data` for object storage (`LocalDirStore`) and model caches (`HF_HOME=/data/hf`).

## 9. Styling from the style guide and reference screens

Two inputs are provided and are the basis for all UI work:

- **Style guide** (`style-guide/style-guide.pdf`): the rules. Colours, typography, spacing, components.
- **Sample reference screens** (`style-guide/reference-screens/`, images or PDF): the target look and feel. Page layout and grid, navigation (side bar / top bar), page headers, how tables, forms, tabs, cards, filters, badges and empty states look in practice, and information density.

When the two disagree, the style guide wins on exact values (colours, fonts, sizes); the reference screens win on layout and composition. Record any such conflict and the decision in `STYLE_NOTES.md`.

Phase 2 converts both into code once, so every later screen follows them automatically:

1. Read `style-guide/style-guide.pdf` and every file in `style-guide/reference-screens/` (render PDF pages to images where layout or colour swatches matter).
2. Write `style-guide/STYLE_NOTES.md` with two parts:
   - **Rules from the style guide:** palette with exact values and usage, typography scale, spacing scale, radii, shadows, iconography, component rules (buttons, inputs, tables, tabs, badges, alerts), do's and don'ts, accessibility notes.
   - **Patterns from the reference screens:** application shell (navigation, header, content width), page header pattern, list/table page pattern, detail page with tabs, form and dialog pattern, filter bar, cards, status badges, empty and loading states, density (row heights, padding). For each pattern, name the reference screen it comes from.
   - **Screen mapping:** for each screen in `spec.md` §12, which reference pattern it uses (e.g. Proposals list → list/table pattern from `reference-screens/<file>`; Proposal workspace → detail-with-tabs pattern).
3. Generate `frontend/src/styles/tokens.css` as CSS custom properties (`--color-primary-600`, `--font-heading`, `--space-4`, `--radius-md`, …) and semantic tokens (`--color-surface`, `--color-text-muted`, `--color-status-warning`, …).
4. Build the application shell and base components (Button, Input, Select, Tabs, Table, Badge, Card, Dialog, Toast, Tooltip, EmptyState, PageHeader, FilterBar, CitationChip, StatusBadge) using only tokens, matching the reference screens.
5. Add a `/dev/styleguide` page showing all tokens, the shell and the components for visual review against the PDF and the reference screens.

From phase 4 onwards, every new screen starts from its mapped reference pattern in `STYLE_NOTES.md`, and is compared against that reference screen before the phase is considered done.

Rules: no hard-coded colours, font sizes or spacing in feature code. Don't invent new visual patterns where a reference screen shows one; if a screen needs something the references don't cover (e.g. the PDF viewer with citation highlights), compose it from existing components and tokens and note it in `STYLE_NOTES.md`. If the PDF specifies licensed fonts, the font files go in `frontend/public/fonts/` (provided separately); otherwise the closest available fallback is used and noted in `STYLE_NOTES.md`. If the PDF leaves something undefined (e.g. status colours), choose values consistent with the palette, meet WCAG AA contrast, and record the decision in `STYLE_NOTES.md`.

## 10. Security basics (this phase)

- Uploads: extension and magic-byte checks, size limits (spec §14), zip-slip protection, no nested zips.
- LibreOffice runs headless in the worker container with a timeout per file (120 s) and no macros.
- Document text is always passed to models inside delimited blocks with an instruction to treat it as data (spec §7.3).
- `X-User-Id` dev identity is accepted only when `AUTH_MODE=dev`. The pilot must not be exposed outside the company network until SSO is in place.
- OpenSearch's security plugin is disabled only in the laptop Compose file. Pilot and later environments enable it (TLS, a dedicated app user with access to `rfpw-*` indexes only), with credentials from environment variables. OpenSearch and PostgreSQL ports are never exposed outside the Docker network except in local development.
- API keys for cloud profiles come from environment variables, never from `models.yaml` or code.

## 11. Implementation phases

Build in order. Each phase ends with the app starting via `docker compose up` and the "done when" checks passing manually.

| # | Phase | Done when |
|---|---|---|
| 1 | **Foundation**: compose stack (incl. OpenSearch), settings, DB models + first migration (all tables in spec §3), search setup (templates, indexes, aliases, RRF pipeline), outbox + indexer skeleton, FastAPI skeleton with `/me`, dev identity + permission matrix, Celery with 3 queues + beat + `jobs` table, React shell (routing, layout, user switcher, generated API client), seed loader for users, service categories and starter common questions, README | App opens; switching users changes visible actions; a dummy job shows progress in the UI; OpenSearch indexes and aliases exist |
| 2 | **Style guide and reference screens**: `STYLE_NOTES.md` (rules, patterns, screen mapping), `tokens.css`, application shell and base components matching the reference screens, `/dev/styleguide` page | Showcase page matches the PDF's colours, typography and spacing; the shell and components match the reference screens |
| 3 | **AI layer**: `models.yaml` loading, registry, gateway with structured output + retry, embedders, rerankers, prompt loader, `python -m app.ai.check`, Setup → AI models page (incl. outbox status) | `ai.check` passes for every purpose in the `laptop` profile; switching a purpose's model in YAML changes the Setup page |
| 4 | **Document ingestion**: proposal create, multi-file upload, convert, parse (OCR off), page text, chunk, outbox → embed → index, kind classification, Documents tab, PDF viewer with highlight-by-quote, reconciliation and rebuild commands | A sample RFP (PDF + DOCX annexure) is ingested and its chunks are in OpenSearch; low/no-text documents flagged; viewer jumps to pages; `rebuild` recreates the index |
| 5 | **Search + Key Considerations**: `SearchService` (hybrid query + RRF pipeline + rerank + highlight), proposal and global search, Ask mode, save as Key Consideration | Searches return relevant passages with highlights; Ask cites pages; saved items appear on the proposal |
| 6 | **Extracted screens**: extraction groups (spec §7.1: Overview, Scope, Eligibility, Pricing, Penalties, SLAs), context assembly, map-merge, citation verification, addenda precedence, effective values with overrides, the extracted screens with edit and indicators, pricing totals, Excel export | AC-1 to AC-5a |
| 7 | **Setup + Q&A**: common questions, departments and users screens, questions index + duplicate checks, common-question answering, manual questions, AI suggestions with duplicate filtering, edit/regenerate/review, sync, Word export | AC-6 |
| 8 | **Case study library**: zip upload, batch pipeline, duplicate/version handling, card extraction, indexing with case study fields, library list/detail, card editing, archive (status update in index) | AC-8 |
| 9 | **Case Studies tab**: matching algorithm over the Scope screen's in-scope items (extracted in phase 6), rationale, map/dismiss with carry-over, re-run with "new" markers | AC-9 |
| 10 | **Hardening**: empty/error states, progress everywhere, "search unavailable" handling, laptop performance tuning (batch sizes, budgets, OpenSearch heap), profile switching walkthrough in README, final pass against the style guide | AC-7, AC-10 to AC-12 |

Search (phase 5) is built before extraction (phase 6) because extraction, Q&A and matching all reuse it.

## 12. Next phase

- SSO via OIDC replacing `current_user()`; user management UI; audit log of edits.
- LLM observability (e.g. Langfuse) wired into the gateway.
- Automated tests and an evaluation set from past RFPs (extraction accuracy, Q&A quality, matching recall) used to choose and tune models.
- Search relevance tuning with OpenSearch's Search Relevance Workbench (comparing hybrid settings against the evaluation set).
