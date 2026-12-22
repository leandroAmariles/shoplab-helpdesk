# Feature Specification: `eval-service` lee y guarda el historial de evaluación con R2DBC

**Feature Branch**: `feature/LAB-136-eval-service-r2dbc`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "LAB-136 (F9-04, epic LAB-132). Como desarrollador, quiero que `eval-service` lea y guarde el historial de evaluación con R2DBC, para estrenar el patrón en el servicio más sencillo antes de tocar el chat y la búsqueda." Depende de LAB-134, LAB-135 (fusionadas), LAB-130 y ADR-0041.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Guardar una ejecución con sus casos y resultados es una sola transacción reactiva (Priority: P1)

Como desarrollador, quiero que guardar una ejecución escriba `eval_run`, `eval_case` y `eval_result` con R2DBC en una sola transacción, para que una ejecución visible esté siempre completa aunque algo falle a mitad.

**Why this priority**: Es la escritura del servicio y la garantía de integridad del historial (LAB-31). Sin ella la migración no es equivalente.

**Independent Test**: Guardar una ejecución con varios resultados contra una base real, comprobar las tres tablas y el `SavedRun` devuelto; provocar un fallo a mitad y comprobar que ninguna tabla cambió.

**Acceptance Scenarios**:

1. **Given** una ejecución válida con N resultados, **When** se guarda, **Then** quedan una fila de `eval_run`, una de `eval_result` por resultado y las revisiones de caso que faltaban en `eval_case`, y el `SavedRun` informa los mismos `results` y `casesCreated` que con JDBC.
2. **Given** una ejecución cuyo tercer resultado rompe una restricción de la base después de haberse escrito la ejecución y los dos primeros resultados, **When** se guarda, **Then** el error es `EvalRunInvalidException` y ninguna de las tres tablas conserva filas de esa ejecución, tampoco las revisiones de caso que ella habría creado.
3. **Given** un `run_id` que ya existe, **When** se guarda otra ejecución con él, **Then** el error es `EvalRunAlreadyExistsException` y la ejecución original no cambia.
4. **Given** la base inaccesible o el pool agotado, **When** se guarda o se busca una ejecución, **Then** el error es `EvalStoreUnavailableException` y no queda nada a medias.
5. **Given** un guardado cuya suscripción se cancela a mitad (el cliente cierra la petición), **When** la transacción estaba abierta, **Then** se deshace y la conexión vuelve al pool.
6. **Given** dos guardados simultáneos con el mismo `run_id`, **When** terminan, **Then** exactamente uno tiene éxito y el otro recibe el conflicto.
7. **Given** una ejecución con un caso repetido (rompe `eval_result_case_once_per_run_key`, otra restricción única `23505`), **When** se guarda, **Then** el error es `EvalRunInvalidException`, no `EvalRunAlreadyExistsException`, y no queda nada de ella.

---

### User Story 2 - El historial se lee igual que antes, con los listados paginados en la base (Priority: P1)

Como desarrollador, quiero que el listado, el detalle y la comparación de `admin-eval` den los mismos datos con R2DBC, para que la pantalla y los contratos HTTP no noten el cambio.

**Why this priority**: Es la lectura del servicio y lo que ve el usuario. Los contratos de LAB-106 son el árbitro.

**Independent Test**: Sembrar tres ejecuciones, leerlas con el adaptador R2DBC y con el JDBC y comparar; ejecutar las pruebas de contrato de LAB-106 sin tocarlas.

**Acceptance Scenarios**:

1. **Given** ejecuciones guardadas, **When** se lista un tipo con `limit` y `origin`, **Then** la base devuelve solo las `limit` más recientes (`LIMIT` en la consulta), ya en orden cronológico, con `total`, `totalAllOrigins`, `origins` y las métricas de cada ejecución idénticos a los del adaptador JDBC.
2. **Given** más ejecuciones que el `limit`, **When** se lista, **Then** el servicio no lee las demás: la consulta lleva el límite y la lista no se recorta ni se invierte en memoria.
3. **Given** una ejecución guardada, **When** se pide su detalle, **Then** cabecera, resumen por ámbito, resultados, medias de métricas (`numeric`), fechas (`timestamptz`), `jsonb` (prompts, juez, evaluador, configuración de recuperación) y arreglos de texto coinciden con los de JDBC, incluidos los valores nulos (`judge`, `evaluator`, `commit_sha`, `abstained`, `trace_id`).
4. **Given** un `run_id` inexistente, **When** se busca, **Then** el resultado es vacío (`Optional.empty`), no un error.
5. **Given** dos ejecuciones del mismo tipo, **When** se comparan, **Then** el resultado es el mismo que con JDBC y que el de las consultas documentadas en `eval/queries/`.
6. **Given** las pruebas de contrato de LAB-106 de `eval-service`, **When** se ejecutan, **Then** pasan sin cambiar ningún archivo bajo `src/test/resources/contracts` ni `EvalContractBase`.
7. **Given** filas escritas por un adaptador, **When** las lee el otro, **Then** el resultado es el mismo en ambos sentidos (JDBC escribe y R2DBC lee, y al revés).

