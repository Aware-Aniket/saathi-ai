---
name: refund_chaser
trigger_pattern: "User asks to track, follow up on, or chase a pending refund, cancelled order, or disputed charge"
created_at: 2026-12-01T14:25:00+00:00
updated_at: 2026-12-01T14:25:00+00:00
---

# Refund Chaser

## Trigger Pattern
User asks to track, follow up on, or chase a pending refund, cancelled order, or disputed charge.

## Workflow Steps
1. Search `memories` (`recall_memory`) and recent inbox messages (`list_inbox_messages`) for the order ID, vendor name, and original refund promise date.
2. Check if the refund SLA window has elapsed; if past due, compose a polite, firm escalation email referencing the order ID, amount, and date of cancellation.
3. Log a `DRAFTED` entry in `action_log` with deterministic `idempotency_key` (e.g., `refund_followup:<order_id>:<date>`) and submit via `queue_email_reply` (`PENDING_APPROVAL`) for Human-in-the-Loop approval.
4. Schedule a calendar reminder 3 business days later (`schedule_calendar_event`) to verify refund settlement.
5. Store the refund tracking reference in `memories` (`save_memory`).
