# Tasks: LAB-154

Worktrees hermanos: `../shoplab-ingest-LAB-154` y `../shoplab-eval-LAB-154`.

- [X] T001 Reproducir el fallo de formato en los dos repositorios
- [X] T002 Determinar la causa (ver `plan.md`)
- [X] T003 Aplicar `ruff format` en `ingest` (11 archivos) y `eval` (2) y comparar el árbol sintáctico
- [X] T004 Ejecutar pruebas con cobertura y Trivy en local
- [X] T005 Corregir la ruta del corpus en `ingest/tests/test_corpus.py`
- [X] T006 Commits (formato y prueba por separado), push y PR: `shoplab-ingest#3` y `shoplab-eval#7`
- [ ] T007 **Con confirmación**, fusionar y verificar el CI de `main`, incluida la publicación de imagen de `ingest`
- [ ] T008 Cerrar LAB-154 en Jira cuando `main` esté en verde
