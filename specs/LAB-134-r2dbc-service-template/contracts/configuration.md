# Contrato: configuración de persistencia de un servicio

Lo comparten `shoplab-service-template`, su `compose.yaml` y `shoplab-infra`. LAB-136 a LAB-140 lo heredan.

## Variables de entorno

| Variable | Quién la usa | Valor local por defecto | En `dev` |
| --- | --- | --- | --- |
| `R2DBC_URL` | Aplicación (nueva) | `r2dbc:postgresql://localhost:5432/shoplab` | `ConfigMap`: `r2dbc:postgresql://postgres:5432/<base>` |
| `POSTGRES_URL` | Solo Flyway | `jdbc:postgresql://localhost:5432/shoplab` | `ConfigMap`, sin cambios |
| `POSTGRES_USER` | R2DBC y Flyway | `shoplab` | `ConfigMap`, sin cambios |
| `POSTGRES_PASSWORD` | R2DBC y Flyway | marcador solo local | `Secret` desde `/shoplab/dev/<base>-db-password` |
| `SERVICE_SCHEMA` | R2DBC y Flyway | `template` | la que ya fije el servicio |
| `MANAGEMENT_OPENTELEMETRY_TRACING_EXPORT_OTLP_ENDPOINT` | Trazas, opcional | sin definir (no exporta) | sin definir |

`<base>` es `eval`, `catalog`, `chat` o `retrieval`. Los servicios que siguen en JDBC ignoran `R2DBC_URL`.

## Propiedades de la plantilla (`application.yml`)

```yaml
spring:
  r2dbc:
    url: ${R2DBC_URL:r2dbc:postgresql://localhost:5432/shoplab}
    username: ${POSTGRES_USER:shoplab}
    password: ${POSTGRES_PASSWORD:change-me-local-only}
    properties:
      schema: ${SERVICE_SCHEMA:template},public
    pool:
      initial-size: 2
      max-size: 10
      max-idle-time: 10m
      max-acquire-time: 5s
      validation-query: SELECT 1
  flyway:
    url: ${POSTGRES_URL:jdbc:postgresql://localhost:5432/shoplab}
    user: ${POSTGRES_USER:shoplab}
    password: ${POSTGRES_PASSWORD:change-me-local-only}
    schemas: ${SERVICE_SCHEMA:template}
    default-schema: ${SERVICE_SCHEMA:template}
    locations: classpath:db/migration/${SERVICE_SCHEMA:template}

management:
  endpoint:
    health:
      group:
        readiness:
          include: readinessState,r2dbc
  otlp:
    metrics:
      export:
        enabled: false
```

Lo que no aparece aquí del `application.yml` actual se conserva. `spring.datasource.*` desaparece.

## Reglas

1. Ningún código de la aplicación obtiene un `DataSource` ni usa JDBC.
2. Ningún bean adquiere una conexión reactiva mientras se crea el contexto (Flyway va antes).
3. El `search_path` incluye siempre `public`.
4. La propiedad del endpoint OTLP no se declara en `application.yml`, ni vacía.
