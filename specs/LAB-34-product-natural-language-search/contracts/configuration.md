# Contrato: Configuración y Despliegue (LAB-34)

Variables de entorno, propiedades de Spring y ajustes de despliegue entre repositorios.

---

## 1. Propiedades en `shoplab-retrieval-service`

Prefijo: `shoplab.retrieval.catalog` (enlazado vía `@ConfigurationProperties` validado con `@Validated`).

| Propiedad Spring | Variable de entorno | Valor por defecto (local/dev) | Rango / Validación |
|---|---|---|---|
| `shoplab.retrieval.catalog.base-url` | `SHOPLAB_RETRIEVAL_CATALOG_BASE_URL` | `http://catalog-service:8080` | URI HTTP/HTTPS no vacía |
| `shoplab.retrieval.catalog.timeout` | `SHOPLAB_RETRIEVAL_CATALOG_TIMEOUT` | `10s` | `> 0s` |
| `shoplab.retrieval.catalog.page-size` | `SHOPLAB_RETRIEVAL_CATALOG_PAGE_SIZE` | `200` | `1..200` (máx. de `catalog-service`) |
| `shoplab.retrieval.catalog.embedding-batch-size` | `SHOPLAB_RETRIEVAL_CATALOG_EMBEDDING_BATCH_SIZE` | `64` | `1..256` |
| `shoplab.retrieval.catalog.lock-ttl` | `SHOPLAB_RETRIEVAL_CATALOG_LOCK_TTL` | `90s` | `>= 30s` |
| `shoplab.retrieval.catalog.search-default-limit` | `SHOPLAB_RETRIEVAL_CATALOG_SEARCH_DEFAULT_LIMIT` | `5` | `1..50` |
| `shoplab.retrieval.catalog.max-retries` | `SHOPLAB_RETRIEVAL_CATALOG_MAX_RETRIES` | `2` | `0..5` |

> Se mantiene `SHOPLAB_RETRIEVAL_EMBEDDING_MODEL_NAME` (`bge-m3` por defecto) como única fuente de verdad del modelo activo de embeddings para conocimiento y catálogo (ADR-0017).

---

## 2. Cambios por entorno

### Local (`shoplab-helpdesk/infra/docker-compose.yml`)

- Añadir `SHOPLAB_RETRIEVAL_CATALOG_BASE_URL: http://catalog-service:8080` al bloque `environment` de `retrieval-service` (permitiendo sobrescritura opcional por `.env`).
- Añadir dependencia condicional o mantener orden seguro de arranque cuando se sincronicen datos (`catalog-service` no bloquea el arranque de `retrieval-service` para búsquedas de políticas/FAQs, por lo que no debe impedir su `healthy` si `catalog-service` tarda).

### Clúster `dev` (`shoplab-infra/apps/retrieval-service/`)

- Añadir `SHOPLAB_RETRIEVAL_CATALOG_BASE_URL: http://catalog-service:8080` en el ConfigMap de `retrieval-service`.
- Actualizar la `NetworkPolicy` de salida (*egress*) de `retrieval-service` para permitir tráfico TCP hacia el puerto `8080` de `catalog-service` (la política de entrada de `catalog-service` creada en LAB-113 ya autoriza tráfico desde `retrieval-service`).

### Sin cambios requeridos

- **`shoplab-gateway`**: Ya enruta `/api/knowledge/**` hacia `http://retrieval-service:8080`; no requiere cambios de código ni configuración.
- **`shoplab-ingest`**: No calcula embeddings ni interactúa con `catalog-service`; sin cambios.
- **`shoplab-catalog-service`**: Ya expone `GET /api/catalog/products` paginado determinísticamente (LAB-113); sin cambios.
