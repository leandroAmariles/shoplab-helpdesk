# Phase 0 Research: LAB-37 Query rewriting y multi-query

**Date**: 2026-12-02  
**Branch**: `feature/LAB-37-query-rewriting-multi-query`  
**Spec**: [spec.md](./spec.md)

## 1. Service Boundary: Where Query Rewriting & Multi-Query Live

- **Decision**: Implement query rewriting, multi-query expansion, and candidate fusion in **`shoplab-chat-service`**, keeping **`shoplab-retrieval-service`** unchanged as a stateless single-query hybrid/vector search engine.
- **Rationale**:
  - `shoplab-chat-service` already owns conversation memory (`ConversationMemoryPort`, `ConversationHistory`), small-talk bypass (`SmallTalkClassifier`), intent routing (`IntentClassifierPort`, `IntentFilterMapper`), the LLM gateway (`GatewayChatAdapter`), and the versioned prompt catalog (`PromptCatalogPort`).
  - `shoplab-retrieval-service` has no conversation state and no LLM dependency; keeping it stateless preserves clean service boundaries (ADR-0031, ADR-0035) and avoids adding LLM latency or circular dependencies to retrieval.
  - `shoplab-chat-service` calls `KnowledgeContextPort.retrieveContext(query, limit, filters, mode)` in parallel for each expanded query and fuses the returned `ContextFragment` lists in memory.
- **Alternatives Considered**:
  - Adding a batch/multi-query endpoint to `shoplab-retrieval-service`: rejected for v1 because `shoplab-chat-service` already orchestrates `KnowledgeContextPort` reactively and `maxQueries` is small (default 3–4), making parallel HTTP calls over WebClient simple and avoiding cross-repo OpenAPI contract churn (`shoplab-contracts`).

## 2. LLM Call Strategy: Single Structured Call vs. Sequential Calls

- **Decision**: Use a **single structured LLM call** via a new outbound port `QueryRewriterPort` when either `rewriteEnabled` or `multiQueryEnabled` is active (and applicable to the turn), returning a structured JSON payload `{ "standaloneQuery": "...", "variants": ["...", ...] }`.
- **Rationale**:
  - Combining history disambiguation and multi-query generation into one call cuts pre-retrieval LLM latency and token overhead in half compared to two sequential calls.
  - Independent flags (`rewriteEnabled`, `multiQueryEnabled`) still control behavior:
    - If there is no conversation history (`turns.isEmpty()`), history rewriting is skipped (FR-004); if `multiQueryEnabled` is false, no LLM call is made at all.
    - If `rewriteEnabled=true` and `multiQueryEnabled=false` (with history), the prompt requests only `standaloneQuery`.
    - If `rewriteEnabled=false` and `multiQueryEnabled=true` (or no history), the prompt generates variants from the original question without injecting history.
- **Alternatives Considered**:
  - Two separate LLM calls (rewrite first, then expand): rejected due to doubled TTFT (time-to-first-token) penalty before streaming begins.

## 3. Prompt Management (LAB-85)

- **Decision**: Register a new prompt in `PromptName` (`QUERY_REWRITE`) with a local default in `PromptDefaults` and optional Langfuse override via `PromptCatalogPort.current(PromptName.QUERY_REWRITE)`.
- **Rationale**:
  - Matches FR-007 and existing `PromptCatalogPort` design: `current(...)` reads from in-memory cache (zero network blocking on the hot path) and falls back to `PromptDefaults` if Langfuse is unavailable.
  - Enforces Spanish output, strict JSON format, topic-shift awareness (ignore stale turns when the user changes topic), and no extra commentary.

## 4. Multi-Query Execution, Deduplication & Fusion

