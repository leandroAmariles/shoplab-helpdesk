# Validación de LAB-120

## T001. Riesgos de research.md R5 (2026-12-07)

Versión 1 de `intent-classifier`, registrada desde Windows, cargada en `python:3.12-slim` (Python 3.12.16) en la red del
compose con solo `mlflow-skinny==3.18.0`, `scikit-learn==1.9.1`, `numpy==2.5.5`, `pandas==3.1.1` y `joblib==1.6.0`.

| Comprobación | Resultado |
|---|---|
| Carga de `models:/intent-classifier/1` | Correcta |
| Firma | `text` → `intent` y las cinco `proba_*` |
| `intent_dataset.masking` desde el `code/` del modelo | Importa y enmascara correo e identificador |
| Clasificar dos mensajes | `pedido` (0,639) y `escalado` (0,933) |

El directorio de destino de la descarga debe existir antes de llamar a `load_model`. No hace falta cambiar `ml/` ni usar
`mlflow` completo.

El registro local tenía la versión 1 como `challenger` y ningún `champion`.

## T043. quickstart.md en local (2026-12-07)

Windows 11, 24 CPU lógicas, Docker Desktop. `ml-service` construido desde `../shoplab-ml-service` y levantado en el perfil
`mlops`. La imagen ocupa 604 MB, el contenedor unos 224 MiB y corre como uid 10001.

| Escenario | Resultado |
|---|---|
| Sin `champion` | `live` 200; `ready` 503 `NO_CHAMPION`; clasificar 503 `SLHD_ML_00005` con `Retry-After: 5` |
| `python -m intent promote` | Versión 1 `champion`; el servicio la cargó solo en un reintento |
| Lote `es`/`pt` | Un resultado por mensaje, en orden, versión `1` |
| Correo ficticio en un mensaje | 0 apariciones en los registros del contenedor |
| Mover `champion` a la 2 y recargar | `1 → 2`, `changed: true`; las respuestas pasan a `2` |
| Volver a la 1 y recargar | `2 → 1`, `changed: true` |
| Recarga sin cabecera | 401 `SLHD_ML_00003` |
| Recarga con `mlflow` detenido | 502 `SLHD_ML_00006` `REGISTRY_UNAVAILABLE` a los 17 s; la clasificación y `ready` siguen |
| Métricas | Predicciones y confianza por clase y versión, errores por código, cargas por origen y resultado |
| Arranque por defecto | `config --services` sin `ml-service` ni `mlflow` |

La versión 2 fue temporal (mismos artefactos que la 1, creada y borrada por la API de MLflow). El registro local queda con
la versión 1 como `challenger` y `champion`.

### Test de carga (1000 peticiones, 10 concurrentes, calentamiento 50)

| Código | p50 ms | p95 ms | p99 ms | pet/s | Errores |
|---|---|---|---|---|---|
| Ruta síncrona (4 corridas) | 39,7–41,6 | **51,0–56,8** | 55,1–75,4 | 251 | 0 |
| Inferencia en el bucle (3 corridas, definitivo) | 26,0–27,6 | 33,1–46,0 | 34,3–52,7 | 324–370 | 0 |

El primer diseño no cumplía SC-001; el cambio y su coste están en research.md R6. Descartado antes: limitar BLAS/OpenMP a
un hilo y serializar la inferencia con un candado (ninguno bajó el p95 de forma estable).

Medido desde el host a través del puerto publicado por Docker Desktop; no se ha medido en un nodo de Kubernetes ni con
límites de CPU (LAB-123).

## T048 y T049. Verificación final (2026-12-07)

| Comprobación | Resultado |
|---|---|
| `requests.http`, 26 peticiones contra el stack | Todas con el estado y código declarados; correo ficticio fuera de respuestas y registros |
| `ml-service`: `ruff check`, `ruff format --check`, `pytest` | En verde en Windows y en `python:3.12-slim`; 113 pruebas, 98,7 % |
| `ml/`: `ruff check`, `pytest` | En verde; 598 pruebas, 95,5 % |
| `shoplab-contracts`: compilación Java, cliente npm, `oasdiff`, pureza | En verde en local |
| Imagen | Corre como uid 10001 |

`requests.http` se ejecutó con un intérprete propio del archivo, no con el HTTP Client de IntelliJ: sus bloques
`client.test` y los guiones previos no se han probado en el IDE.

Sin comprobar: CI en GitHub (el repositorio no existe todavía) y SC-008 (un desarrollador nuevo en menos de 10 minutos).
