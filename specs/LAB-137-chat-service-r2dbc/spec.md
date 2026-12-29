# Feature Specification: `chat-service` guarda la memoria de conversación y el feedback con R2DBC

**Feature Branch**: `feature/LAB-137-chat-service-r2dbc`

**Created**: 2026-12-29

**Status**: Draft

**Input**: User description: "LAB-137 (F9-05, epic LAB-132). Como cliente del chat, quiero que leer el historial y guardar cada turno no ocupe hilos extra del servidor, para que muchas conversaciones abiertas a la vez no se degraden por la base de datos." Depende de LAB-136 (fusionada) y LAB-59; aplica ADR-0041 sobre ADR-0020 y ADR-0030.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El chat lee el historial y guarda el turno sin hilos extra (Priority: P1)

Como cliente del chat, quiero que leer los últimos turnos y guardar el turno terminado sean operaciones reactivas, para que muchas conversaciones abiertas a la vez no compitan por los hilos del servidor.

**Why this priority**: Es el objetivo de la historia y el camino que recorre cada mensaje.

**Independent Test**: Hacer una pregunta y un seguimiento con el mismo `conversationId` en modo `r2dbc`, comprobar la fila en `chat.conversation_turn` y comparar el flujo SSE con el de modo `jdbc`.

**Acceptance Scenarios**:

1. **Given** una conversación con más turnos que `max-turns`, **When** llega un mensaje, **Then** el modelo recibe los mismos turnos, en el mismo orden, que con JDBC, leídos con una sola consulta reactiva.
2. **Given** una respuesta terminada, **When** se va a emitir `done`, **Then** el turno completo (pregunta, respuesta, documentos entregados y `trace_id`) ya está guardado con una sola inserción y `done` lleva su `turnId`.
3. **Given** una petición sin `conversationId`, **When** se responde, **Then** no se abre ninguna consulta de memoria y el flujo es byte a byte el del fichero `golden-stream.txt`.
4. **Given** la misma petición con `conversationId` en modo `jdbc` y en modo `r2dbc`, **When** se comparan los flujos, **Then** son idénticos byte a byte salvo el valor aleatorio de `turnId`.
5. **Given** la base caída, **When** falla la lectura, **Then** la respuesta es 503 `SLHD_CHAT_00006` sin llamar al modelo; **When** falla el guardado, **Then** el último evento es `error` `SLHD_CHAT_00006` en lugar de `done`.

---

### User Story 2 - Si el cliente cancela, la consulta de memoria se detiene y no queda un turno a medias (Priority: P1)

Como cliente del chat, quiero que al cerrar la respuesta el servidor deje de trabajar para mí, para que las peticiones abandonadas no retengan conexiones.

**Why this priority**: Es un criterio de aceptación explícito y el único punto en que R2DBC no lo da por sí solo (ADR-0041: cancelar la suscripción no detiene la sentencia en PostgreSQL).

**Independent Test**: Bloquear la tabla desde otra transacción, enviar un mensaje con `conversationId`, cortar la conexión HTTP y comprobar en `pg_stat_activity` que la consulta desaparece mientras el bloqueo sigue puesto.

**Acceptance Scenarios**:

1. **Given** una lectura de memoria en curso, **When** el cliente cancela, **Then** PostgreSQL deja de ejecutar esa sentencia, la conexión no queda ocupada y no se llama al modelo.
2. **Given** una respuesta a medio emitir, **When** el cliente cancela, **Then** no se guarda ningún turno.
3. **Given** una conexión reutilizada después de una cancelación, **When** ejecuta la sentencia siguiente (de esa u otra petición), **Then** esa sentencia no se ve cancelada.
4. **Given** una cancelación, **When** se miran las métricas y las trazas, **Then** la respuesta consta una sola vez como `cancelled`, igual que hoy, y no como fallo de memoria.

---

### User Story 3 - Feedback y promoción a golden son transaccionales y no duplican (Priority: P1)

Como cliente que valora una respuesta y como responsable que promueve casos, quiero que un doble envío no cree dos valoraciones ni dos casos, para que los datos sigan siendo fiables.

**Why this priority**: Es la escritura con concurrencia del servicio y la que puede romperse al cambiar de driver.

**Independent Test**: Lanzar a la vez dos `PUT` sobre el mismo turno y dos `POST .../promote`, y contar filas y códigos de respuesta en los dos modos.

**Acceptance Scenarios**:

1. **Given** un turno sin valorar, **When** llegan dos `PUT /api/chat/feedback/{turnId}` a la vez, **Then** los dos responden 200, queda una sola fila en `chat.feedback` y su contenido es el de uno de los dos envíos, entero.
2. **Given** un 👎 sin promover, **When** llegan dos promociones a la vez del mismo turno, **Then** exactamente una responde 200 y la otra 409 `SLHD_CHAT_00013`.
3. **Given** dos 👎 distintos, **When** se promueven a la vez con el mismo `caseId`, **Then** exactamente una tiene éxito, la otra responde 409 y su fila queda sin promover.
4. **Given** un turno ya promovido, **When** se intenta cambiar la valoración, **Then** responde 409 y la fila no cambia.
5. **Given** un turno inexistente o un 👍, **When** se valora o se promueve, **Then** responde los mismos errores que hoy (404 o el de «no es negativa») sin escribir nada.
6. **Given** una transacción abierta de feedback o de promoción, **When** se cancela o falla, **Then** no queda nada escrito y la conexión vuelve al pool.
7. **Given** `GET /api/chat/feedback`, **When** se lista con cada filtro, **Then** totales, contadores, siguiente identificador sugerido, orden y elementos son los de JDBC.

---

### User Story 4 - El adaptador se elige por configuración y JDBC se conserva una release (Priority: P1)

Como responsable de la plataforma, quiero elegir con `shoplab.persistence.mode=jdbc|r2dbc`, con `r2dbc` por defecto, para activar y volver atrás con un cambio de configuración.

**Why this priority**: Es la vuelta atrás de ADR-0041.

**Independent Test**: Arrancar en cada modo y ejecutar la misma batería de pruebas de los dos puertos.

**Acceptance Scenarios**:

1. **Given** la propiedad sin definir o `r2dbc`, **When** arranca, **Then** usa los adaptadores R2DBC, no existe ningún bean `DataSource` y Flyway migra antes de la primera conexión reactiva.
2. **Given** `jdbc`, **When** arranca, **Then** usa los adaptadores de hoy y responde como la versión anterior.
3. **Given** otro valor, **When** arranca, **Then** falla nombrando la propiedad y los valores permitidos.
4. **Given** filas escritas por un adaptador, **When** las lee el otro, **Then** el resultado es el mismo en los dos sentidos.

---

### User Story 5 - Sin bloqueo en producción, con las guardas de LAB-135 (Priority: P1)

Como desarrollador, quiero que BlockHound y ArchUnit impidan volver a meter JDBC o esperas en el camino del chat.

**Why this priority**: Criterio de aceptación («BlockHound sin excepciones de JDBC») y garantía de que la migración no se deshace.

**Independent Test**: `./mvnw verify` con Docker; la regla falla con cada fixture de violación.

**Acceptance Scenarios**:

1. **Given** el modo `r2dbc`, **When** corre toda la suite bajo BlockHound, **Then** pasa sin ningún permiso para JDBC ni comodines.
2. **Given** una clase de producción nueva que use `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` o `BlockingCalls` fuera de las exclusiones de convivencia, **When** corre la regla, **Then** falla.
3. **Given** las pruebas de contrato de `chat-service` y el fichero golden, **When** se ejecutan, **Then** pasan sin cambiar ningún archivo de contrato, `ChatContractBase` ni el golden. En `ChatStreamContractTests` solo cambia la forma de arrancar con la base de datos (`@PostgresTest` por la clase base nueva), no sus aserciones.

---

### User Story 6 - Funciona en local sin cambiar lo que corre en `dev` (Priority: P2)

Como responsable de la plataforma, quiero que el compose de LAB-110 use `r2dbc` y que `dev` siga en `jdbc` hasta que se active (LAB-142).

**Why this priority**: ADR-0041 exige que la release no cambie `dev` por sí sola.

**Independent Test**: Renderizar el overlay `dev`, levantar el clúster con `make up` y el compose multi-repo con `make up-all`.

**Acceptance Scenarios**:

1. **Given** el cambio de `shoplab-infra`, **When** se renderiza `apps/chat-service/overlays/dev`, **Then** declara `SHOPLAB_PERSISTENCE_MODE=jdbc` y no cambia nada más.
2. **Given** ese cambio fusionado, **When** la release de `chat-service` actualiza la imagen de `dev`, **Then** el servicio arranca en `jdbc`.
3. **Given** el compose multi-repo con la imagen de la release, **When** se levanta con `make up-all`, **Then** `chat-service` arranca en `r2dbc`, queda sano y el chat recuerda la conversación y admite feedback.
4. **Given** el clúster de `dev`, **When** se levanta con `make up`, **Then** todos los servicios quedan sanos y `chat-service` arrancó en `jdbc` (hasta LAB-142).

