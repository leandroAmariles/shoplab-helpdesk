# Investigación (Fase 0): LAB-35 Búsqueda híbrida (vectorial + texto completo)

Resuelve las decisiones que la especificación difirió a `plan.md` (configuración de idioma, parámetros de RRF, valores
iniciales) y las que surgen del código real de `shoplab-retrieval-service`, `shoplab-chat-service`, `shoplab-contracts`
y `shoplab-eval`. Las dos pruebas de concepto de D-1 y D-2 se ejecutaron en un contenedor desechable
`pgvector/pgvector:0.8.7-pg16` (la misma imagen que `infra/docker-compose.yml` y las pruebas Testcontainers).

No quedan marcadores `NEEDS CLARIFICATION`.

---

## D-1. La representación léxica vive en una tabla auxiliar `retrieval.chunk_lexical`, no en una columna de `chunk`

- **Decision**: Crear `retrieval.chunk_lexical (chunk_id uuid PK → chunk.id ON DELETE CASCADE, content_tsv tsvector NOT NULL)`
  con índice GIN, mantenida por un disparador `AFTER INSERT OR UPDATE OF content` sobre `retrieval.chunk`. La migración
  `V8` la rellena con un único `INSERT ... SELECT`.
- **Rationale** (medido con 33.151 chunks con `vector(1024)` y los dos índices HNSW de `V2`/`V6`):

  | Estrategia de relleno | Tiempo | Efecto en índices |
  |---|---|---|
  | Columna nueva `chunk.content_tsv` + `UPDATE` de relleno | **185 s** | índices de `chunk` 518 MB → **688 MB** (el `UPDATE` no es HOT y reinserta cada fila en HNSW) |
  | Tabla auxiliar `chunk_lexical` + `INSERT ... SELECT` | **0,9 s** | `chunk` y sus HNSW intactos; GIN en 78 ms |
  | Columna `GENERATED ... STORED` | no medida | reescribe la tabla con `ACCESS EXCLUSIVE` y reconstruye los HNSW: incumple FR-002 |

  La tabla auxiliar cumple FR-002 (los chunks existentes quedan buscables sin reindexar embeddings ni interrumpir las
  búsquedas vigentes) y evita hinchar el HNSW. El coste es un `JOIN` por clave primaria en la rama léxica.
- **Alternatives rejected**: columna en `chunk` (arriba); `tsvector` calculado en la consulta (`to_tsvector(content)` sin
  índice: recorrido secuencial de 33.151 filas, incumple SC-005); motor externo (descartado por ADR-0002 y FR-024).
- **Risks / Consequences**: el disparador es el único punto que mantiene la coherencia con `content` (FR-001, borde
  "reingesta"); se verifica con una prueba que actualiza, reemplaza y borra chunks. `ON DELETE CASCADE` cubre
  `replaceDocument` (borra e inserta los chunks del documento) y la sincronización de catálogo.

---

## D-2. Configuración de texto completo `shoplab_fts`: `simple` + stop-words en español + normalización explícita de tildes, sin stemming

- **Decision**: Una configuración propia en el esquema `retrieval`, creada en `V8`:
  - diccionario `shoplab_stop` (`TEMPLATE = pg_catalog.simple`, `STOPWORDS = spanish`) para los tipos de token de
    palabra y número;
  - función `retrieval.lexical_normalize(text)` `IMMUTABLE` que aplica `translate` sobre las vocales con tilde, `ñ`,
    `ç` y diéresis (`á→a … ñ→n`), usada **tanto al indexar como al consultar**.
- **Rationale**: el corpus mezcla español (políticas, texto de producto), portugués (categorías de Olist) e inglés
  (`category_en`). Un stemmer de un solo idioma deformaría los otros dos; `simple` conserva siglas, números y plazos
  (`30`, `99.90`, `boleto`) tal como pide el borde "identificadores y números". La normalización explícita evita la
  extensión `unaccent` (no inmutable, y V2 ya muestra que una extensión ausente rompe el arranque).
  Prueba de concepto (resultado real): `devolución`, `DEVOLUCION` y `DEVOLUCIÓN` producen el mismo lexema `devolucion`;
  `con`, `en`, `de`, `la` se descartan; el texto `99.90` se conserva como un solo token.
- **Limitación aceptada**: sin stemming, `devolución` no casa con `devoluciones` ni `devolver`. Eso es justo el hueco que
  cubre la rama vectorial (US1, escenario 2); la medición de SC-001/SC-002 decide si hace falta un paso posterior.
