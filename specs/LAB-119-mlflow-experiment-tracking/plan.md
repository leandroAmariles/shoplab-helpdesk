# Implementation Plan: Experimentos y registro de modelos con MLflow

**Branch**: `feature/LAB-119-mlflow-experiment-tracking` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/LAB-119-mlflow-experiment-tracking/spec.md`

## Summary

Añadir al `docker compose` local un perfil `mlops` con MLflow 3.18.0 (metadatos en el esquema `mlflow` de Postgres,
artefactos en un MinIO propio, servidos por proxy). `intent.train` registra cada entrenamiento detrás de un puerto
`ExperimentTracker`: una ejecución padre con cuatro ejecuciones hijas (una por variante) y, para la variante ganadora
autocontenida, una versión `pyfunc` de `intent-classifier` con firma, ejemplo de entrada y alias `challenger`. Un comando
nuevo, `python -m intent promote`, evalúa esa versión en `test` y aplica una regla pura para mover el alias `champion`.
Las decisiones y su evidencia están en [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12 (proyecto `ml/`, `requires-python >= 3.12`, `uv`)

**Primary Dependencies**: `mlflow==3.18.0` (nueva), `scikit-learn`, `joblib`, `matplotlib` (ya presentes)

**Storage**: Postgres 16 del stack, base `shoplab`, esquema `mlflow`; MinIO propio (`mlflow-minio`, bucket `mlflow`)

**Testing**: `pytest` + `pytest-cov` (≥ 80 %), SQLite temporal para el adaptador; `ruff`

**Target Platform**: desarrollo local con Docker Compose (Windows, Linux, macOS); CI de GitHub Actions sin servidor

**Project Type**: CLI de ML (`ml/`) + infraestructura local

**Performance Goals**: preflight del servidor en pocos segundos; el registro no cambia el resultado del entrenamiento

**Constraints**: arranque por defecto sin cambios; interfaz solo en `127.0.0.1`; nada de datos personales ni secretos en
lo registrado; CI sin red a servicios

**Scale/Scope**: un desarrollador, un experimento, un modelo registrado, decenas de ejecuciones

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio / restricción | Estado | Cómo se cumple |
|---|---|---|
| I. Monolito modular primero | N/A | No toca servicios de negocio |
| II. Hexagonal y pureza del dominio | Cumple | La regla de promoción es pura; MLflow queda tras los puertos `ExperimentTracker` y `ModelRegistry` |
| III. Identificadores en inglés, errores tipados | Cumple | Errores nuevos en `intent/errors.py`; mensajes en español |
| IV. Pruebas primero y cobertura | Cumple | Cada rama de la regla y cada adaptador con prueba antes o junto al código; ≥ 80 % |
| V. Evaluación del RAG | N/A | Sin cambios de prompts, troceado, embeddings ni recuperación |
| VI. Observabilidad y manejo seguro | Cumple | Credenciales por entorno; etiquetas y rutas saneadas (R4); sin datos reales |
| VII. Simplicidad y decisiones documentadas | Cumple con justificación | ADR-0036; almacén de objetos adicional justificado abajo |
| `ml/` solo lectura sobre la base | Cumple | `ml/` solo habla HTTP con MLflow; el único que escribe en el esquema es el servidor |
| Arranque con un solo `docker compose up` | Cumple | MLflow va en el perfil `mlops`; el arranque por defecto no cambia |

**Re-check tras el diseño**: sin violaciones nuevas. El diseño no añade servicios HTTP propios, así que no procede
`requests.http`.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-119-mlflow-experiment-tracking/
├── spec.md
├── plan.md              # Este archivo
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── cli.md           # Comandos, opciones y códigos de salida
│   ├── tracking.md      # Qué se registra, firma del modelo y alias
│   └── local-stack.md   # Perfil mlops del compose
└── tasks.md             # Lo genera /speckit-tasks
```

### Source Code (repository root)

