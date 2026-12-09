# Tasks: LAB-121 Enrutado del chat con el clasificador de intención

**Input**: Design documents from `/specs/LAB-121-intent-classifier-routing/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/ml-service-client.md`, `contracts/preview-and-compare.md`, `contracts/configuration-observability.md`, `quickstart.md`

**Tests**: Included per Constitution IV (Test-First with Coverage Gate >= 80%) and FR-023: JUnit 5 / Mockito / `StepVerifier` / WireMock / BlockHound in `shoplab-chat-service`; `pytest` with a fake preview client in `shoplab-eval`. `ml-service` and the LLM are doubles in CI.

**Organization**: Grouped by user story (`US1`–`US6`) so each can be implemented, tested and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story label
- Paths are relative to each repository root and always start with the repository name. Java package root: `src/main/java/com/shoplab/chat` (written `…/chat`) and `src/test/java/com/shoplab/chat` (written `…/chat` under `src/test`). Worktrees for this story: `shoplab-chat-service-LAB-121` and `shoplab-eval-LAB-121` next to `shoplab-helpdesk`; nothing is pushed and no PR is opened without the owner's confirmation. Identifiers are in English, line length 121, braces on every block.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Branches and the facts the design still has to confirm.

- [X] T001 Create the worktrees and branches `feature/LAB-121-intent-classifier-routing` from `origin/main` in `shoplab-chat-service` (`../shoplab-chat-service-LAB-121`) and `shoplab-eval` (`../shoplab-eval-LAB-121`); `shoplab-helpdesk` already is on it
- [X] T002 Close risk R6 of `research.md`: check whether the `shoplab-contracts` version pinned in `shoplab-chat-service/pom.xml` (`shoplab-contracts.version`) ships `openapi/ml/v1/ml-api.yaml` as a classpath resource (list the jar). If it does, the contract test reads it; if not, add the pinned copy `shoplab-chat-service/src/test/resources/contracts/ml/ml-api.yaml` with a header comment naming the contracts version, and write the finding in `research.md` R6
- [X] T003 [P] Record the green baseline: `./mvnw verify` in `shoplab-chat-service-LAB-121` (note test count and JaCoCo %) and `uv run ruff check . && uv run pytest` in `shoplab-eval-LAB-121`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Domain types, configuration, shared extractor and validator that every story needs. The rules classifier must behave byte for byte as before.

**⚠️ CRITICAL**: Complete before the user-story phases.

