"""
Semantic reranking for enterprise RAG retrieval.

This module improves the candidate list returned by Qdrant before it is sent
to the answer-generating LLM.

Retrieval has two stages:

1. Vector search is fast and broad.  It turns the query and documents into
   embeddings and finds candidates with cosine similarity.  Because this step
   compares independent embeddings, it may miss important query/document
   relationships or allow a vaguely similar chunk to rank too highly.
2. Reranking is slower but more precise.  FlashRank sends the query and each
   candidate to a cross-encoder model together, allowing the model to judge
   how relevant each passage is to that specific question.

Why reranking matters:

* It moves genuinely relevant passages ahead of merely similar passages.
* It removes less useful candidates from the small context window.
* It gives the language model less noise and more evidence for its answer.
* It improves answer quality while keeping retrieval cost low, because
  reranking only processes the already-filtered candidate set.

The reranker is an optional quality improvement.  If model loading or scoring
fails, this module returns the original Qdrant ordering instead of breaking
the RAG workflow.
"""

import time
import logfire
from flashrank import Ranker, RerankRequest

# Lazy initialization avoids downloading/loading the ONNX model during module
# import.  The first call waits until application logging is available, and
# subsequent calls reuse the same in-memory Ranker instance.
_ranker = None


def _get_ranker() -> Ranker:
    """
    Initialize and return the local FlashRank reranker.

    FlashRank uses the ms-marco-MiniLM-L-6-v2 ONNX model.  It runs locally,
    which keeps document text out of a separate reranking API and provides fast
    repeated scoring.  The primary cache directory is first-party application
    storage; the normal Ranker cache is used as a fallback if it is unavailable.
    """
    global _ranker
    if _ranker is None:
        logfire.info("🧠 Initializing FlashRank Model (ms-marco-MiniLM-L-6-v2) locally...")
        try:
            # A known writable cache directory is useful when the process runs
            # with production permissions or in a container.
            _ranker = Ranker(cache_dir="/tmp/flashrank")
        except Exception:
            # On systems where /tmp/flashrank cannot be used, let FlashRank
            # choose its normal cache location instead.
            _ranker = Ranker()
    return _ranker



def rerank_documents(query: str, documents: list[str], top_n: int = 5) -> list[str]:
    """
    Re-score retrieval candidates and return the most relevant passages.

    Args:
        query: The refined technical question or search topic produced by the
            planner.
        documents: Candidate text chunks previously retrieved from Qdrant.
            Their current order represents vector-search relevance.
        top_n: Maximum number of passages to return.  Keeping this small
            limits noise and leaves useful room in the answer LLM's context.

    Returns:
        Up to ``top_n`` document strings, sorted by semantic relevance.  FlashRank
        returns the highest-scoring passage first.

    The cross-encoder receives the actual query and passage together rather
    than comparing two embeddings that were created independently.  This
    makes the resulting relevance judgment more precise.  FlashRank is
    optimized to keep this extra accuracy practical on local CPU hardware.
    """
    # No model or request is needed when Qdrant returned no candidates.
    if not documents:
        return []

    start_time = time.time()
    logfire.info(f"📡 [Reranker] Sending {len(documents)} docs to FlashRank Cross-Encoder...")

    try:
        ranker = _get_ranker()
        
        # FlashRank needs an identifier and text for every candidate.  The
        # original list position is retained as an id even though scoring later
        # rearranges the passages by relevance.
        passages = [
            {"id": i, "text": doc}
            for i, doc in enumerate(documents)
        ]

        # The request keeps the user query paired with every candidate while the
        # cross-encoder calculates passage-specific relevance scores.
        request = RerankRequest(query=query, passages=passages)
        results = ranker.rerank(request)
        
        # FlashRank returns passages sorted by descending semantic score.
        # Only the strongest top_n passages continue to the responder stage.
        reranked_docs = []
        for res in results[:top_n]:
            reranked_docs.append(res['text'])

        duration = time.time() - start_time
        top_score = results[0]['score'] if results else 'N/A'
        logfire.info(f"✅ [Reranker] Done in {duration:.2f}s. Top semantic score: {top_score}")
        
        return reranked_docs

    except Exception as e:
        logfire.error(f"❌ [Reranker] Semantic Reranking Failed: {e}")
        # Preserve availability: vector-search order may be less precise, but
        # it is still useful and allows the workflow to produce an answer.
        return documents[:top_n]
