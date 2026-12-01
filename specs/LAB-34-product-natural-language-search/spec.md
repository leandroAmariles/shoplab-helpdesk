# Feature Specification: LAB-34 Búsqueda de productos en lenguaje natural

**Feature Branch**: `feature/LAB-34-product-natural-language-search`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "Epic LAB-4 (F3 · Retrieval avanzado) — Historia LAB-34 (F3-01 Búsqueda de productos en lenguaje natural): Como cliente, quiero encontrar productos describiéndolos con mis palabras. Criterios de aceptación: Catálogo de Olist indexado como chunks con metadatos (categoría, precio) en retrieval-service, leído de la API de catalog-service (LAB-113) y no de su esquema; La búsqueda «zapatillas para lluvia» devuelve productos relevantes. Depende de: LAB-17, LAB-21, LAB-113."

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Indexar el catálogo de Olist en `retrieval-service` desde la API de `catalog-service` (Priority: P1)

Como desarrollador del sistema ShopLab, quiero que `retrieval-service` indexe el catálogo completo de productos de Olist (32.951 productos) consumiendo exclusivamente la API HTTP paginada de `catalog-service` (`GET /api/catalog/products?page=&size=`, contrato OpenAPI en `shoplab-contracts`, LAB-113), para disponer de chunks vectorizados con metadatos estructurados en `retrieval-service` sin acoplar bases de datos ni acceder al esquema `catalog`.

Para cada producto obtenido desde `catalog-service`, `retrieval-service` construye de forma determinista un texto descriptivo legible en lenguaje natural a partir de sus atributos (categoría en inglés y portugués normalizada sin guiones bajos, precio de referencia, disponibilidad/stock y características físicas si existen), lo almacena como chunk en `retrieval-service` con metadatos JSONB estructurados (`source_type: "product"`, `product_id`, `category`, `category_en`, `reference_price`, `stock`, `in_stock`) y calcula su embedding mediante el modelo configurado (`bge-m3`, 1024 dimensiones, ADR-0017).

**Why this priority**: Es la base habilitante de toda la historia: sin el catálogo indexado como chunks vectorizados en `retrieval-service`, no es posible ejecutar búsquedas semánticas de productos ni construir los filtros por intención de LAB-36.

**Independent Test**: Con `catalog-service` sirviendo una muestra o el catálogo completo por HTTP, disparar la indexación de catálogo en `retrieval-service` y comprobar que los chunks quedan persistidos con vector de 1024 dimensiones, `embedding_model` y metadatos (`source_type`, `product_id`, `category`, `category_en`, `reference_price`, `stock`, `in_stock`), verificando que cero consultas SQL tocan el esquema o la base de datos `catalog`.

**Acceptance Scenarios**:

1. **Given** `catalog-service` disponible exponiendo `GET /api/catalog/products` con ordenación determinista, **When** se ejecuta la indexación del catálogo en `retrieval-service`, **Then** `retrieval-service` recorre todas las páginas hasta `last: true` sin saltos ni duplicados y persiste cada producto como chunk con sus metadatos (`source_type`, `product_id`, categoría, precio, stock) y su vector calculado con el `embedding_model` configurado.
2. **Given** un catálogo ya indexado en `retrieval-service`, **When** se vuelve a ejecutar la indexación, **Then** los productos sin cambios no se duplican ni recalculan innecesariamente, los productos con atributos actualizados (precio, categoría, stock) se actualizan reflejando el nuevo contenido y metadatos, y los productos eliminados de `catalog-service` dejan de aparecer en el índice.
3. **Given** un fallo temporal en un lote contra el modelo de embeddings o un error `503` de `catalog-service` a mitad del recorrido, **When** se interrumpe la indexación, **Then** el fallo queda registrado con causa legible, los chunks ya indexados previamente permanecen consistentes sin purgas destructivas y una ejecución posterior completa lo pendiente sin duplicar registros.
4. **Given** una ejecución de indexación de catálogo en curso protegida por arriendo en base de datos (patrón `indexing_lock` de ADR-0033), **When** llega una segunda solicitud simultánea de indexación de catálogo, **Then** la segunda ejecución se omite o informa conflicto controlado sin mezclar lotes ni duplicar trabajo.
5. **Given** las credenciales y configuración de `retrieval-service`, **When** se auditan sus conexiones y consultas, **Then** no tiene permisos ni acceso alguno a la base de datos `catalog` y toda lectura del catálogo se realiza exclusivamente por red mediante la API HTTP de `catalog-service`.

