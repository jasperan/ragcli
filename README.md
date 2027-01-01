# ragcli: a friendly interface to Oracle Autonomous 26ai

<div align="center">

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Oracle 26ai](https://img.shields.io/badge/Oracle-26ai_Free-F80000.svg?style=for-the-badge&logo=oracle&logoColor=white)](https://www.oracle.com/database/free/)
[![Ollama](https://img.shields.io/badge/LLM-Ollama-000000.svg?style=for-the-badge&logo=ollama&logoColor=white)](https://ollama.com/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Rust TUI](https://img.shields.io/badge/TUI-Rust_ratatui-DEA584.svg?style=for-the-badge&logo=rust&logoColor=white)](https://ratatui.rs/)
[![Go TUI](https://img.shields.io/badge/TUI-Go_Bubble_Tea-00ADD8.svg?style=for-the-badge&logo=go&logoColor=white)](https://github.com/charmbracelet/bubbletea)
[![React](https://img.shields.io/badge/React-61DAFB.svg?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![PyPI](https://img.shields.io/badge/PyPI-oracle--ragcli-blue.svg?style=for-the-badge&logo=pypi&logoColor=white)](https://pypi.org/project/oracle-ragcli/)
[![Version](https://img.shields.io/badge/version-2.0.1-brightgreen.svg?style=for-the-badge)](https://github.com/jasperan/ragcli/releases)
[![Tests](https://img.shields.io/badge/tests-301_passing-brightgreen.svg?style=for-the-badge)](#testing-oracle-integrations)
[![License: GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-yellow.svg?style=for-the-badge)](LICENSE)

</div>

<div align="center">

**[View Interactive Presentation](docs/slides/presentation.html)** | Animated overview of the project

</div>

<table>
<tr>
<td><img src="docs/slides/slide-01.png" alt="Title" width="400"/></td>
<td><img src="docs/slides/slide-02.png" alt="Overview" width="400"/></td>
</tr>
<tr>
<td><img src="docs/slides/slide-03.png" alt="Architecture" width="400"/></td>
<td><img src="docs/slides/slide-04.png" alt="Features" width="400"/></td>
</tr>
<tr>
<td><img src="docs/slides/slide-05.png" alt="Tech Stack" width="400"/></td>
<td><img src="docs/slides/slide-06.png" alt="Getting Started" width="400"/></td>
</tr>
</table>

A production-ready RAG system using **Oracle Database 26ai** for vector search and **Ollama** for local LLM inference. Ships with multi-agent reasoning, knowledge graph extraction, hybrid search, feedback loops, session memory, evaluation suite, and live document sync.

```bash
pip install oracle-ragcli
```

![](./img/1.png)

## Notebooks

Interactive Jupyter notebooks demonstrating ragcli capabilities:

| Name | Description | Stack | Link |
| ---- | ----------- | ----- | ---- |
| ragcli_demo | Comprehensive demo of RAG pipeline and langchain-oracledb features (OracleDocLoader, OracleTextSplitter, OracleEmbeddings, OracleSummary) | Oracle AI Database 26ai, Ollama, langchain-oracledb | [![Open Notebook](https://img.shields.io/badge/Open%20Notebook-orange?style=for-the-badge)](./examples/ragcli_demo.ipynb) |

## Architecture

1. **Frontend**: React (Vite) + TailwindCSS
2. **Backend**: FastAPI (29 endpoints, SSE streaming)
3. **Database**: Oracle Database 26ai Free (17 tables, vector + graph store)
4. **LLM**: Ollama (local inference, multi-agent CoT pipeline)
5. **Search**: Hybrid BM25 + Vector + Knowledge Graph with RRF fusion
6. **Memory**: Multi-turn session management with query rewriting
7. **Terminal Dashboards**: Rust TUI (ratatui) and Go TUI (Bubble Tea)

## Terminal Dashboards (TUIs)

Two standalone terminal front-ends talk to the same FastAPI service: a Rust dashboard built with ratatui and a Go client built with Bubble Tea. Both can spawn the API server automatically and connect over HTTP/SSE.

### Rust TUI (ratatui)

A standalone Rust binary that provides a tabbed terminal dashboard. It spawns the FastAPI server automatically and connects via HTTP/SSE.

![Live Query View](./docs/images/tui-query.png)

#### Build and Run

```bash
# Build (requires Rust 1.70+)
cd tui && cargo build --release

# Run from the project root
./tui/target/release/ragcli-tui

# Or with custom port
RAGCLI_PORT=9000 ./tui/target/release/ragcli-tui
```

#### 6 Views

| Tab | View | What it shows |
|-----|------|---------------|
| `1` | **Query** | Streaming RAG responses with source chunks and similarity scores |
| `2` | **Heatmap** | Color-coded 768-dim embedding visualization with contribution analysis |
| `3` | **Graph** | Interactive knowledge graph explorer with force-directed layout |
| `4` | **Agents** | 4-column CoT pipeline trace (Planner, Researcher, Reasoner, Synthesizer) |
| `5` | **Docs** | Document manager with chunk preview and metadata inspector |
| `6` | **System** | Service health, latency sparkline, model list, CPU/RAM gauges |

![System Monitor View](./docs/images/tui-monitor.png)

#### Keybindings

| Key | Action |
|-----|--------|
| `1`-`6` | Switch view |
| `Tab` / `Shift+Tab` | Cycle views |
| `/` | Command palette (fuzzy search) |
| `?` | Help overlay (per-view keys) |
| `q` | Quit |

Each view has its own keybindings. Press `?` inside any view to see them.

### Go TUI (Bubble Tea)

A Go front-end built on [Bubble Tea](https://github.com/charmbracelet/bubbletea) and [Huh](https://github.com/charmbracelet/huh) that talks to the same FastAPI service as the CLI and the Rust TUI. It never reimplements retrieval: every answer comes from the service, so Go and Python users get identical results.

```bash
# Build (requires Go)
cd gotui && go build ./cmd/ragcli-tui

# Run the interactive menu
./gotui/ragcli-tui
```

With an action flag (or no terminal on stdin) it runs one-shot and prints the result instead of opening the menu:

```bash
./gotui/ragcli-tui --status
./gotui/ragcli-tui --documents
./gotui/ragcli-tui --health
./gotui/ragcli-tui --query "What is RAG?" --top-k 5 --min-similarity 0.5
./gotui/ragcli-tui --query "What is RAG?" --chat-backend muse-glimmer
./gotui/ragcli-tui --upload path/to/doc.pdf
./gotui/ragcli-tui --delete <document-id> --yes
```

`--start-service` launches the repo's own API (`uv run ragcli api`) before connecting; `--base-url http://localhost:8000` connects to one that is already running. The query form includes a chat model picker (server default, Ollama, or Muse-Glimmer); `--chat-backend` selects it for a scripted query. Oracle credentials for a started service are read from the `ORACLE_USERNAME`, `ORACLE_DSN`, and `ORACLE_PASSWORD` environment variables (matching `config.yaml.example`). Set `ACCESSIBLE` to use plain prompts instead of the full-screen UI for screen readers. Run `./gotui/ragcli-tui --help` for the full flag list.

## Features

### v2.0: Graph-Augmented, Self-Improving Knowledge Engine

| Feature | What it does |
|---------|-------------|
| **Multi-Agent CoT** | 4-agent reasoning pipeline (Planner, Researcher, Reasoner, Synthesizer) with full trace storage |
| **Knowledge Graph** | LLM-powered entity/relationship extraction, Oracle graph store, multi-hop traversal |
| **Hybrid Search** | BM25 + Vector + Graph signals fused with Reciprocal Rank Fusion (RRF), wired end-to-end into the query path (CLI, API, and SSE) with per-query signal routing |
| **Feedback Loops** | Wilson score chunk quality, graph edge tuning, search weight adjustment — quality scores re-rank retrieval on every query |
| **Session Memory** | Multi-turn conversations, query rewriting, rolling summarization |
| **Eval Suite** | Synthetic Q&A generation, 4 LLM-judged metrics (faithfulness, relevance, precision, recall) |
| **Live Sync** | Watchdog file monitoring, git polling, URL polling, diff-chunking |

### Core

- **Oracle Database 26ai**: AI Vector Search with HNSW/IVF auto-indexing
- **Ollama**: Local LLM inference (default: `qwen3.5:35b-a3b` for chat, `nomic-embed-text` for embeddings)
- **30 API endpoints**: Documents, query (SSE streaming), models, feedback, eval, sync, sessions, knowledge graph, latency stats, health probe
- **9 CLI commands**: `ragcli eval synthetic|replay|report|runs`, `ragcli sync add|list|status|remove|events`
- **17 database tables**: Documents, chunks, queries, sessions, knowledge graph, traces, feedback, eval, sync
- **React frontend**: Google-style search, drag-drop upload, animated vector heatmaps
- **Document processing**: PDF, Markdown, Text with configurable chunking (1000 tokens, 10% overlap)
- **Deployment**: PyPI (`pip install oracle-ragcli`), Docker Compose, standalone binary

![](./img/2.png)

![](./img/3.png)

![](./img/4.png)

## Prerequisites

Before starting with ragcli:
1. **Oracle Database 26ai**: Set up with vector capabilities. You will need to provide the name, password, and DSN in the config.yaml.
2. **Ollama**: Download and run `ollama serve` to start the server. Pull models: `ollama pull nomic-embed-text` (embeddings), `ollama pull gemma3:270m` (chat).
3. **Python 3.9+**: With pip installed.

See [Annex A: Detailed Prerequisites](#annex-a-detailed-prerequisites) for links on how to do the setup.

## Installation

<!-- one-command-install -->
> **One-command install** (clone, configure, and run in a single step):
>
> ```bash
> curl -fsSL https://raw.githubusercontent.com/jasperan/ragcli/main/install.sh | bash
> ```
>
> <details><summary>Advanced options</summary>
>
> Override install location:
> ```bash
> PROJECT_DIR=/opt/myapp curl -fsSL https://raw.githubusercontent.com/jasperan/ragcli/main/install.sh | bash
> ```
>
> Or install manually:
> ```bash
> git clone https://github.com/jasperan/ragcli.git
> cd ragcli
> # See below for setup instructions
> ```
> </details>


### From Source (Recommended)

```bash
git clone https://github.com/jasperan/ragcli.git
cd ragcli
python -m pip install -e .
```

### Usage

```bash
ragcli doctor
ragcli
```

## Docker Compose (Recommended)

Full stack with ragcli API, and Ollama:

Create the `.env` file with an Oracle password before starting Compose:
```bash
echo "ORACLE_PASSWORD=your_password" > .env
```

Copy the config file. Docker Compose injects service-local Oracle and Ollama endpoints into the API container and creates a `RAGCLI` Oracle app user automatically.

```bash
cp config.yaml.example config.yaml
docker compose up -d
```

If those host ports are already taken, override them without changing container networking:

```bash
RAGCLI_API_PORT=18000 ORACLE_HOST_PORT=11522 OLLAMA_HOST_PORT=11436 docker compose up -d
```

Pull the Ollama models
```bash
docker exec ollama ollama pull nomic-embed-text
docker exec ollama ollama pull gemma3:270m
```

Access the services
- ragcli API: http://localhost:8000/docs
- Ollama: http://localhost:11434

Docker (ragcli API only)

Build the image
```bash
docker build -t ragcli .
```

Run the image
```bash
docker run -d -p 8000:8000 -v $(pwd)/config.yaml:/app/config.yaml ragcli
```

## Quick Start

1. **Configure**:
```bash
cp config.yaml.example config.yaml
# Edit config.yaml: Set oracle DSN/username/password (use ${ENV_VAR} for secrets), ollama endpoint.
# Export env vars if using: export ORACLE_PASSWORD=yourpass
ragcli doctor
```

2. **Initialize Database** (run once):

```bash
ragcli db init # Creates tables and indexes in Oracle
```

3. **Launch CLI (REPL)**:
```bash
ragcli
```

   Now has an interactive menu system:
   ```
   ╔════════════════════════════════════════════════════════════════╗
   ║                 RAGCLI INTERFACE                               ║
   ║        Oracle DB 26ai RAG System v2.0.0                        ║
   ╚════════════════════════════════════════════════════════════════╝

   Select Objective:
    [1]  Ingest: Document Upload
    [2]  Inquiry: Contextual Ask
    [3]  Knowledge: Manage Assets
    [4]  Insight: Chain Visualization
    [5]  Authority: DB Orchestration
    [6]  Health: System Status
    [7]  Audit: Integration Tests
    [0]  Terminate Session
   ```

- Type `help` for classic commands.
- Example: `upload document.txt`, `ask "What is RAG?"`, `models list`, `db browse`.

4. **Launch API Server**:
```bash
ragcli api --port 8000
```

- API docs: http://localhost:8000/docs

5. **Launch Premium Frontend (Optional but Recommended)**:
```bash
cd frontend
npm install
npm run dev
```

- Access at: http://localhost:5173
- Featuring: Google-style search bar, drag-and-drop upload, and animated results.

6. **Functional CLI Example**:
```bash
ragcli upload path/to/doc.pdf
ragcli ask "Summarize the document" --show-chain
```

## CLI Usage

- **REPL Mode**: `ragcli` -> Interactive shell with arrow-key navigation.
  - **Gemini-style Interface**: Rich, colorful, and intuitive TUI.
  - **Interactive File Explorer**: Select files to upload using a navigable directory tree.
  - **Format Validation**: Automatically checks for supported formats (TXT, MD, PDF) and warns if incompatible.
- **Functional Mode**: `ragcli [options]`.
- `ragcli doctor` - First-run diagnostics for config, services, models, and ports
- `ragcli upload --recursive folder/` - Upload with progress bars
- `ragcli ask "query" --docs doc1,doc2 --top-k 3`
- `ragcli ask "query" --chat-backend muse-glimmer` - Ask through the preconfigured Muse-Glimmer option
- `ragcli models list` - Show all available Ollama models and preconfigured chat options
- `ragcli models validate` - Validate the configured models on their backends
- `ragcli models check muse-glimmer` - Check the Muse-Glimmer server
- `ragcli status --verbose` - Detailed vector statistics
- `ragcli db browse --table DOCUMENTS` - Browse database tables
- `ragcli db query "SELECT * FROM DOCUMENTS"` - Custom SQL queries
- `ragcli eval synthetic` - Generate synthetic Q&A pairs and evaluate
- `ragcli eval replay` - Re-run past queries through current pipeline
- `ragcli eval report` - Display evaluation report
- `ragcli eval runs` - List all evaluation runs
- `ragcli sync add /path/to/docs --pattern "*.md"` - Watch a directory
- `ragcli sync add ~/git/project --type git` - Watch a git repo
- `ragcli sync list` - List sync sources
- `ragcli sync status` - Show sync overview
- `ragcli sync events` - Recent sync events
- See `ragcli --help` for full options.

Premium Web Interface The project includes a stunning, minimalist frontend inspired by Google AI Studio.

### Features:

- **Google-Style Search**: A clean, elevated search bar with real-time feedback.
- **Fluid Animations**: Powered by `framer-motion` for a premium feel.
- **Drag-and-Drop**: Easy document ingestion with visual previews.
- **Material 3 Design**: Rounded corners, generous whitespace, and Google Sans typography.
- **Visual Vector Search**: Real-time heatmap of query vs result embeddings.

## Usage:

1. Ensure the backend is running: `ragcli api`
2. Start the frontend: `cd frontend && npm run dev`
3. Navigate to `http://localhost:5173`

### API Integration

- **FastAPI Backend**: RESTful API with Swagger documentation at `/docs`
- **Docker Compose**: One-command deployment with `docker compose up -d`
- **API Endpoints**:
- `POST /api/documents/upload` - Upload documents
- `GET /api/documents` - List documents
- `POST /api/query` - RAG query (supports `session_id` for multi-turn and `chat_backend`: `ollama` or `muse-glimmer`)
- `GET /api/models` - List Ollama models and selectable chat options (`chat_options`)
- `GET /api/status` - System health
- `GET /api/stats` - Database statistics
- `POST /api/feedback` - Submit answer/chunk feedback
- `GET /api/feedback/stats` - Feedback quality trends
- `POST /api/eval/run` - Trigger evaluation run
- `GET /api/eval/runs` - List eval runs
- `GET /api/eval/runs/{id}` - Run details with results
- `POST /api/sync/sources` - Add sync source
- `GET /api/sync/sources` - List sync sources
- `DELETE /api/sync/sources/{id}` - Remove sync source
- `GET /api/sync/events` - Recent sync events
- `GET /api/sessions` - List sessions
- `GET /api/sessions/{id}/turns` - Session history


### Configuration

Edit `config.yaml`:
```yaml
oracle:
  dsn: "${ORACLE_DSN:-localhost:1521/FREEPDB1}"
  username: "${ORACLE_USERNAME:-RAGCLI}"
  password: "${ORACLE_PASSWORD}"

ollama:
  endpoint: "${OLLAMA_ENDPOINT:-http://localhost:11434}"
  chat_model: "${OLLAMA_CHAT_MODEL:-gemma3:270m}"

chat:
  backend: "${RAGCLI_CHAT_BACKEND:-ollama}"   # ollama | muse-glimmer
  base_url: "${MUSE_GLIMMER_BASE_URL:-http://127.0.0.1:8020/v1}"
  model: "muse-glimmer"
  timeout: 600
  max_tokens: 4096
  reasoning_effort: "low"
```
- **chat**: Selects the chat backend. The default `ollama` keeps using `ollama.chat_model`; `muse-glimmer` enables the preconfigured [Muse-Glimmer](https://huggingface.co/oracomputing/Muse-Glimmer-1.5-30B-Ora-1.9bpw-OR) option. Muse-Glimmer is text-only and is not an Ollama model: it needs its own OpenAI-compatible server (ExLlamaV3 through TabbyAPI, about 8.7 GB of free GPU memory). Add `--served-model-name muse-glimmer --port 8020 --disable-auth true --max-seq-len 32768` to the model page's TabbyAPI start command, and keep it on `127.0.0.1`, because it has no login. Embeddings and model downloads stay with Ollama. `chat.base_url`, `timeout`, `max_tokens` and `reasoning_effort` apply only to this option; `ragcli ask --chat-backend` and the Go TUI query form can override the backend per query.
- **api**: Host, port (8000), CORS origins, Swagger docs.
- **documents**: Chunk size (1000), overlap (10%), max size (100MB).
- **rag**: Top-k (5), min similarity (0.5).
- **search**: Strategy (hybrid | vector_only | bm25_only), RRF k (60), signal weights (bm25, vector, graph), query router toggle (`use_router`). Hybrid is the default and is active in the real query path: queries are routed per-query, signals are fused with RRF, and per-chunk feedback quality scores re-rank results. The knowledge graph signal falls back to lexical entity matching when entity embeddings are unavailable.
- **memory**: Session timeout (30min), max recent turns (5), summarize interval.
- **knowledge_graph**: Enabled, max entities per chunk (10), dedup threshold (0.9), max hops (2).
- **feedback**: Quality boost range (0.15), recalibrate threshold (50).
- **evaluation**: Pairs per chunk (2), max chunks per doc (20), live scoring toggle.
- **sync**: Poll interval (300s), debounce (2s), max file size (50MB).
- **logging**: Level (INFO), file rotation, detailed metrics.

Safe loading handles env vars (e.g., `${ORACLE_PASSWORD}`) and validation.

#### Browser origin allow-list

State-changing API requests (anything other than `GET`, `HEAD`, or `OPTIONS`) carrying a cross-origin `Origin` header are rejected with HTTP 403 unless the origin is allow-listed. Configure the list in `config.yaml` under `api.cors_origins`:

```yaml
api:
  cors_origins:
    - "http://localhost:5173"   # Vite dev server
    - "http://localhost:3000"
```

Requests without an `Origin` header (CLI, TUIs, curl, server-to-server) are unaffected, and a `"*"` entry disables the check.

### New CLI Features

#### Enhanced Progress Tracking
Upload documents with real-time progress bars showing:
- File processing status
- Chunking progress
- Embedding generation with ETA
- Database insertion progress

Example:
```bash
ragcli upload large_document.pdf
# ... progress bar animation ...
# Then displays summary:
# ╭───────────────────────────────────────────────────── Upload Summary ─────────────────────────────────────────────────────╮
# │ Document ID: 68b152f0-5c22-4952-a552-8bc47de29427 │
# │ Filename: test_document.txt │
# │ Format: TXT │
# │ Size: 0.11 KB │
# │ Chunks: 1 │
# │ Total Tokens: 22 │
# │ Upload Time: 826 ms │
# ╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
```

#### Interactive File Explorer
When running `upload` without arguments (or selecting "Ingest" from the menu), ragcli launches a TUI file explorer:
```
? Current Directory: /home/user/documents
  .. (Go Up)
  📁 reports/
  📁 data/
❯ 📄 analysis.pdf
  📄 notes.txt
  ❌ Cancel
```
- Navigate directories with Enter.
- Select files with Enter.
- Only shows validation-compliant files.

#### Detailed Status & Monitoring
```bash
ragcli status --verbose
# ragcli Status
# ┏━━━━━━━━━━━━┳━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
# ┃ Component ┃ Status ┃ Details ┃
# ┡━━━━━━━━━━━━╇━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
# │ Database │ connected │ Oracle DB connected successfully │
# │ Documents │ ok │ 5 docs, 3 vectors │
# │ Ollama │ connected │ Ollama connected (24 models) │
# │ Overall │ issues │ Some issues detected │
# └────────────┴──────────────┴──────────────────────────────────────────────────────────────────────────────────────────────┘
#
# ═══ Vector Statistics ═══
# ... (tables for Vector Config, Storage, Performance)
```

#### Interactive Database Browser

```bash
ragcli db browse --table DOCUMENTS --limit 20
# DOCUMENTS (Rows 1-5 of 6)
# ┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
# ┃ ID ┃ Filename ┃ Format ┃ Size (KB) ┃ Chunks ┃ Tokens ┃ Uploaded ┃
# ┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
# │ 68b152f0-5c22... │ test_document.txt │ TXT │ 0.11 │ 1 │ 22 │ 2026-01-05 16:34:47.038679 │
# └──────────────────────────────────┴───────────────────┴────────┴───────────┴────────┴────────┴────────────────────────────┘

ragcli db query "SELECT * FROM DOCUMENTS WHERE file_format='PDF'"
ragcli db stats
```

Browse tables with pagination, execute custom SQL queries, view database statistics.

#### Model Management

```bash
ragcli models list
# ┏━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━┓
# ┃ Model Name ┃ Type ┃ Size ┃ Modified ┃
# ┡━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━┩
# │ gemma3:270m │ Chat/LLM │ 0.27 GB │ 2026-01-05T15:00:52 │
# │ nomic-embed-text:latest │ Embedding │ 0.26 GB │ 2025-11-14T21:38:46 │
# └─────────────────────────┴───────────┴──────────┴─────────────────────┘

ragcli models validate # Validate configured models
ragcli models check llama3 # Check if specific model exists
```

## Oracle AI Vector Search Integration

ragcli now integrates `langchain-oracledb` for enhanced document processing:
- **OracleTextSplitter**: Database-side chunking.
- **OracleDocLoader**: Load documents using Oracle's loaders.
- **OracleEmbeddings**: Generate embeddings within the database (using loaded ONNX models or external providers).
- **OracleSummary**: Generate summaries using database tools.

## Testing Oracle Integrations

A dedicated command group `oracle-test` is available to verify these features:
```bash
ragcli oracle-test all # Run full test suite
ragcli oracle-test loader /path/to/doc # Test document loader
ragcli oracle-test splitter --text "..." # Test text splitter
ragcli oracle-test summary "..." # Test summarization
ragcli oracle-test embedding "..." # Test embedding generation
```

You can also access the **Test Suite** from the interactive REPL menu (Option 7).

## Using Oracle In-Database Embeddings for Document Upload
By default, ragcli uses Ollama for embedding generation. To use **langchain-oracledb's OracleEmbeddings** for in-database embedding generation (using ONNX models loaded into Oracle DB), update your `config.yaml`:
```yaml
vector_index:
use_oracle_embeddings: true
oracle_embedding_params:
provider: "database"
model: "ALL_MINILM_L12_V2" # ONNX model loaded in Oracle DB
```

This eliminates external API calls for embeddings and uses Oracle's native AI capabilities directly.

## Development

### Run the tests

```bash
uv sync
uv run pytest tests/ -q
```

### Lint

```bash
uv run ruff check .
```

### CI

The workflow at `.github/workflows/ci.yml` runs on every push and pull request:

- **python** — `uv sync --locked`, then `uv run ruff check .` and `uv run pytest tests/ -q`
- **frontend** — `npm ci` and `npm run build` in `frontend/`
- **gotui** — `go vet ./...` and `go test ./...` in `gotui/`
- **tui** — `cargo build --locked` and `cargo test --locked` in `tui/`

### Repository layout

- `scripts/` — maintenance scripts: `benchmark_rag.py` (writes `scripts/benchmark_results.json`), `generate_report.py`, and the manual Oracle smoke test `test_db_connection.py`
- `demo_data/` — sample documents (`test.pdf`, `test_small.txt`, plus TXT/MD examples)
- `docs/paper/` — the accompanying paper (`paper.tex`, `paper.pdf`, `ragcli_paper.pdf`)
- `examples/` — `ragcli_demo.ipynb`, the interactive notebook demo
- `tui/` — Rust ratatui terminal dashboard
- `gotui/` — Go Bubble Tea terminal client

## Troubleshooting

- **Ollama unreachable**: Run `ollama serve` and check endpoint. Use `ragcli models list` to verify.
- **Oracle DPY-1005 (Busy Connection)**: Fixed! Ensure you are using the latest version which properly handles connection pooling and closure.
- **Oracle ORA-01745/01484 (Vector Ingestion)**: Fixed! Vector ingestion now uses reliable `TO_VECTOR` with JSON-serialized input for maximum compatibility.
- **Looping/Stuck Upload**: Fixed! Corrected infinite loop in `chunk_text` for small documents (<100 tokens).
- **Model not found**: Run `ragcli models validate` for suggestions. Pull with `ollama pull `.
- **API connection**: Check `ragcli api` is running. Test with `curl http://localhost:8000/api/status`.
- **Logs**: Check `./logs/ragcli.log` for details (DEBUG mode for verbose).

For issues, run with `--debug` or set `app.debug: true`.

Annex A: Detailed Prerequisites
- **Ollama**: https://ollama.com/ - `curl -fsSL https://ollama.com/install.sh | sh`
- **Oracle 26ai**: Enable vector search; connect via oracledb (no wallet needed for TLS).
- **Models**: Ensure pulled in Ollama.

---

<div align="center">

[![GitHub](https://img.shields.io/badge/GitHub-jasperan-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/jasperan)&nbsp;
[![LinkedIn](https://img.shields.io/badge/LinkedIn-jasperan-0077B5?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/jasperan/)&nbsp;
[![Oracle](https://img.shields.io/badge/Oracle_Database-Free-F80000?style=for-the-badge&logo=oracle&logoColor=white)](https://www.oracle.com/database/free/)

</div>