### Edge Cases

- Conversación sin turnos: lista vacía, no error. `max-turns: 0`: ni se lee ni se escribe.
- Cancelación antes de tener conexión (pool ocupado): no hay sentencia que cancelar; la petición deja de esperar.
- Cancelación justo cuando la lectura acaba: no se envía una cancelación que pueda alcanzar a otra sentencia.
- Cancelación mientras se guarda un turno ya completo: la inserción es una sola sentencia, así que el turno queda entero o no queda; nunca incompleto. Como hoy, el cliente puede no llegar a ver su `turnId`.
- Fallo del modelo o de la búsqueda a mitad: no se guarda nada (sin cambios).
- Comentario, `trace_id` o campos de promoción nulos; `delivered_documents` vacío: se escriben y leen sin error.
- Fechas `timestamptz`: el mismo instante, sin desplazamiento por la zona de la JVM.
- Dos peticiones de la misma conversación a la vez: dos turnos completos, como hoy.
- Ningún error, log ni traza repite preguntas, respuestas, comentarios ni `conversationId` o `turnId` (ADR-0030).
- Pool agotado: la lectura o escritura falla al superar el tiempo de adquisición con `SLHD_CHAT_00006`.

## Requirements *(mandatory)*

### Functional Requirements

**Adaptadores**

- **FR-001**: `chat-service` DEBE tener un adaptador R2DBC para `ConversationMemoryPort` (`chat.conversation_turn`) y otro para `FeedbackStorePort` (`chat.feedback`), con `DatabaseClient` y el mismo SQL de hoy. Las firmas de los puertos, el dominio, los casos de uso y los controladores NO DEBEN cambiar.
- **FR-002**: La memoria DEBE leer los últimos N turnos con una sola consulta reactiva y guardar el turno completo con una sola inserción al terminar el flujo, antes de `done` (ADR-0020).
- **FR-003**: Al cancelarse la lectura de memoria, el adaptador DEBE cancelar la sentencia en PostgreSQL (`PostgresqlConnection.cancelRequest()`, ADR-0041) sin que la cancelación pueda alcanzar a una sentencia posterior de la misma conexión; si la conexión no puede garantizarse limpia, DEBE descartarse en vez de volver al pool.
- **FR-004**: Una respuesta cancelada o fallida NO DEBE guardar turno.
- **FR-005**: `POST /api/chat` DEBE emitir el mismo flujo SSE byte a byte que hoy.
- **FR-006**: El envío de feedback y la promoción DEBEN ser, cada uno, una sola transacción con `TransactionalOperator`, con los mismos bloqueos de fila (`FOR UPDATE`), el mismo `ON CONFLICT (turn_ref)` y la restricción única de `promoted_case_id`. El listado no abre transacción, como hoy.
- **FR-007**: Los errores DEBEN traducirse como hoy: errores de dominio del feedback sin envolver; clave duplicada al promover a `FeedbackAlreadyPromotedException`; cualquier otro fallo de acceso a datos, transacción o pool a `ConversationMemoryException` (lectura o escritura). La traducción va fuera de la transacción.
- **FR-008**: Los tipos (`uuid`, `bigint`, `text[]`, `timestamptz`, contadores y nulos) DEBEN leerse y escribirse igual que con JDBC. El esquema `chat` no tiene columnas `jsonb` ni `numeric`.

**Modo de persistencia y configuración**

- **FR-009**: `shoplab.persistence.mode` admite `jdbc` y `r2dbc` (por defecto), como fija el [patrón de LAB-136](../LAB-136-eval-service-r2dbc/contracts/migration-pattern.md), puntos 1 y 2: adaptadores JDBC aislados en `..persistence.jdbc..`, `DataSource` explícito solo en `jdbc`, Flyway con un `DataSource` privado que no es bean y que termina antes de la primera conexión reactiva.
- **FR-010**: La configuración, las dependencias y la fijación `scram` 3.3 DEBEN ser las del punto 3 del patrón, con `search_path` `chat,public`, **salvo `spring-boot-starter-opentelemetry`, que no se añade** (decidido por el coordinador que la spec eligiera la solución más pequeña; [research](research.md), D-8). `R2DBC_URL`, `POSTGRES_URL`, `POSTGRES_USER` y `POSTGRES_PASSWORD` no cambian de nombre.
- **FR-011**: Cada consulta reactiva se observa como métrica (`r2dbc-proxy`), sin valores de parámetros. NO DEBEN cambiar las trazas de Langfuse (mismo `trace_id` derivado de `requestId`, mismo árbol de spans, mismo destino) ni las cabeceras de las llamadas salientes, incluida `traceparent`.

