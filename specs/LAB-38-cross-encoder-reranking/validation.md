# Validación de LAB-38 — reranking con cross-encoder

Fecha: 2026-12-09. Los cinco PR están fusionados (2026-12-09): shoplab-contracts#32, shoplab-rerank-service#1 (repo nuevo),
shoplab-eval#14, shoplab-helpdesk#241 y shoplab-chat-service#27.

Releases (todas publicadas el 2026-12-09): `shoplab-rerank-service` **v0.1.0** (primer tag; confirmado por la persona, yo no
comprobé su contenido), `shoplab-eval` v1.1.0, `shoplab-helpdesk` v0.37.0, `shoplab-chat-service` **v0.5.0** y
`shoplab-contracts` **v1.9.0**. El tag del chat tardó por un `Bad credentials` de release-please: el token se había regenerado y
los repos conservaban el valor anterior; se actualizó `RELEASE_PLEASE_TOKEN` en los 11 repos con release-please y se relanzó.

## Resultado en una línea

El servicio, la integración en el chat, el contrato y la herramienta de comparación están implementados y pasan sus compuertas.
`rerank-compare` se ejecutó contra el stack real (sección "Calidad y latencia medidas"). **El resultado es mixto y no cumple
SC-001 tal cual**: el `MRR` sube (+0,044) y `hit_rate@1` sube (+0,105), pero `hit_rate@5` baja (−0,013) y `hit_rate@3` baja
(−0,066); la solicitud tarda unos 250 ms más (p50 de 83 a 329 ms). **El reranking sigue apagado por defecto**
(`shoplab.chat.rerank.enabled=false`).

## Compuertas

| Repositorio | Comprobación | Resultado |
|---|---|---|
| `shoplab-rerank-service` | `uv run ruff check . && uv run ruff format --check .` | limpio |
| `shoplab-rerank-service` | `uv run pytest` | 71 pasan, cobertura 98,4 % (mínimo 80); 4 pruebas con modelo real (opt-in) también pasan con `RERANK_REAL_MODEL=1` |
| `shoplab-chat-service` | `./mvnw verify` (sin `ChatStreamContractTests`, ver nota) | 1196 pruebas pasan, JaCoCo "all coverage checks met", Checkstyle y PMD sin violaciones; después añadí `RerankNonBlockingTests` (BlockHound, 2 pruebas) que pasan y con Checkstyle limpio, sin volver a correr el `verify` completo |
| `shoplab-eval` | `uv run ruff check . && uv run pytest` | 690 pasan, cobertura 96,9 % |
| `shoplab-contracts` | `scripts/check-openapi-compatibility.sh` | no corre en mi máquina (sin `oasdiff` ni `go`); validé el YAML con `oasdiff` 1.11.7 en un contenedor Linux. **En el CI de #32 el job `OpenAPI Compatibility (oasdiff)` pasó.** `test_published_contract` verifica en el servicio que el YAML coincide con la API generada |
| CI de los PR | rerank-service#1 `ci / verify` y eval#14 `ci / verify` | pasaron |
| CI de los PR | chat-service#27 `pipeline / verify` | primera ejecución: 1200 pruebas sin fallos (incluida `ChatStreamContractTests`); falló solo Qodana por un `@Serial` que faltaba en `CandidateReranker`, corregido en `3bc0531`. No vi el resultado del CI tras ese arreglo; el PR se fusionó después. Los 20 "Java sanity" de Qodana ya aparecen en `main` y no hacen fallar el job |
| CI de los PR | helpdesk#241 `compose-images` | falló al principio por un desajuste previo de versiones entre `docker-compose.yml` y `dev` (chat `v0.4.1`→`v0.4.4`, eval-service `v0.1.0`→`v0.1.1`, alineadas en este PR); pasó después |
| `shoplab-chat-service` | SC-005: pruebas vigentes con el reranking apagado | pasan; las únicas ediciones a pruebas existentes añaden beans/atributos nuevos en `RetrievalPreviewControllerTest` y `AssistantSettingsApiAdapterTests`, sin cambiar expectativas |

**Nota — `ChatStreamContractTests`**: en este *worktree* falla antes y después de mis cambios porque `core.autocrlf=true`
deja `src/test/resources/chat/golden-stream.txt` con CRLF mientras el índice tiene LF; en el checkout principal
(`shoplab-chat-service`, LF) pasa. Con el archivo normalizado a LF también pasa con mis cambios. No lo modifiqué en el
repositorio. En CI (Linux) pasa.

## Latencia (SC-002) — medida

Contenedor `shoplab-rerank-service` en local (Docker Desktop, CPU, un proceso), llamando a `POST /rerank` con 20 candidatos y
`topN=5` desde `127.0.0.1` (en Windows `localhost` añade ~2 s de IPv6):

| Textos | n | p50 | p95 |
|---|---|---|---|
| 20 candidatos sintéticos de ~100 tokens | 40 | 166 ms | 187 ms |
| 20 fragmentos reales de la base de conocimiento (~256 tokens) | medición de la sesión anterior | 298 ms | 308 ms |

