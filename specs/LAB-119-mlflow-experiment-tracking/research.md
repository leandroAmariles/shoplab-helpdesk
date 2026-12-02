# Research: Experimentos y registro de modelos con MLflow (LAB-119)

Comprobaciones hechas el 2026-12-02 en un entorno temporal fuera del repositorio con MLflow 3.18.0, scikit-learn 1.9.1,
numpy 2.5.5, pandas 3.1.1 y Python 3.12, sobre el artefacto versionado de LAB-118. Se usó un almacén SQLite y un servidor
`mlflow server` local con artefactos por proxy. Docker estaba apagado al planificar; lo que dependía de él se verificó al
implementar (ver «Verificado» en R2, R10 y R11, y `validation.md`).

## R1. Versión de MLflow

- **Decisión**: MLflow `3.18.0` fijado de forma exacta en `ml/pyproject.toml` y en la imagen del servidor.
- **Razón**: es la última publicada en PyPI y existe `ghcr.io/mlflow/mlflow:v3.18.0-full`. Cliente y servidor iguales
  evitan incompatibilidades de esquema.
- **Alternativas**: `mlflow-skinny` en el cliente (descartada: las pruebas necesitan un almacén SQLite, que exige
  SQLAlchemy y Alembic).

## R2. Imagen del servidor

- **Decisión**: `ghcr.io/mlflow/mlflow:v3.18.0-full`.
- **Razón**: su `Dockerfile.full` instala los extras `db` (driver de Postgres) y `extras` (boto3). La imagen base solo
  instala `mlflow`.
- **Alternativas**: `Dockerfile` propio sobre la imagen base (más ligera, pero añade un build y algo que mantener).
- **Verificado**: la imagen ocupa 2,02 GB y el healthcheck funciona con `python` + `urllib`. El servidor arranca por
  defecto ejecutores de trabajos de GenAI que lo llevan a 2,2 GiB; con `MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false` queda
  en unos 670 MiB. También se desactiva la telemetría (`MLFLOW_DISABLE_TELEMETRY=true`).

## R3. Formato del modelo registrado

- **Decisión**: modelo `pyfunc` propio (`intent.tracking.pyfunc_model`) pasado como **instancia**, que carga el `joblib`
  de LAB-118 como artefacto y devuelve `intent` más cinco columnas `proba_<clase>` en orden canónico. El código de
  `intent` e `intent_dataset` viaja en `code_paths`, copiado a un directorio temporal sin `__pycache__`.
- **Evidencia**:
  - `mlflow.sklearn.log_model` **falla**: MLflow 3.18 serializa con skops y rechaza `intent.preprocess.TextPreprocessor`
    como tipo no confiable.
  - El `pyfunc` carga en un proceso limpio sin el repositorio en `sys.path` y da las mismas probabilidades que el
    pipeline local.
- **Alternativas**:
  - `sklearn` con `skops_trusted_types`: solo expone una función de predicción (no etiqueta y probabilidades) y las
    columnas salen en orden alfabético (`classes_`).
  - `pyfunc` «models-from-code» (ruta a un `.py`): `MLmodel` guarda `model_code_path` como ruta absoluta, con el nombre
    de usuario del sistema. Viola FR-022.
- **Consecuencia**: el modelo usa pickle (cloudpickle y joblib): cargarlo ejecuta código. Aceptable con un registro local
  y propio; queda escrito en el ADR.

## R4. Datos personales que MLflow registra solo

- **Evidencia**: por defecto añade `mlflow.user` (usuario del sistema) y `mlflow.source.name` (ruta del script);
  `MLmodel` guarda las rutas de origen de los artefactos; `train_metadata.json` contiene `dataset_path` y
  `artifact_path` absolutos con el nombre de usuario.
- **Decisión**: fijar las etiquetas `mlflow.user=developer` y `mlflow.source.name=intent.train`; llamar a `log_model`
  desde el directorio temporal con rutas relativas; convertir a rutas relativas al repositorio todo JSON antes de subirlo.
- **Verificado**: con instancia y rutas relativas, ningún archivo del modelo contiene el nombre de usuario.
- **Aparte (fuera de alcance)**: los `train_metadata.json` y `eval_report.json` ya versionados contienen esas rutas.

## R5. Firma y validación de entradas

- **Decisión**: firma explícita (`text: string` → `intent: string`, cinco `proba_*: double`) y ejemplo de entrada
  sintético con marca `[ID]`.
- **Evidencia**: se rechazan columna entera, columna con otro nombre y lista suelta (firma); texto vacío y nulo
  (`EmptyTextError` del preprocesado). Una columna **sobrante** se ignora con un aviso, no se rechaza; se acepta como
  «señalada de forma explícita» (FR-014).

## R6. Alias y estado del registro

- **Evidencia**: `set_registered_model_alias` mueve el alias en una sola operación (nunca dos versiones). Pedir un alias
  inexistente lanza `MlflowException` con `INVALID_PARAMETER_VALUE`. Al borrar la versión con el alias, el alias
  desaparece.
- **Decisión**: como MLflow no conserva un alias roto, el estado incoherente del caso borde se detecta así: no hay
  `champion` pero el modelo registrado tiene la etiqueta `shoplab.champion_history=true` (se pone al asignar `champion`).
  Va en el modelo y no en la versión porque las etiquetas de una versión desaparecen al borrarla. En ese caso se rechaza
  y se exige `--bootstrap`.
- **Concurrencia**: MLflow no ofrece «comparar y cambiar» sobre un alias. **Decisión**: archivo de bloqueo local
  (`O_CREAT|O_EXCL`) alrededor de leer, decidir y mover el alias.
