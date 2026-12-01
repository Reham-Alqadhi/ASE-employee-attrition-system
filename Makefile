# Every routine operation of the project, as one short command each.
# Run `make` with no target to see the list.

.DEFAULT_GOAL := help
.PHONY: help up down destroy logs test lint security check gitea-up gitea-down gitea-destroy dev

help:                ## Show this list
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
	 | awk 'BEGIN {FS = ":.*?## "}; {printf "  make %-16s %s\n", $$1, $$2}'

# ------------------------------------------------------------- application

up:                  ## Build and start the system on http://localhost:8000
	docker compose up -d --build
	@echo "the system is starting on http://localhost:8000"

down:                ## Stop the system, keeping the data
	docker compose down

destroy:             ## Stop the system and delete its data and image
	docker compose down -v --rmi local
	@echo "containers, volumes and the local image are gone"

logs:                ## Follow the application log
	docker compose logs -f app

dev:                 ## Run the system locally without Docker, on port 8000
	PYTHONPATH=src python -m attrition.web.app

# ------------------------------------------------------------------ checks

test:                ## Run the test suite with the coverage gate used by CI
	PYTHONPATH=src pytest --cov=src/attrition --cov-report=term-missing --cov-fail-under=70

lint:                ## Check code style
	ruff check .

security:            ## Run the three security scans used by CI
	bandit -r src/attrition -c bandit.yaml
	pip-audit --requirement requirements.txt --strict
	python scripts/check_secrets.py

check: lint test security   ## Run everything the pipeline runs

# ------------------------------------------------------------------- gitea

gitea-up:            ## Start Gitea and its runner on http://localhost:3000
	docker compose -f docker-compose.gitea.yml up -d
	@echo "Gitea is starting on http://localhost:3000"

gitea-down:          ## Stop Gitea and its runner, keeping the repositories
	docker compose -f docker-compose.gitea.yml down

gitea-destroy:       ## Stop Gitea and DELETE its repositories and settings
	docker compose -f docker-compose.gitea.yml down -v
