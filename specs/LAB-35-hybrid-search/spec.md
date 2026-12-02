# Feature Specification: LAB-35 Búsqueda híbrida (vectorial + texto completo)

**Feature Branch**: `feature/LAB-35-hybrid-search`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "LAB-35 — F3-02 Búsqueda híbrida (vectorial + texto completo), Epic LAB-4 (F3 · Retrieval avanzado). Criterios de aceptación de Jira: (1) `tsvector` con índice GIN; (2) fusión por Reciprocal Rank Fusion; (3) comparada contra solo vectorial con las métricas de F2. Depende de LAB-21 y LAB-28. El alcance complementario (compatibilidad, filtros, degradación, observabilidad, documentación) se toma de LAB-34 (FR-022), LAB-36 (FR-022) y ADR-0002 (ver Assumptions)."

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Recuperar coincidencias exactas que la búsqueda vectorial pierde (Priority: P1)

Como cliente de ShopLab que usa `/chat`, quiero que el asistente encuentre el fragmento correcto también cuando mi pregunta contiene términos literales —el nombre de una política, una sigla, un plazo exacto (`"30 días"`), un método de pago (`"boleto"`) o el nombre de una categoría de producto— que la similitud semántica sola puede ordenar por debajo de fragmentos solo "parecidos".

Para ello, `retrieval-service` MUST ofrecer una búsqueda híbrida: ejecuta en paralelo la búsqueda vectorial vigente (similitud de coseno sobre `pgvector`) y una búsqueda léxica de texto completo sobre el contenido de los chunks, y fusiona ambas listas en un único ranking mediante Reciprocal Rank Fusion (RRF).

**Why this priority**: Es el núcleo de la historia y el motivo por el que existe en F3: la búsqueda vectorial falla con términos raros, siglas y expresiones literales, y la léxica falla con paráfrasis; combinarlas mejora la recuperación sin cambiar el modelo de embeddings.

**Independent Test**: Contra PostgreSQL 16 + `pgvector` en Testcontainers con un corpus curado (políticas/FAQs y productos), ejecutar consultas "sensibles a léxico" (término literal presente en un solo chunk) y consultas parafraseadas, y comprobar que el modo híbrido devuelve el chunk esperado en una posición igual o mejor que el modo solo vectorial en todos los casos y estrictamente mejor en los casos léxicos.

**Acceptance Scenarios**:

1. **Given** un chunk de política que contiene literalmente `"boleto bancário"` y otros chunks semánticamente cercanos pero sin ese término, **When** se busca `"¿aceptan pago con boleto?"` en modo híbrido, **Then** el chunk con el término literal aparece en una posición igual o mejor que en la búsqueda solo vectorial.
2. **Given** una consulta parafraseada sin términos compartidos con el chunk relevante (por ejemplo `"¿puedo devolver lo que compré?"` frente a un texto sobre "reembolsos y devoluciones"), **When** se busca en modo híbrido, **Then** el chunk relevante sigue recuperándose gracias a la rama vectorial y no se pierde por la ausencia de coincidencia léxica.
3. **Given** un chunk que aparece en ambas ramas (vectorial y léxica), **When** se fusionan los resultados, **Then** aparece una sola vez en la lista final, con mejor puntuación fusionada que un chunk que solo aparece en una rama a la misma posición.
4. **Given** los mismos datos y la misma consulta, **When** se ejecuta la búsqueda híbrida dos veces, **Then** el orden y las puntuaciones de la lista final son idénticos (desempate determinista).
5. **Given** una consulta sin ninguna coincidencia léxica (todos los términos fuera del corpus o solo palabras vacías), **When** se busca en modo híbrido, **Then** el resultado equivale al de la búsqueda solo vectorial y no falla ni queda vacío.
6. **Given** un parámetro `limit` válido, **When** se ejecuta la búsqueda híbrida, **Then** la lista final contiene como máximo `limit` chunks únicos, ordenados por puntuación fusionada descendente.

