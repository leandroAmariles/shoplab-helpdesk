# Quickstart: validar LAB-121 de punta a punta

Requisitos: Docker, Java 21, `uv`, el stack local de `make up` (retrieval + chat + Postgres + pasarela de modelos) con la base de
conocimiento indexada y un `champion` en el registro (LAB-119/LAB-120). Repositorios hermanos en la misma carpeta que
`shoplab-helpdesk`. Los resultados esperados de cada paso están en [`requests.http`](./requests.http) (se genera al implementar).

## 1. Levantar `ml-service` con un `champion`

```bash
make ml-service                                     # construye ../shoplab-ml-service y levanta MLflow + ml-service en :8086
cd ml && uv run python -m intent train && uv run python -m intent promote && cd ..   # solo si el registro no tiene champion
curl -s localhost:8086/health/ready                 # {"status":"UP","modelVersion":"1"}
```

## 2. Chat con el clasificador por modelo

```bash
SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER=model \
SHOPLAB_CHAT_INTENT_ROUTING_MODEL_CONFIDENCE_THRESHOLD=0.60 \
SHOPLAB_CHAT_QUERY_REWRITE_PREVIEW_ENABLED=true \
make up
```

Tres preguntas por el chat (evento `sources` y traza en Langfuse):

| Pregunta | Debe enrutarse a |
|---|---|
| `¿cuál es el plazo para devolver un producto?` | conocimiento de política |
| `busco zapatillas para lluvia por menos de 200` | catálogo, con tope de precio |
| `¿dónde está mi pedido #12345?` | conocimiento de los temas de pedido |

En Langfuse, la traza lleva `intent`, `intent_confidence`, `intent_classifier=ml-service`, `intent_model_version` e
`intent_predicted` (FR-018, SC-003).

## 3. Umbral y clases sin filtro

- Subir `…_MODEL_CONFIDENCE_THRESHOLD` a `0.99` y repetir: las tres preguntas pasan a `intent_fallback=low_confidence` y se buscan sin
  filtro, con respuesta normal (US2).
- `quiero hablar con una persona` (clase `escalado`): se busca sin filtro y la traza dice `intent_fallback=unmapped_class` con
  `intent_predicted=escalado` (US1.6).

## 4. Degradación (US3)

```bash
docker compose -f infra/docker-compose.yml --profile mlops stop ml-service
# repetir cualquier pregunta: respuesta normal, sin filtro, intent_fallback=error
docker compose -f infra/docker-compose.yml --profile mlops start ml-service
# el siguiente turno vuelve a usar el modelo, sin reiniciar el chat
```

Para el tiempo agotado: `SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER_TIMEOUT=1ms` → `intent_fallback=timeout`. El contador de llamadas
muestra `result="timeout"`, `result="error"` y `result="ok"` en `http://localhost:8083/actuator/prometheus`.

## 5. Volver a las reglas (US6, SC-008)

```bash
SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER=rules make up    # reinicia solo el chat; sin llamadas a ml-service
```

## 6. Medir (US5)

```bash
make intent-compare       # equivale a: cd ../shoplab-eval && uv run shoplab-eval intent-compare --chat-url http://127.0.0.1:8083 ...
```

El informe (CSV y resumen) se guarda en `shoplab-eval/results/` y su lectura, junto a la decisión sobre la activación por defecto, en
[`validation.md`](./validation.md) (SC-005, SC-006). Antes de leerlo, confirmar que `model_version`, el umbral y el dataset
declarados son los esperados.

## 7. Compuertas

```bash
# chat-service
./mvnw verify                                      # Checkstyle, PMD, JaCoCo >= 80
# eval
uv run ruff check . && uv run pytest               # cobertura >= 80
# este repositorio
docker compose -f infra/docker-compose.yml config --quiet
```
