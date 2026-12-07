# Validación de LAB-144

Estado a 2026-12-07: **listo para revisión**, con una salvedad sobre SC-003 (abajo). Sin commits ni PR.

## Pruebas

| Repositorio | Resultado |
|---|---|
| `chat-service`: `mvn verify` | 1113 pruebas sin fallos, 0 violaciones de checkstyle, cobertura 95,5 % |
| `eval-service`: `mvn verify` | 443 pruebas sin fallos, 0 violaciones de checkstyle, cobertura 98,5 % |
| `shoplab-eval`: `pytest` y `ruff` | 678 pasan, 20 saltadas, cobertura 96,5 %, sin avisos |

`golden-stream.txt` se descarga con CRLF en Windows y hace fallar `ChatStreamContractTests` en local, con o sin este
cambio; para el `verify` de `chat-service` se convirtió a LF temporalmente.

## Respuestas de producto (`products`, 5 preguntas × 10)

| | Línea base (0,8) | Versión final |
|---|---|---|
| Intentos con defectos | **41/50** | **3/50** |
| Sin precio | 28 | 3 |
| Sin disponibilidad | 23 | 0 |
| Menciona el contexto | 14 | 0 |
| Sin contenido (solo citas) | 13 | 0 |
| Sin cita | 11 | 0 |

- SC-001 cumplido: "Quiero un perfume barato", 10/10 sin defectos.
- SC-002 cumplido: ninguna respuesta formada solo por citas.

## Alcance del cambio sobre el golden

Con un modelo falso se capturó lo que `main` y la rama envían al modelo para las 120 preguntas del golden, con la
temperatura (0,8) y la cabecera de la evaluación: **117 peticiones idénticas byte a byte**. Solo cambian G040, G042 y
G073, para las que la búsqueda devuelve únicamente productos (research.md R10).

## Calidad (`quality`, 96 casos, juez `qwen2.5:7b` local)

| Ejecución | faithfulness (casos) | answer_relevancy | context_precision | Abstenciones con respuesta | Sin respuesta |
|---|---|---|---|---|---|
| Línea base | 0,834 (33) | 0,443 | 0,678 | 43/76 | 20/20 |
| Línea base, repetida | 0,783 (34) | 0,410 | 0,689 | 43/76 | 19/20 |
| Versión final | 0,757 (38) | 0,448 | 0,689 | 38/76 | 20/20 |

- **SC-003, salvedad**: la cifra de fidelidad de la versión final queda **por debajo** de las dos líneas base. No puede
  atribuirse al cambio: las peticiones de los casos que puntúan fidelidad son idénticas a las de `main`, y G040, G042 y
  G073 se abstienen en las tres ejecuciones de la tabla. La misma versión base varió 0,05 entre dos ejecuciones, y el
  juez dio notas distintas de `context_precision` a contextos iguales.
- Emparejando casos, base repetida → versión final: -0,044 (22 casos, intervalo del 95 % de -0,23 a +0,14).
- Con una sola ejecución por versión, esta medición no distingue cambios de este tamaño. Es una limitación de la
  evaluación, anterior a este bug.

Una versión intermedia que cambiaba todos los turnos bajó la fidelidad a 0,670 y se descartó (research.md R9).

## Riesgos que quedan

- Preguntas de políticas que solo recuperan productos (G040, G042, G073): en 10 repeticiones la versión final se
  abstiene 9, 9 y 8 veces; el resto puede inventar una respuesta. La abstención puede llevar una cita a un producto.
- Un turno que mezcle productos y documentos usa las instrucciones generales y puede repetir el defecto original.
- `products` no comprueba que cada dato sea del producto correcto. Al leer respuestas se vio un precio generalizado a
  "cada uno" y alguna cita de más.
- "barato" no ordena por precio: la búsqueda es por similitud.

## No cumplido

- Caso límite «pregunta en portugués»: se contesta en español, antes y después (research.md R6).

## Pendiente (necesita autorización)

- Commits y pull requests en `chat-service`, `eval-service`, `shoplab-eval` y `helpdesk`.
- Desplegar `eval-service` antes que `chat-service`.
- Dev: comprobar que se publican `chat-system-products` y `chat-context-products` (FR-008) y repetir `products`.
