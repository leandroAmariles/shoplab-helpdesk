# Feature Specification: ADR de persistencia reactiva con R2DBC y prueba de concepto con pgvector

**Feature Branch**: `docs/LAB-133-r2dbc-persistence-adr`

**Created**: 2026-12-13

**Status**: Draft

**Input**: User description: "LAB-133 (F9-01, epic LAB-132). Como arquitecto, quiero decidir con evidencia cómo pasar de JDBC a R2DBC y dejarlo en un ADR que sustituya a ADR-0011, para que todos los servicios migren con las mismas reglas y sin sorpresas en la búsqueda vectorial. Criterios de aceptación: ADR nuevo que sustituye a ADR-0011 en la parte de persistencia (la capa web reactiva se mantiene) e índice que marca 0011 como parcialmente sustituido; el ADR fija driver `r2dbc-postgresql` con `r2dbc-pool`, Spring Data R2DBC, Flyway con `DataSource` JDBC solo al arrancar, transacciones reactivas y la regla de ningún acceso JDBC fuera de Flyway; prueba de concepto en una rama de `shoplab-retrieval-service` con la búsqueda por coseno y la híbrida RRF sobre `DatabaseClient`, con los mismos resultados que JDBC para 20 consultas del golden dataset; decidido cómo se envía y lee el tipo `vector` y cómo se fijan `hnsw.ef_search`/`hnsw.iterative_scan` por consulta; impacto en el outbox de LAB-112; orden de migración y vuelta atrás. Depende de LAB-111 y LAB-35."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - La búsqueda da los mismos resultados con la persistencia reactiva (Priority: P1)

Como arquitecto, quiero una prueba de concepto que ejecute la búsqueda vectorial y la híbrida de `retrieval-service` con acceso reactivo y las compare con la versión actual, para decidir la migración con datos y no por suposiciones.

**Why this priority**: La búsqueda sobre pgvector es el mayor riesgo técnico de la migración. Sin esta evidencia, el ADR sería una opinión.

**Independent Test**: Con la base local cargada con el corpus indexado, ejecutar las 20 consultas elegidas por las dos vías, en modo vectorial y en modo híbrido, y comparar las dos listas de resultados de cada consulta.

**Acceptance Scenarios**:

1. **Given** el corpus indexado y 20 consultas del golden dataset con su vector ya calculado, **When** se ejecuta la búsqueda por coseno por las dos vías, **Then** las 20 devuelven los mismos fragmentos, en el mismo orden y con las mismas puntuaciones.
2. **Given** las mismas 20 consultas, **When** se ejecuta la búsqueda híbrida (rama vectorial y rama léxica fusionadas con RRF) por las dos vías, **Then** las 20 devuelven el mismo resultado fusionado y los mismos candidatos en cada rama.
3. **Given** que alguna consulta difiere, **When** se revisa la comparación, **Then** la diferencia queda registrada con su causa; si no se puede explicar ni corregir, el ADR no pasa a `aceptado`.
4. **Given** otra persona con la rama de la prueba y el entorno local, **When** sigue los pasos documentados, **Then** obtiene la misma tabla de comparación.

---

### User Story 2 - El tipo vectorial y los parámetros del índice quedan decididos (Priority: P1)

Como arquitecto, quiero saber cómo viaja el tipo `vector` y cómo se ajusta el índice HNSW en cada consulta, para que las historias de migración no lo resuelvan cada una a su manera.

**Why this priority**: Son los dos puntos donde una migración puede cambiar los resultados de la búsqueda sin dar ningún error.

**Independent Test**: Guardar un vector de 1024 valores, leerlo de vuelta y compararlo; y comprobar que un parámetro de índice fijado para una consulta no sigue activo en la conexión cuando esta vuelve al pool.

**Acceptance Scenarios**:

1. **Given** un vector de 1024 valores, **When** se escribe y se lee por la vía reactiva según lo decidido, **Then** el valor leído es igual al escrito.
2. **Given** una consulta que fija `hnsw.ef_search` y `hnsw.iterative_scan` dentro de su transacción, **When** se ejecuta, **Then** los dos valores están activos durante esa consulta.
3. **Given** la conexión usada por esa consulta, **When** otra operación la toma del pool después, **Then** los parámetros tienen su valor por defecto, también si la consulta falló o se canceló.

---

### User Story 3 - Un ADR con las reglas comunes de migración (Priority: P1)

Como desarrollador que va a migrar un servicio, quiero un ADR que diga qué se usa, qué queda prohibido y por qué cambia la decisión anterior, para migrar `eval`, `catalog`, `chat` y `retrieval` con las mismas reglas.

