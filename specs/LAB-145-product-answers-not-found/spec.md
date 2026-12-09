# Feature Specification: El chat informa de los productos que sí existen en el catálogo

**Feature Branch**: `fix/LAB-145-product-answers-not-found`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-145 (Error, prioridad alta): "El chat dice no tener información sobre productos que sí existen en el
catálogo (\"sillas de oficina\")". Caso 1: "¿Venden sillas de oficina?" responde "No encontré información" sin fuentes,
aunque la búsqueda directa devuelve 5 productos de `office_furniture` (mejor puntuación 0,59993). Caso 2: "Busco una
silla de oficina" entrega 4 fragmentos (`bestScore=0.6009`) y aun así responde que no tiene información.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - La pregunta por un producto busca en el catálogo (Priority: P1)

Un cliente que pregunta si la tienda vende algo, en singular o en plural y con distintas formas de preguntar, obtiene
los productos del catálogo como fuentes.

**Why this priority**: hoy la tienda niega tener artículos que vende.

**Independent Test**: enviar las dos preguntas del bug y revisar las fuentes de la respuesta.

**Acceptance Scenarios**:

1. **Given** el catálogo indexado, **When** el cliente envía "¿Venden sillas de oficina?", **Then** las fuentes son
   productos de `office_furniture`.
2. **Given** el catálogo indexado, **When** envía "Busco una silla de oficina", **Then** las fuentes son productos de
   `office_furniture`.
3. **Given** la misma pregunta en singular y en plural, **When** se procesan, **Then** ambas buscan en el mismo origen.
4. **Given** una pregunta de políticas ("¿Cuál es el plazo de devolución?"), **When** se procesa, **Then** sigue
   buscando en los documentos y no en el catálogo.

---

### User Story 2 - La respuesta cuenta lo que hay, incluso agotado (Priority: P1)

El cliente lee qué muebles de oficina hay, su precio y si están agotados.

**Why this priority**: recuperar los productos no sirve si la respuesta dice que no tiene información.

**Independent Test**: preguntar por un producto cuyos resultados tengan stock 0.

**Acceptance Scenarios**:

1. **Given** fuentes de producto entregadas, **When** se genera la respuesta, **Then** menciona esos productos y no
   afirma que carece de información.
2. **Given** un producto con stock 0, **When** se menciona, **Then** se indica que está agotado.

---

### User Story 3 - El umbral de productos está justificado (Priority: P2)

El responsable sabe con qué corte de similitud se aceptan productos y por qué.

**Why this priority**: sin medición, cualquier ajuste vuelve a ser a ojo.

**Independent Test**: leer la medición y repetirla con el mismo conjunto de preguntas.

**Acceptance Scenarios**:

1. **Given** un conjunto de preguntas reales de producto y otro de preguntas sin producto que las cubra, **When** se
   mide, **Then** quedan registrados aciertos y falsos positivos del umbral elegido.

### Edge Cases

- **Producto que la tienda no vende** ("¿Venden coches?"): sigue respondiendo que no hay información, sin presentar
  productos sin relación como si lo fueran.
- **Pregunta ambigua** (producto y política a la vez, "¿puedo devolver una silla?"): prevalece la política, como hoy.
- **Puntuación en el límite**: un candidato justo en el umbral se acepta; justo debajo se descarta.
- **Categoría sin vocabulario reconocido**: la ausencia de una palabra en la lista no debe impedir encontrar productos.
- **Búsqueda de productos sin indexar**: se comporta como "sin información" (ver LAB-147).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Una pregunta de compra o disponibilidad MUST buscar en el catálogo de productos, con independencia del
  número (singular o plural) y de la forma de preguntar ("venden", "tienen", "busco").
- **FR-002**: Cuando hay fuentes de producto relevantes, la respuesta MUST mencionarlas con precio y disponibilidad.
- **FR-003**: Los productos agotados MUST presentarse como agotados, no como inexistentes.
- **FR-004**: El umbral aplicado a productos MUST justificarse con una medición registrada sobre preguntas reales.
- **FR-005**: Las preguntas de políticas y de pedidos MUST NOT cambiar de origen de búsqueda por esta corrección.
- **FR-006**: La causa de cada caso MUST confirmarse con evidencia antes de corregirlo.

### Key Entities

- **Intención de la pregunta**: política, producto o pedido; decide dónde se busca y con qué umbral.
- **Producto candidato**: referencia, categoría, precio de referencia, stock y puntuación de similitud.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Las 2 preguntas del bug devuelven fuentes de `office_furniture` en 10 de 10 intentos.
- **SC-002**: En el conjunto de preguntas de producto medido (`measurement/`), al menos el 90 % de las preguntas cuya
  búsqueda directa de productos supera el umbral (0,45) recibe fuentes de producto en el chat. Medición base: 39 de 57
  (68 %). Que la categoría devuelta sea la esperada depende de la calidad del embedding (hoy 31 de 66) y se informa,
  pero queda fuera de esta corrección (ver `research.md`).
- **SC-003**: 0 preguntas de políticas del conjunto de evaluación cambian de origen.

## Assumptions

- **Hipótesis por confirmar, distinta de la del bug** (leída en el código, no ejecutada): el clasificador por reglas de
  `chat-service` reconoce `silla` pero no `sillas` y no tiene `venden`. El caso 1 se trataría como pregunta de política:
  buscaría en documentos con umbral 0,60, y los productos ni se consultarían. El valor 0,59993 es de la búsqueda directa
  de productos, no de la búsqueda que hizo el chat. Para preguntas clasificadas como producto ya existe un umbral propio
  de 0,45.
- Sustituir las reglas por el clasificador entrenado (LAB-121) queda fuera.
- Código afectado: `shoplab-chat-service`. Sin cambios previstos en `shoplab-retrieval-service`.
- **Depende de**: LAB-155 (CI de `chat-service`) y LAB-144 (el caso 2 es un fallo de generación y comparten código).
- La medición de FR-004 puede hacerse en paralelo con LAB-144, porque solo lee de la búsqueda de productos.
- Al implementar se genera `requests.http` con los escenarios.
