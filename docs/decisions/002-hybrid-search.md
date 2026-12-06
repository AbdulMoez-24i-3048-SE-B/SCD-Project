# 002: Hybrid search with reranking for the knowledge base

| | |
| --- | --- |
| Status | Accepted |
| Owner | Ali Ajmal |
| Context | Scorers must cite cards for demand and competition. Our test queries mix product names ("self-hosted alternative to notion") with plain descriptions of a problem ("students struggle to plan exam revision"). |
| Options | (1) dense vectors only; (2) BM25 keyword search only; (3) both, fused with reciprocal rank fusion, then a cross-encoder reranker. |
| Decision | Hybrid with reranking (M6 `POST /search`). |
| Why | Dense vectors match descriptions of a problem and BM25 matches product names, so each covers the other's misses. On 20 labelled real-KB queries (`eval/retrieval/compare_modes.py`), recall@5 / MRR: dense 0.346 / 0.615, keyword 0.528 / 0.743, hybrid 0.545 / 0.762, hybrid + rerank 0.585 / 0.808. The CI gate keeps recall@5 at or above 0.759 and MRR at or above 0.783 on the fixture cards. |
| Cost | Two indexes (Qdrant and BM25 in memory) and a reranker model in the kb pod (about 1 GiB more memory); about 694 ms per query with reranking against 8 ms for keyword only and 39 ms for hybrid. |
| AI use | Drafted by AI (Claude); numbers measured and filled in by us. |
