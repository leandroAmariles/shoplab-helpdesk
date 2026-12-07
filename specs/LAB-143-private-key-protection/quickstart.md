# Quickstart: validar LAB-143

Desde la raíz del repositorio, en Git Bash. Ningún paso muestra el contenido de una clave.

## 1. Clon sin reglas locales (US1, FR-001, FR-002)

Simula un clon nuevo con solo el `.gitignore` versionado:

```bash
tmp=$(mktemp -d); git init -q "$tmp"; cp .gitignore "$tmp/"
mkdir "$tmp/infra"; touch "$tmp/prueba.private-key.pem" "$tmp/prueba.pem" "$tmp/infra/prueba.pem"
: > "$tmp/.git/no-rules"   # reglas globales vacías (git en Windows no admite /dev/null aquí)
git -C "$tmp" -c core.excludesFile=.git/no-rules check-ignore -v prueba.private-key.pem prueba.pem infra/prueba.pem
git -C "$tmp" -c core.excludesFile=.git/no-rules add .
git -C "$tmp" diff --cached --name-only
rm -rf "$tmp"
```

Esperado: `check-ignore` devuelve tres líneas que empiezan por `.gitignore:`; la lista preparada solo contiene
`.gitignore`. Antes de la corrección no devuelve ninguna línea y los tres `.pem` quedan preparados.

## 2. Copia de trabajo actual

```bash
git check-ignore -v prueba.private-key.pem
```

Esperado: apunta a `.gitignore`, no a `.git/info/exclude`.

## 3. Sin claves en la carpeta, en git ni en el historial (FR-003, FR-005)

```bash
find . -name '*.pem' -not -path '*/node_modules/*' -not -path '*/.venv/*'
git ls-files '*.pem' '*.key'
git log --all --oneline -- '*.pem' '*.key'
git log --all --oneline -G'-----BEGIN ([A-Z]+ )*PRIVATE KEY-----'
```

Esperado: sin salida en los cuatro. La búsqueda `find` solo excluye dependencias instaladas, que traen certificados
públicos de terceros.

## 4. La credencial sigue configurada (FR-004)

```bash
gh secret list -R leandroAmariles/shoplab-helpdesk --env dev
for r in gateway retrieval-service chat-service eval-service catalog-service; do
  gh secret list -R leandroAmariles/shoplab-$r
done
```

Esperado: `DEPLOY_APP_PRIVATE_KEY` en los seis.

## 5. Despliegue posterior (SC-004)

En la siguiente publicación de `retrieval-service`, `chat-service`, `eval-service` o `catalog-service`, el job de
despliegue termina bien. No se fuerza una publicación para esto.
