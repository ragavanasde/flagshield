"""Checkout calculation used to demonstrate a feature-interaction regression.

Currency values are integer minor units. A 10% discount uses floor division, so
any fractional minor unit is rounded down. The intentional M4 defect is isolated
to the redesigned checkout component: when both ``checkout_v2`` and
``smart_discount`` are enabled, it applies the same discount a second time after
the pricing component has already applied it.
"""

from __future__ import annotations

from dataclasses import dataclass

from demo.flagsmith import EvaluatedFeatureStates

EXPRESS_DELIVERY_CHARGE = 100
SMART_DISCOUNT_PERCENT = 10


@dataclass(frozen=True, slots=True)
class CheckoutResult:
    subtotal: int
    discount: int
    shipping_charge: int
    payable_total: int
    checkout_version: str
    feature_states: dict[str, bool]


def _pricing_discount(subtotal: int, smart_discount: bool) -> int:
    if not smart_discount:
        return 0
    return subtotal * SMART_DISCOUNT_PERCENT // 100


def _redesigned_checkout_discount(
    subtotal: int,
    *,
    checkout_v2: bool,
    smart_discount: bool,
) -> int:
    # Intentional demonstration defect: pricing already applied this discount.
    if not (checkout_v2 and smart_discount):
        return 0
    return subtotal * SMART_DISCOUNT_PERCENT // 100


def calculate_checkout(
    subtotal: int,
    feature_states: EvaluatedFeatureStates,
) -> CheckoutResult:
    """Calculate payable checkout total from one evaluated flag snapshot."""
    pricing_discount = _pricing_discount(
        subtotal, feature_states.smart_discount
    )
    checkout_discount = _redesigned_checkout_discount(
        subtotal,
        checkout_v2=feature_states.checkout_v2,
        smart_discount=feature_states.smart_discount,
    )
    discount = pricing_discount + checkout_discount
    shipping_charge = (
        EXPRESS_DELIVERY_CHARGE if feature_states.express_delivery else 0
    )
    return CheckoutResult(
        subtotal=subtotal,
        discount=discount,
        shipping_charge=shipping_charge,
        payable_total=subtotal - discount + shipping_charge,
        checkout_version="v2" if feature_states.checkout_v2 else "legacy",
        feature_states=feature_states.to_dict(),
    )