El p95 del paso queda muy por debajo del tiempo límite por defecto del chat (2 s). En el clúster dependerá de los límites de CPU
asignados (pendiente en LAB-123). **No se midió la latencia de la recuperación completa del chat con y sin reranking**
(`rerank-compare` informa p50/p95 de ambas, pero no se pudo ejecutar; ver abajo).

## Calidad y latencia medidas (SC-001, SC-002) — `rerank-compare` contra el stack real

Ejecutado el 2026-12-09 (22:07 UTC) con `shoplab-eval` (rama de LAB-38, mismo código que v1.1.0) sobre `golden.jsonl` (120
casos), `--limit 5 --ks 1 3 5`, modo de búsqueda `VECTOR`.

**Montaje.** Imagen publicada `ghcr.io/leandroamariles/chat-service:v0.5.0`, ejecutada en Docker en el equipo local con
`SHOPLAB_CHAT_RERANK_ENABLED=true` y `SHOPLAB_CHAT_QUERY_REWRITE_PREVIEW_ENABLED=true`, apuntando al `retrieval-service` del
clúster de dev (por *port-forward*), al gateway LiteLLM y al PostgreSQL local compartido. `rerank-service` fue el contenedor
local construido desde el repositorio (modelo `mmarco-mMiniLMv2-L12-H384-v1`, revisión fijada). Se desactivaron los prompts
versionados y la traza de Langfuse del chat de prueba (no influyen en la recuperación). El chat del clúster no se tocó, no se
escribió en la base y las credenciales usadas no se guardaron. **No se midió `HYBRID`.**

**Alcance.** 76 casos medibles; 20 excluidos (sin documentos esperados) y, por diferencia, 24 conversacionales que no entran en la medición.
Ningún caso cayó al orden base: 0 *fallbacks*.

| Métrica (n = 76) | Sin reranking | Con reranking | Δ |
|---|---|---|---|
| hit_rate@1 | 0,4079 | 0,5132 | +0,1053 |
| hit_rate@3 | 0,8947 | 0,8289 | −0,0658 |
| hit_rate@5 | 0,9474 | 0,9342 | −0,0132 |
| recall@1 | 0,3618 | 0,4474 | +0,0855 |
| recall@3 | 0,8355 | 0,7632 | −0,0724 |
| recall@5 | 0,8947 | 0,9013 | +0,0066 |
| MRR | 0,6404 | 0,6844 | +0,0441 |

Por categoría (`hit_rate@5` / `MRR`, sin → con reranking):

| Categoría | n | hit_rate@5 | MRR |
|---|---|---|---|
| payments | 15 | 0,80 → 1,00 | 0,450 → 0,702 |
| shipping | 15 | 0,933 → 0,933 | 0,606 → 0,644 |
| privacy | 15 | 1,00 → 0,867 | 0,739 → 0,713 |
| returns | 16 | 1,00 → 0,9375 | 0,682 → 0,669 |
| warranty | 15 | 1,00 → 0,933 | 0,722 → 0,694 |

Casos: **9 mejoran, 7 empeoran, 60 sin cambio** (por `recall@5`). Con `hit_rate@5`, ganan 4 (G004, G006, G014, G053) y pierden 5
(G023, G027, G035, G045, G057): neto −1 caso de 76. Mejoran sobre todo `payments` (G003–G006, G008, G014); empeoran `privacy`
(G023, G027), `returns` (G035, G041), `shipping` (G045) y `warranty` (G057, G066).

| Latencia (ms, n = 76) | p50 | p95 |
|---|---|---|
| Solicitud sin reranking | 82,8 | 141,1 |
| Solicitud con reranking | 329,3 | 431,7 |
| Paso de reranking | 270,0 | 349,0 |
| Incremento de la solicitud | +246,5 (+298 %) | +290,6 (+206 %) |

El p95 del paso queda por debajo del tiempo límite de 2 s del chat. La latencia se midió en CPU local con Docker Desktop; en el
clúster dependerá de los límites de CPU (LAB-123). El primer caso (G001) incluye el arranque en frío y tardó más (≈ 3–6 s).

**Lectura y límites.** El reranker ordena mejor el primer resultado (más aciertos en la posición 1 y `MRR` mayor), pero pierde
aciertos entre las posiciones 2 y 5 en `privacy`, `returns`, `shipping` y `warranty`. Con 76 casos, una diferencia de un caso
son 1,3 puntos de `hit_rate`, así que **ni la caída de `hit_rate@5` ni las mejoras son concluyentes** estadísticamente. Hay una
sola ejecución, sin repeticiones. El golden etiqueta documentos, no fragmentos, y el rerankeo opera sobre fragmentos.

## Lo que NO se pudo hacer, y por qué

