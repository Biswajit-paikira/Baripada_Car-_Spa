"""Modular payment provider abstraction prepared for future online gateway integration."""

from __future__ import annotations

from typing import Dict, List


SUPPORTED_PAYMENT_METHODS: Dict[str, dict] = {
    "pay_at_shop": {
        "key": "pay_at_shop",
        "label": "Pay at the Shop",
        "description": "Pay via cash or UPI in person when you visit Baripada Car Spa.",
        "requires_online_gateway": False,
    },
    "pay_after_service": {
        "key": "pay_after_service",
        "label": "Pay After Service",
        "description": "Inspect your clean vehicle first and pay upon service completion or delivery.",
        "requires_online_gateway": False,
    },
    "advance_payment": {
        "key": "advance_payment",
        "label": "Advance Payment (Configurable)",
        "description": "Advance booking payment when enabled by Baripada Car Spa.",
        "requires_online_gateway": False,
    },
}


def get_enabled_payment_options(payment_methods_cfg: Dict[str, bool]) -> List[dict]:
    """Return configured payment methods available to customers at checkout."""
    options = []
    for key, meta in SUPPORTED_PAYMENT_METHODS.items():
        if payment_methods_cfg.get(key, False):
            options.append(meta)
    return options