---

### User Story 2 - Búsqueda semántica de productos en lenguaje natural (Priority: P1)

Como cliente, quiero buscar productos describiendo lo que necesito con mis propias palabras en lenguaje natural (por ejemplo `"zapatillas para lluvia"`, `"reloj deportivo"`, `"muebles para dormitorio"`), para encontrar productos relevantes del catálogo ordenados por similitud semántica junto con su identificador, categoría, precio de referencia y stock.

**Why this priority**: Entrega el valor directo al cliente final y satisface el segundo criterio de aceptación explícito de LAB-34 (`"zapatillas para lluvia"` devuelve productos relevantes).

**Independent Test**: Con el catálogo de Olist indexado en `retrieval-service` usando `bge-m3`, ejecutar una búsqueda semántica con `"zapatillas para lluvia"` y verificar que devuelve productos relevantes del catálogo (calzado / categorías afines) ordenados por similitud descendente, incluyendo `product_id`, categoría, precio de referencia, stock y puntuación.

**Acceptance Scenarios**:

1. **Given** el catálogo de Olist indexado en `retrieval-service` con el modelo multilingüe configurado (`bge-m3`), **When** se busca `"zapatillas para lluvia"`, **Then** el sistema devuelve resultados de productos relevantes (calzado / `fashion_shoes` / `fashion_calcados` o categorías afines) ordenados por puntuación de similitud descendente, cada uno con `product_id`, categoría, precio de referencia, stock y puntuación.
2. **Given** consultas formuladas en español sobre categorías originalmente nombradas en portugués o inglés en Olist (por ejemplo `"perfume"`, `"artículos para bebé"`, `"herramientas de jardín"`), **When** se ejecuta la búsqueda semántica, **Then** el modelo multilingüe recupera productos de las categorías correspondientes.
3. **Given** chunks de producto con vector del modelo activo, chunks pendientes sin vector y chunks generados con otro modelo en la base de datos, **When** se ejecuta una búsqueda de productos, **Then** únicamente se comparan y devuelven chunks con `embedding IS NOT NULL` y cuyo `embedding_model` coincide con el modelo configurado (ADR-0017).
4. **Given** una consulta vacía o compuesta únicamente por espacios en blanco, **When** se envía la petición de búsqueda, **Then** el servicio la rechaza con error tipado de validación (`422`) sin invocar al modelo de embeddings.
5. **Given** un catálogo aún sin indexar (cero chunks de producto para el modelo activo), **When** se ejecuta una búsqueda válida, **Then** el servicio devuelve `200 OK` con una lista vacía y no un error `500`.
6. **Given** un parámetro `limit` especificado en la consulta, **When** se ejecuta la búsqueda, **Then** el número máximo de resultados devueltos respeta el valor solicitado dentro del rango válido (valor por defecto configurable, acotado entre `1` y `50`).

---

### User Story 3 - Aislamiento con la base de conocimiento (políticas/FAQs) y metadatos listos para filtros (Priority: P1)

Como desarrollador de la plataforma RAG, quiero que los chunks del catálogo convivan en `retrieval-service` con los documentos de políticas y FAQs (`data/kb`) sin contaminar las búsquedas de conocimiento ni la pantalla administrativa de documentos (LAB-25), y con metadatos JSONB normalizados e indexados para que LAB-36 filtre por intención sin reindexar.

**Why this priority**: Garantiza el Principio V de la Constitución (no degradar las métricas de evaluación RAG de F2 sobre políticas y FAQs) y desbloquea directamente LAB-36 en el mismo sprint sin retrabajo de esquema.

