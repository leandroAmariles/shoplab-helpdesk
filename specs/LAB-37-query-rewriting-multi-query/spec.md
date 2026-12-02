# Feature Specification: Query rewriting y multi-query

**Feature Branch**: `feature/LAB-37-query-rewriting-multi-query`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "LAB-37 (F3-04) Query rewriting y multi-query. Como desarrollador, quiero reescribir la pregunta antes de buscar. Criterios de aceptación: Query rewriting con el historial y multi-query; Métrica de recall antes y después. Depende de: LAB-24, LAB-28."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Reescritura de la pregunta con el historial de la conversación (Priority: P1)

Como desarrollador del asistente, quiero que una pregunta de seguimiento del cliente se reescriba automáticamente en una pregunta autónoma y sin ambigüedades usando el historial reciente de la conversación **antes** de buscar en la base de conocimiento, para que la búsqueda encuentre los documentos correctos incluso cuando el cliente usa pronombres, omite el sujeto o hace referencia a algo dicho por el bot en turnos anteriores.

Hoy (LAB-24), la consulta de búsqueda simplemente antepone las últimas preguntas del usuario en texto plano antes del mensaje actual. Eso falla cuando la referencia apunta a la respuesta del asistente (*"¿y cuánto tarda la segunda opción que mencionaste?"*), cuando hay cambios de tema en el historial que introducen ruido, o cuando el mensaje actual es una elipsis breve (*"¿y si ya abrí el paquete?"*). Con esta historia, cuando existe historial previo, el sistema reformula la pregunta en una consulta independiente para el retrieval, **sin alterar el mensaje original** que el usuario envió ni el que recibe el modelo para redactar la respuesta final.

**Why this priority**: Es el núcleo del primer criterio de aceptación (*query rewriting con el historial*) y resuelve directamente la pérdida de recall en conversaciones multi-turno.

**Independent Test**: Iniciar una conversación con al menos un turno previo sobre un tema (por ejemplo, opciones de envío o política de devoluciones), enviar una pregunta de seguimiento que dependa de la respuesta anterior o use pronombres sin repetir palabras clave del tema, y verificar que la consulta reescrita es autónoma, recupera los fragmentos del tema correcto y la respuesta final contesta la pregunta original citando esas fuentes.

**Acceptance Scenarios**:

1. **Given** una conversación con historial previo sobre un tema y un nuevo mensaje dependiente del contexto (*"¿y si es internacional?"* o *"¿aplica si ya lo abrí?"*), **When** se prepara la búsqueda en la base de conocimiento, **Then** el sistema genera una pregunta reescrita autónoma que incorpora el contexto necesario del historial (preguntas del cliente y respuestas del asistente) antes de consultar el retrieval.
2. **Given** una pregunta de seguimiento cuyo tema cambió respecto a turnos más antiguos del mismo historial, **When** se reescribe la consulta, **Then** la reescritura toma el contexto relevante más reciente y no arrastra términos de temas ya cerrados que contaminen la búsqueda.
3. **Given** una conversación sin historial previo (primer turno o petición sin identificador de conversación), **When** se ejecuta el flujo de búsqueda, **Then** no se ejecuta la etapa de reescritura por historial y se evita la llamada adicional al modelo para ese paso.
4. **Given** una pregunta reescrita usada para el retrieval, **When** se genera la respuesta final al cliente, **Then** el modelo recibe la pregunta original del cliente y el historial de conversación (no la reescrita en lugar de la original), preservando el tono natural de la respuesta y la numeración de citas `[n]` desde 1 sobre los fragmentos entregados en el turno.

---

### User Story 2 - Expansión multi-query para ampliar la cobertura del retrieval (Priority: P1)

Como desarrollador del asistente, quiero que la consulta de búsqueda (original o ya reescrita) se expanda en múltiples formulaciones alternativas para consultar la base de conocimiento en paralelo y fusionar los resultados sin duplicados, para recuperar documentos relevantes aunque el cliente use vocabulario distinto al de la documentación o formule una pregunta con varios matices.

