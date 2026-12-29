# Validación — LAB-138: `retrieval-service` con R2DBC (documentos, indexado y arriendo)

Evidencia por criterio de aceptación. Lo que **no** está verificado figura en la sección 8; no se da por hecho.

| Repositorio | PR | Estado |
|---|---|---|
| `shoplab-infra` | #74 `chore(retrieval): [LAB-138] pin retrieval-service to jdbc mode in dev before r2dbc release` | fusionado (2026-12-29) |
| `shoplab-retrieval-service` | #33 `feat(persistence): [LAB-138] migrate document, chunk, lock and catalog sync adapters to r2dbc` | fusionado (2026-12-29); release `v0.6.0` publicada (release-please #34) |
| `shoplab-helpdesk` | este PR | borrador; `RETRIEVAL_IMAGE` ya sube a `v0.6.0` en el mismo commit que `R2DBC_URL`; pendiente lo de la sección 8 |

Orden de fusión: **infra → retrieval-service (y su PR de release de release-please) → helpdesk**. Los dos primeros ya están hechos.

## 1. Línea base y resultado final (`shoplab-retrieval-service`)

| | Antes (`main`, T002) | Después (rama, T024) |
|---|---|---|
| `./mvnw -B -ntp verify` | BUILD SUCCESS | BUILD SUCCESS (`clean verify`, 3 min 05 s) |
| Pruebas | 508 | **587**, 0 fallos, 0 omitidas (incluye los 16 contratos generados `RetrievalTest` y la comparación de 500 chunks) |
| Cobertura de líneas (JaCoCo) | 94,74 % | **93,71 %** (umbral 80 %) |
| Checkstyle / PMD | sin violaciones | sin violaciones |
| Qodana (CI, `--fail-threshold 0`) | verde | verde (primer run rojo por 5 enlaces de Javadoc a tipos de librería; ahora `{@code}`) |
| `ArchitectureTests` (ArchUnit) | 4 pruebas | 6 pruebas (nuevas: nada fuera de `..persistence.jdbc..` usa JDBC; nada fuera de él depende de ese paquete) |
| BlockHound | 2 permisos, 4 pruebas | 3 permisos exactos (se añade `NativePRNG$RandomIO#implNextBytes`, SCRAM en Linux), ninguno JDBC ni comodín; 6 pruebas |

Contratos: `DocumentControllerTests` y `RetrievalContractBase` pasan sin cambios; no se tocó `shoplab-contracts`.

Dependencias (`dependency:tree`): `spring-boot-starter-data-r2dbc` 4.1.2, `r2dbc-postgresql` 1.1.3, `r2dbc-pool` 1.0.2,
`r2dbc-proxy` 1.1.7, `spring-boot-starter-opentelemetry` 4.1.2, `scram-client`/`scram-common` **3.3** (CVE-2026-53712),
y en pruebas `spring-boot-testcontainers`, `testcontainers-r2dbc` 2.0.5 y `opentelemetry-sdk-testing` 1.62.0.

Conexiones: la JVM de pruebas crea 16 contextos con `DataSource`; con `pool.max-size` 10 (JDBC) + 3 (R2DBC en pruebas)
el máximo teórico son ~208 conexiones, por debajo de `MAX_CONNECTIONS = 600` de `SharedPostgres`.

## 2. Criterios → prueba