**Independent Test**: Con las 24 políticas/FAQs y el catálogo de Olist indexados simultáneamente en `retrieval-service`, ejecutar (a) una búsqueda de conocimiento sobre devoluciones (`GET /api/knowledge/search`), (b) `GET /api/documents` y (c) una búsqueda de productos; verificar que las políticas no se ven desplazadas por productos, que `GET /api/documents` no devuelve 32.951 entradas de productos, y que las búsquedas de productos no devuelven políticas.

**Acceptance Scenarios**:

1. **Given** documentos de políticas/FAQs y chunks de productos coexistiendo en `retrieval-service`, **When** `chat-service` o la suite `shoplab-eval` (F2) consultan `GET /api/knowledge/search` sin solicitar productos, **Then** los resultados contienen únicamente fragmentos de documentos de conocimiento y las métricas del baseline de F2 se mantienen sin degradación.
2. **Given** políticas/FAQs y productos indexados en el mismo almacén, **When** se ejecuta una búsqueda de productos, **Then** ningún fragmento perteneciente a políticas o FAQs aparece en los resultados.
3. **Given** 32.951 productos indexados y el corpus de políticas subido, **When** la pantalla de administración de documentos (LAB-25) invoca `GET /api/documents`, **Then** la respuesta sigue listando exclusivamente los documentos de conocimiento administrables sin inundarse con 32.951 entradas individuales de producto.
4. **Given** chunks de producto almacenados en `retrieval.chunk`, **When** se inspecciona su columna `metadata` JSONB, **Then** contienen campos normalizados consultables mediante el índice GIN (`source_type`, `product_id`, `category`, `category_en`, `reference_price`, `stock`, `in_stock`) preparados para los filtros por intención de LAB-36.

---

### User Story 4 - Observabilidad, reindexado ante cambio de modelo y pruebas deterministas (Priority: P2)

Como desarrollador u operador del sistema, quiero consultar el resumen/estado de la indexación del catálogo, poder reindexar los productos cuando cambie el modelo de embeddings, contar con métricas y logs estructurados con correlación, y disponer de pruebas automatizadas deterministas en CI sin depender de un servidor Ollama real.

**Why this priority**: Asegura operabilidad en local y `dev`, cumplimiento de la Constitución IV (pruebas deterministas y cobertura ≥ 80 %) y VI (observabilidad y manejo seguro de errores), y continuidad ante cambios de modelo (ADR-0017).

**Independent Test**: Ejecutar la suite de pruebas de integración con `catalog-service` simulado mediante WireMock y un doble determinista de `EmbeddingPort` validando indexación, búsqueda y traducción de errores; comprobar emisión de métricas Prometheus y propagación de `X-Request-Id`.

**Acceptance Scenarios**:

1. **Given** una ejecución de indexación del catálogo completada o fallida, **When** finaliza, **Then** el sistema devuelve y registra un resumen estructurado (productos leídos, indexados/actualizados, sin cambios, eliminados, fallidos, modelo usado y duración) sin volcar texto masivo de catálogo ni secretos en los logs.
2. **Given** un cambio en la propiedad `SHOPLAB_RETRIEVAL_EMBEDDING_MODEL_NAME`, **When** se dispara el reindexado del catálogo, **Then** los chunks de producto se recalculan con el nuevo modelo sin mezclar vectores de modelos distintos.
3. **Given** una caída o timeout de `catalog-service` o del gateway de modelos (LiteLLM/Ollama) durante indexación o búsqueda, **When** ocurre el fallo, **Then** se traduce a un error tipado del catálogo `SLHD_RETR_*` gestionado únicamente en `GlobalExceptionHandler`, devolviendo la cabecera `X-Request-Id`.
4. **Given** la ejecución de pruebas en CI, **When** corre la suite automatizada de `retrieval-service`, **Then** todas las pruebas unitarias, de integración y de contrato pasan de forma determinista sin requerir Ollama real ni descargar el CSV completo de Olist, manteniendo cobertura de líneas JaCoCo ≥ 80 %.

---

### Edge Cases

