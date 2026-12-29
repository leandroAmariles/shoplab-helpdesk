# Validación: `catalog-service` con R2DBC (LAB-140)

## PR y orden de merge

1. `shoplab-infra` [#77](https://github.com/leandroAmariles/shoplab-infra/pull/77): `SHOPLAB_PERSISTENCE_MODE=jdbc` en `dev`.
2. `shoplab-catalog-service` [#21](https://github.com/leandroAmariles/shoplab-catalog-service/pull/21) y su release `0.3.0`.
3. `shoplab-helpdesk`: este PR (compose), cuando la imagen `v0.3.0` esté publicada.

## `shoplab-catalog-service`

- `./mvnw -B -ntp verify`: 147 pruebas, 0 fallos (local en Windows y CI en Linux); cobertura de líneas 97,3 %; 0
  violaciones de Checkstyle y PMD.
- Puertos: la misma batería pasa en `jdbc` y en `r2dbc`. API y MCP pasan en los dos modos sin cambiar aserciones; contratos
  y migraciones sin cambios.
- `git grep` de `boundedElastic`/`.block(` en `src/main/java`: solo `BlockingCalls`.
- `dependency:tree`: `com.ongres.scram:scram-client` y `scram-common` 3.3. Trivy sobre el jar: 0 HIGH/CRITICAL.
- `shoplab-infra`: `kubectl kustomize apps/catalog-service/overlays/dev` solo cambia la clave nueva y el hash del
  ConfigMap.

### Comprobaciones pendientes del diseño

- **D-4**: Flyway termina antes de la primera conexión del pool en los dos modos (base vacía, `r2dbc.pool.allocated` 0 al
  arrancar); basta con `spring.flyway.url/user/password`.
- **D-5**: `numeric(10,2)` conserva la escala (`99.90`) y los nulos se leen como nulos.
- **D-6**: base caída y pool agotado llegan como `DataAccessException` (503 `SLHD_CATALOG_00003`); los adaptadores no
  traducen nada.

### Lo que apareció al implementar

- BlockHound detiene la primera carga del contexto de OpenTelemetry si ocurre en un hilo del driver y la clase queda rota
  para toda la JVM. El listener de pruebas solo precarga ese contexto al empezar la primera clase; el envoltorio que pone
  `traceId` en los logs lo registra antes el propio listener de Spring Boot. No se añadió ningún permiso: sigue solo
  `NativePRNG`.
- Qodana no resuelve las dependencias (no tiene credenciales de GitHub Packages) y marcaba los `{@link Mono}` de
  `BlockingCalls`; se cambiaron a `{@code}` sin tocar `qodana.yaml`.

## `shoplab-helpdesk`

- `docker compose -f infra/docker-compose.yml config`: el catálogo recibe `R2DBC_URL` y `SHOPLAB_PERSISTENCE_MODE=r2dbc`.
- **T027**: comprobado una sola vez, junto con `eval`, `chat` y `retrieval` (ver «Entornos»).
- No hay `requests.http`: ningún endpoint cambia.

## Entornos (T027)

Verificación única de los cuatro servicios el 2026-12-29, autorizada por el usuario, con el compose de `origin/main`
(`7abf2be`) y `shoplab-infra` `0819abe`: `make up-all` sobre el PostgreSQL y el Ollama (`bge-m3`, GPU) locales y, después,
`make up OPTIONAL_COMPONENTS=grafana`. Entre ambos se usó `docker stop`, no `make down`: no se borró ningún contenedor ni
volumen.

| Comprobación | Resultado |
|---|---|
| `make up-all`: `catalog-service:v0.3.0` | sano, `Persistence mode: r2dbc`, readiness `UP` (el grupo incluye `r2dbc`), `r2dbc_pool_*` publicadas |
| Listado filtrado, categorías, producto, stock, MCP `searchProducts` y categorías por el gateway | 200 en `r2dbc` |
| Las mismas llamadas con `SHOPLAB_CATALOG_PERSISTENCE_MODE=jdbc` | respuestas idénticas byte a byte; en MCP, el mismo JSON con otro orden de claves |
| `make up`: clúster de `dev` | Argo CD `Synced`/`Healthy`, `v0.3.0` con `Persistence mode: jdbc` y readiness `UP` |