Una sola formulación de la pregunta puede quedar fuera del alcance léxico o semántico de un documento relevante (por ejemplo, *"no me llegó el reembolso"* frente a *"plazos de devolución del importe en tarjeta"*). Con multi-query, el sistema genera un conjunto acotado y configurable de variantes de búsqueda, ejecuta la recuperación para cada una respetando los filtros de intención vigentes (LAB-36) y el modo de búsqueda configurado (LAB-35), y combina los fragmentos recuperados eliminando duplicados y conservando un ranking único antes de seleccionar el contexto final para el modelo.

**Why this priority**: Completa el primer criterio de aceptación (*multi-query*) y ataca la segunda gran causa de bajo recall: la brecha de vocabulario entre el cliente y la base de conocimiento.

**Independent Test**: Enviar una pregunta formulada con sinónimos o expresiones coloquiales ausentes en los títulos de la base de conocimiento (o con dos aspectos relacionados), y comprobar que se generan múltiples variantes de búsqueda, se fusionan y deduplican los fragmentos recuperados en un único conjunto ordenado, y aparecen documentos relevantes que una búsqueda con una sola consulta no recuperaba en el top-k.

**Acceptance Scenarios**:

1. **Given** una pregunta válida que requiere búsqueda en la base de conocimiento y multi-query habilitado con `N` variantes configuradas, **When** se ejecuta la recuperación de contexto, **Then** se generan hasta `N` reformulaciones distintas de la consulta, incluyendo la consulta base (original o reescrita) para no perder coincidencias exactas.
2. **Given** las consultas generadas por multi-query, **When** se busca en la base de conocimiento, **Then** cada consulta se ejecuta respetando el límite y los filtros de metadatos aplicables al turno, y los fragmentos devueltos por todas ellas se fusionan y deduplican por identidad de fragmento en una única lista ordenada por relevancia combinada.
3. **Given** fragmentos repetidos devueltos por dos o más variantes de consulta, **When** se construye el contexto final para el modelo y la lista de fuentes enviadas al cliente, **Then** cada fragmento aparece una sola vez y las citas `[n]` apuntan a fuentes únicas sin duplicados.
4. **Given** que multi-query está deshabilitado por configuración, **When** se ejecuta la búsqueda, **Then** el sistema busca únicamente con la consulta única (reescrita si hubo historial, o la original si no lo hubo).

---

### User Story 3 - Métrica de recall antes y después (Priority: P1)

Como desarrollador, quiero ejecutar una evaluación comparativa que mida las métricas de retrieval (especialmente `recall@k`, además de `hit_rate@k` y `MRR` de LAB-28) **antes** y **después** de aplicar query rewriting y multi-query, para verificar cuantitativamente que el cambio mejora la recuperación sin degradar las preguntas simples.

Siguiendo la Constitución V (*Evaluation-Driven RAG*), ningún cambio de retrieval se acepta sin evidencia de evaluación. Además del dataset golden de preguntas aisladas (LAB-27/LAB-28), la evaluación necesita cubrir casos conversacionales (historial previo + pregunta de seguimiento) donde la búsqueda sin reescritura falla. La herramienta de evaluación debe producir un reporte claro con los valores de línea base (antes), los valores con la nueva estrategia (después) y la diferencia (`delta`) global y por categoría o tipo de caso.

**Why this priority**: Es el segundo criterio de aceptación explícito (*métrica de recall antes y después*) y la puerta de calidad obligatoria para validar la historia.

**Independent Test**: Ejecutar la evaluación comparativa contra la base de conocimiento indexada usando el dataset golden (incluyendo casos multi-turno de seguimiento) con la estrategia anterior (sin reescritura LLM ni multi-query) y con la estrategia nueva, y verificar que el resultado informa `recall@k`, `hit_rate@k` y `MRR` para ambos modos junto con el delta por cada `k` y segmento.

**Acceptance Scenarios**:

