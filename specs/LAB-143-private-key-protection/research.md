# Research: LAB-143

Comprobaciones del 2026-12-07. Solo se consultaron nombres de archivos, de secretos y de variables; la clave no se abrió.

## 1. Dónde poner la regla

- **Decision**: `*.pem` y `*.private-key.pem` en el `.gitignore` de la raíz.
- **Rationale**: un patrón sin `/` aplica en la raíz y en cualquier subcarpeta. El `.gitignore` versionado tiene
  prioridad sobre `.git/info/exclude`, así que `git check-ignore -v` lo señalará aunque la regla local siga. La segunda
  línea es redundante para git, pero la pide el bug y deja clara la intención.
- **Alternatives considered**: `core.excludesFile` o `.git/info/exclude` (son locales: es el defecto actual); hook de
  pre-commit (hay que instalarlo en cada clon); herramienta de detección de secretos (fuera de alcance; CI ya ejecuta
  Trivy con el escáner `secret`).

## 2. Archivos versionados o presentes en el historial

- **Decision**: no hace falta reescribir historial ni rotar.
- **Evidence**: `git ls-files '*.pem' '*.key'` no devuelve nada; `git log --all -- '*.pem' '*.key'` no devuelve commits;
  la búsqueda por contenido de cabeceras de clave privada (`git log --all -G`, `git grep`) tampoco.

## 3. A qué App pertenece la clave

- **Decision**: es la App de despliegue. Su nombre real es `shoplsb-deploy`.
- **Evidence**: el autor de los despliegues en la actividad de `shoplab-infra` es `shoplsb-deploy[bot]` (13 entradas);
  no existe el usuario `shoplab-deploy[bot]`. La documentación usa `shoplab-deploy`, que no coincide.
- **Limit**: no se comprobó la huella de la clave contra la lista de claves de la App (solo visible en su configuración).

## 4. Dónde está configurada la credencial

| Repositorio | Secreto `DEPLOY_APP_PRIVATE_KEY` | Actualizado |
|---|---|---|
| `shoplab-helpdesk` | entorno `dev` (ya sin job de despliegue que lo use) | 2026-10-26 |
| `shoplab-gateway` | repositorio | 2026-11-25 |
| `shoplab-retrieval-service` | repositorio | 2026-11-25 |
| `shoplab-chat-service` | repositorio | 2026-11-26 |
| `shoplab-eval-service` | repositorio | 2026-11-26 |
| `shoplab-catalog-service` | repositorio | 2026-11-26 |

- **Decision**: borrar el archivo local no interrumpe ningún despliegue: los flujos leen el secreto de GitHub.
- **Consequence**: GitHub no permite leer un secreto guardado. Un repositorio nuevo necesitará generar otra clave en la
  App (admite varias a la vez).

## 5. Hallazgo fuera de alcance

La variable `DEPLOY_APP_ID` de `shoplab-gateway` vale `CLS` (actualizada el 2026-11-25 a las 20:16 UTC); en los demás
servicios vale `5481545`. El único despliegue del gateway (`v0.1.0`) fue anterior a ese cambio, así que es probable que
el siguiente falle. No lo corrige LAB-143.
