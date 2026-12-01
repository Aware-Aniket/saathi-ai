---
name: bill_manager
trigger_pattern: "User asks to check upcoming bills, review due dates, or pay a utility/subscription invoice"
created_at: 2026-12-01T14:25:00+00:00
updated_at: 2026-12-01T14:25:00+00:00
---

# Bill Manager

## Trigger Pattern
User asks to check upcoming bills, review due dates, or pay a utility/subscription invoice.

## Workflow Steps
1. Retrieve upcoming bills using `list_upcoming_bills` and check `action_log` for any existing `idempotency_key` matching `pay_bill:<bill_id>:<due_date>` to prevent duplicate payments.
2. Highlight bills due within the next 7 days, including vendor, amount, currency, and due date.
3. Never auto-pay any bill; queue payment requests via `queue_bill_payment` (`PENDING_APPROVAL`) so the user can explicitly approve or reject in the HITL queue.
4. Once approved, record the execution outcome in `action_log` (`EXECUTED`) and store payment confirmation notes in `memories`.
