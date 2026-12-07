# Validación: LAB-153

En local (2026-12-07, Windows, Node 22.22.3, npm 10.9.8). PR: `shoplab-ci#2` y `shoplab-frontend#9`.

| Comprobación | Resultado |
|---|---|
| Lint | pasa |
| Pruebas | 628 pasan (627 antes de añadir la nueva) |
| Compilación de producción | pasa |
| Trivy `fs`, HIGH y CRITICAL | 1 antes de actualizar `dompurify`, 0 después |
| `actionlint` sobre `angular-app.yml` | sin avisos |
| Etapa final de la imagen, con la compilación local | construye; `GET /` responde 200 (antes de actualizar `dompurify`) |
| Etapa de compilación en Docker con un secreto ficticio | llega al registro y recibe 401: el montaje se lee |

Las dependencias se instalaron desde la caché local de npm, sin credenciales.

**Sin verificar**: `npm ci` con el token del CI, en PR normal y de Dependabot; la imagen completa con un token real; la
publicación y firma en GHCR.
