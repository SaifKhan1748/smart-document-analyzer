# 📄 Smart Document Analyzer

> A **production-grade Retrieval-Augmented Generation (RAG)** system that ingests
> complex PDFs and delivers accurate, cited answers through an agentic LangGraph
> retrieval pipeline and a professional Streamlit interface.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://python.org)
[![LangChain](https://img.shields.io/badge/LangChain-0.2+-green.svg)](https://langchain.com)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-0.5+-orange.svg)](https://trychroma.com)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.36+-red.svg)](https://streamlit.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Architecture

```mermaid
flowchart TD
    subgraph Ingest["📥 Ingestion  (src/ingestion/)"]
        A[PDF Upload] --> B{Parser Router}
        B -->|hi-res layout| C[Unstructured.io]
        B -->|fast / fallback| D[PyMuPDF + pdfplumber]
        B -->|cloud premium| E[LlamaParse]
        C & D & E --> F[OCR Handler\nEasyOCR + Tesseract]
        F --> G[Table Extractor\npdfplumber + camelot]
        G --> H[Clean & Normalise\nheader/footer removal]
    end

    subgraph Chunk["✂️ Smart Chunking  (src/chunking/)"]
        H --> I[Pass 1 – Structural Split\nRecursiveCharacterTextSplitter\ntype-aware sizes]
        I --> J[Pass 2 – Semantic Merge\nBGE cosine similarity\nno cross-page merges]
        J --> K[Chunks + Rich Metadata\nsource · page · section · type]
    end

    subgraph Index["🗄️ Indexing  (src/embeddings/)"]
        K --> L[BGE-small-en-v1.5\nwith query prefix trick]
        L --> M[(ChromaDB\npersistent · cosine)]
        K --> N[BM25 Index\nrank-bm25]
    end

    subgraph Retrieve["🔍 LangGraph Agent  (src/retrieval/)"]
        O[User Query] --> P[Node 1\nQuery Rewrite]
        P --> Q[Node 2\nQuery Expand\n2–3 sub-queries]
        Q --> R[Node 3\nMulti-Retrieval\nde-duplicated]
        R --> M & N
        M & N --> S[RRF Fusion\nbm25_weight=0.3]
        S --> T[Node 4\nContextual Compression]
        T --> U[Node 5\nBGE CrossEncoder\nReranker]
        U --> V[Node 6\nCitation Assembly]
    end

    subgraph Generate["💬 RAG Engine  (src/generation/)"]
        V --> W[Context Packing\n+ System Prompt\n+ Chat History]
        W --> X{LLM}
        X -->|Groq / OpenAI\n/ Ollama| Y[Answer + Citations]
        Y --> Z[Hallucination Check\nnumerical grounding]
        Z --> AA[Confidence Score\n0.0 – 1.0]
    end

    subgraph UI["🖥️ Streamlit UI  (app.py)"]
        O -.->|typed| BB[Chat Tab\nbubble UI + source cards]
        AA --> BB
        BB --> CC[Summary Tab]
        BB --> DD[Tables Tab]
        BB --> EE[Advanced Tab]
        BB --> FF[Evaluation Tab\nRAGAS metrics]
    end
```

---

## ✨ Features

| Category | Feature |
|---|---|
| **PDF Parsing** | Unstructured.io hi-res · PyMuPDF fallback · LlamaParse cloud option |
| **OCR** | EasyOCR (primary) + Tesseract (fallback) · auto-detects blank pages |
| **Tables** | pdfplumber + camelot · exported as clean Markdown |
| **Chunking** | Hierarchical structural split + semantic merge pass (BGE) |
| **Retrieval** | Hybrid dense+sparse · RRF fusion · LangGraph 6-node agent |
| **Reranking** | BGE cross-encoder (local) or Cohere (API) |
| **LLMs** | Groq (free) · OpenAI · Ollama (local) — switchable in `.env` |
| **Guardrails** | Citation enforcement · numerical grounding check · confidence score |
| **Evaluation** | RAGAS: Faithfulness · Answer Relevancy · Context Precision · Recall |
| **UI** | Streamlit: Chat · Summary · Tables · Advanced Analysis · Evaluation |
| **Ops** | Docker Compose · persistent ChromaDB · disk cache · LangSmith tracing |

---

## 🗂 Project Structure

```
smart-doc-analyzer/
├── app.py                   ← Streamlit entry point (all 5 tabs)
├── config.py                ← Pydantic settings (type-safe, from .env)
├── requirements.txt         ← All Python dependencies
├── .env.template            ← Copy → .env and add your API keys
├── .gitignore
├── Dockerfile               ← Multi-stage production image
├── docker-compose.yml       ← App + ChromaDB services
├── Makefile                 ← setup · run · test · lint · clean targets
│
├── src/
│   ├── ingestion/
│   │   ├── parser.py            ← Waterfall parser router
│   │   ├── ocr.py               ← EasyOCR + Tesseract wrapper
│   │   ├── table_extractor.py   ← pdfplumber + camelot
│   │   └── document_processor.py ← Orchestrator + disk cache
│   ├── chunking/
│   │   └── chunker.py           ← Two-pass hierarchical+semantic chunker
│   ├── embeddings/
│   │   ├── embedder.py          ← BGE / OpenAI embedding wrapper
│   │   └── vectorstore.py       ← ChromaDB + BM25 + RRF hybrid search
│   ├── retrieval/
│   │   └── agent.py             ← LangGraph 6-node retrieval agent
│   ├── generation/
│   │   └── rag_chain.py         ← RAG chain + prompts + guardrails
│   ├── evaluation/
│   │   └── evaluator.py         ← RAGAS evaluation runner
│   └── utils/
│       ├── logger.py            ← Loguru console + rotating file logs
│       └── helpers.py           ← normalize_text, hashing, batching
│
├── data/
│   ├── uploads/             ← PDFs dropped by the user (git-ignored)
│   ├── processed/           ← Parsed document cache (skip re-parse)
│   └── vectorstore/         ← ChromaDB persistent files
│
├── tests/
│   └── test_pipeline.py     ← Pytest suite (config, chunker, embedder)
│
├── docs/
│   ├── architecture.md      ← Technical deep-dive
│   └── interview_guide.md   ← Resume bullets + Q&A + report outline
│
├── scripts/
│   ├── run.sh               ← One-click setup + launch (with flags)
│   └── demo_script.md       ← 2-minute video demo script
│
└── logs/                    ← Rotating log files
```

---

## 🚀 Quick Start

### Option A — Local (recommended for development)

```bash
# 1. Clone
git clone https://github.com/your-username/smart-doc-analyzer.git
cd smart-doc-analyzer

# 2. One-command setup + launch
chmod +x scripts/run.sh && ./scripts/run.sh
```

The script will:
- Detect Python 3.10+ and create a `.venv`
- Install all dependencies (skips reinstall if `requirements.txt` unchanged)
- Copy `.env.template` → `.env`
- Create data directories
- Launch Streamlit at **http://localhost:8501**

**Then edit `.env` and add your API key.**  
Get a free Groq key at [console.groq.com](https://console.groq.com) → takes 30 seconds.

```bash
# Additional flags
./scripts/run.sh --port=8502     # custom port
./scripts/run.sh --check         # check deps without launching
./scripts/run.sh --reset         # wipe data and restart fresh
./scripts/run.sh --docker        # launch via Docker Compose
```

### Option B — Makefile

```bash
make setup   # create .venv + install + copy .env
# edit .env with your API key
make run     # launch at http://localhost:8501
make test    # run test suite
make help    # show all targets
```

### Option C — Docker

```bash
cp .env.template .env
# edit .env (add GROQ_API_KEY at minimum)
docker compose up --build
# open http://localhost:8501
```

---

## ⚙️ Configuration

All settings are in `.env` (copy from `.env.template`):

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `groq` | `groq` \| `openai` \| `ollama` |
| `GROQ_API_KEY` | *(required for Groq)* | Free at [console.groq.com](https://console.groq.com) |
| `GROQ_MODEL` | `llama3-70b-8192` | Any Groq-supported model |
| `OPENAI_API_KEY` | *(optional)* | OpenAI fallback |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Any HuggingFace sentence-transformer |
| `PDF_PARSER` | `unstructured` | `unstructured` \| `pymupdf` \| `llamaparse` |
| `RERANKER` | `bge` | `bge` \| `cohere` \| `none` |
| `HYBRID_SEARCH` | `true` | Combine vector + BM25 |
| `CHUNK_SIZE` | `1000` | Base chunk size in characters |
| `RETRIEVER_TOP_K` | `10` | Candidates before reranking |
| `RERANKER_TOP_N` | `4` | Final chunks after reranking |
| `LANGCHAIN_TRACING_V2` | `false` | Enable LangSmith observability |

---

## 🧪 Testing

```bash
make test
# or
pytest tests/ -v --tb=short
```

Test coverage includes: config loading, text normalisation, chunker (structural + table),
metadata integrity, and embedding dimensionality (skipped if sentence-transformers absent).

---

## 🛠 Extension Guide

| Goal | Where to change |
|---|---|
| Add a new LLM provider | `src/generation/rag_chain.py` → `_build_llm()` |
| Add a new embedding model | Change `EMBEDDING_MODEL` in `.env` — auto-downloaded |
| Add a new PDF parser | `src/ingestion/parser.py` → add a `_parse_with_X()` method and wire into `parse()` |
| Add a retrieval strategy | New node in `src/retrieval/agent.py` → `_build_graph()` |
| Change chunking sizes | Adjust `CHUNK_SIZE` / `CHUNK_OVERLAP` in `.env` |
| Add streaming responses | Replace `chain.chat()` with `chain.stream()` + `st.write_stream()` |

---

## 📄 License

MIT – free for personal and commercial use.
