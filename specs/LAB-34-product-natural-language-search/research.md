# Research: LAB-34 Búsqueda de productos en lenguaje natural

Hallazgos y decisiones arquitectónicas para indexar el catálogo de Olist en `shoplab-retrieval-service` consumiendo la API de `shoplab-catalog-service` (LAB-113) y habilitar la búsqueda semántica en lenguaje natural (LAB-34).

---

## D-1. Almacenamiento unificado en `retrieval.chunk` con aislamiento por `source_type` e índices HNSW parciales

- **Decision**: Reutilizar las tablas `retrieval.document` y `retrieval.chunk` (conservando `chunk_embedding_hnsw_idx` y `chunk_metadata_gin_idx` para las pruebas de esquema de LAB-19 y los filtros JSONB de LAB-36) mediante la migración aditiva `V6__catalog_product_chunks.sql`:
  - Añadir `source_type` a `retrieval.document` (`'KNOWLEDGE' | 'CATALOG'`, por defecto `'KNOWLEDGE'`) e insertar un único documento padre lógico `source = 'catalog:olist'`, `source_type = 'CATALOG'`.
  - Añadir a `retrieval.chunk`:
    - `source_type text NOT NULL DEFAULT 'KNOWLEDGE'` (`CHECK (source_type IN ('KNOWLEDGE', 'PRODUCT'))`)
    - `external_id text` (almacena `product_id` para chunks de producto, con índice único parcial `chunk_product_external_id_uidx` `WHERE source_type = 'PRODUCT'`)
    - `content_hash text` (SHA-256 canónico del texto y metadatos del producto para omitir productos sin cambios)
    - `sync_run_id uuid` (marca la corrida vigente para depuración segura de obsoletos tras un recorrido completo exitoso)
    - Secuencia `catalog_chunk_index_seq` para asignar `chunk_index` monótonos y satisfacer `UNIQUE (document_id, chunk_index)`
  - Rellenar retroactivamente `metadata = jsonb_set(metadata, '{source_type}', '"knowledge"', true)` en chunks existentes de conocimiento; los chunks de producto guardan `"source_type": "product"` dentro de `metadata`.
  - Crear **índices HNSW parciales** separados: `chunk_knowledge_embedding_hnsw_idx` (`WHERE source_type = 'KNOWLEDGE'`) y `chunk_product_embedding_hnsw_idx` (`WHERE source_type = 'PRODUCT'`), además de ejecutar `SET LOCAL hnsw.iterative_scan = relaxed_order` dentro de las transacciones de búsqueda (soportado nativamente por `pgvector/pgvector:0.8.7-pg16`).
- **Rationale**:
  - Los 32.951 chunks de producto representarán > 99 % de `retrieval.chunk` frente a ~200 chunks de políticas/FAQs. Sin índices parciales ni escaneo iterativo, el recorrido HNSW global se saturaría de productos y devolvería pocos o cero fragmentos en `GET /api/knowledge/search`, degradando las métricas RAG del baseline de F2 (Constitución Principio V).
  - Un único documento lógico `'catalog:olist'` evita contaminar `retrieval.document` con 32.951 filas y mantiene limpio `GET /api/documents` (LAB-25).
  - Conservar `retrieval.chunk` y `chunk_metadata_gin_idx` habilita directamente los filtros unificados por intención y metadatos de LAB-36 sin migraciones destructivas.
- **Alternatives rejected**:
  - *Tabla separada `product_chunk`*: duplica la lógica de vectores, SQL de similitud y métricas, y complica el filtrado unificado por intención requerido en LAB-36.
  - *Crear 32.951 filas en `retrieval.document`*: sobrecarga la tabla administrativa de documentos y rompe la usabilidad de LAB-25 si no se filtra cada consulta existente.
  - *Transacción única para los 32.951 productos*: provoca agotamiento de memoria, retiene bloqueos largos y pierde todo el avance ante cualquier fallo parcial.
- **Risks / Consequences**: La migración `V6` mantiene intactos los índices originales de LAB-19 (`chunk_embedding_hnsw_idx`, `chunk_metadata_gin_idx`) para no romper pruebas existentes, añadiendo los dos índices parciales HNSW. Cuando `source_type` filtre por `'KNOWLEDGE'` o `'PRODUCT'`, PostgreSQL emplea el índice parcial correspondiente y `hnsw.iterative_scan = relaxed_order` evita resultados incompletos al combinarlo con `embedding_model`.

---

## D-2. Representación textual determinista de productos de Olist (sin títulos ni descripciones)

