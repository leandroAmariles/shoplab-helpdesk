# Contrato: protección de `main` de los servicios (LAB-152)

**Se aplica solo con confirmación del responsable y después de fusionar los PR de este cambio** (los checks `pr-title` y
`pipeline / verify` tienen que haber corrido al menos una vez). Es el ruleset que ya tienen `chat-service` y `retrieval-service`
(LAB-155) con el check `pr-title` añadido.

## Ajustes de fusión (por repositorio)

```bash
gh api -X PATCH repos/leandroAmariles/shoplab-<repo> \
  -F allow_merge_commit=false -F allow_rebase_merge=false -F allow_squash_merge=true \
  -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=BLANK \
  -F delete_branch_on_merge=true
```

## Ruleset `main-protect`

```json
{
  "name": "main-protect",
  "target": "branch",
  "enforcement": "active",
  "bypass_actors": [],
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "required_linear_history" },
    { "type": "pull_request", "parameters": {
        "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false, "require_last_push_approval": false, "required_reviewers": [],
        "require_extra_approval_for_unattributed_changes": true, "required_review_thread_resolution": false,
        "allowed_merge_methods": ["squash"] } },
    { "type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": true, "do_not_enforce_on_create": false,
        "required_status_checks": [
          { "context": "pipeline / verify", "integration_id": 15368 },
          { "context": "pr-title", "integration_id": 15368 } ] } }
  ]
}
```

- **Crear** (`gateway`, `catalog-service`, `eval-service`): `gh api -X POST repos/leandroAmariles/shoplab-<repo>/rulesets --input main-protect.json`.
- **Actualizar** (`chat-service` id 28966443, `retrieval-service` id 28966457): `gh api -X PUT repos/leandroAmariles/shoplab-<repo>/rulesets/<id> --input main-protect.json`.
- `bypass_actors` vacío, como en los dos que ya existen. Los PR de release y los de Dependabot se fusionan igual: pasan los dos checks.
- Quien administra el repositorio puede forzar la fusión: queda fuera de lo que el check puede impedir (edge case de la spec).
