# Research: respuestas de producto que solo contienen citas

Medido el 2026-12-07 en dev local (`chat-service` v0.4.1, modelo `llama3.2:3b`, prompts `chat-*` versión 1).

## R1. Reproducción

`POST /api/chat` sin `conversationId`, preguntas de perfume, 4 fuentes correctas en todos los turnos: ninguna de 6
respuestas informó bien. Ejemplos: `[1], [2], [3], [4]`, copia literal del bloque `CONTEXTO:` con la pregunta, o
"contacta con la tienda". También falla en políticas ("El método de pago aceptado por ShopLab es [2]").

## R2. Causa (FR-007): las instrucciones

Experimento con el mismo contexto que entregó dev, llamando al modelo directamente y cambiando una cosa cada vez.
"Útil" = frases con un precio del contexto, disponibilidad y al menos una cita.

| Variante | Útiles |
|---|---|
| A. Textos actuales | 6/20 |
| B. Textos actuales, encabezado del fragmento sin precio ni existencias | 3/20 |
| C. Instrucción final de `chat-context` reescrita | 9/20 |
| D. C + regla 5 de `chat-system` reescrita | 16/20 |
| E. D + encabezado sin precio | 14/20 |
| F. E + temperatura 0,2 | 19/20 |
| G. Textos actuales con `qwen2.5:7b` | 14/20 |
| H. D + temperatura 0,2 | 38/40 |
| I. Textos actuales + temperatura 0,2 | 0/40 (las 40 solo citas) |

- **Instrucciones: causa.** Lo último que lee el modelo es "Cita los fragmentos que uses con su número entre
  corchetes... Responde usando solo el CONTEXTO anterior": pide citar y no pide redactar. La fila I lo confirma: al
  quitar azar, la salida más probable de esos textos es la lista de citas.
- **Forma de entregar los productos: no es la causa.** Quitar precio y existencias del encabezado no mejora (B, E).
- **Capacidad del modelo: no es la causa.** `llama3.2:3b` cumple con otros textos (H). `qwen2.5:7b` con los textos
  actuales sigue respondiendo solo citas a veces (G).

**Decisión**: corregir los textos; no cambiar de modelo ni el formato de los fragmentos.

## R3. Texto elegido

- `chat-system`, regla 5: exige frases completas, cita al final de la frase, "un número nunca es una respuesta por sí
  solo", sin mencionar el contexto ni los fragmentos.
- `chat-context`, instrucción final: contestar en el idioma del cliente y en frases; de cada producto qué es,
  referencia, precio y si está disponible o agotado, omitiendo lo que falte; no copiar encabezados; cita tras la frase
  con el ejemplo `«<tu frase> [1].»` (el ejemplo no apareció copiado en ninguna respuesta).

Alternativas descartadas: variantes de la instrucción final que exigían citar de forma imperativa perdían citas o
precio.

## R4. Temperatura 0,2

Hoy no se envía temperatura y Ollama usa 0,8. Con el texto nuevo, a 0,8 aparecieron 3 respuestas sin precio, 1 inventada
y 1 que mencionaba el contexto en 80; a 0,2, ninguna de esas.

**Decisión**: 0,2 por defecto, solo en los turnos de producto (R9), configurable con
`SHOPLAB_CHAT_GATEWAY_PRODUCT_TEMPERATURE`. Se aplica en `chat-service`, no en el gateway, para no afectar a otros
consumidores del modelo `chat`. Sola no sirve (fila I).

## R5. Medición del texto exacto (110 respuestas por columna, 11 escenarios × 10)

| Defecto | Actual (0,8) | Nuevo (0,2) |
|---|---|---|
| Solo citas | 13 | 0 |
| Menciona el contexto o los fragmentos | 29 | 0 |
| Sin ninguna cita | 15 | 0 |
| Producto sin precio | 24 | 1 |
| Producto sin disponibilidad | 29 | 9 (8 en el caso sin precio) |
| Falso agotado | 2 | 0 |
| Pregunta en portugués contestada en español | 10/10 | 10/10 |

El caso agotado se contesta "no tenemos ... disponible" (10/10).

## R6. Límites conocidos

