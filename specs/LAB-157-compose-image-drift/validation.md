# Validación: LAB-157

En local (2026-12-07), antes de abrir el PR.

## Comprobación (SC-001, SC-002)

- Antes del cambio: salida 1, con `retrieval-service` `v0.2.0`/`v0.5.1` y `chat-service` `v0.1.0`/`v0.4.1`.
- Después: salida 0 en 7 imágenes. 6 pruebas unitarias en verde; `ruff`, `actionlint` y el esquema de Dependabot, bien.

## Arranque y extremo a extremo (FR-004, SC-003)

Proyecto compose aparte, con volúmenes nuevos, puertos propios, `.env.example`, límites de memoria y el Ollama que ya
estaba en marcha en el equipo (el contenedor `ollama` de la prueba no hacía nada).

- Carrera reproducida: 40 de 40 rondas simultáneas fallaban; con el bloqueo, 0 de 40.
- Dos arranques desde cero y uno sobre la pila levantada: `up -d --wait` salió con 0.
- Las 8 comprobaciones de `scripts/test-e2e.sh`, con los puertos redirigidos, en verde en las dos rondas.

**Sin verificar**: `make up-all` y `make test-e2e` tal cual (dev ocupa sus puertos), la descarga de modelos en un
Ollama nuevo, una conversación real con las versiones nuevas y la ejecución del workflow en GitHub.
