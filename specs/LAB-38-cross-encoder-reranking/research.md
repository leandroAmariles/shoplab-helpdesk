# Research: LAB-38 Reranking con cross-encoder

Cada decisión resuelve una incógnita del plan. No quedan `NEEDS CLARIFICATION`.

## R1. Dónde se sirve el cross-encoder

- **Decisión**: un servicio nuevo, `shoplab-rerank-service` (repositorio propio, FastAPI, Python 3.12, `uv`), confirmado por el
  usuario el 2026-12-09. ADR-0040.
- **Razón**: `shoplab-ml-service` está diseñado alrededor de un solo proceso que infiere en el bucle de eventos con un p95 de
  50 ms, versiones fijas de `scikit-learn`/`numpy`/`pandas`, y modelos que vienen solo del registro MLflow (ADR-0039, Constitución).
  Un cross-encoder tarda cientos de milisegundos en CPU y exige `torch`; en el mismo proceso rompería el p95 del clasificador y
  ataría su salud y sus dependencias a las del reranker.
- **Alternativas**: dentro de `ml-service` (acopla latencia y dependencias, y contradice la regla del registro);
  dentro de `ml-service` cargando el modelo desde MLflow (el cargador actual es un `pickle` de scikit-learn y el acoplamiento
  de latencia sigue); servirlo en Java con ONNX (el pipeline de exportación y el tokenizador multilingüe son más trabajo que
  un servicio Python, y el criterio de aceptación dice "servido desde Python").

## R2. Modelo