- **Portugués**: `llama3.2:3b` contesta en español antes y después; añadir la orden explícita no lo resolvió (8/10 en
  español). El caso límite del spec **no queda cumplido**; es anterior a este bug.
- **Producto sin precio** ante "perfume barato": suele responder que no tiene información, sin inventar.
- El modelo es probabilístico: la medición reduce el fallo a 0 en la muestra, no lo garantiza. Un filtro que descarte
  respuestas sin contenido obligaría a retener el flujo SSE; se descarta (principio VII).
- "barato" no ordena por precio: la búsqueda es por similitud. Fuera de alcance.

## R7. Llegada a dev (FR-008)

Dev lee los prompts de Langfuse con etiqueta `production` y `PUBLISH_MISSING=true` crea los que no existen. Los dos
prompts de producto son nombres nuevos (R9): al arrancar se crean como versión 1 con el texto del código, sin paso manual.
La temperatura llega con la imagen.

## R8. Evaluación (FR-005, FR-006)

- El dataset golden exige documentos de `data/kb` y tiene reglas de equilibrio; los productos no encajan sin cambiar el
  validador, la recuperación y el clasificador del backend.
- **Decisión**: dataset aparte `product-answers.jsonl` en `shoplab-eval` y un subcomando `products` con comprobaciones
  deterministas, sin juez.
- `answer_has_content` ya detecta `[2]`, pero no citas agrupadas (`[1, 2]`, `[1-4]`): se amplía.
- Antes/después de las métricas (`quality`): `chat-service` en local (rama principal y rama del arreglo) contra el
  mismo `retrieval` y el mismo juez `qwen2.5:7b`.

## R9. Alcance: solo los turnos de producto

La primera versión del arreglo cambiaba `chat-system`, `chat-context` y la temperatura de **todos** los turnos. Cumplía
SC-001 y SC-002, pero la fidelidad de las respuestas sobre políticas bajó (0,834 → 0,670; en 26 casos emparejados
0,818 → 0,717) y el modelo se abstenía menos ante preguntas sin respuesta: incumplía SC-003.

**Decisión** (aprobada el 2026-12-07): un turno es de producto cuando el origen de **todos** sus fragmentos empieza por
`catalog:`. Solo esos turnos usan `chat-system-products`, `chat-context-products` y la temperatura 0,2. Los demás,
incluidos los mezclados, envían al modelo los mismos textos y ninguna temperatura.

- `shoplab-eval-service` validaba una lista cerrada de cuatro prompts: ahora admite exactamente esos cuatro (chat
  anterior) o exactamente los seis (chat nuevo).
- Límite: un turno que mezcle productos y documentos sigue con las instrucciones generales y puede repetir el defecto.

Alternativas descartadas: cambiar el texto de `chat-system` para todos (resultado anterior); cambiar de modelo (R2);
decidir por el clasificador de intención en vez de por las fuentes (la fuente es el dato que define el contexto).

## R10. Preguntas de políticas que solo recuperan productos

Comparadas byte a byte las peticiones al modelo de `main` y de la rama para las 120 preguntas del golden: 117 son
idénticas. Cambian G040 (cambio de talla), G042 (reembolso) y G073 (pago con dos tarjetas), para las que la búsqueda
devuelve solo productos. Con las instrucciones de producto, el modelo respondía G040 y G042 inventando una política
(0 abstenciones de 10 en cada una).

**Decisión**: añadir a `chat-context-products` una frase final: ante devoluciones, cambios, reembolsos, pagos, envíos o
pedidos, no describir productos y decir que no se tiene esa información.

Repetición de las peticiones capturadas, 10 por caso (`llama3.2:3b`, 0,2):

| Variante | G040 | G042 | G073 | Preguntas de producto con defecto |
|---|---|---|---|---|
| Sin la frase | 0 | 0 | 9 | 2/50 |
| Frase al final (elegida) | 9 | 9 | 8 | 4/50 |
| Frase antes de la instrucción | 10 | 2 | 10 | 11/50 |

(Las tres primeras columnas: veces que se abstiene, de 10.) Límites: no es una garantía; la abstención puede llevar una
cita a un producto; que la búsqueda devuelva productos para preguntas de políticas es anterior a este bug.
