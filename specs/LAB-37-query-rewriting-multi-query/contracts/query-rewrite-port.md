# Contracts: LAB-37 Query rewriting y multi-query

## 1. Internal Outbound Port (`shoplab-chat-service`)

```java
public interface QueryRewriterPort {
    /**
     * Produces a disambiguated standalone query and/or search variants from the customer's
     * current message and recent conversation turns. Implementations MUST be non-blocking.
     */
    Mono<RewrittenQueryResult> rewrite(QueryRewriteRequest request);
}
```

- **Adapter**: `GatewayQueryRewriterAdapter` in `infrastructure/out/gateway/` using `ChatClient` (non-streaming) with the resolved `PromptName.QUERY_REWRITE` prompt.
- **Expected JSON Schema from LLM**:
```json
{
  "standaloneQuery": "string (required when rewriteWithHistory=true)",
  "variants": ["string", "..."]
}
```

## 2. Versioned Prompt Contract (`PromptName.QUERY_REWRITE`)

- **Key**: `chat-query-rewrite` (registered in `PromptName` & `PromptDefaults`)
- **Variables**:
  - `{{history}}`: formatted recent turns (`Usuario: ...\nAsistente: ...`), or empty when no history.
  - `{{question}}`: current customer message.
  - `{{max_variants}}`: integer upper bound of alternative queries to produce.
  - `{{rewrite_enabled}}` / `{{multi_query_enabled}}`: booleans guiding the model's output.
- **Rules enforced by prompt**:
  - Respond only in valid JSON matching the schema above.
  - Keep the user's language (Spanish).
  - Resolve pronouns/ellipses using the most recent relevant turn; ignore prior turns if the user clearly changed topic.
  - Do not answer the question.

## 3. Retrieval Preview Contract (for `shoplab-eval` Before/After Measurement)

To measure `recall@k`, `hit_rate@k`, and `MRR` without generating full streaming chat answers:

- **Endpoint**: `POST /api/v1/chat/retrieval-preview` (in `shoplab-chat-service`, gated behind `shoplab.chat.query-rewrite.preview-enabled=true` / internal eval profile)
- **Request**:
```json
{
  "question": "¿y si ya abrí el paquete?",
  "history": [
    {
      "question": "¿Cuál es el plazo para devolver un producto?",
      "answer": "Tienes 30 días desde la entrega..."
    }
  ],
  "limit": 5,
  "searchMode": "HYBRID"
}
```
- **Response** (`200 OK`):
```json
{
  "standaloneQuery": "¿Cuál es el plazo para devolver un producto si ya abrí el paquete?",
  "queries": [
    "¿Cuál es el plazo para devolver un producto si ya abrí el paquete?",
    "política de devolución producto abierto empaque",
    "devolución artículo abierto condiciones"
  ],
  "rewritten": true,
  "fallbackReason": null,
  "hits": [
    {
      "source": "politica-devoluciones.md",
      "title": "Política de Devoluciones",
      "section": "Condiciones",
      "position": 2,
      "score": 0.03278
    }
  ]
}
```
- Note: `hits` returns the deduplicated, RRF-ranked document chunks so `shoplab-eval` can run `distinct_documents(hit.source for hit in hits)` and compute `recall@k`, `hit_rate@k`, and `MRR` identically to `shoplab-retrieval-service`.

## 4. `shoplab-eval` Comparison Report Contract

- **CSV output** (`results/rewrite-comparison-<timestamp>.csv`):
  Columns: `scope,k,recall_before,recall_after,recall_delta,hit_rate_before,hit_rate_after,hit_rate_delta,mrr_before,mrr_after,mrr_delta,cases`
- **Per-case CSV** (`results/rewrite-comparison-cases-<timestamp>.csv`):
  Columns: `case_id,category,segment,expected_documents,before_docs,after_docs,recall_before,recall_after,recall_delta,queries_used,fallback_reason`