1. **Given** la base de conocimiento indexada y el dataset de evaluación con casos de un solo turno y casos con historial previo (seguimiento), **When** se ejecuta la evaluación comparativa antes/después, **Then** se calculan `recall@k`, `hit_rate@k` y `MRR` para cada `k` configurado tanto en el modo base (antes) como en el modo con query rewriting / multi-query (después).
2. **Given** los resultados de ambos modos, **When** se genera el reporte de salida (CSV y resumen), **Then** muestra claramente los valores *antes*, *después* y la diferencia (`delta`) de forma global, por categoría y diferenciando casos de turno único frente a casos con historial.
3. **Given** un caso con historial previo cuyo documento esperado no se recuperaba con la consulta sin reescribir, **When** la reescritura y multi-query lo recuperan dentro de los `k` primeros documentos, **Then** el detalle por caso refleja el paso de fallo a acierto y el incremento correspondiente en `recall@k`.
4. **Given** una ejecución repetida sin cambios en la base de conocimiento, configuración ni dataset, **When** se comparan los resultados de evaluación determinista, **Then** los cálculos de métricas sobre los conjuntos recuperados son consistentes y reproducibles.

---

### User Story 4 - Resiliencia ante fallos, configuración independiente y observabilidad (Priority: P2)

Como desarrollador, quiero que el query rewriting y el multi-query puedan activarse de forma independiente, degraden con elegancia si el modelo falla o tarda demasiado, y emitan métricas y trazas sin exponer texto de clientes en logs, para proteger la latencia, la disponibilidad del chat y la privacidad.

Agregar una llamada previa al modelo y múltiples búsquedas introduce riesgo de latencia y puntos de fallo adicionales antes de que comience el streaming al usuario. Si la etapa de reescritura/expansión falla o excede su tiempo límite, el chat debe continuar buscando con la consulta determinista de respaldo en lugar de devolver un error al cliente.

**Why this priority**: Protege la experiencia del usuario y las garantías operativas de la plataforma (reactividad, observabilidad, privacidad), sin bloquear el valor funcional principal de las US 1-3.

**Independent Test**: Simular un fallo o timeout en la llamada de reescritura/expansión y verificar que el turno de chat completa normalmente usando la consulta de respaldo y registra el fallback en métricas y trazas; verificar también que mensajes de cortesía (*small talk*) no disparan reescritura ni multi-query.

**Acceptance Scenarios**:

1. **Given** un fallo, timeout o respuesta vacía/inválida del modelo durante la reescritura o generación de variantes multi-query, **When** ocurre en un turno de chat, **Then** el sistema no aborta el turno; aplica respaldo automático a la consulta determinista existente (mensaje actual o composición con historial sin modelo) y registra el evento de fallback en métricas y trazas.
2. **Given** la ejecución de múltiples consultas en multi-query donde una variante falla puntualmente pero al menos otra devuelve resultados válidos, **When** se consolidan los candidatos, **Then** el turno continúa con los resultados obtenidos de las consultas exitosas y registra el fallo parcial; si todas las búsquedas fallan por indisponibilidad del retrieval, se propaga el error controlado vigente.
3. **Given** un mensaje clasificado como cortesía (*small talk*), **When** entra al flujo de chat, **Then** omite por completo query rewriting, multi-query y retrieval, respondiendo directamente.
4. **Given** cualquier turno que ejecute query rewriting o multi-query, **When** finaliza, **Then** se emiten métricas (latencia de reescritura, cantidad de variantes generadas, fallbacks, fragmentos antes/después de deduplicar) y trazas estructuradas para análisis, sin escribir texto de mensajes de clientes ni PII en los logs de aplicación.
5. **Given** las propiedades de configuración de reescritura y multi-query (activación, número de variantes, longitud de historial considerado, timeout), **When** se modifican por configuración/variables de entorno y se reinicia el servicio, **Then** el comportamiento se ajusta sin recompilar código.

---

### Edge Cases