**Pruebas y guardas**

- **FR-012**: Base de pruebas y batería de los dos puertos según el punto 7 del patrón, con prueba cruzada entre adaptadores, concurrencia de feedback y cancelación deterministas. Las pruebas que siembran o limpian con `JdbcTemplate` pasan a `DatabaseClient`, salvo las del adaptador JDBC.
- **FR-013**: BlockHound sin permisos JDBC; regla `noJdbcOutsideFlyway` de LAB-135 con sus fixtures y las exclusiones transitorias del punto 8 del patrón, y `Schedulers` prohibido en `..persistence.r2dbc..`.
- **FR-014**: Los contratos HTTP de `shoplab-contracts`, las pruebas de contrato y `golden-stream.txt` NO DEBEN cambiar.

**Entornos y documentación**

- **FR-015**: `shoplab-infra` fija `SHOPLAB_PERSISTENCE_MODE=jdbc` para `chat-service` en `dev`, en un PR propio, antes de la release del servicio.
- **FR-016**: El compose de `shoplab-helpdesk` sube la imagen de `chat-service` y le declara `R2DBC_URL`; el `README.md` de `chat-service` explica los modos y la vuelta atrás.

**Límites**

- **FR-017**: La historia NO DEBE cambiar esquemas ni migraciones, contratos, otros servicios ni frontend; no añade `statement_timeout`, outbox, retención de conversaciones ni medición de rendimiento; y no retira el adaptador JDBC.

**Outbox**: no existe en `origin/main` de `chat-service` (LAB-112 sin hacer), así que queda fuera de esta historia.

### Key Entities

Sin cambios de esquema: `chat.conversation_turn` (un turno completo, `turn_id` público) y `chat.feedback` (una valoración por turno, con la promoción a caso golden). Detalle en [data-model.md](data-model.md).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Cada criterio de aceptación de LAB-137 se señala en una prueba automatizada o en un paso de [quickstart.md](quickstart.md).
- **SC-002**: Cero cambios en los contratos, en `ChatContractBase`, en `golden-stream.txt` y en las aserciones de `ChatStreamContractTests`.
- **SC-003**: La misma batería pasa contra los dos adaptadores y la prueba cruzada no encuentra diferencias.
- **SC-004**: En 200 ciclos de cancelar y reutilizar la conexión, ninguna sentencia posterior resulta cancelada; toda lectura cancelada desaparece de la base en menos de 2 segundos.
- **SC-005**: En cualquier repetición de envíos concurrentes hay como máximo una valoración por turno y un turno por `caseId`.
- **SC-006**: Cobertura de líneas >= 80 %, sin violaciones de Checkstyle ni PMD ni hallazgos HIGH/CRITICAL de Trivy.
- **SC-007**: `make up` (clúster de `dev`, chat en `jdbc`) y `make up-all` (compose local, chat en `r2dbc`) levantan todo sano, sin pasadas de comprobación adicionales.

## Assumptions

- **A comprobar**, cada uno con una prueba antes de apoyarse en ello (detalle en [research.md](research.md)): que `cancelRequest()` no alcanza a la sentencia siguiente (ADR-0041 lo da por no probado); que cortar la conexión HTTP antes del primer evento cancela la lectura; que las etapas posteriores a la lectura no bloquean al pasar a ejecutarse en un hilo del driver; que `r2dbc-proxy` publica la métrica de consultas sin el starter de trazas; que el flujo SSE es idéntico; los tipos y el mapeo de la clave duplicada con el driver.
- LAB-136 está fusionada y su patrón es la referencia; no se vuelven a decidir sus puntos.
- **Decidido por el coordinador**: el orden `eval → catalog → chat → retrieval` de ADR-0041 es el de **activación** de `r2dbc` en `dev`. La release de `chat-service` no espera a la de `catalog-service`: su único requisito previo es el cambio de `shoplab-infra` (FR-015), y la activación es un commit posterior en infra.
- Claves del sprint: `eval` LAB-136, `chat` LAB-137, `retrieval` LAB-138 y LAB-139, `catalog` LAB-140. Este PR corrige las que el patrón de LAB-136 tenía cambiadas.
- El compose multi-repo de LAB-110 es `infra/docker-compose.yml` de `shoplab-helpdesk` y se levanta con `make up-all`. `make up` es el clúster de `dev`, que sigue en `jdbc`.
- Activar `r2dbc` en `dev` y retirar JDBC son de LAB-142; la medición de rendimiento, de LAB-141.
