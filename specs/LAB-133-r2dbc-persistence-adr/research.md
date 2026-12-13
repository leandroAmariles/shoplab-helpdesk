# Research: LAB-133

Comprobado el 2026-12-13 contra `origin/main` de `shoplab-retrieval-service` (0.5.1, Spring Boot 4.1.2) y las fuentes
de `r2dbc-postgresql` 1.1.3.RELEASE. Las decisiones que dependían de la prueba de concepto están confirmadas en
[validation.md](validation.md).

## D-1. Dónde vive el código de la prueba

- **Decisión**: solo en `src/test`, en el paquete `infrastructure.out.persistence`, con `spring-r2dbc`,
  `r2dbc-postgresql` y `r2dbc-pool` en alcance `test` y sin el starter. Versiones del BOM (driver 1.1.3, pool 1.0.2).
- **Motivo**: no cambia el artefacto desplegado ni la autoconfiguración de las pruebas existentes, y da acceso a las
  clases de persistencia que no son públicas.
- **Descartado**: adaptadores en `src/main` detrás de `shoplab.persistence.mode`; es trabajo de LAB-138 y LAB-139.

## D-2. Convivencia de JDBC y R2DBC en Spring Boot

- **Hallazgo** (verificado con `javap`): `DataSourceAutoConfiguration` lleva
  `@ConditionalOnMissingBean(io.r2dbc.spi.ConnectionFactory)`. Al añadir R2DBC, el `DataSource` JDBC deja de crearse.
- **Decisión para el ADR**: cada servicio declara su `DataSource` de forma explícita mientras conviven los dos modos.
  Al retirar JDBC queda solo el de Flyway, sin exponerse como bean (LAB-134). `ModuleSchemaMigrator` recibe hoy el
  bean `DataSource`, así que hay que cambiar cómo lo obtiene.
- **Confirmado**: con un `ConnectionFactory` presente no se autoconfigura el `DataSource`.

## D-3. Cómo viaja el tipo `vector`

El driver trae códec propio: `VectorCodec` (tipo `Vector`) y `VectorFloatCodec` (`float[]`), en binario, registrados al
abrir la conexión si la extensión existe.

| Opción | A favor | En contra |
| --- | --- | --- |
| Texto con `CAST(... AS public.vector)` | Igual que hoy | Construye una cadena de 1024 valores; leer exige analizarla |
| Códec del driver | Sin código propio, binario, sirve para leer | Depende de que la extensión exista al conectar |
| Códec propio | Control total | Duplica lo que el driver ya hace |

- **Decisión**: códec del driver. Lectura y escritura exactas y 40 de 40 iguales, con y sin HNSW. El texto da lo
  mismo y queda como alternativa; el códec propio queda descartado.
- **Reglas**: para nulos se usa el tipo `Vector`; la extensión debe existir antes de que el pool abra conexiones,
  porque una conexión abierta antes no tiene el códec.

## D-4. Esquema y `search_path`

- **Decisión**: no fijar la opción `schema` de R2DBC solo a `retrieval`. El tipo `vector` y el operador
  `<=>` viven en `public`; las tablas ya van cualificadas. El `search_path` debe incluir los dos esquemas.
- **Confirmado**: la paridad usó el `search_path` por defecto del rol; con solo `retrieval`, el operador `<=>` no
  existe.

## D-5. Parámetros de HNSW

- **Decisión**: `SET LOCAL` y consulta en la misma transacción reactiva (`TransactionalOperator`).
- **Estado actual**: solo `hnsw.iterative_scan = relaxed_order`; `ef_search` queda en su valor por defecto.
- **Confirmado**: con un pool de una conexión, los valores vuelven al defecto tras éxito, error y cancelación.

## D-6. Tiempo máximo y cancelación

- **Hallazgo** (fuentes del driver): cancelar la suscripción no cancela la sentencia; el driver descarta las filas que
  llegan. `cancelRequest()` existe en `PostgresqlConnection`, pero hay que llamarlo a mano.
- **Hoy**: la rama léxica usa `setQueryTimeout`; la vectorial no tiene límite en la base, y cancelar tampoco detiene la
  consulta JDBC (ADR-0011).
- **Opciones**: `SET LOCAL statement_timeout` en la transacción de cada rama; `cancelRequest()` al cancelar, con el
  riesgo de que llegue cuando la conexión ya ejecuta otra sentencia.
- **Decisión**: `statement_timeout` en cada rama. Medido en `pg_stat_activity`: cancelar la suscripción deja la
  sentencia activa; `cancelRequest()` y `statement_timeout` la detienen. El criterio de cancelación de LAB-139
  necesita por tanto `cancelRequest()`; el riesgo de que llegue cuando la conexión ya ejecuta otra sentencia **no se
  ha probado**.

## D-7. Cómo se comparan las dos vías

- **Decisión**: las dos pasan por el `SearchChunksUseCase` real, con un `EmbeddingPort` que devuelve el vector guardado.
  Cambian solo los adaptadores de `EmbeddingStorePort.search` y `LexicalSearchPort.searchKnowledge`.
  - SQL léxico y parámetros: `JdbcLexicalSearchAdapter.knowledgeQuery(...)`, sin copiarlo.
  - SQL vectorial: la constante `SEARCH` leída por reflexión, cambiando `?` por `$n`.
  - Fusión, candidatos y tiempos máximos: los del caso de uso.
- **Regla**: un resultado degradado hace fallar la comparación; si no, dos ramas caídas parecerían iguales.
- **Descartado**: comparar por HTTP (exige el adaptador en `main`) y copiar el SQL (se desincroniza).

## D-8. Datos y uso del índice

- **Decisión**: PostgreSQL del compose, base `retrieval`, corpus de `data/kb` indexado con `bge-m3`, solo lecturas.
- **Ocurrió**: el planificador no usa HNSW con los datos actuales y `enable_seqscan=off` no bastó. El plan forzado
  desactiva también `enable_bitmapscan` y `enable_sort` en las dos vías, y la prueba exige el índice en el `EXPLAIN`.

## D-9. Las 20 consultas

- `golden.jsonl` de `shoplab-eval` (commit `d49a162`), los 4 primeros con documentos esperados de cada tema:
  `G001`-`G004`, `G015`-`G018`, `G029`-`G032`, `G043`-`G046`, `G057`-`G060`.
- El vector de cada pregunta se pide una vez al gateway (modelo `embeddings`) y se guarda en la rama.

## D-10. Reglas que el ADR fija sin prueba

- `DatabaseClient` para SQL propio (pgvector, texto completo, `FOR UPDATE`); `R2dbcEntityTemplate` o repositorios para
  CRUD simple.
- `TransactionalOperator` por defecto, como hoy `TransactionTemplate`; `@Transactional` reactivo cuando el método
  entero es la transacción.
- Outbox (LAB-112, por hacer): se inserta en la misma transacción que el cambio; publica Debezium, sin código propio.
- Orden: `eval`, `catalog`, `chat`, `retrieval`. Vuelta atrás con `shoplab.persistence.mode` durante una release y sin
  cambios de esquema (LAB-136, LAB-142).
- Número: 0041 es el siguiente libre en `main`; se confirma al integrar.
