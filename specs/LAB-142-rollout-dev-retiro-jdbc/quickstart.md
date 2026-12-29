# Quickstart: validar LAB-142

Requisitos: repositorios hermanos clonados, Docker, `kubectl`. Levantar y apagar `dev` es ASK-3.

## 1. Entorno

```bash
make up            # dependencias, clúster de dev y túneles (8080, 4000, 9090)
make check-images  # Compose frente a lo que declara shoplab-infra
```

## 2. Activación de un servicio

Sigue [infra-commits.md](contracts/infra-commits.md). Esperado: solo ese pod se reinicia, `Persistence mode: r2dbc`,
0 migraciones, sus operaciones responden.

## 3. Vuelta atrás (una vez, en `eval-service`)

1. En `r2dbc`, guardar una ejecución y anotar su `runId`.
2. Fusionar la vuelta a `jdbc` y medir el tiempo hasta que el pod esté listo (objetivo < 15 min desde la fusión).
3. Esperado: `Persistence mode: jdbc`, 0 migraciones, `GET /api/eval/runs/{runId}` devuelve la ejecución.
4. Fusionar la reactivación y comprobar otra vez.

## 4. Observación

Capturar según [observation-evidence.md](contracts/observation-evidence.md) al menos cada 6 h y antes de
`make down`. Al cerrar cada sesión, actualizar `evidence/session-NN/session.md` y `evidence/verdict.md`.

## 5. Retirada (solo con `evidence/gate-b.md` aprobado)

En cada servicio:

```bash
mvn verify --no-transfer-progress
mvn checkstyle:check --no-transfer-progress
mvn dependency:tree --no-transfer-progress | grep -ciE "hikari"      # 0
grep -rnE "BlockingCalls|persistence\.mode|persistence\.jdbc" src/main   # sin resultados
```

Esperado: build en verde, cobertura ≥ 80 %, regla `noJdbcOutsideFlyway()` sin excepciones. Tras desplegar, repetir
las operaciones del servicio y una captura sin errores ni alertas nuevas.