- **Historial vacío o ausente**: Si no hay identificador de conversación o la conversación no tiene turnos previos, no se invoca reescritura con historial; si multi-query está activo, puede operar directamente sobre la pregunta original.
- **Pregunta de seguimiento ya autónoma tras un cambio de tema**: Si el cliente cambia de tema (*"Ahora dime, ¿qué horarios de atención tienen?"*), la reescritura debe preservar la pregunta nueva sin inyectar términos del tema anterior (envíos/devoluciones).
- **Variantes duplicadas o vacías generadas por el modelo**: Si el modelo devuelve variantes repetidas, vacías o con formato inesperado (numeración, viñetas, texto explicativo extra), el sistema las normaliza, descarta las vacías/duplicadas y garantiza que la consulta base esté presente antes de buscar.
- **Límite de variantes**: Incluso si el modelo genera más líneas de las solicitadas, solo se ejecutan hasta el máximo configurado (`maxQueries`) para acotar latencia y carga sobre el retrieval.
- **Presupuesto de contexto del historial**: Cuando la conversación es larga, la reescritura usa únicamente la ventana reciente de turnos configurada, evitando desbordar el límite de tokens del modelo.
- **Idioma de la consulta**: Las preguntas reescritas y variantes multi-query deben mantener el idioma de la conversación del cliente (español), sin traducir términos innecesariamente salvo sinónimos naturales del dominio.
- **Hilos reactivos**: Ninguna operación de reescritura, invocación múltiple de búsqueda ni fusión de resultados debe bloquear hilos del event loop reactivo.
- **Casos sin respuesta en el dataset golden**: Al igual que en LAB-28, los casos marcados sin respuesta esperada se excluyen del cálculo de `recall@k`, `hit_rate@k` y `MRR`, informando cuántos fueron excluidos.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST permitir habilitar y deshabilitar de forma independiente el **query rewriting con historial** y la expansión **multi-query** mediante configuración externa.
- **FR-002**: Cuando existe historial de conversación y el query rewriting está habilitado, el sistema MUST generar una consulta autónoma y desambiguada a partir del mensaje actual y la ventana reciente de turnos (preguntas y respuestas) antes de invocar la búsqueda en la base de conocimiento.
- **FR-003**: El sistema MUST conservar intacto el mensaje original del cliente para la generación de la respuesta final; la consulta reescrita y las variantes se utilizan exclusivamente para la fase de recuperación de contexto.
- **FR-004**: Cuando no existe historial previo en la conversación, el sistema MUST omitir la reescritura por historial.
- **FR-005**: Cuando multi-query está habilitado, el sistema MUST generar hasta `N` variantes de consulta configurables (incluyendo la consulta base original o reescrita), normalizarlas y descartar duplicados o cadenas vacías antes de ejecutar las búsquedas.
- **FR-006**: El sistema MUST ejecutar las búsquedas de multi-query respetando los filtros de metadatos e intención vigentes y el modo de búsqueda configurado, y fusionar los fragmentos resultantes en una única lista ordenada y deduplicada por identificador de fragmento.
- **FR-007**: El prompt (o prompts) utilizado para query rewriting y/o multi-query MUST gestionarse como prompt versionado en el catálogo de prompts del sistema (con respaldo local por defecto si el catálogo externo no está disponible).
- **FR-008**: Si la llamada al modelo para reescritura o multi-query falla, excede el timeout configurado o produce una salida inutilizable, el sistema MUST aplicar respaldo automático a la consulta determinista previa (mensaje actual o composición determinista con historial) sin interrumpir el turno del usuario.
- **FR-009**: Los mensajes clasificados como cortesía (*small talk*) MUST omitir query rewriting, multi-query y retrieval.
- **FR-010**: El sistema MUST registrar métricas (latencia de reescritura, ejecuciones exitosas vs. fallbacks, número de consultas ejecutadas, fragmentos recuperados antes y después de deduplicar) y trazas de observabilidad por turno, sin registrar texto de mensajes de clientes en logs de aplicación.
- **FR-011**: El flujo de evaluación de retrieval MUST soportar la ejecución comparativa **antes vs. después** sobre el dataset golden (incluyendo casos de seguimiento con historial previo) y reportar `recall@k`, `hit_rate@k` y `MRR` para ambos escenarios y su diferencia (`delta`), tanto global como por categoría/segmento, en formato tabular reproducible (CSV y resumen).

