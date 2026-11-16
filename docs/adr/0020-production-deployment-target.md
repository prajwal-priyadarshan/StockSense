# ADR 0020: Production deployment target

Status: proposed (recommendation)
Date: 2026-11-16

Context: `ARCHITECTURE.md` §11 describes tier A (single host) and tier B (small cluster, Kubernetes). The
repository has Docker Compose for infrastructure only; no manifests exist. The owner cannot pay recurring
subscriptions.

Decision: **Tier A: a single host running Docker Compose**, self-hosted Postgres with `pg_basebackup` and WAL
archiving to the S3-compatible store, Redis, Redpanda and Temporal. Kubernetes manifests are deferred to a
later ADR, triggered by real load or by serving other tenants.

Prerequisites before any deployment: pin all container image tags (they currently use `latest`), add the
application services to a compose file, and run a timed restore drill.

Alternatives considered: managed Kubernetes (recurring cost, operational overhead); managed Postgres
(recurring cost).

Consequences: Single-host means no high availability; document recovery time and recovery point objectives
honestly. `infra/k8s/` is not created.
