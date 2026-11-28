# Sanitized live report examples

These minimal examples were derived from four actual local FlagShield JSON exports. They retain the release decision, measured duration, application assertion evidence, and restoration result while omitting credentials, authorization headers, private paths, and unnecessary environment metadata. They are onboarding examples, not raw reports or production-safety guarantees.

| Profile and scope | Executed | Passed | Failed | Errors | Duration | Decision | Restoration |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Checkout: `smart_discount`, `express_delivery` | 4 | 4 | 0 | 0 | 36.444 s | **PASS** | Backend and official CLI verified |
| Checkout: all three checkout flags | 8 | 6 | 2 | 0 | 65.945 s | **BLOCK** | Backend and official CLI verified |
| Data pipeline: `incremental_load`, `schema_validation` | 4 | 4 | 0 | 0 | 30.635 s | **PASS** | Backend and official CLI verified |
| Data pipeline: all three pipeline flags | 8 | 6 | 2 | 0 | 81.994 s | **BLOCK** | Backend and official CLI verified |

## Checkout evidence

The PASS scope kept `checkout_v2` OFF. With `smart_discount=ON` and `express_delivery=ON`, the expected and actual payable total were both 1000 minor units.

The BLOCK scope found two HTTP-200 business-logic regressions when `checkout_v2` and `smart_discount` were both ON:

| Express delivery | HTTP | Expected payable total | Actual payable total |
| --- | ---: | ---: | ---: |
| OFF | 200 | 900 | 800 |
| ON | 200 | 1000 | 900 |

## Data-pipeline evidence

The PASS scope produced four records with IDs `[101, 102, 103, 104]`, no missing or duplicate IDs, and the independently expected updated values `acct-1=active`, `acct-2=active`, and `acct-3=active`.

The BLOCK scope found the same regression with `incremental_load=ON` and `deduplication=ON`, whether schema validation was OFF or ON:

| Assertion | Expected | Actual |
| --- | --- | --- |
| Record count | `4` | `3` |
| Unique record IDs | `[101, 102, 103, 104]` | `[101, 102, 104]` |
| Updated `acct-1` value | `active` | `pending` |
| Missing record IDs | `[]` | `[103]` |
| Duplicate record IDs | `[]` | `[]` |

All four runs completed with zero infrastructure errors. FlagShield verified backend restoration, and the official Flagsmith CLI independently confirmed the selected Sandbox states returned to their pre-run values. A PASS recommendation applies only to the exact profile, flags, input, assertions, environment, and execution represented by that run.
