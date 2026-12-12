import json
import math
import re

from sqlalchemy.orm import Session

from core.models import EvaluationRun
from core.pipeline import RAGPipeline
from core.schemas import ChatRequest, EvalSample, UserContext

DEFAULT_BFSI_SAMPLES: list[EvalSample] = [
    EvalSample(
        question="What are the minimum equity allocation requirements for a Multi Cap Fund?",
        ground_truth="Multi Cap Fund requires minimum 75% investment in equity with 25% each in large, mid, and small cap stocks.",
    ),
    EvalSample(
        question="Where must a Suspicious Transaction Report (STR) be filed?",
        ground_truth="Suspicious Transaction Reports must be filed with FIU-IND.",
    ),
]


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def _token_overlap_score(reference: str, candidate: str) -> float:
    ref_tokens = set(re.findall(r"[a-z0-9%]+", reference.lower()))
    cand_tokens = set(re.findall(r"[a-z0-9%]+", candidate.lower()))
    if not ref_tokens:
        return 0.0
    return len(ref_tokens & cand_tokens) / len(ref_tokens)


def run_ragas_evaluation(
    db: Session,
    rag: RAGPipeline,
    user: UserContext,
    samples: list[EvalSample],
    top_k: int = 5,
) -> EvaluationRun:
    eval_samples = samples or DEFAULT_BFSI_SAMPLES
    rows: list[dict[str, object]] = []

    faithfulness_scores: list[float] = []
    relevancy_scores: list[float] = []
    precision_scores: list[float] = []
    recall_scores: list[float] = []
    latencies: list[float] = []

    for sample in eval_samples:
        response = rag.query_document(
            db=db,
            user=user,
            request=ChatRequest(question=sample.question, top_k=top_k),
        )
        latencies.append(response.latency_ms)

        combined_context = " ".join(src.excerpt for src in response.sources)
        if combined_context:
            vecs = rag.embedder.embed_texts(
                [sample.question, response.answer, combined_context, sample.ground_truth]
            )
            q_vec, ans_vec, ctx_vec, gt_vec = vecs
            faithfulness = round(_cosine_similarity(ans_vec, ctx_vec), 4)
            relevancy = round(_cosine_similarity(q_vec, ans_vec), 4)
            precision = round(_cosine_similarity(ctx_vec, gt_vec), 4)
            recall = round(
                max(
                    _token_overlap_score(sample.ground_truth, combined_context),
                    _cosine_similarity(gt_vec, ctx_vec),
                ),
                4,
            )
        else:
            faithfulness = relevancy = precision = recall = 0.0

        faithfulness_scores.append(faithfulness)
        relevancy_scores.append(relevancy)
        precision_scores.append(precision)
        recall_scores.append(recall)

        rows.append(
            {
                "question": sample.question,
                "answer_preview": response.answer[:240],
                "sources": len(response.sources),
                "latency_ms": response.latency_ms,
                "faithfulness": faithfulness,
                "answer_relevancy": relevancy,
                "context_precision": precision,
                "context_recall": recall,
            }
        )

    count = max(len(eval_samples), 1)
    run = EvaluationRun(
        run_by=user.email,
        dataset_size=len(eval_samples),
        faithfulness=round(sum(faithfulness_scores) / count, 4),
        answer_relevancy=round(sum(relevancy_scores) / count, 4),
        context_precision=round(sum(precision_scores) / count, 4),
        context_recall=round(sum(recall_scores) / count, 4),
        avg_latency_ms=round(sum(latencies) / count, 2),
        details_json=json.dumps(rows),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run