**Why this priority**: Es el entregable principal de la historia y bloquea el resto de LAB-132 (LAB-134 en adelante).

**Independent Test**: Leer el ADR y el índice, y comprobar que cada regla de los criterios de aceptación está escrita y que ADR-0011 aparece como parcialmente sustituido.

**Acceptance Scenarios**:

1. **Given** el ADR nuevo, **When** se lee, **Then** dice que sustituye a ADR-0011 solo en la persistencia y que la capa web reactiva se mantiene.
2. **Given** el índice de ADR, **When** se consulta, **Then** 0011 figura como parcialmente sustituido por el nuevo, y en el archivo de 0011 solo ha cambiado la línea de estado.
3. **Given** los motivos con los que ADR-0011 descartó R2DBC, **When** se revisa el ADR nuevo, **Then** cada uno tiene respuesta: qué cambió o qué sigue siendo un coste.

---

### User Story 4 - Migración por orden y con vuelta atrás (Priority: P2)

Como responsable de la plataforma, quiero que el ADR fije en qué orden migran los servicios, cómo se vuelve atrás y cómo se escribirá el outbox, para que un problema en `dev` se revierta sin tocar datos.

**Why this priority**: No bloquea la prueba de concepto, pero sin ello no se puede activar ningún servicio con seguridad.

**Independent Test**: Revisar que el ADR indica orden, mecanismo de vuelta atrás, plazo de retirada de JDBC y regla del outbox, y que coincide con lo que piden LAB-136 a LAB-142.

**Acceptance Scenarios**:

1. **Given** un servicio ya migrado que falla en `dev`, **When** se sigue la estrategia del ADR, **Then** vuelve a JDBC cambiando solo configuración, sin migraciones de esquema.
2. **Given** un cambio de negocio que publica un evento, **When** se aplica la regla del ADR, **Then** la fila del outbox y el cambio se confirman o se descartan juntos.

### Edge Cases

- Dos fragmentos a la misma distancia: la consulta vectorial actual ordena solo por distancia, así que su orden relativo no está garantizado ni siquiera con JDBC. Los empates se comparan como conjunto.
- El índice HNSW es aproximado: las dos vías se comparan sobre la misma base, el mismo índice y sin escrituras entre ambas.
- Los vectores de consulta calculados en momentos distintos podrían diferir: se calculan una sola vez y se reutilizan en las dos vías.
- Consulta sin términos léxicos útiles: la rama léxica devuelve vacío en las dos vías y la fusión conserva el orden vectorial.
- El tipo `vector` vive en un esquema distinto del de las tablas del servicio: la conexión reactiva tiene que resolver los dos.
- Una rama supera su tiempo máximo: la base debe dejar de ejecutar la consulta, como hoy.
- Cada búsqueda híbrida usa dos conexiones del pool a la vez.
- Un vector sin 1024 valores se rechaza como error de configuración; no se trunca ni se rellena.

## Requirements *(mandatory)*

### Functional Requirements

**Decisión (ADR)**

- **FR-001**: Debe existir un ADR nuevo en `docs/adr/`, con el siguiente número libre y las secciones Contexto, Decisión y Consecuencias, que sustituya a ADR-0011 solo en la parte de persistencia y declare que la capa web reactiva se mantiene.
- **FR-002**: El índice de `docs/adr/README.md` debe incluir el ADR nuevo y marcar 0011 como "parcialmente sustituido"; en ADR-0011 solo cambia la línea de estado.
- **FR-003**: El ADR debe fijar el driver `r2dbc-postgresql` con `r2dbc-pool` y Spring Data R2DBC: `DatabaseClient` para el SQL propio y `R2dbcEntityTemplate` o repositorios para el CRUD, con el criterio para elegir entre ellos.
- **FR-004**: El ADR debe fijar que Flyway migra con un `DataSource` JDBC usado solo al arrancar, y la regla "ningún acceso JDBC fuera de Flyway".
- **FR-005**: El ADR debe fijar las transacciones con `TransactionalOperator` o `@Transactional` reactivo, y cuándo se usa cada uno.
- **FR-006**: El ADR debe responder a los motivos por los que ADR-0011 descartó R2DBC (almacén vectorial de Spring AI, registro de eventos de Modulith, Flyway y el chat limitado por el modelo), y declarar que la mejora de rendimiento aún no está medida (se mide en LAB-141).
- **FR-007**: El ADR debe decidir cómo se envía y cómo se lee el tipo `vector` (parámetro de texto con `::vector`, el códec que trae el driver o uno propio), con las alternativas descartadas y el motivo.
- **FR-008**: El ADR debe decidir cómo se fijan `hnsw.ef_search` y `hnsw.iterative_scan` por consulta, con `SET LOCAL` dentro de la transacción de la consulta.
- **FR-009**: El ADR debe decir cómo se conserva el tiempo máximo de cada rama de la búsqueda híbrida (ADR-0038) y cómo cancelar una petición detiene la consulta en la base.
- **FR-010**: El ADR debe fijar que la fila del outbox de LAB-112 se escribe en la misma transacción reactiva que el cambio de negocio.
- **FR-011**: El ADR debe describir el orden de migración: `eval-service`, `catalog-service`, `chat-service` y `retrieval-service`, cada uno en su propia release.
- **FR-012**: El ADR debe describir la vuelta atrás: adaptador JDBC conservado una release, elegido por configuración (`shoplab.persistence.mode=jdbc|r2dbc`), sin cambios de esquema, y la condición para retirarlo.

