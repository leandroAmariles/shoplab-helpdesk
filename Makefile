# Makefile - Orquestacion local del ecosistema ShopLab Helpdesk (LAB-110)
.DEFAULT_GOAL := help

GIT_BASE_URL ?= https://github.com/leandroAmariles
INFRA_DIR ?= ../shoplab-infra
REPOS = shoplab-gateway shoplab-chat-service shoplab-retrieval-service shoplab-catalog-service shoplab-frontend shoplab-ingest shoplab-eval shoplab-contracts shoplab-ci shoplab-infra shoplab-ml-service shoplab-rerank-service

# El clúster de dev (shoplab-infra) llega a Ollama por 172.17.0.1:11434: por eso el puerto se publica siempre desde aquí.
# La GPU NVIDIA se detecta preguntando a Docker (un make de 32 bits en Windows no ve nvidia-smi); `GPU=0` la desactiva.
GPU ?= $(if $(findstring nvidia,$(shell docker info --format "{{json .Runtimes}}")),1,0)
COMPOSE = docker compose -f infra/docker-compose.yml -f infra/docker-compose.ollama-host.yml
ifeq ($(GPU),1)
COMPOSE += -f infra/docker-compose.gpu.yml
endif

.PHONY: help
help: ## Muestra la ayuda de comandos disponibles
	@echo "Uso: make <target> [VARIABLES]"
	@echo ""
	@echo "Targets disponibles:"
	@echo "  clone-all    Clona todos los repositorios hermanos en carpetas adyacentes (../)"
	@echo "  up           Levanta todo: PostgreSQL, Ollama, el cluster de dev y sus tuneles"
	@echo "  deps         Solo las dependencias del cluster en Docker: PostgreSQL y Ollama"
	@echo "  up-all       Levanta todo el sistema con Compose, sin cluster"
	@echo "  mlops        Levanta MLflow (experimentos y registro de modelos) en http://localhost:5001"
	@echo "  ml-service   Levanta la inferencia de intencion en http://localhost:8086 (y MLflow)"
	@echo "  rerank-service Levanta el reranking con cross-encoder en http://localhost:8087"
	@echo "  intent-compare Compara la recuperacion sin clasificador, con reglas, con el modelo y con un LLM (LAB-121)"
	@echo "  down       Cierra los tuneles y detiene el cluster y Compose, sin borrar volumenes"
	@echo "  status       Muestra el estado de los servicios de Compose"
	@echo "  test-e2e     Ejecuta las pruebas integradas de extremo a extremo (requiere up-all)"
	@echo "  load-test    Prueba de carga del chat con k6 (LOAD_PROFILE=smoke|baseline|ramp|multi-turn)"
	@echo "  check-images Compara las versiones de Compose con las que declara dev"
	@echo ""
	@echo "Variables configurables:"
	@echo "  GIT_BASE_URL (por defecto: https://github.com/leandroAmariles)"
	@echo "  GPU          (1 o 0; por defecto 1 si Docker tiene el runtime nvidia)"
	@echo "  INFRA_DIR    (por defecto: ../shoplab-infra)"

.PHONY: clone-all
clone-all: ## Clona todos los repositorios hermanos de forma idempotente
	@echo "==> Verificando y clonando repositorios hermanos en ../"
	@for repo in $(REPOS); do \
		if [ -d "../$$repo" ]; then \
			echo "  [SKIP] $$repo ya existe en ../$$repo"; \
		else \
			echo "  [CLONING] $$repo desde $(GIT_BASE_URL)/$$repo.git..."; \
			git clone $(GIT_BASE_URL)/$$repo.git ../$$repo || exit 1; \
			echo "  [CLONED] $$repo clonado exitosamente"; \
		fi \
	done
	@echo "==> Clonacion completada."

# Las aplicaciones corren en el clúster; en Docker solo quedan sus dos dependencias. Los *-db-init crean, si faltan, la
# base y el rol de cada servicio, y terminan.
.PHONY: deps
deps: ## Levanta PostgreSQL y Ollama y prepara las bases de los servicios del clúster
	$(COMPOSE) up -d --wait postgres ollama
	$(COMPOSE) run --rm retrieval-db-init
	$(COMPOSE) run --rm chat-db-init
	$(COMPOSE) run --rm eval-db-init
	$(COMPOSE) run --rm catalog-db-init

# Primero las dependencias: el clúster las necesita al arrancar. El de shoplab-infra termina abriendo los túneles.
.PHONY: up
up: deps ## Levanta las dependencias, el clúster de dev y sus túneles
	$(MAKE) -C $(INFRA_DIR) up

# Publica los mismos puertos que los túneles del clúster (8080, 4000): no usar con `make forward` activo.
.PHONY: up-all
up-all: ## Levanta todo el sistema con Docker Compose, sin clúster
	$(COMPOSE) up -d --wait

