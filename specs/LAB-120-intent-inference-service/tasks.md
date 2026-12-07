---

description: "Task list for LAB-120: servicio de inferencia del clasificador de intención"
---

# Tasks: Servicio de inferencia del clasificador de intención

**Input**: Design documents from `/specs/LAB-120-intent-inference-service/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: obligatorias (FR-023 y constitución, Principio IV). Cada prueba se escribe antes que su código y debe fallar.

**Organization**: por historia de usuario.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede hacerse en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: historia de usuario de spec.md

## Path Conventions

Tres repositorios hermanos. Las rutas son relativas a la raíz de `shoplab-helpdesk`:

- `../shoplab-ml-service/`: el servicio (nuevo)
- `../shoplab-contracts/`: contrato OpenAPI
- sin prefijo: este repositorio

---

## Phase 1: Setup

**Purpose**: despejar los riesgos del diseño y crear el repositorio del servicio.

- [X] T001 Comprobar los riesgos de research.md R5 antes de construir nada: con `make mlops`, un `champion` registrado
  desde Windows (`python -m intent train` y `promote` en `ml/`), cargar `models:/intent-classifier@champion` en un
  contenedor `python:3.12-slim` de la red del compose con solo `mlflow-skinny==3.18.0`, `scikit-learn==1.9.1`,
  `numpy==2.5.5`, `pandas==3.1.1`, `joblib==1.6.0`; importar `intent_dataset.masking` y clasificar el ejemplo de entrada.
  Anotar el resultado en `specs/LAB-120-intent-inference-service/validation.md`. Si falla por rutas de `MLmodel`,
  corregir `ml/src/intent/tracking/mlflow_adapter.py`; si falla por dependencias, usar `mlflow==3.18.0` y actualizar
  research.md R5
- [X] T002 Crear el repositorio local `../shoplab-ml-service/` (git en `main`, `.gitignore`, `.dockerignore`,
  `.editorconfig`) con los paquetes `app/{api,application,domain,infrastructure,core}/__init__.py`, `tests/__init__.py` y
  `loadtest/`. Crearlo en GitHub (`leandroAmariles/shoplab-ml-service`) **solo tras confirmación del usuario**
  (hecho)
- [X] T003 Definir `../shoplab-ml-service/pyproject.toml` como el de `shoplab-ingest` (`requires-python = ">=3.12"`,
  `package = false`, ruff `line-length = 121` y reglas `E,F,I,B,UP`, `pytest` con `--cov=app --cov-fail-under=80`), con las
  dependencias de ejecución de research.md R5 más `fastapi`, `uvicorn`, `pydantic-settings`, `prometheus-client`, y de
  desarrollo `pytest`, `pytest-cov`, `httpx`, `ruff`; generar `uv.lock`
- [X] T004 [P] Crear `../shoplab-ml-service/Dockerfile` multi-etapa tomando el de `shoplab-ingest` (bases fijadas por
  digest, `uv sync --frozen --no-dev`, usuario 10001, puerto 8000, **un solo proceso** Uvicorn con `app.main:app`, `/tmp`
  escribible), sin el modo de página de relleno
- [X] T005 [P] Crear `../shoplab-ml-service/.github/workflows/ci.yml` (reutiliza
  `shoplab-ci/.github/workflows/python-service.yml@v1`, `python-version: '3.12'`, `coverage-threshold: 80`,
  `image-name: ghcr.io/leandroamariles/ml-service`, `publish-image: false`: publicar es de LAB-123), `pr-title.yml`,
  `release-please.yml`, `../shoplab-ml-service/release-please-config.json`,
  `../shoplab-ml-service/.release-please-manifest.json` y `../shoplab-ml-service/.github/dependabot.yml`, como en `ingest`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: tipos, puertos, configuración y errores que usan todas las historias.

**⚠️ CRITICAL**: ninguna historia empieza antes de terminar esta fase.

- [X] T006 [P] Crear `../shoplab-ml-service/app/domain/models.py`: las cinco intenciones en orden canónico (`politica`,
  `producto`, `pedido`, `escalado`, `charla`); `CustomerMessage(text, language: "es"|"pt"|None)`;
  `IntentPrediction(intent, probabilities)` con las cinco clases en `[0,1]` y suma 1 ± 1e-6; enum de motivos `LOADING`,
  `REGISTRY_UNAVAILABLE`, `NO_CHAMPION`, `INCOMPATIBLE_MODEL`
- [X] T007 [P] Crear `../shoplab-ml-service/app/domain/errors.py`: excepción base y una por código con su estado HTTP,
  exactamente la tabla de contracts/http-api.md (`SLHD_ML_00001` 422 … `SLHD_ML_00007` 500), con mensajes en inglés
- [X] T008 Crear `../shoplab-ml-service/app/application/ports.py`: `LoadedModel` (inmutable: `version: str`, `loaded_at`,
  `mask(text) -> str`, `predict(texts) -> list[IntentPrediction]`) y `ModelLoader` (`champion_version()`,
  `load(version) -> LoadedModel`), con fallos que distinguen los motivos de T006
- [X] T009 [P] Crear `../shoplab-ml-service/app/core/config.py` con todas las variables y valores por defecto de
  contracts/configuration-observability.md, y `../shoplab-ml-service/tests/test_config.py`
- [X] T010 [P] Crear `../shoplab-ml-service/app/core/logging.py` (JSON como `ingest`, con `requestId` y `traceId`) y
  `../shoplab-ml-service/tests/test_logging.py`
- [X] T011 Crear `../shoplab-ml-service/app/api/errors.py`, único punto que traduce excepciones a
  `{code, message, detail?}`; lo inesperado es `SLHD_ML_00007` sin detalles internos y se registra sin el mensaje de la
  excepción
- [X] T012 Crear `../shoplab-ml-service/app/main.py` (`create_app(settings, loader)` con inyección del cargador,
  middleware de `X-Request-Id` y `traceparent`) y `../shoplab-ml-service/tests/conftest.py` con un `ModelLoader` y un
  `LoadedModel` de prueba deterministas, controlables (versión, fallo, motivo, lentitud) y que no importan MLflow
- [X] T013 [P] Escribir `ml/tests/intent/tracking/test_model_package_contract.py`: registrar un modelo en un almacén local
  temporal y comprobar cada fila de contracts/model-package.md, incluido que `intent_dataset.masking.mask_text` viaja en
  `code/` y es idempotente

**Checkpoint**: la base compila y las pruebas de configuración y registros pasan.

---

## Phase 3: User Story 1 - Clasificar uno o varios mensajes (Priority: P1) 🎯 MVP

**Goal**: `POST /v1/intent` devuelve intención, probabilidades y versión.

**Independent Test**: con el modelo de prueba inyectado, un mensaje y un lote `es`/`pt` devuelven un resultado por
mensaje, en orden y con la misma versión.

### Tests for User Story 1 ⚠️

- [X] T014 [P] [US1] `../shoplab-ml-service/tests/test_classify.py`: un resultado por mensaje en orden; cinco
  probabilidades que suman 1; una sola versión por respuesta aunque el modelo activo cambie a mitad; el predictor recibe
  el texto ya pasado por `mask`; `language` no altera el resultado; determinismo solo y en lote
- [X] T015 [P] [US1] `../shoplab-ml-service/tests/test_api_intent.py`: respuesta exacta de contracts/http-api.md
  (`modelVersion`, `results[].intent`, `results[].probabilities`) y `503 SLHD_ML_00005` con `Retry-After` sin modelo

### Implementation for User Story 1

- [X] T016 [US1] Implementar `../shoplab-ml-service/app/application/classify.py`: leer el modelo activo **una sola vez**,
  enmascarar cada texto, predecir en lote y devolver predicciones y versión; sin umbrales, persistencia ni llamadas
  externas
- [X] T017 [US1] Crear `../shoplab-ml-service/app/api/schemas.py` (petición `messages[{text, language?}]` y respuesta) y
  `../shoplab-ml-service/app/api/routes.py` con `POST /v1/intent` como ruta sin lógica (`async`: ver research.md R6); registrarla en
  `../shoplab-ml-service/app/main.py`

**Checkpoint**: se puede clasificar con el modelo de prueba.

---

## Phase 4: User Story 2 - Servir `champion` y declararse listo (Priority: P1)

**Goal**: cargar `intent-classifier@champion`, verificarlo y reflejarlo en la salud.

**Independent Test**: con `champion` queda listo e informa su versión; sin él sigue vivo, no listo y reintenta.

### Tests for User Story 2 ⚠️

- [X] T018 [P] [US2] `../shoplab-ml-service/tests/test_model_manager.py` (cargador de prueba y reloj o espera inyectados):
  éxito; cada motivo de fallo; reintentos de 2, 4, 8… hasta el máximo de `ML_SERVICE_LOAD_RETRY_MAX_SECONDS` (60); parada
  de los reintentos al primer éxito; registro caído tras cargar no cambia nada
- [X] T019 [P] [US2] `../shoplab-ml-service/tests/test_api_health.py`: `/health/live` siempre `200 {"status":"UP"}`;
  `/health/ready` `200` con `modelVersion` o `503` con `reason`, sin direcciones ni credenciales; nunca listo sin poder
  clasificar
- [X] T020 [P] [US2] `../shoplab-ml-service/tests/test_mlflow_loader.py` con modelos `pyfunc` mínimos guardados en disco
  (`../shoplab-ml-service/tests/model_factory.py`, sin servidor ni red) y cliente de registro sustituido: carga por número
  de versión; rechazo `INCOMPATIBLE_MODEL` por firma distinta, falta de `intent_dataset.masking.mask_text`, ejemplo que
  falla o probabilidades que no suman 1; `NO_CHAMPION`; `REGISTRY_UNAVAILABLE`

### Implementation for User Story 2

- [X] T021 [US2] Implementar `../shoplab-ml-service/app/infrastructure/mlflow_loader.py` (research.md R2 y R5): versión
  con `get_model_version_by_alias`, carga de `models:/<nombre>/<N>` en un directorio temporal propio a tres o más niveles
  de la raíz y fuera de `sys.path`, las tres verificaciones de data-model.md, y `mask` tomado del código del modelo
- [X] T022 [US2] Implementar `../shoplab-ml-service/app/application/model_manager.py`: estados `SIN_MODELO` y `LISTO` de
  data-model.md, modelo activo sustituido por asignación, candado de carga e hilo de reintentos
- [X] T023 [US2] Añadir `/health/live` y `/health/ready` en `../shoplab-ml-service/app/api/routes.py` y arrancar y parar
  el gestor con el ciclo de vida en `../shoplab-ml-service/app/main.py`, usando el cargador de MLflow por defecto

**Checkpoint**: el servicio clasifica con el `champion` real.

---

## Phase 5: User Story 3 - Validación, errores tipados y contrato (Priority: P1)

**Goal**: rechazar entradas inválidas y publicar el contrato.

**Independent Test**: cada caso inválido da su código y campo; el contrato coincide con el servicio.

### Tests for User Story 3 ⚠️

- [X] T024 [P] [US3] `../shoplab-ml-service/tests/test_api_validation.py`, con los límites por dentro y por fuera: 4000 y
  4001 caracteres; 32 y 33 mensajes; 0 mensajes; vacío o solo espacios; `language` `es`, `pt`, omitido y `en`; campo
  desconocido; tipo erróneo; JSON mal formado; cuerpo de más de 1048576 bytes con y sin `Content-Length`; lote con un solo
  fallo se rechaza entero indicando posiciones; ninguna respuesta repite el texto enviado; solo signos o emojis se
  clasifica
- [X] T025 [P] [US3] `../shoplab-ml-service/tests/test_openapi_contract.py`: `openapi.json` igual al generado; rutas de
  contracts/http-api.md; `/metrics` ausente; enum de códigos igual al de `app/domain/errors.py`

### Implementation for User Story 3

- [X] T026 [US3] En `../shoplab-ml-service/app/api/schemas.py`: `extra="forbid"`, tipos estrictos, `text` no vacío y como
  máximo `ML_SERVICE_MAX_TEXT_LENGTH` (4000), `messages` de 1 a `ML_SERVICE_MAX_BATCH_SIZE` (32), `language` solo `es` o
  `pt`
- [X] T027 [US3] En `../shoplab-ml-service/app/api/errors.py`, traducir los errores de validación a `SLHD_ML_00001` con
  `detail` de posición, campo y motivo, sin la entrada; crear `../shoplab-ml-service/app/core/limits.py` (rechazo
  `SLHD_ML_00002` contando bytes antes de procesar) y registrarlo en `../shoplab-ml-service/app/main.py`
- [X] T028 [US3] Declarar respuestas, errores y ejemplos en `../shoplab-ml-service/app/api/routes.py`, crear
  `../shoplab-ml-service/app/openapi_export.py` y generar `../shoplab-ml-service/openapi.json`
- [X] T029 [US3] Crear `../shoplab-contracts/openapi/ml/v1/ml-api.yaml` (OpenAPI 3.1, errores `ApiErrorResponse`) fiel a
  `openapi.json`, añadir la generación de DTO y cliente en `../shoplab-contracts/generators/java/pom.xml` como la de
  `catalog` (y en `generators/npm` y `generators/python` si recorren los contratos por lista), la fila en
  `../shoplab-contracts/openapi/README.md`, y pasar `scripts/check-openapi-compatibility.sh` y la generación

**Checkpoint**: las tres historias P1 funcionan; LAB-121 puede escribir su adaptador.

---

## Phase 6: User Story 4 - Recargar sin reiniciar (Priority: P2)

**Goal**: `POST /admin/reload` cambia de versión sin cortar tráfico.

**Independent Test**: mover el alias, recargar y ver la versión nueva; forzar un fallo y ver la anterior.

### Tests for User Story 4 ⚠️

- [X] T030 [P] [US4] `../shoplab-ml-service/tests/test_api_reload.py`: `previousVersion`, `currentVersion`, `changed`;
  misma versión; vuelta a una anterior; fallo `502 SLHD_ML_00006` con motivo y modelo conservado; `401 SLHD_ML_00003` sin
  cabecera o con credencial errónea; `403 SLHD_ML_00004` sin credencial configurada; recargas simultáneas en serie;
  clasificaciones concurrentes durante la recarga sin fallos ni versiones mezcladas
- [X] T031 [P] [US4] `../shoplab-ml-service/tests/test_mlflow_loader_reload.py`: dos modelos locales con código de
  `intent_dataset` distinto; tras cargar el segundo se usa su código, el primero sigue prediciendo, y una carga fallida
  restaura `sys.modules` y `sys.path`

### Implementation for User Story 4

- [X] T032 [US4] En `../shoplab-ml-service/app/infrastructure/mlflow_loader.py`, aislar el código por versión
  (research.md R3): retirar `intent*` e `intent_dataset*` de `sys.modules` y el `code/` anterior de `sys.path`, restaurar
  si falla y borrar el directorio de la versión sustituida
- [X] T033 [US4] Añadir `reload()` en `../shoplab-ml-service/app/application/model_manager.py`, la credencial Bearer con
  comparación en tiempo constante en `../shoplab-ml-service/app/api/security.py` y `POST /admin/reload` en
  `../shoplab-ml-service/app/api/routes.py`; regenerar `../shoplab-ml-service/openapi.json`

**Checkpoint**: promover y recargar funciona sin reiniciar.

---

## Phase 7: User Story 5 - Métricas y registros (Priority: P2)

**Goal**: ver latencia, clases, confianza, errores y versión sin filtrar texto.

**Independent Test**: tras un lote conocido, las métricas coinciden con las respuestas.

### Tests for User Story 5 ⚠️

- [X] T034 [P] [US5] `../shoplab-ml-service/tests/test_metrics.py`: las seis métricas de
  contracts/configuration-observability.md con sus etiquetas; las rechazadas no cuentan como predicciones; `ml_model_info`
  solo marca la versión activa
- [X] T035 [P] [US5] `../shoplab-ml-service/tests/test_privacy.py`: enviar correo, teléfono, CPF e identificador de 32
  caracteres ficticios (también provocando un fallo del predictor y un error de validación) y comprobar que no aparecen,
  crudos ni enmascarados junto al texto, en registros, métricas ni respuestas; `X-Request-Id` y `traceId` presentes

### Implementation for User Story 5

- [X] T036 [US5] Crear `../shoplab-ml-service/app/core/metrics.py` y exponer `GET /metrics` fuera del esquema OpenAPI en
  `../shoplab-ml-service/app/api/routes.py`
- [X] T037 [US5] Registrar métricas y una línea de registro (`modelVersion`, `batchSize`, `durationMs`) en
  `../shoplab-ml-service/app/application/classify.py` a través de un puerto de observación, y cargas y recargas
  (`trigger`, `outcome`) en `../shoplab-ml-service/app/application/model_manager.py`

**Checkpoint**: el servicio es observable.

---

## Phase 8: User Story 6 - Entorno local y latencia (Priority: P2)

**Goal**: levantarlo junto a MLflow y medir p95.

**Independent Test**: seguir quickstart.md desde el stack apagado.

### Tests for User Story 6 ⚠️

- [X] T038 [US6] Ampliar `ml/tests/intent/tracking/test_compose_mlops.py`: sin perfil no hay `ml-service`; con `mlops`
  existe, publica solo `127.0.0.1:8086` → 8000, espera a `mlflow` sano, no está en la red `models` y su comprobación de
  salud usa `/health/live`

### Implementation for User Story 6

- [X] T039 [US6] Añadir `ml-service` al perfil `mlops` en `infra/docker-compose.yml` (`image:
  ${ML_SERVICE_IMAGE:-shoplab-ml-service:local}`, `build.context: ${ML_SERVICE_CONTEXT:-../../shoplab-ml-service}`,
  `MLFLOW_TRACKING_URI=http://mlflow:5000`, `ML_SERVICE_ADMIN_TOKEN` con marcador solo local) y actualizar la cabecera de
  perfiles del archivo