- **Productos sin título ni descripción comercial en Olist**: El dataset público de Olist no incluye títulos ni descripciones textuales de producto; `catalog-service` expone `categoryName`, `categoryNameEn`, `referencePrice`, `stock`, `weightG` y `dimensions`. El texto del chunk debe normalizar y enriquecer legibilidad de forma determinista (por ejemplo convirtiendo `fashion_calcados` / `fashion_shoes` en términos legibles y describiendo sus atributos) para que consultas en español como `"zapatillas para lluvia"` recuperen productos pertinentes sin inventar marcas ni atributos falsos.
- **Productos con categoría nula (`categoryName == null`) o sin traducción al inglés (`categoryNameEn == null`, 2 de 73 categorías en Olist)**: Se indexan sin fallar; el texto del chunk conserva los atributos disponibles y los metadatos JSONB evitan fallos de serialización o claves inconsistentes.
- **Productos sin precio de referencia (`referencePrice == null`)**: Se indexan omitiendo el precio en la representación textual y manejando el metadato de precio como ausente/nulo de forma controlada, sin lanzar `NullPointerException`.
- **Productos agotados (`stock == 0`, ~10 % en `olist-stock-v1`)**: Se indexan normalmente con `stock: 0` e `in_stock: false` en sus metadatos para que el consumidor o filtros posteriores (LAB-36 / LAB-43) decidan cómo tratar la disponibilidad.
- **Catálogo vacío en `catalog-service` (`totalElements == 0`, p. ej. entorno `dev` recién desplegado)**: La indexación finaliza con estado exitoso y cero productos procesados; las búsquedas posteriores responden `200 OK` con lista vacía.
- **Volumen completo de 32.951 productos y tiempos de procesamiento**: La indexación lee páginas con `size <= 200` (límite de `catalog-service`), calcula embeddings por lotes configurables y renueva el arriendo del cerrojo entre lotes; además permite configurar un límite opcional de productos para pruebas rápidas en local/CI sin perder compatibilidad con la carga completa.
- **Indisponibilidad de `catalog-service` a mitad de una indexación**: Si `catalog-service` responde `503` o excede el timeout tras haber leído algunas páginas, el sistema no purga los productos ya indexados anteriormente y termina informando un error tipado reintentable.
- **Dimensión vectorial distinta de 1024**: Siguiendo el invariante de LAB-19/LAB-21, cualquier vector devuelto con dimensión distinta de 1024 se rechaza con error tipado explícito sin persistir resultados parciales.
- **Consultas con caracteres especiales, tildes o longitud excesiva**: Se validan y sanitizan antes de llamar al modelo de embeddings; consultas vacías o fuera del límite permitido se rechazan con `422`.
- **Convivencia con `reindex-on-startup` y `POST /api/documents`**: Subir, actualizar o reindexar una política/FAQ no borra ni altera los chunks de catálogo, y la sincronización de catálogo no modifica documentos ni chunks de políticas/FAQs.

---

## Requirements *(mandatory)*

### Functional Requirements

**Consumo de `catalog-service` y soberanía de datos**

- **FR-001**: `retrieval-service` MUST obtener los productos del catálogo exclusivamente a través de la API HTTP de `catalog-service` (`GET /api/catalog/products`), respetando el contrato OpenAPI publicado en `shoplab-contracts` (LAB-113).
- **FR-002**: `retrieval-service` MUST NOT conectarse a la base de datos `catalog`, ejecutar SQL contra tablas de `catalog`, ni importar librerías o entidades de dominio de `catalog-service` (ADR-0015, ADR-0031).
- **FR-003**: El cliente HTTP hacia `catalog-service` MUST recorrer el catálogo paginado de forma determinista (`page`, `size` configurable hasta el máximo de 200 admitido por `catalog-service`), propagando `X-Request-Id` y `traceparent` y aplicando timeouts configurables.

**Construcción de chunks, metadatos y embeddings**

