# AI Reactivation Specialist Walkthrough

This document explains what has been built, how the pieces fit together, and what happens once Dokploy, n8n, Composio, HubSpot, and Gmail are all connected.

## 1. What This System Is

The AI Reactivation Specialist is a FastAPI service that receives reactivation jobs from n8n and decides how to re-engage inactive customers.

It is designed to:

- analyze churned or inactive customers
- understand likely churn reasons
- draft win-back messages
- handle inbound objections and replies
- create Gmail drafts instead of sending automatically
- write CRM notes and CRM status updates
- avoid repeating outreach when a prior draft is already pending review

This is a draft-first system. It does not auto-send customer-facing messages in v1.

## 2. Main Components

### n8n

n8n is the outer automation layer.

It is expected to:

- detect churned customers on a schedule or from a CRM trigger
- collect customer payload data
- call this FastAPI service
- receive the result
- route drafts into a human approval workflow
- eventually send or reject the drafted message

### FastAPI Service

FastAPI is the entrypoint into the system.

Endpoints:

- `GET /health`
- `GET /ready`
- `POST /reactivation/outbound`
- `POST /reactivation/reply`

The API validates incoming payloads, passes them into the runtime, stores results, and returns structured output to n8n.

### Runtime Layer

The runtime is the integration layer between:

- request payloads
- CRM enrichment
- CrewAI reasoning
- Composio tool execution
- persistence

It is responsible for deciding the exact order of operations.

### CrewAI Reasoning Layer

This is the “brain”.

It uses a reasoning flow plus structured-output agents to decide:

- who the customer is
- why they may have churned
- what reactivation angle to use
- which channel is best
- what message should be drafted
- whether the case should escalate to a human

### Composio Provider Layer

This is the “action layer”.

It connects the service to external apps.

Current concrete implementation:

- HubSpot
- Gmail

The provider layer handles:

- CRM context lookup
- CRM note creation
- CRM status updates
- Gmail draft creation
- Gmail reply draft creation

### SQLite Persistence

SQLite stores previous reactivation results locally in `/app/data/reactivation.db`.

This is used for:

- audit/history
- duplicate suppression
- knowing whether a previous outbound draft is still pending review

## 3. Outbound Flow

This is what happens when n8n sends a churned contact to:

- `POST /reactivation/outbound`

### Step 1: n8n sends the request

n8n posts a payload containing:

- tenant id
- CRM provider
- messaging provider
- composio entity id
- allowed channels
- contact profile
- optional purchase history
- optional support history
- optional prior attempts
- optional incentive data

### Step 2: FastAPI validates the payload

The payload is validated against the Pydantic contracts.

Examples:

- email channel requires `contact.email`
- sms channel requires `contact.phone`

If validation fails, FastAPI returns an error before any reasoning or tool execution happens.

### Step 3: Runtime checks for duplicate pending outreach

Before reasoning begins, the runtime checks stored prior results for this contact.

If there is already an outbound result with:

- `mode = outbound`
- `next_step = awaiting_review`

the system suppresses the new attempt and returns a structured response telling n8n that a draft is already pending review.

This prevents repeated monthly draft generation for the same contact while nothing has been reviewed yet.

### Step 4: Runtime enriches the customer context from CRM

The runtime asks the CRM provider for more context using HubSpot.

It fetches:

- contact details
- purchase history
- support history
- prior reactivation attempts
- incentive information

This CRM data is merged into the request so the reasoning layer works from richer context than the original n8n payload alone.

### Step 5: CrewAI reasoning flow runs

The enriched request is passed to the CrewAI reasoning flow.

The flow runs the reasoning steps in sequence:

1. customer analysis
2. recovery strategy
3. copy generation
4. escalation evaluation

The reasoning layer produces a structured `ReactivationResult` that includes:

- contact segment
- churn reason
- recommended channel
- recommended send window
- message brief
- draft content
- CRM note/status intentions
- escalation decision if needed

At this stage the draft is still logical output, not yet a real Gmail draft.

### Step 6: Runtime executes the action layer

Once reasoning returns a result, the runtime materializes the actions.

It does two things:

1. creates the actual Gmail draft
2. applies the CRM updates

Specifically:

- the draft content becomes a real Gmail draft via Composio
- the CRM note is created in HubSpot
- the contact status is updated in HubSpot