- [X] T004 [P] Create `…/chat/domain/model/enums/ModelIntentClass.java` in `shoplab-chat-service`: `POLITICA("politica")`, `PRODUCTO("producto")`, `PEDIDO("pedido")`, `ESCALADO("escalado")`, `CHARLA("charla")` with `Optional<ModelIntentClass> fromExternalValue(String)` (exact lowercase match, empty for anything else) and `Optional<QueryIntent> toQueryIntent()` (empty for `ESCALADO` and `CHARLA`); test in `src/test/…/domain/model/enums/ModelIntentClassTests.java`
- [X] T005 [P] Create `…/chat/domain/model/enums/ClassifierProvider.java`: `RULES`, `MODEL`, `fromProperty(String)` case-insensitive that throws `IllegalArgumentException("shoplab.chat.intent-routing.classifier must be 'rules' or 'model'")` otherwise; test `ClassifierProviderTests`
- [X] T006 [P] Add `UNMAPPED_CLASS` (`tagValue()` = `unmapped_class`) to `…/chat/domain/model/enums/IntentFallbackReason.java` and the constants `ML_SERVICE_CLASSIFIER_ID = "ml-service"` and `LLM_CLASSIFIER_ID = "llm-v1"` to `…/chat/domain/model/constants/IntentRoutingConstants.java`; extend the existing enum test
- [X] T007 [P] Extend `…/chat/domain/model/IntentClassification.java` with the nullable `modelVersion` (String), `predictedClass` (`ModelIntentClass`), `previousIntent` (`QueryIntent`) and `usage` (`TokenUsage`), keeping the 5-argument constructor (new fields `null`) and `isFallback()` unchanged; extend `…/chat/domain/model/IntentClassificationRequest.java` with the optional `previousQuestion` (String) keeping the 3-argument constructor (`previousQuestion = null`); test `IntentClassificationTests` for both compatibility constructors
- [X] T008 Extend `…/chat/config/IntentRoutingProperties.java` with `classifier` (`ClassifierProvider`, default `RULES`), `modelBaseUrl` (String), `modelConfidenceThreshold` (Double, nullable, "`[0, 1]`"), `llmModel` (String, default `chat`, "not blank"); keep the 9-argument constructor delegating to the canonical one (annotate the canonical with `@ConstructorBinding`); add `effectiveConfidenceThreshold()` (`modelConfidenceThreshold` when `classifier == MODEL` and it is not null, else `confidenceThreshold`); validate in the compact constructor with messages that name the property: `model-confidence-threshold` outside `[0, 1]`, `classifier=model` with a blank or non-absolute `model-base-url`; add to `src/main/resources/application.yml` under `shoplab.chat.intent-routing`: `classifier: ${SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER:rules}`, `model-base-url: ${SHOPLAB_CHAT_INTENT_ROUTING_MODEL_BASE_URL:http://localhost:8086}`, `model-confidence-threshold: ${SHOPLAB_CHAT_INTENT_ROUTING_MODEL_CONFIDENCE_THRESHOLD:}`, `llm-model: ${SHOPLAB_CHAT_INTENT_ROUTING_LLM_MODEL:chat}` (empty threshold means "not defined"); test `IntentRoutingPropertiesTests` (defaults, effective threshold in both providers, every validation) (depends on T005)
- [X] T009 [P] Extract `IntentHintExtractor` from `…/chat/infrastructure/out/intent/RuleBasedIntentClassifier.java` into `…/chat/infrastructure/out/intent/IntentHintExtractor.java` (`IntentFilterHints extract(QueryIntent intent, String message)`, with the same normalization, courtesy stripping, topic, category, price and stock logic); `RuleBasedIntentClassifier` calls it and keeps its scoring; `RuleBasedIntentClassifierTests` must pass unchanged; add `IntentHintExtractorTests` with one case per hint kind (topic, category, `maxPrice`, `minPrice`, price range, `inStock`, no hint)
- [X] T010 [P] Extend `…/chat/application/port/out/IntentClassifierPort.java` with `default Mono<List<IntentClassification>> classifyAll(List<IntentClassificationRequest> requests)` (sequential `concatMap` over `classify`, order preserved, an empty list returns an empty list) and `default boolean resolvesPreviousIntent() { return false; }`; test `IntentClassifierPortDefaultsTests` (order, empty list, an error in one request fails the whole call) (depends on T007)
- [X] T011 [P] Create `…/chat/application/port/out/IntentClassifierException.java` (unchecked) with `Kind` enum `NOT_READY`, `REJECTED`, `SERVER_ERROR`, `INVALID_RESPONSE`, `UNREACHABLE` and a `kind()` accessor; its message never carries the request or the response body; test `IntentClassifierExceptionTests`
- [X] T012 Create `…/chat/infrastructure/out/intent/MlIntentResponseValidator.java` in `shoplab-chat-service`: given the expected number of messages and the parsed response it returns the validated `(modelVersion, List<MlPrediction(ModelIntentClass predicted, double confidence)>)` or throws `IntentClassifierException(INVALID_RESPONSE)` when any rule of `contracts/ml-service-client.md` fails (body missing, blank `modelVersion`, `results` null or of a different size, unknown `intent`, missing or extra probability key, a value not finite or outside `[0, 1]`, sum different from 1 by more than 1e-3, `intent` not the highest probability — a tie is accepted); test `MlIntentResponseValidatorTests` with one case per rule plus the valid ones (depends on T004, T011)

**Checkpoint**: foundation ready — `./mvnw test` is green and the rules classifier behaves as before.

---

## Phase 3: User Story 1 - Dirigir la búsqueda con la intención que predice el modelo (Priority: P1) 🎯 MVP

**Goal**: With `classifier=model` and `ml-service` ready, a turn asks `ml-service` once, before the search, and is routed with the LAB-36 filter of the predicted intent.