- **Alternatives rejected**: `spanish` (stemming incorrecto para portugués/inglés); `unaccent` (dependencia de
  extensión); configuración por idioma con detección (complejidad no justificada en F3); prefijos `:*` (abren la puerta
  a consultas costosas y a coincidencias espurias).
- **Risks**: el archivo `spanish.stop` viene con PostgreSQL estándar (incluida la imagen `pgvector`); una imagen que lo
  omita hace fallar `V8`, y `ModuleSchemaMigrator` aborta el arranque nombrando el módulo, igual que con `vector`.

---

## D-3. La consulta léxica se construye en SQL con el propio analizador de PostgreSQL

- **Decision**: Los lexemas de la consulta salen de `tsvector_to_array(to_tsvector('shoplab_fts', lexical_normalize(:query)))`,
  se les restan los términos ignorados de la fuente (lista configurable, ver D-5) y se combinan con OR:
  `(SELECT string_agg(quote_literal(l), ' | ') FROM unnest(lexemes) l)::tsquery`. Si no queda ningún lexema, la consulta es
  `NULL` y la rama léxica no devuelve candidatos (FR-007).
- **Rationale**: (a) el texto del usuario nunca se interpreta como operadores: cada lexema va entrecomillado y
  parametrizado (FR-006); la prueba de concepto con `¿aceptan pago con boleto en 30 días? a & b|!c :* 'x` produjo
  `'30' | 'aceptan' | 'b' | 'boleto' | 'c' | 'dias' | 'pago'` sin error; (b) el analizador de PostgreSQL es el mismo en
  índice y consulta, de modo que `99.90`, guiones y siglas coinciden por construcción; (c) OR en lugar de AND porque las
  preguntas del cliente son frases largas y un AND exigiría que el chunk contenga todas las palabras; el ranking por
  `ts_rank_cd` favorece los chunks que cubren más términos próximos.
- **Alternatives rejected**: `plainto_tsquery` (AND, demasiado estricto); `websearch_to_tsquery` (interpreta `or`, `-` y
  comillas: contradice FR-006); tokenizar en Java (el analizador de Java y el de PostgreSQL discrepan en `99.90`,
  `e-mail`, guiones; habría que mantener dos analizadores en paridad).
- **Risks**: una pregunta muy larga genera muchos lexemas; la consulta se acota a 512 caracteres antes de analizarla
  (`shoplab.retrieval.hybrid.max-query-chars`, el endpoint ya admite consultas de hasta 4000 caracteres del chat, ver
  `server.netty.max-initial-line-length`).

---

## D-4. La fusión RRF se hace en Java (dominio puro) sobre dos consultas parametrizadas en paralelo

- **Decision**: `ReciprocalRankFusion` es una función pura de dominio. Cada rama es una consulta SQL propia contra
  PostgreSQL (vectorial: la vigente; léxica: nueva); el caso de uso las ejecuta en paralelo y fusiona las listas.
- **Rationale**: ADR-0002 y la Constitución piden resolver la búsqueda híbrida **en PostgreSQL, sin motor externo**; las
  dos ramas y todos los filtros siguen ejecutándose en SQL y la fusión opera sobre como máximo `2 × candidatos`
  (≤ 400) filas. Hacerlo en Java es lo que permite cumplir FR-004, FR-013 y FR-019, que una consulta SQL única
  (CTE con `FULL OUTER JOIN`) no puede: tiempo máximo y fallo **por rama**, latencia por rama, degradación cuando falla
  el embedding (la rama vectorial ni siquiera llega a SQL) y una prueba unitaria determinista de la fusión (FR-021).
- **Alternatives rejected**: CTE única en SQL (sin métricas ni degradación por rama; si falla una rama, falla todo);
  fusión en `chat-service` (rompería el contrato: el consumidor recibiría dos listas y la lógica quedaría duplicada para
  `shoplab-eval`).
- **Risks**: dos conexiones por petición híbrida (pool de JDBC por defecto, 10); a la escala del proyecto es
  holgado y se verifica con la prueba de latencia de la Fase D. Ver Complexity Tracking del plan.

---

## D-5. Parámetros iniciales (configurables) y desempate