---

### User Story 3 - El adaptador se elige por configuración y JDBC se conserva una release (Priority: P1)

Como responsable de la plataforma, quiero elegir el adaptador con `shoplab.persistence.mode=jdbc|r2dbc`, con `r2dbc` por defecto, para activar la migración y volver atrás con un cambio de configuración.

**Why this priority**: Es la vuelta atrás que exige ADR-0041 y la que permite desplegar sin riesgo.

**Independent Test**: Arrancar el servicio en cada modo y comprobar qué adaptadores y qué `DataSource` existen; ejecutar la misma batería de pruebas de adaptador en los dos.

**Acceptance Scenarios**:

1. **Given** la propiedad sin definir, **When** arranca el servicio, **Then** usa los adaptadores R2DBC, no existe ningún bean `DataSource` ni adaptador JDBC y Flyway ha migrado antes de abrirse la primera conexión reactiva.
2. **Given** `shoplab.persistence.mode=jdbc`, **When** arranca, **Then** usa los adaptadores JDBC de hoy, con su `DataSource`, y el servicio responde igual que la versión anterior.
3. **Given** `shoplab.persistence.mode=r2dbc`, **When** arranca, **Then** se comporta como sin definir.
4. **Given** cualquier otro valor, **When** arranca, **Then** el arranque falla y el mensaje nombra la propiedad y los valores permitidos.
5. **Given** cualquiera de los dos modos, **When** se ejecuta la batería de pruebas de los puertos `EvalRunStorePort` y `EvalHistoryPort`, **Then** pasa con los mismos casos y los mismos resultados esperados.
6. **Given** los dos modos, **When** se consulta `/actuator/health`, **Then** la disponibilidad (readiness) responde sano con la base encendida y no disponible con la base apagada.

---

### User Story 4 - Sin bloqueo en el camino de producción y con las guardas de LAB-135 activas (Priority: P1)

Como desarrollador, quiero que el código de producción del servicio no bloquee, con BlockHound y ArchUnit de LAB-135 activos, para que la migración no pueda deshacerse sin que la CI lo note.

**Why this priority**: Es la garantía de que se estrenó el patrón de verdad y no solo se añadió código.

**Independent Test**: Ejecutar `./mvnw verify` con Docker: la suite pasa bajo BlockHound, la regla de arquitectura pasa en producción y falla con cada fixture de violación.

**Acceptance Scenarios**:

1. **Given** los adaptadores R2DBC, **When** se ejecutan bajo BlockHound en un hilo no bloqueante, **Then** completan sin `BlockingOperationError`.
2. **Given** la integración de BlockHound del servicio, **When** se inspeccionan sus permisos, **Then** no hay ninguno para `java.sql`, `javax.sql` ni el driver JDBC, ni comodines de paquete; cada permiso no JDBC nombra clase y método exactos y su motivo.
3. **Given** el código de producción, **When** corre la regla `noJdbcOutsideFlyway` de LAB-135 con las únicas exclusiones transitorias de la convivencia (paquete de los adaptadores JDBC, el paquete de `BlockingCalls` y `DatabaseConfig`), **Then** pasa; y **When** corre sin exclusiones sobre el código fuera de esos tres lugares, **Then** también pasa.
4. **Given** una clase nueva fuera de esas exclusiones que use `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` o `BlockingCalls`, **When** corre la regla, **Then** falla.
5. **Given** las reglas de arquitectura de LAB-111 que ya tiene el servicio, **When** se ejecutan, **Then** siguen pasando.
6. **Given** el código de producción de los adaptadores R2DBC, el dominio, los casos de uso y los controladores, **When** se revisan, **Then** ninguno usa `BlockingCalls`, `Schedulers` ni espera sobre un publicador; una regla de arquitectura lo comprueba también para `..persistence.r2dbc..`.
7. **Given** una petición con `X-Request-Id` que acaba en una consulta reactiva, **When** se ejecuta, **Then** la consulta produce un span `r2dbc.query` hijo de la traza de la petición, sin los valores de sus parámetros, y los logs de después de la consulta llevan ese `requestId` y el identificador de traza; todo bajo BlockHound y con `scram` 3.3 (se comprueba con una prueba que captura los spans en memoria; no hay interfaz donde verlos).

