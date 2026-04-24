# Architecture Deep-Dive

## Overview

Smart Document Analyzer is a **Retrieval-Augmented Generation (RAG)** system
built with a modular pipeline architecture. Each stage is independently
replaceable and tested.

```
PDF Files
    │
    ▼
┌────────────────────────────────────────────────────────────┐
│                   INGESTION PIPELINE                       │
│  parser.py          ocr.py        table_extractor.py      │
│  ─────────────────────────────────────────────────────    │
│  Unstructured  ──► EasyOCR      pdfplumber + camelot      │
│  PyMuPDF       ──► Tesseract    → Markdown tables          │
│  LlamaParse                                               │
│                         ▼                                 │
│              document_processor.py                        │
│              (orchestration + disk cache)                 │
└────────────────────────────────────────────────────────────┘
    │
    ▼  ParsedDocument (pages, elements, tables, metadata)
    │
┌────────────────────────────────────────────────────────────┐
│                   CHUNKING PIPELINE                        │
│  chunker.py                                               │
│  ─────────────────────────────────────────────────────    │
│  Pass 1: RecursiveCharacterTextSplitter                   │
│           • text   → 1000 chars + 200 overlap             │
│           • table  → 2000 chars (atomic where possible)   │
│           • heading → kept whole                          │
│  Pass 2: Semantic merge (BGE cosine similarity > 0.85)    │
│  Output: list[Document] with rich metadata               │
└────────────────────────────────────────────────────────────┘
    │
    ▼  list[Document]
    │
┌────────────────────────────────────────────────────────────┐
│                   EMBEDDING & INDEXING                     │
│  embedder.py              vectorstore.py                  │
│  ───────────────────────────────────────────────────────  │
│  BGE-small-en-v1.5  ──►  ChromaDB (cosine, persistent)   │
│  (query prefix trick)     + BM25 (rank-bm25)             │
│                           + RRF fusion on search          │
└────────────────────────────────────────────────────────────┘
    │
    │  (at query time)
    ▼
┌────────────────────────────────────────────────────────────┐
│              LANGGRAPH RETRIEVAL AGENT                     │
│  agent.py                                                 │
│  ───────────────────────────────────────────────────────  │
│  [1] Query Rewrite      LLM rewrites for clarity          │
│      ▼                                                    │
│  [2] Query Expand       2–3 sub-queries for coverage      │
│      ▼                                                    │
│  [3] Multi-Retrieval    hybrid search for all queries     │
│      ▼                  de-duplicate by content hash      │
│  [4] Compress           keep only relevant sentences      │
│      ▼                                                    │
│  [5] Rerank             BGE CrossEncoder or Cohere        │
│      ▼                                                    │
│  [6] Cite               build Citation objects            │
└────────────────────────────────────────────────────────────┘
    │
    ▼  RetrievalResult (context, chunks, citations)
    │
┌────────────────────────────────────────────────────────────┐
│                   RAG GENERATION                           │
│  rag_chain.py                                             │
│  ───────────────────────────────────────────────────────  │
│  SystemPrompt (strict citation rules + few-shot)          │
│  + ChatHistory (last 3 exchanges)                         │
│  + Context (numbered chunks with page refs)               │
│  ──► LLM (Groq / OpenAI / Ollama)                        │
│  ──► Hallucination check (numerical grounding)            │
│  ──► Confidence score (heuristic)                        │
│  ──► GeneratedAnswer                                      │
└────────────────────────────────────────────────────────────┘
    │
    ▼
┌────────────────────────────────────────────────────────────┐
│                  STREAMLIT UI (app.py)                    │
│  Sidebar: upload · process · delete · filter · settings   │
│  Chat tab:     bubble UI · citation cards · confidence    │
│  Summary tab:  executive summary · key points             │
│  Tables tab:   browse extracted tables                    │
│  Advanced tab: custom analysis prompts                    │
│  Eval tab:     RAGAS metrics · per-case breakdown         │
└────────────────────────────────────────────────────────────┘
```

## Key Design Decisions

### 1. Parser Waterfall
Three parsers in priority order ensures maximum compatibility:
- **Unstructured.io** handles multi-column, tables, and mixed content with `hi_res` strategy (uses detectron2 + Tesseract internally).
- **PyMuPDF** is 10× faster for clean digital PDFs with no layout complexity.
- **LlamaParse** is the cloud premium option for the most complex documents.

### 2. Two-Pass Chunking
Structural splitting first (paragraph boundaries) then semantic merging prevents:
- Splitting a sentence mid-thought (structural splitter handles this)
- Having two chunks that say the same thing (semantic merge handles this)

### 3. Hybrid Search with RRF
| Scenario | Vector wins | BM25 wins |
|---|---|---|
| "What does the study conclude?" | ✓ | |
| "Find mentions of p-value < 0.05" | | ✓ |
| "What is the sample size?" | | ✓ |
| "What is the paper about?" | ✓ | |

RRF weight is configurable (`BM25_WEIGHT=0.3` by default).

### 4. LangGraph vs LangChain LCEL
LangGraph gives us a **stateful graph** where each node can:
- Be retried independently
- Have conditional edges (e.g. skip compression if context is small)
- Be observed via LangSmith with per-node traces

LCEL chains are linear and don't support this naturally.

### 5. Hallucination Guardrail
The heuristic guardrail checks that numbers present in the answer also appear in the retrieved context. This catches the most common RAG failure mode: the LLM generating plausible-sounding but wrong statistics.

A more robust approach (LLM-as-judge) can replace this by setting up a RAGAS `faithfulness` check at inference time — commented in `rag_chain.py`.

## Performance Characteristics

| Operation | Typical latency |
|---|---|
| Parse 10-page PDF (PyMuPDF) | < 1s |
| Parse 10-page PDF (Unstructured hi_res) | 5–30s |
| OCR single page | 2–5s |
| Embed 100 chunks (BGE local) | 3–8s |
| ChromaDB index 100 chunks | < 1s |
| Full retrieval pipeline (no LLM) | 1–3s |
| LLM response (Groq llama3-70b) | 2–6s |
| End-to-end query | 4–10s |

## Scaling Considerations

For production at scale:
1. **Replace embedded ChromaDB** with a standalone Chroma server or Qdrant/Weaviate.
2. **Move ingestion to a background task queue** (Celery + Redis) so large PDFs don't block the UI.
3. **Cache LLM responses** for repeated identical queries (Redis or DiskCache).
4. **Use GPU** for embeddings and reranking (set `device="cuda"` in embedder and reranker).
5. **Add authentication** via Streamlit's `st.experimental_user` or a proxy like OAuth2.
