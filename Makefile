SHELL := /bin/bash

LOGS_DIR := logs
BACKEND_LOG := $(LOGS_DIR)/backend/app.log
FRONTEND_LOG := $(LOGS_DIR)/frontend/app.log
BACKEND_PID := $(LOGS_DIR)/backend/backend.pid
FRONTEND_PID := $(LOGS_DIR)/frontend/frontend.pid
MANAGE_SERVICE := bash ./scripts/manage_service.sh

.PHONY: setup backend-setup frontend-setup backend-start frontend-start backend-stop frontend-stop up down start stop ps health logs logs-backend logs-frontend

setup: backend-setup frontend-setup

backend-setup:
	cd backend && python -m venv .venv && . .venv/bin/activate && python -m pip install --upgrade pip && python -m pip install -e ".[dev]"

frontend-setup:
	cd frontend && pnpm install

backend-start:
	$(MANAGE_SERVICE) start backend $(BACKEND_PID) $(BACKEND_LOG) bash -lc 'cd backend && . .venv/bin/activate && exec uvicorn app.main:app --host 0.0.0.0 --port $${BACKEND_PORT:-8000}'

frontend-start:
	$(MANAGE_SERVICE) start frontend $(FRONTEND_PID) $(FRONTEND_LOG) bash -lc 'cd frontend && exec ./node_modules/.bin/vite --host 0.0.0.0 --port $${FRONTEND_PORT:-5175}'

backend-stop:
	$(MANAGE_SERVICE) stop backend $(BACKEND_PID) $(BACKEND_LOG)

frontend-stop:
	$(MANAGE_SERVICE) stop frontend $(FRONTEND_PID) $(FRONTEND_LOG)

up:
	docker compose up -d postgres redis

down:
	docker compose down --remove-orphans

start: up backend-start frontend-start

stop: backend-stop frontend-stop down

ps:
	docker compose ps
	@$(MANAGE_SERVICE) status backend $(BACKEND_PID) $(BACKEND_LOG) || true
	@$(MANAGE_SERVICE) status frontend $(FRONTEND_PID) $(FRONTEND_LOG) || true

health:
	curl -fsS http://localhost:$${BACKEND_PORT:-8000}/health

logs:
	@echo "Backend log: $(BACKEND_LOG)"
	@echo "Frontend log: $(FRONTEND_LOG)"

logs-backend:
	$(MANAGE_SERVICE) logs backend $(BACKEND_PID) $(BACKEND_LOG)

logs-frontend:
	$(MANAGE_SERVICE) logs frontend $(FRONTEND_PID) $(FRONTEND_LOG)
