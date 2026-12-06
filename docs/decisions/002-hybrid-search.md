# 002: Hybrid search with reranking for the knowledge base

| | |
| --- | --- |
| Status | Accepted |
| Owner | Ali Ajmal |
| Context | Scorers must cite cards for demand and competition. Our test queries mix product names ("self-hosted alternative to notion") with plain descriptions of a problem ("students struggle to plan exam revision"). |
| Options | (1) dense vectors only; (2) BM25 keyword search only; (3) both, fused with reciprocal rank fusion, then a cross-encoder reranker. |
| Decision | Hybrid with reranking (M6 `POST /search`). |
| Why | Dense vectors match descriptions of a problem and BM25 matches product names, so each covers the other's misses. The four-mode comparison on the real knowledge base (`eval/retrieval/compare_modes.py`, 22 queries) was not run: the queries' relevant card ids are not labelled yet. The CI gate keeps recall@5 at or above 0.759 and MRR at or above 0.783 on the fixture cards. |
| Cost | Two indexes (Qdrant and BM25 in memory) and a reranker model in the kb pod (about 1 GiB more memory); query time was not measured against keyword only. |
| AI use | Drafted by AI (Claude); numbers measured and filled in by us. |