**Independent Test**: With `ml-service` up and a `champion`, the policy, product and order questions of `quickstart.md` §2 are searched with the filter LAB-36 assigns to each; a double of the port in the use-case tests shows exactly one call per turn.

### Tests for User Story 1 ⚠️ (write first, they must fail)

- [X] T013 [P] [US1] `src/test/…/infrastructure/out/intent/HttpIntentClassifierClientTests.java` (WireMock, as `HttpRerankerClientTests`): `politica`, `producto`, `pedido` → `POLICY`, `PRODUCT`, `ORDER` with `confidence` = the probability of the class, `modelVersion` and `predictedClass` set, hints from `IntentHintExtractor` (price cap for «por menos de 200»); `escalado` and `charla` → `UNMAPPED_CLASS` with empty hints and `predictedClass` kept; request body is `{"messages":[{"text":…}]}` with no `language`; a request with `previousQuestion` sends exactly one `POST /v1/intent` with the previous question first and the message last; `X-Request-Id` and `traceparent` are forwarded
- [X] T014 [P] [US1] `src/test/…/infrastructure/out/intent/HttpIntentClassifierClientFollowUpTests.java`: a short follow-up whose own prediction is below the threshold inherits the confident intent of the previous question with confidence 0.75, reason `NONE`, hints from the follow-up and `classifierId = ml-service`; no inheritance when the previous question is itself below the threshold, when it is `escalado`/`charla`, or when the message is not a short follow-up; `previousIntent` of the result is the previous question's intent only when confident
- [X] T015 [P] [US1] `src/test/…/application/usecase/StreamChatIntentModelRoutingTests.java`: with a fake `IntentClassifierPort` whose `resolvesPreviousIntent()` is true, a turn with history calls `classifyAll` once with `[previous, current]`, uses `classification.previousIntent()` to cut the carried context on a change of subject and never calls the single-message path; with the rules classifier (`resolvesPreviousIntent()` false) the calls and the routing are the ones of `StreamChatIntentRoutingTests`

### Implementation for User Story 1

- [X] T016 [US1] Create `…/chat/infrastructure/out/intent/HttpIntentClassifierClient.java` implementing `IntentClassifierPort` with a `WebClient`, an `IntentHintExtractor`, a `MlIntentResponseValidator` and the effective threshold: `classifyAll` sends one `POST /v1/intent` (previous question first, message last, no `language`), validates, translates with `ModelIntentClass.toQueryIntent()` per `contracts/ml-service-client.md`, applies the follow-up inheritance of R12 (constant 0.75 from `RuleBasedIntentClassifier`, moved to `IntentRoutingConstants`), fills `modelVersion`, `predictedClass` and `previousIntent`; `classify` delegates to `classifyAll` with one request; `resolvesPreviousIntent()` is true; one attempt, no retry, nothing of the request or the response is logged (depends on T007–T012)
- [X] T017 [US1] Create `…/chat/config/IntentClassifierConfig.java`: the `IntentClassifierPort` bean selected by `IntentRoutingProperties.classifier()` — `RuleBasedIntentClassifier` for `RULES`; for `MODEL` a `HttpIntentClassifierClient` over `WebClient.Builder.clone().baseUrl(modelBaseUrl).filter(RetrievalClientConfig.propagateRequest())` with `effectiveConfidenceThreshold()`; remove the `intentClassifierPort` bean from `…/chat/config/ChatConfig.java` (depends on T016)
- [X] T018 [US1] Change `StreamChatUseCase.route` (`…/chat/application/usecase/StreamChatUseCase.java`): build the request with `previousQuestion = history.lastTopicalQuestion(selection)`; when `intentClassifier.resolvesPreviousIntent()` call `classifyAll(List.of(request))` once under `routing.classifierTimeout()` and take the previous intent from the result, otherwise keep today's `previousIntent(selection)` followed by `classify`; the error/timeout fallback and `finishRoute` stay as they are (depends on T010, T016)
- [X] T019 [P] [US1] `src/test/…/infrastructure/out/intent/MlServiceContractTests.java`: the contract file found in T002 declares `POST /v1/intent`, the request `messages[].text`, the response `modelVersion` and `results[].intent`/`probabilities` with exactly the five keys of `ModelIntentClass`, and the error statuses `413`, `422`, `503`, `500`; the test fails if any is missing or renamed
- [X] T020 [P] [US1] `src/test/…/blockhound/IntentClassifierNonBlockingTests.java` (as `RerankNonBlockingTests`): `HttpIntentClassifierClient.classifyAll` does no blocking call on the event loop

