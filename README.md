# Project Monitoring Platform

A comprehensive, web-based integrated project monitoring platform built with Django. Designed for software development teams to track projects, manage agile workflows, monitor resources, track budgets, and collaborate effectively.

## 🚀 Features

### Project & Portfolio Management
- Multi-project portfolio with hierarchical organization
- Project templates (Scrum, Kanban, Waterfall, Hybrid)
- Custom workflows and statuses
- Project health monitoring and progress tracking

### Agile Planning & Tracking
- **Backlog Management**: Prioritized backlog with drag-drop ordering
- **Sprint Planning**: Capacity planning, velocity tracking, sprint goals
- **Kanban Boards**: WIP limits, swimlanes, quick filters
- **Gantt Charts**: Dependencies, critical path, baseline tracking
- **Roadmaps**: Multi-project timeline view

### Dashboards & Analytics
- Executive portfolio dashboard with KPIs
- Project-level burndown, velocity, cumulative flow charts
- Team capacity and utilization dashboards
- Custom report builder with scheduled delivery

### Resource Management
- Team membership and role management
- Skill matrix and capacity planning
- Allocation heatmaps and conflict detection
- Time tracking and timesheet approval workflows

### Budget & Cost Tracking
- Project budgets (CAPEX/OPEX) with line items
- Expense tracking with receipt management
- Forecast vs actual variance analysis
- Invoice generation and payment tracking

### Document & Knowledge Management
- Document library with version control
- Wiki/Confluence-style pages with markdown support
- Approval workflows with electronic signatures
- Full-text search and tagging

### Collaboration & Communication
- Threaded comments on all entities
- @mentions with real-time notifications
- Activity feed (audit trail)
- Email digests and in-app notifications
- Slack/Teams integration

### Risk & Issue Management
- Risk register with probability/impact matrix
- Mitigation action tracking
- Issue escalation workflows
- RAID log (Risks, Assumptions, Issues, Dependencies)

### Integrations
| Integration | Features |
|-------------|----------|
| **GitHub/GitLab** | Auto-link commits/PRs to tasks, deploy tracking, code review status |
| **Jira** | Bi-directional issue sync, field mapping, webhook support |
| **Slack/Teams** | Channel notifications, slash commands, interactive messages |
| **Calendar** | Meeting sync, deadline reminders, ICS export |

## 🏗️ Architecture

```
project_monitor/
├── config/                 # Django project configuration
├── core/                   # Shared utilities, base models, middleware
├── accounts/               # User management, organizations, teams, roles
├── projects/               # Projects, tasks, epics, components, versions
├── agile/                  # Sprints, boards, backlogs, epics, roadmaps
├── dashboards/             # Dashboards, widgets, reports, charts
├── resources/              # Capacity, allocations, timesheets, holidays
├── finance/                # Budgets, expenses, invoices, forecasts
├── documents/              # Documents, wiki, approvals, versions
├── collaboration/          # Comments, notifications, activity, announcements
├── risks/                  # Risks, issues, mitigations, RAID log
├── integrations/           # GitHub, GitLab, Jira, Slack, Teams, Calendar
├── webhooks/               # Incoming/outgoing webhook handlers
├── api/                    # GraphQL API
└── templates/              # Base templates and partials
```

## 🛠️ Tech Stack

| Layer | Technology |
|-------|------------|
| **Backend** | Django 5.x, Django REST Framework |
| **Database** | PostgreSQL 16 |
| **Cache/Queue** | Redis 7 + Celery 5 |
| **Real-time** | Django Channels + WebSockets |
| **Search** | PostgreSQL Full Text Search |
| **Storage** | Local/S3/MinIO |
| **Auth** | Django Allauth (OAuth2: GitHub, GitLab, Google, Microsoft) |
| **API** | REST (DRF) + GraphQL (Graphene) |
| **Frontend** | Django Templates + HTMX + Alpine.js + Tailwind CSS |
| **Charts** | Chart.js |
| **Monitoring** | Sentry, Prometheus, Grafana |
| **Deployment** | Docker + Docker Compose / Kubernetes |

## 📋 Requirements

- Python 3.12+
- PostgreSQL 16+
- Redis 7+
- Docker & Docker Compose (for containerized deployment)

## 🚀 Quick Start

### Using Docker Compose (Recommended)

```bash
# Clone the repository
git clone <repository-url>
cd project_monitor

# Copy environment file and configure
cp .env.example .env
# Edit .env with your settings

# Start all services
docker-compose up -d

# Run migrations
docker-compose exec web python manage.py migrate

# Create superuser
docker-compose exec web python manage.py createsuperuser

# Access at http://localhost:8000
```

### Local Development (Without Docker)

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env for local development

# Set up database
createdb project_monitor
python manage.py migrate

# Create superuser
python manage.py createsuperuser

# Run development server
python manage.py runserver

# In another terminal, run Celery worker
celery -A config worker -l info

# In another terminal, run Celery beat
celery -A config beat -l info

