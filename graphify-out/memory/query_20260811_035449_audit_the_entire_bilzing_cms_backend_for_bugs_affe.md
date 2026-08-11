---
type: "audit"
date: "2026-08-11T03:54:49.678849+00:00"
question: "Audit the entire Bilzing CMS backend for bugs affecting public APIs, RBAC, authentication, tenant cleanup, deployment lifecycle, workflows, CI, and security"
contributor: "graphify"
outcome: "useful"
source_nodes: ["TenantIdentificationMiddleware", "PublicResourceViewSet", "AdminResourceViewSet", "TenantSite", "DeploymentLog", "OrdersSerializer"]
---

# Q: Audit the entire Bilzing CMS backend for bugs affecting public APIs, RBAC, authentication, tenant cleanup, deployment lifecycle, workflows, CI, and security

## Answer

Found and fixed public contract filtering, replayable auth tokens, publication/workflow RBAC bypasses, orphaned record context, tenant storage namespace cleanup, deployed-domain tracking, inventory races and negative stock, exposed legacy account/debug endpoints, incomplete CI test discovery, tracked SQLite legacy state, unsafe Docker build context, production dev dependencies/root workers, and vulnerable dependency locks. Added regression coverage and verified 79 tests, migration drift, Compose config, and zero known Python/Node production dependency vulnerabilities.

## Outcome

- Signal: useful

## Source Nodes

- TenantIdentificationMiddleware
- PublicResourceViewSet
- AdminResourceViewSet
- TenantSite
- DeploymentLog
- OrdersSerializer