- **FR-004**: Cada producto leído desde `catalog-service` MUST transformarse de forma determinista en un chunk de texto legible en lenguaje natural que incluya su categoría normalizada (en inglés y portugués cuando existan, con normalización legible de separadores y términos equivalentes cuando proceda), precio de referencia, disponibilidad en stock y dimensiones/peso cuando estén presentes, sin inventar nombres comerciales ficticios.
- **FR-005**: Cada chunk de producto MUST persistirse en `retrieval-service` con metadatos estructurados en JSONB que incluyan como mínimo: discriminador de origen (`source_type` con valor de producto), `product_id`, `category` (nombre en portugués si existe), `category_en` (nombre en inglés si existe), `reference_price` (cuando exista), `stock` e indicador booleano `in_stock`.
- **FR-006**: Los embeddings de los chunks de producto y de las consultas de búsqueda MUST calcularse exclusivamente en `retrieval-service` a través de su puerto de salida `EmbeddingPort` con el modelo configurado (`bge-m3`, 1024 dimensiones por defecto, ADR-0017), enviando los textos en lotes de tamaño configurable.
- **FR-007**: Los metadatos JSONB de los chunks de producto MUST quedar indexados mediante el índice GIN existente (`chunk_metadata_gin_idx`) para soportar consultas filtradas por `source_type`, categoría, precio o disponibilidad en LAB-36 sin migraciones destructivas ni reindexado posterior.

**Idempotencia, concurrencia y ciclo de vida de indexación**

- **FR-008**: La indexación del catálogo MUST ser idempotente: re-ejecutarla sobre los mismos datos no duplica chunks; actualiza los productos cuyos atributos hayan cambiado y elimina del índice los productos que ya no existan en `catalog-service` únicamente cuando el recorrido completo haya terminado con éxito.
- **FR-009**: Si el recorrido de `catalog-service` falla o se interrumpe antes de alcanzar la última página, el sistema MUST NOT purgar los productos previamente indexados, preservando un índice consultable y consistente.
- **FR-010**: La indexación del catálogo MUST estar protegida frente a ejecuciones concurrentes mediante un cerrojo por arriendo en base de datos (patrón `indexing_lock` de ADR-0033), renovado entre lotes para tolerar procesos largos sobre los 32.951 productos y recuperarse automáticamente tras caídas.
- **FR-011**: El sistema MUST exponer un mecanismo invocable (puerto de entrada / caso de uso y operación HTTP documentada en OpenAPI) para disparar la indexación o reindexación del catálogo y consultar su estado/resumen, admitiendo opcionalmente un límite máximo de productos configurable para pruebas rápidas en local y CI.

**Búsqueda de productos en lenguaje natural y aislamiento con políticas/FAQs**

- **FR-012**: `retrieval-service` MUST exponer una capacidad de búsqueda semántica de productos en lenguaje natural (puerto de entrada y operación HTTP documentada en `shoplab-contracts`) que reciba `query` y `limit` (por defecto configurable, acotado entre `1` y `50`), calcule el embedding de `query` con el modelo activo y devuelva los productos más cercanos por similitud de coseno.
- **FR-013**: Cada resultado de búsqueda de producto MUST incluir `product_id`, contenido del chunk, puntuación de similitud y sus metadatos de producto (`category`, `category_en`, `reference_price`, `stock`, `in_stock`).
- **FR-014**: La búsqueda de productos MUST considerar únicamente chunks de origen producto con `embedding IS NOT NULL` y cuyo `embedding_model` coincida con el modelo configurado (ADR-0017).
- **FR-015**: La búsqueda MUST rechazar consultas vacías, compuestas solo por espacios o con parámetros fuera de rango mediante error tipado `422` sin invocar al modelo de embeddings, y devolver `200 OK` con lista vacía cuando no existan chunks de producto elegibles.
- **FR-016**: Las búsquedas de base de conocimiento existentes (`GET /api/knowledge/search` consumidas por `chat-service` y `shoplab-eval` F2) MUST mantenerse aisladas de los chunks del catálogo por defecto (filtrando por tipo de origen), de modo que indexar el catálogo no degrade las métricas RAG de F2 ni rompa la compatibilidad del contrato actual con `chat-service`.
- **FR-017**: El listado administrativo de documentos (`GET /api/documents` de LAB-25) MUST seguir mostrando únicamente los documentos de conocimiento gestionados (políticas y FAQs), sin saturarse con los 32.951 productos individuales.

**Errores tipados, observabilidad y calidad**