---

### User Story 5 - Funciona en local y en `dev` sin cambiar lo que corre (Priority: P2)

Como responsable de la plataforma, quiero que `dev` siga en JDBC hasta que se active la migración (LAB-142) y que el entorno local use R2DBC, para probar el camino nuevo sin tocar `dev`.

**Why this priority**: ADR-0041 exige que activar sea un solo commit y que la release no cambie `dev` por sí sola.

**Independent Test**: Renderizar el overlay `dev` de `eval-service`, levantar el clúster de `dev` con `make up` y el sistema completo con Docker Compose (`make up-all`) y revisar el modo con el que arranca el servicio en cada uno.

**Acceptance Scenarios**:

1. **Given** el cambio de `shoplab-infra`, **When** se renderiza `apps/eval-service/overlays/dev`, **Then** la configuración declara `SHOPLAB_PERSISTENCE_MODE=jdbc`, conserva `POSTGRES_URL` y `R2DBC_URL` y no cambia nada más.
2. **Given** que la release de `eval-service` despliega sola su imagen en `dev` (el job de despliegue actualiza `images:`), **When** se publica, **Then** el cambio de `shoplab-infra` ya está fusionado y el servicio arranca en `dev` con JDBC.
3. **Given** el `docker compose` multi-repo de `shoplab-helpdesk` (LAB-110) con la imagen de la release, **When** se levanta con `make up-all`, **Then** `eval-service` arranca en modo `r2dbc`, migra y queda sano, y `admin-eval` lista y guarda ejecuciones.
4. **Given** el clúster de `dev` (k3s) con la imagen nueva en modo `jdbc`, **When** se levanta con `make up`, **Then** todos los servicios quedan sanos y `eval-service` arrancó en `jdbc`.

---

### User Story 6 - El patrón queda escrito para LAB-137, LAB-139 y LAB-140 (Priority: P2)

Como desarrollador que migrará `catalog`, `chat` o `retrieval`, quiero una lista de los puntos del patrón que `eval-service` fija, para repetirlos sin volver a decidirlos.

**Why this priority**: Esta es la primera migración real; su valor se mide en cuánto ahorra a las siguientes.

**Independent Test**: Revisar que [contracts/migration-pattern.md](contracts/migration-pattern.md) cubre cada punto, apunta al archivo de `eval-service` que lo implementa y que la guía de servicios de `shoplab-helpdesk` lo enlaza.

**Acceptance Scenarios**:

1. **Given** la guía `docs/fases/F5-creacion-de-servicios-desde-plantilla.md`, **When** se lee, **Then** tiene una sección para migrar un servicio existente que enlaza el contrato del patrón.
2. **Given** el contrato del patrón, **When** se compara con el código de `eval-service`, **Then** cada punto tiene su archivo o prueba de referencia.

### Edge Cases

- Una conexión reactiva abierta antes de que Flyway termine no sabe codificar tipos de extensiones (ADR-0041): `eval` no los usa, pero la regla de orden es la del patrón y la cubre una prueba.
- `bind` con `null` lanza `IllegalArgumentException` antes de llegar a la base: los campos nulos (`commit_sha`, `assistant_model`, `judge`, `evaluator`, `abstained`, `trace_id`) se enlazan con su tipo.
- Una columna `jsonb` leída sin conversión llega como `io.r2dbc.postgresql.codec.Json`, no como texto: el adaptador debe devolver lo mismo que JDBC (texto que el servicio interpreta).
- Una fecha `timestamptz` debe dar el mismo instante, sin desplazamientos por la zona de la JVM.
- Una media `numeric` (`avg`) sin valores es `null`, no cero.
- `DataIntegrityViolationException` agrupa claves duplicadas, `NOT NULL`, `CHECK` y claves foráneas: solo la restricción `eval_run_run_id_key` es un conflicto; el resto es una ejecución inválida (LAB-135).
- Ningún error, log ni traza repite el texto de una pregunta o de una respuesta (LAB-31).
- El modo `jdbc` no puede depender de nada que solo exista en `r2dbc` y al revés, salvo la URL reactiva que la disponibilidad comprueba en los dos.
- La base no responde al arrancar: el servicio falla en la migración y lo dice (`ModuleMigrationException`), como hoy; no queda arrancado a medias.
- El pool está agotado: la petición falla al superar `max-acquire-time` con el error tipado, no espera sin límite.
- Un `limit` fuera de rango sigue rechazándose antes de tocar la base (validación del caso de uso, sin cambios).
- La exportación OTLP no se activa sola: sin la propiedad del endpoint de trazas (que no se declara, ni vacía) y con las métricas OTLP apagadas, el servicio no abre ninguna conexión de salida por ello.
- En modo `jdbc`, la disponibilidad (readiness) no vigila el pool JDBC que sirve el tráfico, sino la conexión reactiva; un pool JDBC agotado no la pone en no disponible.

