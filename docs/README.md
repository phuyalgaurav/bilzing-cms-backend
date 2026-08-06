# DRF Django Docker Boilerplate Documentation

Welcome to the documentation for the **Django Rest Framework (DRF) Docker Boilerplate**. This boilerplate is meticulously designed for high-performance, secure, and modern Django backend development. It integrates powerful tooling such as Astral's `uv` for dependency management, Docker and Docker Compose for containerized environments, Celery for asynchronous background tasks, and pre-configured continuous integration (CI/CD) pipelines.

---

## Documentation Index

### 1. [Getting Started & Initial Setup](getting_started.md)
*How to instantiate a new application using this template and check the initialization progress:*
- Using the GitHub "Use this template" button.
- Verifying the automated `template-init` run.
- Cloning the repository and completing initial local setups (env, databases).
- Registering the superuser.
- Key things to remember.

### 2. [Architecture & Coding Choices](architecture.md)
*Learn about the key design choices made in this template, including:*
- Modern package management with `uv`.
- Multi-stage Docker builds.
- Database architecture (e.g., ShortUUID vs Auto-increment IDs).
- Authentication design with Custom Users and JWT.
- Clean code architecture (Base Apps, custom helpers, viewsets, filters, and paginators).

### 3. [Usage Guide](usage.md)
*A complete step-by-step guide on how to utilize this template for development:*
- Environment variables and settings files.
- Managing migrations and database schemas.
- Using Celery workers and scheduler tasks.
- Running tests and coverage reports.
- Git workflow and branch policy.

### 4. [Nginx Reverse Proxy Blueprint](nginx_reverse_proxy.md)
*A detailed architectural plan and implementation guide for adding Nginx as a reverse proxy:*
- Why Nginx is required for production.
- Production multi-container architecture.
- Full `nginx.conf` and Docker Compose integration plans.
- Handling static/media asset serving.
- Incorporating SSL/TLS certificates via Let's Encrypt / Certbot.

---

## Technical Stack At A Glance

- **Backend Framework:** Django 5.2+ & Django Rest Framework (DRF) 3.16+
- **Database:** PostgreSQL 18
- **Cache & Message Broker:** Redis
- **Background Worker:** Celery 5.5+ & django-celery-beat (Scheduler)
- **Dependency Manager:** UV (Astral)
- **Authentication:** Custom User + SimpleJWT (JSON Web Tokens) + django-allauth (Google/Social Login ready)
- **Documentation:** Swagger/OpenAPI (via `drf-yasg`)
- **CI/CD & Automation:** GitHub Actions (Automated test coverage, automatic staging PRs, template auto-initialization)
