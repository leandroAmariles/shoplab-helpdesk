# Quickstart y Validación: LAB-36 Filtros por metadatos según la intención

Guía reproducible para validar las puertas deterministas en CI y el flujo extremo a extremo en local (`shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-chat-service`, `shoplab-helpdesk` y `shoplab-eval`).

---

## 1. Validación determinista en CI (sin Ollama ni catálogo completo)

Ejecutar en orden desde los repositorios hermanos (`../`):

```bash
# 1. Contratos OpenAPI y clientes generados
cd ../shoplab-contracts
./mvnw test

# 2. retrieval-service (Testcontainers pgvector V7, filtros, SLHD_RETR_00014, contratos productor, JaCoCo >= 80 %)
cd ../shoplab-retrieval-service
./mvnw verify

# 3. chat-service (clasificador, enrutado POLICY/PRODUCT/ORDER, relajación, consumidor SCC, WireMock, JaCoCo >= 80 %)
cd ../shoplab-chat-service
./mvnw verify
```

Criterio de aceptación:
- `0` violaciones de Checkstyle, PMD, ArchUnit y BlockHound.
- Cobertura de líneas JaCoCo `>= 80 %` en ambos servicios.
- Contratos Spring Cloud Contract productor (`retrieval-service`) y consumidor (`chat-service`) en verde.

---

## 2. Levantar el entorno local multi-repo y verificar datos base

Con el catálogo de Olist sincronizado (LAB-34) y el corpus de políticas/FAQs indexado (LAB-25):

```bash
cd shoplab-helpdesk
docker compose -f infra/docker-compose.yml up -d --wait
# Opcional para inspeccionar métricas y trazas:
# docker compose -f infra/docker-compose.yml --profile observability --profile llmops up -d --wait
```

Comprobar salud:

```bash
curl -s http://localhost:8080/actuator/health
curl -s http://localhost:8082/actuator/health
curl -s http://localhost:8083/actuator/health
```

---

## 3. Verificación directa del `VectorStore` filtrado en `retrieval-service`

### 3.1. Búsqueda de conocimiento filtrada por `topic` y `documentType`

```bash
curl -s "http://localhost:8080/api/knowledge/search?query=plazo%20para%20devolver&sourceType=KNOWLEDGE&topics=returns&documentType=policy&limit=4"
```

Esperado: `200 OK`, únicamente chunks `source_type = "knowledge"` con `topic = "returns"` y `type = "policy"`, cero chunks de producto.

### 3.2. Búsqueda de catálogo filtrada por precio y disponibilidad

```bash
curl -s "http://localhost:8080/api/knowledge/search?query=reloj%20deportivo&sourceType=PRODUCT&maxPrice=200&inStock=true&limit=5"
curl -s "http://localhost:8080/api/knowledge/products/search?query=zapatillas%20para%20lluvia&inStock=true&limit=5"
```

Esperado: `200 OK`, únicamente chunks `source_type = "product"` con `reference_price <= 200` (y no nulo) e `in_stock = true`.

### 3.3. Validación de lista blanca (`422`) y resultado vacío (`200`)

```bash
# Rango de precios invertido -> 422 SLHD_RETR_00014
curl -i "http://localhost:8080/api/knowledge/search?query=reloj&sourceType=PRODUCT&minPrice=300&maxPrice=100"

# Tema fuera de lista blanca -> 422 SLHD_RETR_00014
curl -i "http://localhost:8080/api/knowledge/search?query=envio&sourceType=KNOWLEDGE&topics=unknown_topic"

# Filtro incompatible entre orígenes -> 422 SLHD_RETR_00014
curl -i "http://localhost:8080/api/knowledge/search?query=reloj&sourceType=PRODUCT&topics=returns"

# Filtro válido sin coincidencias -> 200 OK con results: []
curl -s "http://localhost:8080/api/knowledge/search?query=reloj&sourceType=PRODUCT&maxPrice=0.01"
```

---

## 4. Verificación E2E del chat por intención (`POST /api/chat` SSE)

> En Windows usar `curl.exe` con archivos JSON en UTF-8 (`--data-binary @payload.json`).

### 4.1. Intención `POLICY`

```bash
curl -N -X POST http://localhost:8080/api/chat \
  -H "Content-Type: application/json" -H "Accept: text/event-stream" \
  -d '{"message":"¿Cuántos días tengo para devolver un producto?"}'
```

Esperado: `event: sources` con documentos de devoluciones, `event: token` con citas `[n]` y `event: done`.

### 4.2. Intención `PRODUCT`

```bash
curl -N -X POST http://localhost:8080/api/chat \
  -H "Content-Type: application/json" -H "Accept: text/event-stream" \
  -d '{"message":"Busco zapatillas para lluvia por menos de 200 en stock"}'
```

Esperado: `event: sources` con entradas del catálogo Olist (`Calzado y moda ...`), cero políticas mezcladas, `event: token` y `event: done`.

### 4.3. Intención `ORDER` (políticas operativas antes de F4)

```bash
curl -N -X POST http://localhost:8080/api/chat \
  -H "Content-Type: application/json" -H "Accept: text/event-stream" \
  -d '{"message":"¿Cómo puedo rastrear mi pedido?"}'
```

Esperado: `event: sources` con documentos de seguimiento/envíos (`KNOWLEDGE`), cero productos del catálogo y sin inventar estados de pedido.

### 4.4. Precedencia `SmallTalk`, multi-turno e interruptor

1. Enviar `{"message":"hola"}`: responde cortesía sin llamar a `retrieval-service` (`shoplab_chat_turns_total{kind="small_talk"}`).
2. En la misma `conversationId`: turno 1 `"¿cuál es el plazo de devolución?"` (`POLICY`) → turno 2 `"busco una mochila para portátil"` (`PRODUCT`), comprobando que el turno 2 recupera productos y no políticas.
3. Arrancar `chat-service` con `SHOPLAB_CHAT_INTENT_ROUTING_ENABLED=false` y comprobar que vuelve exactamente al flujo previo a LAB-36.

---

## 5. Observabilidad y no regresión F2 (`shoplab-eval`)

### 5.1. Métricas Prometheus y trazas Langfuse

```bash
curl -s http://localhost:8083/actuator/prometheus | grep -E "shoplab_chat_intent_"
curl -s http://localhost:8082/actuator/prometheus | grep -E "retrieval_search_filter"
```

Con `--profile llmops` y `SHOPLAB_CHAT_TRACING_ENABLED=true`, abrir `http://localhost:3001` y comprobar en la traza `chat-turn` los metadatos `intent`, `intent_confidence`, `intent_classifier`, `intent_fallback` y en `retrieval` los atributos `filter_source_type`, `filter_applied` y `filter_relaxed`.

### 5.2. No regresión de F2

```bash
cd ../shoplab-eval
uv run python -m shoplab_eval retrieval --out results/lab36-retrieval
uv run python -m shoplab_eval quality --out results/lab36-quality
```

Comparar contra el baseline previo a LAB-36: `0` degradación en las métricas de recuperación y calidad de políticas/FAQs.
