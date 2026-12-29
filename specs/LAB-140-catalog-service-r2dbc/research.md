# Research: `catalog-service` con R2DBC

Código leído en `origin/main` (`1d7d4ae`). Referencias a copiar: `origin/main` de `shoplab-eval-service` (patrón),
`shoplab-service-template` (Flyway, base de pruebas) y `shoplab-retrieval-service` (demanda).

## D-1. Firmas reactivas (decidido por el coordinador)

- **Decisión**: `ProductRepository` devuelve `Flux<Product> findProducts(...)`, `Mono<Long> countProducts(...)` y
  `Mono<Product> findById(...)`; `CategoryRepository`, `Flux<ProductCategory> findAll()` y
  `Mono<ProductCategory> findByName(...)`. `Optional` vacío pasa a `Mono` vacío. Los casos de uso devuelven
  `Mono<ProductPage>`, `Mono<Product>`, `Mono<StockInfo>` y `Mono<List<ProductCategory>>`.
- **Errores**: las validaciones salen como `Mono.error` con las mismas excepciones; `switchIfEmpty` produce
  `PRODUCT_NOT_FOUND`.
- **MCP**: `execute` de cada herramienta devuelve `Mono<String>`. Se conserva la traducción de hoy:
  `IllegalArgumentException` → `INVALID_PARAMETERS`; `BusinessException` en `getProductDetails` → texto de "no encontrado"
  con `isError: false`; cualquier otro `RuntimeException` → `DATABASE_UNAVAILABLE`. Las excepciones que hoy se lanzan de
  forma síncrona deben seguir cayendo en esos operadores (envolver con `Mono.defer`).
- **Alternativa descartada**: firmas intactas y `block()` en el adaptador (sin `Flux` ni contrapresión).

## D-2. Regla "el dominio es Java puro"

- **A comprobar (hecho)**: `CatalogArchitectureTest.domainIsPlainJava` prohíbe hoy `reactor..` en `domain`; con D-1 falla.
- **Decisión**: permitir solo el paquete exacto `reactor.core.publisher` (sin `..`) y seguir prohibiendo el resto de
  `reactor..` (incluidos los `Schedulers`) y Spring:
  `resideInAPackage("reactor..").and(not(resideInAPackage("reactor.core.publisher")))`. El origen de la regla pasa a
  `..domain..`, de modo que también selecciona el fixture de `…test/architecture/violations/domain/`; la comprobación de
  producción sigue con `DO_NOT_INCLUDE_TESTS`.
- **Diferencia con `eval-service`**: allí los puertos están en `application.port.out` y el dominio sigue prohibiendo todo
  `reactor..`. La excepción es propia del catálogo, cuyos puertos están en `domain`.
- **Alternativa descartada**: sacar los puertos de `domain` (mueve código sin necesidad).

## D-3. Paginación y contrapresión

- **Comportamiento actual**: la base pagina (`ORDER BY p.product_id ASC LIMIT ? OFFSET ?`), el caso de uso valida
  `size` 1..200 y cuenta con una segunda consulta, sin transacción común.
- **Decisión**: mismo SQL. El adaptador devuelve `DatabaseClient...map(...).all()`; el caso de uso hace
  `collectList()` y **después** `countProducts` (`flatMap`, no `zip`): una sola conexión por petición y el mismo orden de
  consultas que hoy. Con 200 filas como máximo no hace falta `fetchSize` ni materializar antes de emitir: el único
  consumidor del `Flux` reúne la página de inmediato.
- **Pruebas**: `StepVerifier.create(flux, 0)`, `thenRequest(1)`, `thenCancel()` y `r2dbc.pool.acquired == 0`.
- **Sin `R2dbcDemand`** (LAB-138): resuelve un `concatMap` que retiene conexiones mientras el consumidor trabaja, y aquí
  no existe ese caso.
- **Categorías**: sin paginar, como hoy.

## D-4. Flyway, `DataSource` y configuración

- **Comportamiento actual**: autoconfiguración de Flyway sobre el `DataSource` de `spring.datasource.*`; el servicio no
  tiene `ModuleSchemaMigrator` ni `DatabaseConfig`. Las tablas se nombran sin esquema y se resuelven porque el rol es
  `catalog` (`search_path` `"$user", public`).
- **Decisión**: como la plantilla, `spring.flyway.url/user/password` (`${POSTGRES_URL}`, `${POSTGRES_USER}`,
  `${POSTGRES_PASSWORD}`, con los valores por defecto de hoy), de modo que Flyway migra sin bean `DataSource`. `spring.datasource.*` se conserva solo para el
  modo `jdbc`, con su pool declarado en `persistence/jdbc/JdbcPersistenceConfig` (como `eval`).
  `spring.r2dbc.properties.schema: ${SERVICE_SCHEMA:catalog},public`. No se copia `DatabaseConfig` de `eval`, que existe
  por su migrador por código.