# Opcional y aparte del resto (LAB-119): solo MLflow, su almacén de objetos y el PostgreSQL que necesita.
.PHONY: mlops
mlops: ## Levanta MLflow en http://localhost:5001
	$(COMPOSE) --profile mlops up -d --wait mlflow

# Inferencia de intencion (LAB-120): construye la imagen desde ../shoplab-ml-service y levanta tambien MLflow.
.PHONY: ml-service
ml-service: ## Levanta ml-service en http://localhost:8086
	$(COMPOSE) --profile mlops up -d --wait --build ml-service

# Reranking (LAB-38): construye la imagen desde ../shoplab-rerank-service. El chat lo usa con SHOPLAB_CHAT_RERANK_ENABLED=true.
.PHONY: rerank-service
rerank-service: ## Levanta rerank-service en http://localhost:8087
	$(COMPOSE) --profile rerank up -d --wait --build rerank-service

# Comparacion de clasificadores de intencion (LAB-121). Necesita el chat con SHOPLAB_CHAT_QUERY_REWRITE_PREVIEW_ENABLED=true
# en CHAT_URL, el golden indexado y ml-service listo (`make ml-service`, con un modelo `champion`). Falla, sin escribir
# nada, si una variante no se puede medir. Los resultados quedan en ../shoplab-eval/results.
EVAL_DIR ?= ../shoplab-eval
CHAT_URL ?= http://127.0.0.1:$(or $(CHAT_PORT),8083)
ML_SERVICE_URL ?= http://127.0.0.1:$(or $(ML_SERVICE_PORT),8086)
INTENT_COMPARE_ARGS ?=
.PHONY: intent-compare
intent-compare: ## Compara sin clasificador, reglas, modelo y LLM sobre el golden (informe en ../shoplab-eval/results)
	@curl -fsS $(ML_SERVICE_URL)/health/ready > /dev/null || { echo "ml-service no esta listo en $(ML_SERVICE_URL) (make ml-service; necesita un modelo champion)"; exit 1; }
	cd $(EVAL_DIR) && uv run python -m shoplab_eval intent-compare --chat-url $(CHAT_URL) --golden golden.jsonl --output-dir results $(INTENT_COMPARE_ARGS)

# Sin `-v`: los volúmenes (bases, modelos y clúster) se conservan. El perfil mlops se incluye para retirar también MLflow.
.PHONY: down
down: ## Cierra los túneles, detiene el clúster y retira los contenedores de Compose
	$(MAKE) -C $(INFRA_DIR) stop
	$(COMPOSE) --profile mlops --profile rerank down

.PHONY: status
status: ## Muestra el estado de los contenedores
	$(COMPOSE) ps

# Necesita shoplab-infra al lado y al día (git pull): compara con lo que declara, no con el clúster (LAB-157).
PYTHON ?= python3
.PHONY: check-images
check-images: ## Compara las versiones de Compose con las de dev
	@$(PYTHON) scripts/check_compose_images.py --infra $(INFRA_DIR)

# Prueba de carga del chat con k6 (LAB-97): no corre en CI. Gasta CPU/RAM de Ollama; ver load-tests/README.md.
# Perfiles (LOAD_PROFILE): smoke, baseline, ramp, multi-turn. Destino (LOAD_TARGET): cluster (make up) o compose.
LOAD_PROFILE ?= baseline
LOAD_TARGET ?= cluster
PROMETHEUS_URL ?= http://localhost:9090
ALLOW_REMOTE_TARGET ?= 0
K6_IMAGE ?= grafana/k6:1.1.0
K6_RUNNER ?= auto
LOAD_CLEANUP ?= 1
K6_MAX_CONVERSATIONS ?= 500
MAX_VUS ?= 6
# CHAT_BASE_URL y PROM_SCRAPE_WAIT_SECONDS no tienen valor aqui: el script los deriva de LOAD_TARGET.
.PHONY: load-test
load-test: export LOAD_PROFILE := $(LOAD_PROFILE)
load-test: export LOAD_TARGET := $(LOAD_TARGET)
load-test: export PROMETHEUS_URL := $(PROMETHEUS_URL)
load-test: export ALLOW_REMOTE_TARGET := $(ALLOW_REMOTE_TARGET)
load-test: export K6_IMAGE := $(K6_IMAGE)
load-test: export K6_RUNNER := $(K6_RUNNER)
load-test: export LOAD_CLEANUP := $(LOAD_CLEANUP)
load-test: export K6_MAX_CONVERSATIONS := $(K6_MAX_CONVERSATIONS)
load-test: export MAX_VUS := $(MAX_VUS)
load-test: export INFRA_DIR := $(INFRA_DIR)
load-test: ## Prueba de carga del chat con k6 (resultados en load-tests/results/runs/)
	@bash load-tests/scripts/run-chat-load.sh

.PHONY: test-e2e
test-e2e: ## Ejecuta la verificacion de salud e integracion E2E
	@bash scripts/test-e2e.sh
