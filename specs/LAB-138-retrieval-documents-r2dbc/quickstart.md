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

## 2. Suite completa de `shoplab-retrieval-service` (modo R2DBC por defecto + pruebas de vuelta atrás JDBC)

En `shoplab-retrieval-service`:

```bash
./mvnw -B -ntp verify
```

Verifica en una sola ejecución con Docker (`pgvector/pgvector:0.8.7-pg16`):
- Adaptadores R2DBC (`R2dbcKnowledgeBaseAdapter`, `R2dbcDocumentCatalogAdapter`, `R2dbcEmbeddingStoreAdapter`,
  `R2dbcIndexingLockAdapter`, `R2dbcCatalogChunkStoreAdapter`) con `StepVerifier`, rollback transaccional y descarte
  optimista de ADR-0017.
- Arriendo reactivo de `indexing_lock` con reloj de PostgreSQL y prueba de dos suscriptores concurrentes sin indexado
  simultáneo.
- Sincronización de catálogo en `SyncCatalogUseCase` con `Flux` y contrapresión página a página.
- Comparación de lote de 500 chunks de 1 024 dimensiones (R2DBC `Statement.add()`/`Vector` vs JDBC `batchUpdate`).
- Orden Flyway (`ModuleSchemaMigrator`) antes de la primera conexión del pool R2DBC y `search_path = retrieval,public`.
- Modo `shoplab.persistence.mode=jdbc` (vuelta atrás conservada una release) y contratos REST (`/api/documents` y
  `/api/knowledge/catalog/sync*`) sin cambios.
- BlockHound sin permisos JDBC (con prueba negativa JDBC en hilo no bloqueante), ArchUnit protegiendo todos los
  adaptadores R2DBC nuevos, JaCoCo `>= 80 %`, Checkstyle y PMD sin violaciones.

### Pruebas enfocadas (opcional para depurar rápido)

```bash
./mvnw -B -ntp test -Dtest=R2dbcKnowledgeBaseAdapterIntegrationTests,R2dbcDocumentCatalogAdapterIntegrationTests,R2dbcEmbeddingStoreAdapterIntegrationTests,R2dbcIndexingLockAdapterIntegrationTests,R2dbcCatalogChunkStoreAdapterIntegrationTests,BatchVectorWriteComparisonIntegrationTests,PersistenceModeRollbackIntegrationTests,SyncCatalogUseCaseTests,ArchitectureTests,BlockHoundDetectionTests
```

### Verificar árbol de dependencias y fijación `scram` 3.3

```bash
./mvnw -B -ntp dependency:tree -Dincludes='org.springframework.boot:spring-boot-starter-data-r2dbc,org.postgresql:r2dbc-postgresql,io.r2dbc:r2dbc-pool,io.r2dbc:r2dbc-proxy,org.springframework.boot:spring-boot-starter-opentelemetry,com.ongres.scram:*,org.springframework.boot:spring-boot-testcontainers,org.testcontainers:testcontainers-r2dbc'
```

Confirmar que `scram-client` y `scram-common` resuelven `3.3` (CVE-2026-53712) y el resto proviene del BOM 4.1.2.

## 3. Verificación en local con `docker compose`, Ollama y `bge-m3` (`shoplab-helpdesk`)

En `shoplab-helpdesk`:

```bash
make up
```

Comprobar que `retrieval-service` arranca sano en modo `r2dbc` contra `postgres:5432/retrieval` y responde en
`http://localhost:8082` (y a través del gateway en `http://localhost:8080`):
- `GET http://localhost:8082/actuator/health/readiness` -> `UP` (incluye componente `r2dbc`).
- `GET http://localhost:8082/api/documents` -> `200 OK` con el listado actual (compatible con pantalla LAB-25).
- `POST http://localhost:8082/api/documents` con un fichero Markdown de prueba -> `201 Created`, pasa automáticamente de
  `PENDING` a `INDEXED` usando Ollama + `bge-m3` y persiste los vectores por R2DBC.