- **Decision**: Construir el texto indexado de cada producto de forma 100 % determinista mediante `CatalogTextFormatter` a partir de un recurso versionado en classpath (`catalog-category-descriptions.yml`) con las 73 categorías observadas de Olist (71 traducidas + 2 solo en portugués), enriquecido con su denominación natural en español y sinónimos cotidianos acotados estrictamente a la categoría (por ejemplo, `fashion_calcados` / `fashion_shoes` → `"Calzado y moda: zapatos, zapatillas, botas, calzado urbano, deportivo y para exterior o lluvia"`), más los nombres normalizados en inglés y portugués (reemplazando `_` por espacios), precio de referencia formateado, disponibilidad en stock (`en stock` / `agotado`), peso y dimensiones cuando existan.
  - Excluir el `productId` hexadecimal aleatorio de 32 caracteres del texto que se vectoriza (permanece en `external_id` y `metadata.product_id`) para no introducir ~10 tokens de ruido por chunk en la similitud de coseno de `bge-m3`.
  - Si `categoryName` es `null`, usar `"Sin categoría especificada"`; si aparece una categoría nueva no listada en el diccionario, normalizar `categoryNameEn` y `categoryName` reemplazando guiones bajos por espacios.
- **Rationale**: Como se verificó en LAB-17 y en `specs/LAB-113-catalog-service/validation.md`, el dataset público de Olist no contiene títulos ni descripciones comerciales por producto. La normalización determinista por categoría aporta vocabulario semántico en español e inglés para que consultas reales como `"zapatillas para lluvia"` recuperen calzado relevante con `bge-m3` sin inventar marcas ni fichas ficticias.
- **Alternatives rejected**:
  - *Generar descripciones sintéticas con un LLM para cada producto*: exigiría 32.951 llamadas al LLM (horas de cómputo) e introduciría riesgo de alucinaciones inventando productos inexistentes.
  - *Indexar únicamente los slugs crudos (`fashion_calcados`)*: produce baja similitud semántica ante consultas naturales en español como `"zapatillas para lluvia"`.
- **Risks / Consequences**: La calidad de la recuperación semántica depende de que el diccionario `catalog-category-descriptions.yml` cubra fielmente las 73 categorías reales sin introducir términos ajenos a cada categoría. Si en el futuro `catalog-service` incorpora títulos reales, bastará con incluirlos en `CatalogTextFormatter` y el cambio en `content_hash` reindexará automáticamente.

---

## D-3. Indexación asíncrona por lotes con arriendo `indexing_lock` y tabla `catalog_sync_run`

- **Decision**: Ejecutar la sincronización del catálogo de forma asíncrona en segundo plano:
  - `POST /api/knowledge/catalog/sync` adquiere el arriendo en `indexing_lock` con `name = 'catalog'` (independiente del arriendo `'embeddings'` usado para documentos de conocimiento, de modo que las subidas de políticas/FAQs sigan funcionando en paralelo), crea una fila `RUNNING` en `catalog_sync_run` y lanza la tarea en `Schedulers.boundedElastic()` usando `Mono.deferContextual(ctx -> ... .contextWrite(ctx).onErrorResume(...).subscribe())` para preservar `X-Request-Id` y `traceparent`, devolviendo `202 Accepted` de inmediato. Si el arriendo `'catalog'` ya está tomado y vigente, responde `409 Conflict` (`SLHD_RETR_00012`).
  - `GET /api/knowledge/catalog/sync/status` consulta la última fila de `catalog_sync_run` (o devuelve estado `IDLE` con contadores en cero si nunca se ejecutó).
  - La tarea pagina `GET /api/catalog/products` (`size = 200` por defecto, máximo 200), renueva `indexing_lock` antes de cada página, calcula `content_hash` de cada producto, actualiza en lote `sync_run_id` para productos sin cambios cuyo `embedding_model` coincida con el activo (salvo `force = true`), calcula embeddings por sublotes de `64` textos (configurable) vía `EmbeddingPort`, realiza upsert por página en una transacción corta (`BlockingCalls`) y actualiza los contadores de `catalog_sync_run`.
  - **Borrado seguro de obsoletos**: únicamente cuando el recorrido termina completo (`last == true`), sin tope (`maxProducts == null`) y con `failed == 0`, se eliminan los productos ausentes (`DELETE FROM chunk WHERE source_type = 'PRODUCT' AND (sync_run_id IS NULL OR sync_run_id <> :runId)`).
  - **Reconciliación tras caída**: si la instancia muere, el arriendo expira tras el TTL (90 s); al consultar el estado o iniciar una nueva ejecución cuando el arriendo ya expiró o está libre, cualquier corrida residual en `RUNNING` se marca `FAILED` (`CATALOG_SYNC_INTERRUPTED`) automáticamente.
