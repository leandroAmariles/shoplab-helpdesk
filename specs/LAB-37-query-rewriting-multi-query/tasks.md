# Tasks: LAB-37 Query rewriting y multi-query

**Input**: Design documents from `/specs/LAB-37-query-rewriting-multi-query/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/query-rewrite-port.md`, `quickstart.md`

**Tests**: Included per Constitution IV (Test-First with Coverage Gate >= 80%, BlockHound non-blocking verification, and `pytest` in `shoplab-eval`).

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each story can be implemented, tested, and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Paths are relative to each repository root (`shoplab-chat-service/`, `shoplab-eval/`, `shoplab-helpdesk/`)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Configuration properties and versioned prompt registration in `shoplab-chat-service`.

- [ ] T001 [P] Add `QueryRewriteProperties` (`shoplab.chat.query-rewrite`: `rewriteEnabled`, `multiQueryEnabled`, `maxQueries`, `historyTurns`, `timeout`, `rrfK`, `previewEnabled`) with validation in `shoplab-chat-service/src/main/java/com/shoplab/chat/config/QueryRewriteProperties.java`
- [ ] T002 [P] Register `QUERY_REWRITE` in `PromptName` enum and add default Spanish JSON prompt template in `shoplab-chat-service/src/main/java/com/shoplab/chat/domain/model/enums/PromptName.java` and `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/prompts/PromptDefaults.java`
- [ ] T003 [P] Add `shoplab.chat.query-rewrite` default properties in `shoplab-chat-service/src/main/resources/application.yml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Domain models, outbound port, and LLM gateway adapter required by all user stories.

**⚠️ CRITICAL**: Complete this phase before starting User Story phases.

- [ ] T004 [P] Create `QueryRewriteFallbackReason` enum (`TIMEOUT`, `MODEL_ERROR`, `INVALID_OUTPUT`) in `shoplab-chat-service/src/main/java/com/shoplab/chat/domain/model/enums/QueryRewriteFallbackReason.java`
- [ ] T005 [P] Create `QueryRewriteRequest`, `RewrittenQueryResult`, and `RewrittenQueryPlan` domain records in `shoplab-chat-service/src/main/java/com/shoplab/chat/domain/model/`
- [ ] T006 Create `QueryRewriterPort` interface returning `Mono<RewrittenQueryResult>` in `shoplab-chat-service/src/main/java/com/shoplab/chat/application/port/out/QueryRewriterPort.java`
- [ ] T007 Implement `GatewayQueryRewriterAdapter` (non-streaming `ChatClient` call using `PromptCatalogPort.current(PromptName.QUERY_REWRITE)` and strict JSON parsing) in `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/gateway/GatewayQueryRewriterAdapter.java` (depends on T002, T005, T006)
- [ ] T008 Add unit tests for `GatewayQueryRewriterAdapter` (valid JSON, markdown-fenced JSON, malformed JSON) in `shoplab-chat-service/src/test/java/com/shoplab/chat/infrastructure/out/gateway/GatewayQueryRewriterAdapterTest.java`

**Checkpoint**: Foundation ready — `US1`, `US2`, `US3`, and `US4` can now proceed.

---

## Phase 3: User Story 1 - Reescritura de la pregunta con el historial de la conversación (Priority: P1) 🎯 MVP

**Goal**: Disambiguate follow-up questions using recent conversation turns before retrieval while keeping `command.message()` intact for final answer generation and citations.

**Independent Test**: Multi-turn conversation where a follow-up with pronouns/ellipses retrieves the right topic chunks without altering the original user message sent to `ChatModelPort.streamAnswer(...)`.

### Tests for User Story 1

- [ ] T009 [P] [US1] Write unit tests for `QueryPreparationService` covering history rewriting, topic-shift preservation, empty-history skip (FR-004), and history window cap in `shoplab-chat-service/src/test/java/com/shoplab/chat/application/usecase/QueryPreparationServiceTest.java`
- [ ] T010 [P] [US1] Add `StreamChatUseCaseTest` scenarios verifying rewritten query is sent to `KnowledgeContextPort` while original `command.message()` is passed to `ChatModelPort.streamAnswer(...)` in `shoplab-chat-service/src/test/java/com/shoplab/chat/application/usecase/StreamChatUseCaseTest.java`

### Implementation for User Story 1

- [ ] T011 [US1] Implement `QueryPreparationService` (history windowing via `historyTurns`, skip LLM rewrite when history is empty, normalize `standaloneQuery`) in `shoplab-chat-service/src/main/java/com/shoplab/chat/application/usecase/QueryPreparationService.java` (depends on T001, T005, T006)
- [ ] T012 [US1] Integrate `QueryPreparationService` into `StreamChatUseCase.retrieveContext(...)` preserving `command.message()` for `answer(...)` and `SourcesEvent` citations `[n]` in `shoplab-chat-service/src/main/java/com/shoplab/chat/application/usecase/StreamChatUseCase.java` (depends on T011)

**Checkpoint**: US1 complete — follow-up questions are rewritten before retrieval and independently testable.

---

## Phase 4: User Story 2 - Expansión multi-query para ampliar la cobertura del retrieval (Priority: P1)

**Goal**: Expand the search query into up to `maxQueries` normalized variants, execute `KnowledgeContextPort.retrieveContext(...)` concurrently respecting active filters/mode, and fuse/deduplicate chunks by `(source, position)`.

**Independent Test**: Query using colloquial wording expands into multiple variants, executes parallel searches, deduplicates repeated chunks, and produces unique `[n]` citations.

### Tests for User Story 2

- [ ] T013 [P] [US2] Write unit tests for `QueryFusion` (RRF scoring, `(source, position)` deduplication, highest score retention, deterministic tie-breaking, limit truncation) in `shoplab-chat-service/src/test/java/com/shoplab/chat/domain/service/QueryFusionTest.java`
- [ ] T014 [P] [US2] Extend `QueryPreparationServiceTest` for multi-query variant normalization, duplicate/blank removal, base-query inclusion, `maxQueries` cap, and `multiQueryEnabled=false` in `shoplab-chat-service/src/test/java/com/shoplab/chat/application/usecase/QueryPreparationServiceTest.java`
- [ ] T015 [P] [US2] Extend `StreamChatUseCaseTest` for parallel multi-query `KnowledgeContextPort.retrieveContext(...)` calls with filters/mode and deduplicated `SourcesEvent` in `shoplab-chat-service/src/test/java/com/shoplab/chat/application/usecase/StreamChatUseCaseTest.java`

### Implementation for User Story 2

- [ ] T016 [P] [US2] Implement `QueryFusion` pure domain service (RRF with configurable `rrfK` and `(source, position)` deduplication) in `shoplab-chat-service/src/main/java/com/shoplab/chat/domain/service/QueryFusion.java`
- [ ] T017 [US2] Extend `QueryPreparationService` to normalize, deduplicate, and cap multi-query variants while guaranteeing `standaloneQuery` is first in `shoplab-chat-service/src/main/java/com/shoplab/chat/application/usecase/QueryPreparationService.java` (depends on T011)
- [ ] T018 [US2] Update `StreamChatUseCase` to execute `Flux.fromIterable(plan.queries()).flatMap(...)` against `KnowledgeContextPort.retrieveContext(...)` and fuse hits with `QueryFusion` before `ContextSelector` in `shoplab-chat-service/src/main/java/com/shoplab/chat/application/usecase/StreamChatUseCase.java` (depends on T016, T017)

**Checkpoint**: US2 complete — multi-query expansion and RRF deduplication work end-to-end.

---

## Phase 5: User Story 3 - Métrica de recall antes y después (Priority: P1)

**Goal**: Measure `recall@k`, `hit_rate@k`, `MRR`, and `delta` (before vs. after) across single-turn and conversational follow-up cases in `shoplab-eval`.

**Independent Test**: Run `retrieval-compare` against indexed KB / fake servers and verify CSV + summary output with `before`, `after`, and `delta` globally, by category, and by `single_turn` vs. `conversational`.

### Tests for User Story 3

- [ ] T019 [P] [US3] Write WebFlux controller tests for `RetrievalPreviewController` (enabled vs. disabled 404/403, history + multi-query RRF response) in `shoplab-chat-service/src/test/java/com/shoplab/chat/infrastructure/in/rest/RetrievalPreviewControllerTest.java`
- [ ] T020 [P] [US3] Write `pytest` tests for `GoldenCase` optional `history` parsing and `retrieval_compare` before/after delta calculation and CSV export in `shoplab-eval/tests/test_retrieval_compare.py` and `shoplab-eval/tests/test_conversation_cases.py`

### Implementation for User Story 3

- [ ] T021 [P] [US3] Create `RetrievalPreviewRequest` / `RetrievalPreviewResponse` DTOs and `RetrievalPreviewController` (`POST /api/v1/chat/retrieval-preview`, `@ConditionalOnProperty("shoplab.chat.query-rewrite.preview-enabled")`) in `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/in/rest/` (depends on T018)
- [ ] T022 [P] [US3] Extend `GoldenCase` in `shoplab-eval/src/shoplab_eval/golden.py` to support optional `history` turns and `is_conversational` flag
- [ ] T023 [P] [US3] Add conversational follow-up cases (pronouns, ellipses, topic shifts) to `shoplab-eval/golden.jsonl`
- [ ] T024 [US3] Add `preview_retrieval(...)` client method in `shoplab-eval/src/shoplab_eval/chat_client.py` and implement `retrieval_compare.py` + `retrieval-compare` CLI command in `shoplab-eval/src/shoplab_eval/__main__.py` (depends on T022)

**Checkpoint**: US3 complete — before/after `recall@k` evaluation is reproducible and automated.

---

## Phase 6: User Story 4 - Resiliencia ante fallos, configuración independiente y observabilidad (Priority: P2)

**Goal**: Ensure timeout/error fallback to `FollowUpQuery`, partial multi-query failure tolerance, small-talk bypass, and privacy-safe Micrometer/Langfuse observability.

**Independent Test**: Simulate LLM timeout/error and partial retrieval failure; verify chat completes with deterministic fallback, emits metrics/traces, and logs zero customer message text.

### Tests for User Story 4

- [ ] T025 [P] [US4] Add resilience tests to `QueryPreparationServiceTest` and `StreamChatUseCaseTest` for LLM timeout, model error, invalid output fallback to `FollowUpQuery.compose(...)`, partial retrieval failure, and small-talk bypass
- [ ] T026 [P] [US4] Add metric and trace assertions in `MicrometerChatMetricsTest` / `StreamChatUseCaseTest` verifying rewrite latency, fallback counts, query counts, and candidate counts before/after deduplication

### Implementation for User Story 4

- [ ] T027 [US4] Add reactive `timeout(properties.timeout())` and `.onErrorResume(...)` fallback to `FollowUpQuery.compose(...)` with `QueryRewriteFallbackReason` in `shoplab-chat-service/src/main/java/com/shoplab/chat/application/usecase/QueryPreparationService.java`
- [ ] T028 [US4] Handle partial retrieval failures in `StreamChatUseCase` (continue if >= 1 query succeeds; propagate `KnowledgeRetrievalException` only if all fail) in `shoplab-chat-service/src/main/java/com/shoplab/chat/application/usecase/StreamChatUseCase.java`
- [ ] T029 [P] [US4] Extend `ChatMetricsPort` / `MicrometerChatMetrics` and `TurnTrace` / `LangfuseChatTrace` with rewrite latency, outcome, fallback reason, query count, and pre/post-dedup candidate counts (without logging user text) in `shoplab-chat-service/src/main/java/com/shoplab/chat/`

**Checkpoint**: All 4 user stories complete and independently verified.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [ ] T030 [P] Generate `requests.http` for `POST /api/v1/chat/retrieval-preview` and `/api/v1/chat/stream` scenarios in `shoplab-helpdesk/specs/LAB-37-query-rewriting-multi-query/requests.http`
- [ ] T031 Run `mvn test checkstyle:check jacoco:report --no-transfer-progress` in `shoplab-chat-service/` and `uv run pytest` in `shoplab-eval/`
- [ ] T032 Execute `quickstart.md` before/after `recall@k` validation and record baseline vs. after results in `specs/LAB-37-query-rewriting-multi-query/`

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **US1 (Phase 3)** & **US2 (Phase 4)** → **US3 (Phase 5)** & **US4 (Phase 6)** → **Phase 7 (Polish)**.
- Tasks marked `[P]` within the same phase touch separate files and can run in parallel.
- `US1` and `US2` both depend on Phase 2; `QueryPreparationService` is built in `US1` (T011) and extended in `US2` (T017) and `US4` (T027).
- `US3` (`shoplab-eval` tasks T022–T024) can run in parallel with `US1`/`US2` Java implementation once `contracts/query-rewrite-port.md` is fixed.
