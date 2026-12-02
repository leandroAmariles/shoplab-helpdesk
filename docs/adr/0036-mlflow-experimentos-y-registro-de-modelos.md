# ADR-0036: MLflow para experimentos y registro de modelos

- Estado: aceptado
- Fecha: 2026-12-02

## Contexto

LAB-118 dejó un clasificador de intención clásico (scikit-learn) cuyos resultados solo existen en dos JSON versionados
que cada entrenamiento sobrescribe: no se pueden comparar ejecuciones, no se sabe qué modelo está en uso ni hay una
regla para cambiarlo. LAB-119 pide registrar cada entrenamiento, versionar el modelo y promoverlo con una regla escrita
en código, todo en local.

Ya existe Langfuse ([ADR-0022](0022-trazas-de-llm-con-langfuse-por-otlp.md) y
[ADR-0027](0027-prompts-versionados-en-langfuse.md)) para las trazas de las llamadas a LLM y para los *prompts*. No
gestiona entrenamientos ni modelos clásicos serializados.

## Decisión

- **MLflow 3.18** como servidor de experimentos y registro de modelos, en el perfil `mlops` de Docker Compose (opcional:
  el arranque por defecto no cambia). Interfaz solo en `127.0.0.1:5001`.
- **Metadatos en el esquema `mlflow`** de la base `shoplab`, con un rol propio sin permisos sobre otros esquemas.
- **Artefactos en un MinIO propio** (`mlflow-minio`), con el servidor haciendo de proxy: el cliente no tiene
  credenciales S3 y MinIO no publica puertos.
- **Modelo `pyfunc`** que envuelve el `joblib` de LAB-118: entra `text`, salen `intent` y cinco probabilidades, y el
  código del paquete viaja con el modelo. `mlflow.sklearn` no sirve: su serialización rechaza el preprocesador propio.
- **Alias `challenger` y `champion`.** `train` registra y marca `challenger`; no lee `test`. Un comando aparte,
  `python -m intent promote`, es el único que usa `test` para decidir: mueve `champion` solo si el F1 macro es
  **estrictamente** mayor, sobre el mismo dataset. La regla es una función pura.
- **Sin datos personales.** Se sustituyen las etiquetas de usuario y script, se borran las de git que MLflow añade al
  modelo y las rutas se suben relativas. La telemetría de MLflow está desactivada.

Alternativas descartadas:

- **Weights & Biases**: servicio externo (o autoalojado con licencia); la historia pide que funcione en local.
- **DVC y archivos en git**: versiona datos y archivos, pero no da registro con alias ni comparación en una interfaz.
- **Tabla propia en Postgres**: habría que construir la interfaz, la comparación y el almacén de modelos.
- **Reutilizar el MinIO de Langfuse**: acopla dos perfiles, sus credenciales y sus volúmenes.

### Qué se mira en cada herramienta

| Pregunta | Herramienta |
|---|---|
| ¿Qué pasó en esta conversación y cuánto costó cada llamada a un modelo? | Langfuse |
| ¿Qué versión de un *prompt* usa el asistente? | Langfuse |
| ¿Con qué datos y código se entrenó un clasificador y qué métricas dio? | MLflow |
| ¿Qué modelo clasificador está en uso y por qué ganó? | MLflow |

## Consecuencias

- Cada entrenamiento necesita el servidor levantado o decir explícitamente `--no-tracking`.
- Un almacén más que mantener: los artefactos viven en MinIO, fuera del Postgres único de
  [ADR-0002](0002-postgres-pgvector.md). Una copia de seguridad tiene que incluir el esquema `mlflow` y su volumen.
- El servidor pide unos 670 MiB de memoria y una imagen de 2 GB; sus ejecutores de trabajos de GenAI están desactivados.
- **Cargar un modelo ejecuta código** (pickle). Solo deben cargarse modelos de un registro propio.
- El bloqueo de la promoción es un archivo local: solo protege promociones lanzadas desde la misma copia del
  repositorio. Si la promoción pasa a CI habrá que revisarlo.
- `--reevaluate-champion` mide el `champion` con un dataset que pudo ver en parte al entrenar: su F1 puede salir
  inflado y el comando lo avisa.
- Una variante que dependa de un servicio externo (embeddings) se compara, pero no se registra como modelo.
- **Para llevarlo al clúster** faltan: autenticación (la interfaz no tiene), copias de seguridad, secretos en lugar de
  los marcadores locales y un bloqueo de promoción compartido.