- **Decision**: Execute up to `maxQueries` unique queries (always ensuring the base query—`standaloneQuery` if rewritten, otherwise `command.message()`—is included first) concurrently using Reactor `Flux.fromIterable(queries).flatMap(...)`, then fuse results using **Reciprocal Rank Fusion (RRF)** keyed by `(source, position)` before passing to `ContextSelector`.
- **Rationale**:
  - `ContextFragment` identity in `shoplab-chat-service` is uniquely determined by `(source, position)` (document filename + chunk index). Deduplicating by `(source, position)` guarantees unique fragments for `SourcesEvent` and `[n]` citations (FR-006, SC-003).
  - RRF (`score = sum(1 / (rrfK + rank))`, default `rrfK = 60`, matching `shoplab-retrieval-service`'s `ReciprocalRankFusion`) ranks fragments that appear across multiple query variants higher without requiring score normalization across different queries.
  - For `ContextSelector`, which filters by `similarityThreshold` and `maxContextCharacters`, each deduplicated fragment retains its highest individual `score` from the underlying retrieval hits while being ordered by its RRF fused rank.

## 5. Resilience, Fallbacks & Non-Blocking Guarantees

- **Decision**:
  - Wrap `QueryRewriterPort.rewrite(...)` with a configurable `timeout` (e.g., `2000ms` default) and `.onErrorResume(...)` that falls back to `FollowUpQuery.compose(...)` (the deterministic LAB-24 composer) and records `fallbackReason` in metrics and traces (FR-008).
  - Normalize and sanitize LLM output: strip markdown code fences/numbering, filter blanks, deduplicate case-insensitively, cap to `maxQueries`, and prepend base query if missing.
  - Partial retrieval failure in multi-query: each per-query `retrieveContext` call catches errors into a tagged result; if at least one query succeeds, the turn proceeds with the available candidates and logs a warning/metric; only if all queries fail does `KnowledgeRetrievalException` propagate.
  - Small talk (`smallTalk.handles(command.message())`) continues to return before history loading, intent routing, query rewriting, or retrieval (FR-009).
  - All operations remain purely reactive (Project Reactor), verified with BlockHound/StepVerifier (SC-005).

## 6. Evaluation Strategy: Before vs. After Recall@k (`shoplab-eval`)

- **Decision**: Extend **`shoplab-eval`** to support:
  1. Optional `history` (list of `{question, answer}` turns) on `GoldenCase` in `golden.jsonl` (or a dedicated conversational section/dataset alongside existing single-turn cases) so conversational follow-up cases are first-class citizens.
  2. A **before/after retrieval comparison** command/runner (`compare-rewrite` or `--compare-rewrite` mode in `retrieval_run.py` / `retrieval_report.py`) that evaluates:
     - **Before (baseline)**: raw question (or deterministic `FollowUpQuery` concatenation) against `shoplab-retrieval-service` `/api/v1/knowledge/search`.
     - **After (rewritten + multi-query)**: calling a lightweight non-streaming retrieval/rewrite preview or chat-service evaluation hook—or executing the same rewrite + multi-query + RRF pipeline via `shoplab-chat-service`—and measuring `recall@k`, `hit_rate@k`, and `MRR` on the exact same `expected_documents` and `ks`.
  3. Outputting a reproducible CSV + summary table showing `before`, `after`, and `delta` globally, by `category`, and segmented by `single_turn` vs. `conversational` (FR-011).
- **Rationale**:
  - `shoplab-eval` already computes `recall@k`, `hit_rate@k`, `MRR`, and segmented `ScopeSummary` reports (`retrieval_metrics.py`, `retrieval_report.py`). Reusing its metric engine guarantees apples-to-apples comparability with LAB-28 baselines.
  - To let `shoplab-eval` measure the exact production Java `QueryRewriter` + `QueryFusion` behavior without duplicating logic in Python, `shoplab-chat-service` can expose an internal/debug-guarded or eval-authenticated endpoint (or include `retrievedSources` / dry-run search plan) OR `shoplab-chat-service` `/api/v1/chat/stream` `sources` SSE event can be read when running against the live chat pipeline. Using a dedicated internal/admin dry-run endpoint `POST /api/v1/chat/retrieval-preview` (disabled or role-protected in prod, enabled in dev/eval) avoids full answer generation tokens during retrieval-only evaluation, making 50+ golden cases fast and deterministic.
