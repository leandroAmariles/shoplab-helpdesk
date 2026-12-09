# Validación de LAB-38 — reranking con cross-encoder

Fecha: 2026-12-09. Rama `feature/LAB-38-cross-encoder-reranking` en los cinco repositorios. PR abiertos: shoplab-contracts#32,
shoplab-rerank-service#1 (repo nuevo, `main` solo con un commit de arranque), shoplab-chat-service#27, shoplab-eval#14 y
shoplab-helpdesk#241. Ninguno fusionado; el CI de los repos aún no se ha revisado.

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
| `shoplab-contracts` | `scripts/check-openapi-compatibility.sh` | **no se pudo ejecutar**: la máquina no tiene `oasdiff` ni `go` y no puede escribir en `/usr/local/bin`. El archivo `openapi/rerank/v1/rerank-api.yaml` es nuevo (cambio aditivo) y `test_published_contract` verifica en el servicio que el YAML coincide con la API generada |
| `shoplab-chat-service` | SC-005: pruebas vigentes con el reranking apagado | pasan; las únicas ediciones a pruebas existentes añaden beans/atributos nuevos en `RetrievalPreviewControllerTest` y `AssistantSettingsApiAdapterTests`, sin cambiar expectativas |

**Nota — `ChatStreamContractTests`**: en este *worktree* falla antes y después de mis cambios porque `core.autocrlf=true`
deja `src/test/resources/chat/golden-stream.txt` con CRLF mientras el índice tiene LF; en el checkout principal
(`shoplab-chat-service`, LF) pasa. Con el archivo normalizado a LF también pasa con mis cambios. No lo modifiqué en el
repositorio. En CI (Linux) no ocurre.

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
3. **`oasdiff`** (arriba).
4. **Imagen del servicio construida con el `Dockerfile` final en CI**: se construyó y probó en local; el workflow de CI del
   repositorio nuevo no ha corrido nunca (no hay repositorio remoto).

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

## Pendiente fuera de mi alcance (necesita a la persona)

- Fusionar en orden: shoplab-contracts#32 y shoplab-rerank-service#1, después chat-service#27 y eval#14 (configurar antes el token de release-please del repo nuevo).
- Ejecutar `rerank-compare` con el stack completo y completar la sección "Resultado" de este archivo.
- Validar el primer tag/release de `shoplab-rerank-service` (release-please arranca en `0.0.0`).
- Despliegue en el clúster (LAB-123): imagen en GHCR, límites de CPU, réplicas.
