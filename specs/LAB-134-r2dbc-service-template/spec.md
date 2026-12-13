# Feature Specification: R2DBC configurado de serie en la plantilla de servicio

**Feature Branch**: `feature/LAB-134-r2dbc-service-template`

**Created**: 2026-12-13

**Status**: Draft

**Input**: User description: "LAB-134 (F9-02, epic LAB-132). Como desarrollador, quiero que la plantilla de servicio traiga R2DBC configurado de serie, con Flyway todavía sobre JDBC, para que cada servicio migre cambiando adaptadores y no peleando con la configuración." Depende de LAB-133 (ADR-0041) y LAB-103.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Un servicio generado arranca con acceso reactivo y migra su esquema (Priority: P1)

Como desarrollador que genera un servicio desde la plantilla, quiero que ya traiga la conexión reactiva y las migraciones configuradas por separado, para escribir adaptadores sin tocar la configuración.

**Why this priority**: Es el núcleo de la historia y lo que desbloquea la migración de los servicios (LAB-136 a LAB-140).

**Independent Test**: Generar un servicio desde la plantilla, arrancarlo contra una base vacía, comprobar que el esquema queda migrado y que una consulta reactiva lee y escribe en la tabla del esquema del servicio.

**Acceptance Scenarios**:

1. **Given** una base vacía, **When** el servicio arranca, **Then** las migraciones se aplican en el esquema del servicio y quedan registradas en `<esquema>.flyway_schema_history`.
2. **Given** el servicio arrancado, **When** una consulta reactiva usa el nombre de una tabla sin esquema, **Then** la resuelve en el esquema del servicio y los tipos y operadores de `public` siguen disponibles.
3. **Given** el servicio arrancado, **When** se inspeccionan sus componentes, **Then** no hay ningún origen de datos JDBC disponible para el código de la aplicación.
4. **Given** una migración que crea la extensión `vector`, **When** el servicio arranca con conexiones iniciales en el pool, **Then** la migración termina antes de que se abra la primera conexión reactiva y un vector se puede escribir y leer.
5. **Given** un servicio generado desde la plantilla, **When** se levanta en local con `docker compose up`, **Then** arranca, migra y queda sano.

---

### User Story 2 - La salud y el uso del pool se ven desde fuera (Priority: P1)

Como responsable de la plataforma, quiero ver si la base responde y cómo se usa el pool de conexiones, para detectar una base caída o un pool agotado.

**Why this priority**: Con R2DBC desaparece la comprobación de salud JDBC; sin sustituto, el servicio no arrancaría o daría por buena una base caída.

**Independent Test**: Consultar salud y métricas de un servicio generado con la base encendida y apagada, y abrir el dashboard base.

**Acceptance Scenarios**:

1. **Given** la base accesible, **When** se consulta `/actuator/health`, **Then** responde sano e incluye la comprobación reactiva de la base.
2. **Given** la base inaccesible, **When** se consulta la disponibilidad (readiness), **Then** responde no disponible.
3. **Given** el servicio con tráfico, **When** se consulta `/actuator/prometheus`, **Then** publica las conexiones del pool adquiridas, ociosas y pendientes (`r2dbc.pool.*`).
4. **Given** el dashboard base de LAB-102, **When** se elige un servicio con R2DBC, **Then** un panel muestra esas tres series; para un servicio JDBC el panel sale sin datos, sin errores.

---

### User Story 3 - Una petición se puede seguir hasta la base (Priority: P2)

Como desarrollador que investiga un fallo, quiero que los logs y las trazas de la cadena de base de datos lleven el `requestId` y la traza de la petición, para relacionar una consulta con quien la provocó.

**Why this priority**: No bloquea el arranque, pero sin ello los logs de la parte reactiva de la base quedan huérfanos.

**Independent Test**: Lanzar una petición con `X-Request-Id` que acabe en una consulta y revisar los logs emitidos en los hilos del driver y los spans registrados.

**Acceptance Scenarios**:

1. **Given** una petición con `X-Request-Id`, **When** se registra un log después de una consulta reactiva, **Then** el log lleva ese `requestId` y el identificador de traza.
2. **Given** la misma petición, **When** se ejecuta la consulta, **Then** se crea un span de la consulta hijo de la traza de la petición, sin los valores de sus parámetros (se comprueba con una prueba: no hay interfaz donde verlo).
3. **Given** dos peticiones concurrentes, **When** sus consultas se ejecutan en los mismos hilos, **Then** ningún log lleva el `requestId` de la otra.

---

### User Story 4 - Dev recibe las variables nuevas sin romper lo que corre (Priority: P2)

Como responsable de la plataforma, quiero que `shoplab-infra` declare ya las variables de R2DBC para `dev`, para que cada migración no tenga que inventarlas y los servicios JDBC sigan funcionando.

**Why this priority**: No la necesita la plantilla en local, pero sí el primer despliegue de un servicio migrado.

**Independent Test**: Renderizar el overlay `dev`, comprobar las variables y levantar el entorno con `make up`.

**Acceptance Scenarios**:

1. **Given** el cambio de `shoplab-infra`, **When** se renderizan `dev` y la base de ejemplo `apps/_template`, **Then** las variables JDBC de los servicios actuales no cambian, los cuatro servicios con base de datos tienen además `R2DBC_URL` con su propia base y `apps/_template` la declara para los servicios nuevos.
2. **Given** los servicios JDBC desplegados, **When** se levanta el entorno con `make up`, **Then** todos quedan sanos.

### Edge Cases

- El grupo de disponibilidad sigue nombrando la comprobación JDBC, que ya no existe: el servicio no arranca. Debe nombrar la reactiva.
- Una conexión reactiva abierta antes de `CREATE EXTENSION vector` no sabe codificar vectores (ADR-0041).
- Un `search_path` con solo el esquema del servicio deja sin resolver `vector` y sus operadores (ADR-0041).
- La URL reactiva empieza por `r2dbc:postgresql://` y la de Flyway por `jdbc:postgresql://`; no son intercambiables.
- La base no responde al arrancar: el servicio falla en la migración y lo dice; no queda arrancado a medias.
- El pool está agotado: la petición falla al superar `max-acquire-time`, la responde el manejador central de errores y no
  espera sin límite.
- Un log emitido fuera de una petición no hereda el `requestId` de una petición anterior del mismo hilo.

## Clarifications

### Session 2026-12-13

Decisiones del usuario, recibidas a través del coordinador.

- Q: ¿Dónde van los spans, si no hay trazado general ni colector? → A: la plantilla añade el trazado; spans e
  identificador de traza en los logs; exportación OTLP apagada por defecto y activable por variable. Sin Langfuse ni un
  almacén de trazas nuevo. **Por ahora los spans no se ven en ninguna interfaz**: el criterio se comprueba con una prueba
  que captura los spans en memoria y con el identificador de traza de los logs.
- Q: ¿Dónde vive el `docker compose` de un servicio generado? → A: en `shoplab-service-template` (PostgreSQL con pgvector
  y el servicio).
- Q: ¿Dónde declara `shoplab-infra` `R2DBC_URL`? → A: en `apps/_template` y en la configuración de `eval-service`,
  `catalog-service`, `chat-service` y `retrieval-service`. Ese cambio toca la configuración de los cuatro en `dev`.

## Requirements *(mandatory)*

### Functional Requirements

**Dependencias y configuración (plantilla)**

- **FR-001**: La plantilla DEBE incluir `spring-boot-starter-data-r2dbc`, `r2dbc-postgresql` y `r2dbc-pool`; para el trazado (FR-010 y FR-011), `r2dbc-proxy` y `spring-boot-starter-opentelemetry` y, solo en pruebas, `opentelemetry-sdk-testing`. Todas con las versiones del BOM de Spring Boot, sin fijar ninguna a mano.
- **FR-002**: `spring-boot-starter-jdbc` y el driver JDBC DEBEN quedar solo como dependencias de Flyway; ningún código de la plantilla accede a la base por JDBC (ADR-0041).
- **FR-003**: La plantilla DEBE configurar `spring.r2dbc.*`: URL y credenciales por variables de entorno (`R2DBC_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`) y pool con `initial-size`, `max-size`, `max-idle-time`, `max-acquire-time` y `validation-query`.
- **FR-004**: La plantilla DEBE configurar `spring.flyway.url/user/password` separados de R2DBC. Flyway migra al arrancar y su origen de datos no se expone como componente de la aplicación.
- **FR-005**: La migración DEBE terminar antes de que el pool abra su primera conexión, también las de `initial-size`.
- **FR-006**: La conexión reactiva DEBE usar un `search_path` con el esquema del servicio y `public`. La ubicación y el contenido de `flyway_schema_history` no cambian.

