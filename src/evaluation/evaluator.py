"""
src/evaluation/evaluator.py – RAGAS Evaluation (Step 8)

Evaluates the RAG pipeline using the RAGAS framework:
  - Faithfulness:        Does the answer stick to the retrieved context?
  - Answer Relevancy:   How relevant is the answer to the question?
  - Context Precision:  Are the retrieved chunks precise (low noise)?
  - Context Recall:     Do the retrieved chunks cover the ground truth?

Also provides:
  - A quick smoke-test that runs a small sample Q&A set.
  - A CSV report of all evaluation results.

Usage:
    from src.evaluation.evaluator import RAGASEvaluator
    evaluator = RAGASEvaluator(rag_chain, retrieval_agent)
    report = evaluator.evaluate(test_cases)   # list[TestCase]
    evaluator.save_report(report, "eval_report.csv")
"""

from __future__ import annotations

import json
import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class TestCase:
    """A single evaluation test case."""
    question: str
    ground_truth: str              # expected answer
    relevant_doc: str = ""         # filename of the expected source document


@dataclass
class EvalResult:
    """Evaluation result for a single test case."""
    question: str
    generated_answer: str
    ground_truth: str
    faithfulness: float        # 0.0 – 1.0
    answer_relevancy: float    # 0.0 – 1.0
    context_precision: float   # 0.0 – 1.0
    context_recall: float      # 0.0 – 1.0
    citations: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def avg_score(self) -> float:
        return (
            self.faithfulness + self.answer_relevancy
            + self.context_precision + self.context_recall
        ) / 4


@dataclass
class EvalReport:
    """Aggregated evaluation report."""
    results: list[EvalResult]
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def avg_faithfulness(self) -> float:
        return self._avg("faithfulness")

    @property
    def avg_answer_relevancy(self) -> float:
        return self._avg("answer_relevancy")

    @property
    def avg_context_precision(self) -> float:
        return self._avg("context_precision")

    @property
    def avg_context_recall(self) -> float:
        return self._avg("context_recall")

    @property
    def overall_score(self) -> float:
        return (
            self.avg_faithfulness + self.avg_answer_relevancy
            + self.avg_context_precision + self.avg_context_recall
        ) / 4

    def _avg(self, attr: str) -> float:
        vals = [getattr(r, attr) for r in self.results]
        return sum(vals) / len(vals) if vals else 0.0

    def summary(self) -> dict:
        return {
            "total_cases": len(self.results),
            "avg_faithfulness": round(self.avg_faithfulness, 3),
            "avg_answer_relevancy": round(self.avg_answer_relevancy, 3),
            "avg_context_precision": round(self.avg_context_precision, 3),
            "avg_context_recall": round(self.avg_context_recall, 3),
            "overall_score": round(self.overall_score, 3),
            "timestamp": self.timestamp,
        }


