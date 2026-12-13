# ADR-0041: Persistencia reactiva con R2DBC

- Estado: aceptado
- Fecha: 2026-12-13
- Sustituye a: ADR-0011 (solo la persistencia; la capa web reactiva se mantiene)

## Contexto

[ADR-0011](0011-web-reactiva-persistencia-jdbc.md) hizo reactiva la capa web y dejó la persistencia en JDBC, aislada en
`Schedulers.boundedElastic()`. Entonces había un monolito. Tras la extracción a servicios
([ADR-0031](0031-extraccion-temprana-de-servicios.md)) cambian los motivos con los que descartó R2DBC:

| Motivo en ADR-0011 | Hoy |
| --- | --- |
| El almacén vectorial de Spring AI es JDBC | Ningún servicio lo usa; la búsqueda es SQL propio |
| El registro de eventos de Modulith es JDBC | Ningún servicio usa Modulith |
| Flyway es JDBC | Sigue igual: se queda en JDBC, solo para migrar al arrancar |
| El cuello de botella del chat es el modelo | Sigue igual: **la mejora de rendimiento no está medida** (LAB-141) |
| El driver R2DBC es menos maduro | Sigue siendo un coste: ver cancelación y códec más abajo |

Lo que se busca es un solo estilo reactivo hasta la base, sin saltos de hilo, y que una petición cancelada pueda
detener su consulta. La decisión se apoya en una prueba de concepto sobre la búsqueda de `retrieval-service`, el punto
con más riesgo: 20 consultas en modo vectorial e híbrido dan los mismos resultados con JDBC y con R2DBC
([evidencia](../../specs/LAB-133-r2dbc-persistence-adr/validation.md)).

## Decisión

### Librerías y uso

- Driver `r2dbc-postgresql` con `r2dbc-pool`, y Spring Data R2DBC, con las versiones del BOM de Spring Boot.
- `DatabaseClient` para el SQL propio: pgvector, texto completo, `FOR UPDATE`, expresiones sobre `jsonb`.
- `R2dbcEntityTemplate` o repositorios para el CRUD de una tabla que no necesite SQL propio.
- Transacciones con `TransactionalOperator` por defecto; `@Transactional` reactivo en métodos de `infrastructure` que
  devuelven `Mono`/`Flux` cuando el método entero es la transacción.

### Flyway y JDBC

- Flyway migra con un `DataSource` JDBC usado solo al arrancar. **Ningún acceso JDBC fuera de Flyway.**
- Spring Boot deja de autoconfigurar el `DataSource` cuando hay un `ConnectionFactory`. Mientras convivan los dos modos,
  cada servicio declara el suyo de forma explícita. Al retirar JDBC queda solo el de Flyway, sin exponerse como bean;
  `ModuleSchemaMigrator` debe recibirlo así.
- Flyway se ejecuta **antes** de que el pool abra conexiones, también las de `initial-size`: una conexión abierta antes
  de `CREATE EXTENSION vector` no sabe codificar vectores.

### pgvector

- El vector se envía y se lee con el **códec que trae el driver**: `float[]`, o el tipo `Vector` para nulos.
- No se fija la opción `schema` de R2DBC solo al esquema del servicio: el tipo `vector` y sus operadores están en
  `public`, y sin él la búsqueda falla. El `search_path` por defecto del rol sirve; si se fija, incluye `public`.
- `hnsw.ef_search` y `hnsw.iterative_scan` se fijan con `SET LOCAL` en la misma transacción que la consulta. Los
  valores no cambian con la migración: `iterative_scan = relaxed_order` y `ef_search` por defecto.

### Tiempo máximo y cancelación

- **Cancelar la suscripción no detiene la sentencia en PostgreSQL**: el driver descarta las filas que lleguen.
- Cada rama de la búsqueda fija `SET LOCAL statement_timeout` con su tiempo máximo, en su transacción.
- Donde una historia exija cancelar la consulta (LAB-137, LAB-139), el adaptador llama a
  `PostgresqlConnection.cancelRequest()` al cancelar. Antes de activarlo hay que probar que no alcance a la sentencia
  siguiente de una conexión reutilizada: ese riesgo **no se ha probado**.

### Outbox

La fila del `outbox` (LAB-112, por hacer) se escribe en la misma transacción reactiva que el cambio de negocio. La
publica Debezium; los servicios no tienen publicador propio para ella.

### Orden de migración y vuelta atrás

1. Orden: `eval-service`, `catalog-service`, `chat-service`, `retrieval-service`, cada uno en su propia release.
2. El adaptador JDBC se conserva una release, elegido con `shoplab.persistence.mode=jdbc|r2dbc`. El valor por defecto es
   `r2dbc`; antes de publicar la release, `shoplab-infra` fija `jdbc` en `dev`, de modo que activar es un solo commit.
3. Volver atrás es cambiar esa propiedad a `jdbc`. No hay migraciones de esquema.
4. JDBC se retira cuando el servicio ha pasado al menos una release en `dev` con `r2dbc` sin errores ni alertas nuevas:
   se borran los adaptadores, `BlockingCalls`, la propiedad y las dependencias JDBC salvo la de Flyway.
5. Mientras exista el adaptador JDBC, `BlockingCalls` se usa solo en él; la regla de arquitectura de LAB-135 excluye
   ese paquete y pasa a no tener excepciones al retirarlo.

### Alternativas descartadas

- **Seguir con JDBC y `BlockingCalls`**: funciona, pero mantiene el salto de hilo y la consulta no se puede cancelar.
- **MVC con hilos virtuales**: descartado en ADR-0011 para la capa web, que no cambia.
- **Vector como texto con `::vector`**: da los mismos resultados y queda como alternativa; construye una cadena de 1024
  valores y obliga a analizarla al leer.
- **Códec propio**: duplica el del driver.
- **Migrar todos los servicios a la vez**: sin un servicio pequeño que estrene el patrón ni vuelta atrás por separado.

## Consecuencias

- Una sola forma de acceder a datos cuando termine la migración; durante una release por servicio hay dos caminos que
  probar.
- La cancelación no es automática: exige código y pruebas en cada adaptador que la prometa. Una sentencia abandonada
  ocupa su conexión hasta que termina, por eso las ramas fijan `statement_timeout`.
- Una búsqueda híbrida sigue usando dos conexiones del pool a la vez.
- Límites de la evidencia: solo búsqueda de conocimiento, sin filtros ni catálogo, con 143 fragmentos. Con ese tamaño
  PostgreSQL no usa el índice HNSW salvo que se le fuerce, así que las pruebas de LAB-139 que exijan verlo en el
  `EXPLAIN` necesitan más datos o forzar el plan.
- La escritura por lotes (LAB-138) y el rendimiento (LAB-141) no se han probado.
