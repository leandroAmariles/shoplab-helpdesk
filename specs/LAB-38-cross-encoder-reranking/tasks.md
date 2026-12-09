# Tasks: LAB-38 Reranking con cross-encoder

**Input**: Design documents from `/specs/LAB-38-cross-encoder-reranking/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/rerank-api.md`, `quickstart.md`

**Tests**: Included per Constitution IV (Test-First with Coverage Gate >= 80%): `pytest` in `shoplab-rerank-service` and `shoplab-eval`, JUnit 5 / `StepVerifier` / BlockHound in `shoplab-chat-service`. The cross-encoder is a deterministic double in CI.

**Organization**: Grouped by user story (`US1`–`US4`) so each can be implemented, tested and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story label
- Paths are relative to each repository root. Worktrees for this story: `shoplab-*-LAB-38` next to `shoplab-helpdesk-LAB-38`; the new service lives in `shoplab-rerank-service` (local repository, not pushed until the owner confirms the GitHub repository exists).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: The new repository skeleton and the published contract.

- [X] T001 Create the local repository `shoplab-rerank-service` (git init, branch `feature/LAB-38-cross-encoder-reranking`) with `.gitignore`, `.gitattributes`, `.editorconfig`, `.dockerignore`, `.python-version` (3.12) copied and adapted from `shoplab-ml-service`
- [X] T002 [P] Create `shoplab-rerank-service/pyproject.toml` (project `rerank-service`, `requires-python = ">=3.12,<3.13"`; dependencies `fastapi>=0.115`, `uvicorn>=0.32`, `pydantic-settings>=2.6`, `prometheus-client>=0.21`, `transformers`, `torch` from the `pytorch-cpu` explicit `uv` index; dev group `pytest`, `pytest-cov`, `httpx`, `ruff`; `ruff` line length 121, rules E,F,I,B,UP; pytest `--cov=app --cov-fail-under=80`) and generate `uv.lock`
- [X] T003 [P] Create `shoplab-rerank-service/release-please-config.json`, `.release-please-manifest.json`, `CHANGELOG.md` stub and `.github/workflows/{ci.yml,pr-title.yml,release-please.yml}` adapted from `shoplab-ml-service` (image `ghcr.io/leandroamariles/rerank-service`, `publish-image: false`)
- [X] T004 [P] Add the contract `shoplab-contracts/openapi/rerank/v1/rerank-api.yaml` (`POST /rerank`, `GET /health/live`, `GET /health/ready`, `ErrorResponse` with codes `SLHD_RERANK_00001`..`00004`; request/response/limits exactly as in `contracts/rerank-api.md`) and list it in `shoplab-contracts/openapi/README.md`; run `scripts/check-openapi-compatibility.sh`
- [X] T005 [P] Add `shoplab-rerank-service` to `REPOS` in `shoplab-helpdesk/Makefile` and to the list in `shoplab-helpdesk/scripts/clone-all.ps1`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Cross-cutting pieces of the rerank service every story needs (config, errors, logging, metrics, limits).

**⚠️ CRITICAL**: Complete before the user-story phases.

