# Implementation Plan: LAB-38 Reranking con cross-encoder

**Branch**: `feature/LAB-38-cross-encoder-reranking` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-38-cross-encoder-reranking/spec.md`

## Summary

Add a cross-encoder reranker to the retrieval path. A new Python service, `shoplab-rerank-service` (FastAPI, `POST /rerank`,
ADR-0040), scores question–fragment pairs with a multilingual cross-encoder. `shoplab-chat-service` asks the retrieval for a
wider pool (default 20 candidates), applies the existing similarity threshold, sends the survivors to the reranker with the
customer's original question and keeps the best 5 for the model and the citations; on timeout, error or an invalid answer it
falls back to the first 5 in retrieval order, so a turn never fails because of the reranker. The feature ships **disabled by
default**. `shoplab-eval` gets a `rerank-compare` command (before = retrieval top-5, after = rerank 20 → 5) that reports
`recall@k`, `hit_rate@k` and `MRR` with deltas and the latency of each stage, using an extension of LAB-37's retrieval-preview
endpoint. `shoplab-contracts` publishes the new contract.

## Technical Context

**Language/Version**: Python 3.12 (`shoplab-rerank-service`, `shoplab-eval`), Java 21 (`shoplab-chat-service`)  
**Primary Dependencies**: FastAPI, Pydantic v2, `transformers` + `torch` (CPU wheel), `prometheus-client`, `uv` (rerank service); Spring Boot 4.x / WebFlux / Micrometer (chat); `urllib`/`pytest` (eval)  
**Storage**: None (stateless, per-request, in memory)  
**Testing**: `pytest` + `httpx` TestClient with a deterministic `CrossEncoder` double and one opt-in test with the real model; JUnit 5 + Mockito + `StepVerifier` + BlockHound + local-server adapter tests (chat); `pytest` with a fake preview client (eval)  
**Target Platform**: Linux containers (Docker Compose locally; cluster deployment is a later story, as with LAB-120)  
**Project Type**: Multi-repo distributed services: new `shoplab-rerank-service` + `shoplab-chat-service` + `shoplab-eval` + `shoplab-contracts` + `shoplab-helpdesk` (specs, ADR, compose, Makefile)  
**Performance Goals**: reranking 20 candidates of ≤ 512 tokens with p95 below the 2 s chat timeout on CPU (target well under 1 s; measured and recorded in `validation.md`); zero blocking calls on the Netty event loop  
**Constraints**: ≥ 80% line coverage and zero lint/Checkstyle/PMD findings in every touched repo; no customer text or fragment text in logs, metrics or traces; reranking disabled by default and flow identical when disabled  
**Scale/Scope**: one extra HTTP call per grounded turn when enabled; candidate pool ≤ 20 (chat) / ≤ 50 (service limit)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Modular Monolith First**: N/A since Constitution v1.0.3 (LAB-130): the system is already split into services. The
  reranker is a new service because the Python inference constraints differ from `ml-service` (ADR-0040, research R1);
  the choice was confirmed by the product owner. **PASS (with ADR)**
- **II. Hexagonal Architecture and Domain Purity**: chat: `RerankerPort` (out port) in `application/port/out`, `CandidateReranker`
  in `application/usecase` with no WebClient, `HttpRerankerClient` in `infrastructure/out/rerank`; rerank service: `CrossEncoder`
  port in `application/ports.py`, `TransformersCrossEncoder` in `infrastructure/`, routes with no logic. **PASS**
- **III. English Identifiers, Typed Errors**: all identifiers English; the Python service has typed `ServiceError`s mapped only
  in `api/errors.py`; the chat degrades through a typed `RerankFallbackReason`, never a `ResponseEntity`. **PASS**
- **IV. Test-First with Coverage Gate**: unit, API, adapter and contract tests accompany each task; the model is a double in CI;
  coverage ≥ 80% gates in each repo. **PASS**
- **V. Evaluation-Driven RAG**: US3 measures `recall@k`/`hit_rate@k`/`MRR` and latency before/after on the golden dataset; the
  feature stays disabled by default until `validation.md` supports enabling it. **PASS**
- **VI. Observability and Safe AI Handling**: Micrometer/Prometheus metrics and a Langfuse span carry counts, outcomes and
  durations only; the model name/revision are pinned; no secrets. **PASS**
- **VII. Simplicity and Documented Decisions**: no circuit breaker, no cache, no GPU, no fine-tuning; the new service and the model
  choice are recorded in ADR-0040. **PASS**
- **Technology & Architecture Constraints**: adds `shoplab-rerank-service` and clarifies that the "models only from the
  registry" rule is `ml-service`'s: Constitution **1.1.0 → 1.2.0** (MINOR), included in this change. **PASS (amendment)**

*Post-Design Re-check*: Phase 1 artifacts add no persistence, no cross-service schema coupling beyond the published contract and
no blocking calls. **PASS**

## Project Structure

### Documentation (this feature)

```text
specs/LAB-38-cross-encoder-reranking/
├── spec.md
├── plan.md                      # This file
├── research.md                  # Phase 0 decisions R1..R11
├── data-model.md                # Phase 1 entities and configuration
├── quickstart.md                # Phase 1 validation guide
├── contracts/rerank-api.md      # POST /rerank, preview extension, rerank-compare command
├── checklists/requirements.md
├── tasks.md                     # Phase 2 (/speckit-tasks)
├── requests.http                # After implementation (endpoints added)
└── validation.md                # Measured evidence (latency and metrics)
```

### Source Code (affected repositories)

```text
shoplab-rerank-service/                              # NEW repository
├── app/
│   ├── main.py                                      # create_app(settings, encoder)
│   ├── core/{config,logging,limits,metrics}.py
│   ├── domain/{models,errors}.py
│   ├── application/{ports,rerank,model_state}.py    # CrossEncoder port, RerankCandidates use case, ModelHolder
│   ├── infrastructure/transformers_encoder.py       # torch/transformers adapter (only place importing them)
│   └── api/{routes,schemas,errors,middleware}.py
├── tests/                                           # API, use case, config, privacy, contract, real-model (opt-in)
├── openapi.json                                     # exported contract, checked by a test
├── Dockerfile, pyproject.toml, uv.lock, README.md
└── .github/workflows/{ci,pr-title,release-please}.yml, release-please-config.json, .release-please-manifest.json

