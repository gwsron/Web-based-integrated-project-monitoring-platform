# Contributing to Project Monitoring Platform

Thank you for your interest in contributing to Project Monitoring Platform! This document provides guidelines and instructions for contributing.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Workflow](#development-workflow)
- [Code Style](#code-style)
- [Testing](#testing)
- [Pull Request Process](#pull-request-process)
- [Reporting Bugs](#reporting-bugs)
- [Feature Requests](#feature-requests)

## Code of Conduct

This project adheres to a Code of Conduct. By participating, you are expected to uphold this code. Please report unacceptable behavior to conduct@projectmonitor.example.com.

## Getting Started

### Prerequisites

- Python 3.12+
- PostgreSQL 16+
- Redis 7+
- Docker & Docker Compose (recommended)

### Setting Up Development Environment

1. Fork the repository
2. Clone your fork:
   ```bash
   git clone https://github.com/yourusername/project-monitor.git
   cd project-monitor
   ```

3. Set up environment:
   ```bash
   cp .env.example .env
   # Edit .env with your settings
   ```

4. Start development environment:
   ```bash
   make install
   make dev
   ```

5. Run migrations and create superuser:
   ```bash
   make migrate
   make superuser
   ```

## Development Workflow

### Branch Naming

- Feature branches: `feature/description-of-feature`
- Bug fixes: `fix/description-of-bug`
- Hotfixes: `hotfix/description-of-hotfix`
- Documentation: `docs/description-of-changes`

### Commit Messages

Follow conventional commits format:

```
type(scope): description

[optional body]

[optional footer]
```

Types:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting, etc.)
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks

Example:
```
feat(projects): add project archiving functionality

- Add archive/unarchive endpoints
- Update project status enum
- Add archive permission check

Closes #123
```

## Code Style

### Python

- **Formatter**: Black (line length 100)
- **Import Sorting**: isort (Black profile)
- **Linting**: flake8
- **Type Checking**: mypy (strict mode)

Run formatting:
```bash
make format
```

Run linting:
```bash
make lint
```

Run type checking:
```bash
make typecheck
```

### Django Best Practices

- Use class-based views where appropriate
- Use Django REST Framework serializers for API
- Use `select_related` and `prefetch_related` for query optimization
- Use database transactions for atomic operations
- Follow Django's security best practices
- Use `get_object_or_404` for single object retrieval
- Use `PermissionRequiredMixin` for class-based views

### Frontend

- **CSS Framework**: Tailwind CSS
- **JavaScript**: Alpine.js for interactivity
- **HTMX**: For partial page updates
- **Icons**: Lucide icons

## Testing

### Running Tests

```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run specific app tests
pytest apps/projects/tests/

# Run with specific markers
pytest -m "not slow"
pytest -m "integration"
```

### Writing Tests

- Write tests for all new features
- Use pytest fixtures for common setup
- Mock external services
- Aim for >80% code coverage
- Use descriptive test names: `test_<feature>_<scenario>_<expected_result>`

Example:
```python
def test_task_creation_with_valid_data_returns_201(api_client, project, user):
    api_client.force_authenticate(user=user)
    response = api_client.post(f'/api/v1/projects/{project.id}/tasks/', {
        'title': 'New Task',
        'task_type': task_type.id,
    })
    assert response.status_code == 201
    assert response.data['title'] == 'New Task'
```

## Pull Request Process

1. Ensure all tests pass
2. Update documentation if needed
3. Add changelog entry
4. Request review from maintainers
5. Address review comments
5. Squash commits if requested
6. Merge after approval

### PR Checklist

- [ ] Tests pass
- [ ] Code formatted with Black
- [ ] Imports sorted with isort
- [ ] Linting passes
- [ ] Type checking passes
- [ ] Documentation updated
- [ ] Changelog entry added
- [ ] No merge conflicts

## Reporting Bugs

Use the GitHub issue tracker with the bug report template:

1. **Description**: Clear description of the bug
2. **Steps to Reproduce**: Detailed steps
3. **Expected Behavior**: What should happen
4. **Actual Behavior**: What actually happens
5. **Environment**: OS, Python version, browser, etc.
6. **Screenshots**: If applicable
6. **Logs**: Relevant error logs

## Feature Requests

Use the GitHub issue tracker with the feature request template:

1. **Problem**: What problem does this solve?
2. **Solution**: Proposed solution
3. **Alternatives**: Other solutions considered
4. **Additional Context**: Mockups, references, etc.

## Development Tips

### Useful Commands

```bash
# Open Django shell
make shell

# Open database shell
make dev-db

# View logs
make dev-logs

# Run specific management command
make cmd command="seed_data"

# Collect static files
make collectstatic
```

### Debugging

- Use `django-debug-toolbar` in development
- Check logs in `logs/django.log`
- Use Django's `logging` module
- Enable SQL query logging: `DEBUG=True` and check console

### Database Migrations

```bash
# Create new migration
make makemigrations

# Apply migrations
make migrate

# Show migration plan
docker-compose exec web python manage.py showmigrations
```

### Working with Celery

```bash
# Monitor tasks
docker-compose exec web celery -A config inspect active

# Purge queue
docker-compose exec web celery -A config purge
```

## Release Process

1. Update version in `pyproject.toml`
2. Update `CHANGELOG.md`
3. Create release branch
6. Tag release
7. Deploy to staging
7. Deploy to production

## Questions?

- Check existing issues and discussions
- Join our Discord/Slack community
- Email: dev@projectmonitor.example.com

Thank you for contributing!