- **Rationale**: Vectorizar 32.951 productos en lotes de 64 implica ~515 llamadas a LiteLLM/Ollama (2–5 min con GPU o 15–40 min en CPU), superando ampliamente los timeouts HTTP de gateway/ingress (~60 s). Un flujo asíncrono con estado persistido evita timeouts HTTP, permite observar el progreso real y soporta reanudación idempotente.
- **Alternatives rejected**:
  - *Endpoint HTTP síncrono bloqueando hasta terminar los 32.951 productos*: provoca `504 Gateway Timeout` en `shoplab-gateway` o corte de conexión del cliente.
  - *Cola Kafka o worker externo nuevo*: innecesario en F3 (viola Principio VII YAGNI; los eventos Kafka de catálogo llegan en LAB-57).
- **Risks / Consequences**: Una caída abrupta del pod puede dejar hasta 90 s (TTL del arriendo) antes de que otra instancia pueda lanzar una nueva sincronización. Se mitiga liberando el arriendo en apagado ordenado (`@PreDestroy` / hook de cancelación) y renovándolo únicamente antes de cada página.

---

## D-4. Contrato HTTP en `shoplab-contracts` y cero cambios en `shoplab-gateway`

- **Decision**: Ubicar los nuevos endpoints de `retrieval-service` bajo el prefijo `/api/knowledge/**` dentro de `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml`:
  - `GET /api/knowledge/products/search?query=&limit=` (`200 OK`, `422`, `429`, `502`, `503`)
  - `POST /api/knowledge/catalog/sync?force=&maxProducts=` (`202 Accepted`, `409`, `422`, `503`)
  - `GET /api/knowledge/catalog/sync/status` (`200 OK`, `503`)
  - Mantener intactos sin cambios disruptivos `GET /api/knowledge/search`, `GET /api/documents` y `POST /api/documents`.
  - Añadir en `shoplab-contracts/generators/java` la generación de la interfaz HTTP reactiva `@HttpExchange` para el tag de productos de `catalog-api.yaml` (`GET /api/catalog/products`), reutilizando exactamente el patrón validado en LAB-129 D-1 sobre `WebClient` con Boot 4.1.2.
- **Rationale**: `shoplab-gateway` ya enruta `/api/knowledge/**` hacia `http://retrieval-service:8080` tanto en Docker Compose como en Kubernetes (`dev`), por lo que no requiere ningún cambio ni despliegue en `shoplab-gateway`. Reutilizar `@HttpExchange` sobre `WebClient` evita acoplarse a `ApiClient` de Jackson 2 y mantiene la propagación de cabeceras y timeouts del stack reactivo.
- **Alternatives rejected**:
  - *Nuevo prefijo `/api/catalog-search/**`*: obligaría a modificar y redesplegar `shoplab-gateway` e ingress sin aportar beneficio funcional.
  - *Cliente `RestClient` bloqueante o cliente HTTP escrito a mano*: incumple la generación desde contrato `shoplab-contracts` o rompe el flujo no bloqueante WebFlux.
- **Risks / Consequences**: Requiere publicar una nueva versión minor de `shoplab-contracts` antes o junto con la actualización de `shoplab-retrieval-service`.

---

## D-5. Cliente HTTP reactivo hacia `catalog-service` (soberanía de datos ADR-0015 / ADR-0031)

- **Decision**: Definir el puerto de salida `CatalogClientPort` implementado por `HttpCatalogClientAdapter` mediante la interfaz `@HttpExchange` generada por `shoplab-contracts` sobre `WebClient`:
  - Propiedades configurables bajo `shoplab.retrieval.catalog.*`: `base-url` (`http://catalog-service:8080`), `timeout` (`10s`), `page-size` (`200`, rango `1..200`), `max-retries` (`2` reintentos con backoff ante `503` o fallos transitorios de red).
  - Propaga `X-Request-Id` y `traceparent` desde el contexto Reactor.
  - Traduce errores HTTP (`4xx`/`5xx`), timeouts o fallos de deserialización a `TechnicalException` con código `SLHD_RETR_00011`.
- **Rationale**: Cumple de forma estricta la soberanía de datos entre servicios (cero credenciales, cero consultas SQL y cero librerías de dominio compartidas con `catalog-service`).
- **Alternatives rejected**:
  - *Lectura directa por JDBC a la base `catalog`*: prohibida explícitamente por LAB-34, ADR-0015 y ADR-0031.
- **Risks / Consequences**: La lectura secuencial por HTTP de ~165 páginas (`size=200`) sobre `catalog-service` ya fue medida en LAB-113 (`validation.md`: 3,8 s totales, 8.581 productos/s), por lo que el cuello de botella real está en el cálculo de embeddings y no en el cliente HTTP.