- **A comprobar**: que en modo `r2dbc` Flyway termina antes de la primera conexión del pool (copiar
  `FlywayBeforePoolIntegrationTest` de la plantilla) y que la autoconfiguración de Flyway no necesita nada más.

## D-5. Tipos y filas

- Columnas `integer` nulas → `row.get(col, Integer.class)`; `stock` es `NOT NULL`; `numeric(10,2)` → `BigDecimal`
  (**A comprobar**: que conserva la escala, `99.90`, con la prueba cruzada); `timestamptz` → `OffsetDateTime` → `Instant`.
- El filtro (`WHERE`, palabras, escape de `LIKE`) se extrae a un componente común sin tipos JDBC, para que los dos
  adaptadores no diverjan. Cada adaptador pone sus marcadores (`?` o `$n` / parámetros con nombre).

## D-6. Errores, salud y observación

- `DatabaseClient` traduce a `DataAccessException`, que `GlobalExceptionHandler` ya convierte en 503. Sin escrituras no
  hay conflictos ni traducción por restricción. **A comprobar**: que el pool agotado y la base caída llegan también como
  `DataAccessException`; si no, el adaptador traduce a `TechnicalException(DATABASE_UNAVAILABLE)`.
- Readiness `readinessState,r2dbc` en los dos modos (patrón, punto 3); `/actuator/health`, que usa el compose, mira además
  `db` en modo `jdbc`.
- `r2dbc-proxy` + `spring-boot-starter-opentelemetry` sin desviación: el catálogo no tiene un trazado propio que proteger
  (a diferencia de `chat`). OTLP apagado.
- Cancelar no detiene la sentencia en PostgreSQL (ADR-0041); la historia no lo pide y no se usa `cancelRequest()`.

## D-7. Pruebas que el servicio aún no tiene

- No hay base de LAB-135, BlockHound ni reglas reactivas: se copian de `eval-service`.
- `CatalogApiIntegrationTest` siembra con `JdbcClient`, que en modo `r2dbc` no existe: pasa a `DatabaseClient` y a ser la
  batería de los dos modos. Sus aserciones no cambian.
- `CatalogContractBase` simula casos de uso: sus `thenReturn` pasan a `Mono.just`/`Mono.error`. Los contratos YAML no se
  tocan.
- Lección de LAB-138: toda prueba que arranque el contexto sin la base de pruebas (por ejemplo con `SpringApplication`)
  pasa las URL y credenciales como **argumentos de línea de comandos**, para no caer nunca en `localhost:5432`.

## D-8. `TestDatabase`

- **Hallazgo**: los SQL del catálogo nombran las tablas sin esquema y en Testcontainers el rol es `test`; la prueba de hoy
  añade `&currentSchema=catalog`. El `TestDatabase` de `eval-service` no lo hace (cualifica `eval.`) y no registra
  `spring.flyway.*` (migra por código).
- **Decisión**: combinar `eval-service` y la plantilla. `registerJdbc` fija `spring.datasource.url` con
  `getJdbcUrl() + "&currentSchema=catalog"`, usuario y contraseña; `register` fija `spring.r2dbc.{url,username,password}`,
  `spring.flyway.{url,user,password}` y llama a `registerJdbc`.
- La prueba de Flyway antes del pool sobrescribe `spring.r2dbc.url`, `spring.flyway.url` y `spring.datasource.url` hacia
  una base vacía recién creada, mira `information_schema.tables` del esquema `catalog` y `r2dbc.pool.allocated`, como
  `eval-service`. No se copia `db/vector-check` de la plantilla: el catálogo no usa `pgvector`.

## D-9. `requestId` en el MDC

- **Hallazgo**: `CorrelationFilter` escribe el MDC a mano en `doOnEach` y no hay `ReactorContextConfig`: en los hilos del
  driver R2DBC no habría `requestId` y el valor puede quedar en un hilo reutilizado (ya visto en LAB-134, D-8).
- **Decisión**: como la plantilla: registrar `Slf4jThreadLocalAccessor("requestId")` en
  `shared/config/ReactorContextConfig` y escribirlo desde el filtro en el contexto de Reactor, sin `MDC.put`. La cabecera
  de respuesta `X-Request-Id` no cambia.

## D-10. Entornos

- `shoplab-infra` ya declara `R2DBC_URL` para el catálogo (LAB-134); falta `SHOPLAB_PERSISTENCE_MODE=jdbc`.
- El compose usa `catalog-service:v0.2.0` sin `R2DBC_URL`; sube a la release en el mismo commit que la añade.
- `make up` (clúster) sigue en `jdbc` hasta LAB-142; `make up-all` (compose) ejercita `r2dbc`.