| Criterio | Prueba / evidencia |
|---|---|
| Subida, listado y base de conocimiento sin JDBC (US1) | `R2dbcKnowledgeBaseAdapterIntegrationTests` (7), `R2dbcDocumentCatalogAdapterIntegrationTests` (5), `DocumentUploadIntegrationTests`, contratos |
| Nulos `jsonb` con `bindNull`, lotes ≤ 500 | `R2dbcKnowledgeBaseAdapterIntegrationTests` (documento de 620 chunks) |
| ADR-0017: guardado atómico por documento (`FOR UPDATE` + `updated_at` + rollback) | `R2dbcEmbeddingStoreAdapterIntegrationTests` (20): versión cambiada, fila inexistente → rollback, carrera con `FOR UPDATE`, vectores bit a bit en 500 (un sublote) y 620 chunks (dos sublotes, con rollback si falla el segundo), un chunk repetido (`rowsUpdated` menor que el sublote) y la reingesta descarta (`updated_at` distinto) |
| Vectores nulos o de 1 023 dimensiones | misma clase: `EMBEDDING_DIMENSION_MISMATCH` antes de abrir la transacción |
| No retener conexiones mientras el consumidor espera al modelo | misma clase: con el consumidor en pausa `pool.acquired == 0` (`R2dbcDemand.onDemand`; sin él quedaba 1 conexión ociosa) |
| Flyway termina antes de que exista el pool | `FlywayBeforePoolIntegrationTests`: base vacía sin la extensión `vector`, escritura y lectura de `Vector` |
| Arriendo con reloj de PostgreSQL (ADR-0033) y exclusión mutua real | `R2dbcIndexingLockAdapterIntegrationTests` (9): carrera con barrera en hilos paralelos, `maxConcurrent == 1`; renovación y liberación solo del dueño; expiración por reloj de la base |
| `SmartLifecycle` libera el arriendo al cerrar | misma clase: contexto real cerrado con una fila retenida |
| Catálogo: lotes ≤ 200, `external_id = ANY($1)`, `jsonb` | `R2dbcCatalogChunkStoreAdapterIntegrationTests` (13) |
| Contrapresión del catálogo (US4) | `SyncCatalogUseCaseTests` (11): la página N+1 no se pide hasta guardar la N, comprobado por **invocaciones de `fetchPage`** |
| Renovación del arriendo antes de cada página y de cada lote | `SyncCatalogUseCaseTests`: 4 renovaciones con 1 página, 5 productos y lote de 2; se detiene si se perdió el arriendo |
| Vuelta atrás `shoplab.persistence.mode=jdbc` | `PersistenceModeRollbackIntegrationTests` (4): modo `jdbc` activa los 5 adaptadores JDBC y ningún R2DBC; arranque de producción sin `@ServiceConnection` |
| Sin JDBC fuera de `..persistence.jdbc..` | `ArchitectureTests` (reglas `noJdbcOutsideFlyway` + anti-dependencia); comprobado en negativo que la regla falla si se quita la excepción de `SpringAiEmbeddingAdapter` |
| BlockHound sin permisos JDBC | `BlockHoundDetectionTests` (6): JDBC real en `Schedulers.parallel()` lanza `BlockingOperationError`; `R2dbcNotBlockingTests`: R2DBC en el mismo hilo no |
| Observabilidad | `R2dbcObservabilityAndCorrelationIntegrationTests` (4): span `query` de `r2dbc-proxy` dentro de la traza de la petición, con `SELECT CAST($1 AS text)` y **sin valores de parámetros**; una sola cabecera `traceparent` hacia `catalog-service` más `X-Request-Id`; `requestId` en el MDC tras operadores R2DBC; 40 peticiones concurrentes sin mezclar `requestId` |

## 3. Comparación estricta de 500 chunks — decisión del usuario (29-12-2026): `UPDATE ... FROM unnest`

Criterio original de Jira: escribir los vectores con `Statement.add()`/`bind` por fila. Medido, no cumplía el objetivo de
rendimiento (500 chunks × 1 024 dimensiones, ≥ 7 iteraciones, `mediana R2DBC <= mediana JDBC`). **Por decisión del usuario
del 29-12-2026 el criterio literal se sustituye por «igual o menos tiempo que JDBC»** y `saveEmbeddings` escribe cada
sublote (≤ 500) con una sola sentencia
`UPDATE retrieval.chunk c SET embedding = v.embedding, embedding_model = $3 FROM unnest($1::uuid[], $2::vector[]) AS v(id, embedding) WHERE c.id = v.id`
(`UUID[]` y `Vector[]` binarios), comprobando `rowsUpdated == tamaño del sublote`. La nota en Jira la pone el coordinador.

