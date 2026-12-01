# Requirements Checklist: LAB-36 Filtros por metadatos según la intención

Checklist de verificación de requerimientos y criterios de aceptación para la especificación LAB-36.

## Criterios de Aceptación de Jira

- [ ] **CA-1: Clasificador de intención (`POLICY`, `PRODUCT`, `ORDER`)**
  - [ ] El dominio de `chat-service` define las tres intenciones de recuperación (`POLICY`, `PRODUCT`, `ORDER`) detrás de un puerto explícito (`IntentClassifierPort`) desacoplado de la implementación concreta para facilitar su reemplazo por `ml-service` en `LAB-121`.
  - [ ] La vía de cortesía acotada (`SmallTalk`, LAB-114) se evalúa antes que el clasificador de intención; las cortesías puras no invocan clasificación ni búsqueda y los mensajes mixtos sí se clasifican.
  - [ ] El clasificador extrae de forma determinista pistas opcionales de filtro estructurado (`topic`, `documentType`, `category`, `minPrice`, `maxPrice`, `inStock`) cuando están explícitas en el mensaje.
  - [ ] Ante ambigüedad, baja confianza o fallo del clasificador, el flujo aplica un respaldo controlado hacia la ruta `KNOWLEDGE` por defecto sin devolver `500`.

- [ ] **CA-2: Aplicación de filtros por metadatos en el `VectorStore`**
  - [ ] `retrieval-service` aplica filtros por `sourceType` (`KNOWLEDGE` | `PRODUCT`) y metadatos JSONB (`topics`, `documentType` para conocimiento; `category`, `minPrice`, `maxPrice`, `inStock` para productos) directamente en la consulta vectorial.
  - [ ] Las búsquedas filtradas activan `hnsw.iterative_scan` (con los índices HNSW parciales e índice GIN `chunk_metadata_gin_idx` de LAB-19/LAB-34) y respetan siempre `embedding IS NOT NULL` y `embedding_model` activo (ADR-0017).
  - [ ] Todos los parámetros de filtro se validan contra listas blancas estrictas y rangos válidos (`minPrice >= 0`, `maxPrice >= 0`, `minPrice <= maxPrice`), rechazando entradas inválidas con error tipado `422` (`SLHD_RETR_*`) sin llamar al modelo de embeddings.
  - [ ] Las combinaciones válidas de filtros sin coincidencias devuelven `200 OK` con lista vacía y los precios nulos en Olist se excluyen de forma segura ante filtros de rango de precio.

## Aislamiento, Compatibilidad y No Regresión (Constitución V, LAB-34, LAB-114, LAB-121)

- [ ] **Compatibilidad hacia atrás de APIs**: `GET /api/knowledge/search` y `GET /api/knowledge/products/search` sin filtros nuevos conservan exactamente el comportamiento previo a LAB-36.
- [ ] **No regresión de F2 (`shoplab-eval`)**: Las métricas de recuperación y calidad del dataset golden de F2 no sufren degradación tras activar el enrutado por intención.
- [ ] **Contrato SSE y citas (`POST /api/chat`)**: Las respuestas para `POLICY`, `PRODUCT` y `ORDER` conservan el esquema vigente de eventos (`sources`, `token`, `done`, `error`) sin requerir cambios en `shoplab-frontend` ni en `shoplab-gateway`.
- [ ] **Seguridad de alcance en `ORDER`**: Antes de `order-service` (F4), la intención `ORDER` consulta únicamente políticas `KNOWLEDGE` relevantes sin exponer productos del catálogo ni inventar estados de pedidos.
- [ ] **Relajación acotada y preparación para `LAB-121`**: Si un filtro secundario devuelve cero fragmentos, se ejecuta como máximo una relajación dentro del mismo `sourceType` sin cruzar `KNOWLEDGE` ↔ `PRODUCT`, y el puerto/contrato queda listo para `LAB-121`.

## Principios Arquitectónicos y Calidad (Constitución II, III, IV, VI)

- [ ] **Arquitectura hexagonal**: Dominio puro sin dependencias de framework; puertos explícitos para clasificación de intención y búsqueda filtrada en el `VectorStore`.
- [ ] **Identificadores en inglés y errores tipados**: Clases, métodos, propiedades, enums y parámetros en inglés; excepciones tipadas (`BusinessException` / `TechnicalException`) mapeadas únicamente en `GlobalExceptionHandler` con `X-Request-Id`.
- [ ] **Contratos OpenAPI y Spring Cloud Contract**: Cambios de `retrieval-service` documentados en `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml` y verificados como productor y consumidor.
- [ ] **Pruebas deterministas y cobertura**: Suite unitaria, de integración (Testcontainers `pgvector` + WireMock) y de contrato ejecutable en CI sin Ollama real, con cobertura JaCoCo ≥ 80 % y cero violaciones de Checkstyle y PMD.
- [ ] **Observabilidad segura**: Métricas Prometheus de cardinalidad acotada, logs correlacionados y atributos de traza Langfuse (intención, confianza/origen, filtros) sin exponer textos de mensajes ni secretos.
