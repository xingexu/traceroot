"""Discovery should only suggest keys and values a trace predicate accepts."""

import json
from datetime import timedelta

import pytest

from db.clickhouse.client import ClickHouseClient
from rest.services import trace_discovery, trace_reader
from rest.services.filters.translate import MAX_KEY_LENGTH, MAX_VALUE_LENGTH

from .conftest import T0, _insert, _span


@pytest.mark.integration
def test_filter_suggestions_respect_character_limits(gateway, monkeypatch):
    project = "it_filter_lengths"
    name = "é" * MAX_VALUE_LENGTH
    key = "é" * MAX_KEY_LENGTH
    metadata = json.dumps({key: "ok", key + "x": "too long"})
    _insert(
        gateway.admin,
        "spans",
        [
            _span(project, "s", "t", T0, name=name, metadata=metadata),
            _span(project, "s2", "t", T0, name=name + "x", metadata="{}"),
        ],
    )
    for module in (trace_reader, trace_discovery):
        monkeypatch.setattr(
            module, "get_clickhouse_client", lambda: ClickHouseClient(gateway.admin)
        )
    discovery = trace_discovery.TraceDiscoveryService()
    window = {"start_after": T0, "end_before": T0 + timedelta(hours=1)}
    assert discovery.get_distinct_metadata_keys(project, **window) == [{"value": key, "count": 1}]
    expected = [{"value": name, "count": 1}]
    reader = trace_reader.TraceReaderService()
    assert reader.get_distinct_span_values(project, "name", **window) == expected
    # The widget builder also uses discovery, but accepts longer strings.
    assert len(discovery.get_distinct_span_values(project, "name", **window)) == 2
    assert (
        discovery.get_distinct_span_values(project, "name", for_trace_filter=True, **window)
        == expected
    )