- **FR-018**: Todos los fallos de comunicación con `catalog-service`, del modelo de embeddings o de persistencia MUST traducirse a excepciones tipadas (`BusinessException` / `TechnicalException`) con códigos en el catálogo de `retrieval-service` (`SLHD_RETR_*`) y mapearse a respuestas HTTP únicamente en `GlobalExceptionHandler` (Constitución III).
- **FR-019**: El servicio MUST emitir logs estructurados y métricas Micrometer/Prometheus para la indexación del catálogo (productos procesados, lotes, errores, latencia) y para las búsquedas de producto (latencia, resultados devueltos, modelo activo), sin registrar secretos ni volcar contenido masivo de payloads en los logs (Constitución VI).
- **FR-020**: Se MUST incluir pruebas automatizadas deterministas (unitarias, de integración con PostgreSQL + pgvector en Testcontainers y `catalog-service` simulado con WireMock, y pruebas de contrato OpenAPI) sin requerir Ollama real en CI, manteniendo cobertura de líneas JaCoCo ≥ 80 % (Constitución IV).
- **FR-021**: Al incorporar o ampliar endpoints en `retrieval-service`, el contrato OpenAPI en `shoplab-contracts` (`openapi/retrieval/v1/retrieval-api.yaml`) y los stubs de contrato MUST actualizarse y verificarse como productor (ADR-0031, LAB-106/108).

**Fuera de alcance de esta historia**

- **FR-022**: La búsqueda híbrida con texto completo (`tsvector`/GIN + Reciprocal Rank Fusion) pertenece a **LAB-35**.
- **FR-023**: La clasificación de intención y aplicación automática de filtros por metadatos desde el chat pertenecen a **LAB-36**; query rewriting y multi-query a **LAB-37**; reranking con cross-encoder a **LAB-38**; el umbral "no lo sé" a **LAB-40**.
- **FR-024**: La sincronización reactiva por eventos Kafka/Debezium (`catalog.product-changed`) pertenece a **LAB-57**; la invocación de herramientas MCP desde `chat-service` a **LAB-43**; nuevas pantallas Angular quedan fuera de esta historia.

---

### Key Entities *(include if feature involves data)*

- **CatalogProductSnapshot**: Representación inmutable de un producto obtenida desde la API HTTP de `catalog-service` (`productId`, `categoryName`, `categoryNameEn`, `referencePrice`, `stock`, `weightG`, `dimensions`).
- **ProductChunk**: Fragmento indexado en `retrieval-service` correspondiente a un producto del catálogo, compuesto por texto descriptivo normalizado en lenguaje natural, vector (`vector(1024)`), `embedding_model` y metadatos JSONB estructurados (`source_type`, `product_id`, `category`, `category_en`, `reference_price`, `stock`, `in_stock`).
- **CatalogSyncSummary**: Resultado estructurado de una ejecución de indexación del catálogo (estado final, productos leídos, indexados o actualizados, omitidos sin cambios, eliminados, fallidos, modelo de embeddings utilizado, duración y detalle de error si aplica).
- **ProductSearchResult**: Elemento devuelto por una consulta semántica de productos (`productId`, contenido del chunk, puntuación de similitud y metadatos de categoría, precio de referencia y stock).
- **IndexingLease**: Arriendo temporal en base de datos que garantiza la exclusión mutua entre ejecuciones concurrentes de indexación de catálogo.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100 % de los productos publicados por `catalog-service` (32.951 productos del dataset de Olist en entorno completo) se indexan como chunks en `retrieval-service` con vector de 1024 dimensiones, `embedding_model` y metadatos (`source_type`, `product_id`, categoría, precio y stock) leídos exclusivamente desde `GET /api/catalog/products`, con 0 accesos directos al esquema o base de datos `catalog`.
- **SC-002**: Con el modelo multilingüe por defecto (`bge-m3`), la búsqueda `"zapatillas para lluvia"` devuelve productos relevantes en el top-5 (calzado o categorías afines del catálogo) con sus metadatos de categoría y precio presentes y no vacíos.
- **SC-003**: Ejecutar la indexación del catálogo una segunda vez sin cambios en `catalog-service` produce 0 chunks duplicados y mantiene exactamente el mismo número de productos indexados.
- **SC-004**: Las búsquedas de políticas y FAQs del baseline de evaluación F2 (`shoplab-eval`) mantienen sus métricas sin degradación tras indexar el catálogo completo, y `GET /api/documents` conserva el listado limpio de documentos de conocimiento sin mostrar 32.951 entradas de producto.
- **SC-005**: Una búsqueda semántica de productos sobre el catálogo indexado responde en menos de 2 segundos (p95, sin contar el arranque en frío del modelo de embeddings).
- **SC-006**: Las pruebas unitarias, de integración (Testcontainers + WireMock) y de contrato pasan al 100 % en CI de forma determinista sin un servidor de modelos real, manteniendo cobertura JaCoCo ≥ 80 % y 0 violaciones de Checkstyle y PMD.
- **SC-007**: El 100 % de los resultados de búsqueda de productos provienen de chunks de origen producto con `embedding IS NOT NULL` y `embedding_model` igual al modelo configurado.

