"""Deterministic synthetic data pipeline with one intentional interaction defect."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class PipelineRecord:
    record_id: int
    entity_id: str
    status: str
    updated_at: int


@dataclass(frozen=True, slots=True)
class DataPipelineResult:
    dataset_id: str
    record_count: int
    unique_record_ids: list[int]
    updated_field_values: dict[str, str]
    missing_record_ids: list[int]
    duplicate_record_ids: list[int]
    feature_states: dict[str, bool]


BASE_RECORDS = (
    PipelineRecord(101, "acct-1", "pending", 1),
    PipelineRecord(102, "acct-2", "active", 1),
)

INCREMENTAL_RECORDS = (
    PipelineRecord(103, "acct-1", "active", 2),
    PipelineRecord(104, "acct-3", "active", 1),
)

FULL_SNAPSHOT_RECORDS = BASE_RECORDS + INCREMENTAL_RECORDS
EXPECTED_RECORD_IDS = frozenset(record.record_id for record in FULL_SNAPSHOT_RECORDS)


def _validate_schema(records: Sequence[PipelineRecord]) -> None:
    for record in records:
        if (
            not isinstance(record.record_id, int)
            or isinstance(record.record_id, bool)
            or record.record_id <= 0
            or not record.entity_id
            or record.status not in {"pending", "active"}
            or not isinstance(record.updated_at, int)
            or isinstance(record.updated_at, bool)
            or record.updated_at <= 0
        ):
            raise ValueError("Synthetic pipeline record failed schema validation.")


def _deduplicate(
    records: Sequence[PipelineRecord],
    *,
    incremental_load: bool,
) -> list[PipelineRecord]:
    kept: list[PipelineRecord] = []
    seen: set[int | str] = set()
    for record in records:
        # Intentional demonstration defect: the incremental path incorrectly
        # deduplicates by entity instead of immutable record ID. The valid
        # record 103 update is silently discarded after record 101 is seen.
        key: int | str = record.entity_id if incremental_load else record.record_id
        if key in seen:
            continue
        seen.add(key)
        kept.append(record)
    return kept


def run_data_pipeline(
    dataset_id: str,
    feature_states: Mapping[str, bool],
) -> DataPipelineResult:
    """Process one bounded synthetic dataset from a single flag snapshot."""
    if dataset_id != "customer_updates_v1":
        raise ValueError("Unknown synthetic dataset.")

    incremental_load = feature_states.get("incremental_load") is True
    deduplication = feature_states.get("deduplication") is True
    schema_validation = feature_states.get("schema_validation") is True

    records = list(BASE_RECORDS)
    if incremental_load:
        records.extend(INCREMENTAL_RECORDS)
    else:
        records = list(FULL_SNAPSHOT_RECORDS)

    if schema_validation:
        _validate_schema(records)
    if deduplication:
        records = _deduplicate(records, incremental_load=incremental_load)

    counts = Counter(record.record_id for record in records)
    actual_ids = set(counts)
    latest: dict[str, PipelineRecord] = {}
    for record in records:
        current = latest.get(record.entity_id)
        if current is None or record.updated_at >= current.updated_at:
            latest[record.entity_id] = record

    return DataPipelineResult(
        dataset_id=dataset_id,
        record_count=len(records),
        unique_record_ids=sorted(actual_ids),
        updated_field_values={
            entity_id: latest[entity_id].status for entity_id in sorted(latest)
        },
        missing_record_ids=sorted(EXPECTED_RECORD_IDS - actual_ids),
        duplicate_record_ids=sorted(
            record_id for record_id, count in counts.items() if count > 1
        ),
        feature_states={
            "incremental_load": incremental_load,
            "deduplication": deduplication,
            "schema_validation": schema_validation,
        },
    )


def result_to_dict(result: DataPipelineResult) -> dict[str, object]:
    """Return a JSON-compatible representation for focused tests."""
    return asdict(result)
