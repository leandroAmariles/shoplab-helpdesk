# Validación: LAB-137

Fecha: 2026-12-29. Pull requests: [shoplab-infra#75](https://github.com/leandroAmariles/shoplab-infra/pull/75),
[shoplab-chat-service#40](https://github.com/leandroAmariles/shoplab-chat-service/pull/40) y el de este repositorio.

## Resultado de cada «A comprobar» ([research](research.md))

| Punto | Resultado | Prueba en `shoplab-chat-service` |
| --- | --- | --- |
| D-3: el proxy implementa `Wrapped` y el bucle llega al driver; cerrar la conexión física con una sentencia en curso completa; destruir después el envoltorio no falla | Confirmado: la sentencia desaparece de `pg_stat_activity` con el bloqueo aún puesto, en menos de 2 s | `MemoryReadCancellationTests` |
| D-3: 200 ciclos de cancelar y reutilizar, y varias cancelaciones seguidas, con pool de tamaño 1 | Ninguna sentencia posterior cancelada; `r2dbc.pool.acquired == 0` | `MemoryReadCancellationTests` |
| D-3: cortar la conexión HTTP antes del primer evento cancela la lectura | Confirmado; la respuesta consta una vez como `cancelled` (métrica y traza) y no como fallo de memoria | `ChatCancellationIntegrationTests` |
| D-5: la clave duplicada de `promoted_case_id` llega como `DuplicateKeyException` | Confirmado. No hizo falta el respaldo por nombre de restricción y no se añadió | `R2dbcModeFeedbackStorePortTests` |
| D-5: concurrencia determinista (dos valoraciones, dos promociones, mismo `caseId`) | Igual en los dos modos | `FeedbackStorePortContractTests` |
| D-6: tipos en los dos sentidos, `String[]` vacío incluido | Sin diferencias | `CrossModeTests` |
| D-7: SSE idéntico entre modos con `conversationId` | Idéntico salvo `turnId` (fuentes, tokens, `done`, segundo turno y error al guardar) | `ChatStreamModeEquivalenceTests` |
| D-7: sin bloqueos nuevos al seguir en un hilo del driver | La suite entera pasa bajo BlockHound; el único permiso nuevo es `NativePRNG$RandomIO#implNextBytes` | suite completa |
| D-8: métrica de `r2dbc.query` sin valores de parámetros | `r2dbc_query_seconds_*` en `/actuator/prometheus` | `QueryObservationTests` |
| D-8: sin starter de OpenTelemetry ni `spring-boot-opentelemetry` | Confirmado en `dependency:tree`; las pruebas de trazas y cabeceras pasan sin cambios | `dependency:tree` |

## `./mvnw -B -ntp verify` (Windows, con Docker)

- 1468 pruebas, 0 fallos. Cobertura de líneas 95,4 % (ramas 88,2 %; persistencia 97,2 % de líneas).
- Checkstyle 0 violaciones, PMD en verde, Trivy (`fs`, HIGH/CRITICAL) 0 hallazgos.
- Sin cambios en `src/test/resources` (contratos y `golden-stream.txt`) ni en `ChatContractBase`. En
  `ChatStreamContractTests` solo cambia la forma de arrancar la base.
- Con `core.autocrlf=true` el `golden-stream.txt` se descarga con CRLF y esa prueba falla en local; se ejecutó con la
  copia de trabajo en LF, sin cambiar el archivo del repositorio.
- Surefire avisa de que mata la JVM de pruebas 30 s después de `System.exit`; el resultado no cambia.

## `dependency:tree`

`r2dbc-postgresql` 1.1.3, `r2dbc-pool` 1.0.2, `r2dbc-proxy` 1.1.7, `scram-client` y `scram-common` 3.3. No aparecen
`spring-boot-starter-opentelemetry` ni `spring-boot-opentelemetry`.

## `dev` (`shoplab-infra`)

`kubectl kustomize apps/chat-service/overlays/dev` añade `SHOPLAB_PERSISTENCE_MODE: jdbc`; lo único más que cambia es
el hash del `ConfigMap`. CI del PR en verde.

## Pendiente (Fase 8, tras la release `v0.7.0` del chat)

- `make up` (clúster, chat en `jdbc`) y `make up-all` (compose, chat en `r2dbc`) con los pasos de
  [quickstart.md](quickstart.md): **no ejecutados**.
- La comprobación `compose-images` de este PR fallará hasta que la release exista y actualice `dev` a `v0.7.0`.
- `requests.http`: no se genera, ningún endpoint cambió.
