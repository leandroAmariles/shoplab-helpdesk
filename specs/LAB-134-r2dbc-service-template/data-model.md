# Data Model: LAB-134

La historia no añade entidades ni cambia ningún esquema.

- La tabla de ejemplo de la plantilla (`template.service_entity`, migración `V1`) no cambia; las pruebas la usan para
  comprobar la lectura y escritura reactivas.
- `<esquema>.flyway_schema_history` conserva nombre, sitio y contenido.
- La migración que crea la extensión `vector` es solo de pruebas
  (`src/test/resources/db/vector-check/`); ningún servicio generado la hereda como migración propia.
- El contrato que sí cambia es el de configuración: [contracts/configuration.md](contracts/configuration.md).
