# F5 · Creación de nuevos servicios desde `shoplab-service-template` y CI/CD con `shoplab-ci`

Esta guía define el procedimiento oficial para crear un nuevo microservicio en su propio repositorio o extraer un módulo existente a partir del arquetipo oficial **`shoplab-service-template`**, conectarlo a los pipelines reutilizables de **`shoplab-ci`** y habilitar su entrega continua en **`shoplab-infra`**.

Forma parte del bloque de extracción temprana establecido en [ADR-0031](../adr/0031-extraccion-temprana-de-servicios.md) (LAB-128) y da cumplimiento a los estándares de arquitectura y soberanía de datos fijados en [ADR-0015](../adr/0015-limites-de-contexto-y-repositorios.md) y [docs/mapa-servicios.md](../mapa-servicios.md) (LAB-103).

---

## 1. Principios Mandatorios de Arquitectura

1. **Un repositorio por servicio**: Todo servicio nuevo o extraído nace en su propio repositorio GitHub (`shoplab-<servicio>-service`).
2. **Cero dependencias de código entre servicios**: Queda estrictamente prohibido que un servicio dependa de clases, JARs o código del monolito `shoplab-helpdesk` o de repositorios hermanos. La única dependencia externa permitida es el paquete de contratos de **`shoplab-contracts`** (`com.shoplab:shoplab-contracts`).
3. **Soberanía estricta de base de datos**: Cada servicio es dueño exclusivo de su esquema en PostgreSQL (`spring.flyway.schemas=<servicio>`), con sus propias migraciones en `db/migration/<servicio>` y su tabla `<servicio>.flyway_schema_history`. Están prohibidas las claves foráneas inter-esquema y los `JOIN` entre contextos de negocio.
4. **Infraestructura técnica replicada (`shared`)**: En lugar de una librería común Maven de dominio, el andamiaje técnico transversal (`GlobalExceptionHandler`, `ResponseCodeEnum`, `CorrelationFilter`, `SecureLogger`) se distribuye como código fuente dentro de la plantilla y evoluciona de forma autónoma en cada servicio.

---

## 2. Paso a Paso: Crear un Servicio desde la Plantilla

El proceso completo está optimizado para ejecutarse en menos de 15 minutos:

### Paso 1: Instanciar el Repositorio en GitHub
1. Navegar al repositorio plantilla [`leandroamariles/shoplab-service-template`](https://github.com/leandroamariles/shoplab-service-template).
2. Hacer clic en **Use this template** -> **Create a new repository**.
3. Asignar el nombre oficial según la matriz de `docs/mapa-servicios.md`:
   * Ejemplo para catálogo: `shoplab-catalog-service`
   * Ejemplo para pedidos: `shoplab-order-service`
   * Ejemplo para tickets: `shoplab-ticket-service`
4. Clonar el nuevo repositorio en local:
   ```bash
   git clone git@github.com:leandroamariles/shoplab-catalog-service.git
   cd shoplab-catalog-service
   ```

### Paso 2: Parametrizar Identificadores y Esquema
Reemplazar los placeholders estándar `template` por el nombre asignado al microservicio:

1. **`pom.xml`**:
   * `<artifactId>catalog-service</artifactId>`
   * `<name>catalog-service</name>`
   * También `release-please-config.json`, `README.md` y los dos workflows de `.github/workflows/`.
2. **Paquetes Java**:
   * Renombrar `src/main/java/com/shoplab/template` a `src/main/java/com/shoplab/catalog`.
   * Renombrar `TemplateServiceApplication.java` a `CatalogServiceApplication.java`.
3. **Catálogo de Códigos de Error (`ResponseCodeEnum.java`)**:
   * Ajustar el prefijo a la convención del servicio (`CATL`, `ORDR`, `TCKT`, `CHAT`, `RETR`):
     ```java
     INVALID_REQUEST("CATL_GE_00001", "Invalid request parameters", HttpStatus.BAD_REQUEST),
     RESOURCE_NOT_FOUND("CATL_GE_00002", "Requested resource not found", HttpStatus.NOT_FOUND),
     DATABASE_ERROR("CATL_DB_00001", "Persistence layer failure", HttpStatus.INTERNAL_SERVER_ERROR);
     ```
4. **Esquema de base de datos (`application.yml`)**: la aplicación accede por **R2DBC** y JDBC queda solo para que
   Flyway migre al arrancar ([ADR-0041](../adr/0041-persistencia-reactiva-con-r2dbc.md)), con un esquema propio. Cambiar el
   esquema por defecto en **todas** las apariciones de `${SERVICE_SCHEMA:template}` (si queda alguna en `r2dbc`, las
   consultas buscan en el esquema equivocado) y el nombre de la base en las dos URL:
   ```yaml
   spring:
     application:
       name: catalog-service
     r2dbc:
       url: ${R2DBC_URL:r2dbc:postgresql://localhost:5432/catalog}
       properties:
         schema: ${SERVICE_SCHEMA:catalog},public
     flyway:
       url: ${POSTGRES_URL:jdbc:postgresql://localhost:5432/catalog}
       schemas: ${SERVICE_SCHEMA:catalog}
       default-schema: ${SERVICE_SCHEMA:catalog}
       locations: classpath:db/migration/${SERVICE_SCHEMA:catalog}
   ```
   El resto (credenciales, pool, salud y métricas) viene de la plantilla y no hay que decidirlo.
5. **Carpeta de Migraciones**:
   ```bash
   mv src/main/resources/db/migration/template src/main/resources/db/migration/catalog
   ```
   Las pruebas de persistencia nombran el esquema `template` y la carpeta `db/migration/template`: cambiarlos también.
6. **`compose.yaml`**: cambiar el nombre de la base si el servicio no usa `shoplab` en local.

### Qué trae de serie la persistencia

| Variable | Quién la usa | Valor local por defecto |
| --- | --- | --- |
| `R2DBC_URL` | Aplicación | `r2dbc:postgresql://localhost:5432/shoplab` |
| `POSTGRES_URL` | Solo Flyway | `jdbc:postgresql://localhost:5432/shoplab` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | R2DBC y Flyway | `shoplab` y un marcador solo local |
| `SERVICE_SCHEMA` | R2DBC y Flyway | `template` |

* Ningún código de la aplicación usa JDBC ni obtiene un `DataSource`.
* Ningún bean adquiere una conexión reactiva mientras arranca el servicio: se abriría antes de que Flyway migre.
* La disponibilidad (readiness) depende de la base (`r2dbc`) y el pool se ve en `r2dbc_pool_*` (panel "Pool R2DBC" de
  `ShopLab · JVM`).
* Los logs llevan `requestId` y `traceId`, y cada consulta es un span sin los valores de sus parámetros. Los spans **no
  se exportan** y hoy no hay dónde verlos; la exportación OTLP se activa con
  `MANAGEMENT_OPENTELEMETRY_TRACING_EXPORT_OTLP_ENDPOINT`.

---

## 3. Verificación Local Obligatoria

Antes de enviar el primer commit, ejecutar la validación completa en local:

```bash
./mvnw clean verify
```

Necesita Docker y credenciales para GitHub Packages: un servidor `github-shoplab-contracts` en `~/.m2/settings.xml`
con un token `read:packages`. Para la imagen, la credencial va como secreto de construcción:

```bash
GITHUB_TOKEN=... docker build --secret id=github_token,env=GITHUB_TOKEN .
```

Este comando verifica automáticamente:
1. **Compilación y Tests Unitarios**: Suite reactiva con JUnit 5, Mockito y StepVerifier.
2. **Integración con Testcontainers**: Ejecución de migraciones Flyway contra PostgreSQL 16 real en contenedor desechable.
   Las pruebas heredan de `ReactivePersistenceIntegrationTestBase` (ver [Pruebas de persistencia reactiva](#pruebas-de-persistencia-reactiva)).
3. **Puerta de Cobertura JaCoCo (≥80 %)**: Verifica que la cobertura de líneas alcance o supere el 80 %.
4. **Pruebas de Arquitectura Hexagonal con ArchUnit**:
   * Comprueba que la capa `domain` no importe dependencias de Spring, Reactor ni JPA.
   * Comprueba que no existan dependencias hacia `com.shoplab.helpdesk..` (aislamiento del monolito).
   * Comprueba que los controladores deleguen en puertos y no construyan `ResponseEntity` de error directo.
   * Comprueba con `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway()` que el código de producción no use
     `java.sql`, `javax.sql`, Spring JDBC (`JdbcTemplate`, `JdbcClient`) ni `BlockingCalls`, salvo la configuración de
     Flyway.
5. **BlockHound**: toda la suite corre vigilada y sin excepciones JDBC.

### Pruebas de persistencia reactiva

La plantilla entrega (LAB-135) la base de pruebas que adoptan los servicios al migrar a R2DBC. Se copia como código
fuente (principio 4): no hay una librería Maven compartida.

* **`ReactivePersistenceIntegrationTestBase`**: clase base abstracta (`@SpringBootTest`) con un único PostgreSQL
  `pgvector/pgvector:0.8.7-pg16` por JVM, el mismo de `compose.yaml` e `infra/docker-compose.yml`. Lo declara un campo
  estático `@ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})`: R2DBC y Flyway
  reciben la conexión y no existe ningún `DataSource` para la aplicación. El contenedor **no** es un bean, porque Spring
  Boot detiene todo bean `Startable` al destruir un contexto, también con `destroyMethod = ""`.
  `TestDatabaseConfiguration` conserva `spring.r2dbc.properties` (el `search_path` `<esquema>,public`), que
  `@ServiceConnection` descarta. Las pruebas que sobrescriben las URL (base vacía o caída) no la heredan y usan
  `TestDatabase.register`.
* **`StepVerifier` y errores por `SQLState`**: cada adaptador R2DBC prueba éxito, vacío, error traducido y cancelación
  de un `Flux` (con `r2dbc.pool.acquired` de vuelta a 0). Solo la clave duplicada (`DuplicateKeyException` o `SQLState`
  `23505`) es `BusinessException`; el resto (p. ej. `NOT NULL`, `23502`, o SQL técnico) es `TechnicalException`.
  `DatabaseClient.bind` lanza con `null`: se usa `bindNull`.
* **Rollback reactivo**: `TransactionalOperator` en una escritura múltiple. La prueba confirma que la primera escritura
  ocurrió dentro de la transacción antes del fallo y que una consulta posterior no encuentra nada; también prueba el
  commit.
* **BlockHound sin excepciones JDBC**: `BlockHoundSessionListener` lo instala una vez por sesión y
  `TemplateBlockHoundIntegration` no permite JDBC ni comodines; su único permiso es la lectura de `/dev/urandom` del JDK en Linux
  (`NativePRNG$RandomIO#implNextBytes`), que piden el cliente SCRAM del driver y `UUID.randomUUID`, y que en Windows no aparece. `BlockHoundJdbcDetectionTest` demuestra que
  una llamada JDBC en un hilo no bloqueante falla con `BlockingOperationError`.
* **Regla ArchUnit de persistencia reactiva**: `noJdbcOutsideFlyway()` está activa sin excepciones en la plantilla.
  Un servicio que convive con JDBC (`shoplab.persistence.mode=jdbc|r2dbc`, ADR-0041) mueve sus adaptadores heredados
  a un subpaquete `..persistence.jdbc..` y usa
  `noJdbcOutsideFlyway(List.of("..jdbc..", "..blocking.."), List.of("DatabaseConfig"))`, de modo que los adaptadores
  R2DBC de `..persistence..` siguen vigilados; al retirar JDBC cambia a `noJdbcOutsideFlyway()`.
* **`scram` 3.3**: `r2dbc-postgresql` 1.1.3 trae `scram-client` y `scram-common` 3.2 (CVE-2026-53712). Un servicio que
  añada `r2dbc-postgresql` los fija a 3.3 como la plantilla (LAB-134) hasta que el driver o el BOM de Spring Boot
  los traigan.

### Migrar un servicio existente a R2DBC

Un servicio que ya existe (con `JdbcTemplate`) pasa a R2DBC siguiendo el patrón que fijó `shoplab-eval-service` (LAB-136,
ADR-0041). El contrato completo, con los archivos de cada punto, está en
[`specs/LAB-136-eval-service-r2dbc/contracts/migration-pattern.md`](../../specs/LAB-136-eval-service-r2dbc/contracts/migration-pattern.md).
Los servicios que lo repiten son `chat-service` (LAB-137), `retrieval-service` (LAB-138 y LAB-139) y `catalog-service` (LAB-140).

1. **Un modo por propiedad.** `shoplab.persistence.mode=jdbc|r2dbc`, `r2dbc` por defecto; cada adaptador se elige con
   `@ConditionalOnProperty` y los JDBC viven en `infrastructure/out/persistence/jdbc/` para borrarlos enteros más tarde. Un valor
   inválido impide arrancar y nombra la propiedad (`config/PersistenceProperties`, `EvalConfig#persistenceModeValidator`).
2. **`DataSource` y Flyway.** Al añadir las dependencias R2DBC, Spring Boot deja de crear el `DataSource`: se declara explícito para el
   modo `jdbc` (`JdbcPersistenceConfig`) en el mismo paso. Flyway migra en código con una conexión sin pool
   (`shared/config/DatabaseConfig`) y los adaptadores llevan `@DependsOn("moduleSchemaMigrator")`.
3. **Mismo stack que la plantilla.** `starter-data-r2dbc`, `r2dbc-postgresql` (`compile`), `r2dbc-pool`, `r2dbc-proxy` y
   `starter-opentelemetry`, con OTLP apagado y `scram` en 3.3.
4. **Tipos del driver.** `jsonb` como `String` con `CAST($n AS jsonb)`, `text[]` como `String[]`, nulos con `bindNull`, `count(*)` como
   `Long`. La conversión que no usa tipos JDBC va en un componente común (`EvalRowConverter`).
5. **Transacciones y errores.** Un `TransactionalOperator` alrededor de toda la escritura, `concatMap` donde el orden se ve, y la
   traducción de errores fuera de la transacción, por el nombre de la restricción (`R2dbcEvalRunStoreAdapter`).
6. **Pruebas.** La base de LAB-135, una batería de los puertos por modo más una prueba cruzada, cancelación sin azar, ArchUnit
   (`noJdbcOutsideFlyway` con las exclusiones transitorias) y BlockHound sin permisos de JDBC.
7. **Entornos.** `shoplab-infra` fija `SHOPLAB_PERSISTENCE_MODE=jdbc` en `dev` **antes** de la release; el compose local añade
   `R2DBC_URL` y ejercita `r2dbc`. Activar `r2dbc` en `dev` es un commit aparte y volver atrás es poner `jdbc`.

Orden de fusión: primero `shoplab-infra`, luego el servicio con su PR de release, y al final `shoplab-helpdesk`.

### Levantar el servicio en local

La plantilla trae su `compose.yaml`, con PostgreSQL (pgvector) y el servicio:

```bash
GITHUB_TOKEN=... docker compose up --build
```

`SERVICE_PORT` y `POSTGRES_PORT` cambian los puertos si el entorno de `shoplab-helpdesk` ya ocupa el 8080 y el 5432.

---

## 4. Configuración de CI/CD con `shoplab-ci`

El repositorio generado trae tres workflows; solo hay que cambiar el nombre del servicio:

| Archivo | Qué hace |
|---|---|
| `ci.yml` | `java-service.yml@v1` en cada PR; en `main` publica y firma la imagen |
| `release-please.yml` | abre el PR de release y crea el tag `vX.Y.Z` |
| `release.yml` | con el tag, publica la imagen `:vX.Y.Z` y después la despliega |

La publicación llama a `leandroAmariles/shoplab-ci/.github/workflows/publish-image.yml@v1`. El repositorio plantilla
no publica ni crea releases (`is_template`). No hay autenticación hasta que exista el login (LAB-61).

### Puertas de Calidad Ejecutadas en CI:
* **Compilación y Tests**: Java 21 + Testcontainers.
* **Gate de Cobertura JaCoCo**: Falla si `< 80%`; Checkstyle y PMD en `verify`.
* **Análisis Estático Qodana**.
* **Escaneo de Seguridad Trivy**: Bloquea con vulnerabilidades `HIGH` o `CRITICAL` con corrección disponible.
* **Gate de Políticas**: Falla si detecta tags `:latest` o la cadena `CAMBIA-ESTE-OWNER`.

---

## 5. Publicación, Firma Cosign y Despliegue GitOps

### Publicación y Firma en GHCR
Cuando se publica una release mediante `release-please` (tag `vX.Y.Z`) o un merge en `main`:
1. La imagen se compila y etiqueta con `:sha-<commit>` y `:vX.Y.Z`.
2. Se generan automáticamente atestaciones SLSA (provenance mode max) y el documento SBOM.
3. Cosign firma el digest inmutable de la imagen en modo **keyless** utilizando la identidad OIDC de GitHub Actions:
   ```bash
   cosign sign --yes "ghcr.io/leandroamariles/catalog-service@sha256:..."
   ```

### Despliegue Automático hacia `shoplab-infra`
1. **Variable y secretos del repositorio**:
   * `DEPLOY_APP_ID` (variable): ID de la GitHub App de despliegue. La App solo tiene que estar instalada en
     `shoplab-infra`.
   * `DEPLOY_APP_PRIVATE_KEY` (secreto): llave privada PEM de la App.
   * `RELEASE_PLEASE_TOKEN` (secreto): token personal limitado al repositorio (Contents y Pull requests). Sin él los
     tags no disparan `release.yml`.
   * Tras la primera publicación, hacer **público** el paquete de la imagen (no es reversible).
2. **Job de despliegue (`deploy.yml`)**:
   Al crearse el tag `vX.Y.Z`, el workflow solicita un token efímero de alcance mínimo (exclusivo para `shoplab-infra:contents:write`), clona `shoplab-infra`, ejecuta:
   ```bash
   kustomize edit set image ghcr.io/leandroamariles/catalog-service=ghcr.io/leandroamariles/catalog-service:vX.Y.Z
   ```
   Valida el render con `policy-check.sh` y genera el commit firmado por `shoplab-deploy[bot]` en la rama `main` de `shoplab-infra`.
3. **Sincronización GitOps**:
   Argo CD detecta el commit en `shoplab-infra` y sincroniza el nuevo pod en el clúster `dev`.

---

## 6. Registro Inicial en `shoplab-infra`

Antes del primer despliegue el servicio debe estar declarado en `shoplab-infra` (LAB-104):

1. Copiar `apps/_template/` a `apps/catalog-service/base/` y crear `apps/catalog-service/overlays/dev/`.
2. En el `kustomization.yaml` del overlay, declarar la imagen **con su nombre completo** (el job de despliegue lo
   exige):
   ```yaml
   images:
     - name: ghcr.io/leandroamariles/catalog-service
       newName: ghcr.io/leandroamariles/catalog-service
       newTag: v0.1.0
   ```
3. En la base copiada, reemplazar `SERVICE_NAME` por el nombre del servicio y `DB_NAME` por su nombre corto (p. ej.
   `catalog`). El `ConfigMap` declara `POSTGRES_URL` (Flyway), `R2DBC_URL` (aplicación) y `POSTGRES_USER`; la única clave
   secreta es `POSTGRES_PASSWORD`, que sale de `aws-secrets-manager` (`external-secrets.io/v1`), en
   `/shoplab/dev/DB_NAME-db-password`. La base, su rol y esa contraseña tienen que existir.
4. Fusionar el PR. El ApplicationSet crea la Application `catalog-service-dev` y cada release actualiza su versión.
