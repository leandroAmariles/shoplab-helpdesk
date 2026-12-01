# Requirements Checklist: LAB-34 Búsqueda de productos en lenguaje natural

Checklist de verificación de requerimientos y criterios de aceptación para la especificación LAB-34.

## Criterios de Aceptación de Jira

- [ ] **CA-1: Indexación del catálogo de Olist desde la API de `catalog-service`**
  - [ ] `retrieval-service` lee productos exclusivamente por HTTP mediante `GET /api/catalog/products` (`catalog-service`, LAB-113) siguiendo el contrato en `shoplab-contracts`.
  - [ ] Cero conexiones, credenciales o consultas SQL desde `retrieval-service` hacia el esquema o base de datos `catalog` (ADR-0015, ADR-0031).
  - [ ] Paginación determinista hasta recorrer el catálogo completo (32.951 productos) sin saltos ni duplicados.
  - [ ] Cada producto genera un chunk con texto descriptivo normalizado, vector de 1024 dimensiones (`bge-m3`) y `embedding_model` (ADR-0017).
  - [ ] Metadatos JSONB persistidos por chunk (`source_type`, `product_id`, `category`, `category_en`, `reference_price`, `stock`, `in_stock`).
  - [ ] Sincronización idempotente, protegida con arriendo de exclusión mutua (`indexing_lock`) y sin purgar el índice ante fallos parciales.

- [ ] **CA-2: Búsqueda de productos en lenguaje natural**
  - [ ] La consulta `"zapatillas para lluvia"` devuelve productos relevantes ordenados por similitud semántica descendente.
  - [ ] Consultas en español recuperan categorías equivalentes del catálogo Olist (originalmente en portugués/inglés).
  - [ ] Cada resultado incluye `product_id`, contenido del chunk, puntuación de similitud y metadatos (`category`, `category_en`, `reference_price`, `stock`, `in_stock`).
  - [ ] La búsqueda solo compara chunks de origen producto con `embedding IS NOT NULL` y `embedding_model` igual al modelo configurado.
  - [ ] Consultas vacías o parámetros inválidos se rechazan con error tipado `422` sin llamar al modelo; catálogo vacío devuelve `200 OK` con lista vacía.

## Aislamiento y No Regresión (Constitución V, LAB-25 y LAB-36)

- [ ] **Aislamiento de conocimiento (F2)**: `GET /api/knowledge/search` sigue devolviendo solo políticas/FAQs por defecto y no degrada las métricas RAG del baseline de F2 (`shoplab-eval`).
- [ ] **Aislamiento administrativo (LAB-25)**: `GET /api/documents` no se inunda con los 32.951 productos individuales.
- [ ] **Preparación para filtros (LAB-36)**: Metadatos JSONB de producto indexados con índice GIN (`chunk_metadata_gin_idx`) listos para filtrar por intención sin reindexar.

## Principios Arquitectónicos y Calidad (Constitución II, III, IV, VI)

- [ ] **Arquitectura hexagonal**: Casos de uso puros en dominio/aplicación; cliente HTTP de `catalog-service`, `EmbeddingPort` y repositorio detrás de puertos e interfaces explícitas.
- [ ] **Identificadores y errores tipados**: Identificadores en inglés; excepciones tipadas (`BusinessException` / `TechnicalException`, `SLHD_RETR_*`) mapeadas únicamente en `GlobalExceptionHandler` con `X-Request-Id`.
- [ ] **Contratos OpenAPI**: Endpoints nuevos o ampliados de `retrieval-service` reflejados y verificados en `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml`.
- [ ] **Pruebas deterministas y cobertura**: Unitarias, integración (Testcontainers + WireMock) y contrato sin requerir Ollama real en CI; cobertura JaCoCo ≥ 80 % y cero violaciones Checkstyle/PMD.
- [ ] **Observabilidad**: Métricas Prometheus y logs estructurados sin exponer secretos ni payloads masivos.
