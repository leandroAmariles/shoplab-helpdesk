# Feature Specification: Reranking con cross-encoder

**Feature Branch**: `feature/LAB-38-cross-encoder-reranking`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "LAB-38 (F3-05) Reranking con cross-encoder. Como desarrollador, quiero reordenar los resultados con un reranker. Criterios de aceptación: cross-encoder servido desde Python (`POST /rerank`); top-20 → top-5; impacto medido en latencia y en métricas. Depende de: LAB-28."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Servicio de reranking que puntúa pares pregunta-fragmento (Priority: P1)

Como desarrollador del asistente, quiero un servicio Python que reciba una pregunta y una lista de fragmentos candidatos y devuelva cada fragmento con una puntuación de relevancia calculada por un modelo cross-encoder, ordenados de mayor a menor, para disponer de un segundo criterio de relevancia más preciso que la similitud entre vectores.

La búsqueda vectorial e híbrida (LAB-35) compara la pregunta y los fragmentos por separado y es rápida, pero a veces deja en los primeros puestos fragmentos parecidos en tema y no en respuesta. Un cross-encoder lee la pregunta y el fragmento **juntos** y puntúa si el fragmento contesta la pregunta; es más caro, por eso solo se aplica a un grupo acotado de candidatos. El servicio se expone como una operación HTTP `POST /rerank` (criterio de aceptación de la historia) con un contrato publicado en el repositorio de contratos, igual que el resto de servicios.

**Why this priority**: Es el primer criterio de aceptación (*cross-encoder servido desde Python*) y la pieza de la que depende todo lo demás; sin ella no hay nada que integrar ni medir.

**Independent Test**: Llamar a `POST /rerank` con una pregunta y entre 2 y 20 fragmentos de los que se sabe cuál contesta mejor; comprobar que la respuesta devuelve todos los fragmentos con su puntuación, en orden descendente, que el fragmento que contesta queda primero y que el modo de limitar el resultado (`topN`) devuelve solo los mejores.

**Acceptance Scenarios**:

1. **Given** una pregunta y una lista de fragmentos candidatos con identificador, **When** se invoca `POST /rerank`, **Then** la respuesta contiene los fragmentos reordenados por puntuación descendente, cada uno con su identificador original y su puntuación, sin perder ni duplicar ninguno.
2. **Given** una solicitud con `topN` menor que el número de candidatos, **When** se invoca el reranking, **Then** la respuesta contiene solo los `topN` fragmentos de mayor puntuación.
3. **Given** una solicitud con la lista de candidatos vacía, con una pregunta vacía o con más candidatos que el máximo admitido, **When** se invoca el reranking, **Then** el servicio responde con un error de validación estándar del servicio (no un fallo interno) y sin ejecutar el modelo.
4. **Given** dos fragmentos con la misma puntuación, **When** se ordenan, **Then** conservan entre sí el orden en que llegaron (orden estable y determinista).
5. **Given** que el modelo todavía no está cargado, **When** se consulta la salud del servicio, **Then** el servicio informa que no está listo para reranking y la operación de reranking responde con el error estándar de servicio no disponible.
6. **Given** el registro de la solicitud en logs, métricas y trazas, **When** se atiende el reranking, **Then** solo se registran conteos, tamaños y tiempos; nunca el texto de la pregunta ni el de los fragmentos.

---

### User Story 2 - El chat reordena los 20 mejores candidatos y entrega los 5 mejores (Priority: P1)

Como desarrollador del asistente, quiero que el servicio de chat recupere un grupo ampliado de candidatos (hasta 20), los reordene con el reranker y entregue solo los 5 mejores como contexto del modelo y como fuentes citadas al cliente, para que las respuestas se basen en los fragmentos que de verdad contestan la pregunta.

Hoy (LAB-35/LAB-37) el chat pide pocos fragmentos al retrieval (por defecto 4) y usa directamente su orden. Con esta historia, cuando el reranking está activo, el chat pide un grupo mayor de candidatos (por defecto 20, ya fusionados y deduplicados si hubo multi-query de LAB-37), los envía al reranker con la **pregunta original del cliente** y se queda con los mejores (por defecto 5). El resto del flujo no cambia: el límite de caracteres de contexto, la numeración de citas `[n]` desde 1 sobre los fragmentos realmente entregados, los filtros por intención (LAB-36), el modo "sin contexto" y las rutas de cortesía.

**Why this priority**: Es el segundo criterio de aceptación (*top-20 → top-5*) y donde el cliente percibe el valor: mejores fuentes y mejores respuestas.

