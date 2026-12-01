# Contrato: Cliente HTTP hacia `catalog-service` (LAB-34)

Especificación de la integración saliente desde `shoplab-retrieval-service` hacia `shoplab-catalog-service` (LAB-113).

---

## 1. Soberanía de datos (ADR-0015, ADR-0031)

- `retrieval-service` **NUNCA** se conecta a la base de datos `catalog`, no conoce credenciales de `catalog`, no ejecuta SQL sobre tablas de `catalog` y no importa librerías ni entidades de `shoplab-catalog-service`.
- Toda lectura de catálogo se realiza por red vía HTTP contra la API pública versionada en `shoplab-contracts` (`openapi/catalog/v1/catalog-api.yaml`).

---

## 2. Operación consumida y cliente generado

- **Endpoint**: `GET /api/catalog/products?page={page}&size={size}`
- **Generación**: Interfaz reactiva `@HttpExchange` generada por `shoplab-contracts/generators/java` (patrón `spring-http-interface` sobre `WebClient`, idéntico al cliente `KnowledgeSearch` de LAB-129), retornando `Mono<CatalogProductPageDto>`.
- **Orden determinista**: `catalog-service` garantiza ordenación por `product_id ASC`, evitando saltos o duplicados durante el recorrido paginado.

### Campos leídos de `ProductPageResponse.content[]`

| Campo DTO (`catalog-api.yaml`) | Uso en `retrieval-service` |
|---|---|
| `productId` | `external_id` y `metadata.product_id` (excluido del texto vectorizado) |
| `categoryName` | Normalización de categoría (PT), enriquecimiento y `metadata.category` |
| `categoryNameEn` | Normalización de categoría (EN), enriquecimiento y `metadata.category_en` |
| `referencePrice` | Texto descriptivo y `metadata.reference_price` |
| `stock` | Texto de disponibilidad (`en stock` / `agotado`), `metadata.stock` e `in_stock` |
| `weightG` | Atributo descriptivo opcional en el texto del chunk |
| `dimensions` (`lengthCm`, `heightCm`, `widthCm`) | Atributo descriptivo opcional en el texto del chunk |

---

## 3. Reglas de recorrido, resiliencia y cabeceras

- **Condición de parada de paginación**:
  - `response.last() == true`, **o**
  - `response.content().isEmpty()`, **o**
  - `productsRead >= maxProducts` (cuando `maxProducts != null`).
- **Cabeceras de trazabilidad propagadas**:
  - `X-Request-Id`: propagado desde el contexto Reactor de la petición original (o generado para la corrida `runId`).
  - `traceparent`: propagado desde el contexto Reactor cuando esté presente.
- **Timeouts y reintentos**:
  - Timeout por petición configurable vía `shoplab.retrieval.catalog.timeout` (por defecto `10s`).
  - Hasta `2` reintentos con *backoff* exponencial ante `503 Service Unavailable`, errores `502`/`504` o fallos transitorios de conexión.
  - Errores `4xx` no transitorios o agotamiento de reintentos se traducen en `TechnicalException(SLHD_RETR_00011)` dentro de `HttpCatalogClientAdapter`.
- **Protección ante fallo a mitad de recorrido**:
  - Si falla la lectura de cualquier página, `SyncCatalogUseCase` registra `CatalogSyncState.FAILED` con `errorCode = "SLHD_RETR_00011"` y **no ejecuta** la eliminación de productos obsoletos, conservando íntegros los chunks existentes.
