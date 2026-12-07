# Feature Specification: Sacar la clave privada de despliegue del repositorio y proteger contra su subida

**Feature Branch**: `fix/LAB-143-private-key-protection`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-143 (tipo Error, prioridad alta, etiquetas `seguridad` y `revision-2026-12-07`): "Clave privada de
despliegue guardada en la raíz del repositorio shoplab-helpdesk". En la carpeta raíz de la copia de trabajo hay
`shoplsb-deploy.2026-11-25.private-key.pem`. No está versionada, pero solo lo impide una regla en `.git/info/exclude`,
que es local: no viaja con el repositorio ni protege otra copia o un clon nuevo. Debe ocurrir que la clave viva fuera de
cualquier repositorio y que el `.gitignore` versionado ignore `*.pem` y `*.private-key.pem`. Criterios de aceptación: no
queda ningún `.pem` dentro del repositorio; `git check-ignore -v prueba.private-key.pem` apunta al `.gitignore`
versionado; se decidió si la clave debe rotarse (no hay indicios de exposición en el historial de git).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - La protección viaja con el repositorio (Priority: P1)

Quien trabaja en `shoplab-helpdesk`, en cualquier copia o en un clon nuevo, puede dejar por descuido una clave privada
dentro de la carpeta del proyecto sin que git la ofrezca para subirla.

**Why this priority**: es el defecto de fondo. Hoy la única barrera existe en una sola máquina; en cualquier otro clon,
una clave que permite escribir en el repositorio de infraestructura se podría subir con un `git add .`.

**Independent Test**: en un clon nuevo, sin configuración local, crear un archivo vacío con nombre de clave privada y
comprobar que git no lo muestra como archivo nuevo y que la regla que lo ignora es la del repositorio.

**Acceptance Scenarios**:

1. **Given** un clon nuevo sin reglas locales, **When** se crea `prueba.private-key.pem` en la raíz, **Then** git no lo
   lista como archivo sin seguimiento.
2. **Given** la copia de trabajo actual, que conserva su regla local, **When** se ejecuta
   `git check-ignore -v prueba.private-key.pem`, **Then** la regla señalada pertenece al `.gitignore` versionado.
3. **Given** un archivo `.pem` cualquiera en una subcarpeta (por ejemplo `infra/prueba.pem`), **When** se consulta si
   está ignorado, **Then** la respuesta es sí y la regla es la del repositorio.
4. **Given** un clon nuevo con un archivo `.pem` de prueba, **When** se ejecuta `git add .`, **Then** el archivo no
   queda preparado para el commit.

---

### User Story 2 - La clave deja de estar dentro del repositorio (Priority: P1)

El responsable del proyecto retira la clave de la carpeta del repositorio sin perder la capacidad de desplegar.

**Why this priority**: ignorar el archivo evita que se suba con git, pero no que se copie, se comparta o se empaquete
junto con la carpeta del proyecto.

**Independent Test**: revisar toda la carpeta de trabajo y confirmar que no hay ningún `.pem`; después, comprobar que el
siguiente despliegue a `dev` sigue funcionando.

**Acceptance Scenarios**:

1. **Given** la copia de trabajo con la clave en la raíz, **When** se aplica la corrección, **Then** no queda ningún
   archivo `.pem` dentro de la carpeta del repositorio.
2. **Given** la clave ya retirada, **When** se ejecuta el siguiente despliegue a `dev`, **Then** se autentica y termina
   igual que antes.
3. **Given** que se decide conservar una copia local, **When** se guarda, **Then** queda en una ubicación protegida del
   usuario que no pertenece a ningún repositorio.

---

### User Story 3 - La decisión de no rotar queda registrada (Priority: P2)

Quien revise el incidente más adelante puede saber que la clave no se rotó, cuándo se decidió y por qué.

**Why this priority**: no hay indicios de exposición, así que no bloquea la corrección, pero sin registro la duda se
vuelve a abrir en cada revisión.

**Independent Test**: abrir LAB-143 y encontrar la decisión, su fecha y su motivo.

**Acceptance Scenarios**:

1. **Given** el historial de git sin rastro de la clave, **When** se cierra el bug, **Then** consta en LAB-143 que la
   clave no se rota, con el motivo y la fecha.
2. **Given** que antes del cierre aparece un indicio de exposición, **When** se revisa la decisión, **Then** la clave se
   rota antes de cerrar el bug.

### Edge Cases

- **Clave ya subida**: si al comprobar apareciera en el historial de cualquier rama, local o remota, ignorarla no basta;
  la rotación pasa a ser obligatoria.