---

### User Story 2 - Mantener filtros, aislamiento y compatibilidad en la búsqueda híbrida (Priority: P1)

Como desarrollador de `retrieval-service` y `chat-service`, quiero que la búsqueda híbrida respete exactamente las mismas reglas que la vectorial —filtros por metadatos de LAB-36, aislamiento entre `KNOWLEDGE` y `PRODUCT`, invariante del modelo de embeddings (ADR-0017) y validación con `422`— y que los clientes existentes no noten ningún cambio salvo que pidan explícitamente el modo híbrido.

**Why this priority**: Sin esta garantía la búsqueda híbrida podría filtrar productos dentro de respuestas de política (o viceversa), degradar las métricas de F2 (Constitución V) o romper a `chat-service`, `shoplab-eval` y la pantalla de administración.

**Independent Test**: Con chunks `KNOWLEDGE` y `PRODUCT` coexistiendo, ejecutar búsquedas híbridas con y sin filtros de LAB-36 y comparar los conjuntos elegibles de ambas ramas; ejecutar las llamadas existentes sin parámetros nuevos y comprobar respuesta idéntica a la previa a LAB-35.

**Acceptance Scenarios**:

1. **Given** una búsqueda híbrida con `sourceType = KNOWLEDGE` (y opcionalmente `topics` o `documentType`), **When** se ejecuta, **Then** ambas ramas operan solo sobre chunks `KNOWLEDGE` que cumplen todos los filtros y ningún chunk `PRODUCT` aparece en el resultado.
2. **Given** una búsqueda híbrida con `sourceType = PRODUCT` y filtros (`category`, `minPrice`/`maxPrice`, `inStock`), **When** se ejecuta, **Then** el resultado contiene exclusivamente productos que cumplen todas las condiciones, incluidos los que solo coinciden por la rama léxica.
3. **Given** chunks pendientes de vectorizar o generados con otro modelo de embeddings, **When** se ejecuta una búsqueda híbrida, **Then** ninguna de las dos ramas devuelve esos chunks (el conjunto elegible es el mismo que el de la búsqueda vectorial, ADR-0017).
4. **Given** llamadas existentes a `GET /api/knowledge/search` y `GET /api/knowledge/products/search` sin el parámetro de modo, **When** se ejecutan tras LAB-35, **Then** su comportamiento y su contrato de respuesta son exactamente los previos (búsqueda solo vectorial).
5. **Given** un resultado híbrido, **When** `chat-service` lo recibe, **Then** cada fragmento conserva su similitud de coseno con la consulta (también los recuperados solo por la rama léxica, mientras el modelo de embeddings esté disponible) además de la puntuación fusionada, de modo que los umbrales de similitud y la relajación de filtros de LAB-36 siguen siendo evaluables.
6. **Given** un valor de modo desconocido o una consulta vacía o solo espacios, **When** llega la petición, **Then** `retrieval-service` la rechaza con error tipado `422` (`SLHD_RETR_*`) sin invocar el modelo de embeddings.
7. **Given** una combinación válida de modo, consulta y filtros que no coincide con ningún chunk, **When** se ejecuta, **Then** la respuesta es `200 OK` con lista vacía, nunca `500`.

---

### User Story 3 - Usar la búsqueda híbrida en el chat sin degradar la calidad (Priority: P1)

Como cliente que pregunta por `/chat`, quiero que las respuestas se apoyen en el mejor contexto recuperado, y como equipo quiero comprobar con la evaluación automática de F2 que la búsqueda híbrida no empeora y, donde corresponde, mejora la recuperación.

`chat-service` MUST poder pedir el modo híbrido a `retrieval-service` mediante configuración externalizada y conservar íntegros el contrato SSE (`sources`, `token`, `done`, `error`), las citas `[n]`, el enrutado por intención de LAB-36 y la vía `SmallTalk` de LAB-114. La activación por defecto en `dev` queda condicionada al resultado de la evaluación.

