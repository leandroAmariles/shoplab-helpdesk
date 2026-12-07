# Plan: make up-all usa las mismas versiones que dev (LAB-157)

## Causas

1. Las versiones del compose se actualizan a mano y nada avisa: dev declara `chat-service` `v0.4.1` y
   `retrieval-service` `v0.5.1`; el compose tenía `v0.1.0` y `v0.2.0`.
2. Al probar `up --wait` sobre volúmenes nuevos aparecieron dos fallos que impedían cumplir FR-004:
   - Las inicializaciones de base de datos cambian a la vez los permisos de la misma base: `tuple concurrently updated`.
   - `litellm-bootstrap` termina bien, pero nadie declara que espera su final y `--wait` lo cuenta como fallo.

## Cambios

| Requisito | Cambio |
|---|---|
| FR-001 | `infra/docker-compose.yml`: versiones de dev |
| FR-002 | `scripts/check_compose_images.py`, con pruebas; mira el compose y `.env.example` |
| FR-003 | Workflow `compose-images`: diario, a mano y en cada cambio del compose; `make check-images` |
| FR-004 | Bloqueo `pg_advisory_lock` en los scripts `*-db-init.sh`; `retrieval-service` y `chat-service` esperan a `litellm-bootstrap` |

## Decisiones

- La comprobación **no** entra en `ci-gate`: dev cambia en otro repositorio y bloquearía PR sin relación.
- Dependabot deja de proponer las imágenes propias (`leandroamariles/*`): sigue la última release, no lo que corre dev.
- Salida 0 si coinciden, 1 si difieren y 2 si no se pudo comparar.

## Fuera de alcance

- `.env.example` fija versiones de imágenes de terceros distintas de las del compose (por ejemplo, LiteLLM).
- Cuando dev despliegue una versión nueva, el compose se actualiza a mano tras el aviso.
