# Custom application profiles

FlagShield's combination engine is application-agnostic. Application-specific behavior lives in trusted `TestProfile` definitions, so another target can be tested without adding conditional logic to `CombinationTestEngine`.

Profiles are code reviewed server configuration. They are not accepted as JSON from API callers.

## Profile contract

A `TestProfile` defines:

| Field | Meaning |
| --- | --- |
| `name` | Registry/API name |
| `target` | Server-owned HTTP(S) base URL |
| `path` | Safe absolute path without query, fragment, traversal, or host |
| `method` | `GET` or `POST` |
| `json_body` | Fixed server-owned JSON object |
| `expected_status` | Expected HTTP status (100-599) |
| `assertions` | One or more dotted JSON-field assertions |
| `required_evaluated_flags` | Flags that must be present in fresh evaluated state |

An assertion uses `equals` or `not_equals` with either:

- `LiteralExpected` for a fixed value; or
- `ComputedExpected` for a trusted resolver based on request body, requested configuration, and freshly evaluated states.

## Practical example

Suppose a local inventory API exposes `POST /quote` on port 8090. A flag named `bulk_pricing` should reduce a 10-unit quote from 1000 to 900 minor units.

Create `backend/app/inventory_profile.py`:

```python
from backend.app.profiles import (
    AssertionContext,
    ComputedExpected,
    JsonFieldAssertion,
    LiteralExpected,
    TestProfile,
    TrustedTarget,
)


def expected_total(context: AssertionContext) -> int:
    quantity = context.request_body.get("quantity")
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
        raise ValueError("Inventory quantity must be a positive integer.")
    unit_price = 90 if context.evaluated_states.get("bulk_pricing") is True else 100
    return quantity * unit_price


INVENTORY_PROFILE = TestProfile(
    name="inventory",
    target=TrustedTarget(
        name="inventory-local",
        base_url="http://127.0.0.1:8090",
    ),
    path="/quote",
    method="POST",
    json_body={"quantity": 10},
    expected_status=200,
    assertions=(
        JsonFieldAssertion(
            field="currency",
            operator="equals",
            expected=LiteralExpected("USD"),
        ),
        JsonFieldAssertion(
            field="total",
            operator="equals",
            expected=ComputedExpected(
                label="quantity times independently expected unit price",
                resolver=expected_total,
            ),
        ),
    ),
    required_evaluated_flags=("bulk_pricing",),
)
```

This expected calculation must be independent. Do not import the application's quote function or reuse its result; doing so can reproduce the same defect in both implementation and oracle.

## Register the profile

The current registry is the `PROFILES` mapping in `backend/app/checkout_profile.py`. Import and register the new definition:

```python
from backend.app.inventory_profile import INVENTORY_PROFILE

PROFILES: dict[str, TestProfile] = {
    CHECKOUT_PROFILE.name: CHECKOUT_PROFILE,
    INVENTORY_PROFILE.name: INVENTORY_PROFILE,
}
```

The backend API can then start it without changing the generic engine. The request must include the same explicit approval structure documented in the README, with `profile` set to `inventory`, the selected flag list and count set to `bulk_pricing` and `2`, and target identifiers copied from the freshly verified status response.

The dashboard currently exposes the reviewed `checkout` and `data_pipeline` profiles. Add reviewed UI metadata for any new registered profile; changing the selected profile must invalidate and rebuild approval.

## What the engine supplies

For every selected configuration, the engine:

1. applies the requested Boolean states in verified Sandbox;
2. retrieves all normalized evaluated Boolean states;
3. confirms selected values match what was applied;
4. confirms every `required_evaluated_flags` entry exists;
5. calls the profile target;
6. adds an HTTP status assertion;
7. resolves each profile assertion and records expected, actual, pass/fail, and reason; and
8. continues after ordinary application assertion failures.

The enclosing Sandbox session restores the original snapshot after all configurations or after infrastructure failure/cancellation.

## Profile safety checklist

- Keep targets server-owned and prefer loopback for this local MVP.
- Never construct a target, path, body, or expected expression from API input.
- Do not put credentials in target URLs, request bodies, expected labels, errors, or fixtures.
- Use deterministic requests with bounded work.
- Keep assertions independent from application implementation.
- Express money in integer minor units and define rounding explicitly.
- List every flag the expectation depends on in `required_evaluated_flags`.
- Do not mutate Flagsmith or other persistent state from assertion resolvers.
- Do not enable redirects; the engine rejects them by design.

## Tests to add

At minimum, add tests that prove:

- the profile validates and is returned for its exact name;
- unknown names still fail;
- computed expectations cover flag OFF and ON;
- missing/invalid response fields become assertion evidence safely;
- the intended passing and failing configurations are classified correctly;
- infrastructure failures remain distinct from application failures; and
- original Sandbox states are restored in an explicitly opted-in live test if the new profile needs real integration coverage.

Live mutation tests must remain opt-in and run sequentially.