| Parámetro | Valor | Justificación |
|---|---|---|
| Constante de suavizado `k` de RRF | **60** | valor de la literatura (Cormack et al.); `research` no lo reajusta sin evidencia del dataset golden |
| Candidatos por rama | `clamp(limit × 4, 20, 200)` | siempre ≥ `limit` (FR-004) y ≤ `MAX_SEARCH_LIMIT × 4` |
| Tiempo máximo por rama | **5 s** | por encima del p95 objetivo (2 s) pero muy por debajo del tiempo de espera de 60 s del modelo de embeddings |
| Máx. caracteres de consulta léxica | 512 | acota el número de lexemas (D-3) |
| Términos ignorados del catálogo | `producto, catalogo, categoria, precio, referencia, brl, disponibilidad, stock, unidades, agotado` | el texto de cada producto (`CatalogTextFormatter`) repite esas palabras: sin ignorarlas, una consulta con "stock" o "precio" casaría con los 32.951 productos y metería ruido en RRF; los filtros `inStock` y `minPrice/maxPrice` ya cubren esa intención por metadatos |

**Desempate (FR-005)**: puntuación fusionada descendente → mejor posición entre las dos ramas ascendente → identificador
del chunk (UUID, o `productId` en catálogo) ascendente. Orden total y estable entre ejecuciones.

`SC-002` fija un 30 % de mejora como **hipótesis inicial**; se confirma o se corrige con el conjunto léxico curado de la
Fase D antes de declararla cumplida.

---

## D-6. Forma de la consulta de cada rama

- **Rama vectorial**: sin cambios (`JdbcEmbeddingStoreAdapter.search` y `JdbcCatalogChunkStoreAdapter.searchProducts`,
  con `hnsw.iterative_scan = relaxed_order`), pidiendo `candidatos` en lugar de `limit`.
- **Rama léxica** (consulta de dos niveles): la subconsulta interna filtra por `chunk_lexical.content_tsv @@ query`, aplica
  la misma elegibilidad (`embedding IS NOT NULL`, `embedding_model = :model`, `source_type`) y **los mismos
  predicados de filtros de LAB-36**, ordena por `ts_rank_cd(content_tsv, query, 1) DESC, chunk_id` y limita a
  `candidatos`; la consulta externa calcula la similitud de coseno solo para esas filas
  (`1 - (embedding <=> :queryVector)`).
- **Por qué dos niveles**: sin ellos PostgreSQL podría evaluar la distancia sobre todas las filas que casan (miles de
  productos para una categoría común) antes de ordenar. Se verifica con `EXPLAIN` en la prueba de integración, como se hizo
  en LAB-36.
- **Por qué `ts_rank_cd` con normalización `1`**: premia la cobertura y proximidad de los términos y divide por el
  logaritmo de la longitud, de modo que un chunk largo o repetitivo no domina (borde correspondiente). RRF solo usa la
  **posición**, nunca la puntuación bruta.
- **Reutilización**: los predicados de filtro (`topic`, `type`, `category`, precio, stock) hoy están duplicados en
  `JdbcEmbeddingStoreAdapter` y `JdbcCatalogChunkStoreAdapter`. Se extraen a un único componente `ChunkFilterSql` que
  usan las tres consultas; así FR-008 ("ambas ramas aplican exactamente los mismos filtros") se cumple por construcción.
- **Cosine en la rama léxica**: se calcula porque el vector de la consulta ya existe; evita que `chat-service` tenga que
  decidir qué hacer con hits sin similitud (FR-016). Solo falta en modo degradado (D-8).

---

## D-7. Contrato HTTP: parámetro `searchMode` y campos aditivos

- **Decision**: parámetro opcional `searchMode` (`VECTOR` por defecto | `HYBRID`) en `GET /api/knowledge/search` y
  `GET /api/knowledge/products/search`. En modo `VECTOR` (o sin el parámetro) la respuesta es **byte a byte la actual**
  (los campos nuevos se omiten, `@JsonInclude(NON_NULL)`), lo que cumple SC-004. En modo `HYBRID` se añaden a cada hit
  `fusedScore` y `branches` (`VECTOR`, `LEXICAL`) y a la respuesta `mode`, `degraded`, `degradationReason`,
  `vectorCandidates` y `lexicalCandidates`.
- **`score` no cambia de significado**: sigue siendo la similitud de coseno (y sigue siendo `required`). Cambiarlo a
  `fusedScore` rompería los umbrales de `chat-service` y el criterio de compatibilidad de
  `scripts/check-openapi-compatibility.sh`.