Medianas en ms, mismo documento y base, alternando adaptadores, 2 calentamientos:

| Variante | Corrida 1 | Corrida 2 | Corrida 3 | Razón vs JDBC |
|---|---|---|---|---|
| JDBC (`batchUpdate`) | 503 (7 m.) | 418 (9 m.) | 426 (9 m.) | 1,00 |
| R2DBC `Statement.add()` ×500 (diseño original, descartado) | 792 | 746 | 694 | ≈ 1,6–1,8 |
| R2DBC `unnest` con `Vector[]` (experimento previo a adoptarlo) | 321 | 323 | — | ≈ 0,76 |

Con la implementación adoptada, la prueba `BatchVectorWriteComparisonIntegrationTests` (7 muestras tras 2 calentamientos),
ejecutada con la máquina más cargada (por eso JDBC sale más lento que arriba):

| Ejecución | Mediana R2DBC (ms) | Mediana JDBC (ms) | Razón |
|---|---|---|---|
| 1 | 368 | 768 | 0,48 |
| 2 | 406 | 860 | 0,47 |
| 3 | 302 | 736 | 0,41 |
| `clean verify` completo | 276 | 623 | 0,44 |
| CI (runner de GitHub, run 52571779312) | 419 | 512 | 0,82 |

Cumple la condición estricta local (`<= 1,0×`) con un margen amplio y, por eso, la prueba **corre en CI** con tolerancia
`1,25×` (7 muestras): en 5 ejecuciones el peor caso fue 0,82× (el runner compartido de CI, con el JDBC más rápido que en local). Tras el último turno de la comparación se vacían los
vectores y se deja que R2DBC los escriba de nuevo antes de comprobar los 500 bit a bit (con un número impar de muestras
el último escritor sería JDBC).

Causas baratas descartadas antes de decidir (todas medidas, ninguna cambió el resultado con `add()`): proxy de observación
(pool sin proxy 722 / 710 ms), tamaño de lote (100 frente a 500: 694–781 ms), binario frente a texto (747–834 ms) y
`add()` frente a una ejecución por fila (725–807 ms).

Pruebas de la escritura de vectores (`R2dbcEmbeddingStoreAdapterIntegrationTests`): 500 vectores bit a bit en un sublote;
620 chunks bit a bit en dos sublotes; chunk desaparecido en el segundo sublote → rollback de todo el documento; chunk
repetido (`rowsUpdated` menor que el sublote) → rollback y `false`; reingesta (`updated_at` distinto) → `false` sin
escribir; dimensión inválida → `EMBEDDING_DIMENSION_MISMATCH` antes de abrir la transacción.

## 4. Frontera con LAB-139

Siguen en JDBC, siempre activos, hasta LAB-139: `KnowledgeVectorSearchPort` / `ProductVectorSearchPort`
(`JdbcKnowledgeVectorSearchAdapter`, `JdbcProductVectorSearchAdapter`), `JdbcLexicalSearchAdapter`, `ChunkFilterSql`, `VectorLiteral`
y `SpringAiEmbeddingAdapter`. Las dos excepciones de ArchUnit (`DatabaseConfig`, `SpringAiEmbeddingAdapter`) las retira LAB-139.

## 5. `readiness` en `dev`

`management.endpoint.health.group.readiness.include` incluye `r2dbc` y `db`. En `dev`, con `SHOPLAB_PERSISTENCE_MODE=jdbc`
fijado por `shoplab-infra#74`, el servicio sigue usando JDBC para escribir, pero la sonda de `r2dbc` también debe conectar:
`R2DBC_URL` y `POSTGRES_PASSWORD` ya están en el `kustomization`. **No verificado en el clúster** (sección 8).

## 6. Entorno local (`make up` vs `make up-all`)

