# AI-usage log

Required by the Description (sections 1.3 and 6) and Guide section 11.2. One row per piece of work. "What you changed" and "Why" are filled in by the member who reviewed and pushed the code.

| Date | Tool | What we asked for | What we changed | Why | Member |
| --- | --- | --- | --- | --- | --- |
| 2026-12-02 | Claude (claude.ai) | Implementation plan with owners and three checks per requirement | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | Shared Pydantic schemas (`libs/schemas`) from Guide section 2 | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | M11 verdict engine and unit tests for every gate, threshold edge, sensitivity check, what-if and the worked example | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | M2 profile/session/cache service (routes, services, repositories), Alembic migration, Redis cache keys | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | M1 API gateway: JWT login, rate limits, input validation, public endpoints, /metrics | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | M5 tool layer: allow-list, robots.txt, rate limits, cache, back-off, sanitiser, page budget | | | Ali Ajmal |
| 2026-12-02 | Claude (claude.ai) | M4 scouts for Hacker News, GitHub and Reddit through M5; CronJob entry point; on-demand endpoint | | | Ali Ajmal |
| 2026-12-02 | Claude (claude.ai) | M6 knowledge base (hybrid search, reranking, filters, evidence ids, freshness/coverage) and M6i ingestion (dedupe, chunk, embed, index, snapshot) | | | Ali Ajmal |
| 2026-12-02 | Claude (claude.ai) | Dockerfiles, docker-compose.yml, .env.example | | | Ali Ajmal |
| 2026-12-02 | Claude (claude.ai) | Shared model client (hosted via M5, local llama.cpp, recorded responses), prompt/rubric registry, scorer prompt builder, cache keys | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | M3 orchestrator: Validate and Discover state machines, budgets, approvals, questions, step memo, SSE, challenge, what-if, replay command | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | M12 critic: claim check, input rail, evidence guard, approval rule | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | M13 AgentOps: trace store, recorded calls, verdict log, metrics, dashboard page, registry endpoint | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | React UI (login, profile, discover, validate, verdict card, challenge, what-if, history, compare) and component tests | | | Abdul Moez |
| 2026-12-02 | Claude (claude.ai) | Six rubric files with anchors and one example per level | | | Ali Ajmal |
| 2026-12-02 | Claude (claude.ai) | M5 POST /llm proxy for the hosted model | | | Ali Ajmal |
| 2026-12-02 | Claude (claude.ai) | M7 niche analyst, M8 idea generator agents, M9 four scorers with computed features | | | Ali Ajmal |
| 2026-12-02 | Claude (claude.ai) | M10 scoring API with validation, retry and fallback; M10t dataset builder, review tool, split/export, Colab notebook, comparison script | | | Ali Ajmal |
| 2026-12-02 | Claude (claude.ai) | Retrieval evaluation set (27 fixture queries, 22 real-KB queries), CI quality gate, Dockerfiles for Drop 2 services, compose update | | | Ali Ajmal |
| 2026-12-03 | Claude (claude.ai) | Check script for migrations, account/profile through the gateway and the verdict cache key | | | Abdul Moez |
| 2026-12-03 | Claude (claude.ai) | Check script for scouts and ingestion (1,500+ cards, 3+ sources, no duplicates on re-run, snapshot) | | | Ali Ajmal |
| 2026-12-04 | Claude (claude.ai) | Fixes for SonarCloud findings: sanitiser escaping, hash-locked Docker installs, LF shell scripts, rubric version guard | | | Abdul Moez |
| 2026-12-05 | Claude (claude.ai) | GitHub Actions pull request checks; base image update after the image scan found CRITICAL CVEs | | | Abdul Moez |
| 2026-12-05 | Claude (claude.ai) | Labelled tuning set (50 ideas), evaluation harness, verdict tuning script, drift report and dashboard section | | | Abdul Moez |
| 2026-12-05 | Claude (claude.ai) | Kubernetes manifests, NetworkPolicy and test script, Jenkinsfile and Jenkins image, deploy/push/smoke/eval scripts, README | | | Ali Ajmal |
| 2026-12-05 | Claude (claude.ai) | Decision records 001-004 (drafts; numbers filled in by us) and retrieval mode comparison script | | | Both |
| 2026-12-05 | Claude (claude.ai) | Report draft (structure and text; results filled in from our runs) | | | Both |
| 2026-12-06 | Claude (claude.ai) | UI restyle: navy and amber dark theme with a light-mode toggle, sidebar navigation, score track and bars on the verdict card, empty and loading states, bundled Inter font | | | Abdul Moez |