## Clarifications

### Session 2026-12-21

- Q: "Listados de `admin-eval` paginados en la base (LIMIT/OFFSET o cursor) en vez de en memoria": ¿se añade un parámetro de paginación a la API? → A: **No.** Decisión del coordinador: el listado ya se pagina en la base con `LIMIT` (los `limit` más recientes, de 1 a 500) y solo se invierte en memoria para devolverlo en orden cronológico. El adaptador R2DBC conserva el `LIMIT` en SQL y resuelve el orden en la propia consulta, sin parámetros nuevos ni cambios de contrato. `offset` o cursor queda fuera por ser un cambio aditivo del contrato HTTP (tocaría `shoplab-contracts`, el stub de contrato, el gateway y el frontend); si se pide, será otra historia.
- Q: ¿"Sin `BlockingCalls`" contradice "se conserva el adaptador JDBC"? → A: no, según ADR-0041 (punto 5): mientras exista el adaptador JDBC, `BlockingCalls` se usa solo en él y la regla de LAB-135 excluye ese paquete; al retirarlo no queda ninguna excepción.
- Q: ¿Se añade a `eval-service` el trazado por consulta de la plantilla (`r2dbc-proxy`, starter de OpenTelemetry)? → A: **Sí** (decisión del coordinador tras la revisión cruzada; cambia la decisión inicial de dejarlo fuera). `eval-service` lleva `r2dbc-proxy` y `spring-boot-starter-opentelemetry` con la exportación OTLP apagada (`management.otlp.metrics.export.enabled: false` y sin declarar el endpoint de trazas) y, en pruebas, `opentelemetry-sdk-testing`, igual que la plantilla (LAB-134) y LAB-138. Motivo: la plantilla fija el stack R2DBC estándar para que migrar un servicio no exija decidir ninguna dependencia ni propiedad de persistencia (LAB-134, SC-003); y `eval` es el servicio más simple, el lugar más barato para validar pronto que el proxy convive con el pool, `TransactionalOperator`, `RequestIdFilter`, BlockHound y `scram` 3.3, antes de descubrirlo en `chat` o `retrieval`. Dejarlo fuera dividiría la flota entre servicios con spans `r2dbc.query` y servicios ciegos.

## Requirements *(mandatory)*

### Functional Requirements

**Adaptadores**

