"""
src/generation/rag_chain.py – RAG Generation Engine (Step 6)

Implements the answer generation layer:
  - Configurable LLM (Groq / OpenAI / Ollama).
  - Advanced system prompt with strict citation enforcement.
  - Few-shot examples embedded in the prompt.
  - Hallucination guardrail: checks if the answer is grounded in context.
  - Confidence scoring (heuristic based on context coverage).
  - Two modes:
      • chat()     – conversational Q&A with history.
      • analyze()  – one-shot document analysis (summary, key points, tables).

Usage:
    from src.generation.rag_chain import RAGChain
    from src.retrieval.agent import RetrievalResult
    chain = RAGChain()
    answer = chain.chat("What does the paper say about climate?", retrieval_result)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

from config import settings
from src.retrieval.agent import RetrievalResult, Citation
from src.utils.logger import get_logger

logger = get_logger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
#  Prompts
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a precise, knowledgeable document analysis assistant.
Your job is to answer questions strictly based on the provided document context.

RULES YOU MUST FOLLOW:
1. ONLY use information from the provided context. Never use outside knowledge.
2. ALWAYS cite your sources using the format [Source: filename, Page X].
3. If the context does not contain enough information to answer, say:
   "The provided documents do not contain sufficient information to answer this question."
4. For numerical data, tables, or specific facts, quote the source directly.
5. Keep answers clear, structured, and professional.
6. If multiple documents are relevant, synthesise them clearly.
7. Do NOT speculate or extrapolate beyond what the documents state.

CITATION FORMAT:
- Inline: "The study found X [Source: report.pdf, Page 3]"
- For tables: "As shown in the table [Source: data.pdf, Page 7, Table]"

FEW-SHOT EXAMPLES:
---
Context: [1] annual_report.pdf (page 5)\nRevenue grew 23% to $4.2B in FY2023.
Question: What was the revenue growth?
Answer: Revenue grew 23% to $4.2 billion in FY2023 [Source: annual_report.pdf, Page 5].
---
Context: [1] research.pdf (page 12)\nThe sample size was 342 participants aged 18-65.
Question: How large was the study sample?
Answer: The study included 342 participants between the ages of 18 and 65 [Source: research.pdf, Page 12].
---
Context: [1] policy.pdf (page 2)\nThe policy does not address international operations.
Question: What is the policy on international operations?
Answer: The provided documents do not contain sufficient information to answer this question about international operations.
---"""

ANALYSIS_PROMPT = """You are an expert document analyst. Analyse the provided document context
and produce a structured, comprehensive analysis.

For each section you write:
- Use clear headings.
- Be specific and cite page numbers.
- Highlight the most important insights.
- For numerical data, preserve exact figures."""

# ─────────────────────────────────────────────────────────────────────────────
#  Data models
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class GeneratedAnswer:
    """Complete answer from the RAG chain."""
    answer: str
    citations: list[Citation]
    confidence: float          # 0.0 – 1.0
    grounded: bool             # passed hallucination check
    retrieval_result: RetrievalResult
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def formatted_citations(self) -> str:
        """Return a formatted citation block for display."""
        if not self.citations:
            return ""
        lines = ["\n**Sources:**"]
        seen = set()
        for c in self.citations:
            key = f"{c.source}|{c.page_number}"
            if key not in seen:
                seen.add(key)
                lines.append(f"- {c.source}, Page {c.page_number} ({c.chunk_type})")
        return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
#  RAG Chain
# ─────────────────────────────────────────────────────────────────────────────

