# Base de conocimiento: políticas y FAQs

El corpus de políticas y preguntas frecuentes de ShopLab vive en [`data/kb/`](../data/kb). Es el contenido sobre el que
el asistente responderá a los clientes; la ingesta y la búsqueda llegan en historias posteriores de F1. ShopLab es una
tienda ficticia: las políticas son inventadas pero verosímiles y no son asesoramiento legal.

## Contenido

24 documentos en español, repartidos en cinco temas. En cada tema, un documento es la FAQ y el resto son políticas.

| Tema (`topic`) | Documentos | Con PDF |
|---|---|---|
| `shipping` (envíos) | 5 | 01, 02 |
| `returns` (devoluciones) | 5 | 01, 03 |
| `warranty` (garantías) | 4 | 01, 02 |
| `payments` (pagos) | 5 | 01, 02 |
| `privacy` (privacidad) | 5 | 01, 03 |

- `INDEX.md` lista cada documento con su tema, título, tipo y formatos.
- `REVIEW.md` registra la revisión manual de cada documento (revisor y fecha).
- El Markdown es la fuente; el PDF se genera a partir de él y, si difieren, prevalece el Markdown.

## Convención

- **Nombre**: `<tema>-NN-<slug>.md`, con tema y slug en inglés (`returns-01-return-policy.md`). El PDF comparte nombre.
- **Front matter**: `title`, `topic`, `type` (`policy` o `faq`), `language: es` y `scope`.
- **Secciones** de una política: `Alcance`, `Cómo funciona`, `Plazos y costos`, `Casos especiales`, `Contacto`. Una FAQ
  tiene `Alcance`, una sección `## ¿Pregunta?` por entrada y `Contacto`.
- **Caracteres**: solo latin-1 (sin comillas tipográficas, guiones largos ni emojis). Importes con formato `R$ 19,90`.
- **Datos personales**: ninguno. Los correos son solo `@shoplab.example` y no se publican teléfonos.
- **Valores**: plazos, importes y condiciones salen de una única tabla de valores canónicos
  ([`corpus-facts.md`](../specs/LAB-18-kb-policies-faqs-corpus/contracts/corpus-facts.md)) y se copian sin variar; los
  métodos de pago y los estados de pedido son los del dataset de Olist.

El contrato completo del formato está en
[`corpus-format.md`](../specs/LAB-18-kb-policies-faqs-corpus/contracts/corpus-format.md).

## Añadir o cambiar una política

1. Crea o edita el `.md` en `data/kb/` siguiendo la convención. Si cambias un plazo o un importe, cámbialo antes en
   `corpus-facts.md` y revisa todos los documentos que lo citan.
2. Añade o actualiza su fila en `data/kb/INDEX.md` y en `data/kb/REVIEW.md` (estado `pending`).
3. Si el documento tiene PDF, regéneralo (ver abajo).
4. Ejecuta la validación y pide la revisión manual; al revisarlo, pasa su fila de `REVIEW.md` a `reviewed` con revisor y
   fecha (`YYYY-MM-DD`).

El corpus admite entre 20 y 30 documentos. Cualquier cambio en un documento ya revisado devuelve su fila a `pending`.

## Herramientas

