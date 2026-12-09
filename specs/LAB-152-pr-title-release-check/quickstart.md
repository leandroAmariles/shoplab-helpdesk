# Guía de validación: LAB-152

Requisitos: los PR de código fusionados en los cinco repos y los ajustes de `contracts/main-ruleset.md` aplicados.

1. **Check en rojo**: en cada repo, abrir un PR de prueba titulado `LAB-35 feat(x): y`. El check `pr-title` sale en rojo con el mensaje
   `must follow type(scope): [LAB-<n>] description` y el botón de fusionar está bloqueado.
2. **Check en verde**: cambiar el título a `feat(x): [LAB-35] y`; el check se reevalúa (evento `edited`) y queda en verde.
3. **Cambio rompedor**: `feat(x)!: [LAB-35] y` pasa.
4. **Mensaje en `main`**: fusionar un PR de un solo commit cuyo commit se llame `LAB-35 feat(x): y` y cuyo título sea
   `feat(x): [LAB-35] y`; `git log -1` en `main` debe mostrar el título del PR, no el del commit.
5. **PR automáticos**: el siguiente PR de release se titula `chore(main): [LAB-100] release <versión>` y el check queda en verde;
   un PR de Dependabot (`chore(deps): bump …`) también.
6. **Ajustes**: `gh api repos/leandroAmariles/shoplab-<repo> --jq '.squash_merge_commit_title'` → `PR_TITLE` en los cinco, y
   `gh api repos/leandroAmariles/shoplab-<repo>/rulesets` lista `main-protect` con `pipeline / verify` y `pr-title`.
7. **eval-service**: dev ejecuta `eval-service:v0.1.1` (`kubectl -n shoplab-dev get deploy eval-service`), que contiene `1366dcd`.
