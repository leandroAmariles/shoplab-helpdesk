# Data Model: LAB-135

La historia no añade entidades de negocio ni cambia ningún esquema ni migración de base de datos.

- Las pruebas de integración, adaptador de referencia (`StepVerifier`) y rollback transaccional (`TransactionalOperator`)
  reutilizan la tabla existente `template.service_entity` creada por
  `shoplab-service-template/src/main/resources/db/migration/template/V1__initial_schema.sql`:
  - `id VARCHAR(36) PRIMARY KEY`
  - `name VARCHAR(255) NOT NULL`
  - `status VARCHAR(50) NOT NULL`
  - `created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP`
  - `updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP`
- Cada prueba aísla sus datos mediante prefijos de `id` y valores de `status` únicos por escenario (además de limpieza en
  `@BeforeEach` cuando aplique), ya que el contenedor compartido conserva filas insertadas por otras pruebas de la
  plantilla (como `r2dbc-check`/`ACTIVE` de `R2dbcPersistenceIntegrationTest`).
- El contrato que introduce esta historia es el de pruebas y arquitectura:
  [contracts/testing-contract.md](contracts/testing-contract.md).
