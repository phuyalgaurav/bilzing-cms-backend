# Nginx Reverse Proxy Integration Plan (Multi-Tier Edge Architecture)

This document outlines the detailed architectural blueprint, configurations, and step-by-step instructions for deploying an **internal Nginx reverse proxy** acting behind a **Main Host-Level Edge Reverse Proxy** (with Cloudflare handling edge SSL).

---

## 1. Multi-Tier Production Architecture

In this deployment topology, SSL/TLS is handled at the network edge by **Cloudflare**. The traffic then flows to your VPS host, which runs a **Main Host Edge Nginx** natively. This main Nginx routes traffic down to the containerized internal Nginx on port `8082` of the host system.

The internal Nginx container serves the static and media assets and forwards application requests to **Gunicorn** on port `8000`. This decouples the application deployment from SSL renewal operations entirely, eliminating the need for Certbot containers inside this project.

```mermaid
graph TD
    Client([Internet Client]) -- HTTPS / Port 443 --> CF[Cloudflare Edge SSL]
    CF -- HTTP/HTTPS --> HostNginx[Main Host-Level Edge Nginx]
    HostNginx -- Proxy Pass / Port 8082 --> ContainerNginx[Container Nginx]
    ContainerNginx -- Serve Directly --> Static[(Static & Media Volume)]
    ContainerNginx -- Proxy Pass / Port 8000 --> Django[Gunicorn / Django App]
```

### Key Benefits:
- **No Certbot Overhead:** The containerized stack is lighter and does not need to handle renewal challenges or manage internal volumes for SSL.
- **Port Isolation:** Ports `80` and `443` are managed solely by the host system's main edge proxy. The internal stack remains hidden behind host port `8082`.
- **Stateless Containers:** Containers are fully stateless regarding certificates, making them highly portable and easier to scale.

---

## 2. Production Architecture Blueprint

The simplified production stack consists of the following components inside `prod.yml`:

1. **`db` (PostgreSQL):** Internal database.
2. **`redis` (Redis):** Internal cache & task queue.
3. **`web` (Gunicorn/Django):** The WSGI application server, running on port `8000` inside the internal Docker network.
4. **`celery`:** Asynchronous workers and tasks.
5. **`nginx`:** Internal proxy container mapping host port `8082` to container port `80`, with shared static volumes.

---

## 3. Configuration Files

### A. Internal Nginx Configuration
This configuration sits inside the container. It targets the domain name, serves static files natively, and proxies dynamic requests down to Gunicorn on port `8000`.

**File:** `compose/production/nginx/nginx.conf`
```nginx
user nginx;
worker_processes auto;
error_log /var/log/nginx/error.log warn;
pid /var/run/nginx.pid;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;

    # Logging format
    log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                    '$status $body_bytes_sent "$http_referer" '
                    '"$http_user_agent" "$http_x_forwarded_for"';
    access_log /var/log/nginx/access.log main;

    # Performance tuning
    sendfile on;
    tcp_nopush on;
    tcp_nodelay on;
    keepalive_timeout 65;
    types_hash_max_size 2048;
    client_max_body_size 20M; # Max size for media uploads

    # Gzip Compression
    gzip on;
    gzip_disable "msie6";
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml application/xml+rss text/javascript;

    # Upstream server pointing to Django
    upstream django_app {
        server web:8000;
    }

    # HTTP server - serves static assets and reverse-proxies to Django Gunicorn
    server {
        listen 80;
        server_name app2-backend.phuyalgaurav.com.np;

        # Static Assets
        location /static/ {
            alias /app/src/static_collected/;
            expires 30d;
            add_header Cache-Control "public, no-transform";
        }

        # User-uploaded Media Assets
        location /media/ {
            alias /app/src/media_collected/;
            expires 30d;
            add_header Cache-Control "public, no-transform";
        }

        # Route API and main requests to Gunicorn
        location / {
            proxy_pass http://django_app;
            proxy_redirect off;

            # Forward headers for security and request metadata
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_set_header X-Forwarded-Host $server_name;
        }
    }
}
```

### B. Production Docker Compose Configuration
This file orchestrates our stack on the server. Notice how the host port `8082` maps to the internal Nginx's port `80`.

**File:** `prod.yml`
```yaml
services:
  db:
    image: postgres:18
    restart: always
    environment:
      POSTGRES_USER: user
      POSTGRES_PASSWORD: password
      POSTGRES_DB: db
    volumes:
      - prod_db_data:/var/lib/postgresql/data

  redis:
    image: redis:alpine
    restart: always

  web:
    build:
      context: .
      dockerfile: compose/Dockerfile
    restart: always
    command:
      [
        "/venv/bin/gunicorn",
        "--workers",
        "3",
        "--bind",
        "0.0.0.0:8000",
        "config.wsgi:application",
      ]
    volumes:
      - static_volume:/app/src/static_collected
      - media_volume:/app/src/media_collected
    env_file:
      - env/.env.prod
    depends_on:
      - db
      - redis

  celery:
    build:
      context: .
      dockerfile: compose/Dockerfile
    restart: always
    command: ["compose/local/celery_start.sh"]
    env_file:
      - env/.env.prod
    depends_on:
      - redis

  nginx:
    image: nginx:alpine
    restart: always
    ports:
      - "8082:80"
    volumes:
      - ./compose/production/nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - static_volume:/app/src/static_collected:ro
      - media_volume:/app/src/media_collected:ro
    depends_on:
      - web

volumes:
  prod_db_data:
    driver: local
  static_volume:
    driver: local
  media_volume:
    driver: local
```

---

## 4. Main Host-Level Edge Nginx Setup

To route internet traffic down to your container stack from the VPS host, you must configure a native virtual host block inside the VPS's primary Nginx instance (typically located at `/etc/nginx/sites-available/`).

Create or append the following block on your VPS host system:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name app2-backend.phuyalgaurav.com.np;

    # Redirect all HTTP requests to HTTPS
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name app2-backend.phuyalgaurav.com.np;

    # SSL Certificates managed on VPS host (or fallback self-signed since Cloudflare is at edge)
    ssl_certificate /etc/letsencrypt/live/app2-backend.phuyalgaurav.com.np/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app2-backend.phuyalgaurav.com.np/privkey.pem;

    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers on;
    ssl_ciphers "EECDH+AESGCM:EDH+AESGCM:AES256+EECDH:AES256+EDH";

    # Proxy all traffic to the containerized Nginx on port 8082
    location / {
        proxy_pass http://127.0.0.1:8082;
        proxy_redirect off;

        # Forward crucial headers to let Django know SSL is active and request origins are preserved
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $server_name;
        
        # Enable support for websockets/streaming if needed
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

This ensures complete isolation of concerns: Cloudflare safeguards the edge, the Host Nginx manages host certificates and routes domain traffic, and the containerised internal stack remains lightweight, robust, and completely independent of system certificates.