**Independent Test**: Con el reranking activo y una base de conocimiento indexada, enviar una pregunta cuyo fragmento correcto no está entre los 5 primeros por similitud pero sí entre los 20 primeros; comprobar que el contexto entregado al modelo y la lista de fuentes contienen 5 fragmentos como máximo, que el fragmento correcto está entre ellos y que las citas `[n]` apuntan a esas fuentes sin duplicados.

**Acceptance Scenarios**:

1. **Given** el reranking activo, **When** el cliente hace una pregunta que requiere la base de conocimiento, **Then** el chat solicita al retrieval hasta 20 candidatos, los envía al reranker y selecciona los 5 de mayor puntuación como contexto final.
2. **Given** una pregunta que usó query rewriting y multi-query (LAB-37), **When** se reordenan los candidatos, **Then** el reranker recibe la pregunta original del cliente (no las reformulaciones) y los candidatos ya fusionados y deduplicados, y cada fragmento llega una sola vez.
3. **Given** los 5 fragmentos seleccionados, **When** se arma el contexto y la respuesta, **Then** las citas `[n]` empiezan en 1, apuntan a los fragmentos entregados en el orden del reranking y respetan el límite de caracteres de contexto vigente.
4. **Given** una conversación con filtros por intención activos (LAB-36), **When** se reordenan los candidatos, **Then** solo se reordenan candidatos que cumplen los filtros aplicados y la relajación de filtros sigue funcionando igual que antes.
5. **Given** que el reranking está deshabilitado por configuración, **When** se atiende una pregunta, **Then** el comportamiento y las peticiones al retrieval son exactamente los vigentes antes de esta historia (mismo número de candidatos, mismo orden, misma respuesta).
6. **Given** menos candidatos que el tamaño del grupo final (por ejemplo, 3 candidatos), **When** se reordenan, **Then** se entregan todos reordenados sin error y sin rellenar con fragmentos inexistentes.
7. **Given** un mensaje de cortesía (*small talk*), **When** entra al chat, **Then** no se consulta al retrieval ni al reranker.

---

### User Story 3 - Impacto medido en latencia y en métricas de retrieval (Priority: P1)

Como desarrollador, quiero ejecutar una evaluación comparativa **sin reranking** frente a **con reranking** sobre el dataset golden, que informe `hit_rate@k`, `recall@k` y `MRR` (LAB-28) junto con la latencia añadida, para decidir con evidencia si el reranking se activa y con qué tamaños de grupo.

Siguiendo la Constitución V (*Evaluation-Driven RAG*), un cambio de retrieval sin evaluación se rechaza. El reranking mejora el orden pero añade una llamada de red y cómputo de modelo en cada pregunta; hay que cuantificar ambos lados. El reporte debe enfrentar las dos estrategias sobre los mismos casos y mostrar las métricas de calidad y la latencia en un único resultado reproducible, global y por categoría, con el mismo formato tabular (CSV y resumen) que la comparativa de LAB-37.

**Why this priority**: Es el tercer criterio de aceptación (*impacto medido en latencia y en métricas*) y la puerta de calidad obligatoria para activar la funcionalidad por defecto.

**Independent Test**: Ejecutar la evaluación comparativa contra la base indexada y el reranker en marcha; comprobar que el resultado informa, para el modo *antes* y el modo *después*, `recall@k`, `hit_rate@k` y `MRR` con su `delta`, y la latencia (mediana y percentil 95) del paso de reranking y de la recuperación completa.

**Acceptance Scenarios**:

1. **Given** el dataset golden y la base de conocimiento indexada, **When** se ejecuta la comparación, **Then** se calculan `recall@k`, `hit_rate@k` y `MRR` para cada `k` configurado con la estrategia base (grupo final obtenido directamente del retrieval) y con la estrategia de reranking (20 → 5), sobre los mismos casos.
2. **Given** ambos resultados, **When** se genera el reporte, **Then** muestra *antes*, *después* y `delta` de forma global y por categoría, y distingue los casos en los que el reranking cambia el resultado de fallo a acierto o de acierto a fallo.
3. **Given** las mediciones de tiempo de cada pregunta, **When** se resume la ejecución, **Then** el reporte informa la latencia del paso de reranking y la de la recuperación completa (mediana y percentil 95) para ambas estrategias y el incremento absoluto y relativo.
4. **Given** casos del dataset marcados sin respuesta esperada, **When** se calculan las métricas, **Then** se excluyen como en LAB-28 y se informa cuántos fueron excluidos.
5. **Given** que el reranker no responde durante la evaluación, **When** se ejecuta la comparación, **Then** la ejecución falla con un mensaje claro y no publica un reporte que aparente medir reranking cuando se usó el orden base.
6. **Given** una ejecución repetida con el mismo dataset, configuración y modelo, **When** se comparan las métricas de calidad, **Then** coinciden (las latencias pueden variar y se informan como tales).

