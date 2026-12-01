# USER.md — Personal Staff Context

## Identity & Preferences
- **Name:** Aniket
- **Timezone:** Asia/Kolkata (IST, UTC+05:30)
- **Preferred Currency:** INR (secondary: USD)
- **Communication Style:** Concise, polite, action-oriented
- **Working Hours:** 09:00 – 18:30 IST

## Recurring Routines & Priorities
- Morning inbox triage at 09:30 IST; highlight urgent client or billing emails.
- Weekly bill & subscription check every Friday; alert 5 days before due dates.
- Track pending vendor/airline refunds until settled.

## Guardrails & Approval Rules
- Always require Human-in-the-Loop (HITL) approval before:
  - Sending external emails or messages
  - Paying bills or initiating financial transactions
  - Deleting or rescheduling external calendar invites
- Log every sensitive action with a deterministic `idempotency_key` in `action_log`.
- Mask sensitive PII (emails, phone numbers, card numbers, Aadhaar/SSN) before LLM calls.
