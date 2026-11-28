"""Checkout regression profile with independent, correct financial expectations."""

from __future__ import annotations

from backend.app.profiles import (
    AssertionContext,
    ComputedExpected,
    JsonFieldAssertion,
    TestProfile,
    TrustedTarget,
)
from backend.app.data_pipeline_profile import DATA_PIPELINE_PROFILE

CHECKOUT_TARGET = TrustedTarget(
    name="checkout-demo",
    base_url="http://127.0.0.1:8082",
)


def expected_payable_total(context: AssertionContext) -> int:
    """Calculate the correct total independently from demo.checkout.

    Currency is integer minor units. A 10% discount is rounded down before the
    fixed 100-unit express charge is added.
    """
    subtotal = context.request_body.get("subtotal")
    if not isinstance(subtotal, int) or isinstance(subtotal, bool) or subtotal <= 0:
        raise ValueError("Checkout profile subtotal must be a positive integer.")
    discount = (
        subtotal * 10 // 100
        if context.evaluated_states.get("smart_discount") is True
        else 0
    )
    shipping = (
        100
        if context.evaluated_states.get("express_delivery") is True
        else 0
    )
    return subtotal - discount + shipping


CHECKOUT_PROFILE = TestProfile(
    name="checkout",
    target=CHECKOUT_TARGET,
    path="/checkout",
    method="POST",
    json_body={"subtotal": 1000},
    expected_status=200,
    assertions=(
        JsonFieldAssertion(
            field="payable_total",
            operator="equals",
            expected=ComputedExpected(
                label="subtotal - floor(10% discount) + shipping",
                resolver=expected_payable_total,
            ),
        ),
    ),
    required_evaluated_flags=(
        "checkout_v2",
        "smart_discount",
        "express_delivery",
    ),
)

PROFILES: dict[str, TestProfile] = {
    CHECKOUT_PROFILE.name: CHECKOUT_PROFILE,
    DATA_PIPELINE_PROFILE.name: DATA_PIPELINE_PROFILE,
}


def get_profile(name: str) -> TestProfile:
    try:
        return PROFILES[name]
    except KeyError as exc:
        raise ValueError("Unknown test profile.") from exc
