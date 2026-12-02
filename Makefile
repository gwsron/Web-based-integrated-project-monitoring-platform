# Project Monitoring Platform - Makefile
# Development and deployment automation

.PHONY: help install dev test lint format migrate seed backup restore deploy clean

# Default target
help:
	@echo "Project Monitoring Platform - Available Commands:"
	@echo ""
	@echo "Development:"
	@echo "  install       Install dependencies and setup environment"
	@echo "  dev           Start development server with Docker Compose"
	@echo "  dev-logs      View development logs"
	@echo "  dev-shell     Open shell in web container"
	@echo "  dev-db        Open PostgreSQL shell"
	@echo "  dev-redis     Open Redis CLI"
	@echo ""
	@echo "Database:"
	@echo "  migrate       Run database migrations"
	@echo "  makemigrations Create new migrations"
	@echo "  seed          Seed database with sample data"
	@echo "  reset-db      Reset database (DANGEROUS)"
	@echo ""
	@echo "Testing & Quality:"
	@echo "  test          Run all tests"
	@echo "  test-cov      Run tests with coverage"
	@echo "  lint          Run linting (flake8, mypy)"
	@echo "  format        Format code (black, isort)"
	@echo "  typecheck     Run mypy type checking"
	@echo ""
	@echo "Docker:"
	@echo "  build         Build Docker images"
	@echo "  up            Start all services"
	@echo "  down          Stop all services"
	@echo "  restart       Restart all services"
	@echo "  logs          View all service logs"
	@echo "  ps            Show running containers"
	@echo ""
	@echo "Production:"
	@echo "  deploy        Deploy to production"
	@echo "  backup        Backup database and media"
	@echo "  restore       Restore from backup"
	@echo ""
	@echo "Utilities:"
	@echo "  clean         Clean up generated files"
	@echo "  collectstatic Collect static files"
	@echo "  superuser     Create superuser"
	@echo "  shell         Open Django shell"

# =============================================================================
# Development
# =============================================================================

install:
	cp -n .env.example .env || true
	docker-compose build
	docker-compose run --rm web pip install -r requirements.txt
	make migrate
	make seed

dev:
	docker-compose up -d
	@echo "Services started. Access at http://localhost:8000"

dev-logs:
	docker-compose logs -f

dev-shell:
	docker-compose exec web bash

dev-db:
	docker-compose exec postgres psql -U pm_user -d project_monitor

dev-redis:
	docker-compose exec redis redis-cli

# =============================================================================
# Database
# =============================================================================

migrate:
	docker-compose exec web python manage.py migrate

makemigrations:
	docker-compose exec web python manage.py makemigrations

seed:
	docker-compose exec web python manage.py seed_data

reset-db:
	@echo "WARNING: This will delete all data!"
	@read -p "Are you sure? (y/N) " -n 1 -r; \
	if [[ $$REPLY =~ ^[Yy]$$ ]]; then \
		docker-compose exec web python manage.py flush --no-input; \
		make migrate; \
		make seed; \
	fi

# =============================================================================
# Testing & Quality
# =============================================================================

test:
	docker-compose exec web pytest

test-cov:
	docker-compose exec web pytest --cov=. --cov-report=html --cov-report=term

lint:
	docker-compose exec web flake8 . --exclude=migrations,venv,.git
	docker-compose exec web mypy . --exclude=migrations,venv,.git --ignore-missing-imports

format:
	docker-compose exec web black . --exclude=migrations,venv,.git
	docker-compose exec web isort . --profile=black

typecheck:
	docker-compose exec web mypy . --exclude=migrations,venv,.git --ignore-missing-imports

# =============================================================================
# Docker
# =============================================================================

build:
	docker-compose build --no-cache

up:
	docker-compose up -d

down:
	docker-compose down

down-volumes:
	docker-compose down -v

restart:
	docker-compose restart

logs:
	docker-compose logs -f --tail=100

ps:
	docker-compose ps

# =============================================================================
# Production
# =============================================================================

deploy:
	@echo "Deploying to production..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml exec web python manage.py migrate
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml exec web python manage.py collectstatic --noinput

backup:
	@mkdir -p backups
	@TIMESTAMP=$$(date +%Y%m%d_%H%M%S); \
	docker-compose exec -T postgres pg_dump -U pm_user project_monitor > backups/db_$${TIMESTAMP}.sql; \
	tar -czf backups/media_$${TIMESTAMP}.tar.gz media/; \
	echo "Backup saved to backups/"

restore:
	@read -p "Backup timestamp (YYYYMMDD_HHMMSS): " TIMESTAMP; \
	docker-compose exec -T postgres psql -U pm_user -d project_monitor < backups/db_$${TIMESTAMP}.sql; \
	tar -xzf backups/media_$${TIMESTAMP}.tar.gz; \
	echo "Restored from backup $${TIMESTAMP}"

# =============================================================================
# Utilities
# =============================================================================

clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	rm -rf .coverage htmlcov .pytest_cache .mypy_cache dist build

collectstatic:
	docker-compose exec web python manage.py collectstatic --noinput

superuser:
	docker-compose exec web python manage.py createsuperuser

shell:
	docker-compose exec web python manage.py shell_plus

# Generate GraphQL schema
schema:
	docker-compose exec web python manage.py graphql_schema > schema.graphql

# Create new app
newapp:
	@read -p "App name: " name; \
	docker-compose exec web python manage.py startapp $$name; \
	echo "Created app $$name. Don't forget to add to INSTALLED_APPS!"

# Run management command
cmd:
	@read -p "Command: " command; \
	docker-compose exec web python manage.py $$command