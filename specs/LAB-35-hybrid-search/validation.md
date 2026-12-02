# Evidencias de validación: Búsqueda híbrida (LAB-35)

Se completa durante la implementación. Cada sección enlaza el criterio de [spec.md](spec.md) con el resultado medido.
Las cifras se registran con el comando que las produjo y la fecha; no se estiman.

## Verificación de las bases (Fase 1–2)

- Contrato `shoplab-contracts` (`retrieval-api.yaml`, `eval-api.yaml`): `oasdiff v1.11.7 changelog` frente a
  `origin/main` → retrieval 16 cambios, eval 2 cambios, **0 errores, 0 avisos, solo `info`** (parámetro y propiedades
  opcionales añadidos); `oasdiff breaking` sin salida (0 cambios incompatibles).
- `V8__chunk_full_text_search.sql`: `RetrievalSchemaV8IntegrationTests` y `RetrievalSchemaV8BackfillTests` (relleno
  desde datos de `V7`, tabla `chunk` intacta, GIN usado por el plan con `enable_seqscan = off`).

## Entorno de medición (2026-12-02)

Stack mínimo y aislado, sin tocar la base `retrieval` del usuario: PostgreSQL local (`pgvector 0.8`), base nueva
`retrieval_lab35` con las migraciones V1–V8 aplicadas al arrancar, `ingest` (`shoplab-ingest:local`),
`shoplab-retrieval-service` 0.4.0 desde el código de la rama, y embeddings `bge-m3` servidos directamente por Ollama
(sin LiteLLM). Corpus: los 24 documentos de `data/kb` → **138 fragmentos**, 138 con embedding y **138 filas** en
`chunk_lexical` (`SELECT count(*)` en ambas tablas). **No se indexó el catálogo de 32.951 productos** (no hay
`catalog-service` en este stack): todas las cifras de abajo son de la base de conocimiento.

Comandos (desde `shoplab-eval`, `SHOPLAB_EVAL_BASE_URL=http://localhost:8092`, `--no-save`):

```
retrieval --k 1,3,5 --depth 10 --search-mode {vector|hybrid} --golden golden.jsonl
retrieval --k 1,3,5 --depth 10 --search-mode {vector|hybrid} --golden golden-lexical.jsonl --focused
```

## SC-001 — Coincidencia exacta recuperada (golden F2, 76 casos medidos)

| Modo | hit@1 | hit@3 | hit@5 | recall@1 | recall@3 | recall@5 | MRR |
|---|---|---|---|---|---|---|---|
| vector | 0,4211 | **0,8947** | 0,9342 | 0,3355 | **0,8553** | 0,9276 | 0,6579 |
| hybrid | **0,4474** | 0,8816 | **0,9737** | **0,4013** | 0,8224 | **0,9474** | **0,6664** |

Por caso (posición del primer documento esperado): **25 mejoran, 21 empeoran, 30 igual**. El resumen global **no cumple**
US3 escenario 3 («iguales o superiores»): hit@3 y recall@3 bajan (−0,013 y −0,033) aunque hit@1, hit@5, recall@1/@5 y MRR
suben. No hay evidencia de una mejora clara sobre el golden de F2.

## SC-002 — Conjunto léxico y paráfrasis de control (`golden-lexical.jsonl`, 34 casos: 24 léxicos + 10 de control)

| Modo | hit@1 | hit@3 | hit@5 | recall@1 | recall@3 | recall@5 | MRR |
|---|---|---|---|---|---|---|---|
| vector | **0,7647** | 0,9706 | 1,0000 | **0,4706** | **0,9118** | 0,9853 | **0,8750** |
| hybrid | 0,7059 | 0,9706 | 1,0000 | 0,4559 | 0,8971 | 0,9853 | 0,8343 |

- Consultas léxicas con mejor posición: **4 de 24 (17 %)** (G209, G214, G215, G224), 1 empeora (G216). La hipótesis del
  30 % **no se confirma** en este corpus.
- Paráfrasis de control que empeoran: **5 de 10** (G225, G228, G229, G233, G234), la peor de la posición 1 a la 5.
  SC-002 («ninguna paráfrasis de control empeora») **no se cumple**.
- Lectura: con el corpus de 138 fragmentos la rama vectorial ya acierta en la primera o segunda posición; la rama léxica
  usa OR de lexemas, y palabras corrientes (`producto`, `pedido`, `compra`, `dinero`) hacen coincidir muchos fragmentos
  ajenos que el RRF mezcla con los buenos. Es una hipótesis a confirmar, no una conclusión.

## Calidad (quality)

**No ejecutada.** `quality` necesita `chat-service`, el gateway de modelos y el juez (`qwen2.5:7b`) y no están en este
stack; las ejecuciones `lab35-quality-vector` y `lab35-quality-hybrid` siguen pendientes (T057).

## Latencia SC-005 (base de conocimiento, 138 fragmentos)

120 peticiones por modo con las preguntas de `golden.jsonl`, `limit=5`, dos pasadas (`latency.py` del scratchpad):

| Modo | p50 | p95 |
|---|---|---|
| vector | 49–55 ms | 80–93 ms |
| hybrid | 52–54 ms | 80–81 ms |

El modo vectorial no empeora. La rama léxica tardó 1–7 ms por consulta (histograma `retrieval.search.hybrid.branch.duration`).
Catálogo de 32.951 productos: no medido de extremo a extremo; la medición previa en una base sintética de ~33.000
filas dio la consulta léxica de peor caso en ≤ 36 ms, relleno V8 en 0,95 s y GIN en 74 ms.

## Observabilidad y privacidad (SC-007)

- `retrieval.search.hybrid{source_type=knowledge,outcome=fused}` = 351 tras las mediciones, más los histogramas por rama,
  en `/actuator/prometheus`.
- `grep -ci` de tres consultas usadas en las pruebas sobre el log del servicio (157 líneas): **0** coincidencias.

## Decisión sobre el valor por defecto en dev

Con esta evidencia **`vector` sigue como valor por defecto** y T079 no procede: el modo híbrido no supera al vectorial en
el golden de F2 (hit@3, recall@3) ni en el conjunto léxico, y degrada paráfrasis. La variable queda disponible para
conmutar por entorno. Siguientes pasos propuestos (requieren decisión): ponderar o filtrar lexemas frecuentes, exigir
un mínimo de solapamiento léxico antes de dejar entrar un candidato al RRF, y repetir la medición con el catálogo.
