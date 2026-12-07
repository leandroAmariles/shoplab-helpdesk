# Feature Specification: Publicar versiones en frontend, ingest, eval y ml-service

**Feature Branch**: `fix/LAB-151-release-please-failures`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-151 (Error, prioridad alta): "release-please falla en frontend, ingest, eval y ml-service: no se
publica ninguna versión". Causa 1: los dos JSON de configuración de `frontend`, `ingest` y `eval` empiezan por BOM.
Causa 2: los cuatro usan `GITHUB_TOKEN`, que no puede crear pull requests; los servicios que sí publican usan
`RELEASE_PLEASE_TOKEN`. `frontend`, `ingest` y `eval` declaran 1.0.0 sin ningún tag, mientras dev corre 0.26.0.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Cada push a main prepara la release (Priority: P1)

Quien fusiona un cambio ve el PR de release creado o actualizado.

**Why this priority**: sin releases no hay imágenes nuevas y dev sigue con las del monorepo antiguo.

**Independent Test**: tras fusionar, comprobar el workflow y el PR de release en cada repositorio.

**Acceptance Scenarios**:

1. **Given** los archivos de configuración sin BOM y un token con permiso, **When** hay un push a `main`, **Then**
   `Release Please` termina en verde en los cuatro repositorios.
2. **Given** un cambio publicable, **When** termina el workflow, **Then** existe un PR de release con la versión
   esperada.

---

### User Story 2 - Fusionar la release publica el artefacto (Priority: P1)

Al fusionar el PR de release aparecen el tag, la GitHub Release y la publicación que dependa del tag.

**Why this priority**: un tag creado con un token que no dispara workflows dejaría la release sin imagen.

**Independent Test**: fusionar la primera release de un repositorio y comprobar los workflows disparados por el tag.

**Acceptance Scenarios**:

1. **Given** un PR de release revisado, **When** se fusiona, **Then** se crean tag y GitHub Release.
2. **Given** un repositorio con publicación por tag, **When** se crea el tag, **Then** el workflow de publicación se
   ejecuta.

### Edge Cases

- **Secreto ausente** en un repositorio: el workflow falla con un mensaje que lo identifica.
- **Versión que retrocede**: la primera release no puede quedar por debajo de la imagen que corre en dev sin que se
  decida expresamente.
- **BOM reintroducido** por un editor de Windows: se detecta antes de llegar a `main`.
- **Historial con títulos mal formados**: no generan versión (relacionado con LAB-152); se revisa el primer changelog.
- **CI en rojo** en esos repositorios (LAB-153, LAB-154): la release no se fusiona sobre un `main` roto.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `release-please-config.json` y `.release-please-manifest.json` MUST NOT tener BOM.
- **FR-002**: Los cuatro repositorios MUST usar un token que pueda crear PRs y cuyos tags disparen la publicación.
- **FR-003**: La primera versión publicada MUST ser 1.0.0 en `frontend`, `ingest` y `eval`, la que ya declaran y
  mayor que la 0.26.0 que corre en dev (decisión del responsable, 2026-12-07). `ml-service` conserva la que declare.
- **FR-004**: MUST revisarse la versión y el changelog antes de fusionar la primera release de cada repositorio.
- **FR-005**: El valor del token MUST NOT aparecer en commits, incidencias, registros ni conversaciones.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `Release Please` en verde en 4 de 4 repositorios.
- **SC-002**: 4 de 4 repositorios con PR de release creado tras su siguiente push publicable.
- **SC-003**: La primera release fusionada tiene tag, GitHub Release y publicación disparada.

## Assumptions

- Se usa el mismo secreto `RELEASE_PLEASE_TOKEN` que los demás servicios, no el ajuste del repositorio que permite a
  Actions crear PRs (sus tags no dispararían workflows). **El responsable carga el secreto** en los 4 repositorios.
- Ya existe un arreglo del BOM sin commit en la rama local `fix/release-config-bom` de `frontend`, `ingest` y `eval`;
  se reutiliza.
- La spec habla de `ml-service` como cuarto repositorio; su error es solo el del token.
- Actualizar dev para que use las imágenes nuevas queda para el despliegue posterior.
- **Paralelo** con LAB-153 y LAB-154 (otros archivos). Las releases se fusionan cuando esos dos estén en verde.
- No hay endpoints HTTP, así que no habrá `requests.http`.
