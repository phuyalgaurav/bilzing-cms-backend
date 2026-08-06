# Usage Guide

This guide details how to setup, run, test, and utilize this boilerplate for active software development.

---

## 1. Project Initialization & Auto-Setup
This repository includes an **automated template initialization workflow** (`.github/workflows/template-init.yml`). 

When you instantiate a new repository from this template:
1. On your very first push to `main`, GitHub Actions automatically triggers the template initializer.
2. The script extracts your repository name and replaces the generic `"DRF-boilerplate"` references inside `pyproject.toml`, `local.yml`, and `README.md`.
3. It deletes the initialization workflow file itself to avoid redundant runs.
4. It commits and pushes these changes directly back to your `main` branch.

---

## 2. Setting Up Environment Variables
You must set up your environment variables before running the application. The system requires an environment configuration file:
- For local development: `env/.env.local`
- For tests: `env/.env.test`

#### Required Keys in `.env.local`:
```bash
DJANGO_DEBUG=True
DJANGO_SECRET_KEY=your-super-secret-key-goes-here
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,web
DJANGO_ADMIN_URL=admin-portal
POSTGRES_HOST=db
POSTGRES_PORT=5432
POSTGRES_DB=db
POSTGRES_USER=user
POSTGRES_PASSWORD=password
CACHE_PREFIX=boilerplate_cache
```

---

## 3. Launching Local Development Containers
The system uses `local.yml` to spin up PostgreSQL, Redis, Django, and Celery.

### Running standard services (Database, Cache, and Django API):
To boot up the main backend services:
```bash
docker compose -f local.yml up --build
```
This command builds the multi-stage docker image, starts the databases, and runs the Django application at [http://localhost:8000/](http://localhost:8000/).

### Automated Migrations on Startup:
The Django container utilizes `compose/local/entrypoint.sh` as its entrypoint script, which automatically:
1. Scans for schema definitions and generates migration files (`makemigrations`).
2. Applies database changes to the PostgreSQL instance (`migrate`).
3. Spins up the live server with hot-reloading active.

### Running with Celery Workers:
To run the background workers, use Docker Compose **Profiles**. By default, Celery is isolated so that developers who do not need background jobs can save memory. To run with Celery active:
```bash
docker compose -f local.yml --profile celery up --build
```

#### Debugging with Celery (DDT Conflict):
*Note: If you run Celery with Django Debug Toolbar (DDT) active in your browser, DDT may intercept async contexts or result in slow operations. In `src/config/settings/local.py`, toggle:*
```python
CELERY_PROCESS_ACTIVE = True  # Set to True when running workers, False for synchronous eager tasks.
```

---

## 4. Registering a Superuser
To access the Django Admin interface (hosted at `http://localhost:8000/admin-portal/` as defined by your `DJANGO_ADMIN_URL` setting):
1. Shell into the running container:
   ```bash
   docker compose -f local.yml exec web python src/manage.py createsuperuser
   ```
2. Enter your email (it acts as your unique identifier) and set your password.

---

## 5. Running Tests and Code Coverage
A separate orchestration file, `test.yml`, is provided specifically to run unit tests in an isolated, deterministic environment using PostgreSQL.

To run the full test suite and inspect test coverage:
```bash
docker compose -f test.yml run web
```

### What this does under the hood:
The test suite utilizes the custom `compose/test/entrypoint.sh` script, which:
1. Executes unit tests while running the `coverage` collection tool:
   ```bash
   python -m coverage run --omit="*/migrations/*,*/templates/*" src/manage.py test
   ```
2. Generates a readable CLI code-coverage report outlining exactly which files lack test coverage:
   ```bash
   python -m coverage report -m
   ```

---

## 6. Git & Deployment Workflow
The repository enforces a structured, automated git pipeline that promotes stable development:

```mermaid
gitGraph
    commit id: "Initial template"
    branch staging
    branch prod
    checkout main
    commit id: "Feature A"
    commit id: "Feature B"
    commit id: "Push to main" tag: "auto-PR"
    checkout staging
    merge main id: "Automatic PR validation"
    checkout prod
    commit id: "Manual PR" tag: "Prod deploy"
```

### Git Workflow Rules:
1. **Develop in `main`:** Push your functional code directly to `main` (or merge standard developer feature branches into `main`).
2. **Automated Pull Request to Staging:** 
   - Upon pushing a change to `main`, the `.github/workflows/create-pr.yml` pipeline is triggered.
   - It automatically generates a Pull Request merging your latest code into the `staging` branch and assigns reviewers.
3. **Deploying to Production:**
   - Once testing is validated on the `staging` environment, create a manual Pull Request merging `staging` into `prod`. This triggers a deployment to production.
