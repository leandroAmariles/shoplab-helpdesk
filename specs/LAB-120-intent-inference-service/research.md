# Research: LAB-120 Servicio de inferencia del clasificador

## R1. Dónde vive el código

- **Decisión**: repositorio propio `shoplab-ml-service` (carpeta hermana `../shoplab-ml-service`). El entrenamiento sigue
  en `ml/`; aquí quedan compose, Makefile, especificación, ADR-0039 y documentación.
- **Por qué**: es un servicio desplegable con imagen y versión propias (LAB-123), y ADR-0015/0031 fijan un repositorio
  por servicio. `shoplab-ingest` es el precedente en Python.
- **Descartado**: carpeta `ml-service/` en este repositorio: mezcla el ciclo de versiones del servicio con el del
  entrenamiento y la documentación.
- **Constitución**: el modelo registrado lleva dentro los paquetes `intent` e `intent_dataset` de `ml/` (ADR-0036) y el
  servicio los ejecuta al cargarlo. La frase «`ml/` nunca se importa desde código de producción» necesita enmienda.

## R2. Cómo se carga el modelo

- **Decisión**: resolver el número con `get_model_version_by_alias("intent-classifier", "champion")` y cargar
  `models:/intent-classifier/<N>` con `mlflow.pyfunc.load_model`.
- **Por qué**: cargar por alias y preguntar la versión aparte permite que el alias se mueva entre ambas llamadas y que el
  servicio informe una versión que no es la cargada.
- El servidor hace de proxy de los artefactos: el servicio solo necesita `MLFLOW_TRACKING_URI`, sin credenciales S3.
  `mlflow:5000` ya está en `--allowed-hosts` del compose.
- Tiempos: `MLFLOW_HTTP_REQUEST_TIMEOUT=5` y `MLFLOW_HTTP_REQUEST_MAX_RETRIES=2`.

## R3. Recargar con código empaquetado

- **Problema**: MLflow antepone `code/` a `sys.path`, pero no olvida los módulos ya importados. Al recargar, `intent.*`
  seguiría siendo el de la versión anterior aunque la nueva traiga otro código.
- **Decisión**: antes de cargar, retirar de `sys.modules` los módulos `intent`, `intent_dataset` y sus submódulos, y del
  `sys.path` el `code/` anterior; si la carga falla, restaurar ambos. El modelo en servicio conserva referencias a sus
  funciones y clases, así que sigue funcionando.
- **Condición**: la ruta de inferencia no puede tener importaciones perezosas. Hoy no las tiene.
- **Descartado**: un proceso por versión (más memoria, comunicación entre procesos y latencia) y exigir reinicio (incumple
  FR-015).
- **Prueba**: dos modelos de prueba locales con código distinto; tras recargar, la salida es la del segundo.

## R4. Enmascarado en inferencia (FR-004)

- **Decisión**: usar `intent_dataset.masking.mask_text` **del propio modelo cargado** (viaja en `code/`). La versión
  cargada guarda esa función junto con el predictor; si no existe, la versión se rechaza como incompatible.
- **Por qué**: cada versión enmascara exactamente como cuando se entrenó, sin copiar el módulo ni riesgo de divergencia.
- **Coste**: `intent_dataset.masking.mask_text` pasa a ser parte del contrato del modelo
  ([contracts/model-package.md](./contracts/model-package.md)); una prueba en `ml/` lo protege.
- **Descartado**: copiar `masking.py` al servicio (diverge en silencio) y enmascarar dentro del `pyfunc` (obliga a
  registrar y promover una versión nueva, que con el mismo dataset empata y no se promueve).

## R5. Dependencias y entorno

- **Decisión**: Python 3.12; `mlflow-skinny==3.18.0`, `scikit-learn==1.9.1`, `numpy==2.5.5`, `pandas==3.1.1`,
  `joblib==1.6.0` (las versiones con las que `ml/` registra), además de FastAPI, Uvicorn, pydantic-settings y
  prometheus-client como en `ingest`.
