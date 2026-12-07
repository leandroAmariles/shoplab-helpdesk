# Implementation Plan: Servicio de inferencia del clasificador de intención

**Branch**: `feature/LAB-120-intent-inference-service` | **Date**: 2026-12-07 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-120-intent-inference-service/spec.md`

## Summary

Un servicio HTTP nuevo, `ml-service`, en su propio repositorio `shoplab-ml-service`, que carga
`intent-classifier@champion` del registro de MLflow, enmascara cada mensaje con la función que viaja en el modelo, y
devuelve intención, probabilidades y versión. Se recarga sin reiniciar, expone salud y métricas, y se levanta en local
con el perfil `mlops`. Las decisiones están en [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.12, `uv`

**Primary Dependencies**: FastAPI, Pydantic, pydantic-settings, Uvicorn, prometheus-client, `mlflow-skinny==3.18.0`,
`scikit-learn==1.9.1`, `numpy==2.5.5`, `pandas==3.1.1`, `joblib==1.6.0`

**Storage**: ninguno propio; el modelo se lee del registro de MLflow (LAB-119) y vive en memoria

**Testing**: pytest + `TestClient`, predictor de prueba en memoria y modelos `pyfunc` locales (sin servidor); cobertura
≥ 80 %; test de carga aparte, manual

**Target Platform**: contenedor Linux, CPU; local con docker compose

**Project Type**: web-service

**Performance Goals**: p95 < 50 ms por mensaje (1000 peticiones, 10 concurrentes)

**Constraints**: un solo proceso; sin persistir ni registrar texto; sin llamadas a modelos de lenguaje; 1–32 mensajes por
petición, 4000 caracteres por mensaje, cuerpo máximo 1 MiB

**Scale/Scope**: un consumidor (`chat-service`, LAB-121), una réplica, un modelo activo

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Estado | Nota |
|---|---|---|
| I. Monolito primero, extraer luego | Pasa | Nace como servicio (ADR-0031); lo registra ADR-0039 |
| II. Hexagonal | Pasa | `domain` / `application` (puertos) / `infrastructure` (MLflow) / `api` sin lógica |
| III. Identificadores en inglés, errores tipados | Pasa | Un manejador central y un único catálogo `SLHD_ML_*` |
| IV. Pruebas primero, ≥ 80 % | Pasa | Pruebas antes de cada historia; sin red ni modelos reales |
| V. Evaluación RAG | No aplica | No cambia recuperación, prompts ni el chat |
| VI. Observabilidad y manejo seguro | Pasa con nota | Registros con `X-Request-Id` y `traceparent`; sin exportar trazas |
| VII. Simplicidad y decisiones | Pasa | ADR-0039; sin almacenamiento, colas ni caché |
| Restricciones técnicas (`ml/`) | **Requiere enmienda** | El servicio ejecuta código de `ml/` empaquetado en el modelo |

Revisado tras el diseño: sin cambios. La enmienda de la constitución es una tarea de esta historia.

La nota de VI: no hay colector de trazas de aplicación al que exportar; se propaga el identificador y basta para
correlacionar con `chat-service`.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-120-intent-inference-service/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/
│   ├── http-api.md
│   ├── model-package.md
│   └── configuration-observability.md
├── checklists/requirements.md
└── tasks.md
```

### Source Code

```text
../shoplab-ml-service/                  # repositorio nuevo
├── app/
│   ├── main.py                         # create_app, arranque y middlewares
│   ├── openapi_export.py
│   ├── api/                            # routes.py, schemas.py, errors.py, security.py
│   ├── application/                    # ports.py, classify.py, model_manager.py
│   ├── domain/                         # models.py, errors.py
│   ├── infrastructure/                 # mlflow_loader.py
│   └── core/                           # config.py, logging.py, metrics.py, limits.py
├── tests/                              # unitarias, contrato y cargador con modelos locales
├── loadtest/load_test.py
├── openapi.json
├── Dockerfile, pyproject.toml, uv.lock, README.md
├── release-please-config.json, .release-please-manifest.json
└── .github/workflows/                  # ci.yml (shoplab-ci), pr-title.yml, release-please.yml

shoplab-helpdesk/                       # este repositorio
├── infra/docker-compose.yml            # servicio `ml-service` en el perfil `mlops`
├── infra/.env.example
├── Makefile                            # objetivo `ml-service`
├── ml/tests/intent/tracking/           # contrato del paquete del modelo y compose
├── ml/README.md, README.md, docs/mapa-servicios.md
├── docs/adr/0039-servicio-de-inferencia-de-intencion.md
└── .specify/memory/constitution.md     # enmienda sobre `ml/`

../shoplab-contracts/
└── openapi/ml/v1/ml-api.yaml           # y generación de DTO Java
```

**Structure Decision**: repositorio propio para el servicio (R1), con la disposición `app/` de `shoplab-ingest` separada
en capas hexagonales. `application` define dos puertos: `ModelLoader` (carga una versión `champion`) y `LoadedModel`
(enmascara y predice). Las pruebas unitarias sustituyen ambos sin importar MLflow.

**Orden de entrega**: ADR-0039 usa el número 0039 porque 0037 está reservado por LAB-36. Crear el repositorio en GitHub y
abrir PR requieren confirmación del usuario. Orden de fusión: `shoplab-ml-service` y `shoplab-contracts` primero; este
repositorio después.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Producción ejecuta código de `ml/` | El modelo viaja con su preprocesado y enmascarado (ADR-0036) | Copiarlo diverge en silencio |
| Manipular `sys.modules` al recargar | Recargar sin reiniciar con código por versión (R3) | Proceso por versión: más memoria y latencia |
