# ADR-0040: Servicio de reranking con cross-encoder

- Estado: aceptado
- Fecha: 2026-12-09

## Contexto

La búsqueda híbrida ([ADR-0038](0038-busqueda-hibrida-tsvector-rrf.md)) ordena por similitud de embeddings y texto completo, que
comparan la pregunta y el fragmento por separado. LAB-38 pide reordenar los mejores candidatos con un cross-encoder, que lee
la pregunta y el fragmento juntos: pedir 20 candidatos, quedarse con 5, y medir el efecto en latencia y en las métricas de
recuperación (LAB-28, LAB-37). El cross-encoder se sirve desde Python con `POST /rerank`.

## Decisión

- **Un repositorio propio, `shoplab-rerank-service`** (FastAPI, Python 3.12, `uv`), como el resto de servicios
  ([ADR-0031](0031-extraccion-temprana-de-servicios.md)). Contrato en `shoplab-contracts` (`openapi/rerank/v1`).
- **No se añade a `ml-service`.** Su diseño ([ADR-0039](0039-servicio-de-inferencia-de-intencion.md)) depende de un solo
  proceso que infiere en el bucle de eventos con un p95 de 50 ms, de versiones fijas de `scikit-learn`/`numpy`/`pandas` y de
  cargar modelos solo desde el registro MLflow. Un cross-encoder tarda cientos de milisegundos, pide `torch` y se descarga de un
  repositorio de modelos; mezclarlos habría roto esas tres garantías.
- **Modelo**: `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (multilingüe con español, Apache-2.0, unos 118 M de parámetros),
  con la revisión fijada por hash. Los pesos se descargan al construir la imagen y el contenedor corre sin red
  (`HF_HUB_OFFLINE=1`). Se cambia por configuración si la medición no lo respalda.
- **Ejecución**: `transformers` + `torch` solo CPU, sin `sentence-transformers`. Los pares se ordenan por longitud antes de
  agruparlos en lotes de 16 para reducir el relleno, y las puntuaciones se devuelven en el orden de entrada. Endpoint síncrono:
  corre en el grupo de hilos de FastAPI y no bloquea el bucle de eventos.
- **Contrato**: `POST /rerank` recibe la pregunta, hasta 50 candidatos con `id` y `text`, y `topN`; devuelve los `topN` mejores
  con `id`, `score` y `rank`. Errores `SLHD_RERANK_00001..00004` (413, 422, 503 con `Retry-After: 5`, 500). El servicio no
  guarda ni registra textos.
- **Dónde entra en el chat**: la búsqueda pide `candidatePoolSize` (20) fragmentos; el umbral de similitud se aplica **antes**
  de reordenar (la puntuación del cross-encoder es un logit, no una similitud); el reranker recibe la **pregunta original**, no
  las reformulaciones; los `finalTopK` (5) mejores pasan a la deduplicación y al presupuesto de caracteres de siempre.
- **Degradación**: con tiempo agotado (2 s), error o respuesta inválida el turno conserva los primeros `finalTopK` en el orden
  de la búsqueda y responde igual (`TIMEOUT`, `UNAVAILABLE`, `INVALID_RESPONSE`). Un solo intento, sin reintentos.
- **Apagado por defecto** (`shoplab.chat.rerank.enabled=false`): con él apagado el turno es idéntico al de antes. Se activa por
  defecto cuando la comparación (`shoplab-eval rerank-compare`) lo respalde; la decisión queda en `specs/LAB-38-*/validation.md`.
- **Medición**: el preview de recuperación del chat acepta `rerank` y `shoplab-eval rerank-compare` informa recall@k, hit_rate@k,
  MRR y p50/p95 de latencia sin y con reranking. Métricas de Micrometer `shoplab.chat.rerank.*` y metadatos `rerank_*` en el
  span de recuperación de Langfuse.

Alternativas descartadas:

- **`BAAI/bge-reranker-v2-m3`**: mejor calidad, pero 568 M de parámetros; 20 pares tardarían segundos en CPU y no cabrían en el
  límite de 2 s.
- **`jinaai/jina-reranker-v2-base-multilingual`**: licencia no comercial.
- **Modelos `ms-marco-MiniLM-*`**: solo inglés.
- **ONNX Runtime**: imagen más pequeña y algo más rápido, pero obliga a exportar y mantener un segundo formato del modelo; se
  reconsidera si el p95 medido deja de caber en el límite.
- **Reranking dentro de `retrieval-service`**: lo ata a `torch` y a la latencia del modelo, y la búsqueda sin reranking (que
  usan `eval` y otros consumidores) pagaría ese coste.

## Consecuencias

- **Latencia medida** (contenedor local, CPU, 20 candidatos reales): p50 298 ms y p95 308 ms del paso; cabe en el límite de 2 s
  con margen. En el clúster dependerá de los límites de CPU que se le den.
- La imagen pesa varios cientos de MB (torch CPU + pesos) y el proceso mantiene el modelo en memoria; arranca en segundo plano y
  `GET /health/ready` responde 503 hasta que carga.
- Un solo proceso por contenedor (`--workers 1`) para no duplicar el modelo en memoria; escalar es por réplicas.
- **Impacto en calidad**: se mide con el dataset golden (LAB-27) mediante `rerank-compare`; sin esa medición el reranking sigue
  apagado. Ver `validation.md` de la especificación.
- **Para LAB-123** (Kubernetes): publicar la imagen en GHCR, límites de CPU medidos con la prueba de carga, y decidir si el
  reranker corre como réplicas aparte. De momento solo existe el perfil local `rerank` de compose (como `ml-service`).