- **Archivo ya versionado**: las reglas de ignorado no afectan a un archivo que git ya sigue; hay que verificar que no
  exista ninguno antes de dar la corrección por válida.
- **Certificado público legítimo en `.pem`**: si algún día hace falta versionar uno, se añade como excepción explícita y
  revisable en el mismo `.gitignore`.
- **Alta forzada**: añadir el archivo forzando a git salta las reglas de ignorado; queda fuera de lo que esta corrección
  puede impedir.
- **Otras copias de trabajo**: otra copia o un árbol de trabajo adicional creado desde una rama sin la corrección no
  queda protegido hasta que la incorpore.
- **Rotación a medias**: si un indicio de exposición obliga a rotar y la clave anterior se revoca antes de actualizar
  todos los lugares que la usan, los despliegues fallan.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El `.gitignore` versionado de `shoplab-helpdesk` MUST ignorar los archivos `*.pem` y `*.private-key.pem`
  en la raíz y en cualquier subcarpeta.
- **FR-002**: La protección MUST NOT depender de configuración local de la máquina: funciona en un clon nuevo sin ningún
  paso adicional.
- **FR-003**: La carpeta de trabajo de `shoplab-helpdesk` MUST NOT contener ningún archivo `.pem` al cerrar el bug. No
  cuentan los paquetes de certificados públicos que traen las dependencias instaladas (por ejemplo `certifi` en `.venv`).
- **FR-004**: Retirar la clave MUST NOT interrumpir los despliegues. Antes de eliminar la última copia local MUST
  confirmarse que la credencial de despliegue sigue configurada donde se usa.
- **FR-005**: Antes de cerrar el bug MUST verificarse que no hay ningún `.pem` versionado ni presente en el historial de
  ninguna rama local o remota.
- **FR-006**: La clave actual se conserva, sin rotación (decisión del responsable, 2026-12-07). LAB-143 MUST registrar
  la decisión con su fecha y motivo: no hay indicios de exposición y `docs/despliegue-continuo.md` pide rotar al menos
  una vez al año o ante la sospecha de filtración. Si aparece un indicio antes del cierre, la clave MUST rotarse.
- **FR-007**: El contenido de la clave MUST NOT copiarse en commits, incidencias, documentación, registros ni
  conversaciones durante la corrección.
- **FR-008**: La corrección MUST NOT eliminar ni modificar otros archivos locales sin seguimiento.

### Key Entities

- **Clave privada de despliegue**: credencial con la que el despliegue continuo escribe en el repositorio de
  infraestructura. Atributos relevantes: ubicación, lugares donde está configurada, fecha de generación (2026-11-25) y
  si sigue vigente.
- **Reglas de ignorado del repositorio**: lista versionada que decide qué archivos git no ofrece para subir; la comparten
  todos los clones.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 archivos `.pem` propios dentro de la carpeta de trabajo del repositorio (excepción de FR-003).
- **SC-002**: En un clon nuevo, el 100 % de los archivos de prueba `.pem` (en la raíz y en subcarpetas) quedan ignorados
  sin ningún paso de configuración.
- **SC-003**: 0 apariciones de claves privadas en el historial del repositorio.
- **SC-004**: El primer despliegue a `dev` posterior a la corrección termina correctamente.
- **SC-005**: Los 3 criterios de aceptación de LAB-143 quedan marcados con su evidencia.

## Assumptions

- El archivo es la clave de la GitHub App de despliegue descrita en `docs/despliegue-continuo.md`. No se ha abierto su
  contenido. El nombre real de la App es `shoplsb-deploy` (así firma en `shoplab-infra`), aunque la documentación diga
  `shoplab-deploy`; ver `research.md`.
- Destino por defecto: se sigue el procedimiento ya documentado (la credencial queda solo como secreto de despliegue y se
  borra el archivo local). Si hiciera falta cargarla en un repositorio nuevo, se genera otra clave. El borrado se
  confirma con el responsable antes de ejecutarse.
- El alcance es `shoplab-helpdesk`. Revisar o endurecer las reglas de otros repositorios de ShopLab queda fuera.
- Otros formatos de clave o secreto distintos de `.pem` quedan fuera.
- La regla local en `.git/info/exclude` puede quedarse: no estorba, porque las reglas versionadas tienen prioridad.
- No se añaden herramientas nuevas de detección de secretos.
- No hay cambios de endpoints HTTP, así que no habrá `requests.http`.