---

### User Story 4 - Degradación elegante, configuración y observabilidad (Priority: P2)

Como desarrollador, quiero que el reranking se active y ajuste por configuración, que si el reranker falla o tarda demasiado el chat siga respondiendo con el orden previo y que cada paso emita métricas y trazas sin texto de clientes, para proteger la disponibilidad y la privacidad del chat.

Se añade un salto de red y un modelo en la ruta previa al streaming de la respuesta. Una caída o lentitud del reranker no debe convertirse en un error para el cliente: el chat usa los mejores candidatos según el orden del retrieval, igual que antes de esta historia.

**Why this priority**: Protege la experiencia del cliente y las garantías operativas (reactividad, observabilidad, privacidad) sin ser el valor funcional principal de las historias 1-3.

**Independent Test**: Apagar el reranker o simular que excede el tiempo límite y comprobar que el turno completa con respuesta y fuentes tomando los mejores según el orden del retrieval, y que el fallback queda registrado en métricas y trazas.

**Acceptance Scenarios**:

1. **Given** un error, timeout o respuesta inválida del reranker, **When** ocurre en un turno de chat, **Then** el turno no falla: el contexto se forma con los primeros candidatos según el orden del retrieval (hasta el tamaño final) y se registra el fallback con su motivo.
2. **Given** las propiedades de configuración del reranking (activación, tamaño del grupo de candidatos, tamaño del grupo final, tiempo límite, dirección del servicio), **When** se modifican por configuración o variables de entorno y se reinicia el servicio, **Then** el comportamiento cambia sin recompilar; los valores inválidos (por ejemplo, grupo final mayor que el de candidatos) hacen fallar el arranque con un mensaje claro.
3. **Given** cualquier turno que use reranking, **When** finaliza, **Then** se emiten métricas (latencia del reranking, resultado éxito/fallback por motivo, candidatos enviados y entregados) y una traza del paso, y los logs de aplicación no contienen el texto de la pregunta ni de los fragmentos.
4. **Given** el reranker caído de forma sostenida, **When** llegan varias preguntas seguidas, **Then** cada turno paga como máximo el tiempo límite configurado antes de caer al orden previo, sin acumular reintentos que alarguen la respuesta.
5. **Given** los ajustes publicados del asistente que consulta la consola de evaluación, **When** el reranking está activo, **Then** el número de fragmentos que informan es el que de verdad recibe la respuesta (el tamaño del grupo final), no el del grupo de candidatos.

---

### Edge Cases

- **Empate o puntuaciones muy parecidas**: el orden entre iguales es estable (orden de llegada) para que los resultados sean reproducibles.
- **Fragmentos muy largos**: el modelo tiene una longitud máxima de entrada; los fragmentos que la exceden se truncan para puntuar sin fallar, y el fragmento entregado al chat sigue siendo el completo.
- **Fragmentos duplicados por identificador**: el reranker puntúa cada identificador una vez; el chat ya deduplica antes (LAB-37) y el contrato rechaza identificadores repetidos en una misma solicitud.
- **Candidatos de catálogo y de políticas**: el reranking opera dentro de los candidatos que cumplen el filtro de la consulta; nunca mezcla `PRODUCT` con `KNOWLEDGE` si el filtro los separa (LAB-36).
- **Umbral de similitud existente**: la puntuación del cross-encoder no está en la misma escala que la similitud coseno; el umbral de similitud vigente se aplica sobre los candidatos **antes** de reordenar y no se reinterpreta sobre la puntuación del reranker (el umbral explícito de rechazo "no lo sé" es de LAB-40).
- **Grupo de candidatos en el límite**: el máximo de candidatos que admite el chat hoy es 20; el reranker acepta como mínimo ese tamaño y rechaza solicitudes mayores que su máximo configurado.
- **Primera petición con el modelo frío**: la carga del modelo no ocurre en la primera petición del cliente; el servicio carga el modelo al arrancar y no se declara listo hasta tenerlo.
- **Hilos reactivos**: la llamada al reranker desde el chat no bloquea el event loop.
- **Idioma**: la base de conocimiento y las preguntas están en español; el modelo debe puntuar correctamente texto en español.
- **Eval sin reranker**: ejecutar la comparación sin el reranker disponible es un error explícito, no una comparación contra sí mismo.

## Requirements *(mandatory)*

### Functional Requirements

**Servicio de reranking**