Desde `data/kb-tools/` (requiere [`uv`](https://docs.astral.sh/uv/)):

```bash
uv sync
uv run kb-tools build-pdf             # genera los PDF desde el Markdown (reproducible)
uv run kb-tools build-pdf --check     # falla si algún PDF está desactualizado
uv run kb-tools validate              # valida el corpus
uv run kb-tools validate --require-reviewed   # además exige la revisión manual de todos los documentos
```

El CI ejecuta `ruff` y `pytest` en `data/kb-tools`, y una de las pruebas valida el corpus real con
`--require-reviewed`: un PR que toque el corpus no pasa hasta que todos los documentos estén revisados. Las reglas
(`KB001` a `KB011`) están en [`data/kb-tools/README.md`](../data/kb-tools/README.md).

## Subir documentos desde la aplicación

La base de conocimiento la gestiona `retrieval-service` (LAB-129), con su propia base de datos; el gateway le envía
`/api/documents` y `/api/knowledge`. Desde LAB-25 (ADR-0021) un documento del corpus se carga desde la pantalla
**Documentos** (`/documentos`), sin comandos:

1. Elige uno o varios PDF o Markdown (o arrástralos). Cada archivo admite hasta 10 MB y se suben de uno en uno, con
   el porcentaje enviado y luego «Procesando…» mientras se trocea.
2. Al terminar, la subida indica los chunks generados y si **actualizó** un documento con el mismo nombre (lo
   reemplaza; no se duplica).
3. La lista de la base de conocimiento muestra cada documento con su estado: **Pendiente** (se están calculando sus
   embeddings), **Indexado** (el asistente ya puede citarlo) o **Error** (con la causa). Mientras haya pendientes, la
   lista se actualiza sola.

El archivo de `data/kb/` sigue siendo la fuente: si cambias una política, cámbiala aquí primero (con su revisión) y
después vuelve a subirla. Un documento en **Error** por una caída del modelo de embeddings se reindexa solo; si el
documento está mal (sin texto, dañado), la subida lo rechaza con la causa y no guarda nada.

## Búsqueda híbrida (LAB-35)

La búsqueda normal compara significado y falla con lo que el cliente escribe literal: un plazo (`30 días`), un precio
(`R$ 39,90`), un estado (`invoiced`) o el nombre de una política. El modo híbrido suma una segunda búsqueda por texto
completo de PostgreSQL y fusiona las dos listas con Reciprocal Rank Fusion
([ADR-0038](adr/0038-busqueda-hibrida-tsvector-rrf.md)). No hay que reindexar nada para usarlo.

| Qué | Valor |
|---|---|
| Pedirlo | `searchMode=HYBRID` en `GET /api/knowledge/search` o `/api/knowledge/products/search`. Sin el parámetro (o con `VECTOR`) la respuesta es la de siempre. Cualquier otro valor responde `422 SLHD_RETR_00015`. |
| En el chat | `SHOPLAB_CHAT_RAG_SEARCH_MODE=hybrid` (por defecto `vector`). Los umbrales de similitud siguen leyendo el coseno. |
| Ajustes del servicio | `shoplab.retrieval.hybrid.*`: constante `rrf-k` (60), `candidate-multiplier` (4), tiempo máximo por rama (`branch-timeout`, 5 s) y largo máximo de la consulta léxica. |
| Respuesta | Se suman `mode`, `degraded`, `degradationReason`, `vectorCandidates`, `lexicalCandidates` y, por resultado, `fusedScore` y `branches` (`VECTOR`, `LEXICAL` o ambas). `score` sigue siendo el coseno (también para lo que solo encontró el texto) y vale `0` únicamente si la búsqueda está degradada por falta de embedding. |
| Si el modelo de embeddings falla | Responde solo el texto completo con `degraded=true`; si falla el texto completo, responde solo el vectorial. |

**Qué no hace.** No usa raíces de palabras: `devolución` no encuentra `devoluciones` por sí solo (eso lo cubre la rama
vectorial). Tampoco es BM25: PostgreSQL ordena con `ts_rank_cd`.

### Cómo leer la comparación de evaluación

`shoplab-eval retrieval --search-mode hybrid` mide la recuperación con el mismo dataset y las mismas métricas que el modo
vectorial (hit rate@k, recall@k y MRR); el modo queda guardado en el historial como `retrieval_config.search_mode` y
`compare` lo muestra como diferencia entre ejecuciones. Para medir el chat completo, se arranca el servicio con
`SHOPLAB_CHAT_RAG_SEARCH_MODE=hybrid` y se ejecuta `quality`. El conjunto `golden-lexical.jsonl` (preguntas con un término
literal y paráfrasis de control) se valida con `validate --focused` y sirve para comprobar que el modo híbrido gana en lo
literal sin perder en lo semántico. Los resultados medidos están en
[`specs/LAB-35-hybrid-search/validation.md`](../specs/LAB-35-hybrid-search/validation.md).

## Qué no incluye

Respuestas del asistente con citas (las da `chat`); varios idiomas; y borrar, descargar o editar documentos desde la
pantalla (solo se sube, se reemplaza y se consulta).