### Key Entities

- **QueryRewriteRequest / Contexto de Reescritura**: Mensaje actual del cliente junto con la ventana reciente de turnos de la conversación (pregunta del usuario y respuesta del asistente) usada para resolver referencias.
- **RewrittenQueryPlan (Plan de Consulta)**: Resultado de la preparación de búsqueda que contiene la consulta autónoma reescrita, la lista deduplicada de variantes multi-query a ejecutar y metadatos de si se usó reescritura o respaldo (*fallback*).
- **MergedContextCandidates (Candidatos Fusionados)**: Conjunto único de fragmentos recuperados tras combinar y deduplicar los resultados de todas las consultas ejecutadas, conservando su puntuación/rango combinado y los metadatos de origen para citas.
- **ConversationalEvalCase (Caso de Evaluación Conversacional)**: Caso del dataset de evaluación que incluye un historial previo simulado (uno o más turnos), la pregunta de seguimiento actual y los documentos esperados para medir el impacto del query rewriting en `recall@k`.
- **BeforeAfterComparisonReport (Reporte Comparativo)**: Salida de evaluación que enfrenta las métricas de retrieval del modo base (antes) contra el modo con query rewriting / multi-query (después) y calcula el delta por métrica, `k` y categoría.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: En los casos de seguimiento con historial previo del dataset de evaluación, `recall@k` (con `k = 5`) mejora de forma medible frente a la línea base sin query rewriting (objetivo mínimo: incremento de al menos +10 puntos porcentuales en casos multi-turno o recuperación de casos con referencia implícita que antes daban recall 0).
- **SC-002**: En los casos de turno único del dataset golden vigente, `recall@k` y `hit_rate@k` con multi-query igualan o superan la línea base sin degradación significativa (tolerancia máxima de regresión: 0% en `hit_rate@5` global).
- **SC-003**: El 100% de las respuestas generadas tras multi-query mantienen citas `[n]` únicas y sin fragmentos duplicados en la lista de fuentes entregadas al cliente.
- **SC-004**: Ante fallos inducidos o timeouts en el paso de reescritura/multi-query, el 100% de los turnos de chat completan mediante fallback determinista sin devolver error al cliente.
- **SC-005**: La suite de pruebas automatizadas verifica comportamiento no bloqueante en hilos reactivos (BlockHound en verde donde aplique) y cobertura de pruebas dentro del umbral del proyecto (>= 80%).

## Assumptions

- Las capacidades de memoria conversacional (`LAB-24`), métricas de retrieval (`LAB-28`), búsqueda híbrida (`LAB-35`), filtros por intención (`LAB-36`), trazabilidad en Langfuse (`LAB-64`) y prompts versionados (`LAB-85`) constituyen la base sobre la que se integra esta funcionalidad.
- La arquitectura distribuida vigente separa el servicio de chat (orquestación de conversación, memoria y llamadas al LLM), el servicio de retrieval (búsqueda sobre la base de conocimiento) y el módulo/servicio de evaluación; la especificación define el comportamiento extremo a extremo sin imponer en qué frontera de servicio se implementa cada detalle, lo cual se definirá en el plan técnico.
- La llamada al modelo para query rewriting y multi-query puede combinarse en una única llamada estructurada cuando ambos están activos para minimizar latencia adicional y costo de tokens, sujeto a validación en el plan técnico.
- El dataset golden existente de LAB-27/LAB-28 se ampliará o complementará con casos multi-turno (historial + pregunta de seguimiento) para poder medir de forma realista el impacto del query rewriting en `recall@k`.
