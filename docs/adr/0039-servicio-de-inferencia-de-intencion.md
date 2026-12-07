# ADR-0039: Servicio de inferencia del clasificador de intención

- Estado: aceptado
- Fecha: 2026-12-07

## Contexto

LAB-119 deja el clasificador de intención registrado en MLflow con el alias `champion`
([ADR-0036](0036-mlflow-experimentos-y-registro-de-modelos.md)), pero solo se puede usar importando MLflow desde Python.
El chat (Java) lo necesitará en LAB-121, y LAB-120 pide un servicio con recarga sin reinicio, contrato, métricas y p95 por
debajo de 50 ms por mensaje en CPU. La constitución decía que `ml/` no lo importa nunca el código de producción.

## Decisión

- **Un repositorio propio, `shoplab-ml-service`** (FastAPI, Python 3.12), como el resto de servicios
  ([ADR-0031](0031-extraccion-temprana-de-servicios.md)). Contrato en `shoplab-contracts` (`openapi/ml/v1`).
- **El código de inferencia viaja dentro del modelo.** El servicio no depende de `ml/`: descarga la versión que señala
  `champion` y ejecuta los paquetes `intent` e `intent_dataset` que el modelo trae en `code/`, incluido su enmascarado de
  datos personales. Así se enmascara en inferencia exactamente como al entrenar, sin duplicar código. Las bibliotecas que
  deserializan el modelo (`scikit-learn`, `numpy`, `pandas`, `joblib`, `mlflow-skinny`) se fijan a las versiones de `ml/`.
- **Verificar antes de activar**: firma, enmascarado presente y una clasificación del ejemplo de entrada. Una versión que
  no pasa no se activa, y en una recarga fallida sigue la anterior.
- **Un solo proceso.** La recarga cambia una referencia en memoria; con varios procesos solo cambiaría uno. Como MLflow no
  olvida módulos ya importados, cada carga los retira de `sys.modules` para que la versión nueva use su propio código.
- **La inferencia corre en el bucle de eventos.** Tarda unos 3 ms por mensaje; en el grupo de hilos, diez peticiones a la
  vez competían por el GIL y el p95 pasaba de 50 ms. Medido: 32–46 ms de p95 en local.
- **El servicio no decide**: devuelve las cinco probabilidades; los umbrales son del consumidor (LAB-121).
- **`POST /admin/reload` exige un token Bearer** y queda desactivado si no hay token configurado.

Alternativas descartadas:

- **Añadirlo a `eval-service`**: es Java y no puede cargar un `pickle` de scikit-learn, y no está en el camino del chat.
- **Añadirlo a `ingest`**: mezcla el parseo de documentos con la inferencia y ata sus versiones de bibliotecas a las del
  modelo.
- **`mlflow models serve`**: no permite validación propia, errores tipados, métricas por clase ni recarga por alias.
- **Publicar `ml/` como paquete**: dos fuentes de verdad para el mismo código (el paquete y el modelo registrado).
- **Convertir el modelo a ONNX**: el preprocesador propio tendría que reescribirse y mantenerse dos veces.

## Consecuencias

- **El registro de modelos ejecuta código dentro del servicio.** Quien pueda mover `champion` puede ejecutar código en
  `ml-service`. Solo debe apuntar a un registro propio; antes del clúster hacen falta autenticación en MLflow y control de
  quién promueve (ya pendiente en ADR-0036).
- Subir `scikit-learn`, `numpy`, `pandas`, `joblib` o `mlflow` es un cambio coordinado: primero `ml/` y un modelo nuevo,
  después el servicio. Dependabot los ignora en el repositorio del servicio.
- Mientras se clasifica un lote grande no se atiende otra petición (108 ms con 32 mensajes de 4000 caracteres).
- La imagen ocupa unos 600 MB y el proceso unos 220 MiB.
- **Para LAB-123** (Kubernetes): publicar la imagen en GHCR, una recarga que llegue a todos los pods (o reinicio
  escalonado), límites de CPU medidos con la prueba de carga, secreto para el token y acceso de red al registro.