- [X] T006 [P] Create `app/core/config.py` in `shoplab-rerank-service` with `Settings` (env prefix `RERANK_`, `env_ignore_empty`): `model_name` default `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, `model_revision` (pinned commit hash), `max_candidates` default 50 (`ge=1`), `max_text_length` default 8000 (`ge=1`), `max_query_length` default 2000 (`ge=1`), `max_body_bytes` default 1048576, `batch_size` default 16 (`ge=1`), `max_tokens` default 512 (`ge=8`, `le=512`), `torch_threads` default 0 (`ge=0`; 0 keeps the torch default); plus `get_settings()` with `lru_cache`
- [X] T007 [P] Create `app/domain/errors.py`: `ServiceError` base (code `SLHD_RERANK_00004`, 500) with `InvalidRequestError` (`SLHD_RERANK_00002`, 422), `PayloadTooLargeError` (`SLHD_RERANK_00001`, 413), `ModelUnavailableError` (`SLHD_RERANK_00003`, 503), `InternalError`, and `ERROR_CODES` in the order of the contract
- [X] T008 [P] Create `app/core/logging.py` (JSON logs with `requestId` and trace id, `accepted_request_id`, `trace_id_of`) and `app/core/limits.py` (`BodyLimitMiddleware`) adapted from `shoplab-ml-service`
- [X] T009 [P] Create `app/core/metrics.py` `Telemetry` (own `CollectorRegistry`): histogram `rerank_request_duration_seconds{outcome}`, histogram `rerank_batch_size` (buckets 1,2,5,10,20,30,50), counter `rerank_service_errors{code}`, gauge `rerank_model_info{model}`, `render()`; no label takes a caller-chosen value
- [X] T010 Create `app/domain/models.py` (`Candidate(id, text)`, `ScoredCandidate(id, score, rank)`, `RerankResult(model, results)`, `ModelState`, `UnavailableReason` = `LOADING`|`LOAD_FAILED`) and `app/application/ports.py` (`CrossEncoder` Protocol: `model_id: str`, `score(query: str, texts: Sequence[str]) -> list[float]`) (depends on T007)
- [X] T011 [P] Add `tests/test_config.py` (defaults, bounds, empty env value ignored, invalid `max_tokens` rejected) and `tests/conftest.py` with `FakeCrossEncoder` (deterministic: score = number of query words found in the text; records calls; can be told to fail or to return non-finite values)

**Checkpoint**: foundation ready — user stories can proceed.

---

## Phase 3: User Story 1 - Servicio de reranking (Priority: P1) 🎯 MVP

**Goal**: `POST /rerank` returns the candidates scored by a cross-encoder, in descending order, with `topN`, validation, stable ties, readiness and no customer text in logs.

**Independent Test**: start the service (double or real model), call `POST /rerank` with 2–20 candidates and check order, `topN`, validation errors, tie order, `503` before the model is ready, and that logs/metrics contain no text (`requests.http` cases US1).

### Tests for User Story 1

- [X] T012 [P] [US1] `tests/test_rerank_use_case.py`: orders by score descending, stable ties keep arrival order (FR-004), `top_n` smaller / equal / larger than the candidate count, `rank` starts at 1, a non-finite score from the encoder raises an internal error, the encoder gets texts in arrival order
- [X] T013 [P] [US1] `tests/test_api_rerank.py`: 200 with the contract shape and `model` = `<name>@<revision>`; 422 `SLHD_RERANK_00002` for empty `query`, whitespace/control-only `query`, empty `candidates`, more than `max_candidates`, duplicate ids, empty `text`, `topN` of 0 or negative, unknown fields, wrong types; the `detail` never quotes a value (FR-003); 413 `SLHD_RERANK_00001` for an oversized body; 503 `SLHD_RERANK_00003` with `Retry-After: 5` while the model is not ready; `X-Request-Id` echoed or generated
- [X] T014 [P] [US1] `tests/test_api_health.py`: `/health/live` always `UP`; `/health/ready` `503 {"status":"DOWN","reason":"LOADING"}` then `200` with `model`; `LOAD_FAILED` after a failed load
- [X] T015 [P] [US1] `tests/test_privacy.py`: a request with a marker text produces no log line, metric label or error `detail` containing the marker (FR-006), including the unexpected-error path
- [X] T016 [P] [US1] `tests/test_openapi_contract.py` and `app/openapi_export.py`: exported `openapi.json` equals the versioned one (regenerate with `uv run python -m app.openapi_export`), published routes are `/rerank`, `/health/live`, `/health/ready` and not `/metrics`, error answers use `ErrorResponse`, codes equal `ERROR_CODES`, limits (`minItems 1`, `maxItems 50`, `maxLength 8000`) are declared

### Implementation for User Story 1

- [X] T017 [US1] `app/application/rerank.py`: `RerankCandidates` use case (`__call__(query, candidates, top_n) -> RerankResult`): asks the encoder for the scores of all texts once, sorts with `sorted(..., key=lambda s: -s.score)` keeping arrival order on ties, applies `top_n`, assigns ranks, observes telemetry (batch size, duration, outcome), raises `ModelUnavailableError` when there is no model
- [X] T018 [US1] `app/application/model_state.py`: `ModelHolder` that loads the encoder in a daemon thread at start (`start()`), exposes `current()`, `state`, `reason`; load failure sets `LOAD_FAILED` and is logged by exception type only (no message)
- [X] T019 [US1] `app/infrastructure/transformers_encoder.py`: `TransformersCrossEncoder(model_name, revision, batch_size, max_tokens, torch_threads)` — `AutoTokenizer` / `AutoModelForSequenceClassification` loaded with `revision=` and `local_files_only` when `HF_HUB_OFFLINE=1`, `model.eval()`, `torch.inference_mode()`, tokenizes `(query, text)` pairs with `truncation="only_second"` and `max_length`, processes in batches of `batch_size`, returns the single logit per pair as `float`; `model_id` is `<name>@<revision>`; the only module that imports `torch`/`transformers`
- [X] T020 [P] [US1] `app/api/schemas.py`: `build_request_model(max_candidates, max_text_length, max_query_length)` with `extra="forbid"`, `query` and `text` not blank (strip control/whitespace like `_not_blank` in `shoplab-ml-service`), `id` 1–64 characters and unique, `topN` alias for `top_n` with `ge=1`; `RerankResponse` (`model`, `results[{id, score, rank}]`), `LiveResponse`, `ReadyResponse`, `ErrorResponse` with `code` enum from `ERROR_CODES`
- [X] T021 [P] [US1] `app/api/errors.py` and `app/api/middleware.py` adapted from `shoplab-ml-service` (`validation_detail` never quotes input, `Retry-After: 5` on 503, unexpected errors logged by type and frames only, `MEASURED_PATH = "/rerank"`)
- [X] T022 [US1] `app/api/routes.py` and `app/main.py` (`create_app(settings=None, encoder=None)`; lifespan starts/stops the `ModelHolder`; `POST /rerank` is a plain `def` so FastAPI runs it in its thread pool — torch releases the GIL — with a comment citing research R3; `GET /health/live`, `GET /health/ready`, `GET /metrics`); generate and commit `openapi.json` (depends on T017–T021)
- [X] T023 [US1] `Dockerfile` (python:3.12-slim pinned by digest, `uv sync --frozen --no-dev`, downloads the pinned model revision into the image at build time with `HF_HOME=/opt/hf`, runtime `HF_HUB_OFFLINE=1`, non-root user 10001, `--workers 1`, `EXPOSE 8000`) and a README (`README.md`: what it is, endpoints, variables, how to run and test)
- [X] T024 [P] [US1] `tests/test_real_model.py` (marked `real_model`, skipped unless `RERANK_REAL_MODEL=1`): with the pinned model, the answering passage ranks first for 3 Spanish questions over the knowledge-base wording, and 20 candidates are scored in one call; excluded from the default `pytest` run
- [X] T025 [P] [US1] `shoplab-helpdesk/infra/docker-compose.yml` service `rerank-service` (profile `rerank`, image `${RERANK_SERVICE_IMAGE:-shoplab-rerank-service:local}`, build context `${RERANK_SERVICE_CONTEXT:-../../shoplab-rerank-service}`, port `127.0.0.1:${RERANK_SERVICE_PORT:-8087}:8000`, healthcheck on `/health/live` with `start_period: 60s`), variables in `infra/.env.example`, target `rerank-service` and its help line in `shoplab-helpdesk/Makefile`

**Checkpoint**: the rerank service works alone (`make rerank-service`, `requests.http` US1).

---

## Phase 4: User Story 2 - El chat reordena 20 → 5 (Priority: P1)

**Goal**: with reranking enabled, the chat retrieves up to 20 candidates, thresholds them, reranks with the original question, keeps 5, and falls back to retrieval order on any failure; disabled = identical flow.

**Independent Test**: unit/integration tests with a stub `RerankerPort`: 20 candidates → 5 delivered in reranked order with `[1]..[5]` citations; fallback on timeout/error/invalid answer; disabled flow unchanged.

### Tests for User Story 2

- [X] T026 [P] [US2] `src/test/.../application/usecase/CandidateRerankerTest.java`: reorders and truncates to `finalTopK`; sends the original question and the candidates in input order; fewer candidates than `finalTopK` are all delivered; a single candidate skips no call; `TimeoutException` → `TIMEOUT`, `WebClientResponseException`/connection error → `UNAVAILABLE`, unknown / duplicate / missing index, empty list or non-finite score → `INVALID_RESPONSE`; every fallback returns the first `finalTopK` in input order; no retry (the port is called once); empty input never calls the port
- [X] T027 [P] [US2] `src/test/.../application/usecase/ContextSelectorTest.java` (extend): `qualify(RetrievedContext, threshold)` applies the threshold (and ignores it for a degraded hybrid context) without the character budget; `select` keeps its results
- [X] T028 [P] [US2] `src/test/.../application/usecase/StreamChatUseCaseTest.java` (extend): enabled → the retrieval limit is `candidatePoolSize` (also for multi-query fusion and for the relaxed search), the threshold is applied before the reranker, the reranker receives `command.message()` (not the rewritten query), at most `finalTopK` sources are emitted numbered from 1 in reranked order, the context budget still applies afterwards; disabled → same calls and limits as before (existing tests untouched); small talk never calls the reranker; reranker failure still answers with sources
- [X] T029 [P] [US2] `src/test/.../infrastructure/out/rerank/HttpRerankerClientTest.java`: against a local HTTP server: request body matches the contract (`query`, ids `"0".."n-1"`, `topN`), response mapped to `RerankedCandidate(index, score)`, 422/503/500 and malformed bodies become errors, a slow server is cut by the client timeout, the request carries `X-Request-Id`/`traceparent` from the Reactor context; also validates sample payloads against `openapi/rerank/v1/rerank-api.yaml` copied as a test resource
- [X] T030 [P] [US2] `src/test/.../config/RerankPropertiesTest.java`: defaults (`enabled=false`, 20, 5, 2s, `http://localhost:8087`); `finalTopK` > `candidatePoolSize`, `candidatePoolSize` > `RagProperties.MAX_TOP_K` (20), either < 1, and non-positive `timeout` fail with the property name in the message

