# Feature Specification: Respuestas de producto comprensibles, no solo números de cita

**Feature Branch**: `fix/LAB-144-citation-only-answers`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-144 (Error, prioridad alta): "El chat responde solo con números de cita (\"[2]\") a preguntas sobre
productos". La recuperación funciona (4 fuentes correctas de Perfumería), pero en 5 de 6 intentos el texto fue `[2]`,
`[1], [2], [3], [4].` o `Utilizaré el fragmento [2] [4]`. Entorno: dev local, `chat-service` v0.4.0, modelo
`llama3.2:3b`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El cliente recibe información del producto (Priority: P1)

Un cliente que pregunta por un producto lee en la respuesta qué hay, a qué precio y si está disponible.

**Why this priority**: hoy el cliente no recibe nada útil aunque el sistema tiene los datos.

**Independent Test**: enviar "Quiero un perfume barato" 10 veces en conversaciones nuevas y leer las respuestas.

**Acceptance Scenarios**:

1. **Given** el catálogo indexado, **When** el cliente envía "Quiero un perfume barato", **Then** la respuesta describe
   al menos un producto con su precio de referencia y su disponibilidad, en frases completas.
2. **Given** el catálogo indexado, **When** envía "Busco un perfume, ¿qué tienen?", **Then** la respuesta describe los
   productos encontrados y las citas acompañan a esas frases.
3. **Given** un producto recuperado sin existencias, **When** se menciona, **Then** la respuesta dice que está agotado.
4. **Given** cualquier pregunta de producto con contexto, **When** se genera la respuesta, **Then** no consiste solo en
   citas ni habla de "el fragmento" o del contexto interno.

---

### User Story 2 - El defecto no vuelve sin que se note (Priority: P2)

Quien cambie el texto de las instrucciones, el modelo o la recuperación sabe antes de fusionar si las preguntas de
producto empeoran.

**Why this priority**: el fallo es intermitente y no lo detecta ninguna prueba actual.

**Independent Test**: ejecutar la evaluación con una respuesta formada solo por citas y comprobar que la marca como
fallo.

**Acceptance Scenarios**:

1. **Given** casos de evaluación de preguntas de producto, **When** una respuesta es solo citas, **Then** el caso falla.
2. **Given** la corrección aplicada, **When** se ejecuta la evaluación completa, **Then** las preguntas de políticas no
   empeoran respecto de la línea base.

### Edge Cases

- **Un solo producto recuperado**: se describe igual, con una cita.
- **Ningún producto recuperado**: se mantiene el mensaje de "sin información"; esta corrección no lo cambia.
- **Pregunta de políticas**: sigue respondiendo con sus citas, sin forzar precio ni disponibilidad.
- **Pregunta en portugués**: la respuesta es comprensible en ese idioma.
- **Producto sin algún dato** (precio o categoría): se omite el dato; no se inventa.
- **Instrucciones publicadas fuera del código**: si ya existe una versión publicada del texto en Langfuse, cambiar el
  texto por defecto no tiene efecto allí; la corrección debe llegar también a la versión publicada.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Una respuesta a una pregunta de producto con contexto MUST describir los productos en frases
  comprensibles (categoría, referencia, precio de referencia y disponibilidad cuando existan).
- **FR-002**: Las citas MUST ser apoyo de una frase; MUST NOT ser el único contenido de la respuesta.
- **FR-003**: La respuesta MUST NOT mencionar "el fragmento", "el contexto" ni otra mecánica interna.
- **FR-004**: Las respuestas MUST seguir citando las fuentes que usan (principio V de la constitución).
- **FR-005**: La evaluación automática MUST incluir casos de preguntas de producto y detectar respuestas sin contenido.
- **FR-006**: El pull request MUST adjuntar el resultado de la evaluación antes y después (principio V).
- **FR-007**: La causa MUST quedar determinada y escrita (instrucciones, forma de entregar los productos al modelo o
  capacidad del modelo) antes de elegir el arreglo.
- **FR-008**: La corrección MUST ser efectiva en dev, tanto si se usan los textos por defecto como los publicados.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 10 de 10 intentos de "Quiero un perfume barato" entregan al menos un producto con precio y
  disponibilidad (hoy 1 de 6 en las preguntas de perfume probadas).
- **SC-002**: 0 respuestas formadas solo por citas en los casos de producto de la evaluación.
- **SC-003**: 0 métricas acordadas de la evaluación por debajo de la línea base.

## Assumptions

- No se cambia el modelo por defecto. Si la investigación demuestra que `llama3.2:3b` no puede cumplir SC-001, cambiar
  de modelo se consulta antes.
- Código afectado: `shoplab-chat-service`; casos de evaluación: `shoplab-eval`. Posible ajuste en
  `data/golden/` de este repositorio.
- **Depende de**: LAB-155 (el CI de `chat-service` está en rojo) y LAB-154 (CI de `shoplab-eval`).
- **Orden con LAB-146**: LAB-146 hará que los textos actuales se publiquen en Langfuse y manden sobre los del código.
  Conviene que LAB-144 llegue antes a dev, o que publique una versión nueva del texto.
- **Conflicto con LAB-145**: comparten el flujo de respuesta del chat; se trabajan en serie, primero LAB-144.
- Al implementar se genera `requests.http` con los escenarios (cambia el comportamiento de un endpoint existente).