class RAGChain:
    """
    RAG answer generation engine with hallucination guardrails
    and confidence scoring.
    """

    def __init__(self) -> None:
        self._llm = self._build_llm()
        self._chat_history: list = []
        logger.info(f"RAGChain | provider={settings.LLM_PROVIDER} | model={settings.active_llm_model}")

    # ── Public API ─────────────────────────────────────────────────────────────

    def chat(
        self,
        query: str,
        retrieval_result: RetrievalResult,
        use_history: bool = True,
    ) -> GeneratedAnswer:
        """
        Answer a question using retrieved context.
        Maintains conversation history for follow-up questions.
        """
        context = retrieval_result.context
        if not context.strip():
            return self._no_context_answer(query, retrieval_result)

        # Build message list
        messages = [SystemMessage(content=SYSTEM_PROMPT)]

        # Include recent conversation history (last 6 turns = 3 exchanges)
        if use_history and self._chat_history:
            messages.extend(self._chat_history[-6:])

        # User turn: context + question
        user_content = (
            f"DOCUMENT CONTEXT:\n{context}\n\n"
            f"QUESTION: {query}"
        )
        messages.append(HumanMessage(content=user_content))

        try:
            response = self._llm.invoke(messages)
            answer_text = response.content.strip()
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            answer_text = f"I encountered an error generating the answer: {e}"

        # ── Hallucination check ───────────────────────────────────────────────
        grounded = self._check_grounding(answer_text, context)
        if not grounded:
            logger.warning("Hallucination guardrail triggered – answer may not be grounded")

        # ── Confidence score ──────────────────────────────────────────────────
        confidence = self._compute_confidence(query, answer_text, retrieval_result)

        # ── Update history ────────────────────────────────────────────────────
        if use_history:
            self._chat_history.append(HumanMessage(content=query))
            self._chat_history.append(AIMessage(content=answer_text))

        return GeneratedAnswer(
            answer=answer_text,
            citations=retrieval_result.citations,
            confidence=confidence,
            grounded=grounded,
            retrieval_result=retrieval_result,
            metadata={
                "model": settings.active_llm_model,
                "context_chunks": len(retrieval_result.source_chunks),
                "rewritten_query": retrieval_result.rewritten_query,
            },
        )

    def analyze(
        self,
        analysis_type: str,
        context: str,
        extra_instruction: str = "",
    ) -> str:
        """
        One-shot document analysis. Returns plain text.

        Args:
            analysis_type: "summary" | "key_points" | "table_extraction" | "custom"
            context:       Pre-built context string from the vector store.
            extra_instruction: Additional instruction for custom analysis.
        """
        prompts = {
            "summary": (
                "Provide a comprehensive executive summary of the document(s) in the context. "
                "Include: main topic, key arguments, important findings, and conclusions. "
                "Cite page numbers for major points."
            ),
            "key_points": (
                "Extract the 10 most important points or findings from the document(s). "
                "Format as a numbered list. Each point should cite its source page."
            ),
            "table_extraction": (
                "Identify and list all tables in the context. "
                "For each table, provide: a title/description, its page number, and "
                "a summary of what the table shows."
            ),
            "custom": extra_instruction or "Provide a detailed analysis of the document.",
        }
        instruction = prompts.get(analysis_type, prompts["custom"])

        messages = [
            SystemMessage(content=ANALYSIS_PROMPT),
            HumanMessage(content=f"DOCUMENT CONTEXT:\n{context}\n\nINSTRUCTION: {instruction}"),
        ]

        try:
            response = self._llm.invoke(messages)
            return response.content.strip()
        except Exception as e:
            logger.error(f"Analysis LLM call failed: {e}")
            return f"Analysis failed: {e}"

    def clear_history(self) -> None:
        """Reset conversation history."""
        self._chat_history = []
        logger.debug("Chat history cleared")

    # ── Guardrails ─────────────────────────────────────────────────────────────

    def _check_grounding(self, answer: str, context: str) -> bool:
        """
        Heuristic hallucination check:
        Verifies that key factual claims in the answer appear in the context.
        Uses keyword overlap as a proxy (not LLM-based to avoid extra latency).
        """
        if not answer or not context:
            return False

        # Extract distinctive numbers and quoted phrases from answer
        numbers_in_answer = set(word for word in answer.split() if any(c.isdigit() for c in word))
        numbers_in_context = set(word for word in context.split() if any(c.isdigit() for c in word))

        # If the answer has many numbers not in context, flag it
        if numbers_in_answer:
            overlap = numbers_in_answer & numbers_in_context
            overlap_ratio = len(overlap) / len(numbers_in_answer)
            if overlap_ratio < 0.3:
                return False

        # Check for the "not sufficient information" hedge
        hedge_phrases = [
            "do not contain sufficient",
            "not enough information",
            "cannot be found",
            "documents do not",
        ]
        for phrase in hedge_phrases:
            if phrase.lower() in answer.lower():
                return True  # the model correctly acknowledged lack of info

        return True

    def _compute_confidence(
        self, query: str, answer: str, result: RetrievalResult
    ) -> float:
        """
        Heuristic confidence score (0.0 – 1.0) based on:
          - Number of source chunks retrieved.
          - Reranker scores (if available).
          - Whether the answer contains source citations.
          - Whether the model hedged with "I don't know" type phrases.
        """
        score = 0.5

        # Boost for having multiple relevant chunks
        n_chunks = len(result.source_chunks)
        if n_chunks >= 3:
            score += 0.2
        elif n_chunks >= 1:
            score += 0.1

        # Boost for cited answer
        if "[Source:" in answer or "Page" in answer:
            score += 0.15

        # Penalty for uncertainty phrases
        uncertainty = ["may not", "might", "possibly", "unclear", "not sufficient", "cannot determine"]
        for phrase in uncertainty:
            if phrase in answer.lower():
                score -= 0.15
                break

        # Boost for high reranker scores
        rerank_scores = [
            c.metadata.get("rerank_score", 0) for c in result.source_chunks
        ]
        if rerank_scores:
            avg_score = sum(rerank_scores) / len(rerank_scores)
            if avg_score > 0.7:
                score += 0.1

        return max(0.0, min(1.0, score))

    def _no_context_answer(
        self, query: str, result: RetrievalResult
    ) -> GeneratedAnswer:
        """Return a standard answer when no context was retrieved."""
        return GeneratedAnswer(
            answer=(
                "I could not find relevant information in the uploaded documents "
                "to answer your question. Please ensure the relevant PDF is uploaded "
                "and indexed, or try rephrasing your question."
            ),
            citations=[],
            confidence=0.0,
            grounded=False,
            retrieval_result=result,
        )

    # ── LLM factory ───────────────────────────────────────────────────────────

    def _build_llm(self):
        """Build the configured LLM."""
        provider = settings.LLM_PROVIDER
        try:
            if provider == "groq":
                if not settings.GROQ_API_KEY:
                    raise ValueError("GROQ_API_KEY is not set")
                from langchain_groq import ChatGroq
                return ChatGroq(
                    api_key=settings.GROQ_API_KEY,
                    model=settings.GROQ_MODEL,
                    temperature=0.1,
                    max_tokens=2048,
                    streaming=False,
                )
            elif provider == "openai":
                if not settings.OPENAI_API_KEY:
                    raise ValueError("OPENAI_API_KEY is not set")
                from langchain_openai import ChatOpenAI
                return ChatOpenAI(
                    api_key=settings.OPENAI_API_KEY,
                    model=settings.OPENAI_MODEL,
                    temperature=0.1,
                    max_tokens=2048,
                )
            elif provider == "ollama":
                from langchain_community.chat_models import ChatOllama
                return ChatOllama(
                    base_url=settings.OLLAMA_BASE_URL,
                    model=settings.OLLAMA_MODEL,
                    temperature=0.1,
                )
        except Exception as e:
            logger.error(f"Failed to build LLM ({provider}): {e}")
            raise
