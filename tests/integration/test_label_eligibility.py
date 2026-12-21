"""Bounded label reads must see evaluation markers even without a retention cutoff."""

import pytest

from db.clickhouse.client import ClickHouseClient
from rest.services import trace_reader

from .conftest import T0, _insert, _span, _trace


@pytest.mark.integration
def test_label_candidates_with_only_a_span_evaluation_marker(gateway, monkeypatch):
    project = "it_label_candidates"
    ids = ["production", "evaluation"]
    # A later batch can replace the flagged trace row while the task span survives.
    _insert(gateway.admin, "traces", [_trace(project, tid, T0) for tid in ids])
    _insert(
        gateway.admin,
        "spans",
        [
            _span(project, "s1", "production", T0),
            _span(project, "s2", "evaluation", T0, kind="TASK", is_evaluation=1),
        ],
    )
    monkeypatch.setattr(
        trace_reader, "get_clickhouse_client", lambda: ClickHouseClient(gateway.admin)
    )
    reader = trace_reader.TraceReaderService()
    assert reader.get_label_target_start_time(project, "evaluation") is None
    candidates = reader.matching_trace_ids(
        ids,
        project_id=project,
        name=None,
        user_id=None,
        start_after=None,
        end_before=None,
        search_query=None,
        filters=[],
        include_evaluations=False,
    )
    assert candidates == ["production"]
    page = reader.list_traces(project, trace_ids=ids)
    assert [row["trace_id"] for row in page["data"]] == candidates
    assert page["meta"]["total"] == 1
    assert (
        reader.list_traces(project, trace_ids=ids, include_evaluations=True)["meta"]["total"] == 2
    )
