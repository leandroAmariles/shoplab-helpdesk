# Implementation Plan: LAB-37 Query rewriting y multi-query

**Branch**: `feature/LAB-37-query-rewriting-multi-query` | **Date**: 2026-12-02 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-37-query-rewriting-multi-query/spec.md`

## Summary

Implement history-aware query rewriting and multi-query expansion in `shoplab-chat-service` before invoking `KnowledgeContextPort`, preserving the customer's original message for final answer generation and citations. When both features are enabled, a single structured LLM call (via a new `QueryRewriterPort` backed by the LiteLLM gateway and a versioned `PromptName.QUERY_REWRITE` prompt) produces a disambiguated standalone query and up to `maxQueries` variants; results from parallel `KnowledgeContextPort.retrieveContext(...)` calls are fused with Reciprocal Rank Fusion (RRF) and deduplicated by `(source, position)`. Timeouts or model errors fall back automatically to `FollowUpQuery.compose(...)`. In `shoplab-eval`, extend `GoldenCase` with optional conversation `history` and add a `before` vs. `after` comparison runner (`recall@k`, `hit_rate@k`, `MRR`, and `delta` globally, by category, and by `single_turn` vs. `conversational`).

## Technical Context

**Language/Version**: Java 21 (`shoplab-chat-service`), Python 3.12+ (`shoplab-eval`)  
**Primary Dependencies**: Spring Boot 4.x / WebFlux / Spring AI 2.0, Micrometer, Langfuse (`shoplab-chat-service`); `httpx` / `pytest` / `uv` (`shoplab-eval`)  
**Storage**: PostgreSQL 16 + pgvector (via `shoplab-retrieval-service`, unchanged); conversation memory in `shoplab-chat-service` (`JdbcConversationMemoryAdapter`)  
**Testing**: JUnit 5, Mockito, Reactor `StepVerifier`, `WebTestClient`, BlockHound (`shoplab-chat-service`); `pytest` with fake gateway/retrieval fixtures (`shoplab-eval`)  
**Target Platform**: Linux containers (Docker Compose locally, Kubernetes/EKS in dev/prod)  
**Project Type**: Multi-repo distributed services (`shoplab-chat-service` + `shoplab-eval` + `shoplab-helpdesk` docs/specs)  
**Performance Goals**: Pre-retrieval rewrite/expansion bounded by `shoplab.chat.query-rewrite.timeout` (default `2s`), parallel multi-query retrieval via reactive `Flux`, zero blocking on Netty event loop  
**Constraints**: Zero `.block()` in reactive pipelines; no customer message text or PII in application logs; ≥ 80% JaCoCo line coverage and zero Checkstyle/PMD violations in `shoplab-chat-service`  
**Scale/Scope**: Up to `maxQueries` (default 3, max 5) retrieval calls per grounded turn; `smallTalk` turns bypass rewriting and retrieval completely

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Modular Monolith First, Extract Later**: N/A — per Constitution v1.0.3 (LAB-130), the monolith was retired into `shoplab-chat-service`, `shoplab-retrieval-service`, and `shoplab-eval-service`. Changes respect existing service boundaries (`shoplab-chat-service` owns conversation & LLM orchestration; `shoplab-retrieval-service` remains stateless). **PASS**
- **II. Hexagonal Architecture and Domain Purity**: New `QueryRewriterPort` is an outbound port in `application/port/out/`; `QueryPreparationService` and `QueryFusion` live in `application/usecase/` and `domain/service/` with zero Spring/WebClient coupling; `GatewayQueryRewriterAdapter` sits in `infrastructure/out/gateway/`. **PASS**
- **III. English Identifiers, Typed Errors**: All new Java/Python classes, methods, fields, and properties use English identifiers; any unrecoverable errors use existing typed exceptions and `GlobalExceptionHandler`, while rewrite failures degrade gracefully via fallback. **PASS**
- **IV. Test-First with Coverage Gate (NON-NEGOTIABLE)**: Unit tests (`QueryPreparationServiceTest`, `QueryFusionTest`, `StreamChatUseCaseTest`), adapter tests (`GatewayQueryRewriterAdapterTest`), controller tests (`RetrievalPreviewControllerTest`), and `shoplab-eval` `pytest` suites will be written alongside implementation, targeting ≥ 80% line coverage and deterministic LLM stubs. **PASS**
- **V. Evaluation-Driven RAG**: US3 + `shoplab-eval` before/after comparison measures `recall@k`, `hit_rate@k`, and `MRR` on single-turn and conversational golden cases before acceptance. **PASS**
- **VI. Observability and Safe AI Handling**: `MicrometerChatMetrics` records rewrite latency, outcomes, fallbacks, and candidate counts before/after deduplication; `LangfuseChatTrace` records rewrite span; logs emit only lengths/counts/codes, never customer message text. **PASS**
- **VII. Simplicity and Documented Decisions**: Single structured LLM call when both flags are enabled; reuses `FollowUpQuery` as deterministic fallback and `KnowledgeContextPort` without modifying `shoplab-retrieval-service` or `shoplab-contracts`. **PASS**

*Post-Design Re-check*: Phase 1 artifacts (`data-model.md`, `contracts/query-rewrite-port.md`, `quickstart.md`) introduce no new external infrastructure, no blocking calls, and no cross-service schema coupling. **PASS**

## Project Structure

### Documentation (this feature)

```text
specs/LAB-37-query-rewriting-multi-query/
├── spec.md                              # Feature specification
├── plan.md                              # This file
├── research.md                          # Phase 0 architectural decisions
├── data-model.md                        # Phase 1 domain & config models
├── quickstart.md                        # Phase 1 local verification guide
├── contracts/
│   └── query-rewrite-port.md            # Outbound port, prompt, preview & eval CSV contracts
└── tasks.md                             # Phase 2 output (/speckit-tasks)
```

### Source Code (across affected repositories)

```text
shoplab-chat-service/
├── src/main/java/com/shoplab/chat/
│   ├── application/
│   │   ├── port/out/
│   │   │   ├── QueryRewriterPort.java                   # Outbound port for LLM rewrite/expansion
│   │   │   └── ChatMetricsPort.java                     # Extended with rewrite/multi-query metrics
│   │   └── usecase/
│   │       ├── QueryPreparationService.java             # Orchestrates rewrite, normalization & fallback
│   │       ├── StreamChatUseCase.java                   # Integrates QueryPreparationService + QueryFusion
│   │       └── FollowUpQuery.java                       # Reused as deterministic fallback
│   ├── domain/
│   │   ├── model/
│   │   │   ├── QueryRewriteRequest.java
│   │   │   ├── RewrittenQueryResult.java
│   │   │   ├── RewrittenQueryPlan.java
│   │   │   └── enums/
│   │   │       ├── QueryRewriteFallbackReason.java
│   │   │       └── PromptName.java                      # Add QUERY_REWRITE
│   │   └── service/
│   │       └── QueryFusion.java                         # RRF fusion + (source, position) deduplication
│   ├── config/
│   │   └── QueryRewriteProperties.java                  # shoplab.chat.query-rewrite.*
│   └── infrastructure/
│       ├── in/rest/
│       │   ├── RetrievalPreviewController.java          # Internal/eval preview endpoint (gated by config)
│       │   └── dto/RetrievalPreviewRequest.java, RetrievalPreviewResponse.java
│       └── out/
│           ├── gateway/GatewayQueryRewriterAdapter.java # Non-streaming ChatClient structured call
│           ├── metrics/MicrometerChatMetrics.java
│           └── prompts/PromptDefaults.java              # Default Spanish JSON prompt
└── src/test/java/com/shoplab/chat/...                   # Unit, WebFlux, adapter & BlockHound tests

shoplab-eval/
├── golden.jsonl                                         # Extended with conversational follow-up cases
├── src/shoplab_eval/
│   ├── golden.py                                        # Optional history turns on GoldenCase
│   ├── chat_client.py                                   # Retrieval-preview client helper
│   ├── retrieval_compare.py                             # Before/after comparison runner & delta report
│   └── __main__.py                                      # CLI subcommand `retrieval-compare`
└── tests/
    ├── test_retrieval_compare.py
    └── test_conversation_cases.py
```

**Structure Decision**: Implement all runtime query rewriting, multi-query orchestration, and RRF fusion in `shoplab-chat-service` (where conversation memory, prompt catalog, and LLM gateway already live) and all before/after `recall@k` comparison tooling in `shoplab-eval`, leaving `shoplab-retrieval-service` untouched.

## Complexity Tracking

No Constitution Check violations. No complexity exceptions required.
