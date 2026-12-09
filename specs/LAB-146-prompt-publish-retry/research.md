# Research: LAB-146 — Publicar los prompts que faltan aunque Langfuse tarde

Leído en `shoplab-chat-service` (`main` tras LAB-145): `PromptRefresher`, `PromptPublisher`, `CachedPromptCatalog`,
`LangfusePromptClient` y sus pruebas.

## Causa confirmada (FR-001, FR-003)

1. `PromptRefresher.run` carga los prompts al arrancar y **solo ahí** calcula cuáles faltan (resultado `MISSING`) y
   llama a `PromptPublisher.publishMissing`.
2. Con Langfuse caído, `LangfusePromptClient` convierte el error de conexión en `FetchOutcome.FAILED` (nunca en
   `MISSING`), que es lo correcto (FR-003). Resultado: la lista de faltantes está vacía y no se publica nada.
3. El refresco periódico (`refreshInBackground`) solo llama a `catalog.refreshAll()`: cuando Langfuse vuelve, los
   prompts que no existen salen `MISSING` en cada pasada, pero nadie los publica. Hasta reiniciar el pod se sirven los
   textos por defecto.
4. El aviso de `PromptPublisher` («se reintenta en el próximo arranque») describe ese defecto (FR-006).

Confirmado además en dev el 2026-12-09: al reanudar con `make up`, chat-service arrancó antes que Langfuse y los dos
prompts de LAB-144 no se publicaron hasta reiniciar el servicio.

## Decisión 1 — Publicar los faltantes en cada pasada del refresco

Cada pasada (la del arranque y las periódicas) hace lo mismo: `refreshAll()` → los prompts con resultado `MISSING` →
`publishMissing` → `refresh` de los creados. Con `publishMissing` desactivado, no se publica nunca (US2 escenario 3).

- No hay estado nuevo ni temporizador nuevo: se reutiliza el intervalo del refresco (`refresh-interval`, 60 s).
- **SC-001**: Langfuse vuelve → la siguiente pasada publica (≤ 1 intervalo) y la siguiente carga la versión publicada.
  Máximo 2 intervalos, como pide la spec.
- **FR-002 / US2**: `PromptPublisher` ya comprueba antes de crear la etiqueta `latest`, que Langfuse pone en la versión
  más nueva de todo prompt que existe. Un prompt que existe sin la etiqueta de producción no se toca. No cambia.
- **FR-003**: solo `MISSING` (404 de Langfuse) dispara la publicación; `FAILED` nunca.

**Alternativas descartadas**: un temporizador de reintento aparte (más piezas para el mismo resultado, principio VII);
publicar desde el hilo de petición o al primer uso (acopla el chat a Langfuse, rompe FR-004); reiniciar el pod con la
sonda de salud (síntoma, no causa).

## Decisión 2 — Una sola pasada a la vez

`scheduleWithFixedDelay` ya impide que el planificador lance dos pasadas a la vez, pero la pasada se suscribe sin
bloquear, así que una pasada lenta (Langfuse con tiempos de espera) y la siguiente pueden solaparse, y la siembra del
arranque corre en segundo plano. Dos pasadas solapadas pueden crear dos versiones del mismo texto. Se protege con un
`AtomicBoolean`: si hay una pasada en curso, la nueva se omite y se registra a nivel debug.

**Varias réplicas**: cada réplica comprueba `latest` justo antes de crear; queda una ventana de milisegundos entre la
comprobación y la creación. Langfuse no ofrece creación condicional, y el resultado de perder la carrera es una versión
duplicada con el mismo texto, que no cambia las respuestas ni pisa nada. Se documenta como riesgo aceptado.

## Decisión 3 — Registro sin ruido (FR-006, caso límite)

- El aviso del publicador pasa a decir que se reintenta en el siguiente refresco, y se limita con
  `KeyedWarnThrottle` (una vez cada 5 minutos por prompt), igual que los avisos del catálogo. Un fallo permanente de
  permisos no escribe una línea cada 60 s.
- El aviso de arranque con Langfuse caído ya existe y es único.

## Lo que no cambia

El conjunto de prompts, el endpoint de Langfuse, las propiedades (`publish-missing` sigue en `false` por defecto), las
respuestas del chat y el arranque (FR-004: los errores de publicación se registran y se tragan).