**Prueba de concepto**

- **FR-013**: La prueba vive en una rama de `shoplab-retrieval-service` creada desde `main` y se ejecuta contra el PostgreSQL con pgvector del docker compose.
- **FR-014**: La prueba debe ejecutar con `DatabaseClient` la búsqueda por coseno sobre `chunk.embedding vector(1024)` y la híbrida de ADR-0038 (dos ramas y fusión RRF), con los mismos filtros base, límites y parámetros que la versión JDBC.
- **FR-015**: La comparación debe usar 20 consultas del golden dataset, identificadas por su id, con el mismo vector de consulta y los mismos datos en las dos vías. "Mismos resultados" significa mismos fragmentos, mismo orden y puntuaciones que no difieren en más de 0,000001.
- **FR-016**: La prueba debe verificar la escritura y lectura de un vector (las búsquedas actuales nunca lo leen) y que los parámetros del índice no quedan en la conexión.
- **FR-017**: La evidencia debe quedar en `specs/LAB-133-r2dbc-persistence-adr/validation.md`: commit de la rama, consultas usadas, resultados por consulta y pasos para repetirla. El ADR enlaza a ella.

**Límites**

- **FR-018**: La historia no cambia contratos HTTP, esquema de datos ni el código desplegado de ningún servicio.

### Key Entities

- **ADR de persistencia reactiva**: decisión, reglas comunes, alternativas descartadas, orden de migración y vuelta atrás.
- **Consulta de comparación**: caso del golden dataset (id y pregunta) con su vector de consulta.
- **Resultado de comparación**: por consulta y modo, fragmentos, posiciones y puntuaciones de cada vía, y veredicto igual o distinto.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 40 de 40 comparaciones (20 consultas por 2 modos) dan los mismos resultados.
- **SC-002**: El 100 % de los criterios de aceptación de LAB-133 se puede señalar en el ADR, en la evidencia o en el índice.
- **SC-003**: LAB-134 a LAB-142 se pueden planificar sin ninguna decisión de persistencia pendiente.
- **SC-004**: Otra persona repite la comparación con los pasos documentados y obtiene el mismo veredicto.
- **SC-005**: Cero cambios en contratos, esquema o ramas principales de los servicios.

## Assumptions

- LAB-111 y LAB-35 están terminadas. LAB-112 (outbox) está por hacer y no existe ninguna tabla `outbox`, así que su impacto se resuelve como regla de diseño, sin código.
- La "consulta híbrida RRF" de ADR-0038 no es una sola sentencia SQL: son dos consultas en paralelo y una fusión en la aplicación. La prueba reproduce esa forma.
- El código actual solo fija `hnsw.iterative_scan = relaxed_order`; `hnsw.ef_search` usa el valor por defecto. El ADR decide el mecanismo; no se cambian valores, para que la comparación sea justa.
- Las 20 consultas salen de `golden.jsonl` de `shoplab-eval`, 4 por cada tema (pagos, privacidad, devoluciones, envíos y garantías) entre los casos con documentos esperados. El dataset sigue como borrador sin revisión humana; aquí no importa, porque solo aporta las preguntas y no juzga la calidad.
- La rama de la prueba no se fusiona; queda como referencia para LAB-139.
- El orden de migración y el nombre de la propiedad vienen de LAB-136 y LAB-142.
- Fuera de alcance: búsqueda de catálogo y filtros de metadatos (LAB-139), escritura por lotes e indexado (LAB-138), plantilla y configuración (LAB-134), base de pruebas y reglas de arquitectura (LAB-135) y medición de rendimiento (LAB-141).
