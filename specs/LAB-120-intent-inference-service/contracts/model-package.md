# Contrato entre el modelo registrado y `ml-service`

Lo que `ml-service` espera de cualquier versión de `intent-classifier`. Cambiarlo rompe el servicio.

| Elemento | Exigencia |
|---|---|
| Formato | `pyfunc` de MLflow cargable con `models:/intent-classifier/<N>` |
| Entrada | columna `text` (cadena) |
| Salida | `intent` y `proba_politica`, `proba_producto`, `proba_pedido`, `proba_escalado`, `proba_charla` |
| Ejemplo de entrada | uno, sintético |
| Código incluido | paquetes `intent` e `intent_dataset` |
| Enmascarado | `intent_dataset.masking.mask_text(text: str) -> str`, idempotente |
| Importaciones | la ruta de predicción no importa módulos de forma perezosa |
| Autocontenido | sin servicios externos ni caché local para clasificar texto nuevo (LAB-119, FR-012) |

LAB-119 ya cumple todo. En este repositorio, una prueba de `ml/` registra un modelo en un almacén local y comprueba la
tabla, para que un cambio en `ml/` que rompa el contrato falle en su propio PR.

LAB-126 (modelo ONNX) deberá respetar la misma tabla.
