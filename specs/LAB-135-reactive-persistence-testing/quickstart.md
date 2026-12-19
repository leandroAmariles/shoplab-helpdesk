# Quickstart: validar LAB-135

Requisitos: Docker en ejecución, JDK 21, repositorios `shoplab-service-template` y `shoplab-helpdesk` como hermanos y
credenciales de GitHub Packages (`github-shoplab-contracts` en `~/.m2/settings.xml`).

## 1. Suite completa de la plantilla (`shoplab-service-template`)

```bash
./mvnw -B -ntp verify
```

Verifica en una sola ejecución con Docker:
- Contenedor único `pgvector/pgvector:0.8.7-pg16` cableado por `@ServiceConnection` (R2DBC y Flyway) conservando
  `search_path` (`template,public`) y sin bean `DataSource`.
- Pruebas de referencia del adaptador con `StepVerifier` (éxito, vacío, errores tipados sin `ResponseEntity`,
  cancelación a mitad de `Flux`) y rollback transaccional multi-escritura con `TransactionalOperator`.
- BlockHound activo en toda la suite sin excepciones JDBC, incluida la prueba negativa que fuerza `BlockingOperationError`
  al ejecutar JDBC en un hilo no bloqueante.
- Regla ArchUnit activa sobre producción sin exclusiones transitorias y autoverificada contra fixtures negativos y
  positivos.
- Cobertura de líneas JaCoCo >= 80 %, Checkstyle (main y test) y PMD (main y test) sin violaciones.

## 2. Pruebas enfocadas (opcional para depurar rápido)

```bash
./mvnw -B -ntp test -Dtest=SharedContainerSurvivalIntegrationTest,ReactiveAdapterReferenceIntegrationTest,ReactiveTransactionRollbackIntegrationTest,BlockHoundJdbcDetectionTest,ReactivePersistenceArchitectureTest
```

## 3. Dependencias del BOM

```bash
./mvnw -B -ntp dependency:tree -Dincludes='org.springframework.boot:spring-boot-testcontainers,org.testcontainers:testcontainers-r2dbc,org.junit.platform:junit-platform-launcher,io.projectreactor.tools:blockhound'
```

Confirmar que `spring-boot-testcontainers` (4.1.2), `testcontainers-r2dbc` (2.0.5) y `junit-platform-launcher` vienen
del BOM sin versión fijada a mano, `blockhound` resuelve `1.0.18.RELEASE` y `scram-client`/`scram-common` siguen en
`3.3`.

## 4. Entorno local (`shoplab-helpdesk`)

LAB-135 no modifica servicios desplegados ni `shoplab-infra`. La comprobación de entorno se limita a confirmar que el
entorno arranca y responde con normalidad:

```bash
make up
```
