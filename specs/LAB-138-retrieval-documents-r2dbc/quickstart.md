# Quickstart: validar LAB-138

Requisitos: Docker en ejecución, JDK 21, repositorios hermanos (`shoplab-infra`, `shoplab-retrieval-service`,
`shoplab-helpdesk` en `C:\Users\Leandro\IdeaProjects\<repo>`) y credenciales de GitHub Packages (`github-shoplab-contracts`
en `~/.m2/settings.xml`).

## 1. Validar manifiesto de `shoplab-infra` (`dev` en modo `jdbc` antes de liberar)

En `shoplab-infra`:

```bash
kubectl kustomize apps/retrieval-service/overlays/dev | grep -E "R2DBC_URL|SHOPLAB_PERSISTENCE_MODE"
```

Debe mostrar `R2DBC_URL: r2dbc:postgresql://postgres:5432/retrieval` y `SHOPLAB_PERSISTENCE_MODE: jdbc`.

## 2. Suite completa de `shoplab-retrieval-service` (modo R2DBC por defecto + pruebas de vuelta atrás JDBC y producción)

En `shoplab-retrieval-service`:

```bash
./mvnw -B -ntp verify
```

Verifica en una sola ejecución con Docker (`pgvector/pgvector:0.8.7-pg16`):
- Adaptadores R2DBC (`R2dbcKnowledgeBaseAdapter` incluyendo nulos en `topic`/`type`/`section`, `R2dbcDocumentCatalogAdapter`,
  `R2dbcEmbeddingStoreAdapter`, `R2dbcIndexingLockAdapter`, `R2dbcCatalogChunkStoreAdapter`) con `StepVerifier`, rollback
  transaccional, liberación temprana de conexiones del pool (`findDocuments`/`listDocuments`) y descarte optimista de
  ADR-0017.
- Arriendo reactivo de `indexing_lock` con reloj de PostgreSQL, prueba paralela con barrera de dos suscriptores sobre
  `Schedulers.parallel()` (`maxConcurrent == 1`) y liberación por `SmartLifecycle` al cerrar un contexto real de Spring.
- Sincronización de catálogo en `SyncCatalogUseCase` con `Flux.expand`, conteo real de invocaciones a `fetchPage(...)` y
  renovación de arriendo antes de cada lote de 64 embeddings.
- Comparación de `saveEmbeddings` completo sobre un lote de 500 chunks de 1 024 dimensiones (`R2dbcEmbeddingStoreAdapter`
  frente a `new JdbcEmbeddingStoreAdapter(jdbcTemplate, transactionTemplate)`): en CI `mediana R2DBC <= 1,25 × mediana JDBC`
  (`>= 5` muestras tras calentar) y evidencia estricta local `mediana R2DBC <= mediana JDBC` (`>= 7` iteraciones) en
  `validation.md`.
- Orden Flyway (`ModuleSchemaMigrator`) antes de la primera conexión del pool R2DBC y `search_path = retrieval,public`.
- Arranque de producción de `DatabaseConfig` sin `@ServiceConnection`, modo `shoplab.persistence.mode=jdbc` (vuelta
  atrás conservada una release), spans `query` de `r2dbc-proxy`, cabecera `traceparent` única hacia `catalog-service`, `requestId`
  en MDC y contratos REST (`/api/documents` y `/api/knowledge/catalog/sync*`) sin cambios.
- BlockHound sin permisos JDBC (con prueba negativa JDBC en hilo no bloqueante), ArchUnit protegiendo todos los
  adaptadores R2DBC nuevos y prohibiendo dependencias hacia `..persistence.jdbc..`, JaCoCo `>= 80 %`, Checkstyle y PMD
  sin violaciones.

### Pruebas enfocadas (opcional para depurar rápido)

```bash
./mvnw -B -ntp test -Dtest=R2dbcKnowledgeBaseAdapterIntegrationTests,R2dbcDocumentCatalogAdapterIntegrationTests,R2dbcEmbeddingStoreAdapterIntegrationTests,R2dbcIndexingLockAdapterIntegrationTests,R2dbcCatalogChunkStoreAdapterIntegrationTests,BatchVectorWriteComparisonIntegrationTests,FlywayBeforePoolIntegrationTests,PersistenceModeRollbackIntegrationTests,R2dbcObservabilityAndCorrelationIntegrationTests,SyncCatalogUseCaseTests,ArchitectureTests,BlockHoundDetectionTests
```

### Verificar árbol de dependencias y fijación `scram` 3.3

```bash
./mvnw -B -ntp dependency:tree -Dincludes='org.springframework.boot:spring-boot-starter-data-r2dbc,org.postgresql:r2dbc-postgresql,io.r2dbc:r2dbc-pool,io.r2dbc:r2dbc-proxy,org.springframework.boot:spring-boot-starter-opentelemetry,com.ongres.scram:*,org.springframework.boot:spring-boot-testcontainers,org.testcontainers:testcontainers-r2dbc,io.opentelemetry:opentelemetry-sdk-testing'
```

Confirmar que `scram-client` y `scram-common` resuelven `3.3` (CVE-2026-53712) y el resto proviene del BOM 4.1.2.

## 3. Verificación en local con `docker compose`, Ollama y `bge-m3` (`shoplab-helpdesk`)

En `shoplab-helpdesk` (una vez actualizado `infra/docker-compose.yml` con `R2DBC_URL` y el tag de la nueva release en
el mismo commit):

```bash
make up-all
```

> Nota: `make up` levanta el clúster local (`dev`), donde `retrieval-service` seguirá corriendo en modo `jdbc` por el pin
> de `shoplab-infra` hasta LAB-142 (sin saltarse el pin). La verificación local en modo `r2dbc` con Ollama y `bge-m3` se
> hace mediante **`make up-all`** (Docker Compose).

Comprobar que `retrieval-service` arranca sano en modo `r2dbc` contra `postgres:5432/retrieval` y responde en
`http://localhost:8082` (y a través del gateway en `http://localhost:8080`):
- `GET http://localhost:8082/actuator/health/readiness` -> `UP` (incluye componente `r2dbc`).
- `GET http://localhost:8082/api/documents` -> `200 OK` con el listado actual (compatible con pantalla LAB-25).
- `POST http://localhost:8082/api/documents` con un fichero Markdown de prueba -> `201 Created`, pasa automáticamente de
  `PENDING` a `INDEXED` usando Ollama + `bge-m3` y persiste los vectores por R2DBC.
