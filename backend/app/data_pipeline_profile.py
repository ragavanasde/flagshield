"""Independent correctness oracle for the deterministic data-pipeline demo."""

from backend.app.profiles import (
    JsonFieldAssertion,
    LiteralExpected,
    TestProfile,
    TrustedTarget,
)


DATA_PIPELINE_PROFILE = TestProfile(
    name="data_pipeline",
    target=TrustedTarget(
        name="data-pipeline-demo",
        base_url="http://127.0.0.1:8082",
    ),
    path="/data-pipeline",
    method="POST",
    json_body={"dataset_id": "customer_updates_v1"},
    expected_status=200,
    assertions=(
        JsonFieldAssertion(
            field="record_count",
            operator="equals",
            expected=LiteralExpected(4),
        ),
        JsonFieldAssertion(
            field="unique_record_ids",
            operator="equals",
            expected=LiteralExpected([101, 102, 103, 104]),
        ),
        JsonFieldAssertion(
            field="updated_field_values",
            operator="equals",
            expected=LiteralExpected(
                {"acct-1": "active", "acct-2": "active", "acct-3": "active"}
            ),
        ),
        JsonFieldAssertion(
            field="missing_record_ids",
            operator="equals",
            expected=LiteralExpected([]),
        ),
        JsonFieldAssertion(
            field="duplicate_record_ids",
            operator="equals",
            expected=LiteralExpected([]),
        ),
    ),
    required_evaluated_flags=(
        "incremental_load",
        "deduplication",
        "schema_validation",
    ),
)