1. ~~`rerank-compare` contra el stack real~~: resuelto, ver "Calidad y latencia medidas". Quedan sin medir `HYBRID`, otros
   modelos y repeticiones. **Pendiente de la persona: revisar `golden.jsonl`**: según el seguimiento de LAB-27/LAB-114, sus casos
   son un borrador que una persona aún no ha revisado, así que las cifras valen como indicio, no como prueba.
2. **Pasos 3 y 4 del `quickstart.md`.** El paso 4 (medir) se hizo. El paso 3 con el reranker **detenido** (esperado: el chat
   responde con las 5 primeras del retrieval y `shoplab_chat_rerank_duration_seconds_count{outcome="unavailable"}` sube) **no se
   probó contra el chat real**; solo está cubierto por las pruebas automáticas (`CandidateReranker`, 1200 pruebas del chat).
3. ~~`oasdiff`~~: resuelto, pasó en el CI de shoplab-contracts#32 (arriba).
4. **Imagen del servicio**: se construyó y probó en local. El CI de `rerank-service` corre con `publish-image: false`, como
   `ml-service`: no se construye ni se publica la imagen en CI hasta LAB-123.

## Decisión sobre activarlo por defecto

**No activar.** El criterio (SC-001) pide `hit_rate@5` y `MRR` con reranking ≥ los de la estrategia base, con mejora de `MRR`
medible. `MRR` mejora (+0,044) pero `hit_rate@5` baja (0,947 → 0,934) y `hit_rate@3` baja más (−0,066), y el costo es +246 ms de
p50 por solicitud. La evidencia no respalda activarlo para todas las categorías. `shoplab.chat.rerank.enabled` sigue en `false`.

Opciones para una decisión posterior (ninguna se tomó aquí; son tarea aparte):

- Probar otro modelo por configuración (`RERANK_MODEL_NAME` / `RERANK_MODEL_REVISION`) y repetir la medición; se registraría en
  ADR-0040.
- Probar un `candidatePoolSize` o `finalTopK` distintos (p. ej. `finalTopK` mayor para no perder aciertos en las posiciones 2–5).
- Activarlo solo para `payments`, donde la mejora es clara (`hit_rate@5` 0,80 → 1,00, `MRR` +0,25); requiere un criterio de
  activación por categoría que hoy no existe.
- Repetir con un golden más grande, para que una diferencia de un caso no decida.

Para repetir la medición:

```bash
make rerank-service                                   # en shoplab-helpdesk
# chat-service v0.5.0+ con SHOPLAB_CHAT_RERANK_ENABLED=true y SHOPLAB_CHAT_QUERY_REWRITE_PREVIEW_ENABLED=true
cd ../shoplab-eval && uv run python -m shoplab_eval rerank-compare --golden golden.jsonl --chat-url http://127.0.0.1:8080 --limit 5 --ks 1 3 5
```

(`--golden` es obligatorio aquí: el valor por defecto apunta a una ruta que no existe en este montaje.) El comando termina con código 1 si algún caso no
pasó por el reranker.

## Despliegue en el clúster: `make up` hoy no incluye el servicio

Comprobado en shoplab-infra (`main`, `9d7b88b`): el clúster de dev ya corre `chat-service:v0.5.0` (el job de despliegue del chat
actualizó el tag), pero con el reranking apagado. **No existe `rerank-service` en el clúster**: no hay `apps/rerank-service/` (el
ApplicationSet crea una aplicación por cada `apps/*/overlays/dev`, así que bastaría añadir esa carpeta) y el CI de
`shoplab-rerank-service` corre con `publish-image: false`, por lo que no hay imagen en GHCR que desplegar. Es trabajo de LAB-123.

## Release de `shoplab-rerank-service` (cómo se llegó al primer tag)

El workflow `release-please` de `main` falló dos veces por causas de configuración del repo nuevo, no del código:

1. Faltaba el secreto `RELEASE_PLEASE_TOKEN` (los demás repos lo tienen): el paso de guarda del workflow falla con un mensaje claro.
2. Con el secreto puesto, release-please falló con 403 `Resource not accessible by personal access token` al crear la rama
   `release-please--branches--main`: el PAT, de tipo fine-grained, no incluía el repositorio nuevo. Se añadió el repo al token
   (Contents y Pull requests en escritura) y el workflow se relanzó; resultado: `v0.1.0`.

Para el siguiente servicio nuevo: crear el secreto **y** añadir el repo al PAT antes de fusionar el primer PR.

## Pendiente

- Decidir qué hacer con la medición (otro modelo, otros parámetros o más casos; ver "Decisión"). Mientras tanto el reranking
  sigue apagado por defecto.
- Probar el paso 3 del `quickstart.md` (reranker detenido) contra el chat real.
- Revisión humana de `golden.jsonl` antes de apoyar decisiones en estas cifras.
- Despliegue en el clúster (LAB-123): `apps/rerank-service/overlays/dev` en `shoplab-infra`, publicar la imagen en GHCR (hoy
  `publish-image: false`), límites de CPU, réplicas.
- Cerrar LAB-38 en Jira solo con confirmación expresa de la persona.
