# Dokploy Deployment Guide

This project is ready to run as a Dockerfile-based FastAPI application on Dokploy.

## Docker Requirement Clarification

You do not need Docker installed on your local machine just to deploy this app with Dokploy.

What matters is:

- Docker is available on the server Dokploy deploys to
- or Dokploy is installed on a server that already has Docker working

In practice for this project:

- local machine Docker: optional
- DigitalOcean droplet / Dokploy target server Docker: required

Dokploy will build and run this repository using the server-side Docker engine from the repo's [Dockerfile](/F:/Personal/CrewAI/ai_reactivation_specialist/Dockerfile).

The app entrypoint is:

- `uvicorn ai_reactivation_specialist.main:app`
- binds to `0.0.0.0`
- uses `PORT`
- stores local SQLite state under `/app/data`

## 1. DigitalOcean Droplet Prerequisites

Use an Ubuntu droplet with:

- at least `2 GB RAM`
- Docker installed
- ports `80` and `443` open
- a domain or subdomain pointed at the droplet IP

Recommended DNS:

- `reactivation.yourdomain.com` -> your droplet public IP

If Dokploy is already installed on this droplet, continue to section 3.

## 2. Connect Dokploy To The Droplet

You have two common setups:

### Option A: Dokploy runs on the same droplet

This is the simplest setup. Deploy the app directly as a Dokploy `Application`.

### Option B: Dokploy runs elsewhere and manages this droplet remotely

In Dokploy:

1. Open `Servers`
2. Add a new server
3. Enter the droplet public IP
4. Use the SSH user for the droplet, usually `root` or a sudo-enabled deploy user
5. Add the SSH private key Dokploy should use
6. Test the connection
7. Save the server

Dokploy needs working SSH access to manage Docker on the droplet.

## 3. Create The Application In Dokploy

In Dokploy:

1. Click `Create Application`
2. Select the target server
3. Choose the Git source for this repository
4. Select branch `codex/reactivation-specialist`
5. Choose build type `Dockerfile`
6. Use the repo root as the build context

Use these application settings:

- Build type: `Dockerfile`
- Dockerfile path: `./Dockerfile`
- Exposed/internal port: `8000`
- Start command override: leave empty
- Restart policy: `unless-stopped`

This repo already defines the runtime command in [Dockerfile](/F:/Personal/CrewAI/ai_reactivation_specialist/Dockerfile).

## 4. Environment Variables

Set these in Dokploy Application -> Environment:

- `COMPOSIO_API_KEY=...`
- `MODEL=openai/gpt-4o-mini` or your preferred tool-capable model
- `PORT=8000`
- `REACTIVATION_STATE_DIR=/app/data`
- `REACTIVATION_STATE_DB_NAME=reactivation.db`

Optional:

- `REACTIVATION_APP_LOG_LEVEL=info`

Notes:

- `COMPOSIO_USER_ID` is not a global app setting in this implementation. The runtime expects tenant-specific `composio_entity_id` values in the request payload coming from n8n.
- If you use OpenRouter or another provider, also add the provider API key your CrewAI model needs, for example `OPENROUTER_API_KEY=...`.

## 5. Persistent Volume

This app uses SQLite, so you need persistent storage.

In Dokploy Application -> Volumes / Mounts:

- Mount path inside container: `/app/data`
- Backing volume: create a persistent Docker volume

Do not skip this. Without it, reactivation history and duplicate-suppression state will be lost on redeploy or restart.

## 6. Domain And HTTPS

In Dokploy Application -> Domains:

1. Add your domain, for example `reactivation.yourdomain.com`
2. Enable HTTPS / Let's Encrypt
3. Route traffic to container port `8000`

After DNS propagates, Dokploy should proxy:

- `https://reactivation.yourdomain.com/health`
- `https://reactivation.yourdomain.com/ready`

## 7. Health Checks

Configure health checks with:

- Health path: `/health`
- Ready path: `/ready`

Expected behavior:

- `/health` returns `200` if the FastAPI process is alive
- `/ready` returns `200` when the runtime and store are ready

In the current implementation, `/ready` can still return `200` without live Composio usage if the runtime is configured and booted successfully.

## 8. First Deploy Checklist

Before clicking deploy:

1. Confirm the branch is `codex/reactivation-specialist`
2. Confirm the environment variables are set
3. Confirm the `/app/data` volume is mounted
4. Confirm the domain points to the droplet
5. Confirm the selected server is the intended DigitalOcean droplet

Then deploy.

## 9. Post-Deploy Verification

After deployment, verify:

1. `GET /health` returns `200`
2. `GET /ready` returns `200`
3. Logs show uvicorn started successfully
4. The volume mount exists and the SQLite file is created under `/app/data`

Recommended smoke test payloads:

- send a sample outbound request to `POST /reactivation/outbound`
- send a sample reply request to `POST /reactivation/reply`

The request/response shapes are documented in [n8n.md](/F:/Personal/CrewAI/ai_reactivation_specialist/n8n.md).

## 10. Connecting n8n After Deploy

Once the app is live, configure n8n HTTP Request nodes to call:

- `POST https://reactivation.yourdomain.com/reactivation/outbound`
- `POST https://reactivation.yourdomain.com/reactivation/reply`

n8n should supply:

- `tenant_id`
- `crm_provider`
- `messaging_provider`
- `composio_entity_id`
- contact data and history payloads

n8n should consume:

- `drafts`
- `crm_updates`
- `status`
- `next_step`
- `human_review_required`

## 11. Current Limitations

- The service is designed for a single replica in v1 because persistence is local SQLite.
- Only `HubSpot + Gmail` is implemented end-to-end.
- SMS and HighLevel are not yet implemented.
- Endpoint auth is not added yet, so put this behind trusted network controls or add auth before public exposure.