**Why this priority**: Conecta la capacidad con el valor de usuario y aplica el principio de RAG guiado por evaluación: un cambio de recuperación sin resultado de evaluación se rechaza (Constitución V).

**Independent Test**: Ejecutar la medición de recuperación de LAB-28 (hit rate@k, recall@k, MRR) sobre el dataset golden en modo vectorial y en modo híbrido, con el mismo índice y la misma configuración, y comparar los CSV; enviar preguntas de `POLICY`, `PRODUCT` y `ORDER` por `POST /api/chat` con el modo activado y desactivado.

**Acceptance Scenarios**:

1. **Given** el modo híbrido habilitado por configuración en `chat-service`, **When** el cliente envía una pregunta real por `POST /api/chat`, **Then** `chat-service` solicita la búsqueda híbrida con los filtros de intención de LAB-36 y transmite la respuesta con citas `[n]` y evento `sources` compatibles con el frontend actual.
2. **Given** el modo híbrido deshabilitado (valor por defecto hasta validar la evaluación), **When** el cliente envía cualquier pregunta, **Then** `chat-service` ejecuta exactamente el flujo previo a LAB-35.
3. **Given** el dataset golden de F2, **When** se ejecuta la medición de recuperación en ambos modos con el mismo índice, **Then** el hit rate@k, el recall@k y el MRR del modo híbrido son iguales o superiores a los del modo vectorial en el resumen global, y el informe de comparación queda registrado como evidencia.
4. **Given** una conversación con memoria (LAB-24), **When** llega un seguimiento corto, **Then** la búsqueda híbrida usa la misma consulta resuelta que usaría la búsqueda vectorial, sin cambiar el tratamiento de memoria.
5. **Given** un fallo o timeout del modelo de embeddings durante una búsqueda híbrida, **When** la rama léxica sí está disponible, **Then** el servicio degrada a resultados solo léxicos, lo registra con causa tipada y una métrica de degradación, y no devuelve `500`; si ambas ramas fallan, devuelve el error tipado habitual.

---

### User Story 4 - Observabilidad, contratos y pruebas deterministas (Priority: P2)

Como operador o desarrollador, quiero ver qué rama aportó cada resultado, la latencia de cada rama y las degradaciones; tener el contrato actualizado en `shoplab-contracts`; y contar con pruebas deterministas en CI sin Ollama real.

**Why this priority**: Hace operable y verificable la capacidad (Constitución IV y VI, ADR-0031) sin bloquear el valor funcional de las historias anteriores.

**Independent Test**: Ejecutar las suites de `retrieval-service` y `chat-service` en CI y verificar métricas Micrometer, ausencia de texto de consulta en logs y métricas, cobertura y contratos.

**Acceptance Scenarios**:

1. **Given** cada búsqueda híbrida, **When** termina, **Then** se emiten métricas Micrometer de cardinalidad acotada (modo, aporte por rama —solo vectorial, solo léxica, ambas—, latencia por rama y degradaciones) y logs estructurados correlacionados con `X-Request-Id`, sin registrar el texto de la consulta ni secretos.
2. **Given** el envío de trazas a Langfuse habilitado (LAB-64), **When** termina el turno de chat, **Then** la traza de recuperación registra el modo usado y el número de candidatos por rama, de forma aditiva y compatible hacia atrás.
3. **Given** el parámetro de modo y los campos nuevos de resultado, **When** se publican en `shoplab-contracts` (`openapi/retrieval/v1/retrieval-api.yaml`), **Then** los contratos de productor (`retrieval-service`) y consumidor (`chat-service`) pasan la verificación con Spring Cloud Contract.
4. **Given** la ejecución de CI en `retrieval-service` y `chat-service`, **When** corren las pruebas unitarias, de integración (Testcontainers `pgvector`, WireMock) y de contrato, **Then** todas pasan sin Ollama real, con cobertura de líneas JaCoCo ≥ 80 % y cero violaciones de Checkstyle y PMD.

