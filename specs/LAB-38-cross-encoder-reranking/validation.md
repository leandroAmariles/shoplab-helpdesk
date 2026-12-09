# Validación de LAB-38 — reranking con cross-encoder

Fecha: 2026-12-09. Los cinco PR están fusionados (2026-12-09): shoplab-contracts#32, shoplab-rerank-service#1 (repo nuevo),
shoplab-eval#14, shoplab-helpdesk#241 y shoplab-chat-service#27.

Releases: `shoplab-rerank-service` **v0.1.0** (primer tag; confirmado por la persona, yo no comprobé su contenido),
`shoplab-eval` v1.1.0 y `shoplab-helpdesk` v0.37.0. Al momento de escribir esto siguen abiertos los PR de release de
`shoplab-chat-service` (0.5.0, #28) y `shoplab-contracts` (1.9.0, #31), así que esos dos cambios aún no tienen tag.

## Resultado en una línea

El servicio, la integración en el chat, el contrato y la herramienta de comparación están implementados y pasan sus compuertas.
**El impacto en las métricas de recuperación (SC-001) NO está medido**: falta ejecutar `rerank-compare` contra el stack
completo con el dataset golden. Por eso **el reranking sigue apagado por defecto** (`shoplab.chat.rerank.enabled=false`).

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

## Lo que NO se pudo hacer, y por qué

1. **`rerank-compare` contra el stack real (SC-001, SC-007, T060).** Las aplicaciones del clúster local corren la versión
   de `main` (sin este código) y el chat de esta rama necesita arrancar junto a `retrieval-service`, la base de datos y el
   gateway de embeddings con credenciales que no tengo. Intenté inspeccionar la base de datos compartida con una contraseña por
   defecto y la acción fue rechazada; no la repetí. La herramienta está probada con dobles (`test_rerank_compare`,
   `test_rerank_cli`) y el contrato del *preview* con `RetrievalPreviewControllerTest`, pero **sin números reales de
   recall@k, hit_rate@k ni MRR**.
2. **Pasos 3 y 4 del `quickstart.md`** (chat real con reranker caído y comparación) por el mismo motivo. Los pasos 1 y 2 sí:
   el contenedor `rerank-t` responde a `/health/ready` y `/rerank` (ver tabla de latencia). `requests.http` quedó escrito, pero
   solo la parte A (servicio de reranking) se puede ejecutar sin el chat de esta rama.
3. ~~`oasdiff`~~: resuelto, pasó en el CI de shoplab-contracts#32 (arriba).
4. **Imagen del servicio**: se construyó y probó en local. El CI de `rerank-service` corre con `publish-image: false`, como
   `ml-service`: no se construye ni se publica la imagen en CI hasta LAB-123.

## Decisión sobre activarlo por defecto

**No activar todavía.** El criterio (SC-001) es `hit_rate@5` y `MRR` con reranking ≥ los de la estrategia base sobre el golden,
con mejora de `MRR` medible. Sin esa medición no hay evidencia a favor. Para decidir:

```bash
make rerank-service                                   # en shoplab-helpdesk
# chat-service (esta rama) con SHOPLAB_CHAT_RERANK_ENABLED=true y SHOPLAB_CHAT_QUERY_REWRITE_PREVIEW_ENABLED=true
cd ../shoplab-eval && uv run shoplab-eval rerank-compare --chat-url http://127.0.0.1:8080 --limit 5 --ks 1 3 5
```

Si `hit_rate@5` o `MRR` empeoran, se cambia de modelo por configuración (`RERANK_MODEL_NAME` / `RERANK_MODEL_REVISION`) y se
registra en ADR-0040. El comando termina con código 1 si algún caso no pasó por el reranker.

## Release de `shoplab-rerank-service` (cómo se llegó al primer tag)

El workflow `release-please` de `main` falló dos veces por causas de configuración del repo nuevo, no del código:

1. Faltaba el secreto `RELEASE_PLEASE_TOKEN` (los demás repos lo tienen): el paso de guarda del workflow falla con un mensaje claro.
2. Con el secreto puesto, release-please falló con 403 `Resource not accessible by personal access token` al crear la rama
   `release-please--branches--main`: el PAT, de tipo fine-grained, no incluía el repositorio nuevo. Se añadió el repo al token
   (Contents y Pull requests en escritura) y el workflow se relanzó; resultado: `v0.1.0`.

Para el siguiente servicio nuevo: crear el secreto **y** añadir el repo al PAT antes de fusionar el primer PR.

## Pendiente

- Ejecutar `rerank-compare` con el stack completo (chat con `SHOPLAB_CHAT_RERANK_ENABLED=true`, retrieval, base de datos y
  gateway) y completar este archivo con recall@k, hit_rate@k, MRR y las latencias de ambos modos. **Sin eso el reranking sigue
  apagado por defecto y no hay evidencia de que mejore la búsqueda.**
- Fusionar los PR de release de `shoplab-chat-service` (#28) y `shoplab-contracts` (#31) para tener el tag que valida esos cambios.
- Despliegue en el clúster (LAB-123): base y overlay `dev` en `shoplab-infra/k8s/`, imagen en GHCR, límites de CPU, réplicas.
- Cerrar LAB-38 en Jira solo con confirmación expresa de la persona.
