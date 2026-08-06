# DRF Django Docker Boilerplate

Welcome to this industrial-grade, fully containerized Django Rest Framework (DRF) boilerplate template. This template is designed for building highly performant, secure, and modern Django backend applications.

---

## 📖 Table of Documentation

To help you get started quickly and understand the design and integration choices, we have compiled comprehensive documentation in the `/docs` folder:

1. **[Getting Started & Initial Setup](docs/getting_started.md)**  
   *How to instantiate a new application using the **"Use this template"** button, verify automated name initializations, setup local `.env` files, run docker services, and register your administrator account.*
2. **[Architecture & Coding Choices](docs/architecture.md)**  
   *An in-depth explanation of our dependency manager (`uv`), multi-stage Docker builds, database abstractions (e.g., ShortUUID primary keys instead of guessable integers, auditing mixins), security tools, and custom API layers.*
3. **[Usage Guide](docs/usage.md)**  
   *How to manage database migrations, run Celery background workers and DB-driven periodic tasks, execute unit tests with code coverage metrics, and navigate the branching policy.*
4. **[Nginx Reverse Proxy Integration Plan](docs/nginx_reverse_proxy.md)**  
   *A complete DevOps-engineered plan for routing production traffic using **Cloudflare** for edge SSL, native **Host-Level Nginx** on your VPS for virtual host routing, and our internal containerized **Nginx** (mapped on host port `8082`) for static asset serving.*

---

## 🛡️ Solved Limitations

*   **Django Debug Toolbar & Celery Workers:** Previously, using Celery workers inside Docker meant manually toggling `CELERY_PROCESS_ACTIVE` because the Django Debug Toolbar (DDT) would fail or conflict. **We have decoupled DDT from Celery.** They now run simultaneously and flawlessly in your local environment.
*   **Decoupled SSL Management:** Certbot and SSL certificates are no longer baked directly into the container stack, which simplifies multi-app VPS setups. Instead, SSL/TLS is handled at the network edge by Cloudflare, allowing your containers to remain lightweight and fully portable on host port `8082`.

---

## 🗺️ Git Workflow & Branches

This repository enforces a structured, automated deployment pipeline:
- **`main`**: Development branch. Direct pushes are allowed here. Pushing to `main` triggers continuous testing and automatically creates an automated Pull Request to the `staging` branch.
- **`staging`**: Staging environment branch.
- **`prod`**: Production environment branch. Merging `staging` into `prod` triggers the live production deployment.

*Last reviewed and updated: May 2026*
