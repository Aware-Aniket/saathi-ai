---
name: bill-manager
description: Track upcoming utility, subscription, and invoice due dates and queue payments for approval.
---

# Bill Manager Skill

1. Retrieve upcoming bills using `list_upcoming_bills`.
2. Highlight any bills due within 7 days.
3. Never auto-pay a bill; always enqueue a payment request in the HITL approval queue (`queue_bill_payment`).