- **Modo degradado**: no hay vector de consulta, así que `score` vale `0.0` y `degraded = true`; el consumidor **debe**
  mirar `degraded` antes de interpretar `score`. Se documenta en el contrato. (Hacer `score` anulable rompería la
  compatibilidad de respuesta del contrato.)
- **Error nuevo**: `SLHD_RETR_00015 INVALID_SEARCH_MODE` (422) para un valor desconocido, validado antes de invocar el
  modelo de embeddings (FR-012). La consulta vacía sigue siendo `SLHD_RETR_00009`.
- **Alternatives rejected**: endpoint nuevo `/api/knowledge/hybrid-search` (duplica contrato, gateway y cliente);
  `mode` en minúsculas (el contrato ya usa `KNOWLEDGE|PRODUCT` en mayúsculas para `sourceType`).

---

## D-8. Degradación

| Situación | Resultado |
|---|---|
| El modelo de embeddings falla, agota el tiempo o excede presupuesto (`SLHD_RETR_00006/00007/00010`) y la rama léxica tiene términos | `200`, solo léxico, `degraded=true`, `degradationReason = EMBEDDING_*` |
| El modelo de embeddings falla y la consulta no tiene lexemas utilizables | error tipado vigente de embeddings (no hay ninguna rama disponible) |
| Dimensión de vector incorrecta (`SLHD_RETR_00008`) | **no** se degrada: es un defecto de configuración que debe verse |
| La rama léxica falla o agota el tiempo y la vectorial responde | `200`, solo vectorial, `degraded=true`, `degradationReason = LEXICAL_*` |
| Fallan ambas ramas o la base | error tipado vigente (`SLHD_DBAS_00001`, `SLHD_RETR_0000x`), nunca `500` genérico |

Cada degradación incrementa `retrieval.search.hybrid.degraded{reason}` y deja un log estructurado sin texto de consulta.

---

## D-9. `chat-service`: modo por configuración, umbrales sobre coseno, degradación sin umbral

- **Decision**: `shoplab.chat.rag.search-mode` (`VECTOR` por defecto | `HYBRID`, `SHOPLAB_CHAT_RAG_SEARCH_MODE`) y un
  parámetro `searchMode` más en `KnowledgeSearchApi`. `KnowledgeContextPort` gana
  `retrieveContext(question, limit, filters, mode)` que devuelve `RetrievedContext(fragments, mode, degraded, candidates)`;
  la implementación por defecto delega en `retrieve(...)`, de modo que los adaptadores y dobles de prueba actuales siguen
  compilando (mismo patrón que LAB-36).
- **Umbrales**: `similarity-threshold` (0,60) y `product-similarity-threshold` (0,45) siguen evaluándose sobre `score`
  (coseno), también en modo híbrido (FR-016). Si `degraded = true` no existe coseno: `ContextSelector` conserva los
  `topK` primeros por posición y la métrica `shoplab.chat.retrieval.search{degraded="true"}` lo hace visible.
- **Relajación de LAB-36 y `SmallTalk`**: sin cambios; el modo solo viaja como parámetro de las dos llamadas
  (filtrada y relajada). Una búsqueda híbrida con filtros que da `0` resultados activa la misma relajación de un paso.
- **Riesgo conocido**: un chunk recuperado solo por la rama léxica con coseno por debajo del umbral se descarta en el
  chat. La medición de recuperación (LAB-28) mide el orden **antes** del umbral y no lo vería; por eso la puerta de la
  Fase D incluye también la evaluación de calidad (`quality`) en ambos modos. Si la evidencia lo exige, se añade un
  umbral propio del modo híbrido por `/loop-spec`, no antes (YAGNI).

---

## D-10. Evaluación: cómo se compara contra solo vectorial (criterio de aceptación de Jira)

- **Decision**: `shoplab-eval` añade `--search-mode {vector,hybrid}` al comando `retrieval`, lo envía como `searchMode` a
  la búsqueda y lo guarda en `retrieval_config.search_mode` del historial (LAB-31), de modo que
  `queries/06-compare-parameters.sql` (que ya compara `retrieval_config`) muestra el modo de cada ejecución y las dos son
  comparables con el mismo índice y dataset (FR-017). La API del historial rechaza hoy las claves desconocidas
  (`additionalProperties: false` en `RetrievalConfigRequest` de `eval-api.yaml` y `UnknownProperty.reject` en
  `shoplab-eval-service`), por lo que el campo se añade de forma opcional en el contrato y en ese servicio; el valor se
  guarda en la columna JSON `retrieval_config`, **sin migración de base de datos**.