### Implementation for User Story 2

- [X] T031 [P] [US2] `domain/model/RerankedCandidate.java` (`int index`, `double score`; rejects negative index and non-finite score), `domain/model/RerankOutcome.java`, `domain/model/enums/RerankFallbackReason.java` (`TIMEOUT`, `UNAVAILABLE`, `INVALID_RESPONSE`) under `shoplab-chat-service/src/main/java/com/shoplab/chat/`
- [X] T032 [P] [US2] `config/RerankProperties.java` (`shoplab.chat.rerank`: `enabled`=false, `candidatePoolSize`=20, `finalTopK`=5, `timeout`=2s, `baseUrl`=`http://localhost:8087`; invariant `1 <= finalTopK <= candidatePoolSize <= RagProperties.MAX_TOP_K`, `timeout > 0`) and its block in `src/main/resources/application.yml` with `SHOPLAB_CHAT_RERANK_*` variables
- [X] T033 [US2] `application/port/out/RerankerPort.java` (`Mono<List<RerankedCandidate>> rerank(String question, List<ContextFragment> candidates, int topN)`)
- [X] T034 [US2] `application/usecase/CandidateReranker.java`: policy of T026 — `Mono<RerankOutcome> rerank(String question, List<ContextFragment> candidates)` with `.timeout(properties.timeout())`, response validation, fallback by `RerankFallbackReason`, measures elapsed time; logs only counts and the reason (no text); calls `ChatMetricsPort.recordRerank` (T052) (depends on T031–T033)
- [X] T035 [US2] `application/usecase/ContextSelector.java`: extract `qualify(RetrievedContext, double threshold)` returning the fragments that pass the threshold (degraded hybrid ignores it, as `select` does today) and make `select` call it, so the existing behavior is unchanged
- [X] T036 [US2] `infrastructure/out/rerank/HttpRerankerClient.java` + `config/RerankClientConfig.java`: `WebClient` bean with `baseUrl`, response timeout slightly above `timeout`, propagating request id and `traceparent` like `RetrievalClientConfig`; maps to/from private records matching the contract; any error becomes the original exception (classification belongs to `CandidateReranker`); never logs bodies
- [X] T037 [US2] `application/usecase/StreamChatUseCase.java`: add `retrievalLimit()` (`rerank.enabled ? candidatePoolSize : topK`) used by `found(...)` and by the fusion in `searchQueries`; thread the original question into `search`, `searchQueries` and `relax`; after retrieval apply `contextSelector.qualify`, then `candidateReranker.rerank` when enabled, then `contextSelector.select(reranked, 0, maxContextCharacters)` — when disabled call exactly the previous `select`; keep `candidatesFound` as the number retrieved; wire the constructor (nullable `CandidateReranker` like `queryPreparation` so existing tests and wiring keep working) (depends on T034, T035)
- [X] T038 [US2] BlockHound check in the existing reactive tests setup: add a test that runs the enabled flow with a delayed `RerankerPort` stub on a Reactor scheduler and asserts no blocking call is detected (`StreamChatUseCaseReactiveTest` or the class that already hosts BlockHound)