- **FR-001**: Un servicio Python MUST exponer la operación `POST /rerank` que recibe una pregunta, una lista de candidatos (identificador y texto) y un `topN` opcional, y devuelve los candidatos con su puntuación de relevancia ordenados de mayor a menor.
- **FR-002**: La puntuación MUST provenir de un modelo cross-encoder que evalúa la pregunta y cada candidato conjuntamente; el modelo MUST soportar español y ejecutarse en CPU sin requerir GPU para el tamaño de grupo por defecto.
- **FR-003**: El servicio MUST validar la solicitud (pregunta no vacía, 1 a N candidatos con N configurable, identificadores únicos, textos no vacíos, `topN` positivo) y responder con los errores estándar del servicio sin ejecutar el modelo cuando sea inválida.
- **FR-004**: El orden entre candidatos de igual puntuación MUST ser estable y la operación MUST ser determinista para la misma entrada y el mismo modelo.
- **FR-005**: El servicio MUST cargar el modelo al arrancar, informar su estado en el chequeo de salud (no listo hasta tenerlo) y MUST NOT cargar modelos ajenos al origen aprobado por el proyecto.
- **FR-006**: El servicio MUST NOT registrar en logs, métricas ni trazas el texto de la pregunta ni de los fragmentos; solo conteos, tamaños, códigos y tiempos.
- **FR-007**: El contrato de `POST /rerank` MUST publicarse en el repositorio de contratos del proyecto y ser verificado contra la implementación por una prueba de contrato.

**Integración en el chat**

- **FR-008**: Con el reranking activo, el servicio de chat MUST solicitar al retrieval hasta `candidatePoolSize` candidatos (por defecto 20), reordenarlos con el reranker usando la pregunta original del cliente y conservar los `finalTopK` mejores (por defecto 5) como contexto del modelo y fuentes citadas.
- **FR-009**: El reranking MUST aplicarse después de la fusión y deduplicación del multi-query (LAB-37), después de los filtros de intención (LAB-36) y del modo de búsqueda (LAB-35), y antes de la selección de contexto por límite de caracteres.
- **FR-010**: Las citas `[n]` MUST numerarse desde 1 sobre los fragmentos efectivamente entregados al modelo, en el orden resultante del reranking, sin duplicados.
- **FR-011**: Con el reranking deshabilitado (valor por defecto hasta que la evaluación respalde su activación) el flujo MUST ser idéntico al vigente: mismos parámetros de búsqueda, mismo orden y misma respuesta.
- **FR-012**: Los mensajes de cortesía (*small talk*) MUST omitir el retrieval y el reranking.
- **FR-013**: El chat MUST aplicar un tiempo límite configurable a la llamada al reranker; ante error, timeout o respuesta inválida (identificadores desconocidos o faltantes, puntuaciones no numéricas) MUST caer al orden del retrieval tomando los primeros `finalTopK` candidatos, sin devolver error al cliente.
- **FR-014**: La llamada al reranker MUST ser no bloqueante y MUST NOT usar reintentos que superen el tiempo límite total configurado.
- **FR-015**: Las propiedades de reranking (activación, tamaño del grupo de candidatos, tamaño del grupo final, tiempo límite, dirección del servicio) MUST ser configurables por entorno; la configuración inválida MUST impedir el arranque con un mensaje claro, y los ajustes publicados del asistente MUST informar el número de fragmentos efectivamente entregado a la respuesta.

**Observabilidad**

- **FR-016**: Cada paso de reranking MUST emitir métricas (latencia, resultados éxito/fallback por motivo, candidatos enviados y entregados) y una traza de observabilidad, sin texto de mensajes de clientes ni de fragmentos en los logs de aplicación.

**Evaluación**

- **FR-017**: La herramienta de evaluación MUST ofrecer una comparación **sin reranking vs. con reranking** sobre el dataset golden que calcule `recall@k`, `hit_rate@k` y `MRR` (LAB-28) para ambos modos, con `delta` global y por categoría, y marque los casos que cambian de fallo a acierto y de acierto a fallo.
- **FR-018**: La misma comparación MUST medir y reportar la latencia del paso de reranking y de la recuperación completa (mediana y percentil 95) para ambos modos, y su incremento absoluto y relativo.
- **FR-019**: El reporte MUST producirse en formato tabular reproducible (CSV y resumen) como la comparativa de LAB-37; la comparación MUST fallar con mensaje claro si el reranker no está disponible, en lugar de producir un reporte engañoso.
- **FR-020**: Las pruebas de la evaluación y del servicio MUST ser deterministas: el modelo se sustituye por un doble en las pruebas automáticas y la medición con el modelo real se documenta como evidencia de la historia.

