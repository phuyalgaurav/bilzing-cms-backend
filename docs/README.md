# Bilzing CMS documentation

These docs describe the current backend and canonical tenant admin. Runtime
discovery endpoints remain the final source of truth for a tenant’s enabled
features and field contracts.

## Platform operators

1. [Getting started](getting_started.md)
2. [Architecture](architecture.md)
3. [Configuration](configuration.md)
4. [Tenant lifecycle](tenant_lifecycle.md)
5. [Operator command reference](usage.md)
6. [Deployment and CI/CD](deployment.md)
7. [Email delivery](email.md)
8. [Nginx reverse proxy](nginx_reverse_proxy.md)
9. [Security operations](security_operations.md)
10. [Troubleshooting](troubleshooting.md)

## Tenant-admin developers and users

1. [Canonical admin frontend contract](admin_frontend_template.md)
2. [Tenant admin user guide](admin_guide.md)
3. [Roles and action permissions](rbac.md)
4. [Module and workflow reference](modules.md)

## Consumer-frontend developers

1. [Consumer frontend integration](user_frontend_integration.md)
2. [API endpoint reference](api_endpoints.md)
3. [Module matrix](modules.md)

## Documentation rules

- Use canonical resource routes returned by discovery; do not construct old
  module-key/resource-type URLs.
- Treat `/api/v1/tenant-capabilities/` as the public integration contract.
- Treat `/api/v1/admin/modules/` as the authenticated admin contract.
- Treat backend `allowed_actions` as authoritative for buttons and mutations.
- Never document or expose real secrets, tenant passwords, or deployment keys.