**Checkpoint**: US1 is functional with a double or a real `ml-service`; the rules path is unchanged.

---

## Phase 4: User Story 2 - Usar la clasificación solo cuando es fiable (Priority: P1)

**Goal**: Confidence ≥ threshold applies the LAB-36 filter; below it the turn is searched without a filter and answered normally.

**Independent Test**: With a known threshold, messages just above, equal to and just below it: only the first two filter.

### Tests for User Story 2 ⚠️

- [X] T021 [P] [US2] Extend `src/test/…/application/usecase/IntentFilterMapperTests.java`: with `classifier=model` and `model-confidence-threshold=0.7` a confidence of 0.7 filters and 0.69 falls back to `LOW_CONFIDENCE`; with the model threshold undefined the shared `confidence-threshold` rules; with `classifier=rules` the model threshold has no effect; a fallback keeps `classifierId`, `confidence`, `modelVersion` and `predictedClass` of the input classification; `UNMAPPED_CLASS` goes to `defaultKnowledge()` unchanged
- [X] T022 [P] [US2] `src/test/…/application/usecase/StreamChatIntentThresholdTests.java`: a below-threshold turn searches with the default knowledge filter, produces the normal answer and no error event; a turn exactly at the threshold filters; the previous question is judged with the same effective threshold (below it, the previous intent is unknown and the context is carried)

### Implementation for User Story 2

- [X] T023 [US2] `…/chat/application/usecase/IntentFilterMapper.java`: read `properties.effectiveConfidenceThreshold()`; when it builds the fallback classification copy `modelVersion` and `predictedClass` from the input; no other change of logic (depends on T008)
- [X] T024 [US2] `…/chat/application/usecase/StreamChatUseCase.java` `previousIntent(...)`: compare with `routing.effectiveConfidenceThreshold()` instead of `routing.confidenceThreshold()`

**Checkpoint**: US1 and US2 work together.

---

## Phase 5: User Story 3 - Seguir funcionando cuando `ml-service` falla (Priority: P1)

**Goal**: Any failure of `ml-service` ends in the search without a filter, never in an error for the customer, and adds at most the configured timeout.

**Independent Test**: Stop `ml-service`, delay it past the timeout, leave it without a model and make it answer garbage: every turn is answered without a filter.

### Tests for User Story 3 ⚠️

- [X] T025 [P] [US3] Extend `HttpIntentClassifierClientTests`: connection refused → `UNREACHABLE`; `503` → `NOT_READY`; `413` and `422` → `REJECTED`; `500` and other statuses → `SERVER_ERROR`; empty body, illegible JSON, unknown class, five-key violation, probabilities out of range or not summing 1, wrong number of results → `INVALID_RESPONSE`; a response slower than the timeout surfaces as a `TimeoutException` when the use case applies it; one `POST` per call (WireMock verifies no retry)
- [X] T026 [P] [US3] `src/test/…/application/usecase/StreamChatIntentDegradationTests.java`: for each failure kind and for a timeout the turn completes with its answer, the plan is the default knowledge search, the fallback reason is `ERROR` or `TIMEOUT`, no more than one call per turn is made, the added wait is bounded by `classifier-timeout` (virtual time), and the next turn with a healthy double uses the model again without restarting anything
- [X] T027 [P] [US3] `src/test/…/HybridSearchLogSafetyTests.java` pattern → `IntentClassifierLogSafetyTests.java`: with a message that contains an email, a phone number and a CPF as sample data, none of it appears in the logs, the metrics tags or the exception messages of the adapter or the use case, on success and on every failure kind

### Implementation for User Story 3