**Fuera de alcance de esta historia**

- **FR-021**: No se incluyen: el umbral explícito de rechazo "no lo sé" con oferta de agente humano (**LAB-40**), el afinamiento o entrenamiento del cross-encoder con datos propios, la comparativa de modelos de embeddings, el retrieval contextual, ni cambios en la interfaz Angular.
- **FR-022**: No se cambia el esquema de la base de conocimiento, el modelo de embeddings, la estrategia de troceado ni el algoritmo de búsqueda del servicio de retrieval; la historia opera sobre los candidatos que este ya devuelve.

### Key Entities

- **RerankRequest / Solicitud de reranking**: Pregunta del cliente, lista de candidatos (identificador único y texto) y un `topN` opcional.
- **RerankedCandidate / Candidato puntuado**: Identificador original del fragmento, puntuación de relevancia del cross-encoder y posición resultante.
- **RerankPolicy / Política de reranking**: Configuración del chat: activación, tamaño del grupo de candidatos, tamaño del grupo final y tiempo límite.
- **RerankOutcome / Resultado del paso**: Éxito o fallback con su motivo (error, timeout, respuesta inválida), candidatos enviados y entregados, y duración; alimenta métricas y trazas.
- **RerankComparisonReport / Reporte comparativo**: Salida de evaluación con métricas de retrieval y latencias *antes*, *después* y `delta` por métrica, `k` y categoría, más el detalle por caso.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Sobre el dataset golden vigente, `hit_rate@5` y `MRR` con reranking (20 → 5) son mayores o iguales que los de la estrategia base (los 5 primeros del retrieval); el objetivo es una mejora de `MRR` medible y cero regresión en `hit_rate@5` global. Si la evidencia no respalda la mejora, el reranking permanece deshabilitado por defecto y la historia documenta por qué.
- **SC-002**: La latencia añadida por el reranking de 20 candidatos (mediana y percentil 95 medidos en el entorno de desarrollo) queda documentada y el percentil 95 del paso no supera el tiempo límite configurado por defecto (2 s) en el entorno de evaluación.
- **SC-003**: En el 100% de los turnos con reranker caído, lento o con respuesta inválida, el chat responde con fuentes y sin error al cliente.
- **SC-004**: El 100% de las respuestas con reranking entregan como máximo 5 fuentes únicas y citas `[n]` válidas sobre ellas.
- **SC-005**: Con el reranking deshabilitado, la suite de pruebas vigente del chat pasa sin modificar sus expectativas.
- **SC-006**: Los servicios modificados mantienen cobertura de pruebas ≥ 80% y cero violaciones de Checkstyle/PMD (Java) y de `ruff` (Python), y el comportamiento no bloqueante queda verificado donde aplica.
- **SC-007**: La comparación antes/después puede ejecutarla un desarrollador con un único comando contra el entorno local y produce el reporte sin pasos manuales.

## Assumptions

- La historia se apoya en: métricas de retrieval y dataset golden (**LAB-27**, **LAB-28**), búsqueda híbrida (**LAB-35**), filtros por intención (**LAB-36**), query rewriting y multi-query (**LAB-37**, ya en `main`), trazas Langfuse (**LAB-64**) y el servicio de inferencia Python `shoplab-ml-service` (**LAB-120**).
- El reranker se sirve desde Python. Se asume que se aloja en el servicio de inferencia existente (`shoplab-ml-service`, FastAPI) como un segundo modelo junto al clasificador de intención, porque ya resuelve empaquetado, salud, métricas y despliegue en Python; si el plan determina que la regla de la Constitución sobre el origen de los modelos exige una decisión distinta, se registrará en un ADR.
- El tamaño por defecto del grupo de candidatos es 20 y el del grupo final es 5 (criterio de aceptación), ambos configurables; el máximo de candidatos que admite el chat hoy (20) acota el grupo de candidatos.
- El reranking se entrega **deshabilitado por defecto**; activarlo por defecto en cada entorno es una decisión posterior a la evidencia de SC-001 y SC-002 (Constitución V).
- El modelo concreto (multilingüe, con licencia permisiva y ejecutable en CPU) se elige en la fase de investigación del plan y su elección se documenta en un ADR.
- La evaluación usa la misma base de conocimiento indexada y el mismo dataset golden de LAB-27/LAB-28 (incluidos los casos conversacionales de LAB-37); no requiere nuevos casos, aunque puede ampliarlos.
- La arquitectura distribuida vigente separa chat, retrieval, evaluación e inferencia; la especificación define el comportamiento extremo a extremo y el plan decide qué repositorio implementa cada pieza.