# In another terminal, run Daphne for WebSockets
daphne -b 0.0.0.0 -p 8001 config.asgi:application
```

## 📦 Available Commands

Using the Makefile for common operations:

```bash
# Development
make install       # Full setup with Docker
make dev           # Start development environment
make dev-logs      # View logs
make dev-shell     # Open shell in web container

# Database
make migrate       # Run migrations
make makemigrations # Create new migrations
make seed          # Seed with sample data

# Testing
make test          # Run tests
make test-cov      # Run with coverage
make lint          # Run linting
make format        # Format code

# Docker
make build         # Build images
make up            # Start services
make down          # Stop services

# Production
make deploy        # Deploy to production
make backup        # Backup database and media
make restore       # Restore from backup
```

## 🔐 User Roles & Permissions

| Role | Permissions |
|------|-------------|
| **System Admin** | Full platform config, user management, global settings |
| **Portfolio Manager** | Cross-project view, budget approval, resource allocation |
| **Project Manager** | Project CRUD, sprint planning, reporting, team management |
| **Scrum Master** | Sprint ceremonies, impediment tracking, team health |
| **Developer** | Task updates, time logging, PR linking, code reviews |
| **QA/Tester** | Test case management, defect tracking, test runs |
| **Designer** | Design specs, asset management, feedback loops |
| **Stakeholder** | Read-only dashboards, comment on requirements |
| **Client** | Project-specific view, deliverable approval, feedback |

## 🔌 API Documentation

### REST API
- Base URL: `/api/v1/`
- Documentation: `/api/docs/` (Swagger UI) or `/api/redoc/` (ReDoc)
- Schema: `/api/schema/`

### GraphQL API
- Endpoint: `/api/graphql/`
- Playground: `/api/graphql/` (GraphiQL)

### Authentication
- JWT Bearer tokens via `/api/v1/auth/token/`
- Session authentication for web views
- OAuth2 via `/accounts/<provider>/login/`

## 🧪 Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific app tests
pytest apps/projects/tests/

# Run with specific markers
pytest -m "not slow"
```

## 📁 Project Structure Details

### Core Models
- **User**: Custom user model with email authentication, 2FA, preferences
- **Organization**: Multi-tenant workspaces with plans and limits
- **Project**: Hierarchical projects with methodology support
- **Task**: Flexible task model with types, workflows, dependencies
- **Sprint**: Time-boxed iterations with velocity tracking
- **Board**: Kanban/Scrum boards with columns, swimlanes, WIP limits

### Key Design Patterns
- **Soft Delete**: All models support soft deletion with `deleted_at`
- **Historical Records**: Full audit trail via `django-simple-history`
- **Polymorphic Relations**: Generic foreign keys for comments, attachments
- **Multi-tenancy**: Organization-scoped data isolation
- **Optimistic Locking**: Version fields for concurrent editing

## 🔧 Configuration

### Environment Variables
See `.env.example` for all available options.

Key settings:
- `DEBUG`: Enable debug mode
- `SECRET_KEY`: Django secret key (required)
- `ALLOWED_HOSTS`: Comma-separated hostnames
- `DATABASE_URL`: PostgreSQL connection string
- `REDIS_URL`: Redis connection string
- `EMAIL_*`: SMTP configuration

### Feature Flags
Toggle features via environment:
```bash
ENABLE_GANTT=true
ENABLE_ROADMAP=true
ENABLE_WIKI=true
ENABLE_TIME_TRACKING=true
ENABLE_BUDGET_TRACKING=true
ENABLE_RISK_MANAGEMENT=true
ENABLE_INTEGRATIONS=true
ENABLE_WEBHOOKS=true
ENABLE_GRAPHQL=true
```

## 🚢 Deployment

### Docker Production
```bash
# Build production images
docker-compose -f docker-compose.yml -f docker-compose.prod.yml build

# Deploy
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# Run migrations
docker-compose exec web python manage.py migrate

# Collect static files
docker-compose exec web python manage.py collectstatic --noinput
```

### Kubernetes
Helm charts available in `deploy/kubernetes/`.

### SSL/TLS
Configure with Let's Encrypt via cert-manager or nginx reverse proxy.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Code Style
- Python: Black (line length 100), isort
- Type hints required for new code
- Tests required for new features
- Follow Django best practices

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- [Django](https://www.djangoproject.com/) - The web framework for perfectionists
- [Django REST Framework](https://www.django-rest-framework.org/) - Web APIs made easy
- [Tailwind CSS](https://tailwindcss.com/) - Utility-first CSS framework
- [HTMX](https://htmx.org/) - High power tools for HTML
- [Alpine.js](https://alpinejs.dev/) - Rugged, minimal JavaScript framework
- [Chart.js](https://www.chartjs.org/) - Simple yet flexible JavaScript charting

## 📞 Support

- Documentation: `/docs/` (when deployed)
- Issues: GitHub Issues
- Discussions: GitHub Discussions
- Email: support@example.com

---

Built with ❤️ for software development teams everywhere.