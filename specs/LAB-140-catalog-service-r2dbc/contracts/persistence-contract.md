# Contrato de persistencia: `catalog-service`

Los contratos HTTP (`openapi/catalog/v1/catalog-api.yaml` de `shoplab-contracts`) y MCP **no cambian**. Este documento fija
los puertos internos y la configuración.

## Puertos (paquete `domain`)

```java
public interface ProductRepository {
    Flux<Product> findProducts(long offset, int limit, String category, String query, Boolean inStock);
    Mono<Long> countProducts(String category, String query, Boolean inStock);
    Mono<Product> findById(String productId);
}

public interface CategoryRepository {
    Flux<ProductCategory> findAll();
    Mono<ProductCategory> findByName(String name);
}
```

| Operación | Sin resultados | Garantías |
| --- | --- | --- |
| `findProducts` | `Flux` vacío | orden `product_id`; como máximo `limit`; respeta la demanda; cancelar libera la conexión |
| `countProducts` | `0` | mismo filtro que `findProducts` |
| `findById`, `findByName` | `Mono` vacío | — |
| `findAll` | `Flux` vacío | orden `name` |

Fallo de acceso a datos: señal de error que acaba en `SLHD_CATALOG_00003` (503 en REST, `isError: true` en MCP). Nada se
ejecuta hasta la suscripción.

## Configuración

| Propiedad | Valor |
| --- | --- |
| `shoplab.persistence.mode` | `${SHOPLAB_PERSISTENCE_MODE:r2dbc}`; `jdbc` o `r2dbc`, sin distinguir mayúsculas |
| `spring.r2dbc.url` / `username` / `password` | `${R2DBC_URL:r2dbc:postgresql://localhost:5432/catalog}`, `${POSTGRES_USER:catalog}`, `${POSTGRES_PASSWORD:catalog}` |
| `spring.r2dbc.properties.schema` | `${SERVICE_SCHEMA:catalog},public` |
| `spring.r2dbc.pool.*` | `initial-size` 2, `max-size` 10, `max-idle-time` 10m, `max-acquire-time` 5s, `SELECT 1` |
| `spring.flyway.url` / `user` / `password` | `${POSTGRES_URL:jdbc:postgresql://localhost:5432/catalog}`, `${POSTGRES_USER:catalog}`, `${POSTGRES_PASSWORD:catalog}` |
| `spring.datasource.*` | sin cambios (solo modo `jdbc`) |
| `management.endpoint.health.group.readiness.include` | `readinessState,r2dbc` |
| `management.otlp.metrics.export.enabled` | `false`; endpoint de trazas sin declarar |
| `management.endpoints.web.exposure.include` | sin cambios: `health,info,prometheus` (LAB-65) |
| `management.metrics.distribution.percentiles-histogram.http.server.requests` | sin cambios: `true` (LAB-65) |

Un valor de `shoplab.persistence.mode` distinto se rechaza antes de crear beans, nombrando la propiedad. Los logs llevan
`requestId` y `traceId` en cualquier hilo; la cabecera `X-Request-Id` de la respuesta no cambia.