---

### Edge Cases

- **Consulta con caracteres especiales o sintaxis de consulta de texto completo** (`"a & b | !c"`, comillas sin cerrar, `:*`): se trata siempre como texto libre; nunca falla ni permite inyectar operadores y se ejecuta con consultas parametrizadas.
- **Consulta compuesta solo por palabras vacías o muy corta** (`"de la"`, `"ok"`): la rama léxica aporta cero candidatos y el resultado equivale al vectorial.
- **Español, portugués, tildes y mayúsculas**: `"devolução"`, `"devolucion"` y `"DEVOLUCIÓN"` se normalizan de forma que la rama léxica los trate de manera consistente; el corpus mezcla español (políticas) y portugués/inglés (categorías de Olist).
- **Identificadores y números** (`product_id`, `"30 días"`, `"R$ 99"`): son términos literales válidos para la rama léxica y no deben descartarse como ruido.
- **Chunk muy largo o repetitivo**: la frecuencia de un término no debe dominar el ranking fusionado; RRF usa solo posiciones, no puntuaciones brutas.
- **Empates de puntuación fusionada**: se desempatan de forma determinista y estable entre ejecuciones.
- **Catálogo de 32.951 productos indexado junto al corpus de políticas**: la rama léxica no debe degradar la latencia de búsquedas `KNOWLEDGE` ni devolver productos en ellas.
- **Cambio de modelo de embeddings** (ADR-0017): el índice léxico no depende del modelo, pero el conjunto elegible sigue limitado a chunks vectorizados con el modelo activo.
- **Chunks existentes sin índice léxico**: tras la migración deben quedar buscables sin reindexar embeddings ni reingestar documentos.
- **Reingesta o actualización de un chunk**: su representación léxica se actualiza junto con su contenido y nunca queda desfasada.
- **Embeddings no disponibles**: ver degradación a solo léxico (US3, escenario 5).

---

## Requirements *(mandatory)*

### Functional Requirements

**Búsqueda léxica y fusión (`retrieval-service`)**

- **FR-001**: `retrieval-service` MUST mantener, para cada chunk de `retrieval.chunk`, una representación léxica del contenido indexada para texto completo (`tsvector` con índice GIN, ADR-0002) que se actualice automáticamente cuando cambie el contenido del chunk.
- **FR-002**: La migración MUST dejar buscables por texto completo todos los chunks ya existentes (políticas/FAQs y los 32.951 productos de LAB-34) sin reindexar embeddings ni reingestar documentos, y sin interrumpir la disponibilidad de las búsquedas vigentes.
- **FR-003**: `retrieval-service` MUST ofrecer un modo de búsqueda híbrido que ejecute la rama vectorial vigente y una rama léxica de texto completo, cada una con su lista de candidatos ordenada, y los fusione con Reciprocal Rank Fusion en una única lista sin duplicados.
- **FR-004**: La constante de suavizado de RRF y el número de candidatos pedidos a cada rama MUST ser configurables externamente con valores por defecto documentados, y el número de candidatos por rama MUST ser mayor o igual que `limit`.
- **FR-005**: La fusión MUST ser determinista: mismos datos y misma consulta producen el mismo orden y las mismas puntuaciones, con un criterio de desempate estable.
- **FR-006**: La consulta del usuario MUST convertirse en consulta léxica de forma segura (texto libre, sin operadores interpretables, normalizada para tildes y mayúsculas, soportando español y portugués) y ejecutarse únicamente con consultas parametrizadas.
- **FR-007**: Cuando la rama léxica no produzca candidatos, el resultado MUST ser equivalente al de la búsqueda solo vectorial; cuando la rama vectorial no produzca candidatos y la léxica sí, el resultado MUST contener los candidatos léxicos elegibles.

**Filtros, aislamiento y compatibilidad**