**Checkpoint**: chat enabled + `rerank-service` up gives 5 reranked sources; reranker down gives 5 retrieval-order sources.

---

## Phase 5: User Story 3 - Impacto medido en latencia y métricas (Priority: P1)

**Goal**: one command compares retrieval top-5 vs rerank 20 → 5 over the golden dataset, reporting `recall@k`, `hit_rate@k`, `MRR` with deltas, gained/lost cases and p50/p95 latency of each stage.

**Independent Test**: `rerank-compare` with a fake preview client yields deterministic CSVs and summary; with the real stack it produces the evidence for `validation.md`.

### Tests for User Story 3

- [X] T039 [P] [US3] `shoplab-chat-service/src/test/.../infrastructure/in/rest/RetrievalPreviewControllerTest.java` (extend): `rerank=true` retrieves `candidatePoolSize`, returns the `limit` best in reranked order with `reranked`, `rerankMillis`, `candidates`; reranker failure → `reranked=false`, original order truncated to `limit`, `rerankFallbackReason` set; `rerank` absent → response identical to LAB-37 plus `reranked=false`; independent of `rerank.enabled`
- [X] T040 [P] [US3] `shoplab-eval/tests/test_rerank_compare.py`: with a fake `PreviewClient` — metrics before/after/delta global, by category and by segment; a case that moves from miss to hit is `gained`, hit to miss `lost`, else `same`; cases with no expected documents are excluded and counted; latency rows (p50, p95, max) computed from recorded timings with an injected clock; a response with `reranked=false` in "after" raises `MeasurementError` naming the case id (FR-019); deterministic output on repeated runs (FR-017 / US3 scenario 6)
- [X] T041 [P] [US3] `shoplab-eval/tests/test_rerank_report.py`: the three CSVs have the documented headers and rows, numbers rounded to 4 decimals, latency in milliseconds with 1 decimal, console summary contains the global line for each `k`
- [X] T042 [P] [US3] `shoplab-eval/tests/test_rerank_cli.py`: `rerank-compare` parses `--chat-url`, `--ks`, `--limit`, `--search-mode`, `--out`, `--golden`; exit code 2 with a clear message when the preview is unreachable or returns 404; exit code 0 and files written on success (preview client faked)

