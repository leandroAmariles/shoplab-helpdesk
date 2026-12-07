# Quickstart: validar LAB-155

Requisitos: JDK 21, Docker (Testcontainers) y un token con lectura de GitHub Packages en la configuración de Maven.
Worktrees: `../shoplab-chat-service-LAB-155` y `../shoplab-retrieval-service-LAB-155`.

## 1. Pruebas y cobertura (en cada worktree)

```bash
./mvnw -B -ntp clean verify
```

Esperado: `BUILD SUCCESS` y cobertura >= 80 %.

## 2. Estilo

```bash
./mvnw -B -ntp checkstyle:check
```

Esperado: 0 violaciones.

## 3. Qodana completo, como en main

```bash
docker run --rm -v "$(pwd)":/data/project jetbrains/qodana-jvm-community:2026.2 --fail-threshold 0
```

Esperado: 0 problemas High. La resolución de dependencias puede diferir de la del CI (research D-6): el CI manda.

## 4. En GitHub

- PR de cada repositorio: `pipeline / verify` en verde.
- Tras fusionar: la ejecución de `main` en verde y Qodana con 0 problemas (SC-001, SC-002). El PR en verde no basta
  (research D-4).

## 5. Protección (SC-003)

PR de prueba con un fallo deliberado en cada repositorio: `verify` en rojo y fusión bloqueada. Cerrar el PR y borrar la
rama sin fusionar.
