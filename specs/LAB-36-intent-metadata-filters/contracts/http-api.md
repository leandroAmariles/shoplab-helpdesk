# Contrato: API HTTP de `retrieval-service` y compatibilidad SSE (LAB-36)

Fuente normativa del contrato HTTP entre servicios: `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml`. Todos los endpoints siguen bajo `/api/knowledge/**` para reutilizar `shoplab-gateway` sin cambios.

---

## 1. Ampliación de `GET /api/knowledge/search`

Mantiene compatibilidad del 100 % cuando se invoca solo con `query` y `limit` (`shoplab-eval` F2 y consumidores existentes).

### Parámetros de consulta

| Parámetro | Tipo | Obligatorio | Por defecto | Reglas / Lista blanca |
|---|---|---|---|---|
| `query` | `string` | Sí | — | No vacío/en blanco (regla existente `SLHD_RETR_00009`) |
| `limit` | `integer` | No | Config (`5`) | Rango `1..50` (regla existente `SLHD_RETR_00009`) |
| `sourceType` | `string` | No | `KNOWLEDGE` | `KNOWLEDGE` \| `PRODUCT` |
| `topics` | `array[string]` | No | vacío | Solo si `sourceType=KNOWLEDGE`; valores en `{shipping, returns, warranty, payments, privacy}` |
| `documentType` | `string` | No | `null` | Solo si `sourceType=KNOWLEDGE`; valores en `{policy, faq}` |
| `category` | `string` | No | `null` | Solo si `sourceType=PRODUCT`; 1..100 chars `[a-zA-Z0-9_\- ]` |
| `minPrice` | `number` | No | `null` | Solo si `sourceType=PRODUCT`; `>= 0` y `<= maxPrice` |
| `maxPrice` | `number` | No | `null` | Solo si `sourceType=PRODUCT`; `>= 0` y `>= minPrice` |
| `inStock` | `boolean` | No | `null` | Solo si `sourceType=PRODUCT` |

### Respuesta `200 OK`

#### Caso A: `sourceType=KNOWLEDGE` (o por defecto, sin `sourceType`)

```json
{
  "model": "bge-m3",
  "results": [
    {
      "documentId": "9c3d2a1b-1111-4444-8888-1234567890ab",
      "source": "returns-01-return-policy.md",
      "title": "Política de devoluciones",
      "section": "Plazos",
      "chunkIndex": 2,
      "content": "Dispones de 30 días naturales desde la entrega para solicitar una devolución...",
      "score": 0.8412,
      "metadata": {
        "source_type": "knowledge",
        "topic": "returns",
        "type": "policy",
        "language": "es",
        "section": "Plazos"
      }
    }
  ]
}
```

#### Caso B: `sourceType=PRODUCT` (consumido por `chat-service` para intención `PRODUCT`)

```json
{
  "model": "bge-m3",
  "results": [
    {
      "documentId": "a1111111-2222-4444-8888-999999999999",
      "source": "catalog:olist",
      "title": "Calzado y moda (fashion shoes)",
      "section": "Ref. 1e9e8ef0 · R$ 129,90 · En stock (42)",
      "chunkIndex": 1042,
      "content": "Categoría: Calzado y moda (zapatos, zapatillas, botas, calzado urbano, deportivo y para exterior o lluvia) | fashion shoes | fashion calcados. Precio de referencia: 129.90 BRL. Disponibilidad: en stock (42 unidades).",
      "score": 0.7842,
      "metadata": {
        "source_type": "product",
        "product_id": "1e9e8ef04dbcff4541ed26657ea517e5",
        "category": "fashion_calcados",
        "category_en": "fashion_shoes",
        "reference_price": 129.90,
        "stock": 42,
        "in_stock": true
      }
    }
  ]
}
```

- Cuando una combinación válida de filtros no tiene coincidencias, devuelve `200 OK` con `"results": []`.

---

## 2. Ampliación de `GET /api/knowledge/products/search`

Mantiene compatibilidad con LAB-34 (`query`, `limit`) y añade opcionalmente los mismos filtros de producto:

| Parámetro | Tipo | Obligatorio | Reglas |
|---|---|---|---|
| `query` | `string` | Sí | No vacío (`SLHD_RETR_00009`) |
| `limit` | `integer` | No | `1..50`, default configurado `5` (`SLHD_RETR_00009`) |
| `category` | `string` | No | 1..100 chars `[a-zA-Z0-9_\- ]` (`SLHD_RETR_00014`) |
| `minPrice` | `number` | No | `>= 0` y `<= maxPrice` (`SLHD_RETR_00014`) |
| `maxPrice` | `number` | No | `>= 0` (`SLHD_RETR_00014`) |
| `inStock` | `boolean` | No | `true` \| `false` |

La respuesta `200 OK` conserva el esquema `ProductSearchResponse` de LAB-34 (`{model, results[{productId, content, score, category, categoryEn, referencePrice, stock, inStock}]}`).

---

## 3. Catálogo de errores tipados (`{code, message, detail}`)

Propagando siempre `X-Request-Id` y mapeados exclusivamente en `GlobalExceptionHandler`:

| Código | HTTP Status | Cuándo ocurre | Estado en LAB-36 |
|---|---|---|---|
| `SLHD_RETR_00009` | `422 Unprocessable Content` | `query` vacía/larga o `limit` fuera de `1..50` | Existente |
| `SLHD_RETR_00014` | `422 Unprocessable Content` | `sourceType` inválido, `topic`/`documentType` fuera de lista blanca, `minPrice`/`maxPrice` negativos o invertidos, `category` inválida o filtros incompatibles con `sourceType` | **Nuevo** |
| `SLHD_RETR_00010` | `429 Too Many Requests` | Límite de tasa/presupuesto excedido en LiteLLM | Existente |
| `SLHD_RETR_00007` | `502 Bad Gateway` | Error del gateway/modelo de embeddings | Existente |
| `SLHD_RETR_00008` | `502 Bad Gateway` | Dimensión distinta de `1024` | Existente |
| `SLHD_RETR_00006` | `503 Service Unavailable` | Servicio de embeddings no disponible | Existente |
| `SLHD_DBAS_00001` | `503 Service Unavailable` | PostgreSQL de `retrieval` no disponible | Existente |

---

## 4. Compatibilidad SSE de `POST /api/chat` (`shoplab-chat-service`)

`POST /api/chat` **no cambia** su petición ni los tipos de evento SSE (`sources`, `token`, `done`, `error`):

- Cuando `intent = POLICY` o `ORDER`: `sources` conserva exactamente `number`, `title` (título del documento), `section` (encabezado) y `text` (contenido del chunk).
- Cuando `intent = PRODUCT`: cada producto recuperado se entrega dentro del mismo evento `sources` con:
  - `title`: nombre legible de categoría/producto (p. ej. `"Calzado y moda (fashion shoes)"`).
  - `section`: resumen compacto `"Ref. <primeros 8 chars productId> · R$ <precio> · En stock (N)"` (o `"Precio no disponible"` / `"Agotado"`).
  - `text`: texto descriptivo del chunk indexado.
- De este modo, `shoplab-frontend` pinta los botones `[1]`, `[2]` y el diálogo de «Fuentes» sin ningún cambio en Angular.

---

## 5. Contratos Spring Cloud Contract (Productor → Consumidor)

- **Productor (`shoplab-retrieval-service/src/test/resources/contracts/retrieval/`)**:
  - `shouldReturnFilteredKnowledgeChunks.yml` (`GET /api/knowledge/search?query=...&sourceType=KNOWLEDGE&topics=returns&documentType=policy` → `200`)
  - `shouldReturnFilteredProductChunks.yml` (`GET /api/knowledge/search?query=...&sourceType=PRODUCT&maxPrice=200&inStock=true` → `200`)
  - `shouldReturnEmptyListWhenFilterMatchesNothing.yml` (`200` con `"results": []`)
  - `shouldRejectInvalidMetadataFilter.yml` (`422` con `"code": "SLHD_RETR_00014"`)
  - `shouldReturnFilteredCatalogProducts.yml` (`GET /api/knowledge/products/search?...` → `200`)
- **Consumidor (`shoplab-chat-service`)**:
  - `RetrievalFilterContractConsumerTests`: verifica contra los stubs publicados `com.shoplab:shoplab-retrieval-service:<versión>:stubs` la serialización de parámetros de filtro, la deserialización de resultados `KNOWLEDGE` y `PRODUCT`, la lista vacía `200` y el manejo de `422 SLHD_RETR_00014`.