### Implementation for User Story 3

- [X] T043 [US3] `shoplab-chat-service`: extend `RetrievalPreviewRequest` (`Boolean rerank`) and `RetrievalPreviewResponse` (`reranked`, `rerankMillis`, `rerankFallbackReason`, `candidates`); in `RetrievalPreviewController` when `rerank=true` use `candidatePoolSize` as retrieval depth, apply `CandidateReranker` (final size = `limit`, default `finalTopK`), fuse as today for multi-query (depends on T034)
- [X] T044 [P] [US3] `shoplab-eval/src/shoplab_eval/retrieval_compare.py`: extend `RetrievalPreviewResult` with `reranked: bool = False`, `rerank_millis: float | None = None`, `rerank_fallback_reason: str | None = None`, `candidates: int = 0`; `HttpRetrievalPreviewClient.preview(..., rerank: bool | None = None)` sends `rerank` only when not `None` and parses the new fields (existing LAB-37 behavior and tests unchanged)
- [X] T045 [US3] `shoplab-eval/src/shoplab_eval/rerank_compare.py`: `compare_rerank(cases, preview_client, ks, limit, search_mode, clock)` returning `RerankComparisonReport` (entities of `data-model.md`), calling the preview once with `rerank=False` and once with `rerank=True` per measurable case, timing each call with `clock`, reusing `compute_case_metrics` and `distinct_documents`; raises `MeasurementError` if any "after" answer has `reranked=False`
- [X] T046 [US3] `shoplab-eval/src/shoplab_eval/rerank_report.py`: `write_rerank_report(report, out_dir)` (summary, cases and latency CSVs named `rerank-comparison-*.csv`, `rerank-comparison-cases-*.csv`, `rerank-latency-*.csv`) and `format_rerank_report(report)` (Spanish console summary like `format_comparison_report`)
- [X] T047 [US3] `shoplab-eval/src/shoplab_eval/__main__.py` and `constants.py`: subcommand `rerank-compare` (`--chat-url`, `--ks` default `1,3,5`, `--limit` default 5, `--search-mode` default `VECTOR`, `--out` default `results/`, `--golden`, `--timeout`), wired like `retrieval-compare`; document it in `shoplab-eval/README.md`

