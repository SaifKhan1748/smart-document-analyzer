# 🎬 Smart Document Analyzer – 2-Minute Demo Script

> **Format:** Screen recording with narration.  
> **Tools:** OBS / Loom / QuickTime + any PDF of your choice (research paper recommended).  
> **Total time:** ~2 minutes.

---

## Pre-demo setup checklist

- [ ] Add `GROQ_API_KEY` to `.env`
- [ ] Run `./scripts/run.sh` and wait for the app to open
- [ ] Have 2–3 PDF files ready to upload (e.g. a research paper, annual report, technical manual)
- [ ] Clear any previous session data: `make clean-data`
- [ ] Browser zoom: 90% so the full UI is visible

---

## Script

### 00:00 – 00:12 | Opening shot — show the running app

> "This is the **Smart Document Analyzer** — a production-grade RAG system
> I built from scratch using LangChain, LangGraph, ChromaDB, and Streamlit.
> It can ingest any PDF — including scanned documents — and answer questions
> with precise, page-level citations."

*[Show the app home screen with the sidebar visible.]*

---

### 00:12 – 00:35 | Upload & process PDFs

> "I'll upload a research paper and an annual report. Watch how the system
> parses, chunks, and indexes them into a persistent vector store."

*[Drag two PDFs into the uploader. Click ⚡ Process.]*
*[Show the progress bar advancing through Parse → Chunk → Index.]*
*[Point to the sidebar where indexed docs appear with chunk counts.]*

> "Under the hood it's using Unstructured.io for layout-aware parsing,
> a hierarchical + semantic chunker that preserves document structure,
> and a hybrid ChromaDB + BM25 index for the best of semantic and keyword search."

---

### 00:35 – 01:05 | Chat — ask a question

> "Now I can ask a question."

*[Click the Chat tab. Type: "What is the main methodology used in the study?"]*

> "The LangGraph agent rewrites my query, generates sub-queries for broader
> recall, retrieves and compresses candidates, then reranks with a BGE
> cross-encoder before sending the final context to the LLM."

*[Answer appears. Point to the response.]*

> "Notice the inline citations — source file and page number.
> I can expand the source cards to see the exact excerpt."

*[Click the source card expander. Show the page number and excerpt.]*

> "The confidence score tells me how well the answer is grounded
> in the retrieved context."

---

### 01:05 – 01:25 | Summary & Tables tabs

*[Click Summary tab. Select one document. Click Generate.]*

> "The Summary tab produces an executive summary or key-points list
> for any document, useful for quickly onboarding to a new report."

*[Wait for summary. Briefly scroll through it.]*

*[Click Tables tab. Click Find Tables.]*

> "Tables are extracted separately during ingestion and stored
> as Markdown chunks — you can browse them here."

---

### 01:25 – 01:45 | Advanced Analysis

*[Click Advanced Analysis tab.]*
*[Change the prompt to: "Identify any financial figures and compare performance across years."]*
*[Click Run Analysis.]*

> "The Advanced tab accepts any custom instruction. Here I'm asking it
> to compare financial figures across years — something that would take
> hours to do manually across a 200-page report."

---

### 01:45 – 02:00 | Closing — evaluation & architecture

*[Click Evaluation tab briefly.]*

> "Finally, the Evaluation tab runs RAGAS metrics — Faithfulness,
> Answer Relevancy, Context Precision and Recall — so the quality
> of the pipeline is measurable, not just qualitative."

*[Switch to a terminal. Show `make test`.]*

> "The full test suite runs in seconds. The system is Docker-ready,
> supports Groq, OpenAI, and local Ollama models, and ships with
> a one-command setup script. Full source code is on GitHub."

*[End on the app running cleanly.]*

---

## Suggested follow-up questions to demo (if time allows)

1. "What were the key findings of the study?" ← tests cross-document synthesis
2. "How many participants were in the experiment?" ← tests numerical precision
3. "Summarise page 5 of [filename]" ← tests metadata filtering
4. "What does the revenue table on page 12 show?" ← tests table retrieval

---

## Key talking points for Q&A

| Question | Your answer |
|---|---|
| Why LangGraph vs a simple chain? | Enables stateful, iterative retrieval — the agent can loop, decompose queries, and handle multi-step reasoning that a linear chain can't. |
| Why hybrid search? | Pure vector search misses exact keyword matches (names, codes, figures). BM25 covers that gap. RRF fusion gets the best of both worlds. |
| Why BGE over all-MiniLM? | BGE outperforms MiniLM on MTEB retrieval benchmarks by ~5–8% while staying similarly small and fast. |
| How do you prevent hallucinations? | Strict system prompt, contextual compression, numerical grounding check, and a confidence score that flags low-grounding answers. |
| How did you evaluate? | RAGAS framework: Faithfulness checks if the answer is entailed by context; Answer Relevancy checks if it addresses the question. |
