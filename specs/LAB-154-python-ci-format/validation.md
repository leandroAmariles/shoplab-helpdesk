# Validación: LAB-154

En local (2026-12-07, Windows, Python 3.12). PR: `shoplab-ingest#3` y `shoplab-eval#7`.

| Comprobación | ingest | eval |
|---|---|---|
| `ruff check` | pasa | pasa |
| `ruff format --check` | 0 pendientes | 0 pendientes |
| Archivos formateados / con árbol sintáctico distinto | 11 / 0 | 2 / 0 |
| Pruebas | 160 pasan con el corpus; 101 y 3 saltadas sin él | 635 pasan, 20 saltadas, 11 excluidas |
| Cobertura | 99,1 % con corpus; 97,7 % sin él | 97,0 % |
| Trivy (`aquasec/trivy:latest`, HIGH y CRITICAL) | 0 | 0 |

La comparación del árbol sintáctico se hizo tras `ruff format` y antes de editar `test_corpus.py`.

**Sin verificar**: el CI de GitHub, y la publicación de la imagen de `ingest` al fusionar, que no ha corrido desde la
separación.