```text
ml/
├── pyproject.toml                  # + mlflow==3.18.0 (y uv.lock)
├── src/intent/
│   ├── train.py                    # captura git, preflight, tracker; opciones nuevas
│   ├── models.py                   # detalle de val por variante (por clase, matriz) sin cambiar train_metadata.json
│   ├── data.py                     # compute_dataset_sha256 (LF normalizado)
│   ├── evaluate.py                 # usa el hash normalizado
│   ├── constants.py, errors.py
│   ├── __main__.py                 # subcomando promote
│   ├── tracking/
│   │   ├── port.py                 # ExperimentTracker, ModelRegistry, NullTracker, registros
│   │   ├── code_version.py         # commit y estado del árbol
│   │   ├── sanitize.py             # rutas relativas y etiquetas neutras
│   │   ├── plots.py                # matriz de confusión (PNG y JSON)
│   │   ├── pyfunc_model.py         # envoltorio del modelo registrado
│   │   └── mlflow_adapter.py       # único módulo que importa el cliente de MLflow
│   └── promotion/
│       ├── rule.py                 # función pura decide(...)
│       ├── service.py              # evaluar, decidir, mover alias, anotar
│       └── lock.py                 # bloqueo local
├── tests/intent/
│   ├── tracking/                   # adaptador (SQLite), saneado, git, firma, preflight, compose
│   └── promotion/                  # regla, servicio, bloqueo
└── README.md

infra/
├── docker-compose.yml              # perfil mlops: mlflow-db-init, mlflow-minio, mlflow
└── postgres/mlflow-db-init.sh

Makefile                            # target mlops; down incluye --profile mlops
.gitattributes                      # ml/data/intents/*.jsonl text eol=lf
.gitignore                          # archivo de bloqueo de promoción
.github/workflows/ci.yml            # el filtro `ml` incluye el compose y mlflow-db-init.sh
docs/adr/0036-mlflow-experimentos-y-registro-de-modelos.md
docs/adr/README.md
```

**Structure Decision**: se amplía el paquete `intent` de LAB-118 con dos subpaquetes (`tracking`, `promotion`). Solo
`mlflow_adapter.py` y `pyfunc_model.py` dependen de MLflow, de modo que `train` y la regla se prueban con dobles.

## Orden de implementación

1. **Riesgo primero**: `mlflow-db-init`, MinIO y servidor en el compose; comprobar que las tablas caen en el esquema
   `mlflow` y que un artefacto llega a MinIO (R2, R10, R11).
2. Hash normalizado y `.gitattributes` (R7).
3. Regla de promoción pura con sus pruebas.
4. Puerto, saneado, versión del código y adaptador; registro desde `train`.
5. Modelo `pyfunc`, versión, alias `challenger`.
6. `promote` con bloqueo y auditoría.
7. ADR, README, CI y validación de [quickstart.md](quickstart.md).

## Riesgos

| Riesgo | Mitigación |
|---|---|
| Esquema `mlflow` no verificado (Docker apagado al planificar) | Paso 1; alternativa en R11 |
| Los usos actuales de `python -m intent.train` fallan sin servidor | `--no-tracking`; actualizar pruebas de LAB-118 y README |
| `mlflow` completo engorda `ml/uv.lock` y la CI | Se mide en el PR; alternativa: grupo de dependencias aparte |
| Reevaluar un `champion` antiguo sobre un `test` nuevo puede incluir textos que vio al entrenar | `promote` lo advierte; queda en el ADR |

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Almacén de objetos además de Postgres (la constitución fija Postgres como almacén único hasta F5) | Lo exige el criterio de aceptación («artefactos en MinIO/S3 local») | Artefactos en disco o en Postgres incumplen la historia; es local y opcional |
| Segundo MinIO en el compose | Ciclo de vida independiente del perfil `llmops` | Compartirlo obliga a levantar parte de Langfuse y mezcla credenciales y volúmenes |
