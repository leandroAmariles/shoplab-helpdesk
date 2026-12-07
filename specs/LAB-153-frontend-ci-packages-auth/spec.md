# Feature Specification: El CI del frontend puede instalar shoplab-contracts

**Feature Branch**: `fix/LAB-153-frontend-ci-packages-auth`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-153 (Error, prioridad media): "CI de shoplab-frontend en rojo: npm ci recibe 401 al descargar
shoplab-contracts de GitHub Packages". `.npmrc` usa `NODE_AUTH_TOKEN` y `ci.yml` pasa `GITHUB_TOKEN` al workflow
reutilizable `angular-app.yml@v1`. Causa probable: el token no tiene lectura del paquete o el workflow no lo expone.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - main compila, prueba y publica (Priority: P1)

Quien fusiona en `main` obtiene el CI en verde y la imagen publicada.

**Why this priority**: hoy no se puede compilar, probar ni publicar el frontend.

**Independent Test**: relanzar el CI de `main` y comprobar la imagen en GHCR.

**Acceptance Scenarios**:

1. **Given** el acceso corregido, **When** corre el CI de `main`, **Then** instala dependencias, compila, prueba y
   termina en verde.
2. **Given** ese CI en verde, **When** termina, **Then** la imagen queda publicada en GHCR.

---

### User Story 2 - Los pull requests también instalan (Priority: P1)

Los PRs, incluidos los de Dependabot, instalan las dependencias.

**Why this priority**: si solo funciona en `main`, no se puede validar nada antes de fusionar.

**Independent Test**: abrir un PR normal y revisar uno de Dependabot.

**Acceptance Scenarios**:

1. **Given** un PR de una rama propia, **When** corre el CI, **Then** `npm ci` termina bien.
2. **Given** un PR de Dependabot, **When** corre el CI, **Then** `npm ci` termina bien.

### Edge Cases

- **Dependabot**: sus ejecuciones no ven los secretos de Actions, tienen su propio almacén.
- **PR desde un fork**: queda fuera; no debe recibir credenciales.
- **Token caducado**: el fallo debe identificarse como de autenticación.
- **Fallos ocultos**: al pasar la instalación pueden aparecer errores de compilación o pruebas desde el 2026-11-24;
  entran en este bug porque el criterio es CI en verde.
- **Construcción de la imagen**: también instala dependencias y necesita el acceso sin dejar el token en la imagen.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: La causa del 401 MUST confirmarse antes de corregirla.
- **FR-002**: El CI MUST poder leer `@leandroamariles/shoplab-contracts` en `main`, en PRs y en PRs de Dependabot.
- **FR-003**: El acceso MUST ser de solo lectura y el mínimo necesario.
- **FR-004**: El token MUST NOT quedar escrito en el repositorio, en registros ni en las capas de la imagen.
- **FR-005**: Si el defecto está en el workflow reutilizable, la corrección MUST NOT romper a sus otros consumidores.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: CI de `main` en verde.
- **SC-002**: PR normal y PR de Dependabot instalan dependencias (2 de 2).
- **SC-003**: Imagen publicada en GHCR desde `main`.

## Assumptions

- Preferencia: conceder al repositorio lectura sobre el paquete (sin secretos nuevos). Si no basta, un secreto de solo
  lectura. Los cambios de ajustes en GitHub los confirma o hace el responsable.
- Repositorios afectados: `shoplab-frontend`; quizá `shoplab-ci` o los ajustes del paquete.
- **Paralelo** con LAB-151 y LAB-154. La primera release del frontend (LAB-151) espera a este arreglo.
- No hay endpoints HTTP, así que no habrá `requests.http`.
