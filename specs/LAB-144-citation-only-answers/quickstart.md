# Quickstart: validar LAB-144

## Pruebas (sin modelo)

- `shoplab-chat-service` y `shoplab-eval-service`: `mvn verify`
- `shoplab-eval`: `uv run pytest` y `uv run ruff check .`

## Con modelo, en local

`chat-service` en un puerto libre, con los prompts del código (`SHOPLAB_CHAT_PROMPTS_ENABLED=false`), el modelo en
Ollama (`SPRING_AI_OPENAI_BASE_URL=http://localhost:11434/v1`, modelo `llama3.2:3b`) y la búsqueda de dev
(`SHOPLAB_RETRIEVAL_CLIENT_BASE_URL=http://shoplab.localtest.me:8080`).

```
uv run python -m shoplab_eval products --base-url http://localhost:<puerto> --repeat 10
uv run python -m shoplab_eval quality  --base-url http://localhost:<puerto> --golden golden.jsonl --kb <data/kb> \
  --judge-base-url http://localhost:11434/v1 --judge-model qwen2.5:7b --out results/<antes|despues>
uv run python -m shoplab_eval compare results/antes/quality-summary.csv results/despues/quality-summary.csv
```

Esperado: `products` sin `no_content` (SC-002) y "Quiero un perfume barato" 10/10 con precio y disponibilidad (SC-001);
ninguna media de `compare` por debajo de la línea base (SC-003).

## En dev, después de desplegar

1. Desplegar `eval-service` y después `chat-service`.
2. En Langfuse, comprobar que existen `chat-system-products` y `chat-context-products` con la etiqueta `production` (se
   crean solos, R7). Revertir: volver a la imagen anterior de `chat-service`.
3. `uv run python -m shoplab_eval products --base-url http://shoplab.localtest.me:8080`