- [X] T040 [P] [US6] Documentar `ML_SERVICE_PORT`, `ML_SERVICE_IMAGE`, `ML_SERVICE_CONTEXT` y `ML_SERVICE_ADMIN_TOKEN` en
  `infra/.env.example`
- [X] T041 [P] [US6] Añadir el objetivo `ml-service` en `Makefile` (`--profile mlops up -d --wait --build ml-service`);
  `make mlops` no cambia
- [X] T042 [P] [US6] Crear `../shoplab-ml-service/loadtest/load_test.py` (research.md R10): calentamiento, 1000 peticiones
  de un mensaje, 10 concurrentes, p50/p95/p99, errores y equipo; código de salida 1 si p95 ≥ 50 ms o hay errores
- [X] T043 [US6] Ejecutar quickstart.md secciones 2 a 6 en local y anotar resultados, incluido el informe de carga, en
  `specs/LAB-120-intent-inference-service/validation.md`. Si p95 ≥ 50 ms, perfilar y corregir antes de seguir

**Checkpoint**: los criterios de aceptación de Jira están comprobados en local.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [X] T044 [P] Escribir `docs/adr/0039-servicio-de-inferencia-de-intencion.md` (repositorio propio, código y enmascarado
  que viajan en el modelo, recarga con un solo proceso, riesgo de ejecutar código del registro, qué cambia en LAB-123) y
  añadirlo a `docs/adr/README.md`