- `make up` (clúster) permanece en modo `jdbc` hasta LAB-142.
- `make up-all` (`docker compose`): `R2DBC_URL`, `SHOPLAB_PERSISTENCE_MODE: ${SHOPLAB_RETRIEVAL_PERSISTENCE_MODE:-r2dbc}` y el bump de
  `RETRIEVAL_IMAGE` (ahora `v0.6.0`, la primera release con R2DBC) van **en el mismo commit** (la imagen `v0.5.1` ignora `R2DBC_URL`). Para volver a JDBC en local:
  `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=jdbc make up-all`.

## 7. Alcance

No se tocaron `shoplab-contracts`, `frontend/` ni migraciones Flyway. No hay endpoints HTTP nuevos ni cambiados, por lo que no se genera `requests.http`.

## 8. No verificado / pendiente

- [x] **T025/SC-006**: `make up-all` en modo `r2dbc` con la imagen `v0.7.0` (ver «Entornos», abajo).
- [x] Imagen publicada: `retrieval-service` `v0.6.0` (release-please #34, 2026-12-29); el compose la usa por defecto.
- [x] `compose-images` (compara el compose con las versiones que `shoplab-infra` declara para `dev`): en verde con `retrieval-service` `v0.6.0` (dev ya lo despliega, `shoplab-infra` `4c4252c`) y `eval-service` `v0.2.0`. Las líneas de `eval-service` (imagen `v0.2.0` y `R2DBC_URL` de `eval`) son idénticas a las de helpdesk#268 (LAB-136) y se repiten aquí para romper la dependencia circular: #268 espera a retrieval `v0.6.0` y este PR a eval `v0.2.0`.
- [x] CI de GitHub Actions: retrieval #33 (verify + Qodana) e infra #74 en verde; helpdesk #269 con `compose-images` incluido.
- [x] `readiness` de `dev` con `r2dbc` y modo `jdbc` aplicado en el clúster (2026-12-29: `v0.7.0`, `Persistence mode: jdbc`, `UP`).
- [x] Incidente de pruebas (corregido, no inspeccionado): una prueba de contexto real del arriendo se conectó por error a `localhost:5432/retrieval` del PostgreSQL local del usuario
  (3 ejecuciones; Flyway sin migraciones nuevas, posible indexado de arranque y una fila temporal `r2lock-closing-test` liberada al cerrar). La prueba pasa ahora la URL del
  contenedor por argumentos de línea de comandos, comprueba el puerto mapeado, el `jdbcUrl` real y `current_database()`. Esa base no se inspeccionó después: conviene que el usuario
  compruebe `retrieval.flyway_schema_history`, `retrieval.document` (`indexed_at` reciente) e `retrieval.indexing_lock`.

## Entornos (T025/SC-006)

Verificación única de los cuatro servicios el 2026-12-29, autorizada por el usuario, con el compose de `origin/main`
(`7abf2be`) y `shoplab-infra` `0819abe`: `make up-all` sobre el PostgreSQL y el Ollama (`bge-m3`, GPU) locales y, después,
`make up OPTIONAL_COMPONENTS=grafana`. Entre ambos se usó `docker stop`, no `make down`: no se borró ningún contenedor ni
volumen.

| Comprobación | Resultado |
|---|---|
| `retrieval-service:v0.7.0` | sano, `Persistence mode: r2dbc`, readiness `UP` (el grupo incluye `r2dbc`), `r2dbc_pool_*` publicadas |
| `POST /api/documents` (Markdown de prueba) | 201 `PENDING` y después `INDEXED` con `bge-m3` a través de LiteLLM |
| `GET /api/documents` y pantalla `/documentos` | el documento aparece como «Indexado», 1 fragmento |
| Limpieza | documento de prueba borrado; `document` y `chunk` vuelven a 26 y 33 094 |

`scripts/verify-retrieval-migration.sh` informa diferencias porque compara con la base del monolito (sin el catálogo).