- [X] T028 [US3] In `HttpIntentClassifierClient` map transport and status failures to `IntentClassifierException` kinds (`onStatus` for 503, 413/422, other errors; `WebClientRequestException` → `UNREACHABLE`), without reading or logging the body, and let the validator's exception through; no retry operator
- [X] T029 [US3] In `StreamChatUseCase.classify`, keep the `TIMEOUT`/`ERROR` mapping and log at `WARN` the reason, the `IntentClassifierException.kind()` (when present), the exception class and the batch size — never the message; the previous intent of a failed turn is empty (depends on T011, T028)

**Checkpoint**: US1–US3 (all P1) complete: the MVP is safe to run with `classifier=model`.

---

## Phase 6: User Story 4 - Ver en la traza qué entendió el clasificador (Priority: P2)

**Goal**: Every turn's Langfuse trace and the metrics say what the classifier understood, with which model version, and why no filter was applied.

**Independent Test**: A confident turn, a low-confidence one, an `escalado` one and a failed one show the right metadata in Langfuse and the right counters in `/actuator/prometheus`.

### Tests for User Story 4 ⚠️

- [X] T030 [P] [US4] Extend `src/test/…/infrastructure/out/tracing/LangfuseChatTraceIntentTests.java`: `intent_model_version` and `intent_predicted` are written when present (also with `low_confidence` and `unmapped_class`), are absent after a timeout or error, `intent`, `intent_confidence`, `intent_classifier` and `intent_fallback` keep their names and values, and no attribute contains the message
- [X] T031 [P] [US4] Extend `src/test/…/infrastructure/out/metrics/MicrometerChatMetricsTests.java` (or `ChatIntentMetricsTracingTests`): the intent counter and the duration timer carry the closed tag `classifier` (`rule-based-v1`, `ml-service`, `disabled`, `unknown`), `outcome=unmapped_class` is counted, and the new classifier-call counter counts `ok`, `timeout`, `not_ready`, `rejected`, `server_error`, `invalid_response`, `error` with no free-text tag

### Implementation for User Story 4

