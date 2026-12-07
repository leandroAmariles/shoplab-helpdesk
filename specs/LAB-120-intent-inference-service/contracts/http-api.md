# Contrato HTTP de `ml-service`

La fuente ejecutable será `openapi.json` (en `shoplab-ml-service`) y `openapi/ml/v1/ml-api.yaml` (en
`shoplab-contracts`). `GET /metrics` no forma parte del contrato.

## `POST /v1/intent`

```json
{ "messages": [ { "text": "¿dónde está mi pedido?", "language": "es" }, { "text": "quero falar com um atendente" } ] }
```

`200`:

```json
{
  "modelVersion": "3",
  "results": [
    {
      "intent": "pedido",
      "probabilities": { "politica": 0.04, "producto": 0.02, "pedido": 0.90, "escalado": 0.03, "charla": 0.01 }
    }
  ]
}
```

(El ejemplo muestra un solo resultado; hay uno por mensaje, en el mismo orden.)

Errores: `413` (`00002`), `422` (`00001`), `503` (`00005`, con `Retry-After`), `500` (`00007`).

## `POST /admin/reload`

Cabecera `Authorization: Bearer <token>`, sin cuerpo.

`200`: `{ "previousVersion": "2", "currentVersion": "3", "changed": true }` (`previousVersion` es `null` si no había
modelo).

Errores: `401` (`00003`), `403` (`00004`), `502` (`00006`), `500` (`00007`).

## `GET /health/live`

`200`: `{ "status": "UP" }`.

## `GET /health/ready`

`200`: `{ "status": "UP", "modelVersion": "3" }`

`503`: `{ "status": "DOWN", "reason": "NO_CHAMPION" }`

## Errores

```json
{ "code": "SLHD_ML_00001", "message": "Invalid request", "detail": "messages[1].text: must not be blank" }
```

| Código | HTTP | Cuándo |
|---|---|---|
| `SLHD_ML_00001` | 422 | entrada inválida: vacía, larga, lote fuera de límites, idioma, tipo, campo desconocido, JSON mal formado |
| `SLHD_ML_00002` | 413 | cuerpo mayor que el máximo |
| `SLHD_ML_00003` | 401 | credencial de administración ausente o errónea |
| `SLHD_ML_00004` | 403 | recarga deshabilitada: no hay credencial configurada |
| `SLHD_ML_00005` | 503 | no hay modelo cargado |
| `SLHD_ML_00006` | 502 | la recarga falló; `detail` lleva el motivo (`REGISTRY_UNAVAILABLE`, `NO_CHAMPION`, `INCOMPATIBLE_MODEL`) |
| `SLHD_ML_00007` | 500 | error inesperado, sin detalles internos |

## Cabeceras

`X-Request-Id`: se respeta o se genera, y se devuelve. `traceparent`: si llega, su identificador de traza se registra.