- **FR-008**: Ambas ramas MUST aplicar el mismo conjunto de filtros de LAB-36 (`sourceType`, `topics`, `documentType`, `category`, `minPrice`, `maxPrice`, `inStock`) y operar sobre el mismo conjunto elegible: `embedding IS NOT NULL` y `embedding_model` igual al modelo activo (ADR-0017).
- **FR-009**: La búsqueda híbrida MUST preservar el aislamiento: una consulta con `sourceType = KNOWLEDGE` jamás devuelve chunks `PRODUCT` y viceversa, y las búsquedas de conocimiento no devuelven productos aunque el catálogo esté completo.
- **FR-010**: El modo de búsqueda MUST seleccionarse mediante un parámetro opcional de `GET /api/knowledge/search` y `GET /api/knowledge/products/search`; cuando se omita, MUST aplicarse el comportamiento previo (solo vectorial) sin ningún cambio en el contrato de respuesta.
- **FR-011**: Cada resultado híbrido MUST conservar los campos vigentes (incluida la similitud de coseno con la consulta, también para los chunks recuperados solo por la rama léxica) y añadir de forma aditiva la puntuación fusionada y la indicación de qué rama(s) lo aportaron. En modo degradado a solo léxico (FR-013) no existe vector de consulta: la respuesta lo indica y la similitud no es evaluable.
- **FR-012**: Los parámetros inválidos (modo desconocido, consulta vacía o solo espacios, filtros fuera de lista blanca, `limit` fuera de rango) MUST rechazarse con error tipado `422` (`SLHD_RETR_*`) sin invocar el modelo de embeddings; una combinación válida sin coincidencias MUST responder `200 OK` con lista vacía.
- **FR-013**: Ante fallo o timeout del modelo de embeddings, el modo híbrido MUST degradar a resultados solo léxicos, indicando la degradación en la respuesta de forma aditiva y registrándola con causa tipada; si fallan ambas ramas MUST devolverse el error tipado vigente, nunca un `500` genérico.

**Chat y evaluación**

- **FR-014**: `chat-service` MUST poder solicitar el modo híbrido por configuración externalizada (conmutable por variable de entorno sin recompilar), combinándolo con los filtros por intención de LAB-36; con la opción deshabilitada MUST ejecutar el flujo previo sin cambios.
- **FR-015**: El contrato SSE de `POST /api/chat` (`sources`, `token`, `done`, `error`), las citas `[n]`, la memoria de LAB-24 y la vía `SmallTalk` de LAB-114 MUST permanecer sin cambios; no se modifican `shoplab-frontend` ni `shoplab-gateway`.
- **FR-016**: Los umbrales de similitud y la relajación de filtros de LAB-36 en `chat-service` MUST seguir evaluándose sobre la similitud de coseno y no sobre la puntuación fusionada, que no es comparable con ella.
- **FR-017**: La medición de recuperación de LAB-28 MUST poder ejecutarse en modo vectorial y en modo híbrido sobre el mismo índice y dataset golden, registrando el modo usado en sus parámetros para que ambos resultados sean comparables; la activación por defecto del modo híbrido en `dev` MUST quedar condicionada a que esa comparación no muestre degradación (Constitución V).

**Errores, observabilidad y calidad**