- [X] T032 [US4] `…/chat/infrastructure/out/tracing/LangfuseChatTrace.java` `intentRouting`: write `intent_model_version` (from `modelVersion`) and `intent_predicted` (external value of `predictedClass`) only when not null; keep the four existing attributes as they are
- [X] T033 [US4] `…/chat/application/port/out/ChatMetricsPort.java`: add `default void recordIntentClassifierCall(String classifier, String result)` and the tag `classifier` on `recordIntentClassification`/`recordIntentClassificationDuration` (existing signatures keep working through the classification's `classifierId`); implement in `…/chat/infrastructure/out/metrics/MicrometerChatMetrics.java` with the closed vocabularies of `contracts/configuration-observability.md`; call the new method from `StreamChatUseCase.classify` with `ok` or the kind of the failure (`timeout` for `TimeoutException`, `error` for anything else) (depends on T029)

**Checkpoint**: US4 independent of the comparison.

---

## Phase 7: User Story 5 - Medir si el modelo mejora la búsqueda y a qué coste (Priority: P2)

**Goal**: `shoplab-eval intent-compare` enfronta *sin clasificador*, *reglas*, *modelo* y *LLM* sobre los mismos casos del golden y deja el informe para decidir la activación por defecto.

**Independent Test**: With the local stack, `ml-service` ready and the golden indexed, one command produces the CSV and the summary with the metrics, latency, cost, routed counts and agreement of the four variants; with `ml-service` stopped it fails naming the variant.

### Tests for User Story 5 ⚠️

- [X] T034 [P] [US5] `shoplab-chat-service/src/test/…/infrastructure/out/intent/LlmIntentClassifierTests.java` (gateway double): an answer naming policy/product/order maps to the intent with the hints of `IntentHintExtractor`, `none` or text that is not interpretable is a fallback `ERROR`, tokens in/out are returned in `usage`, `classifierId = llm-v1`, the message is sent as delimited data and not logged
- [X] T035 [P] [US5] `shoplab-chat-service/src/test/…/application/usecase/IntentPreviewRouterTests.java`: variant `none` → default knowledge filter, no classifier call; `rules`/`model`/`llm` → the plan of `IntentFilterMapper` with the effective threshold; empty result with a relaxed filter → exactly one relaxation and `relaxed=true`; a failing variant → `filtered=false` with its `fallback` reason, not an exception
- [X] T036 [P] [US5] Extend `shoplab-chat-service/src/test/…/infrastructure/in/rest/RetrievalPreviewControllerTest.java`: no `classifier` → the response is the one of LAB-38 byte for byte (no `intent` block); each of the four values → `intent` block with the fields of `contracts/preview-and-compare.md`; an unknown value → `400`; the response carries no question or fragment text
- [X] T037 [P] [US5] `shoplab-eval/tests/test_intent_compare.py`, `test_intent_report.py`, `test_intent_cli.py` with a fake `PreviewClient`: metrics and `delta` against `none` per variant, global and per category; latency p50/p95 for `classify` and `total`; tokens and cost (`tokens × price / 1_000_000`) for `llm` and zero for the others; routed/not-routed counts with reasons; agreement matrix; `model_version`, threshold, dataset and date in the summary; a variant that fails in every case aborts with a non-zero exit and a message that names it; the CSV and summary formats match `rerank-compare`; two runs with the same fake give the same quality metrics

### Implementation for User Story 5

- [X] T038 [US5] Create `…/chat/infrastructure/out/intent/LlmIntentClassifier.java` in `shoplab-chat-service` (an adapter of the port over the model gateway, alias `intent-routing.llm-model`): asks for a JSON `{"intent":"policy|product|order|none"}` with the message delimited as data, parses defensively, takes the hints from `IntentHintExtractor`, returns the token usage of the call; its prompt is a constant (not a LAB-85 prompt); it is created only when `shoplab.chat.query-rewrite.preview-enabled=true` and never selected as the production provider
- [X] T039 [US5] Create `…/chat/application/usecase/IntentPreviewRouter.java`: given a variant name and a question (plus previous question), picks the classifier (`rules`, `model`, `llm`; `none` skips classification), applies `IntentFilterMapper`, and exposes the plan, the classification and the classification time for the controller (no similarity threshold, as in LAB-37/LAB-38) (depends on T038)
- [X] T040 [US5] Extend `…/chat/infrastructure/in/rest/RetrievalPreviewController.java` and `…/dto/RetrievalPreviewRequest.java`, `…/dto/RetrievalPreviewResponse.java`: the optional `classifier` field and the optional `intent` block (`classifier`, `predictedClass`, `intent`, `confidence`, `modelVersion`, `fallback`, `filtered`, `relaxed`, `classifyMillis`, `tokensIn`, `tokensOut`); search with the initial filter and one relaxation as a turn does; `IntentClassifierConfig` also exposes the `rules`, `model` (when `model-base-url` is set) and `llm` beans to the router by name (depends on T039)
- [X] T041 [US5] In `shoplab-eval`: extend `PreviewClient`/`HttpRetrievalPreviewClient` and `RetrievalPreviewResult` in `src/shoplab_eval/retrieval_compare.py` with the optional `classifier` argument and the parsed `intent` block (default `None`, so `retrieval-compare` and `rerank-compare` and their tests do not change); add the constants (variant names, default prices, CSV file names) to `src/shoplab_eval/constants.py`
- [X] T042 [US5] Create `shoplab-eval/src/shoplab_eval/intent_compare.py`: `compare_intents(cases, client, ks, limit, search_mode, variants)` asks each variant for each case with the same parameters, computes the metrics with `retrieval_metrics` (`hit_rate@k`, `recall@k`, `MRR`) global and by category with `delta` against `none`, measures `total` latency on the caller side and reads `classifyMillis` from the response, sums tokens and cost for `llm`, counts routed/not routed by reason and builds the agreement matrix; raises `MeasurementError` naming the variant when one fails in every case (depends on T041)
- [X] T043 [US5] Create `shoplab-eval/src/shoplab_eval/intent_report.py` (CSV per case and per scope plus the Markdown summary, in the format of `rerank_compare` and with `model_version`, threshold, dataset, `k`, `limit` and date) and register the `intent-compare` command in `src/shoplab_eval/__main__.py` with `--golden`, `--chat-url`, `--ks`, `--limit`, `--search-mode`, `--output-dir`, `--variants`, `--llm-price-in`, `--llm-price-out` as in `contracts/preview-and-compare.md` (depends on T042)
- [X] T044 [US5] `shoplab-helpdesk/Makefile`: add the `intent-compare` target (checks `ml-service` is ready on `/health/ready`, then runs `uv run shoplab-eval intent-compare --chat-url http://127.0.0.1:8083 …` in `../shoplab-eval`) and its line in `help`

**Checkpoint**: the four variants can be measured; no production code path depends on the LLM variant.

---

## Phase 8: User Story 6 - Elegir el clasificador por configuración y volver atrás (Priority: P2)

**Goal**: The classifier is chosen per environment, an invalid configuration stops the start with a clear message, and going back to the rules is a restart.

**Independent Test**: Start the chat with `rules` and with `model` and see which classifier answers and what the trace says; start with an invalid value and see the message.

### Tests for User Story 6 ⚠️

- [X] T045 [P] [US6] `shoplab-chat-service/src/test/…/config/IntentClassifierConfigTests.java` (`ApplicationContextRunner`): default → `RuleBasedIntentClassifier` and no `WebClient` for `ml-service`; `classifier=model` + `model-base-url` → `HttpIntentClassifierClient` whose `resolvesPreviousIntent()` is true; `classifier=model` without a URL, `classifier=banana`, a threshold of 1.5 → the context fails and the message names the property; `enabled=false` → no classification whichever the provider; with `rules` no call reaches a WireMock `ml-service`

### Implementation for User Story 6

- [X] T046 [US6] `shoplab-helpdesk/infra/docker-compose.yml` (`chat-service.environment`): add `SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER` (`:-rules`), `SHOPLAB_CHAT_INTENT_ROUTING_MODEL_BASE_URL` (`:-http://ml-service:8000`) and `SHOPLAB_CHAT_INTENT_ROUTING_MODEL_CONFIDENCE_THRESHOLD` (`:-`); no `depends_on` on `ml-service` (it is optional and the chat must start without it); add the lines to `infra/.env.example` with a comment that `model` needs `make ml-service`; update the header comment of the compose about the `mlops` profile; `docker compose -f infra/docker-compose.yml config --quiet` must pass
- [X] T047 [P] [US6] Documentation in `shoplab-helpdesk`: the chat → `ml-service` dependency and the three settings in `docs/mapa-servicios.md`, the service table and the quickstart pointer in `README.md`, and a note in `docs/` where the ML flow is described that the chat consumes `POST /v1/intent` and degrades without a filter

**Checkpoint**: all six stories are independently testable.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [X] T048 [P] `shoplab-helpdesk/specs/LAB-121-intent-classifier-routing/requests.http` (the preview endpoint changed): one case per requirement and scenario of the spec — preview with `classifier=none|rules|model|llm` for a policy, a product and an order question (expects the `intent` block and `filtered`), a below-threshold case, an `escalado` case (`fallback: unmapped_class`), `ml-service` stopped (`fallback: error`, same hits as `none`), unknown `classifier` → `400`, no `classifier` → the LAB-38 response; chat `POST /api/chat` turns for the three intents; variables `{{chatUrl}}` (`http://localhost:8083`) and `{{mlUrl}}` (`http://localhost:8086`); a "Not covered here" block for FR-007/FR-021 (internal call count, logs) and FR-024 (the comparison, covered by `intent-compare`)
- [X] T049 Run every gate in `shoplab-chat-service-LAB-121`: `./mvnw verify` (Checkstyle, PMD, JaCoCo ≥ 80, BlockHound, existing LAB-36/LAB-38 tests untouched), and fix any finding
- [X] T050 [P] Run the gates in `shoplab-eval-LAB-121`: `uv run ruff check . && uv run ruff format --check . && uv run pytest` (coverage ≥ 80); and in `shoplab-helpdesk`: `docker compose -f infra/docker-compose.yml config --quiet`
- [X] T051 [P] Check `../shoplab-infra` (Kustomize/Argo values for `chat-service`): the cluster keeps `classifier=rules` by default and `ml-service` is not deployed until LAB-123, so no change is expected; record the check in `validation.md`, and if the chat's environment in the cluster is enumerated explicitly, add the three variables with the safe defaults (infra changes that the story needs are done, not deferred)
- [ ] T052 **(parcial: solo el adaptador contra `ml-service` real; el chat completo no se probó, ver `validation.md`)** Walk `quickstart.md` end to end with `make ml-service` and a promoted `champion`: §2 three intents, §3 threshold and `escalado`, §4 `ml-service` stopped and started, timeout, §5 back to `rules`; note results and any remaining manual checks in `specs/LAB-121-intent-classifier-routing/validation.md`
- [ ] T053 **(parcial: solo el enrutado de las 120 preguntas del golden sin recuperación; `make intent-compare` no se ejecutó, el defecto se mantiene en `rules`, ver `validation.md`)** Run `make intent-compare` against the golden (VECTOR and, if indexed, HYBRID) with the local `champion`; record in `validation.md` the report, model version, threshold, the gained/lost cases and latency/cost of each variant, the agreement matrix, and the **decision** about the default provider and the default `model-confidence-threshold` (SC-005, SC-006); if the evidence does not support enabling the model, say so plainly and keep `classifier=rules`; if it does, set the default of `model-confidence-threshold` and of `classifier` in `application.yml`/compose as the report says; state what could not be run (e.g. LLM without a gateway) and that the golden has no expected intent
- [X] T054 **(commits hechos y PR abiertos: chat #29, eval #16, infra #69, helpdesk #245)** Stage atomic commits per repository (`type(scope): description` in English; no co-author trailer or footer, the user's name) and write the PR titles `feat(chat): [LAB-121] route the chat with the intent classifier`, `feat(eval): [LAB-121] compare the intent classifiers` and `feat(infra): [LAB-121] …` / `docs(spec): [LAB-121] …` for `shoplab-helpdesk`; do not push or open PRs without the owner's confirmation; merge order: `shoplab-chat-service` and `shoplab-eval` before `shoplab-helpdesk` (its compose defaults keep working with the previous chat image)

---

## Dependencies & Execution Order

- **Phase 1 → Phase 2 → stories**. T002 gates T019 only. In Phase 2: T004, T005, T006, T007, T009, T011 are independent; T008 needs T005; T010 needs T007; T012 needs T004 and T011.
- **US1 (MVP)** needs Phase 2. Tests T013–T015 first (they fail), then T016 → T017, T018 (T018 needs T010 and T016), T019/T020 in parallel.
- **US2** needs T008 and T016; T023 and T024 touch files that US1 also changes (`IntentFilterMapper` is not touched by US1; `StreamChatUseCase` is), so do T024 after T018.
- **US3** extends `HttpIntentClassifierClient` (T016) and `StreamChatUseCase.classify`; T029 after T018 and T028.
- **US4** needs T029 for T033 (the use case records the call); T032 only needs T007.
- **US5** needs US1–US3 for a meaningful `model` variant, but T038, T041 and the `eval` work can start after Phase 2; T040 needs T039; T042–T043 need T041; T044 needs T043.
- **US6** needs T008 and T017; T046 and T047 are independent of the Java work.
- **Polish** after the stories; T052 and T053 need the stack, `ml-service`, a `champion` and the indexed golden.

### Parallel opportunities

- Phase 1: T003 with T002.
- Phase 2: T004, T005, T006, T007, T009, T011 together; then T008, T010, T012.
- US1 tests T013–T015 together; T019 and T020 together after T016.
- US2 tests T021 and T022 together; US3 tests T025–T027 together; US4 tests T030 and T031 together.
- US5: T034–T037 together; the `shoplab-eval` work (T041–T043) runs in parallel with the chat work (T038–T040) once the response shape of `contracts/preview-and-compare.md` is fixed.
- The three repositories (`shoplab-chat-service`, `shoplab-eval`, `shoplab-helpdesk`) can be worked on in parallel after Phase 2.

## Implementation Strategy

- **MVP** = US1 + US2 + US3 (a model-backed classifier the chat can use, with the threshold and a safe degradation), still `classifier=rules` by default.
- Then US4 (traceability), US6 (configuration and compose) and US5 (evidence). The decision to switch the default to the model comes only from T053.
- US5's eval work is independent of the chat code until the preview response exists; build against the fake `PreviewClient` first.
- Commits stay atomic per repository and per story, in the worktrees; nothing is pushed or opened as a PR without the owner's confirmation.