- **FR-001**: `eval-service` DEBE tener un adaptador R2DBC por puerto de salida (`EvalRunStorePort` y `EvalHistoryPort`) que lee y escribe `eval.eval_run`, `eval.eval_case` y `eval.eval_result`. Usa `DatabaseClient` porque el SQL es propio (`ON CONFLICT … RETURNING`, `jsonb_each`, `LATERAL`, agregados con `FILTER`). Los puertos siguen devolviendo `Mono`/`Flux` con las mismas firmas.
- **FR-002**: El dominio (`domain`), los casos de uso (`application`), los controladores y DTO (`infrastructure/in`) y los puertos NO DEBEN cambiar. La diferencia con `main` fuera de `infrastructure/out/persistence`, `shared/config`, `config` y los recursos de configuración es vacía.
- **FR-003**: Guardar una ejecución DEBE ser una sola transacción reactiva (`TransactionalOperator` sobre la cadena completa: ejecución, revisiones de caso y resultados). Si algo falla o se cancela, no queda ninguna fila de la ejecución ni revisión de caso creada por ella. La traducción de errores va fuera de la transacción.
- **FR-004**: Los tipos DEBEN leerse y escribirse igual que con JDBC: `jsonb` (se escribe como `jsonb` y se lee como texto), `timestamptz` (mismo instante en UTC), `numeric` (`BigDecimal`), arreglos `text[]`, identificadores `bigint` y valores nulos sin error.
- **FR-005**: Los errores DEBEN traducirse a los mismos tipos que hoy: solo `DuplicateKeyException` por la restricción `eval_run_run_id_key` es `EvalRunAlreadyExistsException`; otra violación de integridad es `EvalRunInvalidException("the database rejected the run")`; cualquier otro fallo de acceso a datos, de transacción o de pool es `EvalStoreUnavailableException`. Se decide por el tipo de excepción, el `SQLState` y el nombre de la restricción, nunca por texto de mensaje salvo ese nombre. Ningún error incluye texto de una pregunta o respuesta.
- **FR-006**: El listado DEBE usar `LIMIT` en la consulta, devolver las `limit` ejecuciones más recientes ya en orden cronológico resuelto en SQL (sin invertir la lista en memoria) y calcular las métricas de esas ejecuciones con una sola consulta por sus identificadores. `total`, `totalAllOrigins` y `origins` no cambian. No se añade `offset` ni cursor (ver Clarifications).
- **FR-007**: Las lecturas DEBEN cualificar las tablas con `eval.` como hoy, y la conexión reactiva DEBE tener `search_path` `eval,public`.

**Modo de persistencia**

- **FR-008**: La propiedad `shoplab.persistence.mode` DEBE admitir `jdbc` y `r2dbc`, con `r2dbc` por defecto. En cada modo solo existe el par de adaptadores de ese modo. Un valor distinto impide arrancar y el mensaje nombra la propiedad y los valores permitidos. El modo activo se escribe una vez en el log de arranque.
- **FR-009**: Los adaptadores JDBC DEBEN conservarse sin cambiar su comportamiento, aislados en un subpaquete propio (`..persistence.jdbc..`) para poder borrarlos de una vez (ADR-0041). `BlockingCalls` solo se usa desde ellos.
- **FR-010**: En modo `r2dbc` NO DEBE existir ningún bean `DataSource`. Flyway migra con un `DataSource` JDBC privado y sin pool (`DriverManagerDataSource`), creado dentro de `DatabaseConfig` y que recibe `ModuleSchemaMigrator` sin que sea un bean: no hay nada que cerrar y `ModuleSchemaMigrator` no cambia. En modo `jdbc` el servicio declara su `DataSource` de forma explícita, y con él `JdbcTemplate` y `TransactionTemplate` (ADR-0041).
- **FR-011**: La migración DEBE terminar antes de que se abra cualquier conexión reactiva, también en modo `r2dbc`; los adaptadores conservan `@DependsOn("moduleSchemaMigrator")` y ningún otro bean adquiere una conexión mientras se crea el contexto.
- **FR-012**: La lógica de conversión de `jsonb` y de las filas a objetos del dominio que no use tipos JDBC DEBE vivir fuera del paquete JDBC, para que retirar JDBC sea borrar un paquete.

**Configuración**

- **FR-013**: `eval-service` DEBE añadir el stack R2DBC estándar de la plantilla (LAB-134), todo con la versión del BOM de Spring Boot: `spring-boot-starter-data-r2dbc`, `r2dbc-postgresql` (alcance `compile`: el adaptador lee el nombre de la restricción de `PostgresqlException`), `r2dbc-pool`, `r2dbc-proxy` y `spring-boot-starter-opentelemetry`; en pruebas, `opentelemetry-sdk-testing`. Y conservar `spring-boot-starter-jdbc`, `postgresql` y Flyway (ADR-0041: JDBC solo para Flyway y para el adaptador de convivencia).
- **FR-014**: DEBE añadir la fijación `scram-client` y `scram-common` 3.3 (desviación por CVE-2026-53712 de LAB-134) y comprobar que el driver JDBC y el reactivo conviven con ella.
- **FR-015**: `application.yml` DEBE declarar `spring.r2dbc.*` con `R2DBC_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, el `search_path` `eval,public` y el pool de la plantilla (`initial-size` 2, `max-size` 10, `max-idle-time` 10m, `max-acquire-time` 5s, `validation-query`), conservar `spring.datasource.*` para JDBC y Flyway, y hacer que la disponibilidad (readiness) dependa de `r2dbc`. `/actuator/prometheus` DEBE publicar `r2dbc.pool.*`. La exportación OTLP DEBE quedar apagada: `management.otlp.metrics.export.enabled: false` y la propiedad del endpoint de trazas sin declarar (ni vacía), como la plantilla.
- **FR-016**: Las variables que `dev` define hoy (`POSTGRES_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `R2DBC_URL`) NO DEBEN cambiar de nombre ni de significado.
- **FR-026**: Cada consulta reactiva DEBE producir un span `r2dbc.query` hijo de la traza de la petición, sin valores de parámetros, y `requestId` y el identificador de traza DEBEN llegar a los logs de la cadena de base de datos sin cruzarse entre peticiones. No se añade ningún destino de trazas; el criterio se verifica con una prueba que captura los spans en memoria.

