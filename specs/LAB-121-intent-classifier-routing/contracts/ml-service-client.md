# Contrato: lo que `chat-service` consume de `ml-service`

La fuente de verdad es `openapi/ml/v1/ml-api.yaml` en `shoplab-contracts` (LAB-120) y
[`specs/LAB-120-intent-inference-service/contracts/http-api.md`](../../LAB-120-intent-inference-service/contracts/http-api.md).
Este documento fija solo lo que el chat usa y cómo lo interpreta. `POST /admin/reload` y `/health/*` **no** se usan (FR-009).

## Petición

`POST {model-base-url}/v1/intent`, `Content-Type: application/json`.

```json
{ "messages": [ { "text": "<pregunta anterior, si existe>" }, { "text": "<mensaje actual>" } ] }
```

- Orden: la pregunta anterior primero (si existe) y el mensaje actual al final. Un turno sin pregunta anterior envía un solo mensaje.
- `language` se omite (el chat no lo declara; FR-008).
- Cabeceras: `X-Request-Id` y `traceparent` del turno, si existen (filtro `propagateRequest`).
- Sin credenciales: la clasificación no las exige.
- El texto es el del cliente sin reescribir, de 1 a 4000 caracteres (el chat ya rechaza lo que excede `max-message-length`). La pregunta
  anterior sale del historial guardado y también cumple ese límite.

## Respuesta válida (`200`)

```json
{
  "modelVersion": "3",
  "results": [
    { "intent": "politica", "probabilities": { "politica": 0.81, "producto": 0.05, "pedido": 0.08, "escalado": 0.04, "charla": 0.02 } }
  ]
}
```

Es **válida** solo si se cumple todo lo siguiente (`MlIntentResponseValidator`):

1. Cuerpo JSON legible con `modelVersion` no vacío y `results` presente.
2. `results.size()` es igual al número de mensajes enviados.
3. Cada `intent` es una de `politica`, `producto`, `pedido`, `escalado`, `charla`.
4. Cada `probabilities` tiene exactamente esas cinco claves, valores finitos en `[0, 1]` y suma 1 ± 1e-3.
5. La `intent` es la clase de mayor probabilidad (en un empate vale cualquiera de las empatadas).

Cualquier otra respuesta se descarta entera (sin usar resultados parciales) y cuenta como error del clasificador.

## Errores y su tratamiento

| Situación | Motivo registrado en la traza | Resultado del turno |
|---|---|---|
| Sin conexión o conexión rechazada | `error` | búsqueda sin filtro |
| Sin respuesta dentro de `classifier-timeout` | `timeout` | búsqueda sin filtro |
| `503` (`SLHD_ML_00005`, no hay modelo) | `error` (subtipo `not_ready`) | búsqueda sin filtro |
| `413`/`422` (`SLHD_ML_00002`/`00001`) | `error` (subtipo `rejected`) | búsqueda sin filtro |
| `500` u otro estado | `error` (subtipo `server_error`) | búsqueda sin filtro |
| Respuesta no válida | `error` (subtipo `invalid_response`) | búsqueda sin filtro |
| Respuesta válida con `escalado` o `charla` | `unmapped_class` | búsqueda sin filtro |
| Respuesta válida con confianza < umbral | `low_confidence` | búsqueda sin filtro |

Una clasificación fallida **no se reintenta** dentro del turno. El subtipo es una etiqueta de métrica y de registro, no un campo del
cliente; el texto de la petición y el cuerpo del error no se registran.

## Traducción a lo que usa el chat

| `intent` del modelo | `QueryIntent` | Filtro de LAB-36 |
|---|---|---|
| `politica` | `POLICY` | conocimiento de política (+ tema si el mensaje lo dice) |
| `producto` | `PRODUCT` | catálogo (+ categoría, precio, stock si el mensaje lo dice) |
| `pedido` | `ORDER` | conocimiento de los temas de pedido configurados |
| `escalado`, `charla` | — | ninguno (`unmapped_class`) |

`confidence` = `probabilities[intent]`. Las pistas de filtro salen del `IntentHintExtractor` (R4), no del modelo.

## Pruebas del adaptador (FR-023)

WireMock, un caso por fila de las tablas anteriores más: lote de dos mensajes con el orden respetado, una sola llamada por turno,
cuerpo de la petición sin `language`, cabeceras de correlación reenviadas, las tres intenciones y las dos clases sin filtro, herencia
de seguimiento corto, y un registro de privacidad (ningún texto de mensaje en registros ni métricas). Prueba de contrato contra
`ml-api.yaml` (R6).