- **FR-018**: Todos los errores MUST traducirse a excepciones tipadas mapeadas a HTTP únicamente en `GlobalExceptionHandler`, propagando `X-Request-Id` y `traceparent` (Constitución III).
- **FR-019**: Ambos servicios MUST emitir métricas Micrometer/Prometheus de cardinalidad acotada (modo, aporte por rama, latencia por rama, degradaciones), logs estructurados y atributos de traza Langfuse (modo, candidatos por rama) sin registrar el texto de las consultas ni secretos (Constitución VI).
- **FR-020**: El parámetro de modo y los campos nuevos de resultado MUST documentarse en `shoplab-contracts` (`openapi/retrieval/v1/retrieval-api.yaml`) y verificarse con Spring Cloud Contract productor/consumidor.
- **FR-021**: La implementación MUST incluir pruebas deterministas en CI sin Ollama real (unitarias de fusión RRF y de normalización de consulta; integración con Testcontainers `pgvector` y WireMock; contrato; comparación de modos con el dataset golden), con cobertura de líneas JaCoCo ≥ 80 % y cero violaciones de Checkstyle y PMD (Constitución IV).
- **FR-022**: La documentación (`docs/mapa-servicios.md`, `docs/base-conocimiento.md` y un ADR de la decisión de búsqueda híbrida) MUST actualizarse para reflejar que la búsqueda híbrida deja de estar "prevista" y explicar el modo, sus parámetros y cómo interpretar la comparación de evaluación.

**Fuera de alcance de esta historia**