- [X] T045 [P] Enmendar `.specify/memory/constitution.md` (1.0.3 → 1.1.0): `ml/` no se importa como dependencia desde
  producción, pero sus paquetes viajan dentro del modelo registrado y los ejecuta `ml-service`; añadir el servicio a las
  restricciones técnicas, citando ADR-0039
- [X] T046 [P] Escribir `../shoplab-ml-service/README.md`: levantar, obtener un `champion`, clasificar, recargar, volver a
  una versión anterior, configuración, métricas, contrato y test de carga (FR-024)
- [X] T047 [P] Actualizar `ml/README.md`, `README.md` y `docs/mapa-servicios.md` con `ml-service`, su puerto y el flujo
  entrenar → promover → recargar
- [X] T048 Generar `specs/LAB-120-intent-inference-service/requests.http` según la regla del proyecto (un caso por
  requisito y escenario, límites por dentro y por fuera, `baseUrl = http://localhost:8086`, credencial como variable de
  relleno, bloque «Not covered here») y ejecutarlo contra el stack local
- [X] T049 Verificación final: `ruff check`, `ruff format --check` y `pytest` en `../shoplab-ml-service/` (≥ 80 %);
  `uv run ruff check .` y `uv run pytest` en `ml/`; construir la imagen y comprobar que corre sin root; revisar
  `git status` y el diff en los tres repositorios; confirmar que no se tocó el chat, el dataset ni la promoción (FR-025)