- **Riesgo a comprobar antes de construir**: (1) un modelo registrado desde Windows carga en Linux (separadores de ruta en
  `MLmodel`); (2) `mlflow-skinny` basta para cargarlo. Es la primera tarea. Si (1) falla, se corrige el registro en `ml/`;
  si falla (2), se usa `mlflow` completo.
- `intent/constants.py` calcula `parents[3]` de su ruta: el modelo debe descargarse al menos tres niveles bajo la raíz.

## R6. Concurrencia y latencia

- **Decisión**: un solo proceso Uvicorn; `POST /v1/intent` es una ruta `async` que ejecuta la inferencia en el bucle de
  eventos; la carga y la recarga van al grupo de hilos. El modelo activo es un objeto inmutable que se sustituye por
  asignación; cada petición lo lee una vez. Un candado serializa cargas y recargas.
- **Por qué**: con varios procesos, la recarga solo cambiaría el modelo de uno.
- **Cambio durante la implementación**: el diseño inicial ponía la clasificación en una ruta síncrona (grupo de hilos).
  Con 10 peticiones concurrentes, los hilos competían por el GIL y el p95 medido fue de 50,0 a 56,8 ms, fuera del
  objetivo. Ejecutando la inferencia en el bucle baja a 32–39 ms y sube de ~250 a ~335 peticiones por segundo.
- **Coste de la decisión**: mientras se clasifica no se atiende otra cosa. Medido: 3 ms con un mensaje y 108 ms con el
  lote mayor permitido (32 mensajes de 4000 caracteres), muy por debajo de los 3 s de la comprobación de salud.
- La inferencia medida en LAB-118 (0,17 ms) no incluía lo que hace el modelo registrado: `predict_proba` y `predict`
  por separado cuestan unos 1,8 ms por mensaje. Calcular ambos de una pasada es una mejora posible en `ml/`.
- **Para LAB-123**: con varias réplicas, la recarga debe llegar a cada pod.

## R7. Arranque sin modelo

- **Decisión**: cargar en un hilo aparte con esperas de 2, 4, 8… hasta 60 s, hasta el primer éxito (por reintento o por
  recarga). La comprobación de salud del contenedor usa `/health/live`, no `ready`: un registro sin `champion` no debe
  dejar el contenedor en fallo.

## R8. Errores, contrato y seguridad

- Formato `ApiErrorResponse` de `common-api.yaml` (`code`, `message`, `detail`), códigos `SLHD_ML_NNNNN`, mensajes en
  inglés. Los errores de Pydantic incluyen la entrada: el manejador solo publica posición, campo y motivo.
- `openapi.json` versionado en el servicio con prueba de deriva (como `ingest`) y `openapi/ml/v1/ml-api.yaml` en
  `shoplab-contracts`.
- Recarga con `Authorization: Bearer <ML_SERVICE_ADMIN_TOKEN>`, comparación en tiempo constante.
- Cargar un modelo ejecuta código serializado: quien escribe en el registro ejecuta código en el servicio. En local el
  registro solo escucha en `127.0.0.1`; el ADR lo deja escrito.

## R9. Imagen y entorno local

- **Decisión**: Dockerfile multi-etapa como `ingest`. El compose construye desde `../../shoplab-ml-service`
  (`ML_SERVICE_IMAGE` permite usar otra imagen). Publicar en GHCR es de LAB-123.
- `make mlops` no cambia; un objetivo nuevo `make ml-service` levanta el servicio con MLflow. Así quien no tenga el
  repositorio hermano no se ve afectado.
- Puerto local `8086` (los `8080`–`8085` están ocupados), solo en `127.0.0.1`.

## R10. Test de carga

- **Decisión**: un script propio con `httpx` asíncrono (ya es dependencia de pruebas): calentamiento, 1000 peticiones,
  10 concurrentes; imprime p50/p95/p99, errores y equipo, y sale con código 1 si no cumple.
- **Descartado**: k6, Locust o JMeter, una herramienta más para una sola medida.
