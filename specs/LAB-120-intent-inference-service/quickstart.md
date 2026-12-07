# Quickstart: validar LAB-120

Requisitos: Docker, `uv`, y `shoplab-ml-service` clonado junto a `shoplab-helpdesk`.

## 1. Pruebas

```bash
cd ../shoplab-ml-service && uv sync --frozen && uv run ruff check . && uv run pytest
cd ../shoplab-helpdesk/ml && uv run pytest
```

Pasan sin Docker ni red; cobertura ≥ 80 %.

## 2. Arranque sin `champion`

Con un registro vacío (o antes de promover):

```bash
make ml-service
curl -i http://localhost:8086/health/live     # 200
curl -i http://localhost:8086/health/ready    # 503 NO_CHAMPION
```

`POST /v1/intent` responde `503 SLHD_ML_00005`.

## 3. Entrenar, promover y clasificar

```bash
cd ml && uv run python -m intent train && uv run python -m intent promote && cd ..
```

El servicio carga solo en un reintento (como mucho 60 s). `ready` responde `200` con la versión.

Clasificar según [contracts/http-api.md](./contracts/http-api.md): un mensaje, un lote `es`/`pt`, y uno con un correo
ficticio, que no debe aparecer en `docker compose logs ml-service`.

En PowerShell o `cmd`, enviar el cuerpo desde un archivo UTF-8 (`curl.exe -d @cuerpo.json`).

## 4. Recargar

Mover `champion` a otra versión (interfaz de MLflow, solo para esta prueba) y:

```bash
curl -X POST http://localhost:8086/admin/reload -H "Authorization: Bearer change-me-local-only"
```

Devuelve versión anterior y nueva. Sin cabecera: `401`. Volver el alias y recargar sirve como vuelta atrás. Con `mlflow`
detenido, la recarga da `502` y las clasificaciones siguen.

## 5. Métricas y latencia

```bash
curl http://localhost:8086/metrics
cd ../shoplab-ml-service && uv run python loadtest/load_test.py --url http://localhost:8086
```

Esperado: p95 < 50 ms, 0 errores. Anotar el resultado y el equipo en `validation.md`.

## 6. El arranque por defecto no cambia

```bash
docker compose -f infra/docker-compose.yml config --services   # sin ml-service ni mlflow
```
