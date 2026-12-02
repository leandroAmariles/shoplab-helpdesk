# Quickstart: validar LAB-119

Requisitos: Docker en marcha, `uv`, puerto 5001 libre. Detalle en [contracts/](contracts/).

## 1. Sin servidor (lo mismo que CI)

```bash
cd ml
uv sync
uv run ruff check .
uv run pytest
```

Esperado: todo en verde, cobertura ≥ 80 %, sin contenedores.

## 2. Levantar el seguimiento

```bash
docker compose -f infra/docker-compose.yml --profile mlops up -d --wait mlflow
```

Esperado: `postgres`, `mlflow-minio` y `mlflow` sanos; interfaz en <http://localhost:5001>.

```bash
docker compose -f infra/docker-compose.yml exec postgres psql -U shoplab -d shoplab \
  -c "select table_schema, count(*) from information_schema.tables where table_name in ('experiments','registered_models','alembic_version') group by 1"
```

Esperado: solo el esquema `mlflow`.

## 3. Entrenar, registrar y promover (desde `ml/`)

```bash
uv run python -m intent.train      # padre + 4 hijas + versión 1 como challenger
uv run python -m intent promote    # outcome=first, versión 1 como champion, código 0
uv run python -m intent.train      # versión 2, idéntica
uv run python -m intent promote    # empate: not_promoted, champion sigue en 1, código 1
```

En la interfaz: experimento `intent-classifier`; comparar las cuatro hijas por `val_f1_macro`; en la versión 1, la firma,
el ejemplo de entrada, el commit y el hash del dataset. Las métricas de los dos entrenamientos coinciden salvo latencias.

Las ramas «mejora» y «dataset distinto» se validan con las pruebas de `tests/intent/promotion/`.

## 4. Cargar el champion

```bash
MLFLOW_TRACKING_URI=http://localhost:5001 uv run python -c "import mlflow, pandas as pd; m = mlflow.pyfunc.load_model('models:/intent-classifier@champion'); print(m.predict(pd.DataFrame({'text': ['onde está meu pedido?', 'quiero un reembolso']})))"
```

Esperado: una intención y cinco probabilidades que suman 1 por fila.

## 5. Persistencia

```bash
docker compose -f infra/docker-compose.yml --profile mlops down
docker compose -f infra/docker-compose.yml --profile mlops up -d --wait mlflow
```

Esperado: ejecuciones, artefactos, versiones y alias intactos.

## 6. Fallos esperados

| Acción | Resultado |
|---|---|
| `train` con `mlflow` detenido | falla antes de entrenar, código 3, indica cómo levantarlo |
| `train --no-tracking` | entrena, avisa, código 0 |
| `docker compose -f infra/docker-compose.yml config --services` | no lista servicios `mlflow*` |

## 7. Datos personales

En la interfaz, revisar etiquetas, `MLmodel`, `train_metadata.json` y `eval_report.json`: sin nombre de usuario del
sistema ni rutas absolutas.
