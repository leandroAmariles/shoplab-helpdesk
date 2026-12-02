# Quickstart: LAB-37 Query rewriting y multi-query

## 1. Configuration (`shoplab-chat-service`)

```yaml
shoplab:
  chat:
    query-rewrite:
      rewrite-enabled: true
      multi-query-enabled: true
      max-queries: 3
      history-turns: 4
      timeout: 2s
      rrf-k: 60
      preview-enabled: false # set true in local/eval profiles for shoplab-eval
```

## 2. Running Automated Tests

- **Chat service (unit + WebFlux + BlockHound)**:
```bash
mvn test --no-transfer-progress
mvn checkstyle:check --no-transfer-progress
```

- **Evaluation suite (`shoplab-eval`)**:
```bash
uv run pytest
```

## 3. Running Before/After Recall@k Evaluation

With the local stack running (`docker compose -f infra/docker-compose.yml up` and `preview-enabled: true` in `shoplab-chat-service`):

```bash
uv run shoplab-eval retrieval-compare \
  --golden golden.jsonl \
  --retrieval-url http://localhost:8082 \
  --chat-url http://localhost:8081 \
  --ks 1 3 5 \
  --output-dir results/
```

Expected outputs in `results/`:
- `rewrite-comparison-<timestamp>.csv` (global, `single_turn` vs. `conversational`, and per-category `before`/`after`/`delta`)
- `rewrite-comparison-cases-<timestamp>.csv` (per-case breakdown showing transitions from miss to hit)