shoplab-chat-service/
├── src/main/java/com/shoplab/chat/
│   ├── application/port/out/{RerankerPort,ChatMetricsPort*,TurnTrace*}.java
│   ├── application/usecase/{CandidateReranker,ContextSelector*,StreamChatUseCase*}.java
│   ├── domain/model/{RerankedCandidate,RerankOutcome}.java, domain/model/enums/RerankFallbackReason.java
│   ├── config/{RerankProperties,RerankClientConfig}.java
│   ├── infrastructure/out/rerank/HttpRerankerClient.java
│   ├── infrastructure/out/{metrics/MicrometerChatMetrics,tracing/LangfuseChatTrace}.java*
│   ├── infrastructure/in/rest/{RetrievalPreviewController*,dto/RetrievalPreview*}.java
│   └── infrastructure/in/api/AssistantSettingsApiAdapter.java*
├── src/main/resources/application.yml*              # shoplab.chat.rerank.*
└── src/test/java/...                                # one test class per new/changed class

shoplab-eval/
├── src/shoplab_eval/{rerank_compare,rerank_report}.py     # new
├── src/shoplab_eval/{retrieval_compare,__main__,constants}.py*
└── tests/{test_rerank_compare,test_rerank_report,test_rerank_cli}.py

shoplab-contracts/openapi/rerank/v1/rerank-api.yaml        # NEW contract (+ openapi/README.md)

shoplab-helpdesk/
├── docs/adr/0040-servicio-de-reranking-cross-encoder.md   # NEW
├── docs/{mapa-servicios,README}.md*, .specify/memory/constitution.md* (1.2.0), README.md*
├── infra/{docker-compose.yml*,.env.example*}, Makefile*, scripts/clone-all.ps1*, .github/dependabot.yml*
└── specs/LAB-38-cross-encoder-reranking/
```

`*` = existing file modified.

**Structure Decision**: the reranker is its own deployable (R1); the policy (pool size, final size, fallback, threshold ordering)
lives in the chat because it owns the turn; measurement lives in `shoplab-eval` over the existing preview endpoint, so
`shoplab-retrieval-service` is not touched (FR-022).

## Complexity Tracking

| Item | Why | Simpler alternative rejected because |
|---|---|---|
| A fifth service/repository | `ml-service` invariants (event-loop inference, p95 50 ms, pinned sklearn stack, models only from MLflow) conflict with a CPU-bound `torch` model | Hosting inside `ml-service` couples both services' latency, dependencies and readiness (R1) |
| Hand-written `WebClient` adapter instead of a generated client | The generated client comes from the published `shoplab-contracts` package; this story would block on a contracts release | The generated client is adopted later without touching the port (R6) |
