# Getting Started Guide & Initial Setup

This guide walks you through starting a new application from this boilerplate template, verifying the automated setup, and completing the initial steps to begin active development.

---

## 1. Creating a New Repository from this Template

Since this is configured as a **GitHub Template Repository**, you can start a brand-new, clean project with a single click:

1. Navigate to the main page of this repository on GitHub.
2. Click the green **"Use this template"** button at the top right, then select **"Create a new repository"**.
3. Choose your new repository owner, enter a name (e.g., `my-new-django-api`), set the visibility, and click **"Create repository"**.

---

## 2. Automated Template Initialization (Zero-Touch Setup)

Once GitHub creates your repository, a custom background GitHub Action (`.github/workflows/template-init.yml`) runs automatically on the first push to the `main` branch. 

### What it does:
- Grabs your new repository's name.
- Updates your `pyproject.toml` package metadata to use your new repo name.
- Updates the main `local.yml` configuration so your Django container is uniquely named `your-repo-name_web`.
- Strips out template-only sections from the top of the main `README.md`.
- **Deletes itself** so no template initialization workflow files remain in your clean repository.
- Commits and pushes these modifications back to your `main` branch automatically.

---

## 3. Post-Creation Verification Checklist

After the repository is generated, you should perform these quick checks to verify the automation succeeded before starting your local docker containers:

1. **Check the Commits:**  
   Inspect your commit history on the `main` branch on GitHub. You should see a commit made by `GitHub Action` titled **"Initialize project: <your-repo-name>"**.
2. **Verify `pyproject.toml`:**  
   Open `pyproject.toml` and confirm that the project name has been updated:
   ```toml
   [project]
   name = "your-repo-name"
   ```
3. **Verify `local.yml`:**  
   Open `local.yml` and check that the web service has your updated container name:
   ```yaml
   web:
     container_name: your-repo-name_web
   ```
4. **Confirm Workflow Self-Deletion:**  
   Verify that the file `.github/workflows/template-init.yml` is no longer in your workspace.

---

## 4. Initial Local Setup Steps

To start writing code, complete the following local setup:

### Step A: Clone Your New Repository
```bash
git clone https://github.com/your-username/your-repo-name.git
cd your-repo-name
```

### Step B: Setup Environment Files
Create your environment configurations inside the `env/` directory:
- **Local development:** Create `env/.env.local`
- **Unit testing:** Create `env/.env.test`

Add the basic required configurations to `env/.env.local`:
```bash
DJANGO_DEBUG=True
DJANGO_SECRET_KEY=generate-a-secure-random-key-here
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,web
DJANGO_ADMIN_URL=admin-portal
POSTGRES_HOST=db
POSTGRES_PORT=5432
POSTGRES_DB=db
POSTGRES_USER=user
POSTGRES_PASSWORD=password
CACHE_PREFIX=your_app_cache
```

### Step C: Boot the Containers
```bash
docker compose -f local.yml up --build
```
This builds your virtual environment, boots PostgreSQL & Redis, applies all database migrations, and exposes the Django API at `http://localhost:8000`.

### Step D: Register the Master User
Run the following command to register your custom administrator account:
```bash
docker compose -f local.yml exec web python src/manage.py createsuperuser
```
*Remember: Since this template uses email as the primary login field, you will be prompted for an email address and password (no username is required).*

---

## 5. Critical Things to Remember

- **Django Debug Toolbar & Celery Workers:**  
  Unlike other boilerplates where you must toggle options because the Django Debug Toolbar (DDT) conflicts with background jobs, **this template has decoupled DDT from Celery entirely**. 
  - Django Debug Toolbar is **enabled by default** in local settings.
  - Celery processes can be toggled using `CELERY_PROCESS_ACTIVE = True/False` inside `src/config/settings/local.py` without breaking DDT.
- **Database URLs:**  
  The application utilizes `dj-database-url` to parse database parameters dynamically from separate environment keys. You do not need to manually interpolate connection strings.
- **Git Branch Strategy:**  
  - Direct pushes are only permitted on `main`.
  - Pushing to `main` automatically creates a Pull Request into `staging`.
  - Merging `staging` into `prod` represents your production deployment pipeline.
