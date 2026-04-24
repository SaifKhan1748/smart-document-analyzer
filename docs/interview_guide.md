# 🎤 Interview & Report Guide

## Describing the Project

### One-liner (for resume / LinkedIn headline)
> "Built a production-grade multi-document RAG system with LangGraph agentic retrieval, hybrid vector+BM25 search, BGE reranking, and RAGAS evaluation — deployed via Streamlit."

### 3-sentence elevator pitch
> "Smart Document Analyzer is a full-stack RAG application that ingests complex PDFs — including scanned documents — and answers natural language questions with precise, page-level citations.
> The retrieval pipeline is a LangGraph state machine that rewrites queries, retrieves from a hybrid ChromaDB+BM25 index, compresses and reranks results with a BGE cross-encoder, and enforces citation formatting in the LLM prompt.
> The system is evaluated with RAGAS (Faithfulness, Answer Relevancy, Context Precision/Recall) and ships with Docker, a one-click setup script, and a professional Streamlit UI."

---

## Resume Bullet Points

```
• Designed and implemented a production RAG pipeline (LangChain + LangGraph) for
  multi-document Q&A: Unstructured.io parsing → hierarchical+semantic chunking →
  hybrid ChromaDB+BM25 indexing → agentic reranked retrieval → cited LLM generation.

• Achieved robust scanned-PDF support via EasyOCR + Tesseract fallback chain with
  automatic blank-page detection.

• Evaluated system quality using RAGAS (Faithfulness, Answer Relevancy, Context
  Precision/Recall); built Streamlit UI with chat, summary, table extraction, and
  RAGAS evaluation tabs.

• Containerised with Docker Compose (app + ChromaDB services); supports Groq,
  OpenAI, and local Ollama LLMs via config-driven provider selection.
```

---

## Common Interview Questions & Model Answers

### "Walk me through the architecture."

*Use the Mermaid diagram in README.md.*

> "The pipeline has five main stages:
> **Ingestion** — PDFs are parsed by Unstructured.io (or PyMuPDF as a fast fallback) and enriched with OCR for scanned pages and Camelot/pdfplumber for tables.
> **Chunking** — A two-pass chunker first splits on structural boundaries (paragraphs, headings), then merges semantically similar adjacent chunks using BGE embeddings.
> **Indexing** — Chunks are embedded with BGE-small-en-v1.5 and stored in ChromaDB with a companion BM25 index for hybrid retrieval.
> **Retrieval** — A LangGraph agent rewrites the query, generates sub-queries, retrieves from both indexes using RRF fusion, compresses results, and reranks with a BGE cross-encoder.
> **Generation** — The top-N chunks are packaged with a strict citation-enforcing system prompt and sent to the LLM (Groq by default)."

---

### "Why did you choose LangGraph over a simple LCEL chain?"

> "LCEL is great for linear pipelines, but our retrieval pipeline needs to be stateful and iterative. With LangGraph, each step is a node in a graph — it can be observed independently via LangSmith, retried without re-running earlier steps, and extended with conditional edges (e.g. skip compression for short contexts). It also makes the pipeline self-documenting: the graph structure is the architecture diagram."

---

### "What is Reciprocal Rank Fusion and why did you use it?"

> "RRF is a score fusion technique that combines two ranked lists without requiring their scores to be on the same scale. Instead of normalising BM25 scores to compare them with cosine similarities (which is error-prone), RRF only uses rank positions: `score = 1 / (k + rank)`. The constant k=60 dampens the impact of very high-ranked results, which prevents any single retriever from dominating. I tuned the BM25 weight at 0.3 based on empirical tests on a small benchmark."

---

### "How do you handle hallucinations?"

> "Two layers:
> **At the prompt level** — The system prompt explicitly instructs the model to only use provided context, cite sources inline, and say 'the documents don't contain this information' rather than speculate.
> **At the output level** — A lightweight heuristic checks that numerical values in the answer are also present in the retrieved context. If fewer than 30% of the numbers in the answer appear in the context, the answer is flagged as potentially ungrounded and a warning is shown in the UI.
> For even stronger guarantees, the RAGAS Faithfulness metric can be computed at inference time as an LLM-as-judge check."

---

### "How did you evaluate the system?"

> "I used the RAGAS framework, which defines four metrics:
> - **Faithfulness**: Does every claim in the answer follow from the retrieved context? (Scored by an LLM judge)
> - **Answer Relevancy**: Does the answer address the question? (Measured by embedding similarity between the answer and the query)
> - **Context Precision**: Are the retrieved chunks mostly relevant? (Proportion of retrieved chunks that are actually useful)
> - **Context Recall**: Do the retrieved chunks cover the ground truth? (Coverage of the expected answer in the context)
> I built a test harness in `src/evaluation/evaluator.py` that runs any CSV of question–answer pairs through the full pipeline and produces a per-case + aggregate report."

---

### "What would you improve if you had more time?"

> "Three things:
> 1. **Fine-tuned embeddings** — Fine-tune the BGE model on domain-specific document pairs using in-batch negatives. This can improve retrieval quality by 10–15% on specialised corpora.
> 2. **Streaming responses** — Use Streamlit's `st.write_stream` with the LangChain streaming API so the answer appears token-by-token instead of all at once.
> 3. **Background ingestion** — Move PDF processing to a Celery task queue so large files don't block the UI thread, and add a progress WebSocket to update the frontend in real time."

---

## Internship Report Chapter Outline

```
Chapter N: Smart Document Analyzer

N.1 Problem Statement
    • Challenge: information retrieval from large, complex PDF corpora
    • Existing approaches and their limitations (keyword search, simple Q&A)

N.2 System Architecture
    • Include the Mermaid diagram from README.md
    • High-level data flow narrative

N.3 Technical Deep-Dives
    N.3.1 PDF Ingestion & OCR Pipeline
    N.3.2 Hierarchical + Semantic Chunking Strategy
    N.3.3 Hybrid Vector + BM25 Retrieval
    N.3.4 LangGraph Agentic Retrieval Workflow
    N.3.5 Hallucination Guardrails & Confidence Scoring

N.4 Evaluation Results
    • RAGAS scores on test set (table)
    • Ablation: with/without reranking, with/without query rewriting

N.5 Deployment & Operations
    • Docker architecture
    • Performance characteristics table

N.6 Lessons Learned & Future Work
```
