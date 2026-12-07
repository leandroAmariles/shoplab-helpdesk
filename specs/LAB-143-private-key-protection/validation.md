# Validación: LAB-143

Ejecutada el 2026-12-07 sobre la rama `fix/LAB-143-private-key-protection`, antes del commit.

| Comprobación | Resultado |
|---|---|
| Línea base en clon sin reglas locales | falla como se esperaba: los 3 `.pem` quedan preparados |
| Mismo clon tras el cambio | 3 de 3 ignorados por `.gitignore`; solo se prepara `.gitignore` |
| `git check-ignore -v prueba.private-key.pem` | `.gitignore:32:*.private-key.pem` |
| `.pem` o `.key` versionados | ninguno |
| Historial, por nombre y por cabecera de clave privada | sin resultados |
| `.pem` en la carpeta de trabajo | solo 3 `certifi/cacert.pem` (públicos) dentro de `.venv` |
| Clave | movida a `~/.ssh/`; acceso para el usuario, SYSTEM y Administradores |
| Secreto `DEPLOY_APP_PRIVATE_KEY` | presente en los 6 repositorios |
| LAB-143 | comentario 10040 con la decisión de no rotar y la evidencia |

La primera línea base no era válida: git en Windows rechaza `/dev/null` como `core.excludesFile`. Se corrigió
`quickstart.md` y se repitió.

## Pendiente

- T009: el siguiente despliegue a `dev` de un servicio termina bien (SC-004).
- Fusión del PR. El criterio 2 del bug vale para `main` solo tras la fusión.

No hay endpoints HTTP nuevos ni modificados: no se genera `requests.http`. No hay propiedades de configuración nuevas.