**Pruebas y guardas**

- **FR-017**: El servicio DEBE adoptar la base de pruebas de LAB-135: una clase base con el contenedor `pgvector/pgvector:0.8.7-pg16` en un campo estático con `@ServiceConnection` acotado a `R2dbcConnectionDetails` y `FlywayConnectionDetails`, que conserva el `search_path` y no expone `DataSource`. Mientras exista `ModuleSchemaMigrator` y el modo `jdbc`, la clase base fija además `spring.datasource.*` (URL, usuario y contraseña) desde `TestDatabase.instance()` con `@DynamicPropertySource`, sin registrar `JdbcConnectionDetails` ni ningún bean `DataSource` en modo `r2dbc`. Las pruebas que sembraban o limpiaban con `JdbcTemplate` usan `DatabaseClient`; solo las del adaptador JDBC conservan `JdbcTemplate`.
- **FR-018**: DEBE haber una batería de pruebas de los dos puertos que se ejecute contra los dos adaptadores con los mismos casos y resultados esperados, con `StepVerifier` y plazos acotados: éxito, vacío, errores tipados, transacción completa o nada (fallo inyectado después de la primera escritura y clave duplicada), una clave duplicada de otra restricción que no es un conflicto de `run_id`, cancelación con la transacción abierta y devolución de la conexión al pool, valores nulos, `text[]` vacíos y tipos. Una prueba cruzada escribe con un adaptador y lee con el otro.
- **FR-019**: Las pruebas de contrato de LAB-106 y las pruebas de equivalencia con `eval/queries/` DEBEN pasar sin cambios en los archivos de contrato ni en `EvalContractBase`.
- **FR-020**: BlockHound DEBE vigilar toda la suite sin permisos para JDBC ni comodines; cada permiso no JDBC nombra clase y método exactos y su motivo. Desde el principio se añade el de la plantilla, `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (la lectura de `/dev/urandom` del cliente SCRAM al autenticar una conexión nueva): en Windows no dispara BlockHound nunca y en Linux, el de la CI, falla siempre (`specs/LAB-135-reactive-persistence-testing/validation.md`). Se conserva la prueba negativa de LAB-135 (una llamada JDBC en un hilo no bloqueante falla). El permiso heredado de Kotlin (LAB-84) no se toca: no es JDBC ni comodín y quitarlo es una limpieza ajena a esta historia.
- **FR-021**: La regla `noJdbcOutsideFlyway` de LAB-135, con sus fixtures de autoverificación, DEBE copiarse y activarse. En esta release usa las exclusiones transitorias mínimas (`..persistence.jdbc..`, el paquete de `BlockingCalls` y `DatabaseConfig`); no hay ninguna otra. Las reglas de LAB-111 se conservan y la que prohíbe `Schedulers` en dominio, aplicación y capa web se amplía a `..persistence.r2dbc..` (con su fixture), porque hoy no la cubría. Los fixtures de LAB-135 viven en un paquete aparte del de LAB-111 para no interferir con sus pruebas. Al retirar JDBC se pasa a la sobrecarga sin parámetros.

**Entornos y documentación**

- **FR-022**: `shoplab-infra` DEBE fijar `SHOPLAB_PERSISTENCE_MODE=jdbc` en la configuración de `eval-service` en `dev` antes de que se publique la release, y no cambiar nada más. Activar `r2dbc` en `dev` (LAB-142) es después un solo commit.
- **FR-023**: `shoplab-helpdesk` DEBE declarar `R2DBC_URL` para `eval-service` en su `docker compose` y subir su imagen a la release, de modo que el sistema completo en local (`make up-all`) use `r2dbc`; `make up` (clúster de `dev`) debe seguir levantando todos los servicios sanos.
- **FR-024**: La documentación DEBE incluir el `README.md` de `eval-service` (modos, variables y cómo volver atrás) y la sección de migración de la guía `docs/fases/F5-creacion-de-servicios-desde-plantilla.md`, con el contrato [contracts/migration-pattern.md](contracts/migration-pattern.md).

**Límites**

- **FR-025**: La historia NO DEBE cambiar esquemas ni migraciones de base de datos, contratos HTTP (OpenAPI, `shoplab-contracts`, gateway, frontend) ni otros servicios; no añade `offset` ni cursor, un destino de trazas (los spans quedan solo en memoria y en los logs), `statement_timeout`, `cancelRequest()` ni escritura por lotes; y no retira el adaptador JDBC.

### Key Entities

No hay entidades de negocio nuevas ni cambios de esquema. Las tres tablas son las de LAB-31 (V2 de `eval`): `eval_run` (una fila por ejecución, con `jsonb` de prompts, juez, evaluador y configuración), `eval_case` (una revisión de un caso del dataset, única por `case_id` y `content_hash`) y `eval_result` (lo que dio un caso en una ejecución, con `scores jsonb`, arreglos de documentos y `trace_id`). Detalle en [data-model.md](data-model.md).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100 % de los criterios de aceptación de LAB-136 se puede señalar en una prueba automatizada o en un paso de validación.
- **SC-002**: Las pruebas de contrato de LAB-106 pasan con cero cambios en `src/test/resources/contracts` y en `EvalContractBase`.
- **SC-003**: La misma batería de pruebas de los puertos pasa contra los dos adaptadores, y la prueba cruzada lee en cada adaptador lo que escribió el otro sin diferencias.
- **SC-004**: Cobertura de líneas >= 80 %, sin violaciones de Checkstyle ni PMD y sin hallazgos HIGH/CRITICAL de Trivy (con `scram` 3.3).
- **SC-005**: `make up` (clúster de `dev`, con `eval-service` en `jdbc`) levanta todos los servicios sanos, sin pasadas de comprobación adicionales, y `make up-all` (Docker Compose, con `eval-service` en `r2dbc`) también.
- **SC-006**: Ningún archivo de `domain`, `application` ni `infrastructure/in` cambia, y no queda `BlockingCalls`, `Schedulers` ni `java.sql`/`javax.sql` fuera de los tres lugares de la convivencia y de la migración de Flyway.
- **SC-007**: Migrar `catalog`, `chat` o `retrieval` (LAB-137, LAB-139, LAB-140) no exige decidir la propiedad de modo, la forma de tratar el `DataSource`, la traducción de errores, la base de pruebas ni la regla de arquitectura: están en [contracts/migration-pattern.md](contracts/migration-pattern.md).

## Assumptions

- LAB-130, LAB-134 y LAB-135 están fusionadas; `shoplab-service-template` `main` tiene la configuración de R2DBC, la base de pruebas, la regla ArchUnit y la excepción de BlockHound de `/dev/urandom`.
- `R2DBC_URL` de `eval-service` ya está declarada en `shoplab-infra` (LAB-134). Las credenciales son las mismas para R2DBC, JDBC y Flyway.
- El job de despliegue de `shoplab-eval-service` actualiza la imagen de `dev` en cada release; por eso la fijación de `jdbc` en `dev` se fusiona antes.
- La retirada del adaptador JDBC (borrar paquete, `BlockingCalls`, propiedad y dependencias JDBC salvo Flyway) y la activación de `r2dbc` en `dev` son posteriores (ADR-0041, puntos 2 y 4; LAB-142) y no forman parte de esta historia.
- Con el modo `jdbc` el servicio sigue necesitando una `R2DBC_URL` válida solo para la comprobación de disponibilidad; `dev` ya la declara.
- No se mide rendimiento (LAB-141) ni se escribe por lotes (LAB-138): el guardado inserta los resultados uno a uno dentro de la transacción.
- La comprobación de entorno al cierre de la implementación es `make up` funcionando (clúster de `dev`); `make up-all` es el compose local de LAB-110, donde `eval-service` corre en `r2dbc`.
- El tipo de la PR del código es `feat` (cambia el comportamiento por defecto del servicio) y las de infra y documentación no publican release.