---

## D-6. Traducción de errores, observabilidad y presupuesto LiteLLM

- **Decision**:
  - Ampliar `ResponseCodeEnum` de `retrieval-service` (respetando el formato `{code, message, detail}` fijado en LAB-129) con:
    - `SLHD_RETR_00011` (`502 Bad Gateway`): error al consultar `catalog-service` o al procesar la respuesta del catálogo.
    - `SLHD_RETR_00012` (`409 Conflict`): ya existe una sincronización de catálogo en curso.
    - Reutilizar `SLHD_RETR_00008` (`422` validación), `SLHD_RETR_00009` (`502` error del modelo de embeddings), `SLHD_RETR_00010` (`429` límite de tasa) y `SLHD_DBAS_00001` (`503` base de datos no disponible).
  - Emitir métricas Micrometer/Prometheus bajo `retrieval.catalog.*`:
    - `retrieval.catalog.sync.products` (Counter con etiqueta `outcome`: `indexed`, `unchanged`, `deleted`, `failed`)
    - `retrieval.catalog.sync.duration` (Timer con etiqueta `status`: `completed`, `failed`)
    - `retrieval.catalog.search.duration` (Timer) y `retrieval.catalog.search.results` (Counter)
  - Utilizar `SecureLogger` con identificadores opacos (`runId`, `page`, `model`, contadores, códigos de error), sin volcar textos completos de catálogo ni credenciales.
- **Rationale**: Mantiene paridad exacta con el contrato de errores de `retrieval-service` (LAB-129) y proporciona visibilidad en Prometheus/Grafana para operaciones largas de sincronización y latencia de búsqueda.
- **Alternatives rejected**:
  - *Envoltorio `ResponseDto<T>` distinto al resto de `retrieval-service`*: rompería la homogeneidad de `retrieval-api.yaml` y de `GlobalExceptionHandler` existente.
- **Risks / Consequences**: En LiteLLM, `bge-m3` local tiene coste $0, pero las 515 llamadas sostenidas por lote requieren configurar timeouts adecuados y revisar que la clave virtual `retrieval-<entorno>` no dispare límites por minuto demasiado restrictivos.

---

## D-7. Estrategia de pruebas deterministas y validación E2E

- **Decision**:
  - **Suite determinista en CI** (sin Ollama ni descarga del CSV de Olist):
    - Pruebas unitarias (`Mockito` + `StepVerifier`) para casos de uso (`SyncCatalogUseCase`, `SearchProductsUseCase`, `GetCatalogSyncStatusUseCase`), `CatalogTextFormatter` (incluyendo categorías nulas, sin traducción al inglés y normalización determinista) y validadores.
    - Pruebas de integración con Testcontainers (`pgvector/pgvector:0.8.7-pg16`) validando la migración `V6`, unicidad parcial de `external_id`, `catalog_sync_run`, arriendo `indexing_lock`, `EXPLAIN` de uso de índices parciales HNSW (`chunk_knowledge_embedding_hnsw_idx` y `chunk_product_embedding_hnsw_idx`) y `hnsw.iterative_scan`.
    - Pruebas de integración con WireMock simulando `GET /api/catalog/products` (paginación multipágina, catálogo vacío, atributos nulos, caída `503` a mitad de recorrido sin purga de datos previos) y doble determinista `DeterministicEmbeddingPort` (1024 dimensiones).
    - Pruebas de contrato Spring Cloud Contract (productor) en `retrieval-service` para los nuevos endpoints y publicación de stubs, además de Checkstyle, PMD, ArchUnit, BlockHound y umbral JaCoCo ≥ 80 %.
  - **Validación E2E manual/local**: levantar el stack con `catalog-service` cargado con los 32.951 productos de Olist, ejecutar la sincronización completa contra LiteLLM + Ollama (`bge-m3`), validar la relevancia top-5 de `"zapatillas para lluvia"` (SC-002), la idempotencia en segunda corrida (SC-003), la limpieza de `GET /api/documents` y la no regresión de métricas F2 ejecutando `shoplab-eval retrieval` (SC-004).
- **Rationale**: Cumple Constitución IV (pruebas deterministas sin LLM real en CI) y Constitución V (verificación empírica sobre el baseline de F2 y la consulta de aceptación `"zapatillas para lluvia"`).
- **Alternatives rejected**:
  - *Ejecutar Ollama real en GitHub Actions*: lento, no determinista y costoso en runners de CI.
- **Risks / Consequences**: La calidad semántica real de `bge-m3` con el diccionario de categorías debe validarse empíricamente durante la verificación E2E en local/dev y ajustarse en `catalog-category-descriptions.yml` si alguna categoría requiere mejor cobertura en español.
