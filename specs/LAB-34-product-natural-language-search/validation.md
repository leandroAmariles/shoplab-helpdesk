# Validación de Implementación: LAB-34 — Búsqueda de Productos en Lenguaje Natural

**Fecha**: 2026-12-01  
**Historia Jira**: LAB-34 (`F3-01 Búsqueda de productos en lenguaje natural`, Épica `LAB-4`)  
**Rama activa en los 4 repositorios**: `feature/LAB-34-product-natural-language-search`

---

## 1. Resumen Ejecutivo

La implementación de código, migración de esquema (`V6__catalog_product_chunks.sql`), contratos OpenAPI/Spring Cloud Contract, documentación y configuración local/Kustomize para **LAB-34** se encuentra completada en el árbol de trabajo local de los cuatro repositorios (`shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-infra`, `shoplab-helpdesk`).

**Estado del quality gate completo**: **BLOQUEADO PARCIALMENTE** porque **Docker Desktop** no está iniciado en el host Windows (`open //./pipe/dockerDesktopLinuxEngine`), lo cual impide ejecutar los 125 tests de Testcontainers (`@PostgresTest`) y generar el reporte final de JaCoCo. Todas las verificaciones que no requieren Docker (compilación de `shoplab-contracts`, compilación y generación de stubs en `shoplab-retrieval-service`, Checkstyle, PMD, 196 tests unitarios/WebFlux/Spring Cloud Contract/ArchUnit/BlockHound, y `kubectl kustomize`) han pasado con código de salida `0`.

---

## 2. Verificaciones Ejecutadas y Evidencia Observada

### 2.1. `shoplab-contracts`

- **Comando ejecutado** (desde `generators/java`):
  `mvn clean install --no-transfer-progress`
- **Resultado**: **PASS** (código de salida `0`, `BUILD SUCCESS`)
  - 126 archivos fuente compilados (incluye interfaces generadas `com.shoplab.contracts.catalog.client.ProductsApi` y endpoints en `retrieval-api.yaml`).
  - Artefacto instalado localmente en `~/.m2/repository`: `com.shoplab:shoplab-contracts:1.5.0`.

### 2.2. `shoplab-retrieval-service` — Análisis Estático

- **Comando ejecutado**:
  `.\mvnw.cmd checkstyle:check pmd:check --no-transfer-progress`
- **Resultado**: **PASS** (código de salida `0`, `BUILD SUCCESS`)
  - Checkstyle: `0` violaciones (`src/main` y `src/test`).
  - PMD (`7.17.0`): `0` violaciones (`src/main` y `src/test`).

### 2.3. `shoplab-retrieval-service` — Suite de Tests y Contratos

- **Comando ejecutado**:
  `.\mvnw.cmd clean verify --no-transfer-progress`
- **Resultado**: **PARCIAL** (`Tests run: 321, Failures: 0, Errors: 125, Skipped: 0`)
  - **Tests sin Docker — 196 / 196 PASS**:
    - `CatalogTextFormatterTests`: `6 / 6` PASS
    - `SyncCatalogUseCaseTests`: `6 / 6` PASS
    - `SearchProductsUseCaseTests`: `5 / 5` PASS
    - `GetCatalogSyncStatusUseCaseTests`: `3 / 3` PASS
    - `CatalogSearchControllerTests`: `5 / 5` PASS
    - `HttpCatalogClientAdapterTests`: `3 / 3` PASS
    - `RetrievalTest` (Spring Cloud Contract generados desde YAML): `7 / 7` PASS
    - `ArchitectureTests` (ArchUnit): `4 / 4` PASS
    - `BlockHoundDetectionTests`: `2 / 2` PASS
    - `ResponseCodeEnumTests`: `1 / 1` PASS
    - Resto de tests unitarios/WebFlux existentes de F2: PASS (completando 196/196).
  - **Tests con Testcontainers/Docker — 125 / 125 ERROR**:
    - Causa raíz verificada con `docker version`: el motor Linux de Docker Desktop no está en ejecución (`Could not find a valid Docker environment` / `open //./pipe/dockerDesktopLinuxEngine`).
    - Incluye tests nuevos implementados y listos para ejecución: `RetrievalSchemaV6IntegrationTests`, `JdbcCatalogChunkStoreAdapterTests`, `CatalogFlowIntegrationTests`, además de la suite de integración Postgres existente.
  - **JaCoCo (`jacoco:check`)**: pendiente de ejecutarse al completar `verify` sin errores de Surefire.

### 2.4. `shoplab-infra` — Validación Kustomize (`dev`)

- **Comando ejecutado**:
  `kubectl kustomize C:\Users\Leandro\IdeaProjects\shoplab-infra\apps\retrieval-service\overlays\dev`
- **Resultado**: **PASS** (código de salida `0`)
  - ConfigMap generado `retrieval-service-config-674296g257` incluye `SHOPLAB_RETRIEVAL_CATALOG_BASE_URL: http://catalog-service:8080`.
  - Red entre `retrieval-service` y `catalog-service:8080` verificada en `NetworkPolicy`: ya permitida sin cambios adicionales necesarios.

### 2.5. `shoplab-helpdesk` — Artefactos y Documentación

- [specs/LAB-34-product-natural-language-search/requests.http](requests.http): creado para pruebas manuales contra el entorno local.
- [docs/mapa-servicios.md](../../docs/mapa-servicios.md): actualizada sección `3.2. retrieval-service` con endpoints de catálogo, tabla `catalog_sync_run` y dependencia HTTP hacia `catalog-service`.
- [specs/LAB-34-product-natural-language-search/contracts/http-api.md](contracts/http-api.md): alineados los códigos `SLHD_RETR_*` con `ResponseCodeEnum`.
- [infra/docker-compose.yml](../../infra/docker-compose.yml): añadida `SHOPLAB_RETRIEVAL_CATALOG_BASE_URL: http://catalog-service:8080` al servicio `retrieval-service`.

---

## 3. Pendientes / Siguientes Pasos

1. **Iniciar Docker Desktop** en Windows y re-ejecutar en `shoplab-retrieval-service`:
   ```powershell
   .\mvnw.cmd clean verify --no-transfer-progress
   ```
   para validar los 125 tests `@PostgresTest` (incluidos `RetrievalSchemaV6IntegrationTests`, `JdbcCatalogChunkStoreAdapterTests` y `CatalogFlowIntegrationTests`) y el umbral de cobertura JaCoCo.
2. **`T007` (Publicación de contratos)**: Decidir y aprobar el bump/tag de versión (`1.6.0`) de `shoplab-contracts` en GitHub Packages y actualizar la dependencia en `shoplab-retrieval-service/pom.xml`.
3. **`T043` / `T044` (Validación E2E con Ollama/bge-m3 y PostgreSQL real)**: Levantar el stack Compose con el catálogo real de 32,951 productos, ejecutar `requests.http` y medir la latencia p95 (`<= 1.5 s`), tiempos de sincronización completa/incremental y no-regresión de F2.
4. **`T046` (Commit, Push y PRs)**: Crear commits y PRs en los cuatro repositorios una vez superado el quality gate con Docker.