### Step 7: Result is saved and returned

The final executed result is saved in SQLite and returned to n8n.

n8n receives:

- actual draft metadata
- CRM update results
- status
- next step
- review requirement

That result is what drives the human review workflow.

## 4. Reply Handling Flow

This is what happens when a customer replies and n8n sends the reply event to:

- `POST /reactivation/reply`

### Step 1: n8n sends the inbound reply payload

The reply payload includes:

- tenant id
- provider ids
- contact profile
- channel
- inbound message body
- provider thread id for email replies

### Step 2: FastAPI validates the reply

Examples:

- email replies require thread context
- email replies require an email address

### Step 3: Runtime enriches the reply with CRM context

The CRM provider fetches context again so the reply is not handled in isolation.

This gives the reasoning layer access to:

- past purchases
- previous support issues
- prior reactivation attempts
- incentive options

### Step 4: CrewAI reasoning interprets the objection

The reply flow focuses on:

- objection category
- response goal
- offer usage
- escalation need

Examples of reply outcomes:

- price objection -> offer loyalty discount
- dissatisfaction -> careful response, may escalate
- hostile/legal language -> escalate to human

### Step 5: Runtime creates a Gmail reply draft

If the case is still safe to handle as draft-first automation:

- a Gmail reply draft is created
- the original thread id is preserved

This means the human reviewer sees a ready-to-review reply inside the existing conversation context.

### Step 6: CRM updates are applied

The runtime also:

- adds a CRM note
- updates the CRM status

### Step 7: Result is saved and returned

The final reply-handling result is persisted and returned to n8n for review routing.

## 5. What The Reasoning Layer Actually Decides

The reasoning layer does not directly call Gmail or HubSpot.

Its job is to think and return structured decisions.

It decides:

- how to classify the customer
- what angle to use for reactivation
- what message content to propose
- whether the case should escalate
- what CRM note/status should happen

The runtime then turns those decisions into actual external actions.

This separation is important because it keeps:

- reasoning in CrewAI
- execution in Composio-backed adapters

## 6. What Happens Once Everything Is Connected

Once Dokploy, n8n, Composio, HubSpot, and Gmail are all connected, the real-world behavior is:

1. n8n finds a churned contact
2. n8n sends that contact to the FastAPI service
3. the service enriches the customer from HubSpot
4. CrewAI reasons about why the customer went cold
5. CrewAI proposes a tailored reactivation message
6. the service creates a Gmail draft
7. the service writes a HubSpot note and updates the HubSpot status
8. the result is returned to n8n
9. n8n routes the draft into your review process
10. a human approves, edits, or rejects the message
11. if the customer replies later, n8n sends that reply back into the service
12. the service reasons about the objection and drafts the next reply

So the system becomes a reactivation loop, not just a one-time email generator.

## 7. What n8n Is Expected To Do After The Response

After receiving the response from this service, n8n should:

- inspect `status`
- inspect `next_step`
- inspect `human_review_required`
- read the `drafts` array
- route the result to the right approval queue

Typical pattern:

1. outbound draft created
2. n8n notifies your team
3. human reviews the Gmail draft
4. approved draft gets sent manually or through a later automation
5. reply events come back through the reply endpoint

## 8. Current v1 Boundaries

What is included now:

- FastAPI service
- CrewAI reasoning flow
- HubSpot CRM adapter
- Gmail draft adapter
- SQLite state
- Dokploy deployment assets
- n8n integration contract doc

What is not included yet:

- actual n8n workflow build
- HighLevel adapter
- SMS execution
- endpoint authentication
- multi-replica distributed persistence

## 9. Why The Current Design Is Useful

This setup gives you:

- deterministic HTTP entrypoints for n8n
- AI reasoning where it matters
- draft-first safety for customer-facing messaging
- CRM state tracking
- memory of previous reactivation attempts
- clear seams for future expansion

In practice, that means you can deploy one service and let n8n orchestrate the surrounding business workflow while CrewAI handles the hard judgment calls.

## 10. Suggested Next Steps

After this, the most practical next actions are:

1. deploy the service to Dokploy
2. connect n8n to the deployed endpoints
3. test with one real HubSpot + Gmail entity in Composio
4. verify draft creation and CRM updates on a test contact
5. add endpoint auth before exposing it broadly