- **FR-023**: Query rewriting y multi-query (**LAB-37**), reranking con cross-encoder (**LAB-38**), umbral explícito de rechazo `"no lo sé"` con oferta de agente humano (**LAB-40**), y el clasificador ML de intención (**LAB-120**/**LAB-121**) no forman parte de LAB-35.
- **FR-024**: No se cambia el modelo de embeddings, la estrategia de troceado, el esquema de metadatos ni la pantalla de administración; tampoco se introduce un motor de búsqueda externo (el texto completo se resuelve en la misma base PostgreSQL, ADR-0002).

---

### Key Entities *(include if feature involves data)*

- **Chunk (ampliado)**: Fragmento ya existente en `retrieval.chunk` al que se añade una representación léxica derivada de su contenido, siempre coherente con él.
- **SearchMode**: Modo de búsqueda solicitado: solo vectorial (por defecto, comportamiento previo) o híbrido.
- **HybridSearchResult**: Fragmento recuperado con los campos vigentes (incluida la similitud de coseno) más la puntuación fusionada (RRF) y la(s) rama(s) que lo aportaron.
- **RankFusionSettings**: Configuración de la fusión: constante de suavizado de RRF, candidatos por rama y tiempo máximo por rama.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Sobre el dataset golden de F2 con el mismo índice, el hit rate@k, el recall@k y el MRR del modo híbrido son **iguales o superiores** a los del modo vectorial para los valores de k por defecto (1, 3 y 5), con **0 % de degradación** en el resumen global.
- **SC-002**: Sobre un conjunto curado de consultas sensibles a léxico (término literal, sigla, plazo, método de pago, categoría), el modo híbrido coloca el chunk esperado en mejor posición que el modo vectorial en **al menos el 30 %** de los casos y **nunca en peor posición** en las consultas parafraseadas de control.
- **SC-003**: El **100 %** de las búsquedas híbridas con filtros devuelve únicamente chunks que cumplen todas las condiciones, con **0 % de fuga** entre `KNOWLEDGE` y `PRODUCT` y 100 % de chunks vectorizados con el modelo activo.
- **SC-004**: Las llamadas sin el parámetro de modo conservan el **100 %** de compatibilidad hacia atrás (respuestas idénticas a las previas a LAB-35) y `POST /api/chat` mantiene el contrato SSE sin cambios.
- **SC-005**: La búsqueda híbrida mantiene una latencia **p95 < 2 segundos** (excluyendo el arranque en frío del modelo de embeddings) con los 32.951 productos y el corpus de políticas indexados, y no empeora la latencia p95 de las búsquedas en modo vectorial.
- **SC-006**: El **100 %** de las entradas inválidas se rechaza con `422` sin invocar al modelo de embeddings, y el **100 %** de los fallos simulados del modelo de embeddings con la rama léxica disponible degrada a resultados léxicos sin errores `500`.
- **SC-007**: El **100 %** de las pruebas unitarias, de integración y de contrato pasa en CI sin Ollama real, con cobertura ≥ 80 %, 0 violaciones de Checkstyle/PMD y **0 filtraciones** del texto de las consultas o de secretos en logs y métricas.
- **SC-008**: Tras la migración, el **100 %** de los chunks existentes es localizable por texto completo sin reindexar embeddings, y dos ejecuciones consecutivas de la misma consulta devuelven resultados idénticos.

---

## Assumptions

- **Fuente del alcance**: Los tres criterios de aceptación de Jira (LAB-35, 5 puntos, Epic LAB-4 · F3, sprint 27) se verificaron el 2026-12-02 y quedan cubiertos así: `tsvector` + GIN → FR-001/FR-002; fusión RRF → FR-003 a FR-005; comparación contra solo vectorial con métricas de F2 → FR-017, US3 escenario 3 y SC-001. El resto del alcance (compatibilidad hacia atrás, filtros de LAB-36, degradación ante fallo de embeddings, observabilidad, contratos y documentación) no figura en Jira: se deduce de LAB-34 (FR-022), LAB-36 (FR-022), ADR-0002 y `docs/mapa-servicios.md`, y es el candidato a recorte si se quiere ceñir la historia estrictamente a Jira.
- **Texto completo en PostgreSQL**: La rama léxica usa el texto completo nativo de PostgreSQL (`tsvector` + GIN) y su ranking propio, que no es BM25 estricto; `docs/mapa-servicios.md` menciona BM25 de forma genérica y se corregirá en la documentación (FR-022).
- **Opt-in y compatibilidad**: El modo híbrido es opcional por petición y el valor por defecto de la API sigue siendo solo vectorial; en `chat-service` queda deshabilitado hasta que la evaluación (FR-017) confirme que no degrada, momento en que se activa por defecto en local y `dev`.
- **Conjunto elegible común**: Ambas ramas se restringen a chunks vectorizados con el modelo activo para que la fusión compare listas sobre el mismo universo y se respete ADR-0017, aunque la rama léxica no necesite embeddings.
- **Parámetros iniciales de RRF**: Se parte de los valores habituales de la literatura (constante de suavizado 60, candidatos por rama superiores a `limit`); `plan.md` fijará los valores y `research.md` los justificará con el dataset golden.
- **Configuración de idioma del texto completo**: Se difiere a `plan.md` la elección de la configuración de análisis léxico (neutra frente a por idioma) y del tratamiento de tildes, dado que el corpus mezcla español, portugués e inglés.
- **Arquitectura multi-repo (ADR-0031, LAB-130)**: Los cambios se reparten entre `shoplab-contracts`, `shoplab-retrieval-service` (migración, ramas, fusión, API), `shoplab-chat-service` (configuración del modo y métricas) y `shoplab-helpdesk` (especificación, ADR, documentación y evidencia de evaluación). `shoplab-eval` adapta la medición de LAB-28 para comparar modos.

---

## Dependencies

- **LAB-19, LAB-21 y LAB-129**: Esquema `retrieval.chunk`, embeddings con `bge-m3`, índices HNSW y microservicio `shoplab-retrieval-service`.
- **LAB-34**: Catálogo de Olist indexado como chunks `PRODUCT` con metadatos y aislamiento respecto de la base de conocimiento.
- **LAB-36**: Filtros por metadatos y enrutado por intención que la búsqueda híbrida debe respetar (rama `feature/LAB-36-intent-metadata-filters`; debe integrarse antes o junto con esta historia).
- **LAB-28 y LAB-27**: Medición de recuperación (hit rate@k, recall@k, MRR) y dataset golden para comparar modos.
- **LAB-22, LAB-23, LAB-24, LAB-64 y LAB-114**: Flujo RAG con citas, memoria, trazas Langfuse y vía `SmallTalk` que no deben alterarse.
- **Desbloquea a**: **LAB-37** (query rewriting y multi-query) y **LAB-38** (reranking), que operan sobre los candidatos híbridos, y **LAB-40** (umbral de rechazo).
