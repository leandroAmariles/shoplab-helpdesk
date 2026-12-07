# Data Model: LAB-143

No hay datos persistidos ni esquemas. Las dos entidades de la especificación:

## Clave privada de despliegue

| Atributo | Valor |
|---|---|
| App | `shoplsb-deploy` (ID 5481545) |
| Archivo local | `shoplsb-deploy.2026-11-25.private-key.pem`, movido a `~/.ssh/` el 2026-12-07 |
| Generada | 2026-11-25 |
| Vigente | sí; no se rota |
| Configurada en | ver [research.md](research.md), apartado 4 |

Estados del archivo local: `en el repositorio` -> `retirado` (borrado o movido fuera de cualquier repositorio). La
transición necesita confirmación del responsable.

## Reglas de ignorado

| Archivo | Versionado | Reglas para claves |
|---|---|---|
| `.gitignore` | sí | ninguna hoy; se añaden `*.pem` y `*.private-key.pem` |
| `.git/info/exclude` | no | `*.private-key.pem`; no se toca |
