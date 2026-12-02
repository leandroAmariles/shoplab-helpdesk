# Contrato HTTP: búsqueda híbrida (LAB-35)

Extensión **aditiva y retrocompatible** de `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml`. No hay endpoints
nuevos, ni cambios en `shoplab-gateway` o `shoplab-frontend`. La verificación de compatibilidad
(`scripts/check-openapi-compatibility.sh`) debe pasar sin marcar cambios incompatibles.

Aplica a:

- `GET /api/knowledge/search` (`operationId: searchKnowledge`)
- `GET /api/knowledge/products/search` (`operationId: searchProducts`)

---

## 1. Parámetro de petición nuevo

| Parámetro | Tipo | Obligatorio | Valores | Defecto |
|---|---|---|---|---|
| `searchMode` | `string` (enum) | no | `VECTOR`, `HYBRID` | `VECTOR` |

- Sin el parámetro, o con `VECTOR`, el comportamiento y la respuesta son **idénticos** a los previos a LAB-35 (SC-004).
- Un valor distinto de `VECTOR`/`HYBRID` (incluida otra capitalización) → `422 SLHD_RETR_00015`, sin invocar el modelo de
  embeddings.
- Se combina con los filtros de LAB-36 (`sourceType`, `topics`, `documentType`, `category`, `minPrice`, `maxPrice`,
  `inStock`); ambas ramas aplican exactamente los mismos.
- `limit` conserva su rango (1..50); el número de candidatos por rama es interno y configurable.

---

## 2. Campos de respuesta nuevos (solo cuando `searchMode = HYBRID`)

En modo `VECTOR` estos campos **no aparecen** (la respuesta es la actual byte a byte).

### Respuesta (`KnowledgeSearchResponse`, `ProductSearchResponse`)

| Campo | Tipo | Descripción |
|---|---|---|
| `mode` | `string` | `HYBRID` |
| `degraded` | `boolean` | `true` si una rama no estuvo disponible y el resultado procede de una sola |
| `degradationReason` | `string` \| ausente | `EMBEDDING_TIMEOUT`, `EMBEDDING_FAILURE`, `EMBEDDING_BUDGET`, `LEXICAL_TIMEOUT`, `LEXICAL_FAILURE`; solo si `degraded` |
| `vectorCandidates` | `integer` | candidatos devueltos por la rama vectorial antes de fusionar |
| `lexicalCandidates` | `integer` | candidatos devueltos por la rama léxica antes de fusionar |

### Hit (`KnowledgeSearchHitResponse`, `ProductSearchHitResponse`)

| Campo | Tipo | Descripción |
|---|---|---|
| `fusedScore` | `number` (double) | puntuación de Reciprocal Rank Fusion; solo sirve para ordenar, **no es comparable con `score`** |
| `branches` | `array<string>` | ramas que lo aportaron: `["VECTOR"]`, `["LEXICAL"]` o `["VECTOR","LEXICAL"]` |

`score` **conserva su significado y su condición de obligatorio**: similitud de coseno con la consulta, también para los
chunks recuperados solo por la rama léxica. Excepción: con `degraded = true` y `degradationReason = EMBEDDING_*` no existe
vector de consulta y `score` vale `0.0`; el consumidor debe consultar `degraded` antes de interpretar `score`.

El orden de `results` es el de `fusedScore` descendente con el desempate de `research.md` D-5; la lista tiene como máximo
`limit` chunks únicos.

---

## 3. Ejemplo (política, modo híbrido)

```http
GET /api/knowledge/search?query=¿aceptan pago con boleto?&limit=3&searchMode=HYBRID&sourceType=KNOWLEDGE&topics=payments
X-Request-Id: 7c1f9b3e-0000-0000-0000-000000000001
```

```json
{
  "model": "bge-m3",
  "mode": "HYBRID",
  "degraded": false,
  "vectorCandidates": 12,
  "lexicalCandidates": 4,
  "results": [
    {
      "source": "payments-03-boleto-and-vouchers.md",
      "title": "Boleto y vouchers",
      "section": "Boleto bancário",
      "position": 2,
      "score": 0.7412,
      "fusedScore": 0.03252,
      "branches": ["VECTOR", "LEXICAL"],
      "text": "..."
    }
  ]
}
```

Los valores del ejemplo son ilustrativos; los reales dependen del corpus indexado.

---

## 4. Respuestas de error (sin cambios salvo el código nuevo)

| HTTP | Código | Cuándo |
|---|---|---|
| `422` | `SLHD_RETR_00009` | consulta ausente o en blanco, o `limit` fuera de rango |
| `422` | `SLHD_RETR_00014` | filtros de metadatos inválidos (LAB-36) |
| `422` | **`SLHD_RETR_00015`** | `searchMode` desconocido (nuevo) |
| `429` / `502` / `503` | `SLHD_RETR_00010` / `00006` / `00007` | fallo del modelo de embeddings **solo si no hay rama léxica utilizable**; si la hay, se degrada a `200` |
| `502` | `SLHD_RETR_00008` | dimensión de vector incorrecta: nunca se degrada |
| `503` | `SLHD_DBAS_00001` | base de datos no disponible |

Una combinación válida sin coincidencias responde `200 OK` con `results: []` (nunca `500`). Todas las respuestas de error
son `ApiErrorResponse` con `X-Request-Id`/`traceparent`, mapeadas únicamente por `GlobalExceptionHandler`.

---

## 5. Contratos Spring Cloud Contract

Productor (`shoplab-retrieval-service/src/test/resources/contracts/retrieval/`), nuevos:

| Contrato | Verifica |
|---|---|
| `shouldReturnHybridKnowledgeResults.yml` | `searchMode=HYBRID` devuelve `mode`, `fusedScore`, `branches` y `score` obligatorio |
| `shouldReturnHybridProductResults.yml` | ídem para `/api/knowledge/products/search` con filtros |
| `shouldReturnDegradedHybridResults.yml` | `degraded=true` y `degradationReason` con el modelo de embeddings caído |
| `shouldRejectUnknownSearchModeWith422.yml` | `SLHD_RETR_00015` |

Los contratos existentes (sin `searchMode`) deben seguir pasando **sin modificarse**: es la prueba ejecutable de SC-004.
Consumidor (`shoplab-chat-service`): `HttpKnowledgeSearchClient` se verifica contra los stubs generados, incluida la lectura
de `degraded`.

---

## 6. Consumidores

| Consumidor | Uso |
|---|---|
| `shoplab-chat-service` | envía `searchMode=HYBRID` solo si `shoplab.chat.rag.search-mode=HYBRID`; aplica los umbrales sobre `score` |
| `shoplab-eval` | `--search-mode hybrid` en `retrieval`; lee `source` y `score` como hasta ahora (`quality` usa el modo del chat) |
| Pantalla de administración (`shoplab-frontend`) | no cambia; no envía `searchMode` |
