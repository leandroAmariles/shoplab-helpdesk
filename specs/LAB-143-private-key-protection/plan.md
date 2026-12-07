# Implementation Plan: Clave privada de despliegue fuera del repositorio

**Branch**: `fix/LAB-143-private-key-protection` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-143-private-key-protection/spec.md`

## Summary

Añadir `*.pem` y `*.private-key.pem` al `.gitignore` versionado, retirar el archivo de la clave de la copia de trabajo
(con confirmación) y registrar en LAB-143 la evidencia y la decisión de no rotar. Detalle de las comprobaciones en
[research.md](research.md).

## Technical Context

**Language/Version**: N/A (configuración de git)

**Primary Dependencies**: git; GitHub CLI solo para verificar nombres de secretos

**Storage**: N/A

**Testing**: comandos de [quickstart.md](quickstart.md), ejecutados antes del cambio (fallan) y después (pasan)

**Target Platform**: cualquier clon de `shoplab-helpdesk`

**Project Type**: higiene del repositorio

**Performance Goals**: N/A

**Constraints**: no mostrar ni copiar el contenido de la clave; no tocar otros archivos sin seguimiento; no interrumpir
despliegues

**Scale/Scope**: un archivo versionado modificado y un archivo local retirado

## Constitution Check

| Principio | Resultado |
|---|---|
| I-III (módulos, hexagonal, errores) | No aplica: sin código |
| IV. Test-first | Cumple: la comprobación se ejecuta antes del cambio y debe fallar. No se añade prueba a CI |
| V. Evaluación RAG | No aplica: no cambian prompts, fragmentación ni recuperación |
| VI. Secretos fuera del control de versiones | Cumple: es el objeto del cambio |
| VII. Simplicidad | Cumple: dos líneas de configuración, sin herramientas nuevas |

Sin violaciones. Revisado de nuevo tras el diseño: igual.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-143-private-key-protection/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/requirements.md
└── tasks.md
```

Sin `contracts/`: no se expone ninguna interfaz. Sin `requests.http`: no hay endpoints.

### Source Code (repository root)

```text
.gitignore                                    # se modifica
shoplsb-deploy.2026-11-25.private-key.pem     # local, sin seguimiento; se retira
```

**Structure Decision**: solo se toca la raíz del repositorio.

## Orden de ejecución

1. Línea base: comprobar que hoy un clon sin reglas locales no protege.
2. Cambiar `.gitignore` y repetir la comprobación.
3. Verificar historial y que el secreto está configurado donde se usa.
4. Pedir confirmación y retirar el archivo (el paso irreversible, al final).
5. Registrar en LAB-143.

## Entrega

- Título del PR: `fix(repo): [LAB-143] ignore private key files in the versioned gitignore`. El tipo `fix` genera una
  versión de parche.
- La copia de trabajo tiene cambios ajenos sin commitear (`.github/dependabot.yml`, `infra/docker-compose.yml`,
  `specs/LAB-120-intent-inference-service/validation.md`): no entran en este cambio.

## Complexity Tracking

Sin entradas.