- [X] T050 Con confirmación del usuario: commits sin co-autores y a su nombre, push y PR en los tres repositorios
  (título `feat(...): [LAB-120] ...`); fusionar `shoplab-ml-service` y `shoplab-contracts` antes que este

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1**: T001 primero (puede cambiar dependencias y registro); T002 → T003 → T004, T005
- **Phase 2**: depende de la fase 1 y bloquea las historias; T006 → T008 → T012; T007 → T011
- **Historias**: US1 → US2 → US3 → US4 → US5 → US6
- **Phase 9**: al final

### User Story Dependencies

- **US1**: solo la base; se prueba con el modelo de prueba
- **US2**: la base; independiente de US1 salvo `routes.py` y `main.py`
- **US3**: US1 (esquemas y ruta)
- **US4**: US2 (gestor y cargador)
- **US5**: US1 y US2
- **US6**: US1 y US2 como mínimo; T043 necesita todas

### Within Each User Story

Pruebas en rojo → aplicación o infraestructura → API.

### Parallel Opportunities

- T004 y T005; T006, T007, T009, T010 y T013
- Las pruebas de cada historia entre sí (T014–T015, T018–T020, T024–T025, T030–T031, T034–T035)
- T040, T041 y T042; T044 a T047
- `routes.py`, `main.py` y `model_manager.py` se tocan en varias historias: no paralelizar esas tareas

---

## Parallel Example: User Story 2

```text
T018  tests/test_model_manager.py
T019  tests/test_api_health.py
T020  tests/test_mlflow_loader.py
```

---

## Implementation Strategy

### MVP First

Fases 1 y 2, y US1 + US2: el servicio clasifica con el `champion` real. US1 sola ya se puede demostrar con el modelo de
prueba. Parar y validar.

### Incremental Delivery

US3 (contrato: desbloquea LAB-121) → US4 (recarga) → US5 (métricas) → US6 (compose y latencia) → documentación y PR.

---

## Notes

- Verificar que cada prueba falla antes de implementar
- Commits solo cuando el usuario lo pida
- Ningún valor real de credencial en el código ni en las especificaciones