**Checkpoint**: the comparison runs end to end against the stack.

---

## Phase 6: User Story 4 - Degradación, configuración y observabilidad (Priority: P2)

**Goal**: metrics and traces for every rerank step without text, safe configuration, accurate published settings.

**Independent Test**: stub a failing/slow reranker and verify the turn still answers, the fallback metric/trace is recorded, no text in logs; invalid configuration prevents start; settings report the delivered fragment count.

### Tests for User Story 4

- [X] T048 [P] [US4] `src/test/.../infrastructure/out/metrics/MicrometerChatMetricsTest.java` (extend): `recordRerank` registers timer `shoplab.chat.rerank.duration{outcome}` (`ok`, `timeout`, `unavailable`, `invalid_response`) and distribution summaries `shoplab.chat.rerank.candidates` and `shoplab.chat.rerank.delivered`
- [X] T049 [P] [US4] `src/test/.../infrastructure/out/tracing/LangfuseChatTraceTest.java` (extend): `rerank(...)` adds a span with counts, outcome and duration and no question or fragment text
- [X] T050 [P] [US4] `src/test/.../application/usecase/CandidateRerankerTest.java` (extend) and a log-capture test: a failing reranker logs one WARN with the reason and counts, never the question or fragment text (FR-016); consecutive failures never retry (each turn calls the port once)
- [X] T051 [P] [US4] `src/test/.../infrastructure/in/api/AssistantSettingsApiAdapterTest.java` (extend): `topK` is `finalTopK` when reranking is enabled and `rag.topK` otherwise

### Implementation for User Story 4

