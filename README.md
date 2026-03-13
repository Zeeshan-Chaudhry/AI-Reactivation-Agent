# AI Reactivation Agent

AI Reactivation Agent is a FastAPI backend for customer win-back workflows. It accepts outbound reactivation jobs and inbound customer replies, enriches the customer context from the CRM, runs CrewAI-based reasoning, creates Gmail drafts, writes CRM updates, and stores results in SQLite for audit history and duplicate suppression.

## What it does

- Analyzes inactive or churned customers
- Identifies likely churn reasons and customer segment
- Recommends the best outreach channel and send window
- Drafts personalized reactivation messages
- Handles inbound objections and reply drafting
- Escalates risky or hostile conversations for manual review
- Prevents duplicate outbound drafts when a previous one is still pending review

This is a draft-first system. It creates drafts for review and does not auto-send customer-facing messages in the current version.

## Current integrations

- HubSpot CRM via Composio
- Gmail drafts via Composio
- SQLite for local state and result persistence

## API endpoints

- `GET /health`
- `GET /ready`
- `POST /reactivation/outbound`
- `POST /reactivation/reply`

## High-level flow

1. n8n or another orchestrator sends a reactivation request to the API.
2. The runtime enriches the request with CRM context such as purchases, support history, prior attempts, and incentives.
3. CrewAI structured agents analyze the customer, choose a strategy, draft copy, and determine whether escalation is required.
4. The runtime materializes the result by creating Gmail drafts and writing CRM notes/status updates.
5. The final result is saved to SQLite and returned to the caller for review workflow handling.

## Project structure

```text
src/ai_reactivation_specialist/
├── app.py                  # FastAPI app and routes
├── main.py                 # Uvicorn entrypoint
├── runtime.py              # Runtime orchestration and provider execution
├── persistence.py          # SQLite result store
├── providers/
│   └── composio.py         # HubSpot and Gmail provider adapters
└── reasoning/
    ├── flow.py             # CrewAI flow wiring
    ├── orchestrator.py     # Reactivation reasoning pipeline
    ├── agents.py           # Agent specs/factory
    ├── runner.py           # Structured CrewAI runner
    ├── prompts.py          # Prompt builders
    └── models.py           # Structured output models
```

## Requirements

- Python `>=3.10,<3.14`
- `uv` for dependency management
- A valid `COMPOSIO_API_KEY`
- Active Composio connections for the target user/entity

## Install

```bash
uv sync
```

## Configuration

Environment variables are loaded from `.env`.

```env
COMPOSIO_API_KEY=your_composio_key
MODEL=openai/gpt-4o-mini
PORT=8000
```

Optional runtime settings are defined in `src/ai_reactivation_specialist/settings.py`.

## Run locally

```bash
uv run python -m ai_reactivation_specialist.main
```

Or use the project script:

```bash
uv run serve
```

## Test

```bash
uv run pytest
```

## Notes

- The service reports `503` on `/ready` when the runtime is not configured, such as when `COMPOSIO_API_KEY` is missing.
- Current concrete provider support is implemented for HubSpot and Gmail only.
- Supporting docs in this repo include `walkthrough.md`, `reactivate.md`, `n8n.md`, `dokploy.md`, and `Composio_Setup.md`.
