# Quickstart & Verification Guide: LAB-34

Guía paso a paso para ejecutar las pruebas deterministas en CI/local y validar de extremo a extremo la indexación y búsqueda semántica de productos de Olist con `bge-m3`.

---

## 1. Pruebas deterministas en `shoplab-retrieval-service` (sin Ollama ni CSV real)

Desde el repositorio hermano `../shoplab-retrieval-service`:

```bash
./mvnw -s .mvn/ci-settings.xml clean verify
```

Verifica:
- Compilación, Checkstyle, PMD y reglas ArchUnit / BlockHound.
- Pruebas unitarias (`SyncCatalogUseCaseTests`, `SearchProductsUseCaseTests`, `CatalogTextFormatterTests`).
- Pruebas de integración en PostgreSQL real (`pgvector/pgvector:0.8.7-pg16` con Testcontainers): migración `V6`, índices HNSW parciales, `hnsw.iterative_scan`, WireMock simulando `GET /api/catalog/products` y `DeterministicEmbeddingPort`.
- Pruebas de contrato Spring Cloud Contract (productor) y cobertura JaCoCo ≥ 80 %.

---

## 2. Levantar el entorno local completo con datos de Olist

Desde la raíz de `shoplab-helpdesk`:

```bash
cp infra/.env.example infra/.env
make up-all
```

Verifica que `catalog-service` tenga los 32.951 productos de Olist cargados (si aún no se han migrado, sigue LAB-113):

```bash
./scripts/migrate-catalog.sh
curl -fsS "http://localhost:8080/api/catalog/products?size=1" | jq '.totalElements'
# Esperado: 32951
```

---

## 3. Smoke test de indexación acotada (`maxProducts=200`)

Dispara una sincronización rápida de los primeros 200 productos a través del gateway:

```bash
curl -fsS -X POST "http://localhost:8080/api/knowledge/catalog/sync?maxProducts=200" | jq .
```

Consulta el progreso hasta alcanzar `status: "COMPLETED"`:

```bash
curl -fsS "http://localhost:8080/api/knowledge/catalog/sync/status" | jq .
```

---

## 4. Indexación completa del catálogo (32.951 productos)

```bash
curl -fsS -X POST "http://localhost:8080/api/knowledge/catalog/sync" | jq .
```

Monitorea el estado hasta finalizar:

```bash
curl -fsS "http://localhost:8080/api/knowledge/catalog/sync/status" | jq .
# Esperado al terminar:
# status: "COMPLETED", productsRead: 32951, indexedCount: 32951 (o delta), failedCount: 0
```

---

## 5. Validar criterio de aceptación: `"zapatillas para lluvia"`

```bash
curl -fsS "http://localhost:8080/api/knowledge/products/search?query=zapatillas+para+lluvia&limit=5" | jq .
```

Comprueba:
- `model` coincide con `bge-m3`.
- `results` contiene hasta 5 productos relevantes (calzado / categorías afines) ordenados por `score` descendente.
- Cada resultado incluye `productId`, `category`, `categoryEn`, `referencePrice`, `stock` e `inStock`.

---

## 6. Verificar idempotencia en segunda ejecución

```bash
curl -fsS -X POST "http://localhost:8080/api/knowledge/catalog/sync" | jq .
# Esperar hasta COMPLETED y verificar:
curl -fsS "http://localhost:8080/api/knowledge/catalog/sync/status" | jq .
# Esperado: productsRead: 32951, indexedCount: 0, unchangedCount: 32951, deletedCount: 0, failedCount: 0
```

---

## 7. Verificar aislamiento con políticas/FAQs y no regresión F2

1. **Listado administrativo de documentos (`GET /api/documents`)**:
   ```bash
   curl -fsS "http://localhost:8080/api/documents" | jq 'length'
   # Esperado: ~24 documentos de conocimiento, nunca 32.951 productos
   ```
2. **Búsqueda de conocimiento (`GET /api/knowledge/search`)**:
   ```bash
   curl -fsS "http://localhost:8080/api/knowledge/search?query=plazo+de+devolucion&limit=5" | jq '.results[].source'
   # Esperado: solo archivos de políticas/FAQs, cero productos
   ```
3. **Evaluación automática de retrieval (baseline F2)**:
   Desde `../shoplab-eval`:
   ```bash
   uv run python -m shoplab_eval retrieval
   ```
   Confirmar que las métricas de recuperación sobre el dataset golden se mantienen sin degradación respecto al baseline de F2.
