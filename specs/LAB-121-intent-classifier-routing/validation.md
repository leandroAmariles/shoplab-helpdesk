# Validación: LAB-121 — Enrutado del chat con el clasificador de intención

**Fecha**: 2026-12-09 · **Rama**: `feature/LAB-121-intent-classifier-routing` (helpdesk, `shoplab-chat-service-LAB-121`,
`shoplab-eval-LAB-121`, `shoplab-infra-LAB-121`) · **Estado**: implementado y probado en pruebas automáticas; **la comparativa
completa con recuperación (`make intent-compare`) y el recorrido de `quickstart.md` con el chat real NO se han ejecutado**
(ver «Qué falta»).

## Decisión sobre el valor por defecto (SC-005, SC-006)

**Se mantiene `classifier=rules` y no se define `model-confidence-threshold`** (rige el común `confidence-threshold=0.60`).

Motivo, sin adornos: la historia pide decidir con la comparativa de recuperación (`hit_rate@k`, `recall@k`, `MRR` de
`none` / `rules` / `model` / `llm`), y esa comparativa no se ha podido ejecutar (no estaba levantado el stack con Ollama,
`retrieval-service` y el golden indexado). Lo único medido es cómo enruta cada clasificador las preguntas del golden, que
**no** dice si buscar con el filtro del modelo recupera mejor o peor. Con esa evidencia no está justificado cambiar el defecto
(FR-016). La decisión se revisa cuando exista el informe de `make intent-compare`.

## Qué se ejecutó

### Pruebas automáticas y puertas

| Repo | Comando | Resultado |
|---|---|---|
| `shoplab-chat-service-LAB-121` | `./mvnw -o verify -Dskip.srcclr=true -Dmaven.test.failure.ignore=true` | 1375 pruebas, **1 fallo preexistente** (ver abajo); JaCoCo ≥ 80 % cumplido; Checkstyle 0 violaciones; PMD sin hallazgos; `BUILD SUCCESS` con el flag |
| `shoplab-eval-LAB-121` | `uv run ruff check . && uv run ruff format --check . && uv run pytest` | 725 pruebas, 97 % de cobertura, ruff limpio |
| `shoplab-helpdesk` | `docker compose -f infra/docker-compose.yml config --quiet` | válido; con `SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER=model` las tres variables llegan al chat |
| `shoplab-infra-LAB-121` | `kubectl kustomize apps/chat-service/overlays/dev` | renderiza con `CLASSIFIER=rules` y `MODEL_BASE_URL`; `make kustomize` **no se pudo ejecutar** (falta `kubeconform` en esta máquina) |

**Fallo preexistente, no es de esta historia**: `ChatStreamContractTests.theRawEventStreamEqualsTheGoldenFile` falla igual en
`origin/main` en esta máquina Windows (codificación del archivo dorado). Por eso las puertas se ejecutaron con
`-Dmaven.test.failure.ignore=true`: sin él Maven se detiene en ese fallo antes de JaCoCo, Checkstyle y PMD.

Cobertura por requisito: adaptador con WireMock (`HttpIntentClassifierClientTests`, `…FollowUpTests`, `…FailureTests`),
contrato (`MlServiceContractTests` sobre la copia fijada), no bloqueo (`IntentClassifierNonBlockingTests`, BlockHound),
enrutado/umbral/degradación del caso de uso (`StreamChatIntentModelRoutingTests`, `…ThresholdTests`, `…DegradationTests`),
trazas y métricas (`LangfuseChatTraceIntentTests`, `ChatIntentMetricsTracingTests`), vista previa
(`RetrievalPreviewControllerTest`, `IntentPreviewRouterTests`, `LlmIntentClassifierTests`), configuración
(`IntentClassifierConfigTests`) y la comparativa (`test_intent_compare.py`, `test_intent_report.py`, `test_intent_cli.py`,
`test_intent_client.py`).

### Prueba contra un `ml-service` real (parcial de T052)

Con `make ml-service` (imagen construida desde `../shoplab-ml-service`, `champion` = versión `1`) y el adaptador del chat
(`HttpIntentClassifierClient`) llamando a `http://127.0.0.1:8086`:

- `/health/ready` → `UP`, `modelVersion: 1` (tarda unos segundos en cargar el modelo tras arrancar).
- El adaptador acepta la respuesta real (validador de contrato incluido) y traduce las clases: `politica`→`POLICY`,
  `pedido`→`ORDER`, `escalado`/`charla`→`UNMAPPED_CLASS` (sin filtro, clase conservada), y el tema `returns` sale del extractor
  determinista.
- Mensajes sueltos de prueba: «¿cuál es el plazo para devolver un producto?» → `politica` con confianza **0.486** y «busco zapatillas
  por menos de 200» → `producto` con **0.378**, **ambos por debajo de 0.60** (caerían a la búsqueda sin filtro). «¿dónde está mi pedido
  #12345?» → `pedido` 0.743; «quiero hablar con una persona» → `escalado` 0.843; «muchas gracias, hasta luego» → `charla` 0.759.
- Los contenedores se detuvieron al terminar.

### Enrutado de las 120 preguntas del golden (parcial de T053)

