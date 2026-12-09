# Feature Specification: Publicar los prompts que faltan aunque Langfuse tarde en responder

**Feature Branch**: `fix/LAB-146-prompt-publish-retry`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-146 (Error, prioridad media): "Los prompts versionados no se publican en Langfuse si este no responde
al arrancar chat-service". La publicación se intenta una sola vez, al arrancar, y solo para los prompts cuyo primer
resultado es "no existe". Si Langfuse no responde entonces, el refresco periódico solo lee y los textos por defecto se
quedan hasta reiniciar el pod.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El servicio se recupera solo (Priority: P1)

Quien administra el asistente ve sus prompts versionados en Langfuse aunque Langfuse haya arrancado después que el
chat.

**Why this priority**: es el caso normal al reanudar dev con `make up`, y hoy exige reiniciar a mano.

**Independent Test**: arrancar el servicio con Langfuse caído, levantarlo después y consultar la configuración del
asistente.

**Acceptance Scenarios**:

1. **Given** publicación de faltantes activa y Langfuse sin responder al arrancar, **When** Langfuse vuelve y ocurre el
   siguiente refresco, **Then** los prompts que faltan se publican.
2. **Given** los prompts ya publicados tras la recuperación, **When** se consulta la configuración del asistente,
   **Then** cada uno muestra versión y un origen distinto de `DEFAULT`, sin reiniciar.

---

### User Story 2 - Nunca se pisa un prompt existente (Priority: P1)

Lo que alguien editó en Langfuse se conserva.

**Why this priority**: sobrescribir una versión editada perdería trabajo y cambiaría las respuestas.

**Independent Test**: tener un prompt existente con texto distinto al por defecto y provocar varios refrescos.

**Acceptance Scenarios**:

1. **Given** un prompt que ya existe, **When** hay refrescos con publicación activa, **Then** no se crea versión nueva.
2. **Given** un prompt que existe pero sin la etiqueta de producción, **When** se refresca, **Then** no se publica
   encima.
3. **Given** publicación de faltantes desactivada, **When** falta un prompt, **Then** nunca se publica.

### Edge Cases

- **Respuesta de error o tiempo agotado**: no cuenta como "no existe"; se reintenta más tarde sin publicar.
- **Fallo al crear** (permisos, rechazo): se registra y se reintenta en el siguiente refresco, sin detener el servicio.
- **Recuperación parcial**: si unos se publican y otros fallan, solo se reintentan los pendientes.
- **Refrescos solapados o varias réplicas**: no deben generarse versiones duplicadas del mismo texto en una pasada.
- **Langfuse caído para siempre**: el chat sigue respondiendo con los textos por defecto.
- **Registro**: los reintentos no deben llenar el log con el mismo aviso en cada pasada.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Con publicación activa, un prompt que no exista MUST publicarse en el primer refresco en que Langfuse
  esté disponible, aunque no lo estuviera al arrancar.
- **FR-002**: MUST NOT sobrescribir ni versionar un prompt que ya exista.
- **FR-003**: Un fallo de conexión MUST NOT interpretarse como "no existe".
- **FR-004**: Los fallos de publicación MUST NOT afectar a las respuestas del chat ni al arranque.
- **FR-005**: MUST existir una prueba automática: Langfuse caído al arrancar y disponible después.
- **FR-006**: El mensaje de registro MUST dejar de decir que solo se reintentará al reiniciar.

### Key Entities

- **Prompt versionado**: nombre, versión, etiqueta, origen (por defecto o publicado).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Tras volver Langfuse, el 100 % de los prompts que faltaban queda publicado en un máximo de 2 intervalos
  de refresco, sin reinicios.
- **SC-002**: 0 versiones nuevas sobre prompts que ya existían.

## Assumptions

- El conjunto de prompts es el que ya gestiona el servicio; no se añaden prompts.
- Código afectado: `shoplab-chat-service` (solo la gestión de prompts).
- **Depende de**: LAB-155 para poder fusionar con CI en verde.
- **Orden con LAB-144**: al publicarse los textos actuales en Langfuse, un cambio posterior del texto por defecto deja
  de aplicarse en dev. Se puede implementar en paralelo con LAB-144, pero conviene desplegar LAB-144 primero.
- No hay endpoints nuevos ni cambiados, así que no habrá `requests.http`.