- **`quality` no lleva la opción**: esa medición ejecuta el chat real, cuyo modo es configuración de `chat-service`
  (`SHOPLAB_CHAT_RAG_SEARCH_MODE`). Las dos ejecuciones de calidad se distinguen por `--run-id` y se documentan en
  `validation.md`; registrar el modo del chat en `GET /api/eval/settings` exigiría tocar también `chat-service` y queda
  fuera de esta historia (FR-017 pide el modo solo para la medición de recuperación).
- **Conjunto léxico curado (SC-002)**: `shoplab-eval/golden-lexical.jsonl`, mismo formato que `golden.jsonl` (el cargador
  y las métricas se reutilizan), con ~25 consultas sensibles a léxico (término literal, sigla, plazo `30 días`,
  `boleto`, nombre de política) y ~10 parafraseadas de control. Se mide en ambos modos con
  `retrieval --golden golden-lexical.jsonl`.
- **Puerta (Constitución V)**: evidencia en `specs/LAB-35-hybrid-search/validation.md` con las tablas hit rate@k, recall@k y
  MRR de las dos ejecuciones sobre `golden.jsonl` (120 casos) y sobre el conjunto léxico, más la comparación de calidad.
  El modo híbrido no se activa por defecto en `dev` si SC-001 muestra degradación.
- **Alternatives rejected**: medir con un script ad hoc (no deja rastro en el historial); comparar a ojo (no reproducible).

---

## D-11. Observabilidad (bajo cardinalidad, sin texto de consulta)

| Servicio | Métrica / atributo | Etiquetas (valores acotados) |
|---|---|---|
| retrieval | `retrieval.search.hybrid` (contador) | `source_type`, `outcome` = `fused` \| `degraded_lexical_only` \| `degraded_vector_only` |
| retrieval | `retrieval.search.hybrid.branch.duration` (timer) | `branch` = `vector` \| `lexical`, `source_type` |
| retrieval | `retrieval.search.hybrid.contribution` (contador por hit devuelto) | `source_type`, `contribution` = `vector_only` \| `lexical_only` \| `both` |
| retrieval | `retrieval.search.hybrid.degraded` (contador) | `reason` |
| chat | `shoplab.chat.retrieval.search` (contador) | `mode` = `vector` \| `hybrid`, `degraded` = `true` \| `false` |
| chat | atributos Langfuse (LAB-64) | `retrieval_mode`, `retrieval_degraded`, `retrieval_vector_candidates`, `retrieval_lexical_candidates` |

Las métricas y logs nunca incluyen la consulta (Constitución VI); `X-Request-Id` y `traceparent` se propagan como hoy.

---

## D-12. Despliegue y orden de integración

- **Migración `V8`** en `db/migration/retrieval/`, aditiva, tras `V7` (LAB-36). Sin `CONCURRENTLY` (Flyway por módulo corre
  en transacción): el `INSERT ... SELECT` de relleno y el `CREATE INDEX` del GIN toman bloqueos que **no** bloquean la
  lectura (el GIN bloquea escrituras durante ~80 ms a esta escala), así que las búsquedas vigentes siguen respondiendo.
- **Orden entre repos**: `shoplab-contracts` → `shoplab-retrieval-service` → `shoplab-chat-service` →
  `shoplab-eval-service` y `shoplab-eval` → `shoplab-infra`/compose y documentación. `shoplab-eval-service` está hoy en
  `feature/LAB-130-eval-service-extraction`: el cambio (un campo opcional) se hace tras integrarla. `chat-service` solo envía `searchMode` cuando está configurado en
  `HYBRID`, así que un `retrieval-service` aún sin LAB-35 no se ve afectado mientras el valor sea `VECTOR`.
- **Dependencia de LAB-36**: los repos de servicio están hoy en `feature/LAB-36-intent-metadata-filters`. LAB-35 reutiliza
  `MetadataFilterCriteria`, `MetadataFilterValidator` y el contrato filtrado; sus ramas deben crearse desde `main` **tras
  integrar LAB-36** (o desde la rama de LAB-36 con rebase posterior).
- **ADR**: nuevo ADR de la decisión (tabla auxiliar, configuración `shoplab_fts`, fusión en la aplicación). Se numera con
  el siguiente libre al integrar; LAB-36 puede haber reservado el 0037.