Se clasificó cada pregunta de `shoplab-eval/golden.jsonl` (120 casos: 5 temas de política, `off_topic`, `small_talk`,
`injection`) con las reglas y con el modelo real (versión 1), **sin** recuperación. Es un reparto, no una exactitud: el golden no
tiene intención esperada.

| | Resultado |
|---|---|
| Modelo, clase predicha | `politica` 78 · `pedido` 10 · `charla` 32 · `producto` 0 · `escalado` 0 |
| Modelo por categoría | los 12 `small_talk`, los 12 `injection` y los 8 `off_topic` → `charla`; los temas de política → `politica` (con 10 a `pedido`: 5 en `returns`, 4 en `shipping`, 1 en `payments`) |
| Reglas (LAB-36) | `POLICY` 51 · `ORDER` 14 · `PRODUCT` 7 · sin filtro por baja confianza 48 |
| Confianza del modelo | p10 0.62 · mediana 0.77 · p90 0.87 |
| Latencia de la llamada | modelo p50 4 ms · p95 6 ms · máx. 436 ms (una sola llamada superó los 200 ms del límite y habría degradado; no se investigó la causa); reglas < 1 ms |

Barrido del umbral del modelo (casos con filtro de 120 · coincidencia con el destino de las reglas):

| umbral | con filtro | coincide con reglas |
|---|---|---|
| 0.30 – 0.40 | 87 | 82 |
| 0.50 | 83 | 82 |
| **0.60** | **80** | **81** |
| 0.70 | 63 | 76 |
| 0.80 | 23 | 61 |

Lectura honesta: en este golden (casi todo política) el modelo y las reglas coinciden en ~68 % de los casos a 0.60 y el modelo
filtra 80 de 120 frente a 72 de las reglas. **El golden no contiene preguntas de catálogo**, así que no dice nada sobre la ruta
`PRODUCT`, y las reglas mandan 7 preguntas del golden al catálogo (probables falsos positivos, no verificados caso a caso). Por
encima de 0.70 el filtro del modelo casi desaparece. 0.60 es un punto de partida razonable pero **no se fija** sin la medición de
recuperación.

## Qué falta (no ejecutado)

1. **`make intent-compare` completo** (T053): necesita `make up` (Ollama con el modelo de embeddings, `litellm`,
   `retrieval-service`, golden indexado), el chat de este worktree con `SHOPLAB_CHAT_QUERY_REWRITE_PREVIEW_ENABLED=true` y
   `ml-service` listo; la variante `llm` además necesita la pasarela. Debe correrse en VECTOR y, si está indexado, en HYBRID, y
   su informe (`../shoplab-eval/results/intent-comparison-*.md`) pegarse aquí junto con los casos ganados/perdidos, el coste y la
   decisión definitiva del defecto. Hasta entonces SC-005 y SC-006 quedan **sin cumplir**.
2. **Recorrido de `quickstart.md` con el chat real** (T052): §2 tres intenciones en turnos de `/api/chat`, §3 umbral y
   `escalado`, §4 parar y arrancar `ml-service` con el chat vivo, el timeout y §5 volver a `rules`. Lo que sí se verificó está
   arriba (adaptador contra el servicio real) y la degradación está cubierta con WireMock y pruebas del caso de uso, pero no con
   el chat completo.
3. **Trazas en Langfuse** (US4): verificadas con el exportador en memoria; falta mirar una traza real con `intent_model_version`
   e `intent_predicted`.
4. **`make kustomize` de `shoplab-infra`**: instalar `kubeconform` y correrlo.
5. **Clúster**: `ml-service` no está desplegado hasta LAB-123 y el clúster conserva `classifier=rules`. Cuando se despliegue habrá
   que permitir el egreso `chat-service` → `ml-service` en `apps/chat-service/overlays/dev/networkpolicy.yaml`; no se añadió ahora
   porque no hay destino.
6. **Contrato publicado**: `shoplab-contracts` 1.8.0 no trae `ml/v1/ml-api.yaml`; la prueba usa una copia fijada en
   `src/test/resources/contracts/ml/`. Actualizarla o leerla del paquete cuando se publique.

## Observaciones

- El `champion` actual (versión 1) da confianzas modestas en preguntas sueltas del tipo del chat (0.38–0.49 en las dos de
  ejemplo); en el golden las confianzas son mayores. Si al medir con recuperación el modelo no mejora, el problema es de datos o
  del modelo (LAB-117/LAB-118), no del adaptador.
- `DEFAULT_GOLDEN_PATH` de `shoplab-eval` apunta fuera del repositorio cuando se usa suelto (`parents[3]`); el objetivo del
  Makefile pasa `--golden golden.jsonl --output-dir results` explícitamente. No se cambió en esta historia.
- `uv.lock` aparece modificado y `.coverage` sin seguimiento en el worktree de eval desde antes de esta historia; no deben
  commitearse con ella.
- Una única llamada al modelo superó 200 ms (436 ms; causa sin investigar): con el límite por defecto ese turno habría ido a la
  búsqueda sin filtro. Conviene vigilar `shoplab_chat_intent_classifier_calls_total{result="timeout"}` en la
  primera semana.