- **Límite**: solo protege promociones lanzadas desde la misma copia del repositorio. Suficiente para el alcance local;
  si la promoción pasa a CI (LAB-122) habrá que revisarlo.

## R7. Hash del dataset

- **Evidencia**: con `core.autocrlf=true`, `intents.jsonl` en disco (CRLF) da `3f9c7df3…` (el valor del manifiesto de
  LAB-118) y el contenido de git (LF) da `62a35958…`. El mismo dataset tiene dos hashes según el sistema operativo.
- **Decisión**: el hash del dataset se calcula sobre los bytes con CRLF normalizado a LF, y `.gitattributes` fija
  `ml/data/intents/*.jsonl text eol=lf`.
- **Consecuencia**: en Windows el valor pasa a ser `62a35958…`; los informes versionados de LAB-118 muestran el anterior
  hasta que se regeneren. El hash del artefacto `.joblib` no cambia (sigue siendo binario).
- **Alternativa**: solo `.gitattributes` (descartada: una copia ya existente o un ZIP seguirían dando otro hash).

## R8. Versión del código

- **Decisión**: `git rev-parse HEAD` y `git status --porcelain` **antes** de entrenar, excluyendo
  `ml/artifacts/intent/*.json` del cálculo de «sucio». Sin git: `unknown`.
- **Razón**: `train.py` reescribe `train_metadata.json`, que está versionado; sin la exclusión, toda ejecución posterior
  a la primera saldría «sucia» sin cambios de código.

## R9. Pruebas sin servidor

- **Evidencia**: el almacén de archivos (`./mlruns`) está en mantenimiento y lanza excepción en 3.18.
- **Decisión**: las pruebas del adaptador usan SQLite en `tmp_path` (plantilla migrada una vez por sesión para no repetir
  las migraciones). La regla de promoción es una función pura y se prueba sin MLflow.

## R10. Servidor: acceso, cabecera `Host` y artefactos

- **Decisión**: el servidor hace de proxy de artefactos (`--serve-artifacts --artifacts-destination s3://mlflow`). El
  cliente solo habla HTTP con MLflow: no necesita credenciales S3 ni boto3, y MinIO no publica puertos.
- **Puerto**: `127.0.0.1:5001` en el host (la interfaz no tiene autenticación; 5000 choca con AirPlay en macOS).
- **Evidencia**: el middleware de MLflow responde 403 a `Host: mlflow:5000` y 200 a `Host: localhost:5001`.
- **Decisión**: declarar `--allowed-hosts` con `localhost:*`, `127.0.0.1:*` y `mlflow:5000` (para LAB-120).
- **Preflight**: `GET /health` con tiempo límite corto; contra un puerto cerrado falla en ~2 s. No se usan los
  reintentos del cliente de MLflow para detectarlo.
- **Verificado**: `--allowed-hosts` acepta la lista separada por comas (otra cabecera `Host` recibe 403) y los artefactos
  llegan a MinIO por el proxy.

## R11. Postgres: esquema `mlflow`

- **Decisión**: servicio de un solo disparo `mlflow-db-init` (mismo patrón que `catalog-db-init.sh`): rol `mlflow`,
  `CREATE SCHEMA IF NOT EXISTS mlflow AUTHORIZATION mlflow` en la base `shoplab`,
  `ALTER ROLE mlflow IN DATABASE shoplab SET search_path = mlflow`. Sin permisos sobre otros esquemas.
- **Razón**: la historia pide el esquema `mlflow`; el script funciona sobre un volumen existente (FR-002), cosa que
  `postgres/init` no hace.
- **Alternativa**: base de datos propia (patrón de los servicios), descartada porque contradice el criterio de la historia.
- **Verificado**: las 71 tablas, incluidas las de Alembic, se crean dentro de `mlflow` solo con el `search_path` del rol;
  no hizo falta `?options=` en la URI.

## R12. Almacenamiento de objetos

- **Decisión**: `mlflow-minio` propio en el perfil `mlops`, con la misma imagen fijada por digest que `langfuse-minio`.
- **Razón**: reutilizar el de Langfuse acopla perfiles, credenciales y volúmenes (spec, Assumptions).

## R13. Dónde se evalúa `test` y se promueve

- **Decisión**: comando separado `python -m intent promote`. Descarga el `joblib` de la versión candidata, lo evalúa con
  `run_evaluation` (LAB-118, sin cambios de lógica), guarda las métricas en su ejecución y aplica la regla.
- **Razón**: `train` sigue sin leer `test`; se evalúa exactamente lo registrado, no un archivo local que pudo cambiar; y
  cada versión se evalúa una sola vez (si ya tiene métrica, se reutiliza).
- **Alternativas**: promover dentro de `train` (rompe FR-021); engancharlo a `evaluate.py` (evalúa un archivo local sin
  garantía de que corresponda a la versión).

## R14. Variante de embeddings

- **Evidencia**: `EmbeddingTransformer` depende de `cache_path`, un archivo local, y con `offline_only` falla ante
  cualquier texto nuevo. Además, la caché versionada es `bge-m3-deterministic-projection` (256 dimensiones, proyección
  por *hashing*), **no** vectores reales de `bge-m3`.
- **Decisión**: solo las variantes autocontenidas generan versión. Si ganara `embedding_logreg`, se registran las
  ejecuciones, no se crea versión y el comando lo dice. Cada ejecución de esa variante registra `embedding_model_name`
  para que la comparación no se lea como «embeddings de retrieval» reales.
- **Aparte (LAB-118, fuera de alcance)**: la comparación 0,59 frente a 0,84 no mide los embeddings de retrieval. Conviene
  una historia o corrección que regenere la caché contra el gateway.
