---
name: inbox-triage
description: Summarize unread emails, prioritize urgent items, and queue draft replies for user approval.
---

# Inbox Triage Skill

1. Fetch unread messages using `list_inbox_messages`.
2. Classify each message by urgency (`high`, `normal`, `low`).
3. For messages requiring a reply, draft a concise response and submit it to the Human-in-the-Loop approval queue (`queue_email_reply`) instead of sending directly.
