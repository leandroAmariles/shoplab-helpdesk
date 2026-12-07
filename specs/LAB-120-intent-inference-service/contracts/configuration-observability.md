# Configuración y observabilidad

## Variables de entorno

| Variable | Por defecto | Uso |
|---|---|---|
| `MLFLOW_TRACKING_URI` | `http://localhost:5001` | registro de modelos (`http://mlflow:5000` en compose) |
| `ML_SERVICE_MODEL_NAME` | `intent-classifier` | modelo registrado |
| `ML_SERVICE_MODEL_ALIAS` | `champion` | alias que se sirve |
| `ML_SERVICE_ADMIN_TOKEN` | sin valor | credencial de recarga; sin ella la recarga está deshabilitada |
| `ML_SERVICE_MAX_TEXT_LENGTH` | `4000` | caracteres por mensaje |
| `ML_SERVICE_MAX_BATCH_SIZE` | `32` | mensajes por petición |
| `ML_SERVICE_MAX_BODY_BYTES` | `1048576` | tamaño del cuerpo |
| `ML_SERVICE_LOAD_RETRY_MAX_SECONDS` | `60` | espera máxima entre reintentos de la carga inicial |
| `MLFLOW_HTTP_REQUEST_TIMEOUT` | `5` | segundos por petición al registro |
| `MLFLOW_HTTP_REQUEST_MAX_RETRIES` | `2` | reintentos por petición al registro |

Compose añade `ML_SERVICE_PORT` (`8086`), `ML_SERVICE_IMAGE` y, para la credencial, un marcador solo local.

## Métricas (`GET /metrics`)

| Métrica | Tipo | Etiquetas |
|---|---|---|
| `ml_intent_request_duration_seconds` | histograma, con un corte en 0,05 | `outcome` (`ok`, `rejected`, `failed`) |
| `ml_intent_predictions_total` | contador | `intent`, `model_version` |
| `ml_intent_confidence` | histograma de la probabilidad elegida (media = suma / cuenta) | `intent`, `model_version` |
| `ml_service_errors_total` | contador | `code` |
| `ml_model_info` | indicador, 1 en la versión activa | `model_version` |
| `ml_model_loads_total` | contador | `trigger` (`startup`, `reload`), `outcome` (`ok`, `failed`) |

Ninguna etiqueta toma valores de la petición.

## Registros

JSON como en `ingest`, con `requestId` y, si llega, `traceId`. Una línea por clasificación con `modelVersion`,
`batchSize` y `durationMs`; una por carga o recarga con su resultado. Nunca el texto, su versión enmascarada, la
credencial ni una dirección con credenciales. Las trazas de excepción de la ruta de predicción se registran sin el mensaje
de la excepción, que puede contener la entrada.
