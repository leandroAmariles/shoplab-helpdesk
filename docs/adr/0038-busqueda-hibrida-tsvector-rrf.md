# ADR-0038: Búsqueda híbrida con texto completo de PostgreSQL y fusión RRF

- Estado: aceptado
- Fecha: 2026-12-02

## Contexto

La búsqueda de `retrieval-service` era solo vectorial ([ADR-0002](0002-postgres-pgvector.md)): compara el significado
de la pregunta con el de cada fragmento. Funciona con paráfrasis, pero falla con lo que el cliente escribe literal: un
plazo (`30 días`), un precio (`R$ 39,90`), un estado (`invoiced`) o el nombre de una política. Esos fragmentos existen en
el índice y aun así no suben. LAB-35 pide sumar una búsqueda por texto completo, fusionar las dos listas y demostrar con
las métricas de LAB-29 que mejora.

Restricciones de partida: nada de motor externo (ADR-0002), los fragmentos ya indexados deben ser buscables sin volver a
calcular embeddings, y el comportamiento vectorial vigente no puede cambiar para quien no pide el modo híbrido.

## Decisión

- **Representación léxica en una tabla auxiliar** `retrieval.chunk_lexical (chunk_id, content_tsv)` con índice GIN,
  mantenida por un disparador sobre `retrieval.chunk`. La migración `V8` la rellena con un `INSERT ... SELECT`. Medido con
  33.151 fragmentos: **185 s** y +170 MB de índices HNSW con una columna nueva en `chunk`, frente a **0,9 s** y GIN en
  74 ms con la tabla auxiliar, sin tocar `chunk` ni sus índices vectoriales.
- **Configuración `shoplab_fts`**: diccionario `simple` con palabras vacías en español y normalización explícita de
  tildes (`lexical_normalize`) tanto al indexar como al consultar. Sin *stemming*: el corpus mezcla español, portugués e
  inglés y un *stemmer* de un solo idioma deformaría los otros dos. Los números y las siglas se conservan tal cual.
- **Consulta léxica construida en SQL** con el propio analizador de PostgreSQL, con los lexemas como parámetros y sin
  concatenar texto del cliente; el orden de la rama sale de `ts_rank_cd`. No es BM25: PostgreSQL no lo implementa.
- **Fusión RRF en Java** (función de dominio pura, `k = 60`, desempate por mejor posición y luego por clave) sobre dos
  consultas en paralelo, cada una con su tiempo máximo. Los filtros de metadatos se aplican en las dos ramas.
- **Contrato aditivo**: parámetro opcional `searchMode` (`VECTOR` por defecto, `HYBRID`) y campos opcionales de
  respuesta (`mode`, `degraded`, `degradationReason`, `vectorCandidates`, `lexicalCandidates`, `fusedScore`,
  `branches`). Sin `searchMode` la respuesta es idéntica byte a byte a la anterior.
- **Degradación**: si el modelo de embeddings falla, se agota o excede su presupuesto, responde solo la rama léxica con
  `degraded = true`; si falla la rama léxica, responde la vectorial. Un vector con dimensión incorrecta nunca se degrada
  (es un defecto de configuración). El error de la rama vectorial por la base de datos se propaga.
- **Modo del chat por configuración** (`shoplab.chat.rag.search-mode`, por defecto `vector`). Los umbrales de
  similitud siguen leyendo el coseno (`score`); con contexto degradado no se aplican porque no hay coseno.
- **Valor por defecto en dev** condicionado a la evidencia de evaluación (`specs/LAB-35-hybrid-search/validation.md`).

Alternativas descartadas:

- **Columna `tsvector` en `chunk`**: medida arriba; incumple no interrumpir el servicio ni inflar el HNSW.
- **Una sola consulta SQL con `FULL OUTER JOIN`**: no permite tiempo máximo, métricas ni degradación por rama.
- **Motor externo (Elasticsearch, OpenSearch)**: contradice ADR-0002 y añade un almacén más.
- **Fusionar en `chat-service`**: duplicaría la lógica para `shoplab-eval`.
- **`unaccent`**: extensión no inmutable; su ausencia rompería el arranque como ya ocurrió con `vector`.

## Consecuencias

- Cada fragmento nuevo o actualizado cuesta una escritura más (la fila léxica); a la escala actual es irrelevante.
- La rama léxica no encuentra variantes de una palabra (`devolución` ≠ `devoluciones`): ese hueco lo cubre la vectorial,
  y la comparación de LAB-35 mide si hace falta algo más.
- Una petición híbrida usa dos conexiones del *pool* a la vez.
- Para el catálogo se ignoran los términos que repite el texto de todos los productos (`stock`, `precio`...); los
  filtros de metadatos cubren esa intención.
- El comportamiento vectorial no cambia, de modo que el modo híbrido puede activarse o apagarse por entorno sin
  desplegar de nuevo.
- Las métricas nuevas (`retrieval.search.hybrid*`, `shoplab.chat.retrieval.search`) tienen etiquetas acotadas y nunca
  llevan texto de consultas.
