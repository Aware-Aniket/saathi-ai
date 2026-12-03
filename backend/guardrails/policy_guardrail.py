"""Configurable spending limit and anomaly/phishing guardrails."""

from __future__ import annotations

from typing import Any

from backend.memory.user_profile import SafetyLimits, load_frozen_user_snapshot

_USD_TO_INR_APPROX = 85.0
_SUSPICIOUS_PHRASES = (
    "urgent vendor invoice",
    "wire transfer",
    "pay immediately",
    "due immediately",
    "account suspension",
    "unverified",
    "verify-now",
    "urgent-vendor",
)
_TRUSTED_VENDOR_KEYWORDS = (
    "bescom",
    "act fibernet",
    "cloudhost",
    "horizon air",
    "indiranagar",
)


def evaluate_action_guardrails(
    action_type: str,
    payload: dict[str, Any],
    *,
    limits: SafetyLimits | None = None,
) -> list[dict[str, str]]:
    """Evaluate an action payload against spending limits and sender/phishing anomalies."""
    active_limits = limits or load_frozen_user_snapshot().safety_limits
    alerts: list[dict[str, str]] = []

    # 1. Spending Limit Check
    raw_amount = payload.get("amount")
    if raw_amount is not None and action_type in {"pay_bill", "submit_form", "confirm_booking"}:
        try:
            amount_val = float(raw_amount)
            currency = str(payload.get("currency", "INR")).upper()
            amount_inr = amount_val * _USD_TO_INR_APPROX if currency == "USD" else amount_val
            if amount_inr > active_limits.max_single_payment_inr:
                alerts.append(
                    {
                        "code": "SPENDING_LIMIT_EXCEEDED",
                        "severity": "high",
                        "badge": f"Policy Limit · Exceeds ₹{int(active_limits.max_single_payment_inr):,} cap",
                        "reason": (
                            f"Requested amount (₹{amount_inr:,.0f}) exceeds your configured "
                            f"USER.md single-payment limit of ₹{active_limits.max_single_payment_inr:,.0f}."
                        ),
                    }
                )
        except (TypeError, ValueError):
            pass

    # 2. Unverified Sender / Phishing Anomaly Check
    if active_limits.flag_unverified_senders:
        sender = str(payload.get("sender") or payload.get("from") or "").strip()
        vendor = str(payload.get("vendor") or "").strip()
        haystack = " ".join(
            [
                sender,
                vendor,
                str(payload.get("subject", "")),
                str(payload.get("body", "")),
                str(payload.get("snippet", "")),
                str(payload.get("title", "")),
            ]
        ).lower()

        trusted_set = {s.lower() for s in active_limits.trusted_senders}
        sender_untrusted = bool(sender) and (sender.lower() not in trusted_set) and ("{{" not in sender)
        has_suspicious_phrase = any(phrase in haystack for phrase in _SUSPICIOUS_PHRASES)
        vendor_unknown = (
            action_type == "pay_bill"
            and bool(vendor)
            and not any(k in vendor.lower() for k in _TRUSTED_VENDOR_KEYWORDS)
        )

        if sender_untrusted or (has_suspicious_phrase and (sender or vendor_unknown)):
            actor = sender or vendor or "Unknown sender"
            alerts.append(
                {
                    "code": "ANOMALY_UNVERIFIED_SENDER",
                    "severity": "high",
                    "badge": "Anomaly Alert · Unverified Sender",
                    "reason": (
                        f"'{actor}' is not in your trusted_senders list and matches urgent invoice "
                        "or phishing patterns. Held for manual verification."
                    ),
                }
            )

    return alerts
