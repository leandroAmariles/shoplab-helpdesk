# Feature Specification: `catalog-service` con R2DBC

**Feature Branch**: `feature/LAB-140-catalog-service-r2dbc`

**Created**: 2026-12-29

**Status**: Draft

**Input**: LAB-140 (F9-08). "Como desarrollador, quiero que `catalog-service` use la misma persistencia reactiva que el
resto, para no mantener dos estilos de acceso a datos entre servicios." Depende de LAB-136 y LAB-113. Aplica ADR-0041 y el
[patrón de migración de LAB-136](../LAB-136-eval-service-r2dbc/contracts/migration-pattern.md).

## Situación de partida

Leída en `origin/main` de `shoplab-catalog-service` (`1d7d4ae`, release `0.2.0`):

- El servicio **solo lee**. Sus puertos son `ProductRepository` (`findProducts`, `countProducts`, `findById`) y
  `CategoryRepository` (`findAll`, `findByName`). No hay `INSERT`, `UPDATE`, `DELETE`, `FOR UPDATE`, transacciones ni
  columna de versión. La modificación de stock es de `order-service` (LAB-113 FR-024, F4).
- Los puertos son síncronos (`List`, `Optional`, `long`); los controladores REST y el controlador MCP envuelven la llamada
  en `boundedElastic`.
- El listado ya pagina en la base (`LIMIT`/`OFFSET`, orden por `product_id`, `size` entre 1 y 200) y cuenta con una segunda
  consulta. Las categorías no se paginan. `sellers` tiene tabla y *record*, pero ningún puerto ni adaptador.

## Clarifications

### Session 2026-12-29 (decidido por el coordinador)

- **Operaciones de inventario**: el criterio de Jira "operaciones de inventario que actualizan varias filas en una sola
  transacción reactiva, con bloqueo optimista o `SELECT ... FOR UPDATE`" es **no aplicable**: no existe comportamiento que
  migrar (LAB-113 FR-024). Se migran solo las lecturas y no se crea código de escritura. El coordinador anota el cambio de
  alcance en Jira.
- **"Dominio y casos de uso sin cambios"**: los puertos y los casos de uso pasan a `Mono`/`Flux`, y por dentro también los
  controladores y las herramientas MCP. No cambian las reglas de negocio, los *records* de dominio ni los contratos
  REST/MCP. El adaptador JDBC implementa los mismos puertos reactivos con `BlockingCalls`, como en LAB-136 y LAB-138.
- **Contrapresión**: el `Flux` va del puerto a la base, con el `LIMIT`/`OFFSET` de hoy, `size` máximo 200 y el mismo orden.
  La respuesta REST sigue siendo la misma página JSON, que reúne el caso de uso. Las categorías siguen sin paginar y
  `sellers` no se toca.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Listar y buscar productos sin cambios visibles (Priority: P1)

Como cliente del catálogo (la interfaz, `retrieval-service` al indexar), pido páginas de productos, filtradas o no, y
recibo exactamente lo mismo que hoy, leído de la base sin bloquear hilos.

**Why this priority**: es la operación con más volumen (la indexación recorre los ~32.951 productos) y la que lleva la
lógica de filtros.

**Independent Test**: sobre una base con datos conocidos, la misma batería de casos devuelve lo mismo en modo `jdbc` y en
modo `r2dbc`.

**Acceptance Scenarios**:

1. **Given** productos cargados, **When** se pide `GET /api/catalog/products?page=0&size=2` y después `page=1`, **Then** las
   páginas van ordenadas por `product_id`, sin solapes, con los mismos `totalElements`, `totalPages` y `last` que hoy.