---

## Assumptions

- **Limitación inherente del dataset Olist (sin títulos ni descripciones)**: El dataset público de Olist no contiene títulos ni descripciones comerciales por producto (verificado en LAB-17 y `specs/LAB-113-catalog-service/validation.md`). La representación textual de cada chunk se construye determinísticamente a partir de la categoría (en portugués e inglés normalizada y enriquecida con términos legibles en español/equivalentes de categoría cuando mejore la recuperación multilingüe para consultas como `"zapatillas para lluvia"`, sin inventar productos ni marcas inexistentes), precio de referencia, disponibilidad y dimensiones. La estrategia exacta de representación textual y su validación empírica con `bge-m3` se concretarán en `research.md` y `plan.md`.
- **Arquitectura multi-repo vigente (ADR-0031, LAB-130)**: El monolito `backend/` ya fue retirado; la implementación de esta historia reside en `shoplab-retrieval-service` (junto con su contrato en `shoplab-contracts` y configuración local/despliegue en `shoplab-infra` y `shoplab-helpdesk` si aplica). Aunque el ticket en Jira conserva la etiqueta histórica `python`, ADR-0017 y ADR-0033 fijan que el cálculo de embeddings y el almacenamiento vectorial pertenecen exclusivamente a `retrieval-service` (Java 21 / Spring Boot 4 / Spring AI 2.0); `ingest` (Python) no calcula embeddings ni accede a la base de datos.
- **Sincronización pull en F3**: La sincronización reactiva por eventos Kafka/Debezium (`catalog.product-changed`) está diferida a LAB-57. En LAB-34 la sincronización es explícita/bajo demanda (y opcionalmente configurable) consumiendo `GET /api/catalog/products` en orden determinista por `product_id ASC`.
- **Dimensión vectorial fija (`vector(1024)`)**: Se reutiliza `bge-m3` (1024 dimensiones) a través de LiteLLM (`LITELLM_KEY_RETRIEVAL`), sin cambios de dimensión ni migración de columna vectorial.
- **Rendimiento de indexación masiva**: Vectorizar 32.951 productos puede tomar varios minutos en hardware local sin GPU; por ello se asume procesamiento por lotes, soporte de reanudación/idempotencia y un límite máximo opcional de productos configurable para pruebas rápidas locales y en CI, validando el catálogo completo en la verificación E2E.
- **Conectividad en `dev` y local**: En `dev` (`shoplab-infra`), la `NetworkPolicy` de `catalog-service` (LAB-113) ya permite tráfico entrante desde `retrieval-service` hacia el puerto 8080; en entorno local multi-repo ambos servicios comparten red Docker Compose.

---

## Dependencies

- **LAB-17**: Carga del dataset Olist con stock sintético determinista (`olist-stock-v1`) y precio de referencia.
- **LAB-21**: Embeddings calculados solo en `retrieval` (`EmbeddingPort`, `embedding_model`, reindexado).
- **LAB-113**: `shoplab-catalog-service` operativo con `GET /api/catalog/products` paginado determinísticamente y contrato OpenAPI en `shoplab-contracts`.
- **LAB-129**: `shoplab-retrieval-service` extraído con base `retrieval`, `pgvector` e `indexing_lock`.
- **Desbloquea a**: **LAB-36** (*Filtros por metadatos según la intención*), que depende directamente de LAB-34.
