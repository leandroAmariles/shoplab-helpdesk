# Plan: el CI del frontend instala shoplab-contracts (LAB-153)

## Causa del 401 (FR-001)

El paso `npm ci` de `angular-app.yml` no define `NODE_AUTH_TOKEN`, que es lo que lee `.npmrc`. El CI del monorepo sí lo
definía; se perdió al extraer el workflow reutilizable (LAB-109). El paquete es público, así que no hacen falta
secretos nuevos ni cambios de ajustes (a confirmar en el CI).

## Fallos ocultos detrás de la instalación

1. Las pruebas se lanzaban con `--browsers=ChromeHeadless`; el proyecto usa Vitest y la opción exige otro paquete.
2. El `Dockerfile` montaba el secreto `node_auth_token`; `publish-image.yml` envía `github_token`.
3. Trivy: `dompurify` 3.4.18 tiene CVE-2026-144292 (HIGH). Se sube a 3.5.1.
4. DOMPurify 3.5 declara que la limpieza puede devolver `null`: se muestra el texto escapado, nunca HTML sin sanear.

## Cambios

| Repositorio | Cambio |
|---|---|
| `shoplab-ci` | `angular-app.yml`: `NODE_AUTH_TOKEN` al instalar, permisos de solo lectura en `verify`, comando de pruebas |
| `shoplab-frontend` | nombre del secreto en `Dockerfile`, `dompurify`, renderizador y su prueba |

`shoplab-frontend` es el único consumidor de `angular-app.yml` (FR-005).

## Orden de publicación

`shoplab-ci` primero y mover la etiqueta `v1`; después el PR del frontend, que usa `@v1`. La etiqueta `v1` también la
necesita LAB-155: al moverla, comprobar qué contiene `main` de `shoplab-ci`.
