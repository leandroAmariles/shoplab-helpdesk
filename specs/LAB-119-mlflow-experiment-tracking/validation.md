# Validación de LAB-119

## T001 — Línea base (2026-12-02)

| Momento | Pruebas | Cobertura | Tiempo |
|---|---|---|---|
| Antes de tocar `ml/` | 498 en verde | 95,58 % | 61 s |
| Con `mlflow==3.18.0` en `uv.lock` | 498 en verde | 95,58 % | 57 s |

`ruff check .` sin avisos en ambos casos.

Añadir MLflow mete 67 paquetes en `ml/uv.lock` y **baja `python-dateutil` de 4.0.0 a 2.9.0.post0**: `graphene`
(dependencia de MLflow) exige `<3`. pandas y matplotlib lo admiten.

## Hallazgo: la cobertura de `ml/` no medía `src/intent`

Con la configuración actual (`--cov=intent`), `pytest-cov` mide los *wrappers* de `ml/intent/` y no el código de
`ml/src/intent/` (viene de LAB-118): el total no cambia al añadir módulos. Medido con `--cov=src/intent`, el conjunto
está en el 94 % (542 pruebas, tras US2). La configuración no se ha cambiado en esta historia.

## T016 y T017 — Servidor local (2026-12-02)

Probado en un proyecto de Compose aislado (`-p lab119`, volúmenes propios, `--env-file` vacío y `POSTGRES_PORT=55432`),
sin tocar los contenedores ni los datos del proyecto `shoplab`.

| Comprobación | Resultado |
|---|---|
| `--profile mlops up -d --wait mlflow` sobre un `pgdata` ya existente | correcto en 23 s (imágenes ya descargadas) |
| Tablas de MLflow | 71, todas en el esquema `mlflow` (basta el `search_path` del rol) |
| Rol `mlflow` sobre un esquema ajeno y `public` | sin `USAGE`, sin `SELECT`, sin `CREATE` |
| `mlflow-db-init` repetido | idempotente |
| Parámetro, métrica y archivo | guardados; el objeto está en el bucket `mlflow` de MinIO |
| Cabecera `Host` | `localhost:5001` y `mlflow:5000` → 200; otra → 403 |
| `down` y `up` | la ejecución y el archivo siguen |
| `up` sin perfil | ningún contenedor `mlflow*` |

**T046 — ciclo real** (mismo servidor, dataset `62a35958…`):

| Paso | Resultado |
|---|---|
| `train` (≈ 76 s) | padre y 4 hijas, versión 1 como `challenger` |
| `promote` | `first`, código 0, F1 macro en test 0,878818 |
| `train` y `promote` | versión 2; `not_promoted` (empate), código 1; `champion` sigue en la 1 |
| Cargar `models:/intent-classifier@champion` | intención y cinco probabilidades que suman 1 |
| `down` y `up` | versiones y alias intactos |
| `train` y `promote` con `mlflow` detenido | código 3, sin escribir `train_metadata.json` |
| `train --no-tracking` | código 0 con aviso |

Dos fallos que solo aparecieron con el servidor real, ya corregidos y con prueba de regresión:

1. `promote` no arrancaba desde `ml/`: `intent.evaluate` resuelve al *wrapper* de `ml/intent/`, que solo exportaba
   `main`.
2. MLflow etiqueta el modelo con la URL del remoto git (incluye el nombre de la cuenta). Ahora se borran las etiquetas
   `mlflow.source.git.*` del modelo; el commit queda en las etiquetas `shoplab.*`.

**Repetido desde cero con el código final** (volúmenes borrados, imágenes ya descargadas): arranque en 18 s, mismos
códigos de salida, persistencia tras reiniciar y 122 archivos descargados del servidor sin usuario ni rutas locales; las
etiquetas del modelo ya no incluyen las de git. Los registros de `mlflow`, `mlflow-db-init` y `mlflow-minio` no muestran
las contraseñas, y los de `mlflow` y `mlflow-db-init` tampoco el nombre de usuario. La receta de reinicio de
`ml/README.md` se ejecutó y deja el registro vacío.

## Comprobaciones finales (T053)

| Comprobación | Resultado |
|---|---|
| `uv sync --frozen`, `ruff check .` | correctos |
| `pytest` en Windows, sin contenedores | 594 en verde; 192 s (antes 498 en 61 s) |
| `pytest` en Linux (contenedor, usuario `runner`) | 588 en verde, 6 omitidas (las de compose: sin Docker dentro) |
| Cobertura configurada / medida sobre `src/intent` | 95,53 % / 94 % del total con `--cov=src/intent` |
| `docker compose config` con y sin `mlops` | correcto |
| `infra/litellm` | 81 en verde |
| Trivy (`HIGH,CRITICAL`, con parche) sobre el nuevo `ml/uv.lock` | sin hallazgos |

## Criterios de éxito

| SC | Estado | Cómo |
|---|---|---|
| SC-001 arranque < 5 min | Parcial | 18 s con imágenes descargadas; la primera descarga (≈ 2 GB) no se cronometró |
| SC-002 cada `train` registra todo | Verificado | pruebas y servidor real |
| SC-003 persistencia | Verificado | `down` y `up` |
| SC-004 mismo modelo con, sin y con fallo de registro | Verificado | prueba (diferencia < 1e-9) |
| SC-005 regla de promoción | Verificado | pruebas de todas las ramas; en el servidor real solo `first` y empate |
| SC-006 versiones cargables | Verificado | proceso limpio y servidor real |
| SC-007 comparar variantes en la interfaz | Verificado | API (4 hijas, mismas métricas, filtrables) y revisión manual en la interfaz |
| SC-008 arranque por defecto sin cambios | Verificado | sin perfil no hay servicios `mlflow*` |
| SC-009 CI sin servidor | **Pendiente de CI** | en local, Windows y Linux, sin servidor; falta ver la CI del PR |
| SC-010 el ADR responde las tres preguntas | **Pendiente de revisor** | ADR-0036 escrito |

## T048 — comparación de variantes (2026-12-02)

Repetido con el servidor real (`make mlops` y un `train`, versión 1, dataset `62a35958…`, commit `5b194a0`). La
consulta de filtro devuelve las **cuatro** hijas, y todas tienen el mismo conjunto de 18 métricas (comprobado por API,
que es lo que lee la vista *Compare*):

| Variante | `val_f1_macro` | `requires_external_service` | `embedding_model_name` |
|---|---|---|---|
| `tfidf_logreg` | 0,8447 | false | — |
| `tfidf_linearsvc` | 0,8246 | false | — |
| `embedding_logreg` | 0,5859 | true | `bge-m3-deterministic-projection` |
| `dummy_majority` | 0,0886 | false | — |

**Revisión en la interfaz** (2026-12-02): la vista *Compare* de las cuatro hijas y el filtro en
<http://localhost:5001> fueron revisados a mano por el autor y dieron el resultado esperado. Pasos seguidos:


Con `make mlops` y un `train`: abrir el experimento `intent-classifier`, seleccionar las cuatro hijas y pulsar
*Compare*. Filtro de búsqueda comprobado por API:

```text
tags.`shoplab.run_kind` = 'variant' and tags.`shoplab.dataset_sha256` = '<hash>' and tags.`shoplab.git_commit` LIKE '<commit>%'
```

`embedding_logreg` aparece con `shoplab.embedding_model_name = bge-m3-deterministic-projection`.

**Memoria**: con los valores por defecto el servidor ocupaba 2,2 GiB, casi todo en ejecutores de trabajos de GenAI.
Con `MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false` baja a unos 670 MiB. La imagen pesa 2 GB.