- [X] T052 [US4] `ChatMetricsPort.recordRerank(Duration elapsed, RerankFallbackReason reason, int sent, int delivered)` (default no-op) and its implementation in `MicrometerChatMetrics`
- [X] T053 [US4] `TurnTrace.rerank(RerankOutcome outcome)` (default no-op, also in `NONE`) and its span in `LangfuseChatTrace`; call it from `StreamChatUseCase` next to `trace.retrieval(...)`
- [X] T054 [US4] `infrastructure/in/api/AssistantSettingsApiAdapter.java`: report `finalTopK` as `topK` when `RerankProperties.enabled()`, `rag.topK()` otherwise; update the Javadoc of `AssistantSettings.topK` ("fragments handed to the answer")

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T055 [P] `shoplab-helpdesk/docs/adr/0040-servicio-de-reranking-cross-encoder.md` (context, decision, alternatives from research R1–R3, consequences incl. cluster deployment pending) and its entry in `docs/adr/README.md`
- [X] T056 [P] `shoplab-helpdesk/.specify/memory/constitution.md` → 1.2.0 (add `shoplab-rerank-service` to Technology & Architecture Constraints; scope the "models only from the project's own registry" rule to `ml-service`); update `docs/mapa-servicios.md` (new section 3.3 ter and the retrieval "Previsto" line), `README.md` service table and `.github/dependabot.yml` if the other services are listed there
- [X] T057 [P] `shoplab-helpdesk/specs/LAB-38-cross-encoder-reranking/requests.http`: cases per requirement and scenario of the spec (US1: ordering, `topN`, boundaries 1 and 50 candidates and 51, tie order, validation errors, 503 before ready; US2/US3: chat `POST /api/chat` with reranking on, preview with `rerank=false/true`); "Not covered here" block for FR-016/FR-017 internals; variables `{{rerankUrl}}`, `{{chatUrl}}`
- [X] T058 Run every gate: `uv run ruff check . && uv run pytest` in `shoplab-rerank-service` and `shoplab-eval`; `./mvnw verify` (Checkstyle, PMD, JaCoCo ≥ 80) in `shoplab-chat-service`; `scripts/check-openapi-compatibility.sh` in `shoplab-contracts`; fix any finding _(verificado en el CI de los PR: oasdiff en contracts#32, ruff/pytest en rerank-service#1 y eval#14, 1200 pruebas en chat-service#27; ver `validation.md`)_
- [ ] T059 Build the image (`docker build`), run `make rerank-service`, run `tests/test_real_model.py` with `RERANK_REAL_MODEL=1`, and measure the latency of 20 candidates (p50/p95 over ≥ 50 calls) — record in `specs/LAB-38-cross-encoder-reranking/validation.md` _(parcial: imagen construida, `test_real_model` con `RERANK_REAL_MODEL=1` pasa (4) y latencia medida con 40 llamadas, p50 166 ms / p95 187 ms con textos sintéticos y 298/308 ms con fragmentos reales; no se ejecutó `make rerank-service`, el contenedor se levantó a mano)_
- [x] T060 With the local stack and a populated knowledge base, run `rerank-compare` (VECTOR and, if indexed, HYBRID) and record the metrics, gained/lost cases and latency in `validation.md`, with the decision about enabling by default (SC-001, SC-002); state plainly if the evidence does not support it or could not be run _(hecho el 2026-12-09 solo en modo `VECTOR`: 76 casos, `MRR` +0,044, `hit_rate@5` −0,013, +246 ms de p50; decisión: no activar por defecto; `HYBRID` no medido; ver `validation.md`)_
- [ ] T061 Walk `quickstart.md` end to end (chat enabled, reranker up, reranker stopped) and note the result and the remaining manual checks in `validation.md` _(parcial: pasos 1, 2 y 4 hechos; falta probar el paso 3 con el reranker detenido contra el chat real; ver `validation.md`)_

---

## Dependencies & Execution Order

- **Phase 1 → Phase 2 → stories**. US1 (rerank service) and US2 (chat) are independent after Phase 2 (the chat only needs the contract and a stub); US3 needs T034 (US2) for the preview; US4 needs T034/T037 and extends US2 files.
- Within a story: tests first (they fail), then implementation. T017–T019 before T022; T031–T033 before T034; T034, T035 before T037.
- Polish after all stories; T059–T061 need the image, the stack and the knowledge base.

### Parallel opportunities

- Phase 1: T002–T005 together. Phase 2: T006–T009, T011.
- US1 tests T012–T016 together; T020, T021 together; T024, T025 independent of the code.
- US2 tests T026–T030 together; T031, T032 together.
- US3 tests T039–T042 together; T044 independent of T043.
- The three repositories (rerank service, chat, eval) can be worked on in parallel once the contract (T004) exists.

## Implementation Strategy

- **MVP** = US1 + US2 (a reranker the chat can call, with fallback), still disabled by default.
- Then US3 (evidence) and US4 (observability); the decision to enable by default comes only from T060.
- Commits stay atomic per repository and per story, in the worktrees; nothing is pushed or opened as a PR without the owner's confirmation.
