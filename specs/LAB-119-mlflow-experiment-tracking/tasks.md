---

description: "Task list for LAB-119: experiment tracking and model registry with MLflow"
---

# Tasks: Experimentos y registro de modelos con MLflow (LAB-119)

**Input**: documentos de `specs/LAB-119-mlflow-experiment-tracking/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: obligatorias (spec FR-023, constitución IV). En cada historia se escriben primero y deben fallar antes de
implementar.

## Notas que valen para todas las tareas

- Las rutas son relativas a la raíz del repositorio. Los comandos `uv` se ejecutan desde `ml/`.
- `ml/intent/` son *wrappers* que amplían la ruta del paquete hacia `ml/src/intent/`. **El código nuevo va solo en
  `ml/src/intent/`**, y nunca se localiza el código fuente con `intent.__file__` (apunta al wrapper al ejecutar desde
  `ml/`).
- Las pruebas no tienen `__init__.py`: cada archivo de prueba necesita un nombre único en todo `ml/tests/`.
- Identificadores en inglés; mensajes al usuario y docstrings según el estilo del paquete; líneas de 121 como máximo.
- Solo `tracking/mlflow_adapter.py` y `tracking/pyfunc_model.py` importan `mlflow`.
- Ningún parámetro, etiqueta ni artefacto subido lleva rutas absolutas, nombre de usuario del sistema ni secretos.
- Mensaje de commit: `LAB-119 type(scope): description in english`. No se hace commit sin que el usuario lo pida.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: archivos distintos y sin depender de tareas pendientes de su fase
- **[USn]**: historia de usuario de spec.md

---

## Phase 1: Setup

- [X] T001 Añadir `mlflow==3.18.0` a `dependencies` en `ml/pyproject.toml`, regenerar `ml/uv.lock` con `uv lock`, y
  comprobar `uv sync && uv run ruff check . && uv run pytest`; anotar en `specs/LAB-119-mlflow-experiment-tracking/validation.md`
  (archivo nuevo) el resultado y el tiempo de la suite antes de tocar código
- [X] T002 [P] Crear `ml/src/intent/tracking/__init__.py` y `ml/src/intent/promotion/__init__.py` con un docstring de una
  línea y sin imports
- [X] T003 [P] Añadir a `ml/src/intent/errors.py`, heredando de `IntentClassifierError`: `TrackingUnavailableError`
  (servidor de seguimiento inaccesible o fallo al registrar; código de salida 3), `PromotionError` (promoción rechazada o
  mal configurada; código 2) y `PromotionLockedError(PromotionError)`
- [X] T004 [P] Añadir a `ml/src/intent/constants.py`: `EXPERIMENT_NAME = "intent-classifier"`,
  `REGISTERED_MODEL_NAME = "intent-classifier"`, `ALIAS_CHALLENGER = "challenger"`, `ALIAS_CHAMPION = "champion"`,
  `DEFAULT_TRACKING_URI = "http://localhost:5001"`, `TRACKING_URI_ENV = "MLFLOW_TRACKING_URI"`,
  `PREFLIGHT_TIMEOUT_SECONDS = 3.0`, `PROMOTION_LOCK_PATH = ARTIFACTS_DIR / ".promotion.lock"`
- [X] T005 [P] Añadir `ml/artifacts/intent/.promotion.lock` a `.gitignore`, bajo el bloque de LAB-118

---

## Phase 2: Foundational (bloquea las historias 2 a 5)

**Purpose**: un hash de dataset estable entre sistemas operativos y el puerto de seguimiento.

- [X] T006 Prueba en `ml/tests/intent/test_data.py`: `compute_dataset_sha256` devuelve el mismo valor para un archivo con
  CRLF y su copia con LF, cambia si cambia un solo carácter y lanza `ClassifierConfigurationError` si no existe; actualizar
  la aserción de `load_split_dataset` para usar la función nueva
- [X] T007 Implementar `compute_dataset_sha256(path)` en `ml/src/intent/data.py` (SHA-256 de los bytes con `\r\n`
  sustituido por `\n`) y usarla para el hash del **dataset** en `load_split_dataset`, `ml/src/intent/train.py` y
  `ml/src/intent/evaluate.py`. `compute_file_sha256` se mantiene sin cambios para el artefacto `.joblib` (research R7)
- [X] T008 Añadir a `.gitattributes` la línea `ml/data/intents/*.jsonl text eol=lf`. Comprobar con `git status` que no hay
  cambios sin confirmar en `ml/data/intents/`, refrescar la copia de trabajo de esos `.jsonl` desde el índice y verificar
  con `git ls-files --eol ml/data/intents/intents.jsonl` que queda `w/lf` y que su `sha256sum` empieza por `62a35958`.
  No regenerar los JSON versionados de `ml/artifacts/intent/`
- [X] T009 Crear `ml/src/intent/tracking/port.py` según `data-model.md`, sin importar `mlflow`: dataclasses congeladas
  `CodeVersion(commit, dirty)`, `VariantRecord` (campos de `VariantComparisonEntry` más `per_class_val`,
  `confusion_matrix_val` 5×5 en orden canónico, `param_grid`, `embedding_model_name: str | None`), `TrainingRecord`
  (`seed`, `cv_folds`, `dataset_sha256`, `code_version`, `split_counts`, `selected_variant`, `selection_reason`,
  `variants`, `metadata`, `artifact_path`, `artifact_sha256`), `RegistrationResult(run_id, version: int | None, note)`;
  `Protocol` `ExperimentTracker` con `start(seed, dataset_sha256, code_version) -> None`,
  `record(record: TrainingRecord) -> RegistrationResult`, `fail(reason: str) -> None`; y `NullTracker` que no hace nada y
  devuelve `RegistrationResult(run_id="", version=None, note="sin registro")`

**Checkpoint**: la suite existente sigue en verde.

---

## Phase 3: User Story 1 - Servidor de seguimiento local persistente (P1) 🎯 MVP

**Goal**: perfil `mlops` con MLflow, esquema `mlflow` en Postgres y artefactos en un MinIO propio.

**Independent Test**: levantar el perfil, crear una ejecución con parámetro, métrica y archivo, bajar y subir el stack y
verla intacta; el arranque por defecto no cambia.

Es también el **riesgo principal** del plan: el esquema y MinIO no se pudieron probar al planificar.

- [X] T010 [US1] Prueba `ml/tests/intent/tracking/test_compose_mlops.py` (se salta si no hay `docker`; usa
  `docker compose -f infra/docker-compose.yml [--profile mlops] config --format json`, como
  `infra/litellm/tests/test_compose_isolation.py`): sin perfil no existe ningún servicio `mlflow*`; con perfil existen
  `mlflow-db-init`, `mlflow-minio` y `mlflow`; `mlflow-minio` no publica puertos; `mlflow` publica solo en `127.0.0.1`
  (5001 → 5000); ninguno está en la red `models`
- [X] T011 [P] [US1] Crear `infra/postgres/mlflow-db-init.sh` siguiendo `infra/postgres/catalog-db-init.sh` (idempotente,
  `set -euo pipefail`, exige `MLFLOW_DB_PASSWORD`; entorno `PGHOST`, `PGUSER`, `PGPASSWORD`, `APP_DB`): crear el rol
  `mlflow` con LOGIN y contraseña, `GRANT CONNECT ON DATABASE` de `APP_DB`,
  `CREATE SCHEMA IF NOT EXISTS mlflow AUTHORIZATION mlflow` y
  `ALTER ROLE mlflow IN DATABASE <APP_DB> SET search_path = mlflow`; no conceder nada sobre otros esquemas
- [X] T012 [US1] Añadir a `infra/docker-compose.yml`, todos con `profiles: [mlops]` (ver `contracts/local-stack.md`):
  `mlflow-db-init` (imagen de `postgres`, `restart: "no"`, depende de `postgres` sano); `mlflow-minio`
  (`${MLFLOW_MINIO_IMAGE:-<el mismo digest por defecto de langfuse-minio en el compose>}`, crea `/data/mlflow` antes de
  `minio server`, sin `ports`, volumen `mlflow_minio_data`, healthcheck `mc ready local`); `mlflow`
  (`${MLFLOW_IMAGE:-ghcr.io/mlflow/mlflow:v3.18.0-full}`, `mlflow server --host 0.0.0.0 --port 5000
  --backend-store-uri postgresql://mlflow:…@postgres:5432/shoplab --serve-artifacts --artifacts-destination s3://mlflow
  --allowed-hosts` con `localhost:*`, `127.0.0.1:*`, `mlflow:5000`; variables `MLFLOW_S3_ENDPOINT_URL`,
  `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`; puerto `127.0.0.1:${MLFLOW_PORT:-5001}:5000`; healthcheck `GET /health`;
  `depends_on` `mlflow-db-init` completado y `mlflow-minio` sano). Contraseñas `${MLFLOW_DB_PASSWORD:-change-me-local-only}`
  y `${MLFLOW_S3_PASSWORD:-change-me-local-only}`. Actualizar el comentario de perfiles de la cabecera
- [X] T013 [P] [US1] Añadir a `infra/.env.example` un bloque «Perfil mlops (LAB-119)» con `MLFLOW_IMAGE`,
  `MLFLOW_MINIO_IMAGE`, `MLFLOW_PORT=5001`, `MLFLOW_DB_PASSWORD` y `MLFLOW_S3_PASSWORD` (`change-me-local-only`)
- [X] T014 [P] [US1] En `Makefile`: target `mlops` (`$(COMPOSE) --profile mlops up -d --wait mlflow`) con su línea en
  `help`; `down` pasa a `$(COMPOSE) --profile mlops down` (sin `-v`)
- [X] T015 [P] [US1] En `.github/workflows/ci.yml`, añadir al filtro `ml` las rutas `infra/docker-compose.yml` y
  `infra/postgres/mlflow-db-init.sh`
- [X] T016 [US1] Verificación real (necesita Docker en marcha; si no lo está, parar y pedírselo al usuario): levantar el
  perfil; ejecutar la consulta de `quickstart.md` §2 (las tablas de MLflow solo en `mlflow`); crear desde `ml/` una
  ejecución de prueba con parámetro, métrica y archivo y comprobar que el objeto está en el bucket `mlflow`; comprobar que
  `--allowed-hosts` se acepta. Si las migraciones caen fuera de `mlflow`, usar `?options=-csearch_path%3Dmlflow` en la URI
  (research R11). Anotar resultados en `validation.md` y quitar o corregir los «Por verificar» de `research.md`
- [X] T017 [US1] Verificar persistencia (`quickstart.md` §5): `make down` (o `docker compose --profile mlops down`),
  volver a levantar y confirmar que la ejecución y el archivo de T016 siguen; confirmar que `up` sin perfil no crea
  contenedores `mlflow*` y que `mlflow-db-init` funciona sobre el volumen `pgdata` ya existente. Anotar en `validation.md`

**Checkpoint**: interfaz en <http://localhost:5001> con datos que sobreviven a la bajada.

---

## Phase 4: User Story 2 - Registro automático de cada entrenamiento (P1)

**Goal**: `train` registra parámetros, métricas, matriz de confusión, commit y hash del dataset.

**Independent Test**: un `train` crea una ejecución con todo lo de `contracts/tracking.md`; con el servidor caído falla
antes de entrenar y `--no-tracking` funciona. Las pruebas corren sin servidor (SQLite temporal).

### Tests (primero)

- [X] T018 [US2] Crear `ml/tests/intent/tracking/conftest.py`: fixture de sesión que inicializa una vez una base SQLite de
  MLflow (plantilla ya migrada) y fixture por prueba que la copia a `tmp_path`, crea el experimento `intent-classifier`
  con `artifact_location` dentro de `tmp_path`, fija `MLFLOW_TRACKING_URI`, hace `monkeypatch.chdir(tmp_path)` y restablece
  la URI al terminar. No usar el almacén de archivos `./mlruns` (falla en MLflow 3.18, research R9)
- [X] T019 [P] [US2] Prueba `ml/tests/intent/tracking/test_code_version.py` sobre repositorios git temporales: `commit`
  son «40 caracteres hexadecimales o `unknown`»; `dirty` es «`true`, `false` o `unknown`; ignora
  `ml/artifacts/intent/*.json`»; fuera de un repositorio o sin `git` ambos son `unknown` sin lanzar
- [X] T020 [P] [US2] Prueba `ml/tests/intent/tracking/test_sanitize.py`: rutas absolutas dentro del repositorio pasan a
  relativas con `/`; las de fuera quedan reducidas al nombre del archivo; recorre dicts y listas anidados; las etiquetas
  neutras son `mlflow.user=developer` y `mlflow.source.name=intent.train`
- [X] T021 [P] [US2] Prueba `ml/tests/intent/tracking/test_variant_details.py`: `compare_and_select_variants` expone para
  las cuatro variantes precisión y recall de `val` por clase, matriz 5×5 en orden canónico y rejilla evaluada; el
  `to_dict()` de `VariantComparisonEntry` y las claves de `train_metadata.json` no cambian
- [X] T022 [US2] Prueba `ml/tests/intent/tracking/test_tracking_runs.py` (fixture de T018): tras `record`, hay una
  ejecución padre con los parámetros, etiquetas, métricas y artefactos de `contracts/tracking.md` y cuatro hijas;
  `shoplab.registration_complete=true` presente; `fail(reason)` deja la ejecución `FAILED` con `shoplab.failure_reason` y
  sin ninguna versión de modelo; si falla una subida a mitad de `record`, la ejecución no queda marcada completa y se
  lanza `TrackingUnavailableError`; ningún artefacto ni etiqueta contiene el directorio temporal ni el usuario del sistema
- [X] T023 [P] [US2] Prueba `ml/tests/intent/tracking/test_train_tracking_cli.py`: con `--tracking-uri` hacia un puerto
  local cerrado, `train` devuelve 3 sin escribir artefacto ni metadatos y el mensaje nombra
  `--profile mlops` y `--no-tracking`; con `--no-tracking` devuelve 0 y avisa por `stderr`; un `DataLeakageError` con
  seguimiento llama a `fail` y devuelve 1; el mismo dataset y semilla dan el mismo artefacto (mismas probabilidades,
  diferencia < 1e-9) con `NullTracker`, con registro y con fallo del registro

### Implementation

- [X] T024 [P] [US2] Implementar `ml/src/intent/tracking/code_version.py`: `read_code_version(repo_root) -> CodeVersion`
  con `git rev-parse HEAD` y `git status --porcelain` excluyendo `ml/artifacts/intent/*.json`; cualquier error → `unknown`
- [X] T025 [P] [US2] Implementar `ml/src/intent/tracking/sanitize.py`: `to_repo_relative(value, repo_root)`,
  `sanitize_payload(payload, repo_root)` y `neutral_tags()`
- [X] T026 [P] [US2] Implementar `ml/src/intent/tracking/plots.py`: dada una matriz 5×5 y las etiquetas canónicas, escribir
  `confusion_matrix_<split>.png` (matplotlib con backend `Agg`, filas = real, columnas = predicha) y `.json`
- [X] T027 [US2] En `ml/src/intent/models.py`, calcular en `_evaluate_variant_on_val` el detalle por clase y la matriz, y
  devolverlos con la rejilla en un campo nuevo con valor por defecto `val_details` de `VariantSelectionResult`, sin añadir
  campos a `VariantComparisonEntry`
- [X] T028 [US2] Implementar en `ml/src/intent/tracking/mlflow_adapter.py` la clase `MlflowExperimentTracker`
  (implementa `ExperimentTracker`) y `preflight(tracking_uri)`: para URIs http(s), `GET {uri}/health` con
  `PREFLIGHT_TIMEOUT_SECONDS` usando `urllib` (sin los reintentos de MLflow); fijar antes de importar `mlflow`
  `MLFLOW_DISABLE_AGENT_HINT=1` con `os.environ.setdefault`. `start` abre la ejecución padre `train-<…>` en el experimento
  `intent-classifier` con commit, `dirty`, hash y etiquetas neutras; `record` escribe parámetros, métricas, etiquetas y
  artefactos de padre e hijas exactamente como `contracts/tracking.md` (JSON saneados) y pone
  `shoplab.registration_complete=true` **al final**; `fail` marca `FAILED`. Toda excepción de MLflow o de red se traduce a
  `TrackingUnavailableError` y se intenta cerrar la ejecución como `FAILED`
- [X] T029 [US2] En `ml/src/intent/train.py`: `run_training(..., tracker: ExperimentTracker | None = None)` (por defecto
  `NullTracker`); leer `CodeVersion` y calcular el hash **antes** de escribir ningún archivo; `tracker.start` al inicio,
  `tracker.record` después de guardar artefacto y metadatos, `tracker.fail` y relanzar ante cualquier error. Para
  embeddings, `embedding_model_name` sale del `model_name` de la caché. En la CLI, opciones `--tracking-uri` (defecto:
  `MLFLOW_TRACKING_URI` o `DEFAULT_TRACKING_URI`) y `--no-tracking`; preflight antes de entrenar; importar el adaptador solo
  si hay seguimiento; códigos 0/1/2 de LAB-118 y 3 para `TrackingUnavailableError` (`contracts/cli.md`)
- [X] T030 [US2] Añadir `--no-tracking` a todas las llamadas a `train_main` en
  `ml/tests/intent/test_train_evaluate_cli.py` y ejecutar la suite completa

**Checkpoint**: con el perfil levantado, `uv run python -m intent.train` deja una ejecución completa.

---

## Phase 5: User Story 3 - Versión del modelo con firma y ejemplo (P1)

**Goal**: la variante ganadora queda como versión de `intent-classifier`, cargable en un proceso limpio, con alias
`challenger`.

**Independent Test**: tras un `train`, cargar `models:/intent-classifier/1` en un subproceso sin el repositorio en la ruta
y clasificar un mensaje en español y otro en portugués.

**Depende de**: US2.

### Tests (primero)

- [X] T031 [P] [US3] Prueba `ml/tests/intent/tracking/test_pyfunc_model.py`: la firma es entrada `text` (string,
  obligatorio) y salida `intent` (string) más `proba_politica`, `proba_producto`, `proba_pedido`, `proba_escalado`,
  `proba_charla` (double) que suman 1; las probabilidades igualan (±1e-9) a las del `joblib` local reordenadas desde
  `classes_`; carga y predice en un subproceso con `cwd` temporal sin `ml/src` en `PYTHONPATH`; rechaza texto vacío, nulo,
  tipo numérico y columna con otro nombre; ningún archivo del modelo descargado contiene el usuario del sistema ni la ruta
  del repositorio (research R3, R4, R5)
- [X] T032 [P] [US3] Prueba `ml/tests/intent/tracking/test_registration.py`: un `record` crea una sola versión enlazada al
  `run_id` padre, con las etiquetas `shoplab.dataset_sha256`, `shoplab.git_commit`, `shoplab.git_dirty`,
  `shoplab.artifact_sha256` y alias `challenger`; un segundo `record` crea la versión 2 y mueve `challenger`; con una
  ganadora `requires_external_service=True` no se crea versión y `RegistrationResult.note` lo explica; las variantes
  perdedoras nunca crean versión

### Implementation

- [X] T033 [US3] Implementar `ml/src/intent/tracking/pyfunc_model.py`: `IntentPyfuncModel(mlflow.pyfunc.PythonModel)` que
  en `load_context` carga con `joblib` el artefacto `pipeline` y en `predict` devuelve un `DataFrame` con `intent` y las
  cinco `proba_*` en orden canónico; más `build_signature()` y `INPUT_EXAMPLE`
  (`{"text": ["donde esta mi pedido [ID]"]}`)
- [X] T034 [US3] En `ml/src/intent/tracking/mlflow_adapter.py`, registrar el modelo dentro de `record`: copiar a un
  directorio temporal `intent_classifier.joblib` y los paquetes `intent` e `intent_dataset` desde `ml/src/` (localizado
  con `Path(__file__).resolve().parents[2]`, sin `__pycache__`); `chdir` ahí y restaurar en `finally`; llamar a
  `mlflow.pyfunc.log_model(name="model", python_model=IntentPyfuncModel(), …)` pasando una **instancia** y rutas
  relativas, con `code_paths=["intent", "intent_dataset"]`, firma, ejemplo, `registered_model_name="intent-classifier"` y
  `pip_requirements` con las versiones instaladas de `mlflow`, `scikit-learn`, `numpy`, `pandas`, `joblib`; poner las
  etiquetas de versión y el alias `challenger`; no registrar si la ganadora no es autocontenida
- [X] T035 [US3] En `ml/src/intent/train.py`, imprimir tras el resumen la versión registrada (o `note`) y el comando
  `python -m intent promote`

**Checkpoint**: `quickstart.md` §4 funciona usando la versión 1.

---

## Phase 6: User Story 4 - Promoción challenger → champion por regla en código (P1)

**Goal**: `python -m intent promote` evalúa en `test` y mueve `champion` solo si mejora.

**Independent Test**: registro vacío → `first`; mismo modelo → `not_promoted`; las demás ramas, con dobles.

**Depende de**: US3.

### Tests (primero)

- [X] T036 [P] [US4] Prueba `ml/tests/intent/promotion/test_promotion_rule.py`, una por cada fila de la tabla de
  `data-model.md`, en ese orden: (1) métrica o hash del candidato ausente o inválido → `rejected`; (2) sin `champion`,
  con historial y sin `bootstrap` → `rejected`; (3) sin `champion` → `first`; (4) el candidato ya es `champion` →
  `not_promoted`; (5) métrica o hash del `champion` ausente o inválido → `rejected`; (6) `test_dataset_sha256` distinto →
  `not_comparable`; (7) `candidate_f1 > champion_f1` → `promoted`; (8) empate o peor → `not_promoted`. Incluir NaN,
  infinito, fuera de [0, 1] y valores iguales tras redondear a 6 decimales
- [X] T037 [P] [US4] Prueba `ml/tests/intent/promotion/test_promotion_lock.py`: un segundo bloqueo simultáneo lanza
  `PromotionLockedError` con la ruta del archivo; se libera al salir, también con excepción
- [X] T038 [P] [US4] Prueba `ml/tests/intent/promotion/test_promotion_service.py` con un `ModelRegistry` y un evaluador
  falsos en memoria: solo `first` y `promoted` mueven el alias; toda decisión queda anotada; una versión ya evaluada sobre
  el mismo dataset no se reevalúa; candidata entrenada con otro hash de dataset → `rejected` sin evaluar `test`;
  `--reevaluate-champion` reevalúa y advierte del posible solape; `--bootstrap` permite designar; sin alias `challenger` ni
  `--version` → error claro; dos promociones seguidas nunca dejan dos `champion`
- [X] T039 [P] [US4] Prueba `ml/tests/intent/promotion/test_promotion_cli.py` (fixture SQLite de T018, trasladada si hace
  falta a `ml/tests/intent/conftest.py`): ciclo real `train` → `promote` (código 0, `first`) → `train` → `promote`
  (código 1, `not_promoted`, `champion` sigue en la versión 1); `shoplab.champion_history=true` en el modelo; borrar la
  versión champion y promover → código 2; servidor inaccesible → 3; `models:/intent-classifier@champion` predice

### Implementation

- [X] T040 [P] [US4] Implementar `ml/src/intent/promotion/rule.py`: `CandidateEvaluation(version: int,
  test_f1_macro: float | None, test_dataset_sha256: str | None)` («finito y en [0, 1]; redondeado a 6 decimales»),
  `PromotionDecision(outcome` en `first`/`promoted`/`not_promoted`/`not_comparable`/`rejected`, `reason` en español,
  `candidate_version`, `candidate_f1`, `champion_version`, `champion_f1`, `decided_at` ISO-8601 UTC`)` y la función pura
  `decide(candidate, champion, *, has_champion_history, bootstrap, now)` con la tabla de T036
- [X] T041 [P] [US4] Implementar `ml/src/intent/promotion/lock.py`: gestor de contexto sobre `PROMOTION_LOCK_PATH` con
  `os.open(O_CREAT | O_EXCL)`; el mensaje explica cómo borrar un bloqueo abandonado
- [X] T042 [US4] Añadir a `ml/src/intent/tracking/port.py` el `Protocol` `ModelRegistry`: `alias_version(alias)`,
  `version_info(version)` (etiquetas y `run_id`), `download_pipeline(version, dst)`, `record_evaluation(version, report,
  plot_paths)`, `set_champion(version)` (mueve el alias y pone `shoplab.champion_history=true` en el modelo),
  `has_champion_history()`, `record_decision(decision)`
- [X] T043 [US4] Implementar `MlflowModelRegistry` en `ml/src/intent/tracking/mlflow_adapter.py`: alias leídos de
  `get_registered_model(...).aliases` (sin depender del texto de las excepciones); `record_evaluation` guarda en la
  ejecución origen las métricas `test_*`, `eval_report.json` saneado y `confusion_matrix_test.*`, y en la versión
  `shoplab.test_f1_macro` y `shoplab.test_dataset_sha256`; `record_decision` pone las etiquetas
  `shoplab.promotion.*` y acumula `promotion_history.json`
- [X] T044 [US4] Implementar `ml/src/intent/promotion/service.py`: `promote(registry, *, dataset_path, version,
  reevaluate_champion, bootstrap)` dentro del bloqueo, según `research.md` R6 y R13: exigir que
  `shoplab.dataset_sha256` de la candidata coincida con el dataset actual; evaluar con `run_evaluation` de
  `intent.evaluate` sobre el `joblib` descargado y un informe temporal (sin cambiar la lógica de `evaluate`); llamar a
  `decide`; mover `champion` solo en `first`/`promoted`; anotar siempre
- [X] T045 [US4] Añadir el subcomando `promote` a `ml/src/intent/__main__.py` (y a su texto de ayuda) con `--version`,
  `--dataset`, `--tracking-uri`, `--reevaluate-champion`, `--bootstrap`, preflight y códigos de `contracts/cli.md`:
  0 `first`/`promoted`; 1 `not_promoted`/`not_comparable`; 2 `rejected` o configuración; 3 seguimiento no disponible
- [X] T046 [US4] Con el perfil levantado, ejecutar `quickstart.md` §3, §4 y §6 contra el servidor real y anotar versiones,
  decisiones y códigos de salida en `validation.md`

**Checkpoint**: MVP funcional completo (US1–US4).

---

## Phase 7: User Story 5 - Comparar variantes en la interfaz (P2)

**Goal**: las cuatro variantes comparables columna a columna.

**Independent Test**: seleccionar las cuatro hijas y usar «Compare»: mismas métricas, ordenables por `val_f1_macro`.

**Depende de**: US2.

- [X] T047 [US5] Prueba `ml/tests/intent/tracking/test_variant_comparison.py`: las cuatro hijas tienen **el mismo
  conjunto** de nombres de métricas, su nombre de ejecución es el de la variante, comparten commit y hash con la padre,
  llevan `shoplab.requires_external_service`, y `embedding_logreg` además `shoplab.embedding_model_name`. Corregir
  `ml/src/intent/tracking/mlflow_adapter.py` si algo falta
- [X] T048 [US5] Validación manual en la interfaz: vista de comparación de las cuatro variantes y filtro por
  `shoplab.dataset_sha256` y `shoplab.git_commit`; anotar en `validation.md` la consulta de filtro usada y que
  `embedding_logreg` se identifica como `bge-m3-deterministic-projection`

---

## Phase 8: User Story 6 - ADR (P3)

**Goal**: dejar escrita la decisión y la frontera con Langfuse.

**Independent Test**: el ADR sigue la plantilla, está en el índice y responde por qué MLflow, qué se descartó y qué se
mira en cada herramienta.

- [X] T049 [P] [US6] Escribir `docs/adr/0036-mlflow-experimentos-y-registro-de-modelos.md` desde
  `docs/adr/0000-plantilla.md`, en español: contexto; decisión (MLflow 3.18, esquema `mlflow`, MinIO propio, proxy de
  artefactos, `pyfunc`); alternativas (Weights & Biases, DVC con archivos, tabla propia, reutilizar el MinIO de Langfuse);
  frontera con Langfuse (ADR-0022 y ADR-0027: trazas de LLM y prompts) frente a entrenamiento y modelos clásicos; uso
  decisorio de `test` solo en `promote`; carga de modelos por pickle ejecuta código; bloqueo solo local; riesgo de solape
  al reevaluar; almacén adicional respecto a ADR-0002; qué cambiaría en el clúster (autenticación, copias, bloqueo)
- [X] T050 [US6] Añadir la fila 0036 al índice de `docs/adr/README.md`

---

## Phase 9: Polish & Cross-Cutting

- [X] T051 [P] Documentar en `ml/README.md` una sección «Experimentos y registro de modelos (LAB-119)»: levantar el
  perfil, interfaz, `train` con y sin `--no-tracking`, `promote` y sus códigos, cargar el `champion`, variables, reinicio
  desde cero (`contracts/local-stack.md`); actualizar «Comandos de ejecución» de LAB-118, la estructura y la nota del hash
  del dataset (en Windows cambia a `62a35958…`; los JSON versionados muestran el anterior)
- [X] T052 [P] Actualizar la fila `ml/` de `README.md` con el enlace a la sección nueva y mencionar el perfil `mlops` donde
  se listan los perfiles
- [X] T053 Desde `ml/`: `uv run ruff check . && uv run pytest` sin contenedores; cobertura ≥ 80 % y `uv sync --frozen`
  correcto; comprobar además que `docker compose -f infra/docker-compose.yml config -q` pasa y que las pruebas de
  `infra/litellm/tests` siguen en verde. Anotar el tiempo de la suite frente al de T001
- [X] T054 Revisión de datos personales y secretos (`quickstart.md` §7) en etiquetas, `MLmodel`, `train_metadata.json`,
  `eval_report.json` y logs de `mlflow`; anotar en `validation.md`
- [X] T055 Recorrer `quickstart.md` completo desde un stack bajado, cronometrar el arranque (SC-001 < 5 min) y completar
  `validation.md` con el estado de SC-001 a SC-010, marcando lo no verificado
- [X] T056 Revisar `git status` y `git diff`: descartar cambios generados por las ejecuciones en
  `ml/artifacts/intent/` y cualquier archivo temporal

No se genera `requests.http`: la historia no añade ni cambia endpoints HTTP propios.

---

## Dependencies & Execution Order

```text
Setup (T001–T005)
  ├─> US1 (T010–T017)                    independiente de Foundational
  ├─> US6 (T049–T050)                    independiente
  └─> Foundational (T006–T009)
        └─> US2 (T018–T030)
              ├─> US3 (T031–T035) ─> US4 (T036–T046)
              └─> US5 (T047–T048)
Polish (T051–T056) al final
```

- US2 a US5 se prueban sin servidor; T046 y T048 sí necesitan US1.
- `tracking/mlflow_adapter.py` lo tocan T028, T034, T043 y T047: en ese orden, nunca en paralelo.
- `train.py` lo tocan T007, T029 y T035; `port.py`, T009 y T042.

## Parallel Examples

```text
Setup:  T002, T003, T004, T005
US1:    T011, T013, T014, T015  (T012 después de T011)
US2:    T019, T020, T021, T023  y luego  T024, T025, T026
US3:    T031, T032
US4:    T036, T037, T038, T039  y luego  T040, T041
Polish: T051, T052
```

## Implementation Strategy

1. **Primero el riesgo**: Setup y US1. Si T016 no consigue el esquema `mlflow` o los artefactos en MinIO, se ajusta el
   diseño antes de escribir código de Python.
2. **Incremento 1** (MVP de arranque): US1, un servidor persistente en el que mirar.
3. **Incremento 2**: Foundational + US2, cada entrenamiento queda registrado.
4. **Incremento 3**: US3 + US4, el registro gobierna qué modelo está en uso. **Con esto se cumplen los criterios P1.**
5. **Cierre**: US5, US6 y Polish; los criterios de la historia exigen las tres antes de darla por terminada.