- **Decisión**: `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, con la revisión fijada por hash en la configuración y en la
  imagen. Es configurable (`RERANK_MODEL_NAME`, `RERANK_MODEL_REVISION`).
- **Razón**: entrenado sobre mMARCO (que incluye español), licencia Apache-2.0, unos 118 M de parámetros (≈ 470 MB), una sola
  salida de relevancia, y CPU suficiente para 20 pares de ~256 tokens. La base de conocimiento y las preguntas están en español.
- **Alternativas**: `BAAI/bge-reranker-v2-m3` (mejor calidad, 568 M de parámetros: 20 pares tardarían segundos en CPU y no
  cabrían en el tiempo límite de 2 s); `jinaai/jina-reranker-v2-base-multilingual` (licencia no comercial); `ms-marco-MiniLM-*`
  (solo inglés). Si la medición (SC-001) no respalda el modelo, se cambia por configuración y el ADR lo registra.

## R3. Cómo se ejecuta el modelo

- **Decisión**: `transformers` + `torch` (rueda de solo CPU, índice `pytorch-cpu` en `uv`), sin `sentence-transformers`.
  La puntuación es el logit de la única salida del modelo; se ordena de mayor a menor con desempate por posición de llegada.
  Los pares se procesan en lotes de 16 con `max_length` 512 (el máximo del modelo es 512 tokens; los textos más largos se truncan).
- **Razón**: `sentence-transformers` añade dependencias que no se usan. Con `transformers` el código de inferencia son unas 30
  líneas y se puede doblar en pruebas detrás de un puerto.
- **Hilos**: el endpoint es síncrono (`def`) para que FastAPI lo ejecute en su grupo de hilos; `torch` libera el GIL durante las
  operaciones, así que varias peticiones avanzan en paralelo sin bloquear el bucle de eventos (a diferencia de `ml-service`,
  aquí la inferencia dura cientos de ms). `torch.set_num_threads` se configura (`RERANK_TORCH_THREADS`).
- **Alternativas**: ONNX Runtime (imagen más pequeña y algo más rápido, pero exige exportar y mantener el modelo ONNX; se
  reconsidera si el p95 medido no cabe en el tiempo límite).

## R4. Carga del modelo, salud y fuentes del modelo

- **Decisión**: el modelo se descarga **al construir la imagen** (revisión fijada) y se carga en un hilo al arrancar; en tiempo
  de ejecución `HF_HUB_OFFLINE=1`. `GET /health/live` responde siempre; `GET /health/ready` responde 503 con `reason` hasta
  tener el modelo. Una carga fallida no se reintenta (los pesos van en la imagen, así que el fallo es permanente): la salud
  queda en `DOWN` con el motivo y el contenedor se reinicia por su sonda.
- **Razón**: FR-005 (no cargar modelos ajenos al origen aprobado) se cumple con un único modelo, de nombre y revisión
  conocidos, que el servicio **no puede** cambiar en ejecución: no hay endpoint de recarga ni descarga en ejecución. La regla
  de la Constitución sobre el registro de modelos se refiere a `ml-service`; aquí se enmienda en un párrafo (v1.2.0).
- **Alternativas**: descargar en el arranque (arranque lento y dependiente de la red de Hugging Face); registrarlo en MLflow
  (complejidad sin beneficio: el modelo no se entrena aquí).

## R5. Contrato HTTP

- **Decisión**: `POST /rerank`, tal como dice la historia, con el contrato en
  `shoplab-contracts/openapi/rerank/v1/rerank-api.yaml`. Solicitud `{query, candidates:[{id,text}], topN?}`; respuesta
  `{model, results:[{id,score,rank}]}` ordenada de mayor a menor. Errores `{code,message,detail?}` con códigos
  `SLHD_RERANK_0000N`. Misma forma de errores que `ml-service`.
- **Razón**: el prefijo `/v1` de `ml-service` está en la ruta; aquí se sigue la historia al pie de la letra (`/rerank`) y la
  versión vive en la carpeta del contrato (`openapi/rerank/v1`), que es la que `oasdiff` vigila. El texto de los candidatos
  viaja en la solicitud, no en los logs.
- **Verificación**: el servicio exporta su `openapi.json` y una prueba comprueba que es el publicado (patrón de LAB-120).
  La paridad con el YAML de `shoplab-contracts` la comprueba el CI de contratos (`oasdiff`), y el cliente del chat se prueba
  contra respuestas con esa forma.

## R6. Cliente en `chat-service`

- **Decisión**: un adaptador `HttpRerankerClient` con `WebClient` y registros Java propios (no un cliente generado).
- **Razón**: los clientes generados salen del paquete publicado de `shoplab-contracts`; usarlo exigiría fusionar y publicar
  contratos antes de poder compilar el chat, y la historia no lo necesita por ser tres campos. El contrato queda igualmente
  publicado y verificado por la prueba de contrato del adaptador (que carga el YAML y valida las cargas).
  Cuando `chat-service` adopte el paquete generado (LAB-121 hace lo mismo para `ml-service`), el adaptador se sustituye sin
  tocar el puerto.
- **Alternativas**: cliente generado (secuencia de publicación bloqueante para una historia de un sprint).

## R7. Dónde se inserta en el flujo del chat

- **Decisión**: dentro de `StreamChatUseCase.retrieveContext`, después de recuperar los candidatos (con multi-query, ya
  fusionados y deduplicados por LAB-37) y de filtrar por umbral de similitud, y antes de `ContextSelector.select` por
  presupuesto de caracteres:
  `retrieval(limit = candidatePoolSize) → umbral → rerank(pregunta original) → top finalTopK → dedupe por texto + presupuesto`.
  Se añade `ContextSelector.qualify(...)` (umbral sin presupuesto) y `CandidateReranker` en la capa de aplicación.
  El umbral de similitud se aplica **antes** porque su escala (coseno) no es la del cross-encoder (logits); el umbral de
  rechazo "no lo sé" sobre la puntuación del reranker es de LAB-40.
- **Razón**: respeta LAB-35/36/37 sin tocarlos y hace que `rerank.enabled=false` deje el flujo idéntico (FR-011): mismos límites,
  mismas llamadas.
- **La relajación de filtros (LAB-36)** reutiliza la misma ruta de búsqueda, así que también reordena.

## R8. Resiliencia

- **Decisión**: `timeout` reactivo (por defecto 2 s) en la llamada; ante `TimeoutException`, error de red/HTTP o respuesta
  inválida (ids desconocidos, repetidos o faltantes, puntuación no finita), el resultado es los primeros `finalTopK`
  candidatos en el orden del retrieval y se registra el motivo (`TIMEOUT`, `UNAVAILABLE`, `INVALID_RESPONSE`). Sin
  reintentos. Sin *circuit breaker* (YAGNI): con el servicio caído, cada turno paga como máximo el tiempo límite; el
  `WebClient` falla rápido ante una conexión rechazada, que es el caso habitual.
- **Alternativas**: *circuit breaker* (Resilience4j; complejidad no justificada hoy, se reabre si la medición en dev muestra
  turnos pagando el timeout completo de forma sostenida).

## R9. Medición (LAB-28 y LAB-37)

- **Decisión**: ampliar el *preview* de LAB-37 (`POST /api/v1/chat/retrieval-preview`) con `rerank` opcional; con `rerank=true`
  recupera `candidatePoolSize` candidatos y devuelve los `limit` mejores reordenados, con `rerankMillis`, `reranked` y
  `rerankFallbackReason`. La herramienta `shoplab-eval` añade el subcomando `rerank-compare` que ejecuta cada caso del golden
  con `rerank=false` (antes) y `rerank=true` (después) y reutiliza `compute_case_metrics`/`distinct_documents` de LAB-28.
  La latencia se mide en el cliente (tiempo de pared de cada llamada, mediana y p95) y el servidor informa su parte
  (`rerankMillis`).
- **Razón**: ambas rutas pasan por el mismo código de producción del chat, medir "antes" y "después" con el mismo endpoint
  evita comparar caminos distintos, y el flag por petición permite comparar sin reiniciar el chat ni activar el reranking.
- **Nota**: el preview ya existe tras `preview-enabled`, desactivado por defecto; el reranking del preview no depende de
  `rerank.enabled`, solo de que el servicio esté configurado.

## R10. Observabilidad

- **Decisión**: en `chat-service`, métricas Micrometer `shoplab.chat.rerank.duration` (timer, etiqueta `outcome` =
  `ok|timeout|unavailable|invalid_response`), `shoplab.chat.rerank.candidates` (resumen de candidatos enviados) y
  `shoplab.chat.rerank.delivered`; un método `TurnTrace.rerank(...)` con implementación en Langfuse (span con conteos, sin
  texto). En el servicio: histograma `rerank_request_duration_seconds{outcome}`, `rerank_candidates` (tamaño del lote) y contador de errores
  por código; logs con conteos y tiempos, nunca textos (patrón de `ml-service`).
- **Etiquetas**: ninguna toma un valor elegido por el cliente.

## R11. Qué queda fuera del despliegue

- **Decisión**: se sigue el precedente de LAB-120: `rerank-service` se levanta en local con `make rerank-service` (perfil
  `rerank` de `infra/docker-compose.yml`) y la imagen se publica al desplegar en el clúster, que es otra historia.
  `chat-service` trae el reranking desactivado, así que ningún entorno desplegado cambia.
- **Consecuencia**: la medición en dev se hace en local; el ADR deja anotado qué hace falta para el clúster (imagen en GHCR,
  CPU/memoria medidas, `RERANK_BASE_URL`).
