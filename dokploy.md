# Dokploy Deployment Guide

## Application Type

Deploy this service as a Dokploy `Application` using the repository `Dockerfile`.

## Required Environment Variables

- `OPENROUTER_API_KEY`
- `MODEL`
- `COMPOSIO_API_KEY`
- `COMPOSIO_USER_ID`
- `REACTIVATION_STATE_DIR=/app/data`
- `PORT=8000`

## Health Checks

- Liveness path: `/health`
- Readiness path: `/ready`

## Persistent Storage

Mount a persistent volume at `/app/data` so the SQLite state file survives restarts.

## Runtime Notes

- The service binds on `0.0.0.0`.
- Keep the initial deployment at a single replica because persistence is local SQLite.
- Wire the public base URL into n8n so it can call `POST /reactivation/outbound` and `POST /reactivation/reply`.
