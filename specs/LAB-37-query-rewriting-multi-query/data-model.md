# Phase 1 Data Model: LAB-37 Query rewriting y multi-query

**Date**: 2026-12-02  
**Branch**: `feature/LAB-37-query-rewriting-multi-query`

## 1. Configuration Model (`shoplab-chat-service`)

### `QueryRewriteProperties` (`@ConfigurationProperties("shoplab.chat.query-rewrite")`)
| Field | Type | Default | Constraints / Purpose |
|---|---|---|---|
| `rewriteEnabled` | `boolean` | `true` | Enables/disables history-aware query rewriting independently (FR-001). |
| `multiQueryEnabled` | `boolean` | `true` | Enables/disables multi-query variant expansion independently (FR-001). |
| `maxQueries` | `int` | `3` | Maximum total queries executed per turn (1..5), including the base query. |
| `historyTurns` | `int` | `4` | Max recent `ConversationTurn` pairs included in the rewrite prompt window. |
| `timeout` | `Duration` | `PT2S` | Max wait for the LLM rewrite/expansion call before deterministic fallback. |
| `rrfK` | `int` | `60` | Smoothing constant `k` for Reciprocal Rank Fusion across query results (> 0). |

## 2. Domain Models (`shoplab-chat-service`)

### `QueryRewriteRequest` (Domain Record)
Input passed to `QueryRewriterPort`:
- `message`: `String` (non-blank customer message, preserved untouched for final answer)
- `recentTurns`: `List<ConversationTurn>` (oldest-first window, capped to `historyTurns`)
- `rewriteWithHistory`: `boolean` (`true` only when `rewriteEnabled && !recentTurns.isEmpty()`)
- `expandMultiQuery`: `boolean` (`true` when `multiQueryEnabled`)
- `maxVariants`: `int` (max variants requested from the model)

### `RewrittenQueryPlan` (Domain Record)
Output of the query preparation step (`QueryPreparationService`):
- `originalMessage`: `String`
- `standaloneQuery`: `String` (disambiguated query, or `originalMessage` when no history/rewrite)
- `queries`: `List<String>` (ordered, normalized, deduplicated list of 1..`maxQueries` queries to execute; `standaloneQuery` is always element 0)
- `rewritten`: `boolean` (whether LLM rewriting modified the query)
- `multiQueryUsed`: `boolean` (whether > 1 query is in `queries`)
- `fallbackReason`: `Optional<QueryRewriteFallbackReason>` (`TIMEOUT`, `MODEL_ERROR`, `INVALID_OUTPUT`, or empty)

### `QueryRewriteFallbackReason` (Domain Enum)
- `TIMEOUT`
- `MODEL_ERROR`
- `INVALID_OUTPUT`

### `FragmentKey` & `QueryFusion` (Domain Value Object / Pure Service)
- `FragmentKey(String source, int position)`: canonical identity of a `ContextFragment` for deduplication across multi-query results.
- Fusion rule:
  - For each query `q_i` (`i = 0..M-1`) returning ordered `List<ContextFragment>`:
    - Rank `r` starts at `1` per query list.
    - `rrfScore(fragment) = sum(1.0 / (rrfK + r))` over all queries that returned `FragmentKey`.
    - Retained `ContextFragment` keeps the highest individual `score` seen across queries so `ContextSelector.similarityThreshold` remains calibrated.
  - Sorted descending by `rrfScore`, tie-broken by best rank, then `source`, then `position`.
  - Truncated to `topK` (or `ContextSelector` limit) before final context assembly.

## 3. Evaluation Models (`shoplab-eval`)

### `GoldenCase` Extension
- Existing fields: `id`, `question`, `category`, `expected_documents`, `is_conversation`, etc.
- New optional field: `history: tuple[ConversationTurnInput, ...]` where each `ConversationTurnInput` has `question: str` and `answer: str`.
- `is_conversational`: derived boolean (`len(history) > 0`), used to segment reports into `single_turn` vs. `conversational`.

### `BeforeAfterComparisonRow` & `BeforeAfterComparisonReport`
- `scope`: `"global"`, `"segment:single_turn"`, `"segment:conversational"`, or `"category:<name>"`
- `k`: `int`
- `metric`: `"recall"` | `"hit_rate"` | `"mrr"`
- `before`: `float` (baseline)
- `after`: `float` (with query rewriting + multi-query)
- `delta`: `float` (`after - before`)
- `case_count`: `int`
