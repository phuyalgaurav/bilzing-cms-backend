# Architecture & Coding Choices

This document explains the key engineering decisions, structural paradigms, and libraries chosen for this boilerplate. The project is designed with modularity, performance, and industrial-grade security in mind.

---

## 1. Dependency Management with `uv`
Instead of standard `pip`, `poetry`, or `pipenv`, this project utilizes **`uv`** (by Astral), an extremely fast Python package installer and resolver written in Rust.

### Why `uv`?
- **Speed:** It is 10–100x faster than traditional tools, dramatically decreasing Docker image build times and developer feedback loops.
- **Unified Standard:** It fully adheres to PEP 517/621, using a standard `pyproject.toml` file to declare project metadata, requirements, and development dependency groups.
- **Locked Dependencies:** It generates a robust, platform-independent `uv.lock` file, guaranteeing 100% reproducible builds across development, testing, and production.
- **Dependency Groups:** Dependencies are grouped logically (e.g., `local` for debug tools, `test` for testing and coverage libraries), keeping the production image clean.

---

## 2. Multi-Stage Docker Builds
The `compose/Dockerfile` utilizes a modern multi-stage build strategy, dividing the build process into a `builder` phase and a `runtime` phase.

```mermaid
graph TD
    A[python:3.13-slim Base] --> B[Builder Stage]
    B --> C[Install Build Tools & uv]
    C --> D[uv sync locked dependencies]
    D --> E[Runtime Stage]
    E --> F[Copy Python virtualenv /venv]
    E --> G[Copy Application Source Code]
    F --> H[Final Lightweight Production Image]
    G --> H
```

### Key Decisions in Dockerfile:
- **Separation of Concerns:** Compiler utilities (like `build-essential` and `curl` to fetch `uv`) are restricted to the `builder` stage and are absent in the `runtime` stage.
- **Caching mounts:** Commands use `--mount=type=cache,target=/root/.cache` to cache packages, making incremental image builds near-instantaneous.
- **Minimal Footprint:** The final `runtime` stage is built on a clean `python:3.13-slim` image, keeping the attack surface and image size as small as possible. It runs the pre-compiled packages directly from the copied virtual environment (`/venv`).

---

## 3. Database Architecture & Models
The project implements database standards inside `apps.base.models` that are inherited by feature models.

### A. Non-Guessable Primary Keys (`ShortUUIDField`)
Traditional incremental integer IDs (`1, 2, 3...`) expose database volumes to attackers, allow enumeration attacks, and reveal business metrics (e.g., number of registered users). 
- This boilerplate uses **`ShortUUIDField`** (from the `shortuuid` library) for model primary keys (`idx`).
- It produces a compact, 22-character, URL-safe, base57-encoded UUID (e.g., `vytxePnS29b792vBXYbK8v`), which is cleaner than a standard 36-character UUID while retaining identical security.

### B. Auditability Mixins
The template includes base abstract classes to enforce record-keeping seamlessly:
- **`TimeAuditModel`:** Automatically tracks record creation and update times using standard `created_at` and `updated_at` timestamps.
- **`UserAuditModel`:** Implements `created_by` and `updated_by` foreign keys linked to the Custom User model. The `related_name` utilizes dynamic format strings `"%(app_label)s_%(class)s_created_by"`, preventing naming collisions when multiple models inherit this mixin.
- **`BaseModel` & `BaseUserModel`:** Concrete abstract models compiling these audit mechanisms alongside the `ShortUUIDField` primary key.

### C. Standardized Meta-Models
- **`SEOBaseModel`:** Incorporates standard metadata attributes (`meta_title`, `meta_description`, `meta_keywords`, `slug`, and `seo_image`) for objects requiring search engine crawling or social media previews.
- **`Config`:** A global, database-backed Key-Value store allowing administrators to adjust runtime variables without redeploying code.
- **`Country`:** A pre-modeled entity with a dynamic PostgreSQL `JSONField` metadata column (`meta`) to store extra regional configurations flexibly.

---

## 4. Custom API Abstractions
To avoid repetitive code in REST API endpoints, the boilerplate provides base abstractions under `apps.base`:

### A. Modular Viewsets
- **`BasePrivateModelViewSet`:** A secure-by-default class that requires JWT token authentication (`IsAuthenticated`). It automatically equips the view with standard Django-Filter, SearchFilter, and OrderingFilter backends.
- **`BasePublicModelViewSet`:** A read-only, open-to-all viewset (`ReadOnlyModelViewSet` with `AllowAny`) meant for public directory endpoints (e.g., catalog items, active configurations).

### B. Dynamic Pagination (`CustomPagination`)
Overriding DRF's default pagination, `CustomPagination` provides dynamic, client-controlled pagination:
- Clients can request specific block sizes via the `?page_size={int}` query parameter (e.g., request 50 elements instead of the default 9).
- Prevents database overloading by parsing user inputs safely inside a try-except block.

### C. DateRangeFilter
The base filters provide a ready-made `DateRangeFilter` enabling developers to quickly filter records between custom intervals (`start_date` and `end_date` lookup against the `created_at` timestamp).

---

## 5. Asynchronous Queue & Schedulers (Celery)
For background processes, delayed emails, or heavy API integrations, the template implements a pre-wired Celery cluster using Redis as the message broker and result backend.

### Key Decisions & Integrations:
- **Django-Celery-Beat Integration:** The boilerplate integrates database-driven scheduling via `django_celery_beat`. This allows users to configure recurring tasks dynamically inside the Django Admin panel without writing code.
- **System Health Checking:** The `test-celery` endpoint and `test_celery` task don't just echo values. They run active diagnostics against the Celery cluster using `app.control.inspect()`, pulling real-time stats, worker availability, registered tasks, and active payloads. This acts as a ready-made health-check/heartbeat endpoint for monitoring.
- **Eager Local Mode:** In local development, if you do not want to run a separate Celery container, setting `CELERY_PROCESS_ACTIVE = False` in `local.py` will toggle `CELERY_TASK_ALWAYS_EAGER = True`. This forces tasks to run synchronously in the same thread, streamlining debugging (especially when using the **Django Debug Toolbar**, which does not intercept separate processes).

---

## 6. Security and Signer Helpers
The template implements cryptographic utility methods in `apps.base.utils`:
- **`encode_pk_to_base64`:** Uses Django's `TimestampSigner` to sign a primary key (or any string) securely.
- **`decode_pk_with_expiry`:** Decrypts and unsigns the key while verifying that the token has not expired (defaults to `86400` seconds / 24 hours).
- **Benefits:** Ideal for creating stateless, database-free expiration links, such as account confirmation buttons, password resets, or secure sharing tokens.

---

## 7. Authentication and Custom User Model
The template implements a custom user schema rather than utilizing Django's default `User` model, which is a critical best practice before any initial database migrations are executed.

### Custom User Characteristics (`apps.users.models.CustomUser`):
- **Email Primary Identifier:** Replaces Django's default username-based login. The `USERNAME_FIELD` is mapped to `email`, and email addresses are enforced as unique.
- **ShortUUID Primary Key:** Like other models, `CustomUser` uses a non-guessable `idx` instead of an integer sequence.
- **Clean Structure:** Retains compatible Django permission schemas via `PermissionsMixin` while removing unnecessary legacy attributes.
- **JWT Authentication:** SimpleJWT handles session tokens natively. It is configured to utilize custom expiration windows (which can be customized for local and production separately).
- **Social Auth Ready:** `django-allauth` is pre-installed and configured to quickly enable third-party single-sign-on (SSO), such as Google accounts.
