# Research: LAB-155

Datos tomados de los logs de GitHub Actions y del código en `origin/main` el 2026-12-07
(`chat-service` c4ab74e, `retrieval-service` f18c791).

## D-1. Los tres hallazgos

| Repo | Hallazgo | Dónde | Introducido |
|---|---|---|---|
| chat | `Optional<QueryRewriteFallbackReason>` como tipo de parámetro | `RewrittenQueryPlan.single(...)` | LAB-37 (#12) |
| chat | `Optional` comparado con `null` | constructor compacto de `RewrittenQueryPlan` | LAB-37 (#12) |
| retrieval | `jdbc.getDataSource()` puede ser `null` | `JdbcLexicalSearchAdapter.java:116` | LAB-35 (#17) |

## D-2. Corrección en chat-service

- **Decision**: el componente `fallbackReason` pasa a ser `@Nullable QueryRewriteFallbackReason`; `null` significa "sin
  respaldo".
- **Rationale**: elimina los dos hallazgos a la vez y coincide con `ChatMetricsPort.recordQueryRewrite`, que ya usa
  `null` con ese significado. La respuesta de la vista previa de recuperación no cambia.
- **Alternatives**: añadir `NONE` al enum (obliga a traducir `NONE` en métricas y en la respuesta HTTP); suprimir la
  inspección (prohibido por FR-001).

## D-3. Corrección en retrieval-service

- **Decision**: `Objects.requireNonNull(jdbc.getDataSource(), <mensaje>)`.
- **Rationale**: falla al arrancar con un mensaje claro, como ya fallaría hoy, sin cambiar la firma del constructor.
- **Alternatives**: inyectar `DataSource` (cambia la firma y las pruebas que la usan sin aportar más).

## D-4. Por qué llegaron a main (FR-004)

Dos causas, ambas comprobadas:

1. `main` no está protegida y sin rulesets en los dos repositorios. Se fusionaron PRs con `verify` en rojo:
   `chat-service` #12 y #10, `retrieval-service` #18.
2. En los PR, la acción de Qodana corre con `pr-mode: true` (`--commit <base>`) y solo informa problemas nuevos; en
   `main` analiza todo el proyecto. `retrieval-service` #17 pasó con "0 problem detected" y el archivo señalado hoy es
   idéntico en la cabeza de ese PR y en `main`. Además, PRs que no tocan el archivo (`chat` #13, `retrieval` #19)
   salen en verde con `main` roto.

No se determinó por qué el modo PR no vio el hallazgo de #17.

Consecuencia: hacer obligatorio `verify` cumple FR-003, pero **no impide** que un hallazgo así vuelva a llegar a `main`.

Las ejecuciones en rojo de `main` anteriores al hallazgo actual (`retrieval` 46979678689 y 46982739884) fallaron en
Maven por pruebas de `JdbcFilteredVectorStoreIntegrationTests`, arregladas en #19. La de `chat` 46992718935 también
falló en Maven.

## D-5. Que el PR analice lo mismo que main (aprobada)

- **Decision propuesta**: `pr-mode: false` en `shoplab-ci/.github/workflows/java-service.yml`.
- **Rationale**: es la única forma de que el check obligatorio refleje lo que fallará en `main`.
- **Coste**: mueve la etiqueta `v1`, que usan todos los servicios Java. `catalog-service` ya tiene `main` en rojo
  (2026-11-26) y habrá que contar con ello; `gateway` y `eval-service` están en verde.
- **Estado**: aprobada por el responsable el 2026-12-07, como paso aparte con `main` ya en verde. Publicar y mover `v1`
  se confirma antes.

## D-6. Dependencias sin resolver en Qodana ("Java sanity")

- **Observed**: 20 avisos en `chat` y 8 en `retrieval`, severidad Critical en el resumen de sanidad; no cuentan para el
  umbral. En `chat` el IDE rechaza el certificado de `maven.java.net`; su `qodana.yaml` ya dice que
  `java-service.yml` no pasa `GITHUB_TOKEN` a Qodana y por eso excluye `ConstantValue` y `JavadocReference`.
- **Decision**: no se corrige en LAB-155; se propone una incidencia aparte. El análisis completo local (quickstart, 3)
  sirve para ver si queda algo más antes de abrir los PR.
- **Rationale**: arreglarlo puede destapar hallazgos sin relación con este bug y retrasaría LAB-144/145/146.

## D-7. Protección de main

- **Decision**: un ruleset `main-protect` por repositorio, como en `helpdesk` e `infra`, que exige PR y el check
  `pipeline / verify`, sin actores de bypass. Se aplica cuando `main` esté en verde.
- **Rationale**: los PR de release usan `RELEASE_PLEASE_TOKEN` y ejecutan `verify` (#13); los de Dependabot abiertos
  (`chat` #14-#15, `retrieval` #20-#23) tienen `verify` en verde, así que no quedan bloqueados.
- **LAB-152**: añadirá su check de título a este mismo ruleset.
