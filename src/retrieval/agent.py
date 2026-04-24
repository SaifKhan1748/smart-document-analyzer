"""
src/retrieval/agent.py – LangGraph Retrieval Agent (Step 5)

Implements an agentic retrieval workflow as a LangGraph state machine:

  ┌─────────────────────────────────────────────────────┐
  │  User Query                                         │
  │       ↓                                             │
  │  [1] Query Analysis & Decomposition                 │
  │       ↓                                             │
  │  [2] Multi-Query Expansion                          │
  │       ↓                                             │
  │  [3] Parallel Retrieval (vector + BM25)             │
  │       ↓                                             │
  │  [4] Contextual Compression                         │
  │       ↓                                             │
  │  [5] BGE / Cohere Reranking                         │
  │       ↓                                             │
  │  [6] Citation Assembly                              │
  │       ↓                                             │
  │  Retrieved Context + Citations                      │
  └─────────────────────────────────────────────────────┘

Usage:
    from src.retrieval.agent import RetrievalAgent
    agent = RetrievalAgent(vectorstore_manager)
    result = agent.retrieve("What is the main finding?")
    # result.context, result.source_chunks, result.citations
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, TypedDict

from langchain_core.documents import Document

from config import settings
from src.embeddings.vectorstore import VectorStoreManager
from src.utils.logger import get_logger

logger = get_logger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
#  Data models
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Citation:
    source: str        # PDF filename
    page_number: int
    chunk_type: str    # text | table | heading
    excerpt: str       # short preview of the chunk


@dataclass
class RetrievalResult:
    """Complete result from the retrieval agent."""
    query: str
    rewritten_query: str
    context: str                   # concatenated chunk text for the LLM
    source_chunks: list[Document]  # raw chunks with metadata
    citations: list[Citation]      # formatted citation list
    metadata: dict[str, Any] = field(default_factory=dict)


# LangGraph state dict
class AgentState(TypedDict):
    query: str
    rewritten_query: str
    sub_queries: list[str]
    all_retrieved: list[Document]
    compressed: list[Document]
    reranked: list[Document]
    citations: list[Citation]
    metadata: dict[str, Any]


# ─────────────────────────────────────────────────────────────────────────────
#  Retrieval Agent
# ─────────────────────────────────────────────────────────────────────────────

class RetrievalAgent:
    """
    LangGraph-based multi-step retrieval agent.

    Builds a graph with nodes for query rewriting, multi-query expansion,
    retrieval, compression, reranking, and citation assembly.
    """

    def __init__(
        self,
        vectorstore: VectorStoreManager,
        filter_meta: dict[str, Any] | None = None,
    ) -> None:
        self._vs = vectorstore
        self._filter = filter_meta
        self._llm = self._build_llm()
        self._reranker = self._build_reranker()
        self._graph = self._build_graph()
        logger.info("RetrievalAgent initialised")

    # ── Public API ─────────────────────────────────────────────────────────────

    def retrieve(
        self,
        query: str,
        filter_meta: dict[str, Any] | None = None,
    ) -> RetrievalResult:
        """
        Run the full agentic retrieval pipeline.

        Args:
            query:       User's natural-language question.
            filter_meta: Optional metadata filter (e.g. {"source": "doc.pdf"}).

        Returns:
            RetrievalResult with context, chunks, and citations.
        """
        effective_filter = filter_meta or self._filter
        logger.info(f"Retrieving for: '{query[:80]}…'")

        initial_state: AgentState = {
            "query": query,
            "rewritten_query": query,
            "sub_queries": [],
            "all_retrieved": [],
            "compressed": [],
            "reranked": [],
            "citations": [],
            "metadata": {"filter": effective_filter},
        }

        try:
            final_state = self._graph.invoke(initial_state)
        except Exception as e:
            logger.error(f"Retrieval graph error: {e} – falling back to direct search")
            final_state = self._fallback_retrieve(query, effective_filter)

        return self._build_result(final_state)

    # ── Graph construction ─────────────────────────────────────────────────────

    def _build_graph(self):
        """Build the LangGraph state machine."""
        try:
            from langgraph.graph import StateGraph, END

            graph = StateGraph(AgentState)
            graph.add_node("rewrite_query",   self._node_rewrite_query)
            graph.add_node("expand_queries",  self._node_expand_queries)
            graph.add_node("retrieve",        self._node_retrieve)
            graph.add_node("compress",        self._node_compress)
            graph.add_node("rerank",          self._node_rerank)
            graph.add_node("assemble_citations", self._node_assemble_citations)

            graph.set_entry_point("rewrite_query")
            graph.add_edge("rewrite_query",    "expand_queries")
            graph.add_edge("expand_queries",   "retrieve")
            graph.add_edge("retrieve",         "compress")
            graph.add_edge("compress",         "rerank")
            graph.add_edge("rerank",           "assemble_citations")
            graph.add_edge("assemble_citations", END)

            return graph.compile()
        except ImportError:
            logger.warning("LangGraph not available – using sequential pipeline")
            return self._build_sequential_pipeline()

    # ── Graph Nodes ───────────────────────────────────────────────────────────

    def _node_rewrite_query(self, state: AgentState) -> AgentState:
        """Node 1: Rewrite the query for better retrieval."""
        query = state["query"]
        rewritten = self._rewrite_query(query)
        state["rewritten_query"] = rewritten
        logger.debug(f"Query rewrite: '{query}' → '{rewritten}'")
        return state

    def _node_expand_queries(self, state: AgentState) -> AgentState:
        """Node 2: Generate multiple query variants for broader recall."""
        sub_queries = self._expand_query(state["rewritten_query"])
        state["sub_queries"] = sub_queries
        logger.debug(f"Sub-queries: {sub_queries}")
        return state

    def _node_retrieve(self, state: AgentState) -> AgentState:
        """Node 3: Run retrieval for all queries and de-duplicate results."""
        all_queries = [state["rewritten_query"]] + state["sub_queries"]
        effective_filter = state["metadata"].get("filter")

        seen_content: set[str] = set()
        all_docs: list[Document] = []

        for q in all_queries:
            docs = self._vs.search(q, k=settings.RETRIEVER_TOP_K, filter_meta=effective_filter)
            for doc in docs:
                key = doc.page_content[:100]
                if key not in seen_content:
                    seen_content.add(key)
                    all_docs.append(doc)

        logger.debug(f"Retrieved {len(all_docs)} unique chunks across {len(all_queries)} queries")
        state["all_retrieved"] = all_docs
        return state

    def _node_compress(self, state: AgentState) -> AgentState:
        """Node 4: Contextual compression – keep only query-relevant sentences."""
        compressed = self._compress_documents(
            state["rewritten_query"], state["all_retrieved"]
        )
        state["compressed"] = compressed
        return state

    def _node_rerank(self, state: AgentState) -> AgentState:
        """Node 5: Rerank compressed chunks using a cross-encoder."""
        reranked = self._rerank_documents(
            state["rewritten_query"], state["compressed"]
        )
        state["reranked"] = reranked[: settings.RERANKER_TOP_N]
        return state

    def _node_assemble_citations(self, state: AgentState) -> AgentState:
        """Node 6: Build citation objects from the final chunk list."""
        citations = []
        for doc in state["reranked"]:
            meta = doc.metadata
            citations.append(Citation(
                source=meta.get("source", "Unknown"),
                page_number=meta.get("page_number", 0),
                chunk_type=meta.get("chunk_type", "text"),
                excerpt=doc.page_content[:200].replace("\n", " ") + "…",
            ))
        state["citations"] = citations
        return state

    # ── Node implementations ──────────────────────────────────────────────────

    def _rewrite_query(self, query: str) -> str:
        """Use LLM to rewrite the query for better document retrieval."""
        if self._llm is None:
            return query
        try:
            prompt = (
                "Rewrite the following user question to be more specific and "
                "optimised for searching a document database. "
                "Output only the rewritten question, nothing else.\n\n"
                f"Original question: {query}\n\nRewritten question:"
            )
            response = self._llm.invoke(prompt)
            rewritten = response.content.strip().strip('"').strip("'")
            return rewritten if rewritten else query
        except Exception as e:
            logger.warning(f"Query rewrite failed: {e}")
            return query

    def _expand_query(self, query: str) -> list[str]:
        """Generate 2-3 sub-queries to improve recall."""
        if self._llm is None:
            return []
        try:
            prompt = (
                "Given the following question, generate 2 different, complementary "
                "search queries that together cover the topic more thoroughly.\n"
                "Output each query on a separate line, numbered 1. and 2.\n"
                "Do not include any other text.\n\n"
                f"Question: {query}\n\nAlternative queries:"
            )
            response = self._llm.invoke(prompt)
            lines = response.content.strip().split("\n")
            sub_queries = []
            for line in lines:
                # Strip numbering like "1. " or "- "
                clean = re.sub(r"^[\d\.\-\*\s]+", "", line).strip()
                if clean and clean.lower() != query.lower():
                    sub_queries.append(clean)
            return sub_queries[:3]  # max 3 sub-queries
        except Exception as e:
            logger.warning(f"Query expansion failed: {e}")
            return []

    def _compress_documents(
        self, query: str, docs: list[Document]
    ) -> list[Document]:
        """
        Contextual compression: for each document, extract only the
        sentences that are directly relevant to the query.
        Uses a lightweight LLM call; falls back to returning docs unchanged.
        """
        if self._llm is None or not docs:
            return docs

        compressed: list[Document] = []
        for doc in docs:
            try:
                prompt = (
                    f"Given the question: '{query}'\n\n"
                    f"Extract ONLY the sentences from the following passage that are "
                    f"directly relevant to answering the question. "
                    f"If nothing is relevant, output exactly: NOT_RELEVANT\n\n"
                    f"Passage:\n{doc.page_content[:1500]}\n\nRelevant sentences:"
                )
                response = self._llm.invoke(prompt)
                compressed_text = response.content.strip()
                if compressed_text and "NOT_RELEVANT" not in compressed_text:
                    new_doc = Document(
                        page_content=compressed_text,
                        metadata={**doc.metadata, "compressed": True},
                    )
                    compressed.append(new_doc)
                # else: skip this chunk
            except Exception:
                compressed.append(doc)  # include original on error

        logger.debug(
            f"Contextual compression: {len(docs)} → {len(compressed)} chunks"
        )
        return compressed if compressed else docs  # never return empty

    def _rerank_documents(
        self, query: str, docs: list[Document]
    ) -> list[Document]:
        """Rerank documents using the configured cross-encoder."""
        if not self._reranker or not docs:
            return docs
        try:
            reranker_name = settings.RERANKER

            if reranker_name == "bge":
                return self._rerank_bge(query, docs)
            elif reranker_name == "cohere":
                return self._rerank_cohere(query, docs)
            else:
                return docs
        except Exception as e:
            logger.warning(f"Reranking failed: {e} – returning un-reranked results")
            return docs

    def _rerank_bge(self, query: str, docs: list[Document]) -> list[Document]:
        """Rerank using BGE cross-encoder (sentence-transformers)."""
        from sentence_transformers import CrossEncoder

        model = CrossEncoder(settings.RERANKER_MODEL, device="cpu")
        pairs = [[query, doc.page_content[:512]] for doc in docs]
        scores = model.predict(pairs, show_progress_bar=False)

        scored = sorted(
            zip(scores, docs), key=lambda x: float(x[0]), reverse=True
        )
        reranked = []
        for score, doc in scored:
            d = Document(
                page_content=doc.page_content,
                metadata={**doc.metadata, "rerank_score": float(score)},
            )
            reranked.append(d)
        logger.debug(f"BGE reranking complete: {len(reranked)} docs")
        return reranked

    def _rerank_cohere(self, query: str, docs: list[Document]) -> list[Document]:
        """Rerank using Cohere rerank API."""
        import cohere
        co = cohere.Client(settings.COHERE_API_KEY)
        texts = [doc.page_content[:512] for doc in docs]
        response = co.rerank(
            query=query, documents=texts, model="rerank-english-v2.0", top_n=len(docs)
        )
        reranked = []
        for result in response.results:
            doc = docs[result.index]
            d = Document(
                page_content=doc.page_content,
                metadata={**doc.metadata, "rerank_score": result.relevance_score},
            )
            reranked.append(d)
        return reranked

    # ── Fallback ──────────────────────────────────────────────────────────────

    def _fallback_retrieve(
        self, query: str, filter_meta: dict | None
    ) -> AgentState:
        """Simple direct search when the graph fails."""
        docs = self._vs.search(query, k=settings.RETRIEVER_TOP_K, filter_meta=filter_meta)
        docs = docs[: settings.RERANKER_TOP_N]
        citations = [
            Citation(
                source=d.metadata.get("source", "Unknown"),
                page_number=d.metadata.get("page_number", 0),
                chunk_type=d.metadata.get("chunk_type", "text"),
                excerpt=d.page_content[:200],
            )
            for d in docs
        ]
        return AgentState(
            query=query,
            rewritten_query=query,
            sub_queries=[],
            all_retrieved=docs,
            compressed=docs,
            reranked=docs,
            citations=citations,
            metadata={},
        )

    def _build_result(self, state: AgentState) -> RetrievalResult:
        """Convert final state into a RetrievalResult."""
        chunks = state["reranked"] or state["compressed"] or state["all_retrieved"]
        context = "\n\n---\n\n".join(
            f"[Source: {c.page_content}" for c in chunks
        ) if chunks else ""
        # Better context format
        context_parts = []
        for i, chunk in enumerate(chunks):
            meta = chunk.metadata
            header = (
                f"[{i+1}] {meta.get('source','?')} "
                f"(page {meta.get('page_number','?')}"
                f"{', section: ' + meta.get('section_title') if meta.get('section_title') else ''})"
            )
            context_parts.append(f"{header}\n{chunk.page_content}")
        context = "\n\n---\n\n".join(context_parts)

        return RetrievalResult(
            query=state["query"],
            rewritten_query=state["rewritten_query"],
            context=context,
            source_chunks=chunks,
            citations=state["citations"],
            metadata=state.get("metadata", {}),
        )

    # ── LLM / Reranker factories ──────────────────────────────────────────────

    def _build_llm(self):
        """Build a lightweight LLM for query manipulation tasks."""
        try:
            provider = settings.LLM_PROVIDER
            if provider == "groq" and settings.GROQ_API_KEY:
                from langchain_groq import ChatGroq
                return ChatGroq(
                    api_key=settings.GROQ_API_KEY,
                    model=settings.GROQ_MODEL,
                    temperature=0,
                    max_tokens=512,
                )
            elif provider == "openai" and settings.OPENAI_API_KEY:
                from langchain_openai import ChatOpenAI
                return ChatOpenAI(
                    api_key=settings.OPENAI_API_KEY,
                    model=settings.OPENAI_MODEL,
                    temperature=0,
                    max_tokens=512,
                )
            elif provider == "ollama":
                from langchain_community.chat_models import ChatOllama
                return ChatOllama(
                    base_url=settings.OLLAMA_BASE_URL,
                    model=settings.OLLAMA_MODEL,
                    temperature=0,
                )
        except Exception as e:
            logger.warning(f"LLM build failed for retrieval agent: {e}")
        return None

    def _build_reranker(self):
        """Return True if reranking is enabled, None if disabled."""
        if settings.RERANKER == "none":
            return None
        try:
            if settings.RERANKER == "bge":
                from sentence_transformers import CrossEncoder  # noqa
                return True
            elif settings.RERANKER == "cohere":
                import cohere  # noqa
                return True
        except ImportError as e:
            logger.warning(f"Reranker '{settings.RERANKER}' not available: {e}")
        return None

    def _build_sequential_pipeline(self):
        """Fallback when LangGraph is not installed."""
        class SequentialPipeline:
            def __init__(self, agent):
                self._agent = agent

            def invoke(self, state):
                state = self._agent._node_rewrite_query(state)
                state = self._agent._node_expand_queries(state)
                state = self._agent._node_retrieve(state)
                state = self._agent._node_compress(state)
                state = self._agent._node_rerank(state)
                state = self._agent._node_assemble_citations(state)
                return state

        return SequentialPipeline(self)