2. **Given** los filtros `category` (nombre en portugués o en inglés), `query` (varias palabras, máximo 8, con `%`, `_`,
   `\` y comillas como texto) e `inStock=true`, **When** se combinan, **Then** el resultado y el total son los de hoy.
3. **Given** `page=-1`, `size=0` o `size=201`, **When** se pide la página, **Then** responde 422 `SLHD_CATALOG_00002` sin
   consultar la base.
4. **Given** una página más allá del final, **When** se pide, **Then** responde 200 con lista vacía y el total real.
5. **Given** un consumidor del puerto que pide filas de una en una, **When** lee la página, **Then** recibe solo lo que
   pide y, si cancela, la conexión vuelve al pool.

---

### User Story 2 - Detalle, stock y categorías sin cambios visibles (Priority: P1)

Como cliente del catálogo, consulto la ficha, el stock de un producto o las categorías y recibo lo mismo que hoy.

**Why this priority**: completa la superficie de lectura; sin ella no se puede cambiar de modo.

**Independent Test**: las pruebas de API y de contrato pasan en los dos modos.

**Acceptance Scenarios**:

1. **Given** un producto existente, **When** se pide el detalle o el stock, **Then** los campos, los nulos (medidas, peso,
   precio, categoría en inglés), los decimales (`99.90`) y `updatedAt` son los de hoy.
2. **Given** un producto inexistente, **When** se pide el detalle o el stock, **Then** responde 404 `SLHD_CATALOG_00001`.
3. **Given** categorías cargadas, **When** se piden, **Then** llegan todas, ordenadas por nombre.
4. **Given** la base no disponible, **When** se pide cualquiera de estas rutas, **Then** responde 503
   `SLHD_CATALOG_00003` sin mostrar SQL ni detalles internos.

---

### User Story 3 - Las herramientas MCP responden igual (Priority: P1)

Como agente conversacional, llamo a `searchProducts` y `getProductDetails` y recibo los mismos textos, errores y la misma
definición de herramientas.

**Why this priority**: `chat-service` depende de ellas y el controlador cambia por dentro.

**Independent Test**: las pruebas MCP de hoy pasan sin tocar sus aserciones, en los dos modos.

**Acceptance Scenarios**:

1. **Given** el servidor MCP, **When** se pide `initialize`, `ping`, `tools/list`, una notificación o `/mcp/sse`, **Then**
   responde como hoy.
2. **Given** `tools/call` con argumentos válidos, sin el obligatorio, o con una herramienta desconocida, **When** se
   ejecuta, **Then** devuelve el mismo texto, `isError` y código que hoy, incluidos el producto inexistente
   (`isError: false`) y los alias `search_products` y `get_product_details`.
3. **Given** un fallo de base de datos, **When** se llama a una herramienta, **Then** devuelve `SLHD_CATALOG_00003` con
   `isError: true` sin filtrar la causa.

---

### User Story 4 - Desplegar con vuelta atrás y sin activar todavía en `dev` (Priority: P2)

Como operador, publico la release sabiendo que `dev` sigue en `jdbc` hasta que se decida, que en local se ejercita `r2dbc`
y que volver atrás es cambiar una propiedad.

**Why this priority**: es la red de seguridad de ADR-0041; no aporta comportamiento nuevo.

**Independent Test**: arrancar el servicio con cada valor de `shoplab.persistence.mode` y con uno inválido; `make up-all`
en local.

**Acceptance Scenarios**:

1. **Given** sin propiedad, **When** arranca, **Then** usa `r2dbc` y el log dice el modo activo.
2. **Given** `jdbc`, **When** arranca, **Then** usa los adaptadores de hoy y todas las rutas responden igual.
3. **Given** un valor distinto, **When** arranca, **Then** falla y el mensaje nombra `shoplab.persistence.mode`.
4. **Given** una base vacía, **When** arranca en cualquiera de los dos modos, **Then** Flyway crea las tablas antes de
   atender peticiones.
5. **Given** la release publicada, **When** llega a `dev`, **Then** corre en `jdbc` porque `shoplab-infra` lo fijó antes.

---

### Edge Cases

- `query` o `category` en blanco: se ignoran, como hoy.
- `page` muy grande (`page=2000000000&size=200`): el desplazamiento se calcula en `long` y responde página vacía.
- El listado y el conteo son dos consultas sin transacción común: un cambio entre ambas puede descuadrar el total, igual
  que hoy. No se corrige aquí.
- Pool agotado o tiempo de espera de conexión: 503 `SLHD_CATALOG_00003`.
- Petición cancelada: el driver descarta las filas y libera la conexión; no se cancela la sentencia en PostgreSQL (no se
  pide en esta historia; ADR-0041).
- Las columnas nulas se leen como nulas, nunca como `0`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `ProductRepository` y `CategoryRepository` DEBEN devolver `Flux` para colecciones y `Mono` para un solo valor,
  con las mismas operaciones y parámetros. Los *records* de dominio y `ProductPage` NO cambian.
- **FR-002**: Los cuatro casos de uso DEBEN devolver `Mono` conservando validaciones, excepciones, mensajes y códigos.
- **FR-003**: Controladores REST, controlador MCP y herramientas MCP DEBEN componer esos `Mono` sin `block()` ni
  `Schedulers`. Los contratos REST y MCP (rutas, estados, JSON, textos, definiciones de herramientas) NO cambian.
- **FR-004**: El servicio DEBE tener adaptadores R2DBC con Spring Data R2DBC para productos (con su inventario: `stock`) y
  categorías, con el mismo SQL en lo observable: filtros, orden, `LIMIT`/`OFFSET`, máximo de 8 palabras y escape de `LIKE`.
  Todo valor de la petición viaja como parámetro enlazado.
- **FR-005**: El listado DEBE salir del adaptador como `Flux` que respeta la demanda y libera la conexión al terminar,
  fallar o cancelarse.
- **FR-006**: El listado y el conteo DEBEN ejecutarse uno tras otro, de modo que una petición no ocupe dos conexiones a la
  vez.
- **FR-007**: `shoplab.persistence.mode=jdbc|r2dbc` DEBE elegir el adaptador, con `r2dbc` por defecto (puntos 1 y 2 del
  patrón). El adaptador JDBC se conserva una release, detrás de los mismos puertos reactivos y con `BlockingCalls`.
- **FR-008**: Flyway DEBE migrar por JDBC antes de que el pool reactivo abra conexiones. En modo `r2dbc` no existe ningún
  `DataSource` de la aplicación. No hay migraciones nuevas.
- **FR-009**: Dependencias, configuración, salud, métricas y observación de consultas DEBEN seguir el punto 3 del patrón,
  incluidos `scram` 3.3 (CVE-2026-53712) y la exportación OTLP apagada. Los logs DEBEN llevar `requestId` y `traceId`
  también en los hilos del driver, y las métricas HTTP de LAB-65 NO cambian.
- **FR-010**: Los errores de acceso a datos DEBEN salir como hoy (`SLHD_CATALOG_00003`), sin SQL, parámetros ni
  credenciales, desde el `GlobalExceptionHandler` en REST y como resultado de herramienta en MCP.
- **FR-011**: Las pruebas DEBEN cubrir los puertos en los dos modos con los mismos casos, la demanda y la cancelación, y
  usar la base de LAB-135 (`@ServiceConnection`) con BlockHound sin permisos para JDBC.
- **FR-012**: La regla ArchUnit de LAB-135 DEBE quedar activa en la release, con las únicas exclusiones transitorias
  `..persistence.jdbc..` y `..blocking..`. La regla "el dominio es Java puro" DEBE admitir solo `reactor.core.publisher`.
- **FR-013**: `shoplab-infra` DEBE fijar `SHOPLAB_PERSISTENCE_MODE=jdbc` para `catalog-service` antes de la release.
- **FR-014**: El compose de `shoplab-helpdesk` DEBE usar la imagen publicada y declarar `R2DBC_URL` en el mismo commit.

### Key Entities

Sin cambios de esquema (`V1__init_catalog_tables.sql`).

- **Producto** (`catalog.products`): ficha, medidas, precio de referencia y stock (el inventario).
- **Categoría** (`catalog.product_categories`): nombre en portugués e inglés.
- **Vendedor** (`catalog.sellers`): sin puerto ni adaptador; fuera de la migración.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100 % de los casos de API, MCP y contrato de hoy pasan en los dos modos sin cambiar sus resultados
  esperados (solo cambia cómo las pruebas siembran datos y simulan los casos de uso).
- **SC-002**: La misma batería de puertos da resultados idénticos con los dos adaptadores.
- **SC-003**: En modo `r2dbc` ninguna petición hace una llamada bloqueante en un hilo de evento y el servicio no crea
  ningún acceso JDBC después de arrancar.
- **SC-004**: Tras cancelar o fallar una lectura, quedan 0 conexiones ocupadas en el pool.
- **SC-005**: Volver a `jdbc` requiere cambiar un solo valor de configuración.
- **SC-006**: La verificación del servicio pasa con cobertura de líneas >= 80 %, sin violaciones de Checkstyle ni PMD.

## Assumptions

- Los ADR, la plantilla (LAB-134), la base de pruebas (LAB-135) y el patrón (LAB-136, LAB-138) ya están fusionados; no se
  decide nada de persistencia de nuevo y no hace falta un ADR.
- El orden `eval → catalog → chat → retrieval` de ADR-0041 es el de **activación** en `dev` (LAB-142), no el de releases.
- "Regla ArchUnit activada al cerrar" es la forma de convivencia del patrón (punto 8); sin exclusiones queda al retirar JDBC.
- No se mide rendimiento (LAB-141) ni se cambian `shoplab-contracts`, el gateway ni los consumidores.
- No cambia ningún endpoint, así que la implementación no genera `requests.http`.