class RAGASEvaluator:
    """Runs RAGAS evaluation on a set of test cases."""

    def __init__(self, rag_chain, retrieval_agent) -> None:
        self._chain = rag_chain
        self._agent = retrieval_agent
        self._ragas_available = self._check_ragas()

    def evaluate(self, test_cases: list[TestCase]) -> EvalReport:
        """
        Evaluate the RAG pipeline on the given test cases.
        Uses RAGAS if available, otherwise falls back to heuristic scoring.
        """
        if not test_cases:
            return EvalReport(results=[])

        logger.info(f"Running evaluation on {len(test_cases)} test cases...")
        results: list[EvalResult] = []

        for i, tc in enumerate(test_cases, 1):
            logger.debug(f"Evaluating [{i}/{len(test_cases)}]: {tc.question[:60]}…")
            try:
                result = self._evaluate_single(tc)
                results.append(result)
            except Exception as e:
                logger.warning(f"Evaluation failed for case {i}: {e}")

        report = EvalReport(results=results)
        logger.success(f"Evaluation complete – overall score: {report.overall_score:.3f}")
        logger.info(json.dumps(report.summary(), indent=2))
        return report

    def _evaluate_single(self, tc: TestCase) -> EvalResult:
        """Run a single test case through the full pipeline and score it."""
        # Step 1: Retrieve
        retrieval = self._agent.retrieve(tc.question)

        # Step 2: Generate
        answer_obj = self._chain.chat(tc.question, retrieval, use_history=False)
        answer_text = answer_obj.answer
        context = retrieval.context

        if self._ragas_available:
            scores = self._ragas_score(tc.question, answer_text, context, tc.ground_truth)
        else:
            scores = self._heuristic_score(tc.question, answer_text, context, tc.ground_truth)

        return EvalResult(
            question=tc.question,
            generated_answer=answer_text,
            ground_truth=tc.ground_truth,
            faithfulness=scores["faithfulness"],
            answer_relevancy=scores["answer_relevancy"],
            context_precision=scores["context_precision"],
            context_recall=scores["context_recall"],
            citations=[f"{c.source} p.{c.page_number}" for c in retrieval.citations],
        )

    def _ragas_score(
        self, question: str, answer: str, context: str, ground_truth: str
    ) -> dict[str, float]:
        """Score using the official RAGAS library."""
        try:
            from ragas import evaluate
            from ragas.metrics import (
                faithfulness,
                answer_relevancy,
                context_precision,
                context_recall,
            )
            from datasets import Dataset

            dataset = Dataset.from_dict({
                "question": [question],
                "answer": [answer],
                "contexts": [[context]],
                "ground_truth": [ground_truth],
            })
            result = evaluate(
                dataset,
                metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
            )
            return {
                "faithfulness": float(result["faithfulness"]),
                "answer_relevancy": float(result["answer_relevancy"]),
                "context_precision": float(result["context_precision"]),
                "context_recall": float(result["context_recall"]),
            }
        except Exception as e:
            logger.warning(f"RAGAS scoring failed: {e} – using heuristic")
            return self._heuristic_score(question, answer, context, ground_truth)

    def _heuristic_score(
        self, question: str, answer: str, context: str, ground_truth: str
    ) -> dict[str, float]:
        """Lightweight heuristic scoring when RAGAS is unavailable."""
        from src.utils.helpers import normalize_text

        def token_overlap(a: str, b: str) -> float:
            a_tokens = set(normalize_text(a).lower().split())
            b_tokens = set(normalize_text(b).lower().split())
            if not a_tokens or not b_tokens:
                return 0.0
            return len(a_tokens & b_tokens) / len(a_tokens | b_tokens)

        faithfulness = token_overlap(answer, context)
        answer_relevancy = token_overlap(answer, question) + token_overlap(answer, ground_truth) * 0.5
        context_precision = token_overlap(context, ground_truth)
        context_recall = token_overlap(context, ground_truth)

        return {
            "faithfulness": min(faithfulness * 2, 1.0),
            "answer_relevancy": min(answer_relevancy * 1.5, 1.0),
            "context_precision": min(context_precision * 2, 1.0),
            "context_recall": min(context_recall * 2, 1.0),
        }

    def save_report(self, report: EvalReport, output_path: str | Path) -> None:
        """Save evaluation results to a CSV file."""
        path = Path(output_path)
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "question", "faithfulness", "answer_relevancy",
                "context_precision", "context_recall", "avg_score",
                "citations", "generated_answer"
            ])
            writer.writeheader()
            for r in report.results:
                writer.writerow({
                    "question": r.question,
                    "faithfulness": round(r.faithfulness, 3),
                    "answer_relevancy": round(r.answer_relevancy, 3),
                    "context_precision": round(r.context_precision, 3),
                    "context_recall": round(r.context_recall, 3),
                    "avg_score": round(r.avg_score, 3),
                    "citations": "; ".join(r.citations),
                    "generated_answer": r.generated_answer[:300],
                })
        logger.info(f"Evaluation report saved to {path}")

    def _check_ragas(self) -> bool:
        try:
            import ragas  # noqa
            return True
        except ImportError:
            logger.warning("RAGAS not installed – using heuristic evaluation")
            return False
