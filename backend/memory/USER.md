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

## Safety Limits & Anomaly Guardrails
- `max_single_payment_inr`: 5000
- `require_explicit_approval_for_external_emails`: true
- `flag_unverified_senders`: true
- `trusted_senders`: support@horizonair.example.com, ebill@bescom.example.org, billing@cloudhost.example.com, appointments@indiranagarclinic.example.org, billing@actcorp.example.in

## Guardrails & Approval Rules
- Always require Human-in-the-Loop (HITL) approval before:
  - Sending external emails or messages
  - Paying bills or initiating financial transactions
  - Deleting or rescheduling external calendar invites
- Log every sensitive action with a deterministic `idempotency_key` in `action_log`.
- Mask sensitive PII (emails, phone numbers, card numbers, Aadhaar/SSN) before LLM calls.
