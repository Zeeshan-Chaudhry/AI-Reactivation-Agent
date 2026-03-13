# n8n Integration Contract

## Outbound Trigger

Send churned-contact payloads to `POST /reactivation/outbound` with the request schema defined in `src/ai_reactivation_specialist/contracts.py`:

- `tenant_id`
- `crm_provider`
- `messaging_provider`
- `composio_entity_id`
- `allowed_channels`
- `contact`
- optional `purchase_history`
- optional `support_history`
- optional `prior_attempts`
- optional `known_incentives`
- optional `metadata`

## Reply Trigger

Send inbound reply events to `POST /reactivation/reply` with:

- `tenant_id`
- `crm_provider`
- `messaging_provider`
- `composio_entity_id`
- `channel`
- `contact`
- `inbound_message`
- `provider_thread_id`
- optional `prior_attempts`
- optional `metadata`

## Response Handling

Both endpoints return a `ReactivationResult` object containing:

- `status`
- `recommended_channel`
- `message_brief`
- `drafts`
- `crm_updates`
- `human_review_required`
- `next_step`

Use the returned `drafts` array to drive review and final delivery nodes in n8n.
