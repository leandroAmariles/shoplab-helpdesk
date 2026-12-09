# Quickstart: validar LAB-145

## Requisitos

- Clúster de dev arriba (`make up` en `shoplab-infra`) con la versión de `chat-service` que se valida.
- Python 3.11+. Todos los scripts usan solo la biblioteca estándar.

## Pruebas unitarias

```bash
mvn test -pl . -Dtest=RuleBasedIntentClassifierTests -Dskip.srcclr=true --no-transfer-progress
```

## Medición end-to-end

Desde `specs/LAB-145-product-answers-not-found/measurement/`:

```bash
# 1. Qué entrega el chat por pregunta (no genera respuestas: cierra el stream al llegar `sources`)
python chat_sources.py http://shoplab.localtest.me:8080 product-questions.jsonl chat-sources-after.json golden-questions.jsonl

# 2. Resumen frente a la medición base
python chat_report.py chat-sources-after.json chat-sources-before.json

# 3. Tabla de umbrales (solo lee la búsqueda directa de productos)
python threshold_table.py
```

`search-scores.json` se regenera con `search_scores.py <base-url> .` si cambia el índice de productos.

## Resultado esperado

| Criterio | Antes | Objetivo |
|---|---|---|
| «¿Venden sillas de oficina?» con fuentes `office_furniture` | 0 de 10 | 10 de 10 |
| Preguntas que superan el umbral 0,45 y reciben productos | 39 de 57 (68 %) | ≥ 52 de 57 (90 %) |
| Con la categoría esperada (informativo) | 31 de 66 | no baja |
| Preguntas golden que pasan de documentos a producto | — | 0 |
| Preguntas de lo que la tienda no vende con productos | 0 de 11 | ≤ 1 de 11 |
