# Contrato: API HTTP de `retrieval-service` (LAB-34)

Fuente normativa: `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml`. Todos los endpoints nuevos viven bajo `/api/knowledge/**` para reutilizar el enrutamiento existente de `shoplab-gateway` sin modificar el gateway.

---

## 1. Nuevas operaciones expuestas

| Método y Ruta | Descripción | Parámetros | Éxito | Errores Tipados |
|---|---|---|---|---|
| `GET /api/knowledge/products/search` | Búsqueda semántica de productos en lenguaje natural | `query` (string, req), `limit` (int, opt, default config `5`, rango `1..50`) | `200 OK` `ProductSearchResponse` | `422 SLHD_RETR_00009`<br/>`429 SLHD_RETR_00010`<br/>`502 SLHD_RETR_00007 / SLHD_RETR_00008`<br/>`503 SLHD_RETR_00006 / SLHD_DBAS_00001` |
| `POST /api/knowledge/catalog/sync` | Dispara de forma asíncrona la indexación/sincronización del catálogo | `force` (boolean, opt, default `false`), `maxProducts` (int, opt, `>= 1`) | `202 Accepted` `CatalogSyncStatusResponse` | `409 SLHD_RETR_00012`<br/>`422 SLHD_RETR_00013`<br/>`503 SLHD_DBAS_00001` |
| `GET /api/knowledge/catalog/sync/status` | Consulta el estado y contadores de la última sincronización de catálogo | ninguno | `200 OK` `CatalogSyncStatusResponse` | `503 SLHD_DBAS_00001` |

---

## 2. Modelos de Respuesta JSON

### `ProductSearchResponse` (`GET /api/knowledge/products/search`)

```json
{
  "model": "bge-m3",
  "results": [
    {
      "productId": "1e9e8ef04dbcff4541ed26657ea517e5",
      "content": "Categoría: Calzado y moda (zapatos, zapatillas, botas, calzado urbano, deportivo y para exterior o lluvia) | fashion shoes | fashion calcados. Precio de referencia: 129.90 BRL. Disponibilidad: en stock (42 unidades).",
      "score": 0.7842,
      "category": "fashion_calcados",
      "categoryEn": "fashion_shoes",
      "referencePrice": 129.90,
      "stock": 42,
      "inStock": true
    }
  ]
}
```

- Cuando no existen chunks de producto elegibles para el modelo configurado, devuelve `200 OK` con `"results": []`.
- `query` vacía o solo con espacios, o `limit` fuera de `1..50`, devuelve `422 Unprocessable Entity` (`SLHD_RETR_00009`) sin invocar el modelo de embeddings.

### `CatalogSyncStatusResponse` (`POST /api/knowledge/catalog/sync` y `GET /api/knowledge/catalog/sync/status`)

```json
{
  "runId": "b8c8e2d0-8c4f-4a7b-9b7a-9b1c2d3e4f50",
  "status": "RUNNING",
  "embeddingModel": "bge-m3",
  "forceReindex": false,
  "maxProducts": null,
  "productsRead": 4000,
  "indexedCount": 3200,
  "unchangedCount": 800,
  "deletedCount": 0,
  "failedCount": 0,
  "errorCode": null,
  "errorDetail": null,
  "startedAt": "2026-12-01T15:10:00Z",
  "finishedAt": null
}
```

- Si nunca se ha ejecutado una sincronización, `GET /api/knowledge/catalog/sync/status` responde `200 OK` con `status: "IDLE"`, `runId: null` y todos los contadores en `0`.

---

## 3. Compatibilidad hacia atrás (sin cambios disruptivos)

| Endpoint existente | Consumidores | Comportamiento garantizado en LAB-34 |
|---|---|---|
| `GET /api/knowledge/search` | `chat-service`, `shoplab-eval` (F2) | Contrato JSON idéntico; consulta únicamente chunks `source_type = 'KNOWLEDGE'` usando `chunk_knowledge_embedding_hnsw_idx`. |
| `GET /api/documents` | `shoplab-frontend` (LAB-25) | Contrato JSON idéntico; lista únicamente filas `source_type = 'KNOWLEDGE'` (no incluye `catalog:olist` ni los 32.951 productos). |
| `POST /api/documents` | `shoplab-frontend` (LAB-25) | Contrato y comportamiento intactos; usa el arriendo `'embeddings'`, independiente del arriendo `'catalog'`. |

---

## 4. Códigos de Error Tipados (`{code, message, detail}`)

Mantiene paridad de formato con LAB-129 (sin envoltorio `ResponseDto`) y propaga `X-Request-Id`:

| Código | HTTP Status | Uso | Estado en LAB-34 |
|---|---|---|---|
| `SLHD_RETR_00006` | `503 Service Unavailable` | El modelo/gateway de embeddings no está disponible | Reutilizado |
| `SLHD_RETR_00007` | `502 Bad Gateway` | Fallo del modelo/gateway de embeddings | Reutilizado |
| `SLHD_RETR_00008` | `502 Bad Gateway` | Dimensión del embedding devuelta distinta a `1024` | Reutilizado |
| `SLHD_RETR_00009` | `422 Unprocessable Content` | `query` vacía/en blanco o `limit` fuera de rango (`1..50`) en búsqueda | Reutilizado |
| `SLHD_RETR_00010` | `429 Too Many Requests` | Límite de tasa/presupuesto excedido en LiteLLM / embeddings | Reutilizado |
| `SLHD_RETR_00011` | `502 Bad Gateway` | Fallo HTTP, timeout o payload inválido al consultar `catalog-service` | Nuevo |
| `SLHD_RETR_00012` | `409 Conflict` | Ya existe una sincronización de catálogo en curso (`indexing_lock` `'catalog'`) | Nuevo |
| `SLHD_RETR_00013` | `422 Unprocessable Content` | Parámetros inválidos en sincronización de catálogo (`maxProducts < 1`) | Nuevo |
| `SLHD_DBAS_00001` | `503 Service Unavailable` | Base de datos PostgreSQL de `retrieval` no disponible | Reutilizado |

---

## 5. Verificación de contrato

- Productor: añadir contratos Spring Cloud Contract en `shoplab-retrieval-service/src/test/resources/contracts/retrieval/` para `GET /api/knowledge/products/search`, `POST /api/knowledge/catalog/sync` y `GET /api/knowledge/catalog/sync/status` (éxito y error `422`/`409`).
- Publicación de stubs: `com.shoplab:shoplab-retrieval-service:<versión>:stubs`.