**Observabilidad**

- **FR-007**: `/actuator/health` DEBE incluir la comprobación de R2DBC, y la disponibilidad (readiness) DEBE depender de ella.
- **FR-008**: `/actuator/prometheus` DEBE publicar las métricas `r2dbc.pool.*`, al menos conexiones adquiridas, ociosas y pendientes.
- **FR-009**: El dashboard base de LAB-102 DEBE tener un panel con esas tres series por servicio.
- **FR-010**: `requestId` y traza DEBEN propagarse al MDC también en la cadena de base de datos, sin cruzarse entre peticiones.
- **FR-011**: Cada consulta reactiva DEBE producir un span hijo de la traza de la petición, sin valores de parámetros. La plantilla crea las trazas; la exportación OTLP queda apagada por defecto y se activa por variable de entorno. No se añade ningún destino de trazas: los spans no se ven en ninguna interfaz por ahora y el requisito se verifica con una prueba.

**Entornos**

- **FR-012**: Un servicio generado desde la plantilla DEBE funcionar en local con `docker compose up`. La plantilla trae su propio archivo de compose, con PostgreSQL (pgvector) y el servicio, que el servicio generado hereda.
- **FR-013**: `shoplab-infra` DEBE declarar `R2DBC_URL` para `dev`, en la base de ejemplo para servicios nuevos y en la configuración de `eval-service`, `catalog-service`, `chat-service` y `retrieval-service`, sin cambiar las variables que usan hoy con JDBC.

**Límites**

- **FR-014**: La historia NO DEBE cambiar el código, los contratos HTTP ni los esquemas de los servicios existentes.
- **FR-015**: La historia NO incluye la base de pruebas ni las reglas de arquitectura (LAB-135) ni la migración de ningún servicio (LAB-136 a LAB-140), y no sube versiones ni dependencias ajenas.
- **FR-016**: El `README.md` de la plantilla y la guía para crear servicios de `shoplab-helpdesk` DEBEN describir la configuración nueva.

### Key Entities

No hay datos de negocio nuevos ni cambios de esquema.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un servicio recién generado queda sano en local sin editar ningún archivo de configuración.
- **SC-002**: El 100 % de los criterios de aceptación de LAB-134 se puede señalar en una prueba o en un paso de validación.
- **SC-003**: Migrar un servicio (LAB-136 a LAB-140) no exige decidir ninguna propiedad, variable ni dependencia de persistencia nueva.
- **SC-004**: `make up` sigue levantando el entorno de `dev` con todos los servicios sanos.
- **SC-005**: Dado un `requestId`, se encuentran los logs de esa petición con su identificador de traza, y una prueba
  demuestra que el span de la consulta pertenece a esa misma traza.

## Assumptions

- LAB-133 (ADR-0041) y LAB-103 están terminadas.
- Las credenciales son las mismas para R2DBC y Flyway (el rol del servicio), con las variables que ya usa la plantilla (`POSTGRES_USER`, `POSTGRES_PASSWORD`); `POSTGRES_URL` sigue siendo la URL JDBC, ahora solo de Flyway.
- La plantilla es para servicios nuevos: no lleva adaptador JDBC ni la propiedad `shoplab.persistence.mode`.
- "Dashboard base" es el dashboard por servicio de LAB-102 (`ShopLab · JVM`), que ya tiene la variable de aplicación; no se crea un dashboard nuevo.
- La plantilla no tiene entidades ni repositorios propios: las pruebas usan la tabla de ejemplo de su migración inicial.
- El tiempo máximo y la cancelación de consultas (ADR-0041) son de cada adaptador; la plantilla no fija `statement_timeout`.
- Ver spans en una interfaz necesita un destino de trazas, que queda fuera de esta historia.
